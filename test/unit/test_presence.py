import tempfile
import unittest
from pathlib import Path

from agent.camera import Changes, Steady
from robot.faces import with_info
from robot.presence import Presence, Visitors


def face(x, width=100):
    return (x, 100, width, width)


class PresenceTest(unittest.TestCase):
    def see(self, presence, faces, names, now):
        for track, name in zip(presence.update(faces, now), names):
            presence.record(track, name)

    def test_a_name_needs_two_agreeing_results(self):
        p = Presence()
        self.see(p, [face(100)], ["Ruhan"], 0)
        self.assertEqual(p.describe(), "In front of you: nobody.")
        self.see(p, [face(110)], ["Ruhan"], 0.5)
        self.assertEqual(p.describe(), "In front of you: Ruhan.")

    def test_one_bad_result_does_not_change_the_name(self):
        p = Presence()
        for i, name in enumerate(["Ruhan", "Ruhan", "", "Other", ""]):
            self.see(p, [face(100)], [name], i * 0.5)
        self.assertEqual(p.describe(), "In front of you: Ruhan.")

    def test_strangers_are_counted_and_the_closest_named(self):
        p = Presence()
        for i in range(3):
            self.see(p, [face(0, 150), face(400)], ["Ruhan", ""], i * 0.5)
        self.assertEqual(p.describe(), "In front of you: Ruhan, 1 person you do not know. "
                                       "Closest: Ruhan.")

    def test_people_leave_after_a_while(self):
        p = Presence()
        for i in range(2):
            self.see(p, [face(100)], ["Ruhan"], i * 0.5)
        p.update([], 1.0)  # briefly lost
        self.assertIn("Ruhan", p.describe())
        p.update([], 3.0)
        self.assertEqual(p.describe(), "In front of you: nobody.")

    def test_checks_are_rare_and_skip_small_faces(self):
        p = Presence()
        tracks = p.update([face(0, 40), face(300)], 0)
        self.assertEqual(p.due(tracks, 0), 1)
        self.assertIsNone(p.due(tracks, 0.1))
        for _ in range(2):
            p.record(tracks[1], "Ruhan")
        self.assertIsNone(p.due(tracks, 1.0))
        self.assertEqual(p.due(tracks, 3.0), 1)


class InfoTest(unittest.TestCase):
    def test_text_files_are_added_for_those_present(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "Ruhan").mkdir()
            (folder / "Ruhan" / "info.txt").write_text("Class 10.\nBuilds robots. রোবট",
                                                       encoding="utf-8-sig")
            (folder / "Other").mkdir()
            self.assertEqual(with_info("seen", ["Other", "Ruhan"], folder),
                             "seen\nAbout Ruhan: Class 10. Builds robots. রোবট")


class ChangesTest(unittest.TestCase):
    def test_a_lost_camera_withdraws_the_names(self):
        c = Changes()
        c.note("In front of you: Ruhan.")
        self.assertEqual(c.note("The camera is off."), "[Camera] The camera is off.")
        self.assertIsNone(c.note("The camera is off."))

    def test_only_changes_are_news(self):
        c = Changes()
        self.assertIsNone(c.note("In front of you: nobody."))
        self.assertIsNone(c.note("The camera is off."))
        self.assertEqual(c.note("In front of you: Ruhan."), "[Camera] In front of you: Ruhan.")
        self.assertIsNone(c.note("In front of you: Ruhan."))
        self.assertIsNotNone(c.note("In front of you: nobody."))

    def test_greets_arrivals_but_not_a_flicker(self):
        now = [0.0]
        c = Changes(clock=lambda: now[0])

        def arrived(report):
            c.note(f"In front of you: {report}.")
            return c.arrived

        self.assertTrue(arrived("Ruhan"))
        self.assertFalse(arrived("Ruhan, 1 person you do not know"))
        self.assertFalse(arrived("nobody"))
        now[0] = 5
        self.assertFalse(arrived("Ruhan"))  # only looked away
        arrived("nobody")
        now[0] = 30
        self.assertTrue(arrived("1 person you do not know"))


class VisitorsTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        # A "feature" is a number here; near ones are the same face
        self.visitors = Visitors(lambda a, b: abs(a - b) < 2, keep=60, clock=lambda: self.now)

    def test_a_stranger_who_comes_back_keeps_their_id(self):
        first = self.visitors.see(10)
        other = self.visitors.see(50)
        self.assertNotEqual(first, other)
        self.now = 30
        self.assertEqual(self.visitors.see(11), first)
        self.assertEqual(self.visitors.see(12.5, current=first), first)

    def test_someone_else_in_the_same_spot_gets_their_own(self):
        first = self.visitors.see(10)
        self.assertNotEqual(self.visitors.see(50, current=first), first)

    def test_faces_are_forgotten(self):
        first = self.visitors.see(10)
        self.now = 61
        self.assertNotEqual(self.visitors.see(10), first)

    def test_the_closest_person_is_the_one_identified(self):
        p = Presence()
        for i in range(3):
            near, far = p.update([face(0, 150), face(400)], i * 0.5)
            near.visitor, far.visitor = "visitor-near", "visitor-far"
            p.record(near, "")
            p.record(far, "Ruhan")
        self.assertEqual(p.closest(), {"visitor-near"})


class SteadyTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.steady = Steady(clock=lambda: self.now)

    def at(self, seconds, people):
        self.now = seconds
        return self.steady.pass_on(f"In front of you: {people}.")

    def test_someone_must_stay_before_being_told(self):
        self.assertIsNone(self.at(0, "Ruhan"))
        self.assertIsNone(self.at(2, "Ruhan"))
        self.assertIsNotNone(self.at(3, "Ruhan"))
        self.assertIsNone(self.at(4, "nobody"))  # lost for a moment
        self.assertIsNone(self.at(5, "Ruhan"))

    def test_a_changing_headcount_is_told_rarely(self):
        self.at(0, "1 person you do not know")
        self.assertIsNotNone(self.at(3, "1 person you do not know"))
        told = [self.at(t, f"{2 + t % 2} people you do not know") for t in range(4, 18)]
        self.assertEqual(told, [None] * 14)
        self.assertIsNotNone(self.at(18, "2 people you do not know"))

    def test_a_lost_camera_is_told_at_once(self):
        self.assertEqual(self.steady.pass_on("The camera is off."), "The camera is off.")


if __name__ == "__main__":
    unittest.main()
