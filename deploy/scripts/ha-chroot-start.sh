#!/bin/sh
# Home Assistant chroot 启动包装（先等网络，再 unshare PID + chroot /init）
set -e
/usr/local/bin/wait-net.sh || true
R="${HA_ROOTFS:-/userdata/ha-rootfs}"
exec unshare -pf --mount-proc chroot "$R" /init
