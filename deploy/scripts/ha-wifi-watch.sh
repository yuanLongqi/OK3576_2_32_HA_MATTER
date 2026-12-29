#!/bin/sh
# Wi-Fi 看门狗：wlan0 掉线时按已保存配置重新拉起（配合 ha-wifi-watch.timer）
if nmcli -t -f DEVICE,STATE dev status 2>/dev/null | grep -q '^wlan0:connected'; then
    exit 0
fi
rfkill unblock wifi 2>/dev/null || true
nmcli radio wifi on 2>/dev/null || true
nmcli dev connect wlan0 2>/dev/null || true
logger -t ha-wifi-watch "wlan0 reconnected or reconnect requested"
