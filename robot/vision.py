"""Camera, face detection (OpenCV's YuNet) and recognition (see faces.py).

    python3 -m robot.vision [--show]    # follow faces; --show draws a live window
"""

import queue
import sys
import threading
import time

from . import remember
from .config import ROOT, Config
from .faces import FACES, FaceBank, photos, with_info
from .link import BoardError
from .presence import Presence, Visitors
from .preview import Preview
from .tracking import Follower

MODEL = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
WIDTH, HEIGHT = 640, 480
COUNTDOWN = 3  # seconds to get ready, when there is a screen to show it on
CAPTURE_SECONDS = 8.0  # the pictures are spread over this long
CAPTURE_LIMIT = 12.0   # and given up on after this long
MAX_FPS = 15  # enough to follow a face; more only warms the Pi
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
        failing = False
        while not self._stop.is_set():
            ok, frame = camera.read()
            if ok:
                failing = False
                self._frame = frame
                self._new.set()
                continue
            if not failing:  # once, not every two seconds
                log("camera not delivering; retrying")
                failing = True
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
        self.loaded = threading.Event()  # set once the photos have been read
        self.bank = self._bank
        self._visitors = Visitors(self._bank.similar)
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
        self.loaded.set()
        self.ready.set()
        while not self._stop.is_set():
            try:
                track, frame, face = self._jobs.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                feature = self._bank.feature(frame, face)
                name = self._bank.match(feature)
                track.visitor = self._visitors.see(feature, track.visitor)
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
        self.preview = None  # the chest screen's view, if there is one
        self._stop = threading.Event()
        self._thread = None
        self.delivering = threading.Event()  # set once the camera sends pictures
        self._recogniser = None
        self._wanted = None  # a queue while someone is being remembered
        self._latest = None  # (frame, when), for one picture on request
        self._resume_at = 0.0  # eyes are held where a command put them until then
        self._enrolling = threading.Lock()

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive())

    @property
    def seeing(self) -> bool:
        """Are pictures arriving now?"""
        latest = self._latest
        return self.running and latest is not None and time.monotonic() - latest[1] <= 2

    def pause(self, seconds: float) -> None:
        """Leave the eyes to a command for a while, then follow again."""
        self._resume_at = time.monotonic() + seconds

    def follow(self, enabled: bool) -> None:
        self.following, self._resume_at = enabled, 0.0

    def _steer(self, follower, faces, width, now) -> None:
        if not self.following:
            return
        if now < self._resume_at:
            follower.sent = None  # something else moved the eyes: send again after
            return
        follower.update(faces, width, now)

    def describe(self) -> str:
        if not self.seeing:
            return "The camera is off."
        # Names first: someone leaving in between then only drops their text.
        names = self.presence.names()
        return with_info(self.presence.describe(), names)

    def closest(self) -> set:
        return self.presence.closest() if self.seeing else set()

    def snapshot(self) -> bytes | None:
        """The current picture as a JPEG, or None if the camera is not delivering."""
        if not self.seeing:
            return None
        latest = self._latest
        import cv2

        ok, data = cv2.imencode(".jpg", latest[0], [cv2.IMWRITE_JPEG_QUALITY, 80])
        return data.tobytes() if ok else None

    def remember(self, name, role="", folder=FACES, seconds=CAPTURE_SECONDS,
                 limit=CAPTURE_LIMIT) -> str:
        """Learn the person in front. Blocks; keep `limit` well under the tool's
        time limit, or a save could happen after the tool reported failure."""
        name, role = remember.clean_name(name), remember.clean_role(role)
        recogniser = self._recogniser
        if not self.running or recogniser is None:
            raise remember.Refused("the camera is off")
        if not recogniser.loaded.is_set():
            raise remember.Refused("I am still waking up; try again shortly")
        if not self._enrolling.acquire(blocking=False):
            raise remember.Refused("I am already remembering someone")
        try:
            self._get_ready(name)
            features, images = self._collect(recogniser.bank, seconds, limit)
            if remember.check(name, features, recogniser.bank, folder):
                return f"Already remembered {name}; nothing was changed"
            remember.save(name, role, images, folder)
            for feature in features:
                recogniser.bank.add(name, feature)
            self.presence.recheck()
            return f"Remembered {name}"
        finally:
            self._wanted = None
            if self.preview:
                self.preview.end_capture()
            self._enrolling.release()

    def _get_ready(self, name) -> None:
        """Count down on the screen, so they can get into place."""
        if not self.preview:
            return
        self.preview.start_capture(remember.SAMPLES, name)
        for left in range(COUNTDOWN, 0, -1):
            self.preview.capture["countdown"] = left
            time.sleep(1)
        self.preview.capture["countdown"] = 0

    def _collect(self, bank, seconds, limit):
        """Features and JPEG crops of the nearest face, spread over `seconds`."""
        frames = self._wanted = queue.Queue(maxsize=1)
        gap = seconds / remember.SAMPLES
        start = time.monotonic()
        features, images, why, next_at = [], [], "the camera sent no picture", start
        while len(features) < remember.SAMPLES:
            left = start + limit - time.monotonic()
            if left <= 0:
                raise remember.Refused(why)
            try:
                frame, found = frames.get(timeout=left)
            except queue.Empty:
                continue
            if time.monotonic() < next_at:
                continue
            index, problem = remember.main_face(found)
            if index is None:
                why = problem
                self._hint(problem)
                continue
            next_at = time.monotonic() + gap
            why = "I did not get enough clear pictures"
            features.append(bank.feature(frame, found[index]))
            images.append(self._crop(frame, found[index]))
            self._hint("")
            if self.preview:
                self.preview.images.append(images[-1])
        return features, images

    def _hint(self, text: str) -> None:
        if self.preview:
            self.preview.capture["hint"] = text

    def _crop(self, frame, face) -> bytes:
        """The face with some margin, so that bystanders are not stored."""
        import cv2

        x, y, w, h = (int(v) for v in face[:4])
        crop = frame[max(0, y - h // 2):y + h * 3 // 2, max(0, x - w // 2):x + w * 3 // 2]
        ok, data = cv2.imencode(".jpg", crop)
        if not ok:
            raise remember.Refused("I could not save the picture")
        return data.tobytes()

    def rename(self, name, new_name="", role="", folder=FACES) -> str:
        if not self._enrolling.acquire(blocking=False):
            raise remember.Refused("I am busy remembering someone")
        try:
            old, new = remember.rename(name, new_name, role, folder)
            if self._recogniser:
                self._recogniser.bank.rename(old, new)
            self.presence.recheck(old)
            return f"Renamed {old} to {new}" if new != old else f"Updated {new}"
        finally:
            self._enrolling.release()

    def forget(self, name, folder=FACES) -> str:
        gone = remember.forget(name, folder)
        recogniser = self._recogniser
        if recogniser:
            recogniser.bank.remove(gone)
            for person, path in photos(folder):  # photos the team added stay known
                if person == gone:
                    log(f"{path} is kept; it will be known again after a restart")
        self.presence.recheck(gone)
        return f"Forgot {gone}"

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

    def open_preview(self, port: int) -> None:
        if port:
            try:
                self.preview = Preview(port)
            except OSError as error:  # the eyes must still follow
                log(f"screen preview unavailable: {error}")

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=15)

    def _open_camera(self, cv2):
        backend = cv2.CAP_V4L2 if sys.platform == "linux" else cv2.CAP_ANY
        camera = cv2.VideoCapture(self.robot.config.camera, backend)
        camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # act on the newest frame
        return camera

    def _run(self, cv2, detector):
        config = self.robot.config
        follower = Follower(self._look, config.invert_eyes, config.eye_gain, config.camera_center)
        recogniser = None
        try:  # with no photos too: strangers are still told apart
            recogniser = Recogniser(self.presence, config.face_match, self._stop)
        except Exception as error:  # eyes must still follow
            log(f"face recognition unavailable: {error}")
        self._recogniser = recogniser
        frames = LatestFrame(lambda: self._open_camera(cv2), self._stop)
        count, since = 0, time.monotonic()
        handled = 0.0
        try:
            while not self._stop.is_set():
                frame = frames.next()
                if frame is None or time.monotonic() - handled < 0.7 / MAX_FPS:
                    continue
                handled = time.monotonic()
                if not self.delivering.is_set():
                    log("camera on")
                self.delivering.set()
                small = cv2.resize(frame, (DETECT_WIDTH, DETECT_HEIGHT))
                _, found = detector.detect(small)
                scale = frame.shape[1] / DETECT_WIDTH
                found = [] if found is None else found
                faces = [tuple(int(v * scale) for v in f[:4]) for f in found]
                now = time.monotonic()
                self._latest = frame, now
                wanted = self._wanted
                if wanted is not None and not wanted.full():
                    rows = [f.copy() for f in found]
                    for row in rows:
                        row[:14] *= scale
                    wanted.put((frame.copy(), rows))
                if self.preview:
                    self.preview.publish(frame, faces, now)
                self._steer(follower, faces, frame.shape[1], now)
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
            self._recogniser = None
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
