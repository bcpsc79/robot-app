"""What people and the robot said, one JSONL file per session in data/sessions/.

A session is one visitor's talk. When the robot wakes, it goes on with a recent
session if the person in front is the one who was in it (by face, see
robot/presence.py), however the robot went to sleep. Anyone else, or nobody in
view, starts a new one.

No Pipecat here, so the unit tests run anywhere. record.py feeds it.
"""

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from robot.presence import PREFIX

def names_in(report: str) -> set[str]:
    """The known people in a camera report."""
    if not report.startswith(PREFIX):
        return set()
    first = report[len(PREFIX):].split("\n")[0]  # notes about people follow
    people = first.split(" Closest:")[0].strip().rstrip(".")
    return {p for p in people.split(", ")
            if p and p != "nobody" and not p.endswith("you do not know")}


@dataclass(eq=False)
class Session:
    path: Path = None                          # made when the first words are written
    turns: list = field(default_factory=list)  # (who, text)
    names: set = field(default_factory=set)    # known people seen during it
    visitor: set = field(default_factory=set)  # who it is with: IDs from the camera
    ended: float = 0.0


class History:
    def __init__(self, folder: Path, keep_minutes: float = 10, keep_days: int = 30,
                 reload: int = 10, now=datetime.now, clock=time.monotonic,
                 log=lambda message: None):
        self.folder, self.reload, self.now, self.log = folder, reload, now, log
        self.keep, self.keep_days = keep_minutes * 60, keep_days
        self.clock = clock  # not `now`: the Pi's time jumps once it is online
        self._recent = []   # sessions that can still go on, oldest first
        self._session = Session()
        self._who, self._pieces = None, []

    def start(self, visitor: set = frozenset()) -> list[dict]:
        """On waking. `visitor` identifies who is in front. Returns the earlier
        talk to give the model, if this person has one."""
        self._recent = [s for s in self._recent if self.clock() - s.ended <= self.keep]
        found = next((s for s in reversed(self._recent) if s.visitor & visitor), None)
        if found is None:
            self._delete_old()
        self._session = found or Session()
        self._session.visitor |= visitor
        self._who, self._pieces = None, []
        return [{"role": "user" if who == "visitor" else "assistant", "content": text}
                for who, text in self._session.turns[-self.reload:]]

    def saw(self, visitor: set) -> None:
        """Who is in front while awake. A session with nobody yet becomes theirs;
        a new name or ID for the same person is added. Others are ignored."""
        mine = self._session.visitor
        if visitor and (not mine or mine & visitor):
            mine |= visitor

    def say(self, who: str, piece: str) -> None:
        """Words from "visitor" or "robot". A line is written when the other speaks."""
        if who != self._who:
            self.flush()
            self._who = who
        self._pieces.append(piece)

    def person(self, names: set[str]) -> None:
        session = self._session
        if names - session.names:
            session.names |= names
            if session.path:
                self._write(people=sorted(session.names))

    def flush(self) -> None:
        text = " ".join("".join(self._pieces).split())
        self._pieces = []
        if not text:
            return
        session = self._session
        session.turns.append((self._who, text))
        if not session.path:
            session.path = self.folder / f"{self.now():%Y-%m-%d_%H-%M-%S}.jsonl"
            if session.names:
                self._write(people=sorted(session.names))
        self._write(who=self._who, text=text)

    def end(self, why: str) -> None:
        """On going to sleep: "silence", "asked", "chatter" or "offline"."""
        self.flush()
        session = self._session
        if not session.path:
            return  # nothing was said
        self._write(sleep=why)
        session.ended = self.clock()
        self._recent = [s for s in self._recent if s is not session] + [session]

    def _write(self, **line) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with self._session.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps({"time": f"{self.now():%H:%M:%S}", **line},
                                      ensure_ascii=False) + "\n")
        except OSError as error:  # a full card must not stop the talking
            self.log(f"history not saved: {error}")

    def _delete_old(self) -> None:
        oldest = f"{self.now() - timedelta(days=self.keep_days):%Y-%m-%d}"
        for path in self.folder.glob("*.jsonl"):
            if path.name[:10] < oldest:  # the name starts with the date
                path.unlink(missing_ok=True)
