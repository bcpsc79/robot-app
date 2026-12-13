"""Gestures relayed by the face board over WiFi. Waits for the hand to join first.

    python3 test/hardware/hand_via_face.py /dev/serial/by-id/...
"""

import json
import sys
import time

import serial

from face_test import overcurrents, read_until_status


def main(path):
    before = overcurrents()
    port = serial.Serial()
    port.port, port.baudrate, port.timeout = path, 115200, 0.1
    port.dtr = port.rts = False
    port.open()
    try:
        start = time.monotonic()
        while time.monotonic() - start < 60:
            line = port.readline().decode(errors="replace").strip()
            if "hand controller connected" in line:
                print(f"hand joined after {time.monotonic() - start:.0f}s")
                break
        else:
            sys.exit("hand never joined")
        for command in ["HAND:PEACE", "HAND:FIST", "HAND:OPEN"]:
            port.reset_input_buffer()
            sent = time.monotonic()
            port.write((json.dumps({"command": command}) + "\n").encode())
            lines = read_until_status(port, 6)
            status = next((l for l in lines if l.startswith('{"status"')), "NO REPLY")
            print(f"{command:12} {time.monotonic() - sent:5.2f}s  {status}")
            time.sleep(2)
            if overcurrents() != before:
                sys.exit("ABORT: new USB over-current")
    finally:
        port.close()


if __name__ == "__main__":
    main(sys.argv[1])
