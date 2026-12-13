"""Take one photo, box the faces and print where they are.

    python3 -m test.hardware.snapshot
"""

import cv2

from robot.config import Config
from robot.vision import MODEL, FaceTracker


class Robot:
    config = Config.from_env()


camera = FaceTracker(Robot)._open_camera(cv2)
for _ in range(25):  # let exposure settle
    ok, frame = camera.read()
camera.release()
if not ok:
    raise SystemExit("camera busy or not delivering")
detector = cv2.FaceDetectorYN.create(str(MODEL), "", (320, 240), 0.7, 0.3, 50)
found = detector.detect(cv2.resize(frame, (320, 240)))[1]
for face in [] if found is None else found:
    x, y, w, h = (int(v * 2) for v in face[:4])
    print("face", (x, y, w, h), "centre", round((x + w / 2) / 640, 3))
    cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
cv2.imwrite("test/logs/me.jpg", frame)
