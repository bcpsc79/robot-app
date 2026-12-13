"""Remembering people, with a stand-in for the camera and the face model."""

import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from robot import remember
from robot.config import Config
from robot.faces import photos
from robot.vision import FaceTracker


def face(width, score=0.99):
    return [0, 0, width, width] + [0] * 10 + [score]


class FakeBank:
    """A "feature" is just the letter identifying the person."""

    def __init__(self):
        self.known = {}

    def add(self, name, feature):
        self.known[feature] = name

    def rename(self, old, new):
        self.known = {f: new if n == old else n for f, n in self.known.items()}

    def remove(self, name):
        self.known = {f: n for f, n in self.known.items() if n != name}

    def match(self, feature):
        return self.known.get(feature, "")

    def similar(self, a, b):
        return a == b

    def feature(self, frame, found):
        return frame


class RememberTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "faces"  # does not exist yet
        self.bank = FakeBank()
        self.tracker = FaceTracker(robot=None)
        self.tracker._recogniser = mock.Mock(bank=self.bank)
        self.tracker._crop = lambda frame, found: b"jpg"
        patch = mock.patch.object(FaceTracker, "running", True)
        patch.start()
        self.addCleanup(patch.stop)

    def remember(self, name, person="a", found=None, role="", limit=2.0):
        found = [face(200)] if found is None else found
        done = threading.Event()

        def camera():
            while not done.is_set():
                wanted = self.tracker._wanted
                if wanted is not None and not wanted.full():
                    wanted.put((person, found))
                time.sleep(0.005)

        thread = threading.Thread(target=camera)
        thread.start()
        try:
            return self.tracker.remember(name, role, self.folder, seconds=0.1, limit=limit)
        finally:
            done.set()
            thread.join()

    def refused(self, reason, *args, **kwargs):
        with self.assertRaisesRegex(remember.Refused, reason):
            self.remember(*args, **kwargs)

    def test_saves_from_an_empty_start(self):
        self.assertEqual(self.remember("  রহিম  উদ্দিন ", role="a\nvisitor"),
                         "Remembered রহিম উদ্দিন")
        self.assertEqual(len(photos(self.folder)), remember.SAMPLES)
        info = self.folder / "রহিম উদ্দিন" / "info.txt"
        self.assertEqual(info.read_text(encoding="utf-8"), "a visitor\n")
        self.assertEqual(self.bank.match("a"), "রহিম উদ্দিন")

    def test_never_overwrites_or_renames(self):
        self.remember("Rahim", role="first")
        self.assertIn("Already", self.remember("rahim", role="second"))
        self.assertEqual((self.folder / "Rahim" / "info.txt").read_text(), "first\n")
        self.refused("already know this face as Rahim", "Karim")
        self.refused("does not match", "RAHIM", person="b")

    def test_a_team_folder_without_a_usable_face_is_not_taken(self):
        (self.folder / "Teacher").mkdir(parents=True)
        self.refused("does not match", "Teacher")
        self.assertEqual(list((self.folder / "Teacher").iterdir()), [])

    def test_needs_one_clear_near_face(self):
        for found, reason in (([], "cannot see"),
                              ([face(80)], "too far"),
                              ([face(200), face(150)], "more than one"),
                              ([face(200, 0.75)], "not clear")):
            self.refused(reason, "Rahim", found=found, limit=0.1)
        self.assertFalse(self.folder.exists())
        self.remember("Rahim", found=[face(80), face(200)])  # someone far behind

    def test_names_are_safe_folder_names(self):
        for bad in ("../x", "a/b", "a\\b", "..", "", "123", "x" * 61, "a\nb]"):
            with self.assertRaises(remember.Refused, msg=bad):
                remember.clean_name(bad)
        self.assertEqual(remember.clean_name("Md. O'Neil-Khan"), "Md. O'Neil-Khan")

    def test_forget_only_those_added_by_voice(self):
        (self.folder / "Teacher").mkdir(parents=True)
        self.remember("Rahim", role="visitor")
        with self.assertRaisesRegex(remember.Refused, "added by the team"):
            self.tracker.forget("Teacher", self.folder)
        self.assertEqual(self.tracker.forget("rahim", self.folder), "Forgot Rahim")
        self.assertFalse((self.folder / "Rahim").exists())
        self.assertEqual(self.bank.match("a"), "")

    def test_forget_keeps_files_the_team_added(self):
        self.remember("Rahim")
        (self.folder / "Rahim" / "team.jpg").write_bytes(b"x")
        with mock.patch("robot.vision.log"):
            self.tracker.forget("Rahim", self.folder)
        self.assertEqual([p.name for _, p in photos(self.folder)], ["team.jpg"])

    def test_rename_those_added_by_voice(self):
        self.remember("Rima")
        self.assertEqual(self.tracker.rename("rima", "Reema", "a guest", self.folder),
                         "Renamed Rima to Reema")
        self.assertEqual(self.bank.match("a"), "Reema")
        self.assertEqual([name for name, _ in photos(self.folder)][0], "Reema")
        self.assertEqual((self.folder / "Reema" / "info.txt").read_text().strip(), "a guest")
        self.tracker.forget("Reema", self.folder)  # its details go too
        self.assertFalse((self.folder / "Reema").exists())

    def test_rename_never_takes_another_name_or_a_team_person(self):
        self.remember("Rima")
        (self.folder / "Masud").mkdir()
        with self.assertRaisesRegex(remember.Refused, "already have"):
            self.tracker.rename("Rima", "masud", folder=self.folder)
        with self.assertRaisesRegex(remember.Refused, "by the team"):
            self.tracker.rename("Masud", "Someone", folder=self.folder)

    def test_off_by_default(self):
        self.assertFalse(Config().allow_remember)


if __name__ == "__main__":
    unittest.main()
