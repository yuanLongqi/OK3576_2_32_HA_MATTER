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
    BG, GRID, CARD, CARD_EDGE, CARD_EDGE_DIM, HEAD_BG = (
        '#f2efe8', '#f2efe8', '#fbf9f4', '#2b2a26', '#c9c4b8', '#e8e4da')
    CYAN, BLUE, DIM, MUTED, FG, WHITE = (
        '#1c1b18', '#3d4a52', '#8a877d', '#54524b', '#1c1b18', '#141310')
    GREEN, RED, AMBER, SLATE = '#2f4f3a', '#7a3535', '#6b5a1f', '#9a968b'
    HEAD_LINE, DARK_1, DARK_2, DARK_3, DARK_4 = (
        '#c9c4b8', '#e8e4da', '#9a968b', '#b8b3a8', '#dcd7cc')
    DARK_5, DARK_6, TRACK_BG, TRACK_IN, KNOB = (
        '#ebe7de', '#e4dfd5', '#c9c4b8', '#b8b3a8', '#2b2a26')
    ICON_W, ICON_D, BTN_BG, BTN_BUSY = '#fbf9f4', '#fbf9f4', '#e4dfd5', '#d8d1c2'
    CAM_BG, DEVROW_BG = '#ebe7de', '#f5f2ea'
    SHADOW, TRACK_BG, TRACK_IN, KNOB = '#e5e0d5', '#d6d1c5', '#c6c0b2', '#3d5c48'
else:
    HEAD_LINE, DARK_1, DARK_2, DARK_3, DARK_4 = (
        '#0e2a3a', '#050c15', '#0f2c3f', '#123247', '#08131f')
    DARK_5, DARK_6, TRACK_BG, TRACK_IN, KNOB = (
        '#0b1b2a', '#081c28', '#1d5540', '#0f3a2a', '#1fa45f')
    ICON_W, ICON_D, BTN_BG, BTN_BUSY = '#ffffff', '#0b1622', '#0b2230', '#241d08'
    CAM_BG, DEVROW_BG = '#05080d', '#0a1626'
    SHADOW = '#02050a'

WMO = {0: '晴', 1: '晴间多云', 2: '多云', 3: '阴', 45: '雾', 48: '雾', 51: '毛毛雨', 53: '毛毛雨', 55: '毛毛雨',
       56: '冻雨', 57: '冻雨', 61: '小雨', 63: '中雨', 65: '大雨', 66: '冻雨', 67: '冻雨', 71: '小雪', 73: '中雪',
       75: '大雪', 77: '雪', 80: '阵雨', 81: '阵雨', 82: '强阵雨', 85: '阵雪', 86: '阵雪', 95: '雷雨', 96: '雷雨', 99: '雷雨'}

