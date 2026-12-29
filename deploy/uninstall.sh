#!/usr/bin/env bash
# 卸载本 SDK 部署的 systemd 服务与 HUD 文件（不删除 HA 配置与 Matter 凭证）
# ⚠️ 执行前建议先运行 install.sh 生成的 rollback.sh 备份
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then echo "请以 root 运行" >&2; exit 1; fi

for s in ha-gui.service ha-xorg.service matter-server.service ha-net-boot.service \
         ha-wifi-watch.timer ha-wifi-watch.service homeassistant-chroot.service; do
    systemctl disable --now "$s" 2>/dev/null || true
    rm -f "/etc/systemd/system/$s"
done
systemctl daemon-reload
for f in wait-net.sh matter-start.sh ha-chroot-start.sh ha-gui-start.sh ha-wifi-watch.sh; do
    rm -f "/usr/local/bin/$f"
done
rm -f /etc/default/ok3576-ha-matter.env
echo "[uninstall] 服务已禁用并移除；/userdata/ha-gui 与 /userdata/matter-data 保留以防误删数据"
