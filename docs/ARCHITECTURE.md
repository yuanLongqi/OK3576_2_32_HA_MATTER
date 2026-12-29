# 系统架构与启动链路

## 1. 分层架构

```text
┌──────────────────────────────────────────────────────────────┐
│ 显示交互层  Xorg(:0, -dpms) + Tk HUD gui.py (1024x600)       │
│   · 直读 /dev/input/event5 (ft5x06 MT-B, 过滤顶部鬼触)        │
│   · 卡片页 / 详情页 / 门锁开关 / 设备左右滑 / 上下滑           │
│   · CAM1 预览：cam_display.c (X11 MIT-SHM 30fps)             │
└───────────────┬──────────────────────────┬───────────────────┘
                │ WebSocket + REST         │ v4l2-ctl -> FIFO
┌───────────────▼──────────────┐  ┌────────▼───────────────────┐
│ Matter 控制层                │  │ 摄像头层                   │
│ python-matter-server 8.1.2   │  │ CAM1 OV13855 (i2c-3 @0x36)│
│ /userdata/matter-venv        │  │ rkaiq_3A + rkcif + rkisp   │
│ ws://127.0.0.1:<WS_PORT>/ws  │  │ /dev/video-camera0         │
└───────────────┬──────────────┘  └────────────────────────────┘
                │ Matter over Wi-Fi (mDNS/CASE)
┌───────────────▼──────────────┐  ┌────────────────────────────┐
│ HA 2026.12.3 (chroot)        │  │ ESP32 Matter Door Lock     │
│ /userdata/ha-rootfs          │  │ node 1 / ep 1 / cluster 257│
│ /usr/src/homeassistant       │  │ PIN 凭据 / 5s 自动落锁     │
│ (官方容器解包完整 HA Core)    │  │                            │
└──────────────────────────────┘  └────────────────────────────┘
```

## 2. 开机启动顺序

```text
multi-user.target
 ├─ ha-net-boot.service        (非阻塞：rfkill unblock + nmcli radio on + dev connect)
 ├─ network-online.target
 ├─ ha-xorg.service            (Xorg :0 -dpms)
 ├─ matter-server.service      (wait-net.sh -> matter-start.sh -> matter-server 8.1.2)
 ├─ homeassistant-chroot.service (wait-net.sh -> unshare -pf --mount-proc chroot /init)
 ├─ ha-gui.service             (ha-gui-start.sh: xset s off -dpms -> gui.py)
 └─ ha-wifi-watch.timer        (每 60s Wi-Fi 看门狗)
```

关键顺序约束：**网络必须先于 Matter 与 HA 初始化**，否则 zeroconf/ssdp/mDNS 订阅失败，门锁显示离线。

## 3. 目录映射（PC 资料包 -> 板端）

| 资料包 | 板端 |
|---|---|
| `firmware/ok3576_boot_p3_i77_test.img` | `/dev/mmcblk2p3`（需备份后 dd） |
| `src/hud/gui.py`, `cam_display.c` | `/userdata/ha-gui/` |
| `src/ha-matter-server/` | pip 安装至 `/userdata/matter-venv` |
| `src/ha-core-2026.12.3-src.tar.gz`（完整 HA Core 2026.12.3） | HA chroot 内 `/userdata/ha-rootfs/usr/src/homeassistant/`（默认不同步，设 `SYNC_HA_CORE=1` 解包） |
| `src/ha-matter-server-8.1.2-src.tar.gz` | 与 `src/ha-matter-server/` 同源，pip 安装至 `/userdata/matter-venv` |
| `deploy/scripts/*.sh` | `/usr/local/bin/` |
| `deploy/systemd/*` | `/etc/systemd/system/` |
| `deploy/config/daemon.json` | `/etc/docker/daemon.json` |
| `deploy/homeassistant/*` | `/userdata/homeassistant/`（合并，先备份） |

## 4. 锁控制命令链路

HUD `send_cmd(node, ep, 257, 'UnlockDoor'/'LockDoor', {'PINCode': PIN_B64}, timed=True)`：
- `PINCode` = PIN 的 base64 编码
- `timed_request_timeout_ms=10000`、`interaction_timeout_ms=10000`
- 按下即触发 + 0.9s 防抖 + 指令超时 5s + 冷却 1.2s
- `derive()` 统一记录 LOCKSTATE 变更；`LockState=0` 超 12s → STALE 状态允许补发 LockDoor

## 5. 性能基线（实机实测）

- 开机耗时：约 6.5~6.9s（优化前 28.9s）
- HUD 空闲：约 2~4% 单核，RSS ~50MB
- CAM1 预览：cam_display 9% + v4l2-ctl 2% + HUD 2.5% + Xorg 16%（单核口径），稳定 28.8~30fps
- journald：volatile 32M，不落盘
