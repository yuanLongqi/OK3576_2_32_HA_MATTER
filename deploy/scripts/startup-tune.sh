#!/usr/bin/env bash
# ============================================================
# OK3576-C Matter / HA 启动耗时优化（幂等，带备份与回滚）
# 在板端以 root 运行：bash deploy/scripts/startup-tune.sh
#
# 根因（实机日志 2026-12-29）：
#   1) vendor_info.py 无条件同步拉取 DCL（on.dcl.csa-iot.org）耗时 50s，
#      但本地已缓存 930 条厂商信息，且厂商名仅用于展示、不影响配网与控制；
#   2) 板端 wait-net.sh 硬编码 "inet 192."，非 192 网段会空等 25s；
#   3) unit 依赖 network-online.target，额外拖慢 ~5s；
#   4) matter-server 默认监听 0.0.0.0:5580（无鉴权 WS），应收紧为 127.0.0.1。
#
# 回滚：所有被修改文件备份为 *.bak_tune_<时间戳>，直接 cp 回并 systemctl daemon-reload。
# ============================================================
set -euo pipefail
TS="$(date +%Y%m%d_%H%M%S)"
VENV="/userdata/matter-venv"
VI="$VENV/lib/python3.12/site-packages/matter_server/server/vendor_info.py"
PAA="$VENV/lib/python3.12/site-packages/matter_server/server/helpers/paa_certificates.py"
PAA_VER="$VENV/lib/python3.12/site-packages/credentials/development/paa-root-certs/.version"

backup() {
    [ -f "$1" ] || return 0
    [ -f "$1.bak_tune_$TS" ] || cp -a "$1" "$1.bak_tune_$TS"
    echo "[backup] $1 -> $1.bak_tune_$TS"
}

echo "=== 1) 备份原文件 ==="
backup "$VI"
backup "$PAA"
backup /usr/local/bin/wait-net.sh
backup /usr/local/bin/matter-start.sh
backup /etc/systemd/system/matter-server.service
backup /etc/systemd/system/homeassistant-chroot.service

echo "=== 2) 给 vendor_info.py 打缓存补丁（仅当未打过）==="
if [ -f "$VI" ] && ! grep -q "OK3576_CACHE_SKIP" "$VI"; then
    python3 - "$VI" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding='utf-8').read()
old = '    async def _fetch_vendors(self) -> None:\n        """Fetch the vendor names from the CSA."""\n'
new = ('    async def _fetch_vendors(self) -> None:\n'
       '        """Fetch the vendor names from the CSA."""\n'
       '        # OK3576_CACHE_SKIP: 本地已有缓存时跳过在线拉取，避免启动时阻塞 50s\n'
       '        if len(self._data) > 100:\n'
       '            LOGGER.info("Skip fetching vendor info (cached %s vendors).", len(self._data))\n'
       '            return\n')
assert old in s, "未匹配 _fetch_vendors 函数头"
s = s.replace(old, new, 1)
s = s.replace('async with ClientSession(raise_for_status=True) as session:',
              'async with ClientSession(raise_for_status=True, timeout=5) as session:', 1)
open(p, 'w', encoding='utf-8').write(s)
print('[patch] vendor_info.py 已加缓存跳过与 5s 超时')
PY
else
    echo "[skip] vendor_info.py 已优化或不存在"
fi

echo "=== 2b) 给 paa_certificates.py 打 30 天缓存补丁 + 5s 超时（仅当未打过）==="
if [ -f "$PAA" ] && ! grep -q "OK3576_PAA_CACHE_30D" "$PAA"; then
    python3 - "$PAA" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding='utf-8').read()
old = ('    if last_fetch and last_fetch > datetime.now(tz=UTC) - timedelta(days=1):\n'
       '        LOGGER.info("Skip fetching certificates (already fetched within the last 24h).")')
new = ('    # OK3576_PAA_CACHE_30D: PAA 根证书极少变动，缓存 30 天有效，避免冷启动阻塞 76s\n'
       '    if last_fetch and last_fetch > datetime.now(tz=UTC) - timedelta(days=30):\n'
       '        LOGGER.info("Skip fetching certificates (already fetched within the last 30d).")')
assert old in s, "未匹配 fetch_certificates 的 24h 缓存判断"
s = s.replace(old, new, 1)
s = s.replace('ClientSession(raise_for_status=True)',
              'ClientSession(raise_for_status=True, timeout=5)')
open(p, 'w', encoding='utf-8').write(s)
print('[patch] paa_certificates.py 已改为 30 天缓存 + 5s 超时')
PY
else
    echo "[skip] paa_certificates.py 已优化或不存在"
fi
# 首次应用时刷新缓存标记，避免立刻再触发一次全量拉取
if [ -f "$PAA_VER" ] && [ -f "$PAA" ] && grep -q "OK3576_PAA_CACHE_30D" "$PAA"; then
    touch "$PAA_VER"
    echo "[cache] 已刷新 PAA .version 时间戳"
fi

echo "=== 3) 替换 wait-net.sh（通用 IPv4，去掉硬编码 192. 网段）==="
cat > /usr/local/bin/wait-net.sh <<'EOF'
#!/bin/sh
# 等待任意全局 IPv4 地址就绪，最多 25 秒（0.2s 轮询，不硬编码网段）
for i in $(seq 1 125); do
    IP=$(ip -4 -o addr show scope global 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | grep -v '^127\.' | head -n1)
    if [ -n "$IP" ]; then
        exit 0
    fi
    sleep 0.2
done
exit 0
EOF
chmod 0755 /usr/local/bin/wait-net.sh

echo "=== 4) matter-start.sh 收紧 WS 监听为 127.0.0.1 ==="
if [ -f /usr/local/bin/matter-start.sh ] && ! grep -q -- '--listen-address' /usr/local/bin/matter-start.sh; then
    sed -i 's|--port 5580|--port 5580 --listen-address 127.0.0.1|' /usr/local/bin/matter-start.sh
fi

echo "=== 5) 去掉 unit 中非必要的 network-online.target 依赖（wait-net.sh 已兜底）==="
for u in /etc/systemd/system/matter-server.service /etc/systemd/system/homeassistant-chroot.service; do
    [ -f "$u" ] || continue
    sed -i 's/After=network-online.target/After=/; s/^After= *$/After=NetworkManager.service/' "$u"
    sed -i 's/After= *NetworkManager.service NetworkManager.service forlinx-wifibt.service/After=NetworkManager.service forlinx-wifibt.service/' "$u"
    sed -i 's/Wants=network-online.target/Wants=NetworkManager.service/' "$u"
done

systemctl daemon-reload
echo "[done] 优化完成。备份时间戳：$TS"
echo "执行 systemctl restart matter-server.service 后观察："
echo "  journalctl -u matter-server.service -b --no-pager | grep -E 'Skip fetching|successfully initialized|Discovered on mDNS|Subscription succeeded'"
