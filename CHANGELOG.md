# Changelog

## 1.0.0 (2026-12-29)

- 首次从 OK3576-C V1.2 实机工程抽离完整可部署资料包
- 包含实机验证通过 boot p3 测试镜像（I77 Logo，sha256 `3918c3ee...`）、出厂原版备份，以及 ESP32-S3 Matter 门锁固件 `door_lock_esp32s3.bin`（1.6 MiB，sha256 `853f36ce...`）
- 包含 python-matter-server 8.1.2 完整源码（151 文件，237 KiB 压缩包）与 HA Core 2026.12.3 完整源码包（31337 文件 / 228.9 MiB，压缩后 35 MiB，与板端 `/userdata/ha-rootfs/usr/src/homeassistant` 同版本）
- 适配裸机/桌面版 Linux 上官方 HA 容器镜像解包 chroot 的运行形态
- 包含 HUD（Tkinter + 原生 C X11 MIT-SHM 摄像头预览）、ESP32-S3 Matter 门锁参考源码与固件，以及 esp-matter SDK 源码包（39 MiB / 6613 文件，commit `59574f3f`）
- 提供幂等安装/回滚/卸载脚本、systemd 单元、HA 自动化、固件补丁工具与自检脚本
- 提供 5 段已脱敏实机演示视频（不含截图）
- 全仓库脱敏：不含真实 IP、自定义端口、Wi-Fi 凭据、PIN、主机名与个人信息
- 新增可选 Matter 启动优化脚本 startup-tune.sh（跳过 DCL 50s 拉取、PAA 缓存 30 天、通用 wait-net、收紧 WS 监听；冷启动初始化 110s → 37s）
- HUD 增加开机 3s 触摸宽限期，屏蔽触摸驱动残留事件，确保开机默认停在设备卡片页
- `cam_display.c` 增加自适应灰世界白平衡补偿，解决 CAM1 冷启动单调绿场景 AWB 误判偏绿（2s 收敛，帧率不变）
- 开源协议：Apache License 2.0
