#!/bin/sh
# 等待网络 IP 就绪（供 matter-server / HA / HUD 启动前调用，非阻塞兜底）
# 最长等待 45 秒，避免开机时 mDNS/zeroconf 抢在 Wi-Fi 之前初始化
for i in $(seq 1 45); do
    IP=$(ip -4 -o addr show scope global 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | grep -v '^127\.' | head -n1)
    if [ -n "$IP" ]; then
        echo "[wait-net] ready: $IP (${i}s)"
        exit 0
    fi
    sleep 1
done
echo "[wait-net] timeout, continuing without IPv4 address" >&2
exit 0
