#!/usr/bin/env bash
# ============================================================
# OK3576-C HA + Matter + HUD 一键部署脚本（幂等，自动备份）
# 在板端以 root 运行：
#   bash deploy/install.sh
# 或 PC 端：
#   BOARD_HOST=<BOARD_IP> python3 tools/board_ssh.py "bash /userdata/ok3576-sdk/deploy/install.sh"
#
# ⚠️ 风险提醒：本脚本会写入 /usr/local/bin、/etc/systemd/system 并重启相关服务。
#    执行前会备份所有被覆盖文件到 /userdata/ok3576-sdk-backup/<时间戳>/，
#    可用 bash deploy/rollback.sh <备份目录> 回滚。
# ============================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TS="$(date +%Y%m%d_%H%M%S)"
BK="/userdata/ok3576-sdk-backup/$TS"
GUI_DIR="${HA_GUI:-/userdata/ha-gui}"
VENV="${MATTER_VENV:-/userdata/matter-venv}"
HA_ROOTFS="${HA_ROOTFS:-/userdata/ha-rootfs}"
MATTER_WS_PORT="${MATTER_WS_PORT:-5580}"
HA_HTTP_PORT="${HA_HTTP_PORT:-8123}"

log() { echo "[install] $*"; }
warn() { echo "[WARN] $*" >&2; }

if [ "$(id -u)" -ne 0 ]; then
    echo "请以 root 运行本脚本" >&2
    exit 1
fi

if [ -f "$ROOT_DIR/deploy/config/board.env" ]; then
    set -a
    # shellcheck disable=SC1091
    . "$ROOT_DIR/deploy/config/board.env"
    set +a
fi

backup_file() {
    local f="$1"
    [ -e "$f" ] || return 0
    mkdir -p "$BK/$(dirname "$f")"
    cp -a "$f" "$BK/$f"
    log "备份 $f -> $BK/$f"
}

install_file() {
    local src="$1" dst="$2" mode="${3:-0644}"
    if [ -e "$dst" ] && ! cmp -s "$src" "$dst"; then
        backup_file "$dst"
    fi
    mkdir -p "$(dirname "$dst")"
    install -m "$mode" "$src" "$dst"
    log "安装 $dst"
}

log "开始部署；备份目录 $BK"
mkdir -p "$BK"
echo "$TS" > "$BK/.timestamp"

# ---------- 1) 系统依赖（Debian/Ubuntu 系） ----------
# RHEL 系（Rocky/AlmaLinux）等价包：python3-tkinter xorg-x11-server-Xorg xset libX11-devel libXext-devel v4l-utils gcc
if command -v apt-get >/dev/null 2>&1; then
    log "安装 Debian/Ubuntu 依赖"
    DEBIAN_FRONTEND=noninteractive apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
        python3 python3-pip python3-tk python3-venv \
        xserver-xorg x11-apps x11-utils \
        v4l-utils gcc libc6-dev libx11-dev libxext-dev \
        wireless-tools rfkill network-manager curl ca-certificates \
        || warn "部分系统包安装失败，请检查网络/软件源"
elif command -v dnf >/dev/null 2>&1; then
    log "检测到 RHEL 系，安装等价依赖"
    dnf install -y python3 python3-pip python3-tkinter xorg-x11-server-Xorg \
        xorg-x11-apps libX11-devel libXext-devel v4l-utils gcc \
        NetworkManager wireless-tools || warn "部分系统包安装失败"
else
    warn "未识别包管理器，请手动安装 python3-tk / Xorg / v4l-utils / gcc"
fi

# ---------- 2) HUD 与原生 C 摄像头预览 ----------
mkdir -p "$GUI_DIR"
install_file "$ROOT_DIR/src/hud/gui.py" "$GUI_DIR/gui.py" 0644
install_file "$ROOT_DIR/src/hud/cam_display.c" "$GUI_DIR/cam_display.c" 0644
if command -v gcc >/dev/null 2>&1; then
    gcc -O3 -o "$GUI_DIR/cam_display" "$GUI_DIR/cam_display.c" -lX11 -lXext
    log "编译 cam_display -> $GUI_DIR/cam_display"
else
    warn "未找到 gcc，跳过 cam_display 编译（摄像头预览不可用）"
fi
CFG="$GUI_DIR/config.json"
if [ ! -f "$CFG" ]; then
    python3 - "$CFG" "${MATTER_LOCK_PIN:-}" <<'PY'
import json, sys
cfg = {"pin": sys.argv[2] or ""}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(cfg, f, ensure_ascii=False, indent=2)
PY
    log "生成 $CFG（PIN 留空表示不写入门锁凭据）"
else
    backup_file "$CFG"
