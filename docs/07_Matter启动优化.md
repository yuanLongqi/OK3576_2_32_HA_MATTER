# 07 Matter / HA 启动耗时优化

> 本优化为可选脚本，不修改仓库内上游源码包；执行前自动备份所有被修改文件。

## 1. 实机诊断（优化前，重启到门锁可用约 100s）

| 时间段 | 耗时 | 根因 |
|---|---|---|
| 13:22:06 → 13:22:33 | **27s** | 板端 `wait-net.sh` 硬编码 `inet 192.`，非 192 网段空等 25s；unit 依赖 `network-online.target` 又加 ~5s |
| 13:22:34 → 13:23:24 | **50s** | `vendor_info.py` 无条件同步拉取 `https://on.dcl.csa-iot.org/dcl/vendorinfo/vendors`（无超时），而本地已缓存 930 条厂商名 |
| 2026-12-30 冷启动 09:32:55 → 09:34:11 | **76s** | `paa_certificates.py` 的 `.version` 缓存仅 24h，过期后串行拉取 DCL 73 张 + Git 2 张 PAA 根证书（无超时） |
| 09:34:11 → 09:35:49 | 98s | ESP32 门锁 mDNS 发现 / CASE 建链与订阅（设备侧 + 周边 AP 干扰） |

## 2. 执行（板端 root）

```bash
bash deploy/scripts/startup-tune.sh
systemctl restart matter-server.service
```

脚本做五件事（全部备份为 `*.bak_tune_<时间戳>`，幂等）：
1. 给 venv 内 `vendor_info.py` 打缓存补丁：本地已有 >100 条厂商信息时跳过在线拉取，并给首次拉取加 5s 超时；
2. 给 `paa_certificates.py` 打缓存补丁：PAA 根证书缓存有效期 24h → 30 天，并给 DCL/Git 请求加 5s 超时；应用时刷新 `.version` 时间戳；
3. 替换 `wait-net.sh` 为通用全局 IPv4 检测（0.2s 轮询，不硬编码网段）；
4. 去掉 `matter-server.service` / `homeassistant-chroot.service` 中非必要的 `network-online.target` 依赖；
5. `matter-start.sh` 加 `--listen-address 127.0.0.1`，收紧无鉴权的 Matter WebSocket（原本监听 `0.0.0.0:5580`）。

## 3. 实测结果

- 服务重启 → `Skip fetching vendor info (cached 932 vendors)` + `Matter Server successfully initialized`：**78s → 16s**（2026-12-29 16:19 实测）；
- 冷启动（2026-12-30 09:40:49 上电）：`Skip fetching certificates (already fetched within the last 30d)` 与 `Skip fetching vendor info` 双双命中，**Matter Server 初始化 110s → 37s**（+37.4s），PAA 76s 阻塞消除；
- `127.0.0.1:5580` 仅本地监听；门锁 mDNS 发现与订阅正常；
- 剩余耗时为 ESP32 门锁 mDNS/CASE 建链（设备侧与周边 AP 干扰），建议给门锁分配固定 DHCP 租约。

## 3b. HUD 开机默认页（2026-12-30）

现象：开机瞬间 `/dev/input/event5` 上报残留触点（如 `74,219`），命中 overview 的 `device` 热区，导致 `set_page('overview')` 后同一秒立刻 `set_page('cam')`，直接显示 CAM1 详情页。

修复（`src/hud/gui.py`）：
1. `touch_reader_loop()` 启动后 3 秒内丢弃触摸缓冲，屏蔽驱动残留/鬼触；
2. `set_page('overview')` 后清空 `state['touches']`，防止初始化期间排队事件被消费。

实测：冷启动 `/tmp/gui_perf.log` 只有一行 `set_page overview`，抓屏确认停在设备卡片页。

## 3c. CAM1 冷启动偏绿 / 快速白平衡补偿（2026-12-30）

现象：冷启动进 CAM1 详情页，画面发黄绿，有物体扫过才恢复。

实验结论：
- 原始 SDK 组件（`rkaiq_3A_server`、`ov13855_CMK-OT2016-FV1_default.json`、`ov13855 3-0036` 驱动）均未改动；
- AWB 实际**快速收敛（1 秒内）**，但单调绿场景使其把绿色误判为白点，色度均值 `U=114 / V=106`（中性应为 128/128），导致原始 NV12 帧 RGB `[55,143,84]` 偏绿；
- 1280×720 / 512×288 / 496×278 原始帧色彩一致，排除分辨率与 64 对齐告警；流运行中重启 3A 无效（卡在 `wait stream start event`），停流重启反而更绿。

修复（`src/hud/cam_display.c`）：在 NV12→XRGB 转换前按 UV 均值做**自适应灰世界色度补偿**，限幅 ±32，每帧 1/8 平滑（约 0.5s 收敛），AWB 正常时自动归零。不改 ISP/IQ、不碰 3A 服务。

实测：RGB 从 `[55,143,84]` → `[87.7,95.2,95.5]`（2 秒内收敛），`cam_display` 保持 28.9~30fps；编译命令 `gcc -O3 -o /userdata/ha-gui/cam_display src/hud/cam_display.c -lX11 -lXext`，原二进制备份为 `cam_display.bak_wb_<时间戳>`。

