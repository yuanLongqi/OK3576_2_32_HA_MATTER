#!/bin/bash
# OV13855 (CAM1) IQ 修正（幂等，可重复执行）
# 1) RKISP 输出必须 64 对齐：HUD 源码已改为 1600x896（496x278 会触发 stats invalid，3A 失效）
# 2) 原厂 AWB 在当前无白点场景会锁在初始增益（首屏偏绿、物体经过才恢复），
#    这里改用 IQ 自带的 manual WB，并按实测校准到中性：[2.13, 1, 1, 1.44]
# 备份位置：/userdata/backup/iq/ov13855_CMK-OT2016-FV1_default.json.orig
set -e

IQ="/etc/iqfiles/ov13855_CMK-OT2016-FV1_default.json"
if [ ! -f "$IQ" ]; then
    echo "camera IQ not found: $IQ (skip)"
    exit 0
fi

BK_DIR="/userdata/backup/iq"
BK="$BK_DIR/$(basename "$IQ").orig"
mkdir -p "$BK_DIR"
if [ ! -f "$BK" ]; then
    cp -a "$IQ" "$BK"
    echo "backup original IQ -> $BK"
fi

python3 - "$IQ" <<'PY'
import json
import re
import sys

p = sys.argv[1]
s = open(p, encoding='utf-8').read()

# 只在 wbGainCtrl 段内把 AUTO 改为 MANUAL
i = s.find('"wbGainCtrl"')
if i < 0:
    print('wbGainCtrl not found, skip')
    sys.exit(0)
m = re.search(r'"opMode"\s*:\s*"RK_AIQ_OP_MODE_(AUTO|MANUAL)"', s[i:])
if not m:
    print('wbGainCtrl.opMode not found, skip')
    sys.exit(0)
s = s[:i] + s[i:i + m.start()] + '"opMode":\t"RK_AIQ_OP_MODE_MANUAL"' + s[i + m.end():]

s = re.sub(r'("manual_wbgain"\s*:\s*)\[[^\]]*\]',
           r'\1[2.13, 1, 1, 1.44]', s, count=1)

json.loads(s)  # 验证 JSON 合法
open(p, 'w', encoding='utf-8', newline='\n').write(s)
wb = json.loads(s)['main_scene'][0]['sub_scene'][0]['scene_isp39']['wb']['wbGainCtrl']
print('camera IQ updated: opMode=%s manual_wbgain=%s' % (wb['opMode'], wb['manualPara']['cfg']['manual_wbgain']))
PY

# 3A 若已在运行则重启使其加载新 IQ；未运行则留给首次进入预览时启动
if systemctl is-active --quiet rkaiq_3A 2>/dev/null; then
    systemctl restart rkaiq_3A || true
fi
