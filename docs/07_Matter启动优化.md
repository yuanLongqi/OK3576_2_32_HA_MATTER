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
