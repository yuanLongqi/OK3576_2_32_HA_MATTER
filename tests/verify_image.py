#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""固件完整性校验包装：直接调用 deploy/patch_boot_logo.py --verify。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "deploy"))
import patch_boot_logo  # noqa: E402

if __name__ == "__main__":
    targets = sys.argv[1:] or [
        os.path.join(ROOT, "firmware", "ok3576_boot_p3_i77_test.img"),
        os.path.join(ROOT, "firmware", "ok3576_boot_p3_factory.img"),
    ]
    ok = True
    for t in targets:
        try:
            patch_boot_logo.verify_image(t)
        except Exception as e:
            print(f"[FAIL] {t}: {e}", file=sys.stderr)
            ok = False
    sys.exit(0 if ok else 1)
