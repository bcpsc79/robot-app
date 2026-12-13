"""The application's own code against the real face board (hand relayed).

    python3 -m test.hardware.app_test
"""

import time

from robot.config import Config
from robot.link import BoardError
from robot.service import Robot


def main():
    robot = Robot(Config.from_env())
    steps = [("look 100", lambda: robot.face.look(100)),
             ("wait for hand", lambda: time.sleep(20)),
             ("gesture peace", lambda: robot.gesture("peace")),
             ("gesture open", lambda: robot.gesture("open")),
             ("jaw closed", lambda: robot.face.jaw(0))]
    try:
        for label, step in steps:
            start = time.monotonic()
            try:
                step()
                result = "ok"
            except BoardError as error:
                result = f"FAILED: {error}"
            print(f"{label:16} {time.monotonic() - start:5.2f}s  {result}")
    finally:
        robot.close()


if __name__ == "__main__":
    main()
