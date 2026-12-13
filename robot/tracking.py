"""Choosing the main person and turning their position into an eye angle.

No camera or OpenCV here, so it can be tested anywhere. A face is (x, y, w, h).
The camera is fixed: only the marble eyes move.
"""

from .boards import EYE_CENTER, EYE_LEFT, EYE_RIGHT


def choose(faces, width, previous=None, center=0.5):
    """The biggest, most central face, preferring the one already followed."""

    def score(face):
        x, y, w, h = face
        centre = x + w / 2
        value = w * h * (1 - 0.5 * min(1.0, abs(centre / width - center) * 2))
        if previous is not None:
            px, py, pw, ph = previous
            if abs(centre - (px + pw / 2)) < pw and abs(y + h / 2 - (py + ph / 2)) < ph:
                value *= 1.6  # do not jump between two similar people
        return value

    return max(faces, key=score, default=None)


def eye_angle(face, width, invert=False, gain=1.0, center=0.5):
    """`invert` flips the direction; this robot needs it (see Config.invert_eyes)."""
    # 0 where `center` is (straight ahead), negative towards image left
    offset = ((face[0] + face[2] / 2) / width - center) * 2
    offset = max(-1.0, min(1.0, (-offset if invert else offset) * gain))
    end = EYE_LEFT if offset < 0 else EYE_RIGHT
    return round(EYE_CENTER + (end - EYE_CENTER) * abs(offset))


class Follower:
    """Turns detections into a few, steady eye commands."""

    MIN_CHANGE = 2         # degrees; smaller moves only make the servo jitter
    MIN_INTERVAL = 0.05    # seconds between serial commands
    LOST_AFTER = 2.0       # seconds without a face before looking ahead again
    SMOOTHING = 0.7        # the sketch smooths too

    def __init__(self, look, invert=False, gain=1.0, center=0.5):
        self.center = center
        self.look = look
        self.invert = invert
        self.gain = gain
        self.face = None
        self._angle = float(EYE_CENTER)
        self.sent = None
        self._sent_at = self._seen_at = float("-inf")

    def update(self, faces, width, now):
        face = choose(faces, width, self.face, self.center)
        if face is not None:
            self.face, self._seen_at = face, now
            target = eye_angle(face, width, self.invert, self.gain, self.center)
            self._angle += (target - self._angle) * self.SMOOTHING
        elif now - self._seen_at >= self.LOST_AFTER:
            self.face, self._angle = None, float(EYE_CENTER)
        else:
            return
        angle = round(self._angle)
        if now - self._sent_at < self.MIN_INTERVAL:
            return
        if self.sent is not None and abs(angle - self.sent) < self.MIN_CHANGE:
            return
        self.look(angle)
        self.sent, self._sent_at = angle, now
