"""Chew while the robot's voice plays: the jaw snaps open and shut until told to stop.

Not the face sketch's JAW:TALK or JAW:CHEW, which also move the hand and slow the eyes.
"""

import threading
import time

from .link import BoardError

OPEN, SHUT = 0.7, 0.0  # as test/hardware/show.py chatters
STEP_SECONDS = 0.15
LONGEST_SECONDS = 120.0  # stop by itself if the end of speech is never told


class Chewer:
    def __init__(self, robot, step: float = STEP_SECONDS, longest: float = LONGEST_SECONDS):
        self._robot, self._step, self._longest = robot, step, longest
        self._lock = threading.Lock()
        self._stop, self._thread = threading.Event(), None
        self._held_until = 0.0

    def set(self, speaking: bool) -> None:
        with self._lock:
            if self._thread:  # end the last one first, so it cannot move after us
                self._stop.set()
                self._thread.join()
                self._thread = None
            if speaking:
                self._stop = threading.Event()
                self._thread = threading.Thread(target=self._run, args=(self._stop,), daemon=True)
                self._thread.start()

    def hold(self, seconds: float) -> None:
        """Leave the jaw alone, such as when someone asked for a position."""
        self._held_until = time.monotonic() + seconds

    def _run(self, stop: threading.Event) -> None:
        end = time.monotonic() + self._longest
        openness, moved = OPEN, False
        try:
            while not stop.is_set() and time.monotonic() < end:
                if time.monotonic() >= self._held_until:
                    self._robot.face.jaw(openness, wait=False)
                    openness, moved = SHUT if openness == OPEN else OPEN, True
                stop.wait(self._step)
            if moved and time.monotonic() >= self._held_until:
                self._robot.face.jaw(SHUT)  # confirmed: the mouth must not stay open
        except BoardError:
            pass  # no jaw is no reason to stop talking
