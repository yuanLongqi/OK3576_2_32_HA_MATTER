#!/bin/sh
# HUD 启动前置：等待 X11 socket 就绪并关闭屏保/DPMS（避免触发第一次触摸只唤醒不点击）
set -e
export DISPLAY=:0
for i in $(seq 1 30); do
    if [ -S /tmp/.X11-unix/X0 ]; then
        xset s off -dpms s noblank 2>/dev/null || true
        exit 0
    fi
    sleep 0.5
done
echo "[ha-gui-start] X11 socket not ready" >&2
exit 1
