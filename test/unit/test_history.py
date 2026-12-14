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
        self.history = History(self.folder, now=lambda: self.time,
                               clock=lambda: self.time.timestamp())

    def talk(self, visitor=frozenset()):
        earlier = self.history.start(visitor)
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

    def test_the_same_person_goes_on_however_it_slept(self):
        for why in ("asked", "silence", "chatter", "offline"):
            self.talk({"visitor-a"})
            self.history.end(why)
            self.wait(minutes=4)
            self.assertEqual(self.history.start({"visitor-a"})[-2:], [
                {"role": "user", "content": "What is two plus three?"},
                {"role": "assistant", "content": "Five."}], why)
        self.assertEqual(len(list(self.folder.glob("*.jsonl"))), 1)

    def test_others_strangers_and_nobody_get_a_new_session(self):
        for other in ({"visitor-b"}, {"visitor-c", "Nadia"}, set()):
            self.talk({"visitor-a", "Rima"})
            self.history.end("asked")
            self.assertEqual(self.history.start(other), [], other)

    def test_after_a_long_time_it_is_new(self):
        self.talk({"Rima"})
        self.history.end("asked")
        self.wait(minutes=11)
        self.assertEqual(self.history.start({"Rima"}), [])

    def test_someone_in_between_does_not_lose_the_first_persons_talk(self):
        self.talk({"visitor-a"})
        self.history.end("asked")
        self.history.start()  # a false wake with nobody there
        self.history.end("silence")
        self.talk({"visitor-b"})
        self.history.end("asked")
        self.assertEqual(len(self.history.start({"visitor-a"})), 2)

    def test_a_wake_that_never_connected_loses_nothing(self):
        self.talk({"Rima"})
        self.history.end("asked")
        self.history.start({"Rima"})
        self.assertEqual(len(self.history.start({"Rima"})), 2)

    def test_the_session_is_theirs_who_is_first_seen(self):
        self.talk()
        self.history.saw({"visitor-a"})
        self.history.saw({"visitor-b"})  # walks past
        self.history.saw({"visitor-a", "Rima"})  # recognised now
        self.history.end("asked")
        self.assertEqual(self.history.start({"visitor-b"}), [])
        self.assertTrue(self.history.start({"Rima"}))

    def test_only_the_last_turns_are_reloaded(self):
        self.history.start({"Rima"})
        for i in range(30):
            self.history.say("visitor" if i % 2 else "robot", str(i))
        self.history.end("chatter")
        self.assertEqual([m["content"] for m in self.history.start({"Rima"})],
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
