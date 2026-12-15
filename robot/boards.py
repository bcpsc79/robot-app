"""The protocol of each board, matching the sketches in firmware/."""

import json
import threading
import time

from .link import BoardError, Link

GESTURES = (
    "open", "fist", "thumbsup", "thumbsdown", "peace", "ok", "point", "pinch",
    "pinkyup", "pinkyringup", "iloveyou", "swag", "gimme",
    "number1", "number2", "number3", "number4", "number5",
    "handshake",
)
EYE_RIGHT, EYE_CENTER, EYE_LEFT = 60, 100, 130


class Face:
    """JSON commands, JSON replies, mixed with debug lines."""

    def __init__(self, link: Link):
        self.link = link

    def command(self, command: str) -> None:
        def reply(line):
            try:
                data = json.loads(line)
            except ValueError:
                return None
            if not isinstance(data, dict) or "status" not in data:
                return None
            return data["status"]

        # The sketch can block for seconds while it checks on the hand.
        status = self.link.send(json.dumps({"command": command}), reply, timeout=4.0, retries=1)
        if status != "ok":
            raise BoardError(f"face board rejected {command}")

    def look(self, angle: int, wait: bool = True) -> int:
        """`wait=False` is for tracking: a newer angle soon replaces a lost one."""
        angle = max(EYE_RIGHT, min(EYE_LEFT, int(angle)))
        command = f"EYE:MANUAL:{angle}"
        if wait:
            self.command(command)
        else:
            self.link.send(json.dumps({"command": command}))
        return angle

    def look_around(self) -> None:
        self.command("EYE:CIRCUMSTANCES")

    def gesture(self, name: str) -> None:
        """Relay to the hand over the face board's WiFi."""
        if name not in GESTURES:
            raise BoardError(f"unknown gesture {name!r}")
        self.command(f"HAND:{name.upper()}")

    def jaw(self, openness: float, wait: bool = True) -> None:
        """`wait=False` is for chewing: the next position soon replaces a lost one."""
        command = f"JAW:SET:{max(0.0, min(1.0, openness)):.2f}"
        if wait:
            self.command(command)
        else:
            self.link.send(json.dumps({"command": command}))


class Hand:
    """Plain text. The current sketch never replies, so sends are unconfirmed."""

    def __init__(self, link: Link):
        self.link = link

    def gesture(self, name: str) -> None:
        if name not in GESTURES:
            raise BoardError(f"unknown gesture {name!r}")
        self.link.send(name, retries=1)


class Drive:
    """Text commands. The board stops by itself if we stop sending."""

    STATES = ("estop", "disarmed", "armed", "danger", "busy")
    RESEND_SECONDS = 0.3  # one "move" lasts 1 s on the board

    def __init__(self, link: Link, max_percent: int, max_seconds: float):
        self.link = link
        self.max_percent = max_percent
        self.max_seconds = max_seconds
        self._cancel = threading.Event()
        self._busy = threading.Lock()

    def _command(self, line: str) -> str:
        return self.link.send(line, lambda text: text if text in self.STATES else None)

    def move(self, speed: int, steer: int, seconds: float) -> None:
        limit = self.max_percent
        speed = max(-limit, min(limit, int(speed)))
        steer = max(-limit, min(limit, int(steer)))
        seconds = max(0.0, min(self.max_seconds, float(seconds)))
        if not self._busy.acquire(blocking=False):
            raise BoardError("already moving; stop first")
        try:
            self._cancel.clear()
            state = self._command("arm")
            if state != "armed":
                raise BoardError(f"drive is {state}; a person must clear it")
            end = time.monotonic() + seconds
            state = "armed"
            try:
                while time.monotonic() < end and not self._cancel.is_set():
                    state = self._command(f"move {speed},{steer}")
                    if state != "armed":
                        raise BoardError(f"drive became {state}")
                    self._cancel.wait(min(self.RESEND_SECONDS, max(0.0, end - time.monotonic())))
            finally:
                if state != "busy":  # a person took over; "stop" would disarm them
                    self._command("stop")
        finally:
            self._busy.release()

    def stop(self) -> None:
        self._cancel.set()
        self._command("stop")
