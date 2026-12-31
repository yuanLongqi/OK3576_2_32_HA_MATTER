#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OK3576-C HUD dashboard (Tkinter Canvas, 1024x600, touch enabled)."""
import os
import json
import time
import glob
import socket
import threading
import urllib.request
import datetime
import asyncio
import math
import base64
import signal
import subprocess
from collections import deque

try:
    import websockets
except Exception:
    websockets = None

import tkinter as tk
from tkinter import font as tkfont

BASE = '/userdata/ha-gui'
os.makedirs(BASE, exist_ok=True)
CFG_PATH = os.path.join(BASE, 'config.json')
CACHE_LOC = os.path.join(BASE, 'loc.json')
CACHE_WEA = os.path.join(BASE, 'weather.json')
HA_HTTP_PORT = int(os.environ.get('HA_HTTP_PORT', '8123'))
MATTER_WS_PORT = int(os.environ.get('MATTER_WS_PORT', '5580'))
WS_URL = os.environ.get('MATTER_WS_URL', 'ws://127.0.0.1:%d/ws' % MATTER_WS_PORT)

DEFAULT_LOC = {'city': '位置已隐藏', 'region': '', 'country': '', 'lat': 0.0, 'lon': 0.0}

# ---- palette ---------------------------------------------------------------
BG = '#04070e'
GRID = '#081321'
CARD = '#070f1b'
CARD_EDGE = '#123247'
CARD_EDGE_DIM = '#0d2434'
HEAD_BG = '#060c17'
CYAN = '#22d3ee'
BLUE = '#38bdf8'
DIM = '#4f6b82'
MUTED = '#7d93aa'
FG = '#dbeafe'
WHITE = '#f8fafc'
GREEN = '#34d399'
RED = '#fb7185'
AMBER = '#fbbf24'
SLATE = '#64748b'

# ---- theme: eink (default) / dark -----------------------------------------
# 依据 Apple 流体界面设计指南：高对比无障碍、减弱动效、目的性简洁。
# 墨水屏模拟：暖白纸底 + 低饱和墨色（Kaleido 3 风格），仅保留状态语义色。
THEME = os.environ.get('OK3576_HUD_THEME', 'eink')
EINK = THEME == 'eink'
if EINK:
    # 亮白纸底 + 深墨字，Apple 式低饱和语义色与细 hairline
    BG, GRID, CARD, CARD_EDGE, CARD_EDGE_DIM, HEAD_BG = (
        '#ffffff', '#ffffff', '#ffffff', '#c9c7c1', '#dedcd6', '#fafaf8')
    CYAN, BLUE, DIM, MUTED, FG, WHITE = (
        '#1c1b18', '#3d4a52', '#96948e', '#6a6862', '#111110', '#111110')
    GREEN, RED, AMBER, SLATE = '#2f4f3a', '#8a3b3b', '#7a6320', '#96948e'
    HEAD_LINE, DARK_1, DARK_2, DARK_3, DARK_4 = (
        '#e6e4de', '#f6f5f2', '#e3e1db', '#d2d0c9', '#ffffff')
    DARK_5, DARK_6, TRACK_BG, TRACK_IN, KNOB = (
        '#f4f3ef', '#efeee9', '#e9e7e1', '#dcdad3', '#2b2a26')
    ICON_W, ICON_D, BTN_BG, BTN_BUSY = '#ffffff', '#1c1b18', '#f6f5f2', '#eceae4'
    CAM_BG, DEVROW_BG = '#f2f1ed', '#fafaf8'
    SHADOW = '#eceae5'
    ICON_LW, BODY_LW = 3, 2
    # 亮白主题下的开关/状态配色（避免沿用暗色主题的深底亮字）
    ST_OPEN = (RED, '#f6eaea', '#a06a6a', '#e2d0d0')
    ST_ACT = (AMBER, '#f6f2e6', '#9a824c', '#e3dac4')
    ST_OFF = ('#6a6862', '#f0efeb', '#b0aea8', '#dedcd6')
    SW_ON_BG, SW_OFF_BG, SW_ON_FG = '#3d5c48', '#e9e7e1', '#ffffff'
else:
    HEAD_LINE, DARK_1, DARK_2, DARK_3, DARK_4 = (
        '#0e2a3a', '#050c15', '#0f2c3f', '#123247', '#08131f')
    DARK_5, DARK_6, TRACK_BG, TRACK_IN, KNOB = (
        '#0b1b2a', '#081c28', '#1d5540', '#0f3a2a', '#1fa45f')
    ICON_W, ICON_D, BTN_BG, BTN_BUSY = '#ffffff', '#0b1622', '#0b2230', '#241d08'
    CAM_BG, DEVROW_BG = '#05080d', '#0a1626'
    SHADOW = '#02050a'
    ICON_LW, BODY_LW = 7, 3
    ST_OPEN = (RED, '#3a1a1e', '#e0555f', '#5c2a31')
    ST_ACT = (AMBER, '#3a3117', '#e0a030', '#5c4a24')
    ST_OFF = ('#5b6c7d', '#1b2733', '#3d4d5e', '#263444')
    SW_ON_BG, SW_OFF_BG, SW_ON_FG = '#0d3b33', '#1a2330', '#34d399'

CARD_R = 18

WMO = {0: '晴', 1: '晴间多云', 2: '多云', 3: '阴', 45: '雾', 48: '雾', 51: '毛毛雨', 53: '毛毛雨', 55: '毛毛雨',
       56: '冻雨', 57: '冻雨', 61: '小雨', 63: '中雨', 65: '大雨', 66: '冻雨', 67: '冻雨', 71: '小雪', 73: '中雪',
       75: '大雪', 77: '雪', 80: '阵雨', 81: '阵雨', 82: '强阵雨', 85: '阵雪', 86: '阵雪', 95: '雷雨', 96: '雷雨', 99: '雷雨'}

# ---- shared state ----------------------------------------------------------
# 多线程共享状态锁：nodes 字典与 state 复合更新必须在锁内，
# 避免 ws 线程 / 指令回调线程 / Tk 主线程并发读写导致丢更新或迭代异常。
STATE_LOCK = threading.RLock()
TOUCH_QUEUE_MAX = 64       # 触摸事件队列上限，防止主线程卡顿时无限积压
TOUCH_EVENT_MAX_AGE = 2.5  # 排队超过 2.5s 的触摸手势直接丢弃，避免卡顿恢复后重放旧手势

state = {
    'lock': 'unknown', 'lock_avail': False, 'lock_node': None, 'lock_ep': 1, 'lock_last_stable': 'unknown',
    'onoff': [], 'nodes': {},
    'temp': None, 'hum': None, 'wcode': None, 'loc': DEFAULT_LOC.copy(), 'loc_ok': False,
    'ha': False, 'matter': False, 'ws': False, 'ip': '',
    'cpu': None, 'cpu_pct': None, 'gpu_pct': None, 'load': None, 'mem_pct': None, 'disk_pct': None, 'uptime': None, '_cpu_stat': None,
    '_gpu_stat': None,
    'log': '', 'events': deque(maxlen=60), 'dirty': True, 'err': '', 'err_until': 0,
    'lock_ip': '', 'lock_ping': None, 'ping_fail': 0,
    'lock_raw': None, 'lock_raw_ts': 0.0,
    'touches': deque(maxlen=TOUCH_QUEUE_MAX),
    'touch_stream': deque(maxlen=200), 'touch_rate': 0,
    'cam_ok': False, 'cam_live': False, 'cam_frame': None, 'cam_frames': 0, 'cam_err': '',
}
nodes = {}


