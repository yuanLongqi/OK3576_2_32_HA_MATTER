"""Minimal serial console helper for the RK3576 board via USB-TTL.

Usage:
  python serial_ctl.py probe [baud]
  python serial_ctl.py mon [port] [baud] [seconds]
  python serial_ctl.py cmd "command" [port] [baud] [wait_sec]
"""
import sys
import time
import serial
import serial.tools.list_ports

DEFAULT_BAUD = 115200


def ports():
    return [p.device for p in serial.tools.list_ports.comports()]


def decode(b):
    return b.decode("utf-8", "replace")


def probe(baud=DEFAULT_BAUD):
    found = ports()
    print("ports:", found)
    for name in found:
        try:
            s = serial.Serial(name, baud, timeout=0.2)
            time.sleep(0.2)
            s.reset_input_buffer()
            buf = b""
            end = time.time() + 2.5
            while time.time() < end:
                chunk = s.read(4096)
                if chunk:
                    buf += chunk
                else:
                    time.sleep(0.05)
            s.close()
            print(f"=== {name} @ {baud}: {len(buf)} bytes ===")
            if buf:
                print(decode(buf[-3000:]))
        except Exception as e:
            print(f"=== {name}: ERROR {e} ===")


def mon(port=None, baud=DEFAULT_BAUD, seconds=10):
    port = port or (ports()[0] if ports() else None)
    if not port:
        print("no serial port")
        return
    s = serial.Serial(port, baud, timeout=0.2)
    end = time.time() + seconds
    while time.time() < end:
        chunk = s.read(4096)
        if chunk:
            sys.stdout.write(decode(chunk))
            sys.stdout.flush()
    s.close()


def cmd(command, port=None, baud=DEFAULT_BAUD, wait=3.0):
    port = port or (ports()[0] if ports() else None)
    if not port:
        print("no serial port")
        return
    s = serial.Serial(port, baud, timeout=0.1)
    s.reset_input_buffer()
    s.write((command + "\r\n").encode("utf-8"))
    end = time.time() + wait
    out = b""
    while time.time() < end:
        chunk = s.read(4096)
        if chunk:
            out += chunk
            end = time.time() + min(1.0, wait)  # extend slightly on activity
        else:
            time.sleep(0.05)
    s.close()
    print(decode(out))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "probe":
        probe(int(a[1]) if len(a) > 1 else DEFAULT_BAUD)
    elif a[0] == "mon":
        mon(a[1] if len(a) > 1 else None, int(a[2]) if len(a) > 2 else DEFAULT_BAUD,
            float(a[3]) if len(a) > 3 else 10)
    elif a[0] == "cmd":
        cmd(a[1], a[2] if len(a) > 2 else None, int(a[3]) if len(a) > 3 else DEFAULT_BAUD,
            float(a[4]) if len(a) > 4 else 3.0)
    else:
        print("unknown:", a[0])
