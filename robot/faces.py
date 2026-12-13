"""Matching faces against photos of known people, using OpenCV's SFace.

Photos go in faces/<Name>/*.jpg (not committed). Several per person, taken with
the robot's camera if possible, work best.

    python3 -m robot.faces      # check that a face is found in every photo
"""

from .config import ROOT

FACES = ROOT / "faces"
DETECTOR = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
RECOGNISER = ROOT / "models" / "face_recognition_sface_2021dec.onnx"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MATCH = 0.363  # OpenCV's recommended cosine threshold for SFace
LARGEST_SIDE = 640  # photos are shrunk to this; YuNet misses very large faces


def photos(folder=FACES):
    """(name, path) for every photo."""
    if not folder.is_dir():
        return []
    return [(person.name, path)
            for person in sorted(folder.iterdir()) if person.is_dir()
            for path in sorted(person.iterdir()) if path.suffix.lower() in EXTENSIONS]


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
        self.names.append(name)
        self._features.append(feature)

    def feature(self, image, face):
        """A unit vector describing a face. `face` is a full YuNet detection row."""
        aligned = self._recogniser.alignCrop(image, face)
        feature = self._recogniser.feature(aligned).ravel()
        return feature / self._np.linalg.norm(feature)

    def match(self, feature) -> str:
        """The name of the closest photo, or "" if none is close enough."""
        if not self.names:
            return ""
        scores = self._np.stack(self._features) @ feature  # cosine similarity
        best = int(scores.argmax())
        return self.names[best] if scores[best] >= self.threshold else ""


def main():
    bank = FaceBank()
    bank.load()
    total = len(photos())
    print(f"{len(bank.names)} of {total} photos usable; "
          f"people: {', '.join(sorted(set(bank.names))) or 'none'}")


if __name__ == "__main__":
    main()
