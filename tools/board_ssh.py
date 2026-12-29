#!/usr/bin/env python3
"""通过 SSH 在 OK3576-C 上执行命令（PC 端辅助工具）。

环境变量：
  BOARD_HOST   板端 IP（必填，例如 <BOARD_IP>）
  BOARD_PORT   SSH 端口，默认 22
  BOARD_USER   用户名，默认 root
  BOARD_PASS   密码，默认留空（优先使用 ~/.ssh 密钥）

用法：
  BOARD_HOST=<BOARD_IP> BOARD_USER=root BOARD_PASS=<PASSWORD> python3 tools/board_ssh.py "uname -a"
"""
import os
import sys
import paramiko

HOST = os.environ.get("BOARD_HOST", "")
PORT = int(os.environ.get("BOARD_PORT", "22"))
USER = os.environ.get("BOARD_USER", "root")
PASS = os.environ.get("BOARD_PASS", "")


def connect():
    if not HOST:
        raise RuntimeError("请先设置环境变量 BOARD_HOST=<BOARD_IP>")
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, port=PORT, username=USER, password=PASS or None,
              timeout=10, allow_agent=True, look_for_keys=True)
    return c, USER


def run(cmd, timeout=1800):
    c, user = connect()
    print(f"[ssh {user}@{HOST}] {cmd}", flush=True)
    stdin, stdout, stderr = c.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace")
    err = stderr.read().decode("utf-8", "replace")
    code = stdout.channel.recv_exit_status()
    c.close()
    if out:
        print(out, end="" if out.endswith("\n") else "\n", flush=True)
    if err:
        print("[stderr]", err, end="" if err.endswith("\n") else "\n", flush=True)
    return code


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    sys.exit(run(" ".join(sys.argv[1:])))
