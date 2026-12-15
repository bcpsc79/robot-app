"""Matching faces against photos of known people, using OpenCV's SFace.

Photos go in faces/<Name>/*.jpg (not committed). Several per person, taken with
the robot's camera if possible, work best. A .txt file beside them says who the
person is; the model reads it when it sees them.

    python3 -m robot.faces      # check that a face is found in every photo
"""

import threading

from .config import ROOT

FACES = ROOT / "faces"
DETECTOR = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
RECOGNISER = ROOT / "models" / "face_recognition_sface_2021dec.onnx"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MATCH = 0.45  # SFace's own default is 0.363; on the team's photos other people reach 0.36
               # and the same person stays above 0.50
MARGIN = 0.05  # the best person must beat every other person by this much
LARGEST_SIDE = 640  # photos are shrunk to this; YuNet misses very large faces
LONGEST_INFO = 1000  # characters per person, so one file cannot fill the context


def photos(folder=FACES):
    """(name, path) for every photo."""
    if not folder.is_dir():
        return []
    return [(person.name, path)
            for person in sorted(folder.iterdir())
            if person.is_dir() and not person.name.startswith(".")
            for path in sorted(person.iterdir()) if path.suffix.lower() in EXTENSIONS]


def info(name, folder=FACES) -> str:
    """What the .txt files in a person's folder say, as one line."""
    texts = []
    for path in sorted((folder / name).glob("*.txt")):
        try:  # utf-8-sig: Notepad may start the file with a byte order mark
            texts.append(path.read_text(encoding="utf-8-sig", errors="replace"))
        except OSError:
            pass  # a bad file must not stop the robot naming the person
    return " ".join(" ".join(texts).split())[:LONGEST_INFO]


def with_info(report, names, folder=FACES) -> str:
    """The camera's report, followed by what is known about those in it."""
    about = [(name, info(name, folder)) for name in names]
    return "\n".join([report] + [f"About {name}: {text}" for name, text in about if text])


class FaceBank:
    def __init__(self, threshold=MATCH):
        import cv2  # optional, like the rest of the vision
        import numpy

        if not RECOGNISER.exists():
            raise FileNotFoundError(f"missing {RECOGNISER}")
        self._cv2, self._np = cv2, numpy
        self._recogniser = cv2.FaceRecognizerSF.create(str(RECOGNISER), "")
        self.threshold = threshold
        self.names = []
        self._features = []
        # The model is not thread safe, and remembering runs beside recognising
        self._lock = threading.Lock()

    def load(self, folder=FACES, log=print):
        cv2 = self._cv2
        detector = cv2.FaceDetectorYN.create(str(DETECTOR), "", (320, 320), 0.7, 0.3, 50)
        for name, path in photos(folder):
            # imdecode, because imread fails on non-ASCII (Bangla) paths on Windows
            image = cv2.imdecode(self._np.fromfile(path, self._np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                log(f"cannot read {path}")
                continue
            scale = min(1.0, LARGEST_SIDE / max(image.shape[:2]))
            if scale < 1:
                image = cv2.resize(image, None, fx=scale, fy=scale)
            detector.setInputSize((image.shape[1], image.shape[0]))
            _, found = detector.detect(image)
            if found is None:
                log(f"no face in {path}")
                continue
            self.add(name, self.feature(image, max(found, key=lambda f: f[2] * f[3])))

    def add(self, name, feature):
        with self._lock:
            self.names.append(name)
            self._features.append(feature)

    def rename(self, old, new):
        with self._lock:
            self.names = [new if known == old else known for known in self.names]

    def remove(self, name):
        with self._lock:
            keep = [i for i, known in enumerate(self.names) if known != name]
            self.names = [self.names[i] for i in keep]
            self._features = [self._features[i] for i in keep]

    def feature(self, image, face):
        """A unit vector describing a face. `face` is a full YuNet detection row."""
        with self._lock:
            aligned = self._recogniser.alignCrop(image, face)
            feature = self._recogniser.feature(aligned).ravel()
        return feature / self._np.linalg.norm(feature)

    def match(self, feature) -> str:
        """The name of the closest photo, or "" if none is close enough."""
        with self._lock:
            if not self.names:
                return ""
            scores = self._np.stack(self._features) @ feature  # cosine similarity
            best = int(scores.argmax())
            if scores[best] < self.threshold:
                return ""
            rest = [s for s, n in zip(scores, self.names) if n != self.names[best]]
            if rest and scores[best] - max(rest) < MARGIN:
                return ""  # could be someone else too
            return self.names[best]

    def similar(self, a, b) -> bool:
        return float(a @ b) >= self.threshold


def main():
    bank = FaceBank()
    bank.load()
    total = len(photos())
    for name in sorted(set(bank.names)):
        print(f"{name}: {info(name) or '(no .txt file)'}")
    print(f"{len(bank.names)} of {total} photos usable; "
          f"people: {', '.join(sorted(set(bank.names))) or 'none'}")


if __name__ == "__main__":
    main()
