#!/bin/sh
# matter-server 启动包装：先等网络就绪，再 exec 主进程
set -e
/usr/local/bin/wait-net.sh || true
VENV="${MATTER_VENV:-/userdata/matter-venv}"
PORT="${MATTER_WS_PORT:-5580}"
STORAGE="${MATTER_STORAGE:-/userdata/matter-data}"
mkdir -p "$STORAGE"
exec "$VENV/bin/matter-server" \
    --storage-path "$STORAGE" \
    --port "$PORT" \
    --log-level "${MATTER_LOG_LEVEL:-info}"
