"""Who is in front of the robot, kept steady over time.

Recognising a face is slow next to detecting it, and a single result can be
wrong. So each face is followed from frame to frame, recognised now and then,
and named only when several results agree.

No camera or OpenCV here, so it can be tested anywhere. A face is (x, y, w, h).
"""

import threading
import time
import uuid
from collections import deque

PREFIX = "In front of you:"


class Track:
    def __init__(self, box, now):
        self.box = box
        self.seen_at = now
        self.checked_at = float("-inf")
        self.name = None  # None: not decided yet. "": someone unknown.
        self.votes = deque(maxlen=5)
        self.visitor = ""  # an ID from Visitors, known or not


class Visitors:
    """Tells faces apart, strangers included, to know if someone has come back.

    Held in memory only and dropped `keep` seconds after the face was last seen.
    `similar(a, b)` says whether two face features are the same person.
    """

    SAMPLES = 8   # features per visitor, for different angles
    MOST = 50     # visitors held at once

    def __init__(self, similar, keep=30 * 60, clock=time.monotonic):
        self._similar, self._keep, self._clock = similar, keep, clock
        self._people = {}  # id -> (features, last seen)

    def see(self, feature, current="") -> str:
        """The ID for this face. `current` is what this face was a moment ago."""
        now = self._clock()
        self._people = {key: value for key, value in self._people.items()
                        if now - value[1] <= self._keep}
        keys = [current] if current in self._people else []
        keys += [key for key in self._people if key != current]
        key = next((k for k in keys
                    if any(self._similar(known, feature) for known in self._people[k][0])), None)
        if key is None:
            if len(self._people) >= self.MOST:
                del self._people[min(self._people, key=lambda k: self._people[k][1])]
            key = f"visitor-{uuid.uuid4().hex[:8]}"
            self._people[key] = (deque(maxlen=self.SAMPLES), now)
        features = self._people[key][0]
        features.append(feature)
        self._people[key] = (features, now)
        return key


class Presence:
    FORGET_AFTER = 2.0   # seconds unseen before a person has left
    RETRY = 0.3          # seconds between checks of an undecided face
    RECHECK = 3.0        # seconds between checks of a decided face
    MIN_WIDTH = 60       # pixels; smaller faces cannot be told apart

    def __init__(self):
        self._tracks = []
        self._lock = threading.Lock()

    def update(self, faces, now):
        """Take one frame's detections. Returns a track per face, in order."""
        with self._lock:
            self._tracks = [t for t in self._tracks if now - t.seen_at < self.FORGET_AFTER]
            free = list(self._tracks)
            result = []
            for box in faces:
                track = min((t for t in free if _near(t.box, box)),
                            key=lambda t: _distance(t.box, box), default=None)
                if track is None:
                    track = Track(box, now)
                    self._tracks.append(track)
                else:
                    free.remove(track)
                    track.box, track.seen_at = box, now
                result.append(track)
            return result

    def due(self, tracks, now):
        """The index of the track most in need of recognition, or None."""
        with self._lock:
            waiting = [
                (track.checked_at, -track.box[2], i)
                for i, track in enumerate(tracks)
                if track.box[2] >= self.MIN_WIDTH
                and now - track.checked_at >= (self.RETRY if track.name is None else self.RECHECK)
            ]
            if not waiting:
                return None
            index = min(waiting)[2]
            tracks[index].checked_at = now
            return index

    def record(self, track, name):
        """One recognition result. `name` is "" if the face matched nobody."""
        with self._lock:
            track.votes.append(name)
            # A name needs three agreeing results of the last five, so that a face
            # matching someone else for a moment is not named. "Unknown" needs three
            # too, so that bad frames of a known person do not make them a stranger.
            if name and track.votes.count(name) >= 3:
                track.name = name
            elif track.votes.count("") >= 3:
                track.name = ""

    def closest(self) -> set:
        """What identifies the nearest person: their ID, and name if known.
        Empty if nobody is there or they have not been made out yet."""
        with self._lock:
            track = max(self._tracks, key=lambda t: t.box[2], default=None)
            if track is None or track.name is None:
                return set()
            return {key for key in (track.visitor, track.name) if key}

    def recheck(self, name=None):
        """Decide again about everyone (or one name), after the known people changed."""
        with self._lock:
            for track in self._tracks:
                if name is None or track.name == name:
                    track.name = None
                    track.votes.clear()
                    track.checked_at = float("-inf")

    def names(self) -> list:
        """The known people in front now."""
        with self._lock:
            return sorted({t.name for t in self._tracks if t.name})

    def describe(self) -> str:
        with self._lock:
            # Nearest (widest) first, so the order only changes when people move.
            people = sorted((t for t in self._tracks if t.name is not None),
                            key=lambda t: -t.box[2])
            names = sorted({t.name for t in people if t.name})
            unknown = sum(1 for t in people if not t.name)
            nearest = people[0].name if people else ""
        parts = list(names)
        if unknown:
            parts.append("1 person you do not know" if unknown == 1
                         else f"{unknown} people you do not know")
        if not parts:
            return f"{PREFIX} nobody."
        closest = f" Closest: {nearest}." if nearest and len(parts) > 1 else ""
        return f"{PREFIX} {', '.join(parts)}.{closest}"


def _distance(a, b):
    return abs(a[0] + a[2] / 2 - b[0] - b[2] / 2) + abs(a[1] + a[3] / 2 - b[1] - b[3] / 2)


def _near(a, b):
    """Could `b` be the face that was at `a` a moment ago?"""
    return _distance(a, b) < max(a[2], b[2])
