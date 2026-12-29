"""Grab HUD screen over SSH and save PNG: python tools/hud_shot.py out.png"""
import sys, struct, base64, gzip
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_ssh import connect
from PIL import Image

out = sys.argv[1] if len(sys.argv) > 1 else 'tools/hud_shot.png'
c, u = connect()
_, o, _ = c.exec_command("DISPLAY=:0 xwd -root -silent | gzip -1 | base64 -w 0", timeout=30)
b64 = o.read().decode()
c.close()
raw = gzip.decompress(base64.b64decode(b64))
for bo in ('<', '>'):
    h = struct.unpack_from(bo + '25I', raw, 0)
    if 80 <= h[0] <= 200 and 100 <= h[4] <= 4096 and 100 <= h[5] <= 4096:
        break
(hs, ver, fmt, depth, width, height, xoff, bo2, bunit, bbor, bpad, bpp, bpl, vclass, rmask, gmask, bmask,
 bprgb, cmap_entries, ncolors, ww, wh, wx, wy, wbdr) = h
pixels = raw[len(raw) - bpl * height:]
img = Image.new('RGB', (width, height)); px = img.load(); step = bpp // 8
def sh(m):
    return (m & -m).bit_length() - 1 if m else 0
rs, gs, bs = sh(rmask), sh(gmask), sh(bmask)
for y in range(height):
    row = pixels[y * bpl: y * bpl + width * step]
    for x in range(width):
        v = int.from_bytes(row[x * step: x * step + step], 'little' if bo == '<' else 'big')
        px[x, y] = (((v & rmask) >> rs) if rmask else 0, ((v & gmask) >> gs) if gmask else 0, ((v & bmask) >> bs) if bmask else 0)
img.save(out)
print('saved', out)
