"""Print OK3576-C resource usage on the PC (run from anywhere):
    python tools/board_stats.py            # one snapshot (5s CPU sample)
    python tools/board_stats.py -n 3       # 3 snapshots, 3s apart
"""
import argparse, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_ssh import connect

REMOTE = r"""python3 - <<'PY'
import os as _os
SEC=float(_os.environ.get('STAT_SEC','5'))
import time, os, subprocess, socket, glob

def jstat(p):
    try:
        f = open('/proc/%d/stat' % p).read().split()
        return int(f[13]) + int(f[14])
    except Exception:
        return 0

procs = {}
for p in os.listdir('/proc'):
    if not p.isdigit():
        continue
    try:
        cl = open('/proc/%s/cmdline' % p).read().replace('\0', ' ').strip()
    except Exception:
        continue
    if not cl:
        continue
    if 'ha-gui/gui.py' in cl:
        procs[int(p)] = 'HUD (gui.py)'
    elif cl.startswith('/usr/lib/xorg/Xorg'):
        procs[int(p)] = 'Xorg'
    elif 'bin/matter-server' in cl:
        procs[int(p)] = 'matter-server'
    elif 'homeassistant' in cl and 'python3' in cl:
        procs[int(p)] = 'HomeAssistant'

def rss(p):
    try:
        return round(int(open('/proc/%d/statm' % p).read().split()[1]) * 4096 / 1048576, 1)
    except Exception:
        return 0

a = {p: jstat(p) for p in procs}
l0 = open('/proc/stat').readline().split()
t0, i0 = sum(int(x) for x in l0[1:]), int(l0[4])
time.sleep(SEC)
b = {p: jstat(p) for p in procs}
l1 = open('/proc/stat').readline().split()
t1, i1 = sum(int(x) for x in l1[1:]), int(l1[4])
busy = (1 - (i1 - i0) / max(1, t1 - t0)) * 100
tick = os.sysconf('SC_CLK_TCK')
rows = sorted(((lab, (b[p] - a[p]) / tick / SEC * 100, rss(p)) for p, lab in procs.items()),
              key=lambda x: -x[1])

mem = {}
for line in open('/proc/meminfo'):
    mem[line.split(':')[0]] = int(line.split()[1])
mt, ma = mem['MemTotal'], mem['MemAvailable']
mu = mt - ma
try:
    temp = max(int(open(f).read().strip()) / 1000 for f in glob.glob('/sys/class/thermal/thermal_zone*/temp'))
except Exception:
    temp = None
up = float(open('/proc/uptime').read().split()[0])
la = open('/proc/loadavg').read().split()
irq = subprocess.check_output(['sh', '-c', "grep edt /proc/interrupts | awk '{print $2}'"]).decode().strip()

print('=== OK3576-C 资源快照 %s ===' % time.strftime('%H:%M:%S'))
print('整机 CPU : 占用 %.1f%%  空闲 %.1f%%   load %s %s %s' % (busy, 100 - busy, la[0], la[1], la[2]))
print('CPU 温度 : %s°C   内核 %s   运行 %.0fs' % (('%.0f' % temp) if temp else '?', os.uname().release, up))
print('内存     : 已用 %d / %d MiB (%.1f%%)   可用 %d MiB   Swap 无' % (mu // 1024, mt // 1024, mu / mt * 100, ma // 1024))
print('%-18s %8s %9s' % ('进程', 'CPU%', 'RSS(MB)'))
for lab, c, r in rows:
    print('%-18s %8.2f %9.1f' % (lab, c, r))
for line in subprocess.check_output(['df', '-h', '/', '/userdata']).decode().splitlines():
    print('磁盘 ' + line)
for port, name in ((8123, 'HA'), (5580, 'Matter')):
    try:
        s = socket.create_connection(('127.0.0.1', port), 1); s.close(); st = 'UP'
    except Exception:
        st = 'DOWN'
    print('端口 %-7s :%d %s' % (name, port, st))
print('触摸中断   : %s' % irq)
PY"""

ap = argparse.ArgumentParser()
ap.add_argument('-n', type=int, default=1)
ap.add_argument('-i', type=float, default=3.0, help='seconds between snapshots')
ap.add_argument('-s', type=float, default=5.0, help='CPU sample window seconds')
args = ap.parse_args()
for k in range(args.n):
    if k:
        time.sleep(args.i)
    c, _ = connect()
    _, so, se = c.exec_command('STAT_SEC=%.1f ' % args.s + REMOTE, timeout=60)
    print(so.read().decode('utf-8', 'replace'), flush=True)
    err = se.read().decode('utf-8', 'replace').strip()
    if err:
        print('[stderr]', err[:400])
    c.close()
