# Changelog

## 1.2.0 (2026-12-30)

### HUD 界面与交互
- 亮白墨水屏主题 + Apple 8pt 网格重排三页（设备卡片 / 门锁详情 / CAM1 预览），高对比卡片、分页箭头收至底部居中
- 顶部状态栏单行：`OK3576-C`、`Author: I77`、HA / MATTER 状态点（实心=在线、空心圆环=离线、闪烁黑点=准备中，无文字）、`LOAD · CPU% · GPU%`、`WLAN`
- GPU 占用改读 `/sys/kernel/debug/mali0/dvfs_utilization` 差值，真实反映 Mali-G52 负载；Xorg 已启用 glamor GPU 绘制
- CAM1 取景框圆角（XShape）等比铺满；EVENT LOG（缓冲 60 条）与 MATTER DEVICES 支持卡片内上下滑滚动
- 隐藏非当前页图层提速（`set_page` 21~46ms → 5~6ms），字体/时间缓存，窗口操作更流畅

### 触摸修复
- 触摸独立线程 `touch_reader_loop` + `pending` 半帧缓冲跨 read 拼帧，解决 evdev 半帧截断丢触摸
- `EVIOCGABS` 坐标种子 + 坐标缓存，修复内核过滤重复坐标导致新触点无 x/y
- 去除 BTN_TOUCH 误杀、鬼点坐标黑名单、45px 轨迹连续性、空闲缓冲清理，解决详情页/列表滑动卡死与停留后卡顿

### CAM1 摄像头根因修复
- 取流分辨率改为 1600×896（64 对齐），解决 496×278 触发 RKISP `should be 64 aligned` 导致 3A stats invalid、首屏发暗偏色
- 启动顺序：等待 `rkaiq_3A` 日志 `wait stream start event` 后再开流；`_cam_starting` 防重入
- 新增 `deploy/scripts/camera-iq-fix.sh`（幂等）：将 OV13855 IQ 切为手动白平衡 `manual_wbgain=[2.13,1,1,1.44]`，解决无白点场景 AWB 锁增益导致首屏偏绿；原 IQ 备份至 `/userdata/backup/iq/`
- `cam_display.c`：1600×896 → 584×328 3×3 盒式降采样去噪抗混叠、首屏 30 帧预热、暗部抬升、关闭显示端 WB 补偿
- 预览进程自愈：启动前清理孤儿 `cam_display` / `v4l2-ctl`，`cam_check_loop` 1s 检查存活并自动重启

### 应用层固件包
- 新增 `firmware/ok3576_hud_i77_v1.2.0.tar.gz`（sha256 `999deb88...`）：含 `gui.py`、已编译 ARM64 `cam_display`、`cam_display.c`、`config.json`、`install_hud.sh`、`camera-iq-fix.sh`、`SHA256SUMS`
- `install_hud.sh` 先停 `ha-gui` 并清理预览进程再替换文件（规避 Text file busy），备份旧文件、校验 SHA256、自动调用 `camera-iq-fix.sh` 并重启服务；`deploy/install.sh` 同步自动应用相机 IQ 修正

### 验收视频与文档
- 新增 `demos/06_全链路验收_亮白墨水屏_GPU_I77.mp4`（43.6s）与 `demos/07_HUD与HA安全页双向联动验收.mp4`（58.88s，2048×600 双屏：浏览器开锁/上锁→HUD 同步，HUD 操作→HA 卡片与活动日志同步；地址栏/用户名已脱敏）
- `firmware/README.md` 补充 HUD 固件包两种安装方法（预编译包 / 源码编译二选一），`SHA256SUMS.txt` 全量校验通过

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
