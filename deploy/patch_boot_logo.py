#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 OK3576-C 出厂 boot 分区 p3 镜像生成 I77 开机 Logo 测试镜像。

原理（Rockchip U-Boot FIT + RSCE resource）：
  - p3 是 64 MiB FIT 镜像，头部 FDT 内包含 images/resource 节点：
      data-position = 0x0270c800 (40945664)
      data-size     = 0x000f7e00 (1015296)
      hash          = sha256(resource)
  - resource 是 RSCE 容器，内含 rk-kernel.dtb、logo.bmp、logo_kernel.bmp
    两个 BMP 均为 400x300 24bpp、360054 字节，位于 resource 内偏移 294400 与 654848。
  - 替换两处 BMP 后，重新计算 resource 的 sha256 并写回 FIT FDT 的 hash 值（偏移 756）。
  - 注意：FIT 带 rsa2048 签名节点，但 OK3576-C 出厂 U-Boot 不强制验签；
    若你的板子启用了 FIT 验签，请使用自有密钥重新签名，或保留出厂镜像。

用法：
  python3 deploy/patch_boot_logo.py \
      --src firmware/ok3576_boot_p3_factory.img \
      --logo firmware/i77_logo.bmp \
      --out firmware/ok3576_boot_p3_i77_test.img

    # 仅校验已有镜像（不写文件）
  python3 deploy/patch_boot_logo.py --verify firmware/ok3576_boot_p3_i77_test.img
"""
import argparse
import hashlib
import os
import struct
import sys

FIT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9
EXPECTED_SIZE = 64 * 1024 * 1024
RES_POS = 0x0270C800
RES_SIZE = 0x000F7E00
LOGO_OFFSETS = (294400, 654848)
LOGO_SIZE = 360054
HASH_OFFSET = 756  # images/resource/hash/value 在 FIT FDT 中的绝对偏移


def parse_fdt(buf, base=0):
    """解析 FDT 头，返回 {node_path: {prop_name: (offset, value)}}。"""
    magic, totalsize, off_struct, off_strings, off_rsv, ver, last, cpuid, sz_str, sz_struct = struct.unpack_from(
        ">10I", buf, base
    )
    if magic != FIT_MAGIC:
        raise ValueError(f"FDT magic 不匹配: {magic:#x} @ {base}")
    S = base + off_struct
    ST = base + off_strings
    end = S + sz_struct

    def pathkey():
        return "/".join(x for x in path if x)

    def align(x):
        return S + ((x - S + 3) // 4) * 4

    def string(o):
        e = buf.find(b"\x00", ST + o)
        if e < 0:
            raise ValueError("字符串表越界")
        return buf[ST + o:e].decode("ascii", "replace")

    p = S
    path = []
    out = {}
    while p < end:
        tag, = struct.unpack_from(">I", buf, p)
        p += 4
        if tag == FDT_END:
            break
        if tag == FDT_BEGIN_NODE:
            e = buf.find(b"\x00", p)
            name = buf[p:e].decode("ascii", "replace")
            p = align(e + 1)
            path.append(name)
            out[pathkey()] = {}
        elif tag == FDT_END_NODE:
            path.pop()
        elif tag == FDT_PROP:
            length, nameoff = struct.unpack_from(">II", buf, p)
            p += 8
            val_off = p
            val = buf[p:p + length]
            p = align(p + length)
            if path:
                out[pathkey()][string(nameoff)] = (val_off, val)
        elif tag == FDT_NOP:
            pass
        else:
            raise ValueError(f"未知 FDT token {tag} @ {p - 4}")
    return out


def verify_image(path):
    d = open(path, "rb").read()
    if len(d) != EXPECTED_SIZE:
        raise ValueError(f"镜像大小应为 {EXPECTED_SIZE}，实际 {len(d)}")
    fdt = parse_fdt(d)
    pos = int.from_bytes(fdt["images/resource"]["data-position"][1], "big")
    size = int.from_bytes(fdt["images/resource"]["data-size"][1], "big")
    expect = fdt["images/resource/hash"]["value"][1]
    actual = hashlib.sha256(d[pos:pos + size]).digest()
    if pos != RES_POS or size != RES_SIZE:
        raise ValueError(f"resource 布局与预期不符: pos={pos:#x} size={size:#x}")
    if actual != expect:
        raise ValueError("FIT 内 resource hash 校验失败")
    bmps = [d[pos + o:pos + o + LOGO_SIZE] for o in LOGO_OFFSETS]
    if not all(b.startswith(b"BM") for b in bmps):
        raise ValueError("resource 内 BMP 头缺失")
    if bmps[0] != bmps[1]:
        raise ValueError("logo.bmp 与 logo_kernel.bmp 不一致")
    print(f"[OK] {path}")
    print(f"     size      = {len(d)} bytes")
    print(f"     resource  = {pos}..{pos + size} sha256={actual.hex()}")
    print(f"     logo      = sha256={hashlib.sha256(bmps[0]).hexdigest()}")
    print(f"     image     = sha256={hashlib.sha256(d).hexdigest()}")
    return True


def patch(src, logo_path, out):
    d = bytearray(open(src, "rb").read())
    if len(d) != EXPECTED_SIZE:
        raise ValueError(f"源镜像大小应为 {EXPECTED_SIZE}，实际 {len(d)}")
    logo = open(logo_path, "rb").read()
    if len(logo) != LOGO_SIZE or not logo.startswith(b"BM"):
        raise ValueError(f"Logo 必须是 {LOGO_SIZE} 字节的 BMP（400x300 24bpp）")

    fdt = parse_fdt(d)
    pos = int.from_bytes(fdt["images/resource"]["data-position"][1], "big")
    size = int.from_bytes(fdt["images/resource"]["data-size"][1], "big")
    hash_off = fdt["images/resource/hash"]["value"][0]
    if (pos, size) != (RES_POS, RES_SIZE):
        raise ValueError(f"resource 布局与预期不符: pos={pos:#x} size={size:#x}")
    if hash_off != HASH_OFFSET:
        raise ValueError(f"hash 偏移与预期不符: {hash_off} != {HASH_OFFSET}")

    for off in LOGO_OFFSETS:
        a = pos + off
        if d[a:a + 2] != b"BM":
            raise ValueError(f"resource+{off} 处不是 BMP")
        d[a:a + LOGO_SIZE] = logo

    digest = hashlib.sha256(d[pos:pos + size]).digest()
    d[hash_off:hash_off + 32] = digest
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "wb") as f:
        f.write(d)
    print(f"[OK] 已生成 {out}")
    print(f"     resource sha256 = {digest.hex()}")
    print(f"     image    sha256 = {hashlib.sha256(d).hexdigest()}")
    return verify_image(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="firmware/ok3576_boot_p3_factory.img")
    ap.add_argument("--logo", default="firmware/i77_logo.bmp")
    ap.add_argument("--out", default="firmware/ok3576_boot_p3_i77_test.img")
    ap.add_argument("--verify", metavar="IMAGE", help="仅校验指定镜像")
    a = ap.parse_args()
    try:
        if a.verify:
            verify_image(a.verify)
        else:
            patch(a.src, a.logo, a.out)
    except Exception as e:
        print(f"[FAIL] {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
