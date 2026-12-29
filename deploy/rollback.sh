#!/usr/bin/env bash
# 回滚 install.sh 所修改的文件
# 用法：bash deploy/rollback.sh /userdata/ok3576-sdk-backup/<时间戳>
set -euo pipefail
BK="${1:?用法: bash deploy/rollback.sh <备份目录>}"
if [ ! -d "$BK" ]; then
    echo "备份目录不存在: $BK" >&2
    exit 1
fi

echo "[rollback] 停止服务（会短暂中断 HA/Matter/HUD）"
systemctl stop ha-gui.service matter-server.service ha-xorg.service 2>/dev/null || true

# 恢复备份中的所有文件（保留 .timestamp / rollback.env）
find "$BK" -type f ! -name '.timestamp' ! -name 'rollback.env' | while IFS= read -r f; do
    rel="${f#$BK/}"
    dst="/$rel"
    mkdir -p "$(dirname "$dst")"
    cp -a "$f" "$dst"
    echo "[rollback] 恢复 $dst"
done

systemctl daemon-reload
echo "[rollback] 完成。请按需 systemctl restart docker / ha-xorg / matter-server / ha-gui"
