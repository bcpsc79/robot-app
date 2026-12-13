"""What people and the robot said, one JSONL file per session in data/sessions/.

A session is one visitor's talk. It goes on after a sleep the visitor did not
choose (the model heard them chatting with others, or the connection broke) if
they are back soon; otherwise the next wake starts a new one.

No Pipecat here, so the unit tests run anywhere. record.py feeds it.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

from robot.presence import PREFIX

KEEP = ("chatter", "offline")  # sleeps after which the session may go on


def names_in(report: str) -> set[str]:
    """The known people in a camera report."""
    if not report.startswith(PREFIX):
        return set()
    first = report[len(PREFIX):].split("\n")[0]  # notes about people follow
    people = first.split(" Closest:")[0].strip().rstrip(".")
    return {p for p in people.split(", ")
            if p and p != "nobody" and not p.endswith("you do not know")}


class History:
    def __init__(self, folder: Path, keep_minutes: float = 5, keep_days: int = 30,
                 reload: int = 10, now=datetime.now, log=lambda message: None):
        self.folder, self.reload, self.now, self.log = folder, reload, now, log
        self.keep = timedelta(minutes=keep_minutes)
        self.keep_days = keep_days
        self._kept_at = None  # when the session was put aside, if it may go on
        self._new()

    def _new(self) -> None:
        self.path = None       # made when the first words are written
        self._turns = []       # (who, text)
        self._names = set()    # known people seen during it
        self._who, self._pieces = None, []

    def start(self, names: set[str] = frozenset()) -> list[dict]:
        """On waking. Returns the earlier talk to give the model, if any."""
        other_person = names and self._names and not names & self._names
        if not (self._kept_at and self.now() - self._kept_at <= self.keep) or other_person:
            self._new()
            self._delete_old()
        self.person(names)
        return [{"role": "user" if who == "visitor" else "assistant", "content": text}
                for who, text in self._turns[-self.reload:]]

    def say(self, who: str, piece: str) -> None:
        """Words from "visitor" or "robot". A line is written when the other speaks."""
        if who != self._who:
            self.flush()
            self._who = who
        self._pieces.append(piece)

    def person(self, names: set[str]) -> None:
        if names - self._names:
            self._names |= names
            if self.path:
                self._write(people=sorted(self._names))

    def flush(self) -> None:
        text = " ".join("".join(self._pieces).split())
        self._pieces = []
        if not text:
            return
        self._turns.append((self._who, text))
        if not self.path:
            self.path = self.folder / f"{self.now():%Y-%m-%d_%H-%M-%S}.jsonl"
            if self._names:
                self._write(people=sorted(self._names))
        self._write(who=self._who, text=text)

    def end(self, why: str) -> None:
        """On going to sleep: "silence", "asked", "chatter" or "offline"."""
        self.flush()
        if self.path:
            self._write(sleep=why)
        self._kept_at = self.now() if why in KEEP else None

    def _write(self, **line) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps({"time": f"{self.now():%H:%M:%S}", **line},
                                      ensure_ascii=False) + "\n")
        except OSError as error:  # a full card must not stop the talking
            self.log(f"history not saved: {error}")

    def _delete_old(self) -> None:
        oldest = f"{self.now() - timedelta(days=self.keep_days):%Y-%m-%d}"
        for path in self.folder.glob("*.jsonl"):
            if path.name[:10] < oldest:  # the name starts with the date
                path.unlink(missing_ok=True)
