"""Find serial boards and work out which sketch each runs. Sends nothing that moves.

Opening a port can reset the board, so its boot code may move servos.
    python3 test/hardware/probe.py
"""

import glob
import time

import serial


def listen(port, seconds):
    end, data = time.monotonic() + seconds, b""
    while time.monotonic() < end:
        data += port.read(512)
    return data.decode(errors="replace")


def show(title, text):
    lines = [l for l in text.splitlines() if l.strip()]
    print(f"--- {title}: {len(lines)} lines")
    for line in lines[:30]:
        print("   ", line[:220])


def main():
    ports = sorted(glob.glob("/dev/serial/by-id/*"))
    print("ports:", ports or "none")
    for name in ports:
        print(f"\n=== {name}")
        port = serial.Serial()
        port.port, port.baudrate, port.timeout = name, 115200, 0.1
        port.dtr = port.rts = False
        port.open()
        try:
            show("after opening", listen(port, 8))
            for command in ("status", '{"command":"PING"}'):
                port.write((command + "\n").encode())
                show(f"reply to {command}", listen(port, 3))
        finally:
            port.close()


if __name__ == "__main__":
    main()
