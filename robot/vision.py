"""Camera, face detection (OpenCV's YuNet) and recognition (see faces.py).

    python3 -m robot.vision [--show]    # follow faces; --show draws a live window
"""

import queue
import sys
import threading
import time

from .config import ROOT, Config
from .faces import FaceBank, photos, with_info
from .link import BoardError
from .presence import Presence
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


class Recogniser:
    """Names faces on its own thread, so that the eyes never wait for it."""

    def __init__(self, presence, threshold, stop):
        self.presence = presence
        self._bank = FaceBank(threshold)
        self._stop = stop
        self._jobs = queue.Queue(maxsize=1)
        self.ready = threading.Event()  # set while there is nothing to do
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def submit(self, track, frame, face):
        self.ready.clear()
        self._jobs.put((track, frame, face))

    def _run(self):
        try:
            self._bank.load(log=log)  # takes a while with many photos
        except Exception as error:
            log(f"face recognition unavailable: {error}")
            return
        log(f"recognising: {', '.join(sorted(set(self._bank.names))) or 'nobody'}")
        self.ready.set()
        while not self._stop.is_set():
            try:
                track, frame, face = self._jobs.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                name = self._bank.match(self._bank.feature(frame, face))
                self.presence.record(track, name)
            except Exception as error:
                log(f"face recognition: {error}")
            self.ready.set()

    def join(self):
        self._thread.join(timeout=5)


class FaceTracker:
    def __init__(self, robot, show=False):
        self.robot = robot
        self.show = show
        self.following = True  # move the eyes; recognition runs either way
        self.presence = Presence()
        self._stop = threading.Event()
        self._thread = None

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive())

    def describe(self) -> str:
        if not self.running:
            return "The camera is off."
        # Names first: someone leaving in between then only drops their text.
        names = self.presence.names()
        return with_info(self.presence.describe(), names)

    def start(self):
        """Watch in the background. Raises if OpenCV or the model is missing."""
        if self.running:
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
        recogniser = None
        if photos():
            try:
                recogniser = Recogniser(self.presence, config.face_match, self._stop)
            except Exception as error:  # eyes must still follow
                log(f"face recognition unavailable: {error}")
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
                found = [] if found is None else found
                faces = [tuple(int(v * scale) for v in f[:4]) for f in found]
                now = time.monotonic()
                if self.following:
                    follower.update(faces, frame.shape[1], now)
                if recogniser:
                    tracks = self.presence.update(faces, now)
                    if recogniser.ready.is_set():
                        due = self.presence.due(tracks, now)
                        if due is not None:
                            row = found[due].copy()
                            row[:14] *= scale  # box and landmarks; the last is the score
                            recogniser.submit(tracks[due], frame.copy(), row)
                count += 1
                if time.monotonic() - since >= 1:
                    log(f"{count} fps, {len(faces)} face(s), eyes {follower.sent}. "
                        f"{self.presence.describe()}")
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
            if recogniser:
                recogniser.join()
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
