#!/usr/bin/env bash
# 板端一键验收自检（不修改系统配置）
# 用法：bash tests/smoke_test.sh
set -uo pipefail
HA_HTTP_PORT="${HA_HTTP_PORT:-8123}"
MATTER_WS_PORT="${MATTER_WS_PORT:-5580}"

pass() { echo "  [PASS] $*"; }
fail() { echo "  [FAIL] $*"; }
check() { if eval "$1"; then pass "$2"; else fail "$2"; fi; }

echo "=== 1. 系统与启动 ==="
check 'uname -r | grep -q 6.1' "内核版本 $(uname -r)"
check 'systemctl is-active ha-xorg.service >/dev/null' "ha-xorg.service active"
check 'systemctl is-active ha-gui.service >/dev/null' "ha-gui.service active"
check 'systemctl is-active matter-server.service >/dev/null' "matter-server.service active"
check 'systemctl is-active homeassistant-chroot.service >/dev/null' "homeassistant-chroot.service active"

echo "=== 2. 网络与端口（均为可配置默认端口）==="
check 'ip -4 -o addr show scope global | grep -q .' "存在 IPv4 地址"
check "ss -tln | grep -q ':$HA_HTTP_PORT '" "HA HTTP 端口 $HA_HTTP_PORT 监听"
check "ss -tln | grep -q ':$MATTER_WS_PORT '" "Matter WS 端口 $MATTER_WS_PORT 监听"

echo "=== 3. 屏幕与触摸 ==="
check 'test -S /tmp/.X11-unix/X0' "X11 socket 就绪"
check 'DISPLAY=:0 xset q | grep -q "Screen Saver:.*timeout:  0"' "屏保已关闭"
check 'test -e /dev/input/event5' "触摸设备 /dev/input/event5 存在"
check 'test -f /userdata/ha-gui/cam_display' "cam_display 已编译"

echo "=== 4. 摄像头（CAM1 / OV13855）==="
check 'readlink /sys/bus/i2c/devices/3-0036/driver 2>/dev/null | grep -q ov13855' "OV13855 驱动已绑定"
check 'test -e /dev/video-camera0' "/dev/video-camera0 存在"

echo "=== 5. 固件与日志 ==="
if [ -f /userdata/ok3576-sdk/firmware/sha256sums.txt ]; then
    (cd /userdata/ok3576-sdk/firmware && sha256sum -c sha256sums.txt >/dev/null 2>&1) && pass "固件 sha256 校验" || fail "固件 sha256 校验"
else
    echo "  [SKIP] 固件校验（板端未拷贝 firmware/）"
fi
check 'test -s /tmp/gui_events.log' "HUD 事件日志有记录"
echo "=== 完成；详细排障见 docs/05_故障排查手册.md ==="
