"""Visible, one-part-at-a-time tests for a person watching the robot.

    python3 -u -m test.hardware.show hand|eye|jaw
"""

import json
import sys
import time

import serial

from robot.boards import GESTURES
from robot.config import Config

from .face_test import overcurrents, read_until_status

# Open and closed angles, from firmware/hand/hand.ino
FINGERS = {"thumb": (26, 135), "index": (180, 0), "middle": (168, 40),
           "ring": (159, 32), "little": (0, 150)}


def hand_steps():
    for finger, (opened, closed) in FINGERS.items():
        yield f"{finger} close", f"HAND:SET:{finger}:{closed}", 1.5
        yield f"{finger} open", f"HAND:SET:{finger}:{opened}", 1.5
    for name in GESTURES:
        yield name, f"HAND:{name}", 3
    yield "finish open", "HAND:open", 1


def eye_steps():
    for label, angle in [("centre", 100), ("right", 60), ("centre", 100), ("left", 130),
                         ("centre", 100), ("right", 60), ("left", 130), ("centre", 100)]:
        yield label, f"EYE:MANUAL:{angle}", 3
    yield "wander on its own", "EYE:CIRCUMSTANCES", 10
    yield "finish centre", "EYE:AUTO", 2


def jaw_steps():
    for label, amount in [("closed", 0), ("quarter", 0.25), ("half", 0.5), ("full", 1),
                          ("closed", 0)]:
        yield label, f"JAW:SET:{amount}", 3
    for i in range(12):
        yield f"chatter {i + 1}", f"JAW:SET:{0.7 if i % 2 == 0 else 0.05}", 0.4
    yield "finish closed", "JAW:SET:0", 1


PARTS = {"hand": hand_steps, "eye": eye_steps, "jaw": jaw_steps}


def main(part):
    before = overcurrents()
    port = serial.Serial()
    port.port, port.baudrate, port.timeout = Config.from_env().face_port, 115200, 0.1
    port.dtr = port.rts = False
    port.open()
    try:
        start = time.monotonic()
        while "hand controller connected" not in port.readline().decode(errors="replace"):
            if time.monotonic() - start > 40:
                if part == "hand":
                    sys.exit("hand never joined")
                break
        failures = 0
        for label, command, pause in PARTS[part]():
            port.reset_input_buffer()
            port.write((json.dumps({"command": command}) + "\n").encode())
            lines = read_until_status(port, 6)
            ok = any(l.startswith('{"status":"ok"') for l in lines)
            failures += not ok
            print(f"{time.strftime('%H:%M:%S')}  {label:20} {'ok' if ok else 'FAILED'}")
            time.sleep(pause)
            if overcurrents() != before:
                sys.exit("ABORT: new USB over-current")
        print(f"{part} test finished, {failures} failed")
    finally:
        port.close()


if __name__ == "__main__":
    main(sys.argv[1])