fi
python3 -c "import websockets" 2>/dev/null || python3 -m pip install --break-system-packages websockets || warn "websockets 安装失败"

# ---------- 3) Matter Server 8.1.2（从本仓库源码安装） ----------
if [ ! -d "$VENV" ]; then
    python3 -m venv "$VENV"
    log "创建虚拟环境 $VENV"
fi
"$VENV/bin/pip" install --upgrade pip -q
# 必须带 [server] extras：其中包含 home-assistant-chip-core（CHIP/Matter 原生协议栈 wheel）
"$VENV/bin/pip" install -q "$ROOT_DIR/src/ha-matter-server[server]" || warn "matter-server 本地源码安装失败，可尝试 pip install 'python-matter-server[server]==8.1.2'"
mkdir -p /userdata/matter-data
log "matter-server 版本: $("$VENV/bin/matter-server" --version 2>/dev/null || echo unknown)"

# ---------- 4) HA Core 源码（官方容器镜像解包布局：/usr/src/homeassistant） ----------
# 默认不同步整包 229MB 源码，避免覆盖正在运行的 HA；需要时设 SYNC_HA_CORE=1
HA_SRC="$HA_ROOTFS/usr/src/homeassistant"
HA_TGZ="$ROOT_DIR/src/ha-core-2026.12.3-src.tar.gz"
if [ "${SYNC_HA_CORE:-0}" = "1" ]; then
    if [ -d "$HA_SRC" ]; then
        warn "即将用仓库内 HA Core 2026.12.3 源码包覆盖 $HA_SRC（建议先手动备份）"
        mkdir -p "$HA_SRC"
        tar -xzf "$HA_TGZ" -C "$HA_SRC"
        log "已解包 HA Core 源码到 $HA_SRC"
    else
        warn "未找到 $HA_SRC；请先解包官方 HA 容器镜像到 $HA_ROOTFS"
    fi
else
    log "跳过 HA Core 源码同步（保留板端现有源码；设 SYNC_HA_CORE=1 开启）"
fi

# ---------- 5) 启动脚本 ----------
for s in wait-net.sh matter-start.sh ha-chroot-start.sh ha-gui-start.sh ha-wifi-watch.sh startup-tune.sh camera-iq-fix.sh; do
    install_file "$ROOT_DIR/deploy/scripts/$s" "/usr/local/bin/$s" 0755
done

# ---------- 6) systemd 单元 ----------
for u in ha-xorg.service ha-gui.service ha-net-boot.service ha-wifi-watch.service \
         ha-wifi-watch.timer matter-server.service homeassistant-chroot.service; do
    install_file "$ROOT_DIR/deploy/systemd/$u" "/etc/systemd/system/$u" 0644
done
# 将端口写入环境文件（避免硬编码在 unit 中）
mkdir -p /etc/default
cat > /etc/default/ok3576-ha-matter.env <<EOF
HA_HTTP_PORT=$HA_HTTP_PORT
MATTER_WS_PORT=$MATTER_WS_PORT
EOF
log "写入 /etc/default/ok3576-ha-matter.env"

# ---------- 7) Docker 兼容（出厂内核缺 overlay/bridge，使用 vfs） ----------
if command -v docker >/dev/null 2>&1; then
    install_file "$ROOT_DIR/deploy/config/daemon.json" /etc/docker/daemon.json 0644
    warn "Docker daemon.json 已改为 vfs 驱动；将重启 docker.service"
    systemctl restart docker 2>/dev/null || warn "docker 重启失败，可手动检查 journalctl -u docker"
fi

# ---------- 8) 启用服务 ----------
systemctl daemon-reload
for s in ha-net-boot.service ha-xorg.service matter-server.service homeassistant-chroot.service ha-gui.service ha-wifi-watch.timer; do
    systemctl enable "$s" 2>/dev/null || warn "enable $s 失败"
done
warn "即将重启 HA Matter / Xorg / HUD 服务（短暂中断屏幕显示）"
systemctl restart ha-xorg.service || true
sleep 1
systemctl restart matter-server.service || true
bash /usr/local/bin/camera-iq-fix.sh || warn "camera IQ 修正失败，可手动运行 /usr/local/bin/camera-iq-fix.sh"
systemctl restart ha-gui.service || true
systemctl restart ha-wifi-watch.timer || true
log "可选启动优化：bash /usr/local/bin/startup-tune.sh（跳过 DCL 50s 拉取、收紧 Matter WS 监听）"

cat > "$BK/rollback.env" <<EOF
# 回滚命令：bash deploy/rollback.sh $BK
BACKUP_DIR=$BK
EOF
log "部署完成！备份目录：$BK"
log "执行 bash tests/smoke_test.sh 进行验收"
