#!/usr/bin/env python3
"""通过 USB-TTL 串口登录 OK3576-C 并自动执行命令。

环境变量：
  SERIAL_PORT   串口设备，Linux 如 /dev/ttyUSB0，Windows 如 COM3（必填）
  SERIAL_BAUD   波特率，默认 115200
  BOARD_USER    用户名，默认 root
  BOARD_PASS    密码，默认 root（首次登录按需修改）

用法：
  SERIAL_PORT=COM3 python3 tools/board_exec.py "uname -a" "free -h"
  SERIAL_PORT=COM3 python3 tools/board_exec.py --interactive
"""
import os
import sys
import time
import serial

PORT = os.environ.get("SERIAL_PORT", "")
BAUD = int(os.environ.get("SERIAL_BAUD", "115200"))
USER = os.environ.get("BOARD_USER", "root")
PASS = os.environ.get("BOARD_PASS", "root")


def read_until(s, needles, timeout=8.0):
    buf = b""
    end = time.time() + timeout
    while time.time() < end:
        chunk = s.read(4096)
        if chunk:
            buf += chunk
            tail = buf.decode("utf-8", "replace")
            for n in needles:
                if n in tail:
                    return tail
    return buf.decode("utf-8", "replace")


def connect():
    if not PORT:
        raise RuntimeError("请先设置环境变量 SERIAL_PORT（如 /dev/ttyUSB0 或 COM3）")
    s = serial.Serial(PORT, BAUD, timeout=0.1)
    s.reset_input_buffer()
    s.write(b"\r\n")
    out = read_until(s, ["login:", "# "], 3.0)
    if "login:" in out:
        s.write((USER + "\r\n").encode())
        out = read_until(s, ["Password:", "# "], 5.0)
    if "Password:" in out:
        s.write((PASS + "\r\n").encode())
        read_until(s, ["# "], 5.0)
    return s


def run(s, cmd, wait=12):
    s.reset_input_buffer()
    s.write((cmd + "\r\n").encode())
    return read_until(s, ["# "], wait)


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    s = connect()
    if a[0] == "--interactive":
        import serial.tools.miniterm
        s.close()
        serial.tools.miniterm.main(argv=["-p", PORT, "-b", str(BAUD)])
        return
    for cmd in a:
        print(run(s, cmd), flush=True)
    s.close()


if __name__ == "__main__":
    main()
