"""Grab OK3576-C X11 screen over serial as XWD+gzip+base64 and save as PNG."""
import base64, gzip, os, re, struct, sys, time
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_exec import connect

s = connect()
s.reset_input_buffer()
s.write(b"base64 -w 0 /tmp/screen.xwd.gz\r\n")
out = b""
end = time.time() + 60
while time.time() < end:
    c = s.read(4096)
    if c:
        out += c
        t = out.decode("ascii", "replace")
        if t.rstrip().endswith("# "):
            break
    else:
        time.sleep(0.05)
s.close()

cands = re.findall(r"[A-Za-z0-9+/=]{2000,}", out.decode("ascii", "replace"))
if not cands:
    print("NO BASE64 FOUND, tail:", out.decode("utf-8", "replace")[-800:])
    sys.exit(1)
raw = gzip.decompress(base64.b64decode(max(cands, key=len)))
print("xwd bytes:", len(raw))

for bo in ("<", ">"):
    h = struct.unpack_from(bo + "25I", raw, 0)
    if 80 <= h[0] <= 200 and 100 <= h[4] <= 4096 and 100 <= h[5] <= 4096:
        hdr = h
        break
(header_size, ver, fmt, depth, width, height, xoff, byte_order,
 bunit, bbor, bpad, bpp, bpl, vclass, rmask, gmask, bmask,
 bprgb, cmap_entries, ncolors, ww, wh, wx, wy, wbdr) = hdr
print("endian:", bo, "header:", header_size, "size:", width, "x", height,
      "bpp:", bpp, "bpl:", bpl, "ncolors:", ncolors,
      "masks:", hex(rmask), hex(gmask), hex(bmask))

pixels = raw[len(raw) - bpl * height:]
img = Image.new("RGB", (width, height))
px = img.load()
step = bpp // 8
for y in range(height):
    row = pixels[y * bpl: y * bpl + width * step]
    for x in range(width):
        v = int.from_bytes(row[x * step: x * step + step], "little" if bo == "<" else "big")
        px[x, y] = (((v & rmask) * 255 // max(rmask, 1)) if rmask else 0,
                    ((v & gmask) * 255 // max(gmask, 1)) if gmask else 0,
                    ((v & bmask) * 255 // max(bmask, 1)) if bmask else 0)

dst = sys.argv[1] if len(sys.argv) > 1 else "board_screen.png"
img.save(dst)
print("saved:", dst)
