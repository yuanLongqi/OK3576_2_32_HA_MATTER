"""Sync-record board HUD + PC browser HA activity page, composite side-by-side MP4."""
import os, sys, time, shutil, threading, tarfile, subprocess
from PIL import ImageGrab
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_ssh import connect

ROOT = os.path.dirname(os.path.abspath(__file__))
FRAMES = os.path.join(ROOT, 'pc_frames')
OUT = os.environ.get('DEMO_OUT', os.path.join(ROOT, 'demos', 'dual_record.mp4'))
FPS = 12

def sh(cmd, timeout=120):
    c, _ = connect()
    s, o, e = c.exec_command(cmd, timeout=timeout)
    out = o.read().decode('utf-8', 'replace')
    err = e.read().decode('utf-8', 'replace')
    c.close()
    return out + err

def capture_frames(stop_evt, count):
    os.makedirs(FRAMES, exist_ok=True)
    for f in os.listdir(FRAMES):
        if f.endswith('.jpg'):
            os.remove(os.path.join(FRAMES, f))
    i = 0
    t0 = time.time()
    while not stop_evt.is_set() and i < count:
        t = time.time()
        im = ImageGrab.grab()
        im.save(os.path.join(FRAMES, 'f_%04d.jpg' % (i + 1)), 'JPEG', quality=84)
        i += 1
        dt = time.time() - t
        if dt < 1.0 / FPS:
            stop_evt.wait(1.0 / FPS - dt)
    print('PC frames: %d in %.1fs' % (i, time.time() - t0), flush=True)
    return i

INJECT = r'''python3 - <<'PY'
import time, os, struct
EV='/tmp/gui_events.log'; TO='/tmp/gui_touch.log'
fd=os.open('/dev/input/event5', os.O_WRONLY)
TID=600
def w(t,c,v): os.write(fd, struct.pack('llHHi',0,0,t,c,v))
def ev(x,y,down):
    w(3,47,3); w(3,57,TID if down else -1); w(3,53,x); w(3,54,y); w(3,0,x); w(3,1,y); w(1,330,1 if down else 0); w(0,0,0)
def tap(x,y):
    ev(x,y,True); time.sleep(0.09); ev(x,y,False)
def swipe(x0,y0,x1,y1):
    ev(x0,y0,True); time.sleep(0.04)
    for i in range(1,7):
        ev(x0+(x1-x0)*i//6, y0+(y1-y0)*i//6, True); time.sleep(0.025)
    ev(x1,y1,False)
def rd(p):
    try: return open(p).read().splitlines()
    except: return []
def count_cmd():
    return sum(1 for l in rd(EV) if '>>> UnlockDoor' in l)
def wait_cmd(n, timeout=5):
    t0=time.time()
    while time.time()-t0<timeout:
        if count_cmd()>n: return True
        time.sleep(0.15)
    return False
def wait_state(want, timeout=18):
    t0=time.time()
    while time.time()-t0<timeout:
        ls=[l for l in rd(EV) if 'LOCKSTATE' in l]
        if ls and ('LOCKSTATE %d'%want) in ls[-1]: return round(time.time()-t0,1)
        time.sleep(0.2)
    return -1
def wait_touch(tok, timeout=3):
    t0=time.time()
    while time.time()-t0<timeout:
        if tok in '\n'.join(rd(TO)[-2:]): return True
        time.sleep(0.15)
    return False
time.sleep(2.0)
print('START', time.strftime('%T'), flush=True)
n=count_cmd(); tap(444,332)
print('1 card', wait_cmd(n), wait_state(2,10), wait_state(1,18), time.strftime('%T'), flush=True)
time.sleep(2.0)
tap(200,300)
print('2 detail', wait_touch('DEVICE'), time.strftime('%T'), flush=True)
time.sleep(1.5)
n=count_cmd(); tap(467,477)
print('3 detail lock', wait_cmd(n), wait_state(2,10), wait_state(1,18), time.strftime('%T'), flush=True)
time.sleep(2.0)
swipe(250,440,250,170)
print('4 back', wait_touch('swipe up'), time.strftime('%T'), flush=True)
time.sleep(1.5)
os.close(fd)
print('DONE', time.strftime('%T'), flush=True)
PY'''

def main():
    print('prep board...', flush=True)
    sh('rm -f /tmp/gui_events.log /tmp/gui_touch.log /tmp/dual_hud.mp4 /tmp/dual_final.mp4 /tmp/ff.pid /tmp/pcframes.tar.gz; rm -rf /tmp/pcframes; systemctl restart ha-gui; sleep 5; systemctl is-active ha-gui')
    stop_evt = threading.Event()
    cap = threading.Thread(target=capture_frames, args=(stop_evt, 420))
    cap.start()
    print('start board ffmpeg...', flush=True)
    print(sh("nohup sh -c 'DISPLAY=:0 ffmpeg -y -loglevel error -f x11grab -video_size 1024x600 -framerate 12 -i :0 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -crf 23 /tmp/dual_hud.mp4' >/tmp/ff.log 2>&1 & echo $! > /tmp/ff.pid; cat /tmp/ff.pid", 30).strip())
    try:
        print(sh(INJECT, 90))
    finally:
        sh('PID=$(cat /tmp/ff.pid); pkill -TERM -P $PID 2>/dev/null; kill -TERM $PID 2>/dev/null; sleep 1; echo board_ffmpeg_stopped', 30)
        stop_evt.set()
        cap.join()
    nfr = len([f for f in os.listdir(FRAMES) if f.endswith('.jpg')])
    print('packing %d frames...' % nfr, flush=True)
    with tarfile.open(os.path.join(ROOT, 'pcframes.tar.gz'), 'w:gz') as tf:
        for i in range(1, nfr + 1):
            tf.add(os.path.join(FRAMES, 'f_%04d.jpg' % i), arcname='f_%04d.jpg' % i)
    c, _ = connect()
    sftp = c.open_sftp()
    sftp.put(os.path.join(ROOT, 'pcframes.tar.gz'), '/tmp/pcframes.tar.gz')
    print('uploaded', flush=True)
    cmd = ('mkdir -p /tmp/pcframes && tar -xzf /tmp/pcframes.tar.gz -C /tmp/pcframes && '
           'ffmpeg -y -loglevel error -framerate 12 -i /tmp/pcframes/f_%04d.jpg -i /tmp/dual_hud.mp4 '
           '-filter_complex "[0:v]crop=1920:1040:0:0,scale=1024:554,pad=1024:600:0:23:black[pc];[1:v][pc]hstack=inputs=2[v]" '
           '-map "[v]" -c:v libx264 -preset veryfast -crf 22 -pix_fmt yuv420p -shortest /tmp/dual_final.mp4 && '
           'ffprobe -v error -show_entries format=duration,size:stream=width,height,r_frame_rate -of default=nw=1 /tmp/dual_final.mp4')
    s, o, e = c.exec_command(cmd, timeout=180)
    print(o.read().decode(), e.read().decode()[:500], flush=True)
    sftp.get('/tmp/dual_final.mp4', OUT)
    sftp.close(); c.close()
    print('SAVED', OUT, os.path.getsize(OUT), flush=True)

if __name__ == '__main__':
    main()
