"""Gentle face test: small eye and jaw moves, then one hand command via the face.

Stops if the board resets or the Pi logs a new USB over-current.
    python3 test/hardware/face_test.py /dev/serial/by-id/...
"""

import json
import subprocess
import sys
import time

import serial

STEPS = ["EYE:MANUAL:90", "EYE:MANUAL:110", "EYE:MANUAL:100",
         "JAW:SET:0.30", "JAW:SET:0.00", "HAND:OPEN", "EYE:AUTO"]


def overcurrents():
    log = subprocess.run(["dmesg"], capture_output=True, text=True).stdout
    return log.count("over-current")


def read_until_status(port, seconds):
    end, lines = time.monotonic() + seconds, []
    while time.monotonic() < end:
        line = port.readline().decode(errors="replace").strip()
        if line:
            lines.append(line)
            if line.startswith('{"status"'):
                break
    return lines


def main(path):
    before = overcurrents()
    port = serial.Serial()
    port.port, port.baudrate, port.timeout = path, 115200, 0.1
    port.dtr = port.rts = False
    port.open()
    try:
        time.sleep(9)  # boot, including the first hand check
        for command in STEPS:
            port.reset_input_buffer()
            start = time.monotonic()
            port.write((json.dumps({"command": command}) + "\n").encode())
            lines = read_until_status(port, 6)
            took = time.monotonic() - start
            status = next((l for l in lines if l.startswith('{"status"')), "NO REPLY")
            print(f"{command:16} {took:5.2f}s  {status}")
            for line in lines:
                if "HTTP" in line or "ESP8266" in line:
                    print("      ", line[:200])
            time.sleep(1.5)
            extra = port.read(port.in_waiting).decode(errors="replace")
            if "rst:0x" in extra or any("rst:0x" in l for l in lines):
                sys.exit("ABORT: board reset")
            if overcurrents() != before:
                sys.exit("ABORT: new USB over-current")
        print("done, no resets, no over-current")
    finally:
        port.close()


if __name__ == "__main__":
    main(sys.argv[1])
