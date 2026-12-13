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


def log(message):
    print(message, file=sys.stderr, flush=True)  # stdout belongs to MCP


class FaceTracker:
    def __init__(self, robot, show=False):
        self.robot = robot
        self.show = show
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        """Raises if OpenCV or the model is missing."""
        if self._thread and self._thread.is_alive():
            return
        import cv2  # optional: everything else works without it

        detector = cv2.FaceDetectorYN.create(str(MODEL), "", (WIDTH, HEIGHT), 0.8, 0.3, 50)
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, args=(cv2, detector), daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=15)

    def wait(self):
        while self._thread and self._thread.is_alive():
            self._thread.join(0.5)

    def _open_camera(self, cv2):
        camera = cv2.VideoCapture(self.robot.config.camera, cv2.CAP_V4L2)
        camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # act on the newest frame
        return camera

    def _run(self, cv2, detector):
        follower = Follower(self._look, self.robot.config.invert_eyes)
        camera = None
        try:
            while not self._stop.is_set():
                if camera is None:
                    camera = self._open_camera(cv2)
                ok, frame = camera.read()
                if not ok:
                    log("camera not delivering; retrying")
                    camera.release()
                    camera = None
                    self._stop.wait(2)
                    continue
                height, width = frame.shape[:2]
                detector.setInputSize((width, height))
                _, found = detector.detect(frame)
                faces = [] if found is None else [tuple(map(int, f[:4])) for f in found]
                follower.update(faces, width, time.monotonic())
                if self.show:
                    for x, y, w, h in faces:
                        main = (x, y, w, h) == follower.face
                        cv2.rectangle(frame, (x, y), (x + w, y + h),
                                      (0, 255, 0) if main else (160, 160, 160), 2)
                    cv2.imshow("faces (q to quit)", frame)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
        finally:
            if camera is not None:
                camera.release()
            if self.show:
                cv2.destroyAllWindows()

    def _look(self, angle):
        try:
            self.robot.face.look(angle)
        except BoardError as error:
            log(f"eyes: {error}")
            self._stop.wait(2)


def main():
    from .service import Robot

    robot = Robot(Config.from_env())
    tracker = FaceTracker(robot, show="--show" in sys.argv)
    try:
        robot.face.look(100)  # opens the port before the camera starts
        tracker.start()
        log("following faces; Ctrl+C to stop")
        tracker.wait()
    except KeyboardInterrupt:
        pass
    finally:
        tracker.stop()
        robot.close()


if __name__ == "__main__":
    main()
