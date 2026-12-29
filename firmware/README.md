# 固件镜像（测试镜像必含）

本目录提供 **真实可在 OK3576-C V1.2 上烧录并已实机验证** 的 boot 分区（p3）镜像。

| 文件 | 大小 | 说明 |
|---|---|---|
| `ok3576_boot_p3_i77_test.img` | 64 MiB | **测试镜像（推荐）**：出厂 boot 分区 + I77 开机 Logo，实机验证启动正常（sha256 `3918c3ee...`） |
| `ok3576_boot_p3_factory.img` | 64 MiB | **出厂原版备份**：用于回滚 / 生成自定义 Logo 镜像 |
| `i77_logo.bmp` | 360054 B | 400×300 24bpp 开机 Logo（同时用于 U-Boot 与内核阶段） |
| `sha256sums.txt` | - | 校验清单 |

## 重要说明

1. 这只是 **boot 分区 p3 镜像**（FIT：kernel + rk-kernel.dtb + resource/logo），**不是整包系统镜像**。
   根文件系统仍使用飞凌出厂 Ubuntu 24.04（`/userdata` 上的 HA/Matter/HUD 由 `deploy/install.sh` 部署）。
2. 通过 SSH 在线替换 p3 时，务必先备份现有分区再写入，详见 `docs/04_固件烧录与回滚.md`。
3. 镜像内 FIT 带 rsa2048 签名节点，但出厂 U-Boot 不强制验签；`deploy/patch_boot_logo.py`
   通过重算 `images/resource/hash` 保持 FIT 内部哈希一致，该镜像已在实机重启验证通过。
4. 复现测试镜像：

```bash
python3 deploy/patch_boot_logo.py \
  --src firmware/ok3576_boot_p3_factory.img \
  --logo firmware/i77_logo.bmp \
  --out firmware/ok3576_boot_p3_i77_test.img
python3 deploy/patch_boot_logo.py --verify firmware/ok3576_boot_p3_i77_test.img
```

5. 校验（在 PC 或板端）：

```bash
cd firmware && sha256sum -c sha256sums.txt
```