# ---- shared state ----------------------------------------------------------
state = {
    'lock': 'unknown', 'lock_avail': False, 'lock_node': None, 'lock_ep': 1, 'lock_last_stable': 'unknown',
    'onoff': [], 'nodes': {},
    'temp': None, 'hum': None, 'wcode': None, 'loc': DEFAULT_LOC.copy(), 'loc_ok': False,
    'ha': False, 'matter': False, 'ws': False, 'ip': '',
    'cpu': None, 'cpu_pct': None, 'load': None, 'mem_pct': None, 'disk_pct': None, 'uptime': None, '_cpu_stat': None,
    'log': '', 'events': deque(maxlen=6), 'dirty': True, 'err': '', 'err_until': 0,
    'lock_ip': '', 'lock_ping': None, 'ping_fail': 0,
    'lock_raw': None, 'lock_raw_ts': 0.0,
    'touches': deque(),
    'touch_stream': deque(maxlen=200), 'touch_rate': 0,
    'cam_ok': False, 'cam_frame': None, 'cam_frames': 0, 'cam_err': '',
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
    old = nodes.get(nid) or {}
    merged = dict(old.get('attrs') or {})
    merged.update(attrs)
    nodes[nid] = {'available': bool(node.get('available', True)), 'attrs': merged}


def derive():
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
        for nid in sorted(nodes.keys()):
            nd = nodes[nid]
            attrs = nd.get('attrs') or {}
            lst = None
            ep = 1
            for path, val in attrs.items():
                parts = path.split('/')
                if len(parts) == 3 and parts[1] == '257' and parts[2] == '0' and isinstance(val, (int, float)):
                    ep = int(parts[0])
                    lst = int(val)
            if lst is not None:
                out.append({'node': nid, 'ep': ep, 'state': lst, 'avail': bool(nd.get('available', True))})
    except Exception:
        pass
    return out



# ---- camera: OV13855 on CAM1, display only (no capture/storage) ----
CAM_SRC_W, CAM_SRC_H = 496, 278
CAM_DW, CAM_DH = 496, 278
CAM_FIFO = '/tmp/cam_live.fifo'
PPM_HDR_LEN = len(b'P6\n%d %d\n255\n' % (CAM_DW, CAM_DH))
PPM_FRAME = PPM_HDR_LEN + CAM_DW * CAM_DH * 3
_cam_v4l2 = None
_cam_ff = None
_cam_lock = threading.Lock()


def cam_check_loop():
    """Lightweight presence check; never opens /dev/video-camera0 (no EBUSY)."""
    while True:
        try:
            drv = os.readlink('/sys/bus/i2c/devices/3-0036/driver')
            ok = drv.endswith('/ov13855') and os.path.exists('/dev/video-camera0')
            state['cam_ok'] = bool(ok)
        except Exception:
            state['cam_ok'] = False
        time.sleep(5)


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


def start_cam_preview():
    """Start 3A + native C X11 MIT-SHM preview (496x278 NV12@30, display only)."""
    global _cam_v4l2, _cam_ff
    with _cam_lock:
        if _cam_ff is not None and _cam_ff.poll() is None:
            return
        try:
            subprocess.run(['systemctl', 'start', 'rkaiq_3A'], timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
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
                ['/userdata/ha-gui/cam_display', '88', '196', str(CAM_DW), str(CAM_DH), CAM_FIFO],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.15)
            _cam_v4l2 = subprocess.Popen(
                ['v4l2-ctl', '-d', '/dev/video-camera0',
                 '--set-fmt-video=width=%d,height=%d,pixelformat=NV12' % (CAM_SRC_W, CAM_SRC_H),
                 '--stream-mmap', '--stream-count=100000', '--stream-to=' + CAM_FIFO],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            state['cam_err'] = str(e)
            return
        state['cam_err'] = ''

def stop_cam_preview():
    global _cam_v4l2, _cam_ff
    with _cam_lock:
        for p in (_cam_ff, _cam_v4l2):
            if p is None:
                continue
            try:
                p.terminate()
            except Exception:
                pass
            try:
                p.wait(timeout=2)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        _cam_v4l2 = None
        _cam_ff = None
        try:
            if os.path.exists(CAM_FIFO):
                os.unlink(CAM_FIFO)
        except Exception:
            pass
        state['cam_frame'] = None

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
            lb = open('/proc/stat').readline().split()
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
            la = open('/proc/loadavg').read().split()
            state['load'] = (float(la[0]), float(la[1]), float(la[2]))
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
            up = float(open('/proc/uptime').read().split()[0])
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
    while True:
        try:
            lk = state.get('lock_node')
            if lk:
                now = time.time()
                if now - last_ip > 60 or not state.get('lock_ip'):
                    last_ip = now
                    res = asyncio.run(_ws_call_async('get_node_ip_addresses', {'node_id': lk['node']}, timeout=4))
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


class Dashboard:
    W, H = 1024, 600
    LOCK_BOX = (20, 156, 652, 540)
    TIME_BOX = (20, 64, 652, 144)
    TELEM_BOX = (668, 64, 1004, 252)
    DEV_BOX = (668, 264, 1004, 452)
    LOG_BOX = (668, 464, 1004, 580)

    def __init__(self, root):
        self.root = root
        self.c = tk.Canvas(root, width=self.W, height=self.H, bg=BG, highlightthickness=0)
        self.c.pack(fill='both', expand=True)

        fams = set(tkfont.families(root))
        ui = 'Noto Sans' if 'Noto Sans' in fams else ('Liberation Sans' if 'Liberation Sans' in fams else 'DejaVu Sans')
        mono = 'DejaVu Sans Mono' if 'DejaVu Sans Mono' in fams else 'TkFixedFont'
        cjk = 'Noto Sans CJK SC' if 'Noto Sans CJK SC' in fams else ('WenQuanYi Micro Hei' if 'WenQuanYi Micro Hei' in fams else ui)
        self.f_ui = lambda s, w='normal': tkfont.Font(family=ui, size=s, weight=w)
        self.f_mono = lambda s, w='normal': tkfont.Font(family=mono, size=s, weight=w)
        self.f_cjk = lambda s, w='normal': tkfont.Font(family=cjk, size=s, weight=w)

        self.busy = False
        self.busy_until = 0
        self.busy_label = ''
        self.pressed_hit = None
        self.last_tap = 0.0
        self.last_nav = 0.0
        self.cooldown_until = 0.0
        self._c_tw = self._c_st = self._c_te = self._c_log = None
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
        self.set_page('overview')
        # 清掉初始化期间可能排队的触摸事件，确保开机停在设备卡片页
        state['touches'].clear()
        # touch now handled by touch_reader_loop (tap + swipe); X pointer bindings disabled

        self.root.after(100, self.tick_clock)
        self.root.after(150, self.tick_ui)
        self.root.after(60, self.drain_touches)
        pass  # scan-line animation disabled (low CPU)

    # ---------- helpers ----------
    def text(self, x, y, s='', font=None, fill=FG, anchor='nw', tags=(), justify='left'):
        return self.c.create_text(x, y, text=s, font=font, fill=fill, anchor=anchor, tags=tags, justify=justify)

    def card(self, box, title=None, tag=None, edge=CARD_EDGE):
        x0, y0, x1, y1 = box
        poly_tags = ('card',) + ((tag,) if tag else ())
        # Apple 层级：柔和纸影 + 1px hairline，无赛博角标
        self.c.create_polygon(chamfer(x0 + 1, y0 + 2, x1 + 1, y1 + 2, 18),
                              fill=SHADOW, outline='', tags=('card',))
        self.c.create_polygon(chamfer(x0, y0, x1, y1, 18),
                              fill=CARD, outline=edge, width=1, tags=poly_tags)
        if title:
            self.text(x0 + 20, y0 + 14, title, self.f_ui(9, 'bold'), MUTED, tags=('static',))
        return poly_tags

    # ---------- static drawing ----------
    def draw_static(self):
        c = self.c
        # grid
        for x in range(0, self.W + 1, 32):
            c.create_line(x, 0, x, self.H, fill=GRID, width=1, tags=('grid',))
        for y in range(0, self.H + 1, 32):
            c.create_line(0, y, self.W, y, fill=GRID, width=1, tags=('grid',))
        # header
        c.create_rectangle(0, 0, self.W, 52, fill=HEAD_BG, outline='', tags=('head',))
        c.create_line(0, 52, self.W, 52, fill=HEAD_LINE, width=1, tags=('head',))
        self.text(24, 11, 'OK3576-C', self.f_ui(15, 'bold'), CYAN)
        self.text(132, 15, 'Home Matrix', self.f_ui(11), DIM)
        # header status (updated later)
        self.h_ha = self.text(1012, 15, '● HA', self.f_ui(10), SLATE, anchor='e')
        self.h_matter = self.text(900, 15, '● MATTER', self.f_ui(10), SLATE, anchor='e')
        self.h_wifi = self.text(1012, 37, 'WLAN --', self.f_ui(10), MUTED, anchor='e')
        self.h_res = self.text(838, 37, 'LOAD --  ·  CPU --%', self.f_ui(10), MUTED, anchor='e')
        self.h_temp = self.text(592, 37, 'CPU --°C', self.f_ui(10), MUTED, anchor='e')

        # time panel
        self.card(self.TIME_BOX)
        self.t_clock = self.text(36, 56, '--:--:--', self.f_ui(48, 'normal'), WHITE)
        self.t_date = self.text(36, 122, '', self.f_cjk(10), MUTED)
        self.t_loc = self.text(636, 74, '', self.f_cjk(12), MUTED, anchor='ne')
        self.t_wea = self.text(636, 92, '--°C', self.f_cjk(21, 'bold'), FG, anchor='ne')
        self.t_hum = self.text(636, 126, '', self.f_ui(8), DIM, anchor='ne')

        # lock hero card
        self.card(self.LOCK_BOX, 'DOOR LOCK  //  MATTER', tag='lock_card')
        x0, y0, x1, y1 = self.LOCK_BOX
        # gauge
        self.cx, self.cy = 176, 348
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
        # lock icon
        self.icon_body = c.create_rectangle(cx - 32, cy + 2, cx + 32, cy + 40, fill=DARK_4, outline=CYAN, width=3)
        self.icon_key1 = c.create_oval(cx - 6, cy + 12, cx + 6, cy + 24, fill=CYAN, outline='')
        self.icon_key2 = c.create_line(cx, cy + 22, cx, cy + 33, fill=CYAN, width=4)
        self.shack_locked = [
            c.create_arc(cx - 22, cy - 32, cx + 22, cy + 10, start=0, extent=180, style='arc', outline=CYAN, width=7),
            c.create_line(cx - 22, cy - 11, cx - 22, cy + 2, fill=CYAN, width=7),
            c.create_line(cx + 22, cy - 11, cx + 22, cy + 2, fill=CYAN, width=7),
        ]
        self.shack_open = [
            c.create_arc(cx - 38, cy - 46, cx + 6, cy - 4, start=0, extent=180, style='arc', outline=CYAN, width=7),
            c.create_line(cx - 38, cy - 25, cx - 38, cy - 8, fill=CYAN, width=7),
            c.create_line(cx + 6, cy - 25, cx + 6, cy - 2, fill=CYAN, width=7),
        ]
        # lock right side texts
        rx = 318
        self.l_state_cn = self.text(rx, 210, '--', self.f_cjk(42, 'bold'), FG)
        self.l_state_en = self.text(rx + 2, 280, '', self.f_mono(15, 'bold'), FG)
        self.c.create_line(rx, 306, 628, 306, fill=DARK_3, width=1)
        self.l_row1 = self.text(rx, 316, '', self.f_mono(9), DIM)
        self.l_row2 = self.text(rx, 336, '', self.f_mono(9), DIM)
        self.l_row3 = self.text(rx, 356, '', self.f_mono(9), DIM)
        # button
        self.btn_bg = c.create_polygon(chamfer(rx, 452, 616, 502, 10), fill=DARK_6, outline=CYAN, width=2, tags=('btn',))
        self.btn_txt = self.text((rx + 616) // 2, 477, '', self.f_cjk(15, 'bold'), CYAN, anchor='center')
        self.l_hint = self.text((rx + 616) // 2, 520, 'TOUCH CARD TO TOGGLE', self.f_ui(8), DIM, anchor='center')
        self.l_err = self.text(rx, 396, '', self.f_cjk(10), RED)
        self.t_touch = self.text(36, 506, 'TOUCH ft5x06  //  WAITING FOR INPUT', self.f_ui(8), DIM)
        # scan line inside lock card
        self.scan = c.create_line(x0 + 4, y0 + 6, x1 - 4, y0 + 6, fill=DARK_3, width=1)

        # telemetry card
        self.card(self.TELEM_BOX, 'SYSTEM TELEMETRY')
        self.te_rows = []
        rows = [('CPU TEMP', '°C', 0), ('MEMORY', '%', 1), ('DISK /userdata', '%', 2)]
        y = 110
        for label, unit, idx in rows:
            self.text(684, y, label, self.f_ui(9), MUTED)
            v = self.text(988, y, '--', self.f_ui(11, 'bold'), FG, anchor='ne')
            c.create_line(684, y + 18, 988, y + 18, fill=TRACK_BG, width=5, capstyle=tk.ROUND)
            fill = c.create_line(684, y + 18, 684, y + 18, fill=CYAN, width=5, capstyle=tk.ROUND)
            self.te_rows.append({'value': v, 'fill': fill, 'label': label})
            y += 38
        self.text(684, 224, 'UPTIME', self.f_ui(9), MUTED)
        self.te_uptime = self.text(988, 224, '--', self.f_ui(11, 'bold'), FG, anchor='ne')

        # devices card
        self.card(self.DEV_BOX, 'MATTER DEVICES')
        self.dev_note = self.text(684, 428, '', self.f_ui(8), DIM)

        # log card
        self.card(self.LOG_BOX, 'EVENT LOG')
        self.log_lines = []
        for i in range(4):
            self.log_lines.append(self.text(684, 498 + i * 19, '', self.f_mono(8), MUTED))

    # ---------- device overview layer (L0) ----------
    def draw_overview(self):
        c = self.c
        T = ('ov',)
        # '设备' back chip removed from UI; invisible back hotzone + swipe still active
        x0, y0, x1, y1 = self.LOCK_BOX
        c.create_polygon(chamfer(x0, y0, x1, y1, 12), fill=CARD, outline=CARD_EDGE, width=1, tags=T)
        c.create_line(x0 + 12, y0, x0 + 40, y0, fill=CYAN, width=2, tags=T)
        c.create_line(x1 - 40, y1, x1 - 12, y1, fill=CYAN, width=2, tags=T)
        self.text(x0 + 16, y0 + 12, 'DEVICES  //  MATTER', self.f_ui(10, 'bold'), MUTED, tags=T)
        # compact inner card (250 high, shifted up to hug content)
        ix0, iy0, ix1, iy1 = 44, 210, 628, 460
        c.create_polygon(chamfer(ix0, iy0, ix1, iy1, 14), fill=CARD, outline=DARK_3, width=2, tags=T)
        # vertical separator: left text column | right switch column
        c.create_line(366, 228, 366, 444, fill=DARK_3, width=1, tags=T + ('ovsep',))
        # ---------- left column: text & hints ----------
        self.ov_name = self.text(76, 230, 'DOOR LOCK', self.f_mono(14, 'bold'), WHITE, tags=T)
        self.ov_meta = self.text(76, 256, '', self.f_ui(8), DIM, tags=T)
        CY = 332  # shared horizontal axis for state text and switch
        self.ov_state_cn = self.text(76, CY, '--', self.f_cjk(42, 'bold'), FG, anchor='w', tags=T)
        self.ov_state_en = self.text(276, CY - 14, '', self.f_mono(12, 'bold'), FG, anchor='w', tags=T)
        self.ov_rel = self.text(276, CY + 14, '', self.f_cjk(10), MUTED, anchor='w', tags=T)
        self.ov_hint = self.text(76, 392, '轻点开关开/关锁  ·  点卡片看详情', self.f_cjk(9), MUTED, tags=T)
        self.ov_swipe_hint = self.text(76, 414, '左右滑动切换设备', self.f_cjk(8), DIM, tags=T)
        # ---------- right column: horizontal pill switch ----------
        self.ov_idx = self.text(600, 216, '1 / 1', self.f_mono(10, 'bold'), MUTED, anchor='ne', tags=T)
        c.create_text(496, CY - 70, text='LOCK SWITCH  //  TAP', font=self.f_mono(8), fill=DIM, anchor='n', tags=T + ('ovlockui',))

        def rr(x0k, y0k, x1k, y1k, rad, n=5):
            pts = []
            for (cxx, cyy, a0) in ((x1k - rad, y0k + rad, -90), (x1k - rad, y1k - rad, 0),
                                   (x0k + rad, y1k - rad, 90), (x0k + rad, y0k + rad, 180)):
                for ii in range(n + 1):
                    aa = math.radians(a0 + 90.0 * ii / n)
                    pts.extend((cxx + rad * math.cos(aa), cyy + rad * math.sin(aa)))
            return pts

        # track rim + track (both full capsules), centered on CY
        c.create_polygon(rr(378, CY - 42, 614, CY + 42, 42), fill=TRACK_BG, outline='', tags=T + ('ovlockui', 'ovtrackrim'))
        c.create_polygon(rr(380, CY - 40, 612, CY + 40, 40), fill=TRACK_IN, outline='', tags=T + ('ovlockui', 'ovtrack'))
        # knob rim + knob (both full capsules; travel 104px)
        c.create_polygon(rr(386, CY - 34, 502, CY + 34, 34), fill=KNOB, outline='', tags=T + ('ovlockui', 'ovknob', 'ovknobrim'))
        c.create_polygon(rr(388, CY - 32, 500, CY + 32, 32), fill=GREEN, outline='', tags=T + ('ovlockui', 'ovknob', 'ovknobbody'))
        kcx, kcy = 444, CY
        c.create_polygon(rr(kcx - 15, kcy - 5, kcx + 15, kcy + 15, 4), fill=ICON_W, outline='', tags=T + ('ovlockui', 'ovknob', 'ovkicon'))
        c.create_oval(kcx - 3, kcy + 1, kcx + 3, kcy + 7, fill=ICON_D, outline='', tags=T + ('ovlockui', 'ovknob', 'ovkkey'))
        c.create_line(kcx, kcy + 7, kcx, kcy + 11, fill=ICON_D, width=2, tags=T + ('ovlockui', 'ovknob', 'ovkkey'))
        c.create_arc(kcx - 10, kcy - 24, kcx + 10, kcy - 4, start=0, extent=180, style='arc', outline=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_closed'))
        c.create_line(kcx - 10, kcy - 14, kcx - 10, kcy - 4, fill=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_closed'))
        c.create_line(kcx + 10, kcy - 14, kcx + 10, kcy - 4, fill=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_closed'))
        c.create_arc(kcx - 2, kcy - 26, kcx + 18, kcy - 6, start=0, extent=180, style='arc', outline=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_open'))
        c.create_line(kcx - 2, kcy - 16, kcx - 2, kcy - 4, fill=ICON_W, width=4, tags=T + ('ovlockui', 'ovknob', 'ovkicon', 'ovshack_open'))
        # small end captions
        c.create_text(384, CY + 50, text='LOCK', font=self.f_mono(7), fill=DIM, anchor='nw', tags=T + ('ovlockui',))
        c.create_text(608, CY + 50, text='OPEN', font=self.f_mono(7), fill=DIM, anchor='ne', tags=T + ('ovlockui',))
        # page arrows (shown only when >1 device)
        self.ov_prev = self.text(62, CY, '\u2039', self.f_mono(20, 'bold'), CYAN, anchor='center', tags=T)
        self.ov_next = self.text(632, CY, '\u203a', self.f_mono(20, 'bold'), CYAN, anchor='center', tags=T)
        self.ov_dots = []
        for i in range(6):
            dx = (x0 + x1) // 2 - 40 + i * 16
            self.ov_dots.append(c.create_oval(dx - 4, 482, dx + 4, 490, fill=DARK_3, outline=DARK_3, tags=T))
        c.itemconfigure('ov', state='hidden')


    def draw_cam_detail(self):
        """Display-only preview page for CAM1 OV13855 (covers lock detail layer)."""
        c = self.c
        T = ('camui',)
        x0, y0, x1, y1 = self.LOCK_BOX
        c.create_polygon(chamfer(x0, y0, x1, y1, 12), fill=CARD, outline=CARD_EDGE, width=1, tags=T)
        c.create_line(x0 + 12, y0, x0 + 40, y0, fill=CYAN, width=2, tags=T)
        c.create_line(x1 - 40, y1, x1 - 12, y1, fill=CYAN, width=2, tags=T)
        self.text(x0 + 16, y0 + 12, 'CAMERA  //  OV13855 · CAM1', self.f_ui(10, 'bold'), MUTED, tags=T)
        self.text(x1 - 16, y0 + 12, '3A · 30FPS', self.f_mono(10, 'bold'), GREEN, anchor='ne', tags=T)
        c.create_rectangle(55, 190, 615, 505, fill=CAM_BG, outline=DARK_3, width=1, tags=T)
        self.cam_img_item = c.create_image(335, 347, tags=T)
        self.cam_status = self.text(55, 512, '3A 收敛中…', self.f_cjk(9), AMBER, tags=T)
        self.text(x1 - 16, 512, '左右滑动切换 · 上滑返回', self.f_cjk(8), DIM, anchor='ne', tags=T)
        c.itemconfigure(T, state='hidden')

    def update_cam_frame(self):
        if not self.cam_status:
            return
        txt = '实时预览 · 496x278 · 30fps · 3A ON' if (self._cam_active and not state.get('cam_err')) else ('预览异常: ' + str(state.get('cam_err'))[:30] if state.get('cam_err') else '3A 收敛中…')
        col = GREEN if (self._cam_active and not state.get('cam_err')) else AMBER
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
                self.c.itemconfigure('ov', state='hidden')
                self.c.itemconfigure('camui', state='normal')
                self.c.tag_raise('camui')
                self._cam_active = True
                threading.Thread(target=start_cam_preview, daemon=True).start()
            elif page == 'overview':
                self.c.itemconfigure('camui', state='hidden')
                self.c.itemconfigure('ov', state='normal')
                self.c.tag_raise('ov')
                self.update_overview()
            else:
                self.c.itemconfigure('camui', state='hidden')
                self.c.itemconfigure('ov', state='hidden')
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
            meta = '等待 Matter 门锁设备…'
        elif is_cam:
            ok = bool(state.get('cam_ok'))
            cn, en, col, mode = ('正常' if ok else '摄像头离线'), '', (GREEN if ok else AMBER), 'idle'
            meta = 'OV13855 · CAM1 · MIPI 4-LANE'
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
            meta = 'NODE %s · EP %s · CLUSTER 257 · WIFI %s' % (d['node'], d['ep'], 'ONLINE' if online else 'OFFLINE')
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
            kcol, tcol, krim, trim = RED, '#3a1a1e', '#e0555f', '#5c2a31'
        elif mode == 'actuating':
            kcol, tcol, krim, trim = AMBER, '#3a3117', '#e0a030', '#5c4a24'
        else:
            kcol, tcol, krim, trim = '#5b6c7d', '#1b2733', '#3d4d5e', '#263444'
        key = (self.dev_idx, n, is_cam, cn, en, col, meta, rel, rel_col, kcol, tcol, mode)
        if key == self.ov_key:
            return
        self.ov_key = key
        c = self.c
        c.itemconfigure(self.ov_name, text=('CAMERA' if is_cam else ('DOOR LOCK' if d else 'NO DEVICE')))
        if is_cam:
            c.coords(self.ov_state_cn, 336, 332)
            c.itemconfigure(self.ov_state_cn, text=cn, fill=col, font=self.f_cjk(42, 'bold'), anchor='center')
        else:
            c.coords(self.ov_state_cn, 76, 332)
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
            c.itemconfigure(self.ov_hint, text=('点卡片查看实时画面  ·  仅显示' if is_cam else '轻点开关开/关锁  ·  点卡片看详情'))
        except Exception:
            pass
        if not is_cam:
            opened = 'normal' if mode == 'unlocked' else 'hidden'
            try:
                c.itemconfigure('ovshack_closed', state=('hidden' if opened == 'normal' else 'normal'))
                c.itemconfigure('ovshack_open', state=opened)
            except Exception:
                pass
        for i, dot in enumerate(self.ov_dots):
            if i < n:
                c.itemconfigure(dot, state='normal', fill=(CYAN if i == self.dev_idx else DARK_3),
                                outline=(CYAN if i == self.dev_idx else DARK_3))
            else:
                c.itemconfigure(dot, state='hidden')
        st = 'normal' if n > 1 else 'hidden'
        for it in (self.ov_prev, self.ov_next, self.ov_swipe_hint):
            c.itemconfigure(it, state=st)
        if mode == 'locked':
            self.ov_knob_anim(0.0)
        elif mode == 'unlocked':
            self.ov_knob_anim(1.0)

    def ov_knob_set(self, frac):
        cur = getattr(self, 'ov_knob_pos', 0.0)
        dx = (frac - cur) * 104.0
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

    def on_swipe(self, direction):
        try:
            with open('/tmp/gui_touch.log', 'a') as f:
                f.write('%s swipe %s page=%s\n' % (time.strftime('%H:%M:%S'), direction, self.page))
        except Exception:
            pass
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

    # ---------- touch ----------
    def hit_test(self, x, y):
        lx0, ly0, lx1, ly1 = self.LOCK_BOX
        if 680 <= x <= 992 and 298 <= y <= 346:
            return (680, 298, 992, 346, 'toplist', None)
        if self.page == 'overview':
            if lx0 <= x <= lx1 and ly0 <= y <= ly1:
                n = len(all_devices())
                if n > 1:
                    if 40 <= x <= 92 and 282 <= y <= 384:
                        return (40, 282, 92, 384, 'prev', None)
                    if 600 <= x <= 650 and 282 <= y <= 384:
                        return (600, 282, 650, 384, 'next', None)
                cur = all_devices()
                if self.dev_idx < len(cur) and cur[self.dev_idx].get('type') != 'cam' and 372 <= x <= 620 and 280 <= y <= 394:
                    return (372, 280, 620, 394, 'ovlock', None)
                return (lx0, ly0, lx1, ly1, 'device', None)
            return None
        for h in self.hits:
            hx0, hy0, hx1, hy1, kind, data = h
            if hx0 <= x <= hx1 and hy0 <= y <= hy1:
                return h
        if self.page == 'cam':
            return None
        if 500 <= x <= 652 and 156 <= y <= 330:
            return (500, 156, 652, 330, 'back', None)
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
        kind = (hit[4].upper() if hit else 'NONE')
        try:
            self.c.itemconfigure(self.t_touch, text='TOUCH %d,%d → %s' % (ev.x, ev.y, kind), fill=CYAN)
        except Exception:
            pass
        if not hit:
            return
        # 仅命中热区才写日志，避免鬼触 NONE 高频 open/write 阻塞主线程
        try:
            with open('/tmp/gui_touch.log', 'a') as f:
                f.write('%s press %d,%d %s\n' % (time.strftime('%H:%M:%S'), ev.x, ev.y, kind))
        except Exception:
            pass
        kind = hit[4]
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
            ok, msg = send_cmd(node, ep, 6, cmd, {}, timed=False)
            if ok:
                nd = nodes.setdefault(node, {'available': True, 'attrs': {}})
                nd.setdefault('attrs', {})['%d/6/0' % ep] = (cmd == 'On')
                derive()
                add_event('%s 指令已下发' % label)
            else:
                add_event('%s失败: %s' % (label, msg[:22]))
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
            self.c.itemconfigure(self.t_date, text='%04d.%02d.%02d  //  星期%s' % (now.year, now.month, now.day, wd))
        self.root.after(500, self.tick_clock)

    def update_time_weather(self):
        loc = state['loc'] or {}
        parts = [loc.get('city') or '', loc.get('region') or '', loc.get('country') or '']
        loc_txt = ' · '.join([p for p in parts if p]) or '定位中…'
        wea_txt = ('%s  %s°C' % (WMO.get(state['wcode'], '--'), round(state['temp']))) if state['temp'] is not None else '--°C'
        hum_txt = ('HUMIDITY %s%%  //  OPEN-METEO' % state['hum']) if state['hum'] is not None else 'HUMIDITY --%'
        key = (loc_txt, wea_txt, hum_txt)
        if key == self._c_tw:
            return
        self._c_tw = key
        self.c.itemconfigure(self.t_loc, text=loc_txt)
        self.c.itemconfigure(self.t_wea, text=wea_txt)
        self.c.itemconfigure(self.t_hum, text=hum_txt)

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
        key = (ha, mat, cpu, ip, cpup, load, mem, disk)
        if key == self._c_st:
            return
        self._c_st = key
        try:
            load_txt = ('%.2f/%.2f' % (load[0], load[1])) if load else '--'
            res_txt = 'LOAD %s  ·  CPU %s' % (
                load_txt,
                ('%d%%' % cpup) if cpup is not None else '--%')
            hot = (cpup is not None and cpup > 85) or (load and load[0] > 4.0)
            self.c.itemconfigure(self.h_res, text=res_txt, fill=(RED if hot else MUTED))
        except Exception:
            pass
        c.itemconfigure(self.h_ha, text='● HA ' + ('ONLINE' if ha else 'OFFLINE'), fill=GREEN if ha else RED)
        c.itemconfigure(self.h_matter, text='● MATTER ' + ('ONLINE' if mat else 'OFFLINE'), fill=GREEN if mat else RED)
        c.itemconfigure(self.h_temp, text=('CPU %.0f°C' % cpu) if cpu else 'CPU --°C',
                        fill=(RED if cpu and cpu > 70 else MUTED))
        c.itemconfigure(self.h_wifi, text='WLAN ' + (ip if ip else 'LINK'), fill=(MUTED if ip else SLATE))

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
        c.itemconfigure(self.l_row1, text='NODE %s  ·  EP %s  ·  CLUSTER 257' % (node, ep))
        c.itemconfigure(self.l_row2, text=sub + '  ·  PIN ●●●●●●')
        c.itemconfigure(self.l_row3, text='TIMED INTERACTION 10s  //  WSS %d' % MATTER_WS_PORT)
        c.itemconfigure(self.l_err, text=err_txt)
        c.itemconfigure(self.btn_txt, text=hint, fill=col)
        c.itemconfigure(self.btn_bg, outline=col, fill=BTN_BG if not self.busy else BTN_BUSY)
        c.itemconfigure(self.l_hint, text='TOUCH CARD TO TOGGLE' if not self.busy else 'COMMAND IN FLIGHT…')
        # gauge + icon
        c.itemconfigure(self.g_arc, outline=col)
        c.itemconfigure(self.g_inner, outline=col)
        c.itemconfigure(self.icon_body, outline=col)
        c.itemconfigure(self.icon_key1, fill=col)
        c.itemconfigure(self.icon_key2, fill=col)
        for i, tid in enumerate(self.tick_ids):
            c.itemconfigure(tid, fill=(col if i % 5 == 0 else '#1a3a4d'))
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
            w = 304 * frac
            y = 110 + idx * 38
            c.coords(row['fill'], 684, y + 18, 684 + max(2, w), y + 18)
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
        key = (self.busy, tuple((o['node'], o['ep'], o['on']) for o in onoff), bool(lock), state['lock'], online)
        if key == self.shown_dev_key and not force:
            return
        self.shown_dev_key = key
        c = self.c
        c.delete('devrow')
        self.hits = [h for h in self.hits if h[4] != 'switch']
        y = 300
        # lock row
        c.create_polygon(chamfer(682, y, 990, y + 42, 8), fill=DEVROW_BG, outline=DARK_3, width=1, tags=('devrow',))
        c.create_text(694, y + 12, text='DOOR LOCK', font=self.f_ui(10, 'bold'), fill=FG, anchor='nw', tags=('devrow',))
        c.create_text(694, y + 27, text='node %s · ep %s · cluster 257' % ((lock['node'], lock['ep']) if lock else ('-', '-')),
                      font=self.f_mono(8), fill=DIM, anchor='nw', tags=('devrow',))
        st_col = {'locked': GREEN, 'unlocked': RED, 'transient': AMBER}.get(state['lock'], SLATE)
        st_txt = {'locked': 'LOCKED', 'unlocked': 'OPEN', 'transient': 'MOVING'}.get(state['lock'], 'N/A')
        if not online:
            st_col, st_txt = AMBER, 'OFFLINE'
        c.create_text(980, y + 21, text=st_txt, font=self.f_ui(10, 'bold'), fill=st_col, anchor='e', tags=('devrow',))
        y += 52
        # onoff rows
        for o in onoff[:2]:
            c.create_polygon(chamfer(682, y, 990, y + 42, 8), fill=DEVROW_BG, outline=DARK_3, width=1, tags=('devrow',))
            c.create_text(694, y + 12, text='ONOFF  N%s' % o['node'], font=self.f_ui(10, 'bold'), fill=FG, anchor='nw', tags=('devrow',))
            c.create_text(694, y + 27, text='ep %s · cluster 6' % o['ep'], font=self.f_mono(8), fill=DIM, anchor='nw', tags=('devrow',))
            x0, y0, x1, y1 = 920, y + 9, 982, y + 33
            on = o['on']
            c.create_polygon(chamfer(x0, y0, x1, y1, 6), fill=('#0d3b33' if on else '#1a2330'),
                             outline=(GREEN if on else DIM), width=2, tags=('devrow',))
            c.create_text((x0 + x1) // 2, (y0 + y1) // 2, text=('ON' if on else 'OFF'), font=self.f_mono(9, 'bold'),
                          fill=(GREEN if on else MUTED), tags=('devrow',))
            self.hits.append((x0, y0, x1, y1, 'switch', o))
            y += 52
        if not onoff:
            c.create_text(684, 404, text='ONOFF 0  ·  配对 Matter 灯/开关后自动出现', font=self.f_cjk(9), fill=DIM, anchor='nw', tags=('devrow',))
        c.itemconfigure(self.dev_note, text='NODES %d  ·  ONOFF %d  ·  %s' % (
            len([n for n in nodes.values() if n.get('available', True)]), len(onoff),
            'TOUCH TO TOGGLE' if onoff else 'WAITING FOR DEVICE'))

    def update_log(self):
        evs = list(state['events'])[-4:]
        if not evs:
            evs = ['[boot] HUD ready · touch enabled', '[boot] lock control via matter-server WS']
        while len(evs) < 4:
            evs.insert(0, '')
        lines = []
        for line in evs[-4:]:
            if len(line) > 44:
                line = line[:43] + '…'
            col = CYAN if '>>>' in line else (RED if '失败' in line else MUTED)
            lines.append((line, col))
        key = tuple(lines)
        if key == self._c_log:
            return
        self._c_log = key
        for i, (line, col) in enumerate(lines):
            self.c.itemconfigure(self.log_lines[i], text=line, fill=col)

    def drain_touches(self):
        try:
            while state['touches']:
                _ev = state['touches'].popleft()
                if _ev[0] == 'tap':
                    self.direct_touch(_ev[1], _ev[2])
                elif _ev[0] == 'swipe':
                    self.on_swipe(_ev[1])
        except Exception:
            pass
        self.root.after(20, self.drain_touches)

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
TOUCH_DEV = '/dev/input/event5'
GHOST_Y = 12   # 顶部边缘鬼触过滤带（像素）


def touch_reader_loop():
    import select
    import struct as _st
    try:
        fd = os.open(TOUCH_DEV, os.O_RDONLY | os.O_NONBLOCK)
    except Exception:
        return
    slots = {}
    cur = 0
    active = None
    buf = b''
    start_ts = time.time()
    # 实时触摸/事件流：OK3576_TOUCH_STREAM=1 时把每帧真实触点与手势落盘
    raw_stream = os.environ.get('OK3576_TOUCH_STREAM') == '1'
    rate_n = 0
    rate_t = time.time()
    while True:
        try:
            r, _, _ = select.select([fd], [], [], 1.0)
            if not r:
                continue
            data = os.read(fd, 24 * 256)
            if not data:
                time.sleep(0.2)
                continue
            buf += data
        except Exception:
            time.sleep(0.5)
            continue
        # 开机 3s 内忽略触摸驱动残留/鬼触，避免误入 CAM1 详情页
        if time.time() - start_ts < 3.0:
            buf = b''
            active = None
            slots.clear()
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
                elif co == 0x35 or co == 0:
                    s['x'] = va
                elif co == 0x36 or co == 1:
                    s['y'] = va
            elif ty == 0:  # SYN_REPORT
                real = []
                for s in slots.values():
                    if s.get('id', -1) >= 0 and 'x' in s and 'y' in s and s['y'] >= GHOST_Y:
                        real.append((s['x'], s['y']))
                now = time.time()
                # 持续按下/鬼触卡住时强制超时释放，避免后续真触点被并入同一手势
                if active is not None and now - active['t0'] > 2.5:
                    active = None
                if real:
                    real.sort(key=lambda p: -p[1])
                    gx, gy = real[0]
                    state['touch_stream'].append(('point', gx, gy, round(now, 3)))
                    if raw_stream:
                        try:
                            with open('/tmp/gui_touch_stream.log', 'a') as f:
                                f.write('%s point %d,%d\n' % (time.strftime('%H:%M:%S'), gx, gy))
                        except Exception:
                            pass
                    if active is None:
                        active = {'x0': gx, 'y0': gy, 'x': gx, 'y': gy, 't0': now}
                    else:
                        active['x'] = gx
                        active['y'] = gy
                elif active is not None:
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
                        state['touches'].append(gesture)
                        state['touch_stream'].append(('gesture', gesture, round(now, 3)))
                        if raw_stream:
                            try:
                                with open('/tmp/gui_touch_stream.log', 'a') as f:
                                    f.write('%s %s %s\n' % (time.strftime('%H:%M:%S'), gesture[0], gesture[1] if len(gesture) > 1 else ''))
                            except Exception:
                                pass
                    active = None
        buf = buf[n * 24:]



def keep_awake_loop():
    """禁止 X 屏保/DPMS 熄屏，每 20 秒重申一次（触摸屏常亮）。"""
    cmd = ['xset', '-display', ':0', 's', 'off', '-dpms', 's', 'noblank']
    while True:
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        except Exception:
            pass
        time.sleep(60)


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
