# OK3576-C HA + Matter SDK

> **一句话简介**：面向飞凌 OK3576-C（RK3576）裸机 / 桌面版 Linux 的开源智能家居 SDK —— Home Assistant + Matter 门锁 + 7 寸触摸 HUD + CAM1 预览，含完整源码包、实机测试固件、ESP32-S3 门锁固件、一键部署脚本与脱敏测试视频。

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Platform: RK3576 / ARM64](https://img.shields.io/badge/Platform-RK3576%20%7C%20ARM64-orange.svg)](docs/01_硬件与前置条件.md)
[![Home Assistant 2026.12.3](https://img.shields.io/badge/Home%20Assistant-2026.12.3-41bdf5.svg)](src/ha-core-2026.12.3-src.tar.gz)
[![Matter Server 8.1.2](https://img.shields.io/badge/Matter%20Server-8.1.2-00bcd4.svg)](src/ha-matter-server-8.1.2-src.tar.gz)
[![Gitee](https://img.shields.io/badge/Gitee-yuanlongqi%2Fok3576__2__32__-ha__-matter__-sdk-c71d36.svg)](https://gitee.com/yuanlongqi/ok3576_2_32_-ha_-matter_-sdk)
[![Audit: Passed](https://img.shields.io/badge/Audit-Passed%20%7C%205248fd5-brightgreen.svg)](docs/审核结论_一页版.md)

Author: I77

**关键词 / Topics**：`Home Assistant` · `Matter` · `RK3576` · `OK3576-C` · `ESP32-S3` · `智能家居` · `嵌入式Linux` · `Ubuntu 24.04` · `触摸屏 HUD` · `智能门锁` · `开源固件` · `AI 协助部署`

**项目主页 / 文档入口**：[Gitee 仓库](https://gitee.com/yuanlongqi/ok3576_2_32_-ha_-matter_-sdk) · [新手部署](docs/02_手动部署指南.md) · [AI 协助部署](docs/03_AI协助部署指南.md) · [审核结论一页版](docs/审核结论_一页版.md)

> 目标是：**新手拿到即可手动部署，或直接把本仓库交给 AI 协助部署**；所有配置参数化，不含作者真实 IP、自定义端口、Wi-Fi 口令与 PIN。

---

## 1. 这套资料包里有什么

| 目录 | 内容 |
|---|---|
| `firmware/` | **实机验证过的测试固件镜像**：`ok3576_boot_p3_i77_test.img`（64 MiB，I77 开机 Logo）+ 出厂原版 `ok3576_boot_p3_factory.img` + **ESP32-S3 Matter 门锁固件 `door_lock_esp32s3.bin`（1.6 MiB）** + **HUD 应用层固件包 `ok3576_hud_i77_v1.2.0.tar.gz`**（含已编译 ARM64 `cam_display`、`gui.py`、`install_hud.sh`、`camera-iq-fix.sh`）+ Logo + 校验清单 |
| `src/ha-matter-server/` | **Home Assistant Matter Server 8.1.2 完整源码**（python-matter-server，Apache-2.0） |
| `src/ha-core-2026.12.3-src.tar.gz` | **Home Assistant Core 2026.12.3 完整源码包**（35 MiB / 31337 文件，Apache-2.0；与板端 `/userdata/ha-rootfs/usr/src/homeassistant` 同版本 tag `88cf139e`） |
| `src/ha-matter-server-8.1.2-src.tar.gz` | **python-matter-server 8.1.2 完整源码包**（237 KiB / 151 文件，Apache-2.0；同时保留 `src/ha-matter-server/` 便于 pip 直接安装） |
| `src/hud/` | 板端 1024×600 Tkinter 触摸 HUD `gui.py` + 原生 C X11/MIT-SHM 摄像头预览 `cam_display.c` + Makefile |
| `src/esp-matter-sdk-src.tar.gz` | **Espressif esp-matter SDK 源码包**（39 MiB / 6,613 文件，含 connectedhomeip 子模块，commit `59574f3f`，Apache-2.0） |
| `src/esp32_matter_lock/` | ESP32-S3 Matter Door Lock 端参考源码（Espressif esp-matter，CC0） |
| `deploy/` | 一键安装 `install.sh`、回滚 `rollback.sh`、卸载 `uninstall.sh`、systemd 单元、启动脚本、HA 自动化、Docker 兼容配置、FIT Logo 补丁工具 |
| `tools/` | PC 端 SSH/串口/诊断/抓屏辅助脚本（均通过环境变量配置，无硬编码地址） |
| `tests/` | 板端自检 `smoke_test.sh`、固件 FIT/RSCE 校验 `verify_image.py` |
| `demos/` | **7 段已脱敏实机验收视频**（仅 MP4，无截图；含亮白墨水屏全链路验收、HUD 与 HA 安全页双向联动） |
| `docs/` | 新手手动部署、AI 协助部署、固件烧录与回滚、排障手册、验收清单、架构说明 |

## 2. 硬件与软件基线

- 开发板：Forlinx OK3576-C V1.2（RK3576，4×A72 + 4×A53，6 TOPS NPU，2GB LPDDR4 + eMMC）
- 系统：出厂 Ubuntu 24.04.2 LTS / Linux 6.1.84 aarch64（Debian 系）
- 屏幕：7" MIPI 1024×600，触摸 `edt-ft5x06`（`/dev/input/event5`）
- 摄像头：**CAM1 / OV13855**（MIPI 4-lane，13MP RAW10@30fps）；CAM5 默认 OV5645，不支持 OV13855
- 服务栈：HA 2026.12.3（chroot 运行）+ python-matter-server 8.1.2 + Tk HUD + Xorg(-dpms) + 原生 C 预览
- 开源协议：**Apache License 2.0**（第三方组件声明见 `NOTICE`）

## 3. 三步快速开始

### 步骤 1：准备参数（本地，勿提交）

```bash
cp deploy/config/board.env.example deploy/config/board.env
# 编辑 board.env，填写 <BOARD_IP>、<BOARD_PASSWORD>、<WIFI_SSID>、<YOUR_PIN> 等
```

### 步骤 2：部署到板端

```bash
# 方式 A：板端直接执行（把本仓库拷贝到 /userdata/ok3576-sdk）
cd /userdata/ok3576-sdk && bash deploy/install.sh

# 方式 B：PC 端 SSH 执行（Debian/Ubuntu PC；RHEL 系同样用 ssh/scp）
BOARD_HOST=<BOARD_IP> BOARD_USER=root python3 tools/board_ssh.py \
  "cd /userdata/ok3576-sdk && bash deploy/install.sh"

# 方式 C：仅更新应用层 HUD 与相机 IQ（使用预编译固件包，免编译）
scp firmware/ok3576_hud_i77_v1.2.0.tar.gz root@<BOARD_IP>:/tmp/
ssh root@<BOARD_IP> "mkdir -p /tmp/ok3576_hud && tar -xzf /tmp/ok3576_hud_i77_v1.2.0.tar.gz -C /tmp/ok3576_hud && cd /tmp/ok3576_hud && ./install_hud.sh"
```

> 方式 C 与全量部署可二选一，详见 `firmware/README.md`：`install_hud.sh` 自动备份旧文件、校验 SHA256、停 `ha-gui` 并清理预览进程后替换文件，调用 `camera-iq-fix.sh` 修正 OV13855 白平衡，完成后重启 `ha-gui.service`。

> ⚠️ **风险提醒**：`install.sh` 会写入 `/usr/local/bin`、`/etc/systemd/system` 并重启服务；执行前自动备份到 `/userdata/ok3576-sdk-backup/<时间戳>/`，回滚见 `deploy/rollback.sh`。
> 烧录 p3 分区属于不可逆操作，务必先读 `docs/04_固件烧录与回滚.md`。

### 步骤 3：验收

```bash
sha256sum -c SHA256SUMS.txt     # 校验固件、源码包与演示视频完整性
bash tests/smoke_test.sh
python3 tests/verify_image.py
```

对照 `demos/` 视频和 `docs/06_验收清单.md` 确认 HUD、Matter 门锁、CAM1 预览正常。

## 4. 文档导航

- [00_新手部署总览](docs/00_新手部署总览.md) —— 选择部署路径、时间线、常见坑
- [01_硬件与前置条件](docs/01_硬件与前置条件.md)
- [02_手动部署指南](docs/02_手动部署指南.md) —— 逐条命令 + 配置片段 + 验证
- [03_AI协助部署指南](docs/03_AI协助部署指南.md) —— 可直接复制给 AI 的任务 Prompt
- [04_固件烧录与回滚](docs/04_固件烧录与回滚.md) —— ⚠️ 含备份/dd/验签说明
- [05_故障排查手册](docs/05_故障排查手册.md) —— 实机踩坑根因与修复
- [06_验收清单](docs/06_验收清单.md)
- [07_Matter启动优化](docs/07_Matter启动优化.md) —— 跳过 DCL 50s 拉取，初始化 78s → 16s
- [ARCHITECTURE](docs/ARCHITECTURE.md) —— 启动链路与数据流
- [审核结论（一页版）](docs/审核结论_一页版.md) —— 团队同步用（另有可打印 [HTML 版](docs/审核结论_一页版.html)）
- [Gitee 仓库设置建议](docs/Gitee仓库设置建议.md) —— 简介 / 标签 / 主页等网页字段
- [贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md) · [行为准则](CODE_OF_CONDUCT.md) · [引用信息](CITATION.cff)

## 5. 推送到 Gitee

本仓库已配置远端：

```bash
git remote -v
# origin  git@gitee.com:yuanlongqi/ok3576_2_32_-ha_-matter_-sdk.git (fetch/push)

git add . && git commit -m "feat: OK3576-C HA Matter SDK 完整资料包"
git push -u origin main
```

> 若本机未配置 Gitee SSH 密钥，请先 `ssh-keygen` 并在 Gitee 账户添加公钥；大文件（两个 64 MiB 镜像）上传较慢，可选启用 Gitee LFS 或仅保留 `ok3576_boot_p3_i77_test.img`。

## 6. 协议与致谢

本项目采用 [Apache License 2.0](LICENSE)。上游依赖与许可证见 [NOTICE](NOTICE)。