def load_config():
    try:
        with open(CFG_PATH, encoding='utf-8') as f:
            c = json.load(f)
    except Exception:
        c = {}
    if 'pin' not in c:
        c['pin'] = ''
        try:
            with open(CFG_PATH, 'w', encoding='utf-8') as f:
                json.dump(c, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    return c


CONFIG = load_config()
PIN_B64 = base64.b64encode(str(CONFIG.get('pin') or '').encode('utf-8')).decode('ascii')


def load_json(p):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def save_json(p, d):
    try:
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
    except Exception:
        pass


def http_json(url, t=8):
    req = urllib.request.Request(url, headers={'User-Agent': 'ha-board-hud/2.0'})
    with urllib.request.urlopen(req, timeout=t) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


EVT_LOG = '/tmp/gui_events.log'


def add_event(msg):
    ts = datetime.datetime.now().strftime('%H:%M:%S')
    msg = ' '.join(str(msg).split())
    if len(msg) > 40:
        msg = msg[:39] + '…'
    line = '%s  %s' % (ts, msg)
    state['events'].append(line)
    try:
        with open(EVT_LOG, 'a') as f:
            f.write(line + '\n')
    except Exception:
        pass


def load_events():
    try:
        with open(EVT_LOG) as f:
            lines = [x.rstrip('\n') for x in f if x.strip()]
        for ln in lines[-4:]:
            state['events'].append(ln)
    except Exception:
        pass


load_events()


# ---- background workers ----------------------------------------------------
def weather_loop():
    loc = load_json(CACHE_LOC) or DEFAULT_LOC
    state['loc'] = loc
    state['loc_ok'] = load_json(CACHE_LOC) is not None
    loc_ts = time.time() if state['loc_ok'] else 0
    w = load_json(CACHE_WEA)
    if w:
        state['temp'] = w.get('temp')
        state['hum'] = w.get('hum')
        state['wcode'] = w.get('wcode')
    while True:
        try:
            if time.time() - loc_ts > 18000:
                try:
                    d = http_json('http://ip-api.com/json/?fields=status,country,regionName,city,lat,lon&lang=zh-CN', 6)
                    if d.get('status') == 'success' and d.get('lat'):
                        loc = {'city': d.get('city') or '位置已隐藏', 'region': d.get('regionName') or '',
                               'country': d.get('country') or '', 'lat': d['lat'], 'lon': d['lon']}
                        save_json(CACHE_LOC, loc)
                        state['loc'] = loc
                        state['loc_ok'] = True
                        loc_ts = time.time()
                except Exception:
                    loc_ts = time.time()
            u = ('https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s'
                 '&current=temperature_2m,relative_humidity_2m,weather_code&timezone=auto') % (loc['lat'], loc['lon'])
            d = http_json(u, 8)
            cur = d.get('current') or {}
            state['temp'] = cur.get('temperature_2m')
            state['hum'] = cur.get('relative_humidity_2m')
            state['wcode'] = cur.get('weather_code')
            save_json(CACHE_WEA, {'temp': state['temp'], 'hum': state['hum'], 'wcode': state['wcode']})
        except Exception:
            pass
        time.sleep(600)


def parse_node(node):
    if not isinstance(node, dict):
        return
    nid = node.get('node_id')
    if nid is None:
        return
    attrs = node.get('attributes') or {}
    with STATE_LOCK:
        old = nodes.get(nid) or {}
        merged = dict(old.get('attrs') or {})
        merged.update(attrs)
        nodes[nid] = {'available': bool(node.get('available', True)), 'attrs': merged}


def derive():
    with STATE_LOCK:
        lock = None
        onoff = []
        for nid in sorted(nodes.keys()):
            nd = nodes[nid]
            attrs = nd.get('attrs') or {}
            avail = nd.get('available', True)
            for path, val in attrs.items():
                parts = path.split('/')
                if len(parts) != 3:
                    continue
                try:
                    ep = int(parts[0])
                    cl = int(parts[1])
                    at = int(parts[2])
                except Exception:
                    continue
                if cl == 257 and at == 0 and isinstance(val, (int, float)):
                    lock = {'node': nid, 'ep': ep, 'state': int(val), 'avail': bool(avail)}
                if cl == 6 and at == 0:
                    onoff.append({'node': nid, 'ep': ep, 'on': bool(val)})
        state['lock_node'] = lock
        if lock:
            state['lock_avail'] = lock['avail']
            st = {1: 'locked', 2: 'unlocked', 0: 'transient'}.get(lock['state'], 'unknown')
            state['lock'] = st
            if state.get('lock_raw') != lock['state']:
                state['lock_raw'] = lock['state']
                state['lock_raw_ts'] = time.time()
                cn = {0: '动作中', 1: '已锁定', 2: '已解锁'}.get(lock['state'], str(lock['state']))
                add_event('LOCKSTATE %s → %s' % (lock['state'], cn))
            if st in ('locked', 'unlocked'):
                state['lock_last_stable'] = st
        else:
            state['lock_avail'] = False
            state['lock'] = 'unknown'
        state['onoff'] = onoff
        state['dirty'] = True


def lock_devices():
    """返回门锁类 Matter 设备列表（按 node_id 排序）。"""
    out = []
    try:
        with STATE_LOCK:
            snapshot = {nid: (nd.get('attrs') or {}, bool(nd.get('available', True)))
                        for nid, nd in nodes.items()}
        for nid in sorted(snapshot.keys()):
            attrs, avail = snapshot[nid]
            lst = None
            ep = 1
            for path, val in attrs.items():
                parts = path.split('/')
                if len(parts) == 3 and parts[1] == '257' and parts[2] == '0' and isinstance(val, (int, float)):
                    ep = int(parts[0])
                    lst = int(val)
            if lst is not None:
                out.append({'node': nid, 'ep': ep, 'state': lst, 'avail': avail})
    except Exception:
        pass
    return out



# ---- camera: OV13855 on CAM1, display only (no capture/storage) ----
# RKISP 输出宽高须 64 对齐（否则驱动报 not support / 3A stats invalid）：
# 1600x896 = 64*25 x 64*14，接近 16:9 且为窗口 584x328 的超采样源。
# 取流 1024x576（64 对齐，1.75x 超采样）：相比 1600x896 全链路带宽 -47%，
# Xorg Xv 上传 / FIFO / v4l2 写入同比下降；584x328 窗口画质基本无差。
CAM_SRC_W, CAM_SRC_H = 1024, 576
CAM_DW, CAM_DH = 496, 278
CAM_FIFO = '/tmp/cam_live.fifo'
PPM_HDR_LEN = len(b'P6\n%d %d\n255\n' % (CAM_DW, CAM_DH))
PPM_FRAME = PPM_HDR_LEN + CAM_DW * CAM_DH * 3
_cam_v4l2 = None
_cam_ff = None
_cam_lock = threading.Lock()
_cam_gen = 0
_cam_starting = False


def cam_check_loop():
    """Lightweight presence check; never opens /dev/video-camera0 (no EBUSY)."""
    while True:
        try:
            drv = os.readlink('/sys/bus/i2c/devices/3-0036/driver')
            ok = drv.endswith('/ov13855') and os.path.exists('/dev/video-camera0')
            state['cam_ok'] = bool(ok)
        except Exception:
            state['cam_ok'] = False
        try:
            with _cam_lock:
                live = (_cam_ff is not None and _cam_ff.poll() is None and
                        _cam_v4l2 is not None and _cam_v4l2.poll() is None)
            state['cam_live'] = bool(live)
            # 在预览页但取流进程异常退出时自动重启，避免黑屏卡住
            if (ok and state.get('page') == 'cam'
                    and os.environ.get('OK3576_NO_CAM') != '1' and not live
                    and not _cam_starting):
                start_cam_preview()
        except Exception:
            pass
        time.sleep(1)


def all_devices():
    """Unified device list: Matter locks + CAM1 OV13855."""
    out = []
    for d in lock_devices():
        d['type'] = 'lock'
        out.append(d)
    out.append({'type': 'cam', 'node': 0, 'ep': 0,
                'state': 1 if state.get('cam_ok') else -1,
                'avail': bool(state.get('cam_ok'))})
    return out


def _reap_cam_procs():
    """回收本进程启动的上一组预览子进程，避免 defunct 残留。"""
    global _cam_v4l2, _cam_ff
    for p in (_cam_ff, _cam_v4l2):
        if p is None:
            continue
        if p.poll() is None:
            try:
                p.terminate()
            except Exception:
                pass
            try:
                p.wait(timeout=1.0)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        try:
            p.wait(timeout=0.2)
        except Exception:
            pass
    _cam_ff = None
    _cam_v4l2 = None


def _kill_stale_cam_procs():
    """清理所有残留的 cam_display / 预览 v4l2-ctl（含脱离父进程的孤儿）。"""
    me = os.getpid()
    victims = []
    for pdir in glob.glob('/proc/[0-9]*'):
        try:
            pid = int(os.path.basename(pdir))
        except Exception:
            continue
        if pid == me:
            continue
        try:
            with open(pdir + '/cmdline', 'rb') as f:
                cmd = f.read().replace(b'\x00', b' ').decode('utf-8', 'ignore')
        except Exception:
            continue
        if '/userdata/ha-gui/cam_display' in cmd or ('v4l2-ctl' in cmd and CAM_FIFO in cmd):
            victims.append(pid)
    for pid in victims:
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass
    if victims:
        deadline = time.time() + 1.5
        while time.time() < deadline:
            if not any(os.path.exists('/proc/%d' % pid) for pid in victims):
                break
            time.sleep(0.05)
        for pid in victims:
            if os.path.exists('/proc/%d' % pid):
                try:
                    os.kill(pid, signal.SIGKILL)
                except Exception:
                    pass


def _ensure_rkaiq_ready(timeout=6.0):
    """启动 rkaiq_3A 并等它进入 wait stream start 状态后再开流。
    首次冷启动 3A 初始化慢于 v4l2 开流时会错过 stream-start 事件，
    导致 AE/AWB 永远停在初始值（首屏发暗偏绿）；先等就绪可彻底避免。"""
    try:
        subprocess.run(['systemctl', 'start', 'rkaiq_3A'], timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            out = subprocess.run(
                ['journalctl', '-u', 'rkaiq_3A', '-n', '1', '--no-pager', '-o', 'cat'],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2)
            last = out.stdout.decode('utf-8', 'ignore').strip()
        except Exception:
            last = ''
        if 'wait stream start event' in last and 'success' not in last:
            return True
        time.sleep(0.15)
    return False


def start_cam_preview():
    """Start 3A + native C X11 MIT-SHM preview (1600x896 NV12 -> 584x328, display only)."""
    if os.environ.get('OK3576_NO_CAM') == '1':
        return
    global _cam_v4l2, _cam_ff, _cam_gen, _cam_starting
    with _cam_lock:
        if _cam_starting:
            return
        _cam_starting = True
        try:
            _cam_gen += 1
            gen = _cam_gen
            # 每次进入预览先彻底清理本组与历史孤儿，避免设备被占导致 v4l2-ctl 立刻退出
            _reap_cam_procs()
            _kill_stale_cam_procs()
            if state.get('page') != 'cam' or gen != _cam_gen:
                return
            _ensure_rkaiq_ready()
            if state.get('page') != 'cam' or gen != _cam_gen:
                return
            try:
                if os.path.exists(CAM_FIFO):
                    os.unlink(CAM_FIFO)
                os.mkfifo(CAM_FIFO)
            except Exception as e:
                state['cam_err'] = str(e)
                return
            env = dict(os.environ)
            env['DISPLAY'] = ':0'
            try:
                _cam_ff = subprocess.Popen(
                    ['/userdata/ha-gui/cam_display', '44', '208', '584', '328', CAM_FIFO,
                     str(CAM_SRC_W), str(CAM_SRC_H)],
                    env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
                time.sleep(0.15)
                _cam_v4l2 = subprocess.Popen(
                    ['v4l2-ctl', '-d', '/dev/video-camera0',
                     '--set-fmt-video=width=%d,height=%d,pixelformat=NV12' % (CAM_SRC_W, CAM_SRC_H),
                     '--stream-mmap=8', '--stream-count=100000', '--stream-to=' + CAM_FIFO],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
            except Exception as e:
                state['cam_err'] = str(e)
                return
            state['cam_err'] = ''
            state['cam_live'] = False
        finally:
            _cam_starting = False

def stop_cam_preview():
    global _cam_v4l2, _cam_ff, _cam_gen
    with _cam_lock:
        _cam_gen += 1
        if state.get('page') == 'cam':
            return  # 已快速滑回预览页，取消这次迟到的停止
        _reap_cam_procs()
        _kill_stale_cam_procs()
        try:
            if os.path.exists(CAM_FIFO):
                os.unlink(CAM_FIFO)
        except Exception:
            pass
        state['cam_frame'] = None
        state['cam_live'] = False

def ws_thread():
    if websockets is None:
        return

    async def run():
        while True:
            try:
                async with websockets.connect(WS_URL, max_size=2 ** 24, open_timeout=5) as ws:
                    await ws.send(json.dumps({'message_id': 'gui', 'command': 'start_listening'}))
                    state['ws'] = True
                    async for raw in ws:
                        try:
                            d = json.loads(raw)
                        except Exception:
                            continue
                        ev = d.get('event')
                        data = d.get('data')
                        res = d.get('result')
                        if isinstance(res, list):
                            for n in res:
                                if isinstance(n, dict) and 'node_id' in n:
                                    parse_node(n)
                            derive()
                        elif ev == 'attribute_updated' and isinstance(data, list) and len(data) == 3:
                            nid, path, val = data
                            try:
                                nid = int(nid)
                            except Exception:
                                continue
                            with STATE_LOCK:
                                nd = nodes.setdefault(nid, {'available': True, 'attrs': {}})
                                old = (nd.get('attrs') or {}).get(path)
                                nd.setdefault('attrs', {})[path] = val
                            derive()
                        elif ev in ('node_updated', 'node_added') and isinstance(data, dict):
                            parse_node(data)
                            derive()
                        elif ev == 'node_updated' and isinstance(data, int):
                            state['dirty'] = True
            except Exception:
                state['ws'] = False
            await asyncio.sleep(2)

    asyncio.run(run())


def port_open(port):
    s = socket.socket()
    s.settimeout(0.5)
    try:
        s.connect(('127.0.0.1', port))
        return True
    except Exception:
        return False
    finally:
        s.close()


def sys_loop():
    while True:
        state['ha'] = port_open(HA_HTTP_PORT)
        state['matter'] = port_open(MATTER_WS_PORT)
        try:
            vals = []
            for f in glob.glob('/sys/class/thermal/thermal_zone*/temp'):
                try:
                    vals.append(int(open(f).read().strip()) / 1000.0)
                except Exception:
                    pass
            if vals:
                state['cpu'] = max(vals)
        except Exception:
            pass
        try:
            with open('/proc/stat') as f:
                lb = f.readline().split()
            tot = sum(int(x) for x in lb[1:])
            idle = int(lb[4]) + (int(lb[5]) if len(lb) > 5 else 0)
            prev = state.get('_cpu_stat')
            if prev and tot > prev[0]:
                dt = tot - prev[0]
                di = idle - prev[1]
                state['cpu_pct'] = int(round(max(0.0, min(100.0, (1.0 - float(di) / dt) * 100.0))))
            state['_cpu_stat'] = (tot, idle)
        except Exception:
            pass
        try:
            with open('/proc/loadavg') as f:
                la = f.read().split()
            state['load'] = (float(la[0]), float(la[1]), float(la[2]))
        except Exception:
            pass
        try:
            # Mali GPU 利用率：用 dvfs_utilization 的 busy/idle 差值，反映 glamor 加速的实际占用
            with open('/sys/kernel/debug/mali0/dvfs_utilization') as f:
                _t = f.read()
            _p = _t.replace(':', ' ').split()
            _busy = int(_p[_p.index('busy_time') + 1])
            _idle = int(_p[_p.index('idle_time') + 1])
            _prev = state.get('_gpu_stat')
            if _prev and (_busy + _idle) > (_prev[0] + _prev[1]):
                _db = _busy - _prev[0]
                _di = _idle - _prev[1]
                if _db + _di > 0:
                    state['gpu_pct'] = int(round(100.0 * _db / (_db + _di)))
            state['_gpu_stat'] = (_busy, _idle)
        except Exception:
            try:
                import glob as _glob
                for _gp in _glob.glob('/sys/class/devfreq/*gpu*/load'):
                    state['gpu_pct'] = int(open(_gp).read().split('@')[0].strip())
                    break
            except Exception:
                pass
        try:
            mi = {}
            with open('/proc/meminfo') as f:
                for line in f:
                    parts = line.split()
                    if len(parts) >= 2 and parts[0] in ('MemTotal:', 'MemAvailable:'):
                        mi[parts[0].rstrip(':')] = int(parts[1])
            if mi.get('MemTotal'):
                state['mem_pct'] = round((1 - mi.get('MemAvailable', 0) / mi['MemTotal']) * 100, 1)
        except Exception:
            pass
        try:
            st = os.statvfs('/userdata')
            if st.f_blocks:
                state['disk_pct'] = round((1 - st.f_bavail / st.f_blocks) * 100, 1)
        except Exception:
            pass
        try:
            with open('/proc/uptime') as f:
                up = float(f.read().split()[0])
            h = int(up // 3600)
            m = int((up % 3600) // 60)
            state['uptime'] = ('%dd %dh %dm' % (h // 24, h % 24, m)) if h >= 24 else ('%dh %dm' % (h, m))
        except Exception:
            pass
        try:
            with open('/tmp/board_task.log', 'rb') as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 600))
                lines = [x.strip() for x in f.read().decode('utf-8', 'replace').splitlines() if x.strip()]
            if lines:
                state['log'] = lines[-1][:90]
        except Exception:
            pass
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.5)
            s.connect(('223.5.5.5', 80))
            state['ip'] = s.getsockname()[0]
            s.close()
        except Exception:
            pass
        time.sleep(3)


def ping_host(ip):
    try:
        r = subprocess.run(['ping', '-c', '1', '-W', '1', ip], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=2.2)
        return r.returncode == 0
    except Exception:
        return False


def link_loop():
    last_ip = 0.0
    loop = asyncio.new_event_loop()  # 线程内复用同一事件循环，避免每 3s 反复 asyncio.run 造成的循环/句柄抖动
    asyncio.set_event_loop(loop)
    while True:
        try:
            lk = state.get('lock_node')
            if lk:
                now = time.time()
                if now - last_ip > 60 or not state.get('lock_ip'):
                    last_ip = now
                    res = loop.run_until_complete(
                        _ws_call_async('get_node_ip_addresses', {'node_id': lk['node']}, timeout=4))
                    if isinstance(res, list):
                        v4 = [a for a in res if isinstance(a, str) and '.' in a and ':' not in a]
                        if v4:
                            state['lock_ip'] = v4[0]
                ip = state.get('lock_ip')
                if ip:
                    ok = ping_host(ip)
                    if ok:
                        state['ping_fail'] = 0
                        state['lock_ping'] = True
                    else:
                        state['ping_fail'] = state.get('ping_fail', 0) + 1
                        if state['ping_fail'] >= 2:
                            state['lock_ping'] = False
                else:
                    state['lock_ping'] = None
            else:
                state['lock_ping'] = None
        except Exception:
            pass
        time.sleep(3)


# ---- Matter one-shot command ----------------------------------------------
async def _ws_call_async(command, args, timeout=6):
    if websockets is None:
        return None
    mid = 'gui-%d' % int(time.time() * 1000)
    try:
        async with websockets.connect(WS_URL, max_size=2 ** 24, open_timeout=4) as ws:
            await ws.send(json.dumps({'message_id': mid, 'command': command, 'args': args}))
            end = time.time() + timeout
            while time.time() < end:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(0.1, end - time.time()))
                try:
                    d = json.loads(raw)
                except Exception:
                    continue
                if d.get('message_id') == mid:
                    if d.get('details'):
                        return None
                    return d.get('result')
            return None
    except Exception:
        return None


async def _send_cmd_async(node_id, endpoint_id, cluster_id, command_name, payload, timed=False, timeout=5):
    if websockets is None:
        return False, 'websockets unavailable'
    mid = 'cmd-%d' % int(time.time() * 1000)
    args = {'node_id': node_id, 'endpoint_id': endpoint_id, 'cluster_id': cluster_id,
            'command_name': command_name, 'payload': payload}
    if timed:
        args['timed_request_timeout_ms'] = 10000
        args['interaction_timeout_ms'] = 10000
    try:
        async with websockets.connect(WS_URL, max_size=2 ** 24, open_timeout=5) as ws:
            await ws.send(json.dumps({'message_id': mid, 'command': 'device_command', 'args': args}))
            end = time.time() + timeout
            while time.time() < end:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(0.1, end - time.time()))
                try:
                    d = json.loads(raw)
                except Exception:
                    continue
                if d.get('message_id') != mid:
                    continue
                if d.get('details'):
                    return False, str(d.get('details')).split('\n')[0][:90]
                if d.get('error_code', 0) not in (0, None):
                    return False, 'error_code=%s' % d.get('error_code')
                return True, 'OK'
            return False, 'timeout'
    except Exception as e:
        return False, '%s: %s' % (type(e).__name__, str(e)[:60])


def send_cmd(node_id, endpoint_id, cluster_id, command_name, payload, timed=False):
    try:
        return asyncio.run(_send_cmd_async(node_id, endpoint_id, cluster_id, command_name, payload, timed))
    except Exception as e:
        return False, '%s: %s' % (type(e).__name__, str(e)[:60])


# ---- Tk HUD ----------------------------------------------------------------
def chamfer(x0, y0, x1, y1, c=12):
    # Apple 连续曲率圆角（8 段圆弧近似 squircle），替代工业切角
    import math
    r = min(c, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(9):
            a = math.radians(a0 + 90.0 * i / 8)
            pts.extend((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


BOOT_TS = time.time()  # HUD 进程启动时刻，用于区分「准备中」与「离线」


class Dashboard:
    W, H = 1024, 600
    # 8pt 网格：左右 20 边距、16 列距/卡距，上下边线两列严格对齐
    # 行：header 0-48 | time/telem 64-152/248 | main/dev/log 168-580 / 264-416 / 432-580
    LOCK_BOX = (20, 168, 652, 580)
    TIME_BOX = (20, 64, 652, 152)
    TELEM_BOX = (668, 64, 1004, 248)
    DEV_BOX = (668, 264, 1004, 416)
    LOG_BOX = (668, 432, 1004, 580)

    def __init__(self, root):
        self.root = root
        self.c = tk.Canvas(root, width=self.W, height=self.H, bg=BG, highlightthickness=0)
        self.c.pack(fill='both', expand=True)

        fams = set(tkfont.families(root))
        ui = 'Noto Sans' if 'Noto Sans' in fams else ('Liberation Sans' if 'Liberation Sans' in fams else 'DejaVu Sans')
        mono = 'DejaVu Sans Mono' if 'DejaVu Sans Mono' in fams else 'TkFixedFont'
        cjk = 'Noto Sans CJK SC' if 'Noto Sans CJK SC' in fams else ('WenQuanYi Micro Hei' if 'WenQuanYi Micro Hei' in fams else ui)
        # 字体缓存：避免每次重绘都新建 Tk Font 对象造成主线程抖动
        self._fonts = {}

        def _mkf(fam):
            def _f(size, weight='normal'):
                key = (fam, size, weight)
                f = self._fonts.get(key)
                if f is None:
                    f = tkfont.Font(family=fam, size=size, weight=weight)
                    self._fonts[key] = f
                return f
            return _f
        self.f_ui = _mkf(ui)
        self.f_mono = _mkf(mono)
        self.f_cjk = _mkf(cjk)

        self.busy = False
        self.busy_until = 0
        self.busy_label = ''
        self.pressed_hit = None
        self.last_tap = 0.0
        self.last_nav = 0.0
        self.cooldown_until = 0.0
        self._c_tw = self._c_st = self._c_te = self._c_log = None
        self.dev_scroll = 0
        self.log_scroll = 0
        self.hits = []
        self.tick_ids = []
        self.last_clock = ''
        self.last_clock_key = ''
        self.scan_y = 0
        self.pulse = 0
        self.last_lock_visual = None
        self.shown_dev_key = None
        self.page = 'overview'
        self.dev_idx = 0
        self._auto_page = True
        self.ov_key = None
        self.ov_knob_pos = 0.0
        self._ov_anim_gen = 0
        self.cam_photo = None
        self.cam_img_item = None
        self.cam_status = None
        self.cam_last_ts = 0.0
        self.cam_ui_n = 0
        self.cam_ui_t = 0.0
        self._cam_active = False

        self.draw_static()
        self.draw_overview()
        self.draw_cam_detail()
        _init_page = os.environ.get('OK3576_PREVIEW_PAGE', '')
        self.set_page(_init_page if _init_page in ('overview', 'lock', 'cam') else 'overview')
        # 清掉初始化期间可能排队的触摸事件，确保开机停在设备卡片页
        state['touches'].clear()
        # touch now handled by touch_reader_loop (tap + swipe); X pointer bindings disabled

        self.root.after(100, self.tick_clock)
        self.root.after(150, self.tick_ui)
        self._blink_on = True
        self._ever_ha = False
        self._ever_mat = False
        self._ha_state = 'prep'
        self._mat_state = 'prep'
        self.root.after(500, self._blink_tick)
        self.root.after(60, self.drain_touches)
        pass  # scan-line animation disabled (low CPU)

    # ---------- helpers ----------
    def text(self, x, y, s='', font=None, fill=FG, anchor='nw', tags=(), justify='left'):
        return self.c.create_text(x, y, text=s, font=font, fill=fill, anchor=anchor, tags=tags, justify=justify)

    def card(self, box, title=None, tag=None, edge=CARD_EDGE):
        x0, y0, x1, y1 = box
        poly_tags = ('card',) + ((tag,) if tag else ())
        # Apple 层级：柔和纸影 + 1px hairline，无赛博角标
        self.c.create_polygon(chamfer(x0, y0 + 2, x1, y1 + 2, CARD_R),
                              fill=SHADOW, outline='', tags=('card',))
        self.c.create_polygon(chamfer(x0, y0, x1, y1, CARD_R),
                              fill=CARD, outline=edge, width=1, tags=poly_tags)
        if title:
            self.text(x0 + 20, y0 + 13, title, self.f_ui(10, 'bold'), MUTED, tags=('static',))
        return poly_tags

    # ---------- static drawing ----------
    def draw_static(self):
        c = self.c
        # grid（亮白主题下与背景同色，完全不画，减少 canvas item 与重绘开销）
        if GRID != BG:
            for x in range(0, self.W + 1, 32):
                c.create_line(x, 0, x, self.H, fill=GRID, width=1, tags=('grid',))
            for y in range(0, self.H + 1, 32):
                c.create_line(0, y, self.W, y, fill=GRID, width=1, tags=('grid',))
        # header：48px 均分 8pt 网格，单行同基线
        c.create_rectangle(0, 0, self.W, 48, fill=HEAD_BG, outline='', tags=('head',))
        c.create_line(0, 48, self.W, 48, fill=HEAD_LINE, width=1, tags=('head',))
        self.text(20, 14, 'OK3576-C', self.f_ui(16, 'bold'), CYAN)
        self.text(136, 14, 'Author: I77', self.f_ui(16, 'bold'), MUTED)
        # 服务状态用图形表达（无状态文字）：实心=在线，空心圆环=离线，闪烁黑点=准备中
        # 与 LOAD/WLAN 同一垂直中线（anchor=e / w 以 y=17 居中）
        self.h_ha_dot = c.create_oval(452, 12, 464, 24, fill='', outline=SLATE, width=2)
        self.text(471, 17, 'HA', self.f_ui(11), MUTED, anchor='w')
        self.h_m_dot = c.create_oval(513, 12, 525, 24, fill='', outline=SLATE, width=2)
        self.text(532, 17, 'MATTER', self.f_ui(11), MUTED, anchor='w')
        self.h_res = self.text(836, 17, 'LOAD --  ·  CPU --%  ·  GPU --%', self.f_ui(11), MUTED, anchor='e')
        self.h_wifi = self.text(1004, 17, 'WLAN --', self.f_ui(11), MUTED, anchor='e')

        # time panel：40:13 光学比例，时钟底边与天气底边对齐，统一 20px 内边距
        self.card(self.TIME_BOX)
        self.t_clock = self.text(40, 68, '--:--:--', self.f_ui(38, 'normal'), WHITE)
        self.t_date = self.text(40, 128, '', self.f_cjk(13), MUTED)
        self.t_loc = self.text(632, 72, '', self.f_cjk(13), MUTED, anchor='ne')
        self.t_wea = self.text(632, 92, '--°C', self.f_cjk(22, 'bold'), FG, anchor='ne')

        # lock hero card（单独归入 lockpage 标签，非详情页隐藏，避免 Tk 重绘被遮挡的大面积矢量元素）
        _lp_before = set(c.find_all())
        self.card(self.LOCK_BOX, 'DOOR LOCK  //  MATTER', tag='lock_card')
        x0, y0, x1, y1 = self.LOCK_BOX
        # gauge
        self.cx, self.cy = 176, 374
        cx, cy = self.cx, self.cy
        c.create_oval(cx - 84, cy - 84, cx + 84, cy + 84, fill=DARK_1, outline=DARK_2, width=2)
        c.create_oval(cx - 76, cy - 76, cx + 76, cy + 76, outline=DARK_2, width=1)
        self.g_arc = c.create_arc(cx - 96, cy - 96, cx + 96, cy + 96, start=90, extent=359.9,
                                  style='arc', outline=CYAN, width=4)
        self.g_inner = c.create_arc(cx - 68, cy - 68, cx + 68, cy + 68, start=90, extent=359.9,
                                    style='arc', outline=DARK_3, width=1)
        for i in range(60):
            ang = math.radians(i * 6 - 90)
            r1 = 102
            r2 = 112 if i % 5 == 0 else 108
            self.tick_ids.append(c.create_line(cx + r1 * math.cos(ang), cy + r1 * math.sin(ang),
                                               cx + r2 * math.cos(ang), cy + r2 * math.sin(ang),
                                               fill=DARK_3, width=2 if i % 5 == 0 else 1))
        # lock icon（亮白主题用细线描边，避免粗黑块）
        self.icon_body = c.create_rectangle(cx - 32, cy + 2, cx + 32, cy + 40, fill=ICON_W, outline=CYAN, width=BODY_LW)
        self.icon_key1 = c.create_oval(cx - 6, cy + 12, cx + 6, cy + 24, fill=CYAN, outline='')
        self.icon_key2 = c.create_line(cx, cy + 22, cx, cy + 33, fill=CYAN, width=3)
        self.shack_locked = [
            c.create_arc(cx - 22, cy - 32, cx + 22, cy + 10, start=0, extent=180, style='arc', outline=CYAN, width=ICON_LW),
            c.create_line(cx - 22, cy - 11, cx - 22, cy + 2, fill=CYAN, width=ICON_LW),
            c.create_line(cx + 22, cy - 11, cx + 22, cy + 2, fill=CYAN, width=ICON_LW),
        ]
        self.shack_open = [
            c.create_arc(cx - 38, cy - 46, cx + 6, cy - 4, start=0, extent=180, style='arc', outline=CYAN, width=ICON_LW),
            c.create_line(cx - 38, cy - 25, cx - 38, cy - 8, fill=CYAN, width=ICON_LW),
            c.create_line(cx + 6, cy - 25, cx + 6, cy - 2, fill=CYAN, width=ICON_LW),
        ]
        # lock right side texts：与仪表盘共垂直中轴，统一 20px 右内边距
        rx = 318
        self.l_state_cn = self.text(rx, 286, '--', self.f_cjk(42, 'bold'), FG)
        self.l_state_en = self.text(rx + 2, 358, '', self.f_mono(15, 'bold'), FG)
        self.c.create_line(rx, 388, 632, 388, fill=DARK_3, width=1)
        self.l_row2 = self.text(rx, 402, '', self.f_cjk(10), MUTED)
        # button
        self.btn_bg = c.create_polygon(chamfer(rx, 476, 632, 526, 10), fill=DARK_6, outline=CYAN, width=2, tags=('btn',))
        self.btn_txt = self.text((rx + 632) // 2, 501, '', self.f_cjk(15, 'bold'), CYAN, anchor='center')
        self.l_hint = self.text((rx + 632) // 2, 544, '', self.f_cjk(10), MUTED, anchor='center')
        self.l_err = self.text(rx, 438, '', self.f_cjk(10), RED)
        # scan line inside lock card
        self.scan = c.create_line(x0 + 4, y0 + 6, x1 - 4, y0 + 6, fill=DARK_3, width=1)

        # 把锁详情页的所有静态元素归组，非 lock 页整组隐藏
        for _it in c.find_all():
            if _it not in _lp_before:
                c.addtag_withtag('lockpage', _it)

        # telemetry card：统一 20px 内边距，36px 行距
        self.card(self.TELEM_BOX, 'SYSTEM TELEMETRY')
        self.te_rows = []
        rows = [('CPU TEMP', '°C', 0), ('MEMORY', '%', 1), ('DISK', '%', 2)]
        y = 104
        for label, unit, idx in rows:
            self.text(688, y, label, self.f_ui(10), MUTED)
            v = self.text(984, y - 1, '--', self.f_ui(12, 'bold'), FG, anchor='ne')
            c.create_line(688, y + 20, 984, y + 20, fill=TRACK_BG, width=5, capstyle=tk.ROUND)
            fill = c.create_line(688, y + 20, 688, y + 20, fill=CYAN, width=5, capstyle=tk.ROUND)
            self.te_rows.append({'value': v, 'fill': fill, 'label': label})
            y += 36
        self.text(688, 212, 'UPTIME', self.f_ui(10), MUTED)
        self.te_uptime = self.text(984, 211, '--', self.f_ui(12, 'bold'), FG, anchor='ne')

        # devices card
        self.card(self.DEV_BOX, 'MATTER DEVICES')
        self.dev_empty = self.text(836, 380, '配对 Matter 灯/开关后自动出现', self.f_cjk(10), MUTED, anchor='center')

        # log card
        self.card(self.LOG_BOX, 'EVENT LOG')
        self.log_lines = []
        for i in range(4):
            self.log_lines.append(self.text(688, 474 + i * 22, '', self.f_cjk(10), MUTED))

    # ---------- device overview layer (L0) ----------
    def draw_overview(self):
        c = self.c
        T = ('ov',)
        # '设备' back chip removed from UI; invisible back hotzone + swipe still active
        x0, y0, x1, y1 = self.LOCK_BOX
        c.create_polygon(chamfer(x0, y0, x1, y1, CARD_R), fill=CARD, outline=CARD_EDGE, width=1, tags=T)
        self.text(x0 + 20, y0 + 13, 'DEVICES  //  MATTER', self.f_ui(10, 'bold'), MUTED, tags=T)
        # 内卡片左右对称 (24px 内边距)，垂直居于主卡内容区
        ix0, iy0, ix1, iy1 = 44, 216, 628, 504
        c.create_polygon(chamfer(ix0, iy0, ix1, iy1, 16), fill=CARD, outline=DARK_3, width=1, tags=T)
        # vertical separator: left text column | right switch column
        c.create_line(364, 234, 364, 486, fill=DARK_3, width=1, tags=T + ('ovsep',))
        # ---------- left column: text & hints ----------
        self.ov_name = self.text(76, 238, 'DOOR LOCK', self.f_ui(15, 'bold'), WHITE, tags=T)
        self.ov_meta = self.text(76, 264, '', self.f_cjk(10), MUTED, tags=T)
        CY = 360  # 内卡垂直中轴：状态文字与开关共轴
        self.ov_state_cn = self.text(76, CY, '--', self.f_cjk(42, 'bold'), FG, anchor='w', tags=T)
        self.ov_state_en = self.text(276, CY - 15, '', self.f_mono(13, 'bold'), FG, anchor='w', tags=T)
        self.ov_rel = self.text(276, CY + 12, '', self.f_cjk(11), MUTED, anchor='w', tags=T)
        self.ov_hint = self.text(76, 458, '轻点开关开/关锁  ·  点卡片看详情', self.f_cjk(10), MUTED, tags=T)
        # ---------- right column: horizontal pill switch ----------
        self.ov_idx = self.text(608, 232, '1 / 1', self.f_mono(11, 'bold'), MUTED, anchor='ne', tags=T)

        def rr(x0k, y0k, x1k, y1k, rad, n=5):
            pts = []
            for (cxx, cyy, a0) in ((x1k - rad, y0k + rad, -90), (x1k - rad, y1k - rad, 0),
                                   (x0k + rad, y1k - rad, 90), (x0k + rad, y0k + rad, 180)):
                for ii in range(n + 1):
                    aa = math.radians(a0 + 90.0 * ii / n)
                    pts.extend((cxx + rad * math.cos(aa), cyy + rad * math.sin(aa)))
            return pts

        # track rim + track (both full capsules), centered on CY
        c.create_polygon(rr(382, CY - 42, 606, CY + 42, 42), fill=TRACK_BG, outline='', tags=T + ('ovlockui', 'ovtrackrim'))
        c.create_polygon(rr(384, CY - 40, 604, CY + 40, 40), fill=TRACK_IN, outline='', tags=T + ('ovlockui', 'ovtrack'))
        # knob rim + knob (both full capsules; travel 98px)
        c.create_polygon(rr(390, CY - 34, 506, CY + 34, 34), fill=KNOB, outline='', tags=T + ('ovlockui', 'ovknob', 'ovknobrim'))
        c.create_polygon(rr(392, CY - 32, 504, CY + 32, 32), fill=GREEN, outline='', tags=T + ('ovlockui', 'ovknob', 'ovknobbody'))
        kcx, kcy = 448, CY
        c.create_polygon(rr(kcx - 15, kcy - 5, kcx + 15, kcy + 15, 4), fill=ICON_W, outline='', tags=T + ('ovlockui', 'ovknob', 'ovkicon'))
        c.create_oval(kcx - 3, kcy + 1, kcx + 3, kcy + 7, fill=ICON_D, outline='', tags=T + ('ovlockui', 'ovknob', 'ovkkey'))
        c.create_line(kcx, kcy + 7, kcx, kcy + 11, fill=ICON_D, width=2, tags=T + ('ovlockui', 'ovknob', 'ovkkey'))
        c.create_arc(kcx - 10, kcy - 24, kcx + 10, kcy - 4, start=0, extent=180, style='arc', outline=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_closed'))
        c.create_line(kcx - 10, kcy - 14, kcx - 10, kcy - 4, fill=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_closed'))
        c.create_line(kcx + 10, kcy - 14, kcx + 10, kcy - 4, fill=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_closed'))
        c.create_arc(kcx - 2, kcy - 26, kcx + 18, kcy - 6, start=0, extent=180, style='arc', outline=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_open'))
        c.create_line(kcx - 2, kcy - 16, kcx - 2, kcy - 4, fill=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_open'))
        # 分页指示统一收到底部圆点行，不侵入状态文字或卡片边缘
        mid = (x0 + x1) // 2
        self.ov_prev = self.text(mid - 48, 538, '\u2039', self.f_ui(17), MUTED, anchor='center', tags=T)
        self.ov_next = self.text(mid + 48, 538, '\u203a', self.f_ui(17), MUTED, anchor='center', tags=T)
        self.ov_dots = []
        for i in range(6):
            dx = mid + (i - 2.5) * 16
            self.ov_dots.append(c.create_oval(dx - 4, 534, dx + 4, 542, fill=DARK_3, outline=DARK_3, tags=T))
        c.itemconfigure('ov', state='hidden')


    def draw_cam_detail(self):
        """Display-only preview page for CAM1 OV13855 (covers lock detail layer)."""
        c = self.c
        T = ('camui',)
        x0, y0, x1, y1 = self.LOCK_BOX
        c.create_polygon(chamfer(x0, y0, x1, y1, CARD_R), fill=CARD, outline=CARD_EDGE, width=1, tags=T)
        self.text(x0 + 20, y0 + 13, 'CAM1 实时预览', self.f_cjk(11, 'bold'), MUTED, tags=T)
        # 取景框 584x328（16:9），画面等比铺满无留白
        c.create_polygon(chamfer(44, 208, 628, 536, 14), fill=CAM_BG, outline=DARK_3, width=1, tags=T)
        self.cam_img_item = c.create_image(336, 372, tags=T)
        self.cam_status = self.text(44, 548, '3A 收敛中…', self.f_cjk(10), AMBER, tags=T)
        self.text(628, 548, '左右滑动切换 · 上滑返回', self.f_cjk(10), MUTED, anchor='ne', tags=T)
        c.itemconfigure(T, state='hidden')

    def update_cam_frame(self):
        if not self.cam_status:
            return
        live = self._cam_active and not state.get('cam_err') and bool(state.get('cam_live'))
        txt = '实时预览' if live else ('预览异常' if state.get('cam_err') else '3A 收敛中…')
        col = GREEN if live else AMBER
        try:
            self.c.itemconfigure(self.cam_status, text=txt, fill=col)
        except Exception:
            pass

    def set_page(self, page):
        _t0 = time.time()
        self.page = page
        state['page'] = page
        self.ov_key = None
        self.last_lock_visual = None
        try:
            self.c.delete('ripple')
        except Exception:
            pass
        try:
            if self._cam_active and page != 'cam':
                self._cam_active = False
                threading.Thread(target=stop_cam_preview, daemon=True).start()
            if page == 'cam':
                self.c.itemconfigure('lockpage', state='hidden')
                self.c.itemconfigure('ov', state='hidden')
                self.c.itemconfigure('camui', state='normal')
                self.c.tag_raise('camui')
                self._cam_active = True
                threading.Thread(target=start_cam_preview, daemon=True).start()
            elif page == 'overview':
                self.c.itemconfigure('lockpage', state='hidden')
                self.c.itemconfigure('camui', state='hidden')
                self.c.itemconfigure('ov', state='normal')
                self.c.tag_raise('ov')
                self.update_overview()
            else:
                self.c.itemconfigure('camui', state='hidden')
                self.c.itemconfigure('ov', state='hidden')
                self.c.itemconfigure('lockpage', state='normal')
                try:
                    self.c.delete('ripple')
                except Exception:
                    pass
        except Exception:
            pass
        try:
            with open('/tmp/gui_perf.log', 'a') as f:
                f.write('%s set_page %s %.3fs\n' % (time.strftime('%H:%M:%S'), page, time.time() - _t0))
        except Exception:
            pass

    def update_overview(self):
        devs = all_devices()
        n = len(devs)
        if n and self.dev_idx >= n:
            self.dev_idx = 0
        d = devs[self.dev_idx] if n else None
        is_cam = bool(d and d.get('type') == 'cam')
        mode = 'idle'
        if d is None:
            cn, en, col = '无设备', 'NO DEVICE', SLATE
            meta = '等待 Matter 设备接入…'
        elif is_cam:
            ok = bool(state.get('cam_ok'))
            cn, en, col, mode = ('正常' if ok else '摄像头离线'), '', (GREEN if ok else AMBER), 'idle'
            meta = 'CAM1 · 实时预览'
        else:
            raw = d['state']
            online = bool(state['ws'] and state['matter'] and d['avail'] and state.get('lock_ping') is not False)
            if not state['ws'] or not state['matter']:
                cn, en, col, mode = '服务离线', 'OFFLINE', SLATE, 'offline'
            elif not online:
                cn, en, col, mode = '设备离线', 'OFFLINE', AMBER, 'offline'
            elif raw == 1:
                cn, en, col, mode = '已锁定', 'LOCKED', GREEN, 'locked'
            elif raw == 2:
                cn, en, col, mode = '已解锁', 'UNLOCKED', RED, 'unlocked'
            elif raw == 0:
                cn, en, col, mode = '动作中', 'ACTUATING', AMBER, 'actuating'
            else:
                cn, en, col, mode = '未知', 'UNKNOWN', SLATE, 'idle'
            meta = 'Matter 门锁 · %s' % ('在线' if online else '离线')
        if d is not None and not is_cam and self.busy:
            cn, en, col, mode = '动作中', 'ACTUATING', AMBER, 'actuating'
        ts = state.get('lock_raw_ts') or 0
        rel = ''
        rel_col = MUTED
        if mode == 'offline':
            # Offline: show only the large status label, no small text
            en = ''
            rel = ''
            rel_col = MUTED
        elif d is None or is_cam:
            en = ''
            rel = ''
        elif ts:
            sec = max(0, int(time.time() - ts))
            if sec < 5:
                rel = '\u521a\u521a'
            elif sec < 60:
                rel = '%d \u79d2\u524d' % sec
            elif sec < 3600:
                rel = '%d \u5206\u949f\u524d' % (sec // 60)
            else:
                rel = '%d \u5c0f\u65f6\u524d' % (sec // 3600)
        if mode == 'locked':
            kcol, tcol, krim, trim = GREEN, TRACK_IN, KNOB, TRACK_BG
        elif mode == 'unlocked':
            kcol, tcol, krim, trim = ST_OPEN
        elif mode == 'actuating':
            kcol, tcol, krim, trim = ST_ACT
        else:
            kcol, tcol, krim, trim = ST_OFF
        # 相对时间单独更新，避免每秒整页重算导致滑动掉帧
        key = (self.dev_idx, n, is_cam, cn, en, col, meta, rel_col, kcol, tcol, mode)
        if key == self.ov_key:
            if rel != getattr(self, '_ov_rel_txt', None):
                self._ov_rel_txt = rel
                try:
                    c0 = self.c
                    c0.itemconfigure(self.ov_rel, text=rel)
                except Exception:
                    pass
            return
        self.ov_key = key
        self._ov_rel_txt = rel
        c = self.c
        c.itemconfigure(self.ov_name, text=('CAMERA' if is_cam else ('DOOR LOCK' if d else 'NO DEVICE')))
        if is_cam:
            c.coords(self.ov_state_cn, 336, 360)
            c.itemconfigure(self.ov_state_cn, text=cn, fill=col, font=self.f_cjk(42, 'bold'), anchor='center')
        else:
            c.coords(self.ov_state_cn, 76, 360)
            c.itemconfigure(self.ov_state_cn, text=cn, fill=col, font=self.f_cjk(34 if len(cn) >= 4 else 42, 'bold'), anchor='w')
        c.itemconfigure(self.ov_state_en, text=en, fill=col)
        c.itemconfigure(self.ov_rel, text=rel, fill=rel_col)
        c.itemconfigure(self.ov_meta, text=meta)
        c.itemconfigure(self.ov_idx, text='%d / %d' % (min(self.dev_idx + 1, max(n, 1)), max(n, 1)))
        c.itemconfigure('ovlockui', state=('hidden' if is_cam else 'normal'))
        c.itemconfigure('ovsep', state=('hidden' if is_cam else 'normal'))
        c.itemconfigure('ovtrack', fill=tcol)
        c.itemconfigure('ovtrackrim', fill=trim)
        c.itemconfigure('ovknobbody', fill=kcol)
        c.itemconfigure('ovknobrim', fill=krim)
        try:
            c.itemconfigure(self.ov_hint, text=('点卡片查看实时画面' if is_cam else '轻点开关开/关锁  ·  点卡片看详情'))
        except Exception:
            pass
        if not is_cam:
            opened = 'normal' if mode == 'unlocked' else 'hidden'
            try:
                c.itemconfigure('ovshack_closed', state=('hidden' if opened == 'normal' else 'normal'))
                c.itemconfigure('ovshack_open', state=opened)
            except Exception:
                pass
        n_vis = min(n, len(self.ov_dots))
        mid = (self.LOCK_BOX[0] + self.LOCK_BOX[2]) // 2
        for i, dot in enumerate(self.ov_dots):
            if i < n_vis:
                dx = mid + (i - (n_vis - 1) / 2.0) * 16
                c.coords(dot, dx - 4, 534, dx + 4, 542)
                c.itemconfigure(dot, state='normal', fill=(CYAN if i == self.dev_idx else DARK_3),
                                outline=(CYAN if i == self.dev_idx else DARK_3))
            else:
                c.itemconfigure(dot, state='hidden')
        st = 'normal' if n > 1 else 'hidden'
        for it in (self.ov_prev, self.ov_next):
            c.itemconfigure(it, state=st)
        if mode == 'locked':
            self.ov_knob_anim(0.0)
        elif mode == 'unlocked':
            self.ov_knob_anim(1.0)

    def ov_knob_set(self, frac):
        cur = getattr(self, 'ov_knob_pos', 0.0)
        dx = (frac - cur) * 98.0
        if abs(dx) > 0.3:
            try:
                self.c.move('ovknob', dx, 0)
            except Exception:
                pass
        self.ov_knob_pos = frac

    def ov_knob_anim(self, target):
        if abs(getattr(self, 'ov_knob_pos', 0.0) - target) < 0.02:
            self.ov_knob_set(target)
            return
        self._ov_anim_gen = getattr(self, '_ov_anim_gen', 0) + 1
        gen = self._ov_anim_gen
        start = getattr(self, 'ov_knob_pos', 0.0)
        steps = 8

        def step(i=1):
            if gen != getattr(self, '_ov_anim_gen', 0):
                return
            try:
                self.ov_knob_set(start + (target - start) * (i / float(steps)))
            except Exception:
                pass
            if i < steps:
                self.root.after(30, lambda: step(i + 1))

        step(1)

    def toast(self, msg, secs=1.6):
        state['err'] = msg
        state['err_until'] = time.time() + secs
        self.last_lock_visual = None
        try:
            if self.page == 'overview':
                self.c.itemconfigure(self.ov_hint, text=msg)
                self.root.after(int(secs * 1000), self._reset_ov_hint)
        except Exception:
            pass

    def _reset_ov_hint(self):
        try:
            self.c.itemconfigure(self.ov_hint, text='轻点开关开/关锁  ·  点卡片看详情')
        except Exception:
            pass

    def on_swipe(self, direction, x0=None, y0=None):
        try:
            with open('/tmp/gui_touch.log', 'a') as f:
                f.write('%s swipe %s page=%s\n' % (time.strftime('%H:%M:%S'), direction, self.page))
        except Exception:
            pass
        # 列表区域内上下滑只滚动列表，不触发页面返回/详情
        if x0 is not None and y0 is not None and direction in ('up', 'down'):
            dx0, dy0, dx1, dy1 = self.DEV_BOX
            if dx0 <= x0 <= dx1 and dy0 <= y0 <= dy1:
                self.scroll_devices(direction)
                return
            lx0, ly0, lx1, ly1 = self.LOG_BOX
            if lx0 <= x0 <= lx1 and ly0 <= y0 <= ly1:
                self.scroll_log(direction)
                return
        if direction == 'up':
            if self.page in ('lock', 'cam'):
                self._auto_page = False
                self.set_page('overview')
            return
        if direction == 'down':
            if self.page == 'overview':
                self._auto_page = False
                devs = all_devices()
                d = devs[self.dev_idx] if self.dev_idx < len(devs) else None
                self.set_page('cam' if (d and d.get('type') == 'cam') else 'lock')
            return
        devs = all_devices()
        n = len(devs)
        if n <= 1:
            if direction == 'prev' and self.page == 'lock':
                self._auto_page = False
                self.set_page('overview')
                return
            if self.page == 'overview':
                try:
                    self.c.itemconfigure(self.ov_hint, text='仅 1 台设备 · 无法切换')
                    self.root.after(1200, self._reset_ov_hint)
                except Exception:
                    pass
            else:
                self.toast('仅 1 台设备')
            return
        self._auto_page = False
        step = 1 if direction == 'next' else -1
        self.dev_idx = (self.dev_idx + step) % n
        self.ov_key = None
        if self.page == 'overview':
            self.update_overview()
        elif self.page in ('lock', 'cam'):
            nd = devs[self.dev_idx]
            self.set_page('cam' if nd.get('type') == 'cam' else 'lock')

    def scroll_devices(self, direction):
        rows = 1 + len(state['onoff'])
        max_scroll = max(0, rows - 2)
        delta = 1 if direction == 'up' else -1
        old = self.dev_scroll
        self.dev_scroll = max(0, min(max_scroll, old + delta))
        if self.dev_scroll != old:
            self.shown_dev_key = None
            self.redraw_devices(force=True)

    def scroll_log(self, direction):
        max_scroll = max(0, len(state['events']) - len(self.log_lines))
        delta = 1 if direction == 'up' else -1
        old = self.log_scroll
        self.log_scroll = max(0, min(max_scroll, old + delta))
        if self.log_scroll != old:
            self._c_log = None
            self.update_log()

    # ---------- touch ----------
    def hit_test(self, x, y):
        lx0, ly0, lx1, ly1 = self.LOCK_BOX
        if 684 <= x <= 984 and 300 <= y <= 342:
            return (684, 300, 984, 342, 'toplist', None)
        if self.page == 'overview':
            if lx0 <= x <= lx1 and ly0 <= y <= ly1:
                cur = all_devices()
                n = len(cur)
                if n > 1:
                    if 264 <= x <= 312 and 516 <= y <= 560:
                        return (264, 516, 312, 560, 'prev', None)
                    if 360 <= x <= 408 and 516 <= y <= 560:
                        return (360, 516, 408, 560, 'next', None)
                if self.dev_idx < len(cur) and cur[self.dev_idx].get('type') != 'cam' and 382 <= x <= 606 and 318 <= y <= 402:
                    return (382, 318, 606, 402, 'ovlock', None)
                return (lx0, ly0, lx1, ly1, 'device', None)
            return None
        for h in self.hits:
            hx0, hy0, hx1, hy1, kind, data = h
            if hx0 <= x <= hx1 and hy0 <= y <= hy1:
                return h
        if self.page == 'cam':
            return None
        if 500 <= x <= 652 and 168 <= y <= 330:
            return (500, 168, 652, 330, 'back', None)
        if lx0 <= x <= lx1 and ly0 <= y <= ly1:
            return (lx0, ly0, lx1, ly1, 'lock', None)
        return None

    def ripple(self, x, y):
        col = CYAN
        steps = 5

        def step(i):
            try:
                self.c.delete('ripple')
                if i > steps:
                    return
                r = 6 + i * 7
                self.c.create_oval(x - r, y - r, x + r, y + r, outline=col, width=2, tags=('ripple',))
                self.root.after(40, step, i + 1)
            except Exception:
                pass
        step(0)

    def _reset_lock_edge(self):
        try:
            self.c.itemconfigure('lock_card', outline=CARD_EDGE)
            self.last_lock_visual = None
        except Exception:
            pass

    def direct_touch(self, x, y):
        if y < GHOST_Y or x < 0 or y < 0 or x >= self.W or y >= self.H:
            return
        class _Ev(object):
            pass
        e = _Ev()
        e.x = x
        e.y = y
        try:
            self.on_press(e)
        except Exception:
            pass

    def on_press(self, ev):
        now = time.time()
        hit = self.hit_test(ev.x, ev.y)
        if not hit:
            return
        kind = hit[4]
        # 仅命中热区才写日志，避免鬼触 NONE 高频 open/write 阻塞主线程
        try:
            with open('/tmp/gui_touch.log', 'a') as f:
                f.write('%s press %d,%d %s\n' % (time.strftime('%H:%M:%S'), ev.x, ev.y, kind))
        except Exception:
            pass
        if kind not in ('device', 'back', 'prev', 'next', 'toplist'):
            self.ripple(ev.x, ev.y)
        if kind in ('device', 'back', 'prev', 'next', 'toplist'):
            if now - self.last_nav < 0.35:
                return
            self.last_nav = now
            self.last_tap = now
            if kind == 'device':
                self._auto_page = False
                devs = all_devices()
                d = devs[self.dev_idx] if self.dev_idx < len(devs) else None
                self.set_page('cam' if (d and d.get('type') == 'cam') else 'lock')
            elif kind in ('toplist', 'back'):
                self._auto_page = False
                self.set_page('overview')
            elif kind == 'prev':
                self.on_swipe('prev')
            elif kind == 'next':
                self.on_swipe('next')
            return
        if now - self.last_tap < 0.9:
            return
        self.last_tap = now
        if kind in ('lock', 'ovlock'):
            try:
                self.c.itemconfigure('lock_card', outline=AMBER)
            except Exception:
                pass
            self.root.after(180, self._reset_lock_edge)
            self.toggle_lock()
        elif kind == 'switch':
            self.toggle_switch(hit[5])

    def on_release(self, ev):
        pass

    def lock_online(self):
        return bool(state['ws'] and state['lock_avail'] and state.get('lock_ping') is not False)

    def toggle_lock(self):
        if self.busy:
            add_event('指令执行中，请稍候')
            return
        if time.time() < self.cooldown_until:
            return
        st = state['lock']
        if not self.lock_online():
            self.toast('门锁离线 · 指令未发送', 2.5)
            add_event('门锁离线，等待设备上线')
            return
        if st == 'locked':
            cmd, label = 'UnlockDoor', '开锁'
        elif st == 'unlocked':
            cmd, label = 'LockDoor', '上锁'
        elif st == 'transient' and time.time() - state.get('lock_raw_ts', 0) > 12:
            cmd, label = 'LockDoor', '补发上锁'
        elif st == 'transient':
            add_event('门锁动作中，请稍候')
            return
        else:
            add_event('门锁状态未知，请稍候')
            return
        state['lock_raw_ts'] = time.time()
        lk = state['lock_node'] or {'node': 1, 'ep': 1}
        node, ep = lk.get('node', 1), lk.get('ep', 1)
        self.busy = True
        self.busy_until = time.time() + 7
        self.busy_label = label
        self.cooldown_until = time.time() + 2.0
        self.last_lock_visual = None
        add_event('>>> %s (node %s)' % (cmd, node))
        try:
            self.last_lock_visual = None
            self.update_lock(force=True)
            self.ov_key = None
            if self.page == 'overview':
                self.update_overview()
        except Exception:
            pass

        def work():
            try:
                ok, msg = send_cmd(node, ep, 257, cmd, {'PINCode': PIN_B64}, timed=True)
                if ok:
                    add_event('%s 指令已下发' % label)
                else:
                    state['err'] = '%s失败: %s' % (label, msg[:34])
                    state['err_until'] = time.time() + 8
                    add_event('%s失败: %s' % (label, msg[:22]))
                    low = msg.lower()
                    if 'timeout' in low or 'unreachable' in low or 'no route' in low:
                        state['ping_fail'] = 2
                        state['lock_ping'] = False
            finally:
                self.busy = False
                self.busy_until = 0
                self.cooldown_until = time.time() + 1.2
                self.last_lock_visual = None
        threading.Thread(target=work, daemon=True).start()

    def toggle_switch(self, sw):
        if self.busy:
            add_event('指令执行中，请稍候')
            return
        if time.time() < self.cooldown_until:
            return
        node, ep, on = sw['node'], sw['ep'], sw['on']
        cmd = 'Off' if on else 'On'
        label = '关闭' if on else '打开'
        self.busy = True
        self.busy_until = time.time() + 6
        self.busy_label = label
        self.cooldown_until = time.time() + 1.5
        add_event('>>> %s (node %s)' % (cmd, node))

        def work():
            try:
                ok, msg = send_cmd(node, ep, 6, cmd, {}, timed=False)
                if ok:
                    with STATE_LOCK:
                        nd = nodes.setdefault(node, {'available': True, 'attrs': {}})
                        nd.setdefault('attrs', {})['%d/6/0' % ep] = (cmd == 'On')
                    derive()
                    add_event('%s 指令已下发' % label)
                else:
                    add_event('%s失败: %s' % (label, msg[:22]))
            finally:
                self.busy = False
                self.busy_until = 0
                self.cooldown_until = time.time() + 1.0
        threading.Thread(target=work, daemon=True).start()

    # ---------- animations ----------
    def animate(self):
        try:
            x0, y0, x1, y1 = self.LOCK_BOX
            self.scan_y += 18
            if self.scan_y > (y1 - y0 - 12):
                self.scan_y = 6
            yy = y0 + self.scan_y
            pass  # scan animation disabled for test
        except Exception:
            pass
        pass  # scan-line animation disabled (low CPU)

    # ---------- periodic updates ----------
    def tick_clock(self):
        now = datetime.datetime.now()
        s = now.strftime('%H:%M:%S')
        if s != self.last_clock:
            self.last_clock = s
            self.c.itemconfigure(self.t_clock, text=s)
        key = (now.year, now.month, now.day)
        if key != self.last_clock_key:
            self.last_clock_key = key
            wd = '一二三四五六日'[now.weekday()]
            self.c.itemconfigure(self.t_date, text='%d月%d日  ·  星期%s' % (now.month, now.day, wd))
        self.root.after(500, self.tick_clock)

    def update_time_weather(self):
        loc = state['loc'] or {}
        loc_txt = (loc.get('city') or loc.get('region') or '定位中…')
        wea_txt = ('%s  %s°C' % (WMO.get(state['wcode'], '--'), round(state['temp']))) if state['temp'] is not None else '--°C'
        key = (loc_txt, wea_txt)
        if key == self._c_tw:
            return
        self._c_tw = key
        self.c.itemconfigure(self.t_loc, text=loc_txt)
        self.c.itemconfigure(self.t_wea, text=wea_txt)

    def update_status(self):
        c = self.c
        ha = bool(state['ha'])
        mat = bool(state['matter'] and state['ws'])
        cpu = state['cpu']
        cpup = state.get('cpu_pct')
        load = state.get('load')
        mem = state.get('mem_pct')
        disk = state.get('disk_pct')
        ip = state.get('ip') or ''
        gpup = state.get('gpu_pct')
        key = (ha, mat, cpu, ip, cpup, gpup, load, mem, disk)
        if key == self._c_st:
            return
        self._c_st = key
        try:
            load_txt = ('%.2f' % load[0]) if load else '--'
            res_txt = 'LOAD %s  ·  CPU %s  ·  GPU %s' % (
                load_txt,
                ('%d%%' % cpup) if cpup is not None else '--%',
                ('%d%%' % gpup) if gpup is not None else '--%')
            hot = (cpup is not None and cpup > 85) or (gpup is not None and gpup > 85) or (load and load[0] > 4.0)
            self.c.itemconfigure(self.h_res, text=res_txt, fill=(RED if hot else MUTED))
        except Exception:
            pass
        now = time.time()
        if ha:
            self._ever_ha = True
        if mat:
            self._ever_mat = True
        self._ha_state = 'on' if ha else ('prep' if (not self._ever_ha and now - BOOT_TS < 90) else 'off')
        self._mat_state = 'on' if mat else ('prep' if (not self._ever_mat and now - BOOT_TS < 90) else 'off')
        self._apply_status_dots()
        c.itemconfigure(self.h_wifi, text='WLAN ' + (ip if ip else 'LINK'), fill=(MUTED if ip else SLATE))

    def _dot_style(self, st):
        if st == 'on':
            return GREEN, GREEN, 0
        if st == 'prep':
            if self._blink_on:
                return FG, FG, 1
            return '', '', 0
        return '', SLATE, 2

    def _apply_status_dots(self):
        try:
            for dot, st in ((self.h_ha_dot, getattr(self, '_ha_state', 'prep')),
                            (self.h_m_dot, getattr(self, '_mat_state', 'prep'))):
                f, o, w = self._dot_style(st)
                self.c.itemconfigure(dot, fill=f, outline=o, width=w)
        except Exception:
            pass

    def _blink_tick(self):
        self._blink_on = not self._blink_on
        self._apply_status_dots()
        self.root.after(500, self._blink_tick)

    def state_style(self):
        st = state['lock']
        if self.busy:
            return (AMBER, '动作中', 'ACTUATING', 'LOCKSTATE -- · 指令已发送', '请稍候…', 'BUSY')
        if not state['matter'] or not state['ws']:
            return (SLATE, '服务离线', 'OFFLINE', 'matter-server 不可达', '服务离线', 'OFFLINE')
        if not state['lock_avail'] or state.get('lock_ping') is False:
            return (AMBER, '设备离线', 'OFFLINE', '等待设备上线…', '等待设备上线', 'OFFLINE')
        if st == 'locked':
            return (GREEN, '已锁定', 'LOCKED', 'LOCKSTATE 1 · LOCKED', '轻触开锁', 'UNLOCK')
        if st == 'unlocked':
            return (RED, '已解锁', 'UNLOCKED', 'LOCKSTATE 2 · UNLOCKED', '轻触上锁', 'LOCK')
        if st == 'transient' and time.time() - state.get('lock_raw_ts', 0) > 12:
            return (AMBER, '状态异常', 'STALE', 'LOCKSTATE 0 · 超时未确认', '点击重试', 'RETRY')
        if st == 'transient':
            return (AMBER, '动作中', 'ACTUATING', 'LOCKSTATE 0 · MOVING', '动作中…', 'WAIT')
        return (SLATE, '未知', 'UNKNOWN', 'LOCKSTATE --', '轻触重试', 'TOGGLE')

    def update_lock(self, force=False):
        col, cn, en, sub, hint, en_btn = self.state_style()
        lk = state['lock_node']
        node = lk['node'] if lk else '-'
        ep = lk['ep'] if lk else '-'
        raw = lk['state'] if lk else '-'
        err_txt = state['err'] if time.time() < state['err_until'] else ''
        if not err_txt and state['matter'] and (state['lock_avail'] is False or state.get('lock_ping') is False):
            err_txt = '门锁离线 · 等待设备上线…'
        key = (col, cn, en, sub, hint, self.busy, node, ep, raw, err_txt)
        if key == self.last_lock_visual and not force:
            return
        self.last_lock_visual = key
        c = self.c
        c.itemconfigure('lock_card', outline=CARD_EDGE)
        c.itemconfigure(self.l_state_cn, text=cn, fill=col)
        c.itemconfigure(self.l_state_en, text=en, fill=col)
        clean_sub = {
            'LOCKSTATE 1 · LOCKED': '已连接 · Matter 门锁',
            'LOCKSTATE 2 · UNLOCKED': '已连接 · Matter 门锁',
            'LOCKSTATE -- · 指令已发送': '指令已发送',
            'LOCKSTATE 0 · 超时未确认': '状态未确认，请重试',
            'LOCKSTATE 0 · MOVING': '正在动作…',
            'LOCKSTATE --': '等待状态同步',
        }.get(sub, sub)
        c.itemconfigure(self.l_row2, text=clean_sub)
        c.itemconfigure(self.l_err, text=err_txt)
        c.itemconfigure(self.btn_txt, text=hint, fill=col)
        c.itemconfigure(self.btn_bg, outline=col, fill=BTN_BG if not self.busy else BTN_BUSY)
        c.itemconfigure(self.l_hint, text='' if not self.busy else '指令发送中…')
        # gauge + icon
        c.itemconfigure(self.g_arc, outline=col)
        c.itemconfigure(self.g_inner, outline=col)
        c.itemconfigure(self.icon_body, outline=col)
        c.itemconfigure(self.icon_key1, fill=col)
        c.itemconfigure(self.icon_key2, fill=col)
        for i, tid in enumerate(self.tick_ids):
            c.itemconfigure(tid, fill=(col if i % 5 == 0 else DARK_3))
        is_open = (state['lock'] == 'unlocked' and not self.busy)
        for it in self.shack_locked + self.shack_open:
            show = (it in self.shack_open) if is_open else (it in self.shack_locked)
            state_opt = 'normal' if show else 'hidden'
            if c.type(it) == 'line':
                c.itemconfigure(it, state=state_opt, fill=col)
            else:
                c.itemconfigure(it, state=state_opt, outline=col)

    def update_telemetry(self):
        c = self.c
        cpu = state['cpu']
        mem = state['mem_pct']
        disk = state['disk_pct']
        up = state['uptime'] or '--'
        key = (cpu, mem, disk, up)
        if key == self._c_te:
            return
        self._c_te = key
        vals = [
            (cpu, ('%.0f°C' % cpu) if cpu is not None else '--', 100.0),
            (mem, ('%.1f%%' % mem) if mem is not None else '--', 100.0),
            (disk, ('%.1f%%' % disk) if disk is not None else '--', 100.0),
        ]
        for idx, (row, (v, txt, mx)) in enumerate(zip(self.te_rows, vals)):
            c.itemconfigure(row['value'], text=txt)
            frac = 0 if v is None else max(0.0, min(1.0, v / mx))
            w = 296 * frac
            y = 104 + idx * 36
            c.coords(row['fill'], 688, y + 20, 688 + max(2, w), y + 20)
            col = CYAN
            if v is not None and v > 85:
                col = RED
            elif v is not None and v > 70:
                col = AMBER
            c.itemconfigure(row['fill'], fill=col)
        c.itemconfigure(self.te_uptime, text=up)

    def redraw_devices(self, force=False):
        onoff = state['onoff']
        lock = state['lock_node']
        online = self.lock_online()
        key = (self.busy, tuple((o['node'], o['ep'], o['on']) for o in onoff), bool(lock),
               state['lock'], online, self.dev_scroll)
        if key == self.shown_dev_key and not force:
            return
        self.shown_dev_key = key
        c = self.c
        c.delete('devrow')
        self.hits = [h for h in self.hits if h[4] != 'switch']
        rows = [('lock', None)] + [('onoff', o) for o in onoff]
        self.dev_scroll = max(0, min(self.dev_scroll, max(0, len(rows) - 2)))
        y = 300
        for kind, o in rows[self.dev_scroll:self.dev_scroll + 2]:
            c.create_polygon(chamfer(684, y, 984, y + 42, 10), fill=DEVROW_BG, outline=DARK_3, width=1, tags=('devrow',))
            if kind == 'lock':
                c.create_text(698, y + 21, text='DOOR LOCK', font=self.f_ui(11, 'bold'), fill=FG, anchor='w', tags=('devrow',))
                st_col = {'locked': GREEN, 'unlocked': RED, 'transient': AMBER}.get(state['lock'], SLATE)
                st_txt = {'locked': '已锁定', 'unlocked': '已解锁', 'transient': '动作中'}.get(state['lock'], '未知')
                if not online:
                    st_col, st_txt = AMBER, '离线'
                c.create_text(970, y + 21, text=st_txt, font=self.f_cjk(11, 'bold'), fill=st_col, anchor='e', tags=('devrow',))
            else:
                c.create_text(698, y + 21, text='ONOFF  N%s' % o['node'], font=self.f_ui(11, 'bold'), fill=FG, anchor='w', tags=('devrow',))
                x0, y0, x1, y1 = 914, y + 9, 976, y + 33
                on = o['on']
                c.create_polygon(chamfer(x0, y0, x1, y1, 8), fill=(SW_ON_BG if on else SW_OFF_BG),
                                 outline=(GREEN if on else DIM), width=1, tags=('devrow',))
                c.create_text((x0 + x1) // 2, (y0 + y1) // 2, text=('ON' if on else 'OFF'), font=self.f_mono(9, 'bold'),
                              fill=(SW_ON_FG if on else MUTED), tags=('devrow',))
                self.hits.append((x0, y0, x1, y1, 'switch', o))
            y += 52
        c.itemconfigure(self.dev_empty, state=('hidden' if len(rows) > 1 else 'normal'))

    def update_log(self):
        evs = list(state['events'])
        if not evs:
            evs = ['[boot] HUD ready · touch enabled', '[boot] lock control via matter-server WS']
        n = len(self.log_lines)
        self.log_scroll = max(0, min(self.log_scroll, max(0, len(evs) - n)))
        end = len(evs) - self.log_scroll
        evs = evs[max(0, end - n):end]
        while len(evs) < n:
            evs.insert(0, '')
        import re
        lines = []
        for line in evs:
            # 保留时间戳，过滤内部协议字段，只呈现可读摘要
            m = re.match(r'^(\d{2}:\d{2})(?::\d{2})?\s+(.*)$', line)
            ts, msg = (m.group(1), m.group(2)) if m else ('', line)
            msg = re.sub(r'^LOCKSTATE\s+\d+\s*→\s*', '', msg)
            if msg.startswith('>>> '):
                body = msg[4:]
                msg = ('已发送开锁指令' if 'UNLOCK' in body else '已发送上锁指令') if 'LOCK' in body else '指令已发送'
            elif msg.startswith('[boot] HUD ready'):
                msg = '系统就绪'
            elif msg.startswith('[boot] lock control'):
                msg = ''
            if len(msg) > 18:
                msg = msg[:17] + '…'
            col = RED if ('失败' in msg or '离线' in msg) else MUTED
            lines.append(('%s  %s' % (ts, msg) if msg else '', col))
        key = tuple(lines)
        if key == self._c_log:
            return
        self._c_log = key
        for i, (line, col) in enumerate(lines):
            self.c.itemconfigure(self.log_lines[i], text=line, fill=col)

    def drain_touches(self):
        try:
            now = time.time()
            processed = 0
            while state['touches'] and processed < 12:
                _ev = state['touches'].popleft()
                try:
                    # 队尾事件带时间戳：主线程卡顿恢复后，过期的手势直接丢弃，防止旧手势重放
                    _ts = _ev[-1] if len(_ev) >= 4 else now
                    if now - _ts > TOUCH_EVENT_MAX_AGE:
                        continue
                    if _ev[0] == 'tap':
                        self.direct_touch(_ev[1], _ev[2])
                    elif _ev[0] == 'swipe':
                        self.on_swipe(_ev[1], _ev[2] if len(_ev) > 2 else None,
                                      _ev[3] if len(_ev) > 3 else None)
                except Exception:
                    pass
                processed += 1
        except Exception:
            pass
        self.root.after(25, self.drain_touches)

    def tick_ui(self):
        try:
            if self.busy and time.time() > self.busy_until:
                self.busy = False
                self.busy_until = 0
                add_event('%s 超时，请重试' % (self.busy_label or '操作'))
                self.last_lock_visual = None
            self.update_time_weather()
            self.update_status()
            self.update_lock()
            self.update_telemetry()
            self.redraw_devices()
            self.update_log()
            if self.page == 'overview':
                self.update_overview()
            elif self.page == 'cam':
                self.update_cam_frame()
        except Exception:
            try:
                import traceback
                with open('/tmp/gui_err.log', 'a') as f:
                    f.write(time.strftime('%H:%M:%S ') + traceback.format_exc() + '\n')
            except Exception:
                pass
        self.root.after(250, self.tick_ui)


# ---------- direct touch reader (ghost-touch filter) ----------
TOUCH_DEV = os.environ.get('OK3576_TOUCH_DEV', '/dev/input/event5')
GHOST_Y = 12   # 顶部边缘鬼触过滤带（像素）


def touch_reader_loop():
    import select
    import struct as _st
    fd = -1
    while True:
        try:
            fd = os.open(TOUCH_DEV, os.O_RDONLY | os.O_NONBLOCK)
            break
        except Exception:
            time.sleep(1.0)
    slots = {}
    stable = {}   # slot -> (x, y, 首次静止时间)：清理长期不释放的黏滞鬼触
    ghost_pts = []  # 已判定为鬼点的坐标（近期），禁止作为新手势起点
    cur = 0
    active = None
    buf = b''
    pending = bytearray()  # 跨 read 保留的半帧，避免唤醒落在帧中间时丢事件
    last_xy = {'x': None, 'y': None}  # 内核会过滤重复坐标事件，新触点沿用最后坐标
    # 启动时从内核读取当前 ABS_X/ABS_Y，作为首次触摸的坐标兜底
    try:
        import fcntl
        for _code, _key in ((0, 'x'), (1, 'y')):
            _buf = bytearray(24)
            fcntl.ioctl(fd, 0x80184540 | _code, _buf, True)
            _val = _st.unpack_from('i', bytes(_buf), 0)[0]
            if 0 <= _val <= 4096:
                last_xy[_key] = _val
    except Exception:
        pass
    start_ts = time.time()
    # 实时触摸/事件流：OK3576_TOUCH_STREAM=1 时把每帧真实触点与手势落盘
    raw_stream = os.environ.get('OK3576_TOUCH_STREAM') == '1'
    rate_n = 0
    rate_t = time.time()
    stream_buf = []
    stream_flush_t = time.time()

    def flush_stream():
        nonlocal stream_flush_t
        if not stream_buf:
            return
        try:
            with open('/tmp/gui_touch_stream.log', 'a') as f:
                f.write(''.join(stream_buf))
            stream_buf.clear()
        except Exception:
            pass
        stream_flush_t = time.time()

    def stream_log(line):
        stream_buf.append(line)

    def finish(now):
        nonlocal active
        if active is None:
            return
        dx = active['x'] - active['x0']
        dy = active['y'] - active['y0']
        dt = now - active['t0']
        pg = state.get('page')
        gesture = None
        if dy <= -40 and (pg == 'lock' or abs(dy) > abs(dx) * 0.9):
            gesture = ('swipe', 'up')
        elif dy >= 40 and abs(dy) > abs(dx) * 1.2:
            gesture = ('swipe', 'down')
        elif abs(dx) >= 70 and abs(dx) > abs(dy) * 1.6:
            gesture = ('swipe', 'next' if dx < 0 else 'prev')
        elif abs(dx) < 45 and abs(dy) < 45 and dt < 2.5:
            gesture = ('tap', int(active['x0']), int(active['y0']))
        if gesture is not None:
            ts = round(now, 3)
            if gesture[0] == 'swipe':
                state['touches'].append(('swipe', gesture[1],
                                         int(active['x0']), int(active['y0']), ts))
            else:
                state['touches'].append((gesture[0], gesture[1], gesture[2], ts))
            state['touch_stream'].append(('gesture', gesture, ts))
            if raw_stream:
                stream_log('%s %s %s\n' % (time.strftime('%H:%M:%S'), gesture[0],
                                           gesture[1] if len(gesture) > 1 else ''))
        active = None

    while True:
        try:
            r, _, _ = select.select([fd], [], [], 0.5)
            if not r:
                continue
            # 一次排空内核缓冲，避免空闲几分钟后积压的鬼触帧被重放导致卡顿
            chunks = []
            while True:
                try:
                    data = os.read(fd, 24 * 2048)
                except BlockingIOError:
                    break
                if not data:
                    break
                chunks.append(data)
                if len(data) < 24 * 2048:
                    break
            if not chunks:
                time.sleep(0.1)
                continue
            raw = b''.join(chunks)
            # 按事件自带时间戳丢弃 0.5s 前的旧事件；保留跨 read 的半帧，凑齐 SYN_REPORT 才成帧
            now_ev = time.time()
            frames = []
            for k in range(len(raw) // 24):
                tv_sec, tv_usec, _ty, _co, _va = _st.unpack_from('llHHi', raw, k * 24)
                if now_ev - (tv_sec + tv_usec / 1e6) > 0.5:
                    pending.clear()
                    continue
                pending.extend(raw[k * 24:(k + 1) * 24])
                if _ty == 0:
                    frames.append(bytes(pending))
                    pending.clear()
                elif len(pending) > 24 * 64:
                    pending.clear()
            buf = b''.join(frames[-16:])
        except Exception:
            buf = b''
            pending.clear()
            time.sleep(0.2)
            continue
        # 开机 3s 内忽略触摸驱动残留/鬼触，避免误入 CAM1 详情页
        if time.time() - start_ts < 3.0:
            buf = b''
            pending.clear()
            active = None
            slots.clear()
            stable.clear()
            ghost_pts.clear()
            continue
        n = len(buf) // 24
        rate_n += n
        if time.time() - rate_t >= 1.0:
            state['touch_rate'] = round(rate_n / (time.time() - rate_t), 1)
            rate_n = 0
            rate_t = time.time()
        for k in range(n):
            _, _, ty, co, va = _st.unpack_from('llHHi', buf, k * 24)
            if ty == 3:  # EV_ABS
                s = slots.setdefault(cur, {})
                if co == 0x2f:
                    cur = va
                elif co == 0x39:
                    s['id'] = va
                    if va < 0:
                        stable.pop(cur, None)
                    else:
                        # 新触点若内核过滤了重复坐标事件，沿用最后已知坐标
                        if 'x' not in s and last_xy['x'] is not None:
                            s['x'] = last_xy['x']
                        if 'y' not in s and last_xy['y'] is not None:
                            s['y'] = last_xy['y']
                elif co == 0x35 or co == 0:
                    s['x'] = va
                    last_xy['x'] = va
                elif co == 0x36 or co == 1:
                    s['y'] = va
                    last_xy['y'] = va
            elif ty == 1:  # EV_KEY: BTN_TOUCH=0 抬手信号（=1 也可能出现在真实帧，不能用来判鬼触）
                if co == 330 and va == 0:
                    slots.clear()
                    stable.clear()
                    finish(time.time())
            elif ty == 0:  # SYN_REPORT
                now = time.time()
                ghost_pts = [(gx, gy, gt) for (gx, gy, gt) in ghost_pts if now - gt < 120]
                real = []
                stuck = False
                for sid, s in list(slots.items()):
                    if s.get('id', -1) < 0:
                        continue
                    if 'x' not in s and last_xy['x'] is not None:
                        s['x'] = last_xy['x']
                    if 'y' not in s and last_xy['y'] is not None:
                        s['y'] = last_xy['y']
                    if 'x' not in s or 'y' not in s or s['y'] < GHOST_Y:
                        continue
                    p = (s['x'], s['y'])
                    prev = stable.get(sid)
                    if prev is None or prev[0] != p[0] or prev[1] != p[1]:
                        stable[sid] = (p[0], p[1], now)
                    elif now - prev[2] > 1.5:
                        # 同一坐标静止超 1.5s 仍不释放 = 黏滞鬼触
                        slots.pop(sid, None)
                        stable.pop(sid, None)
                        ghost_pts.append((p[0], p[1], now))
                        stuck = True
                        continue
                    real.append(p)
                if active is not None and now - active['t0'] > 2.5:
                    active = None
                if stuck:
                    active = None
                clean = [p for p in real
                         if not any((p[0] - gp[0]) ** 2 + (p[1] - gp[1]) ** 2 <= 24 ** 2
                                    for gp in ghost_pts)]
                if active is None:
                    if clean:
                        clean.sort(key=lambda p: -p[1])
                        gx, gy = clean[0]
                        active = {'x0': gx, 'y0': gy, 'x': gx, 'y': gy, 't0': now, 't': now, 'miss': 0}
                        state['touch_stream'].append(('point', gx, gy, round(now, 3)))
                        if raw_stream:
                            stream_log('%s point %d,%d\n' % (time.strftime('%H:%M:%S'), gx, gy))
                elif real:
                    cands = clean or real
                    cands.sort(key=lambda p: (p[0] - active['x']) ** 2 + (p[1] - active['y']) ** 2)
                    gx, gy = cands[0]
                    # 时间自适应跳变阈值：允许快速滑动（≤3000px/s），拒绝瞬时鬼点跳跃
                    _dtm = max(0.016, now - active.get('t', now))
                    _lim = max(45, min(160, int(3000 * _dtm)))
                    if (gx - active['x']) ** 2 + (gy - active['y']) ** 2 <= _lim ** 2:
                        active['x'] = gx
                        active['y'] = gy
                        active['t'] = now
                        active['miss'] = 0
                        state['touch_stream'].append(('point', gx, gy, round(now, 3)))
                        if raw_stream:
                            stream_log('%s point %d,%d\n' % (time.strftime('%H:%M:%S'), gx, gy))
                    else:
                        ghost_pts.append((gx, gy, now))
                        active['miss'] = active.get('miss', 0) + 1
                        if active['miss'] > 8:
                            finish(now)  # 长时间无连续真触点，释放旧手势让下一次触摸能正常开始
                else:
                    finish(now)
        buf = buf[n * 24:]
        if stream_buf and (len(stream_buf) >= 40 or time.time() - stream_flush_t > 0.15):
            flush_stream()


def keep_awake_loop():
    """禁止 X 屏保/DPMS 熄屏，每 20 秒重申一次（触摸屏常亮）。"""
    cmd = ['xset', '-display', ':0', 's', 'off', '-dpms', 's', 'noblank']
    while True:
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        except Exception:
            pass
        time.sleep(20)


def main():
    root = tk.Tk()
    root.title('OK3576-C HUD')
    root.geometry('1024x600+0+0')
    root.attributes('-fullscreen', True)
    try:
        root.config(cursor='none')
    except Exception:
        pass

    threading.Thread(target=weather_loop, daemon=True).start()
    threading.Thread(target=ws_thread, daemon=True).start()
    threading.Thread(target=sys_loop, daemon=True).start()
    threading.Thread(target=link_loop, daemon=True).start()
    threading.Thread(target=keep_awake_loop, daemon=True).start()
    threading.Thread(target=cam_check_loop, daemon=True).start()

    _dash = Dashboard(root)
    threading.Thread(target=touch_reader_loop, daemon=True).start()
    root.mainloop()


if __name__ == '__main__':
    main()
