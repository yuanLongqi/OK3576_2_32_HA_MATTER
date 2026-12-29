"""Parallel diagnostics on OK3576-C: each check runs in its own thread + SSH channel."""
import sys, os, time, struct
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_ssh import connect

CHECKS = {
    "irq_vs_events": r"""
echo "[irq before]"; grep edt /proc/interrupts
python3 - <<'PY'
import struct, time, os
fd=os.open('/dev/input/event5', os.O_RDONLY|os.O_NONBLOCK)
t0=time.time(); buf=b''; n=0
while time.time()-t0<10:
    try:
        buf+=os.read(fd,24*64)
    except BlockingIOError:
        time.sleep(0.02); continue
    while len(buf)>=24:
        s,us,ty,co,va=struct.unpack('llHHi',buf[:24]); buf=buf[24:]; n+=1
        if n<=30: print('  EV %d.%06d type=%d code=%d val=%d'%(s,us,ty,co,va))
print('events_in_10s:',n)
os.close(fd)
PY
echo "[irq after]"; grep edt /proc/interrupts
""",
    "irq_rates": r"""
for i in 1 2 3 4 5; do grep edt /proc/interrupts | awk '{print $2}'; sleep 1; done
""",
    "threads": r"""
top -H -b -n 2 -d 1 -p 1972,2009,938,822 | grep -E '^top|Xorg|python3|matter|matter-server'
""",
    "driver": r"""
lsmod | grep -iE 'ft5|edt' ; echo ---
cat /sys/bus/i2c/devices/2-0038/name 2>/dev/null; echo ---
ls -l /sys/bus/i2c/drivers/edt_ft5x06/ 2>/dev/null; echo ---
cat /sys/bus/i2c/devices/2-0038/power/control 2>/dev/null; echo ---
dmesg | grep -iE '2ac50000|ft5|edt|i2c' | tail -15
""",
    "sched": r"""
for i in 1 2 3; do cat /proc/loadavg; awk '/^cpu /{t=$2+$3+$4+$5+$6+$7+$8+$9+$10+$11; printf "total=%d idle=%d\n", t, $5}' /proc/stat; sleep 1; done
cat /proc/pressure/cpu 2>/dev/null
""",
}

def run(name, cmd):
    try:
        c, user = connect()
        _, so, se = c.exec_command(cmd, timeout=40)
        out = so.read().decode("utf-8", "replace")
        err = se.read().decode("utf-8", "replace")
        code = so.channel.recv_exit_status()
        c.close()
        return name, out, err, code
    except Exception as e:
        return name, "", repr(e), -1

with ThreadPoolExecutor(max_workers=len(CHECKS)) as ex:
    futs = [ex.submit(run, n, cmd) for n, cmd in CHECKS.items()]
    for f in futs:
        name, out, err, code = f.result()
        print("=" * 20, name, "exit", code)
        print(out.strip())
        if err.strip():
            print("[stderr]", err.strip()[:600])
