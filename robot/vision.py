"""Camera and face detection, using OpenCV's YuNet (see models/).

    python3 -m robot.vision [--show]    # follow faces; --show draws a live window
"""

import sys
import threading
import time

from .config import ROOT, Config
from .link import BoardError
from .tracking import Follower

MODEL = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
WIDTH, HEIGHT = 640, 480
DETECT_WIDTH, DETECT_HEIGHT = 320, 240  # 8 ms on a Pi 5, against 43 ms at full size


class LatestFrame:
    """Reads the camera continuously, so detection never works on old frames."""

    def __init__(self, open_camera, stop):
        self._open = open_camera
        self._stop = stop
        self._frame = None
        self._new = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        camera = self._open()
        while not self._stop.is_set():
            ok, frame = camera.read()
            if ok:
                self._frame = frame
                self._new.set()
                continue
            log("camera not delivering; retrying")
            camera.release()
            self._stop.wait(2)
            camera = self._open()
        camera.release()

    def next(self, timeout=0.5):
        """The newest frame not yet returned, or None."""
        if not self._new.wait(timeout):
            return None
        self._new.clear()
        return self._frame

    def join(self):
        self._thread.join(timeout=5)


def log(message):
    print(message, file=sys.stderr, flush=True)  # stdout belongs to MCP


class FaceTracker:
    def __init__(self, robot, show=False):
        self.robot = robot
        self.show = show
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        """Follow in the background. Raises if OpenCV or the model is missing."""
        if self._thread and self._thread.is_alive():
            return
        args = self._load()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, args=args, daemon=True)
        self._thread.start()

    def run(self):
        """Follow on this thread. A window only works from the main thread."""
        args = self._load()
        self._stop.clear()
        self._run(*args)

    def _load(self):
        import cv2  # optional: everything else works without it

        size = (DETECT_WIDTH, DETECT_HEIGHT)
        return cv2, cv2.FaceDetectorYN.create(str(MODEL), "", size, 0.7, 0.3, 50)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=15)

    def _open_camera(self, cv2):
        camera = cv2.VideoCapture(self.robot.config.camera, cv2.CAP_V4L2)
        camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # act on the newest frame
        return camera

    def _run(self, cv2, detector):
        config = self.robot.config
        follower = Follower(self._look, config.invert_eyes, config.eye_gain, config.camera_center)
        frames = LatestFrame(lambda: self._open_camera(cv2), self._stop)
        count, since = 0, time.monotonic()
        try:
            while not self._stop.is_set():
                frame = frames.next()
                if frame is None:
                    continue
                small = cv2.resize(frame, (DETECT_WIDTH, DETECT_HEIGHT))
                _, found = detector.detect(small)
                scale = frame.shape[1] / DETECT_WIDTH
                faces = [] if found is None else [tuple(int(v * scale) for v in f[:4]) for f in found]
                follower.update(faces, frame.shape[1], time.monotonic())
                count += 1
                if time.monotonic() - since >= 1:
                    log(f"{count} fps, {len(faces)} face(s), eyes {follower.sent}")
                    count, since = 0, time.monotonic()
                if self.show:
                    for x, y, w, h in faces:
                        main = (x, y, w, h) == follower.face
                        cv2.rectangle(frame, (x, y), (x + w, y + h),
                                      (0, 255, 0) if main else (160, 160, 160), 2)
                    cv2.imshow("faces (q to quit)", frame)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
        finally:
            self._stop.set()
            frames.join()
            if self.show:
                cv2.destroyAllWindows()

    def _look(self, angle):
        try:
            self.robot.face.look(angle, wait=False)
        except BoardError as error:
            log(f"eyes: {error}")
            self._stop.wait(2)


def main():
    from .service import Robot

    robot = Robot(Config.from_env())
    tracker = FaceTracker(robot, show="--show" in sys.argv)
    try:
        robot.face.look(100)  # opens the port before the camera starts
        log("following faces; Ctrl+C to stop")
        tracker.run()
    except KeyboardInterrupt:
        pass
    finally:
        tracker.stop()
        robot.close()


if __name__ == "__main__":
    main()
