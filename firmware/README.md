# 固件镜像（测试镜像必含）

本目录提供 **真实可在 OK3576-C V1.2 上烧录并已实机验证** 的 boot 分区（p3）镜像。

| 文件 | 大小 | 说明 |
|---|---|---|
| `ok3576_boot_p3_i77_test.img` | 64 MiB | **测试镜像（推荐）**：出厂 boot 分区 + I77 开机 Logo，实机验证启动正常（sha256 `3918c3ee...`） |
| `ok3576_hud_i77_v1.2.0.tar.gz` | 33 KiB | **HUD v1.2.0 固件包**：亮白 Apple 风格 8pt 网格 + `Author: I77` + CPU/GPU 负载 + CAM1 1600×896 圆角预览 + 列表滚动 + 触摸鬼触修复 + 相机 IQ 修复脚本；含板端已编译的 ARM64 `cam_display` 二进制与 `gui.py`（sha256 `999deb88...`） |
| `ok3576_boot_p3_factory.img` | 64 MiB | **出厂原版备份**：用于回滚 / 生成自定义 Logo 镜像 |
| `door_lock_esp32s3.bin` | 1.6 MiB (1,646,464 B) | **ESP32-S3 Matter 门锁固件**：esp-matter `door_lock` 示例编译产物（TEST_PRODUCT，Wi-Fi + DoorLock cluster 257，开锁后约 5 秒自动落锁，sha256 `853f36ce...`） |
| `i77_logo.bmp` | 360054 B | 400×300 24bpp 开机 Logo（同时用于 U-Boot 与内核阶段） |
| `sha256sums.txt` | - | 校验清单 |

## 获取最新 v1.2.0 HUD：两种方法，二选一即可

`ok3576_boot_p3_i77_test.img` 只是 boot p3 分区镜像（U-Boot/kernel/Logo），**不含用户空间 HUD**。要让新板子直接跑到最新 v1.2.0 界面，烧完 boot p3 镜像后，下面两种方法**任选其一，不要重复操作**：

**方法一（推荐）：直接安装预编译 HUD 固件包**（无需在板端编译）
```bash
tar -xzf firmware/ok3576_hud_i77_v1.2.0.tar.gz -C /tmp/ok3576_hud
cd /tmp/ok3576_hud && ./install_hud.sh
```
包内 `cam_display` 为板端已验证的 ARM64 aarch64 ELF 二进制（含 XShape 圆角、3x3 盒式降采样、首屏 30 帧预热、暗部抬升、等比铺满），`install_hud.sh` 会自动备份旧文件、校验 SHA256、清理占用中的预览进程并重启 `ha-gui.service`。

> **相机 IQ 说明**：`install_hud.sh` 会调用 `camera-iq-fix.sh`（幂等）把 OV13855 的 IQ 切到手动白平衡 `[2.13, 1, 1, 1.44]`（原厂 AWB 在无白点场景会锁在初始增益导致首屏偏绿），原 IQ 备份在 `/userdata/backup/iq/ov13855_CMK-OT2016-FV1_default.json.orig`。全量部署 `deploy/install.sh` 也会自动应用该修正（`deploy/scripts/camera-iq-fix.sh`）。HUD 以 1600×896（64 对齐，满足 RKISP 驱动要求）取流，避免 496×278 触发 `not support, should be 64 aligned` 与 3A stats invalid。

**方法二：从源码在板端编译安装**（适合需要自行修改源码的场景）
```bash
cd src/hud && make && cp cam_display gui.py /userdata/ha-gui/
chmod 755 /userdata/ha-gui/cam_display
systemctl restart ha-gui.service
```
也可按 `docs/02_手动部署指南.md` 走 `deploy/install.sh` 全量部署；两种方式得到的 HUD 功能一致。

## ESP32-S3 门锁固件烧录（可选，部署主板不需要）

⚠️ **风险提醒**：烧录会擦写门锁 flash，请先确认芯片型号与分区布局，并备份原有固件/NVS 凭据，
否则已配网的 Matter 凭据会丢失，需要重新配网。

```bash
# 需安装 esptool（Python）
python3 -m pip install esptool
# 读取芯片信息确认 ESP32-S3
esptool.py --port <LOCK_SERIAL_PORT> chip_id
# 烧录（应用偏移以原工程分区表为准，esp-matter door_lock 通常为 0x10000）
esptool.py --chip esp32s3 --port <LOCK_SERIAL_PORT> write_flash 0x10000 \
  firmware/door_lock_esp32s3.bin
```

配网后门锁作为 Matter 配件接入 `matter-server`，HUD 通过 node 1 / ep 1 / cluster 257 控制；
PIN 凭据由 `SetCredential` 写入（见 `src/esp32_matter_lock/README.md`）。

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