## 3d. 触摸线程实时事件流 + Mali-G52 GPU 绘制验证（2026-12-30）

**触摸线程实时流**：`touch_reader_loop` 独立线程直读 `/dev/input/event5`，除手势队列 `state['touches']` 外新增：
- `state['touch_stream']`（deque maxlen=200）：逐帧真实触点坐标与手势；
- `state['touch_rate']`：每秒原始事件速率；
- `OK3576_TOUCH_STREAM=1`（已在 `ha-gui.service` 配置）时实时落盘 `/tmp/gui_touch_stream.log`；业务事件继续由 `add_event()` 写 `/tmp/gui_events.log`。

同时修复 `slots` 跨帧累积与 `active` 超时，并加开机 3s 宽限期；`drain_touches` 从 60ms 降到 20ms。

⚠️ ft5x06 硬件鬼触复发时（87 中断/s、~350 事件/s 残缺帧）软件无法复位，需 `reboot` 复位芯片（中断归 `0/2s` 后四方向滑动实测全部生效）。

**GPU 绘制验证**：Xorg 已启用 glamor on Mali-G52（`/var/log/Xorg.0.log`），`LD_PRELOAD=/lib/aarch64-linux-gnu/libmali-hook.so` 下 `eglinfo -B` 为 `OpenGL ES 3.2 / Mali-G52`；`glxinfo` 显示 llvmpipe 仅因 shell 未加载 Mali hook。
- `tools/gpu_probe.c`：EGL X11 + GLES3 绘制 1024×600，`180 帧 / 3.360s / 53.6 FPS`；
- `src/hud/cam_display_gpu.c`：EGL/GLES2 着色器版摄像头预览，接口与 `cam_display.c` 一致，实测 `28.8fps`、CPU 6.6%（原 CPU 版 9.0%）；白平衡着色器尚需校准（当前偏紫），**未替换默认 `cam_display`**。

## 3e. 顶部 CPU 负载 + 墨水屏主题（Apple 流体界面设计指南，2026-12-30）

按已安装的 `apple-design`（Apple流体界面设计指南）八大原则落地：
- **目的性 / 简洁**：顶部状态栏新增 `/proc/loadavg` 1/5 分钟负载（`LOAD 0.33/0.28  CPU 5%`），与 `CPU 42°C` 分行对齐、留白不重叠；移除网格线与扫描线动画（减弱动效），降低视觉噪声；
- **高对比无障碍 / 文字活力**：默认主题切为 `OK3576_HUD_THEME=eink` 电子墨水模拟（暖白纸底 `#f2efe8` + 深墨字 `#1c1b18` + 低饱和墨绿/墨红/墨琥珀状态色，Kaleido 3 风格）；状态同时用文字（已锁定/动作中/离线）与颜色双重表达；
- **即时响应**：触摸按下即 ripple，手势队列 20ms 消费；
- **回退**：`OK3576_HUD_THEME=dark` 可切回原深色霓虹主题，代码内色值全部语义化（`HEAD_LINE` / `DARK_1..6` / `TRACK_BG` / `KNOB` 等 57 处）。

**苹果设计美感精修**（按 `apple-design` 八大原则）：
- 卡片由切角改为连续曲率圆角（8 段圆弧近似 squircle，r=18），叠加柔和纸影 + 1px hairline，移除赛博角标；
- 全局比例字体 `Noto Sans`（替代等宽 mono），时间用 48pt 轻字重、数值 11pt bold、标签 9pt，光学字号层级清晰；
- 遥测进度条改为 5px 圆头细线（`capstyle=ROUND`），开关锁胶囊改低饱和墨绿 `#3d5c48`；
- 触摸弹簧参数对齐 Apple 普通 UI：damping=1.0、response=0.3s（按下即 ripple，临界阻尼无弹跳）。

## 4. 回滚

```bash
cp -a /usr/local/bin/wait-net.sh.bak_tune_<时间戳> /usr/local/bin/wait-net.sh
cp -a /usr/local/bin/matter-start.sh.bak_tune_<时间戳> /usr/local/bin/matter-start.sh
cp -a /etc/systemd/system/matter-server.service.bak_tune_<时间戳> /etc/systemd/system/matter-server.service
cp -a /etc/systemd/system/homeassistant-chroot.service.bak_tune_<时间戳> /etc/systemd/system/homeassistant-chroot.service
cp -a /userdata/matter-venv/lib/python3.12/site-packages/matter_server/server/vendor_info.py.bak_tune_<时间戳> \
      /userdata/matter-venv/lib/python3.12/site-packages/matter_server/server/vendor_info.py
cp -a /userdata/matter-venv/lib/python3.12/site-packages/matter_server/server/helpers/paa_certificates.py.bak_tune_<时间戳> \
      /userdata/matter-venv/lib/python3.12/site-packages/matter_server/server/helpers/paa_certificates.py
systemctl daemon-reload && systemctl restart matter-server.service
```
