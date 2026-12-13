import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from agent.history import History, names_in


class Sessions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.time = datetime(2026, 12, 14, 10, 0, 0)
        self.history = History(self.folder, now=lambda: self.time)

    def talk(self, names=frozenset()):
        earlier = self.history.start(names)
        self.history.say("visitor", "What is two ")
        self.history.say("visitor", "plus three? ")
        self.history.say("robot", "Five.")
        return earlier

    def wait(self, **time):
        self.time += timedelta(**time)

    def lines(self):
        return [json.loads(line) for path in sorted(self.folder.glob("*.jsonl"))
                for line in path.read_text(encoding="utf-8").splitlines()]

    def test_one_line_per_turn(self):
        self.talk()
        self.history.end("silence")
        self.assertEqual(
            [(line.get("who"), line.get("text"), line.get("sleep")) for line in self.lines()],
            [("visitor", "What is two plus three?", None), ("robot", "Five.", None),
             (None, None, "silence")])

    def test_goes_on_after_chatter_or_a_lost_connection(self):
        for why in ("chatter", "offline"):
            self.talk()
            self.history.end(why)
            self.wait(minutes=4)
            self.assertEqual(self.history.start()[-2:], [
                {"role": "user", "content": "What is two plus three?"},
                {"role": "assistant", "content": "Five."}])
        self.assertEqual(len(list(self.folder.glob("*.jsonl"))), 1)

    def test_new_session_after_silence_goodbye_or_a_long_time(self):
        for why, minutes in (("silence", 0), ("asked", 0), ("chatter", 6)):
            self.talk()
            self.history.end(why)
            self.wait(minutes=minutes, seconds=1)
            self.assertEqual(self.history.start(), [], why)
        self.assertEqual(len(list(self.folder.glob("*.jsonl"))), 3)

    def test_a_different_person_gets_a_new_session(self):
        self.talk({"Rima"})
        self.history.end("chatter")
        self.assertTrue(self.history.start({"Rima", "Karim"}))
        self.history.end("chatter")
        self.assertEqual(self.history.start({"Nadia"}), [])

    def test_only_the_last_turns_are_reloaded(self):
        self.history.start()
        for i in range(30):
            self.history.say("visitor" if i % 2 else "robot", str(i))
        self.history.end("chatter")
        self.assertEqual([m["content"] for m in self.history.start()],
                         [str(i) for i in range(20, 30)])

    def test_old_files_are_deleted(self):
        self.talk()
        self.history.end("silence")
        self.wait(days=31)
        self.history.start()
        self.assertEqual(self.lines(), [])

    def test_names_in_a_camera_report(self):
        self.assertEqual(
            names_in("In front of you: Md. Karim, Rima, 2 people you do not know. "
                     "Closest: Rima."), {"Md. Karim", "Rima"})
        self.assertEqual(names_in("In front of you: nobody."), set())
        self.assertEqual(names_in("camera off"), set())


class NotesTest(unittest.TestCase):
    def test_only_names_are_read_from_a_note(self):
        note = "In front of you: Rima.\nAbout Rima: Class 9. Paints.\nThey have just arrived."
        self.assertEqual(names_in(note), {"Rima"})


if __name__ == "__main__":
    unittest.main()
