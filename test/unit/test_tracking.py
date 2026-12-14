import time
import unittest
from unittest import mock

from robot.vision import FaceTracker
from robot.tracking import Follower, choose, eye_angle


def face(centre, size=80):
    return (centre - size // 2, 200, size, size)


class TrackingTest(unittest.TestCase):
    def test_angles_cover_the_eye_range(self):
        self.assertEqual(eye_angle(face(0), 640), 130)     # image left, robot's left
        self.assertEqual(eye_angle(face(320), 640), 100)
        self.assertEqual(eye_angle(face(640), 640), 60)
        self.assertEqual(eye_angle(face(0), 640, invert=True), 60)

    def test_gain_reaches_the_ends_sooner(self):
        self.assertEqual(eye_angle(face(480), 640, gain=2.0), 60)

    def test_off_centre_camera(self):
        self.assertEqual(eye_angle(face(166), 640, center=0.26), 100)

    def test_main_person_is_the_nearest(self):
        near, far = face(150, 160), face(320, 60)
        self.assertEqual(choose([far, near], 640), near)

    def test_stays_with_the_same_person(self):
        a, b = face(200, 100), face(440, 105)
        self.assertEqual(choose([a, b], 640, previous=a), a)

    def test_commands_are_steady_and_hold_when_lost(self):
        sent = []
        follower = Follower(sent.append)
        for i in range(20):
            follower.update([face(0)], 640, i * 0.2)
        self.assertEqual(sent[0], 121)
        self.assertGreaterEqual(sent[-1], 127)
        self.assertLess(len(sent), 8)  # no chatter once it has arrived
        count = len(sent)
        follower.update([], 640, 4.5)  # briefly lost: hold still
        self.assertEqual(len(sent), count)
        follower.update([], 640, 7.0)  # gone: stay at the same angle
        self.assertEqual(len(sent), count)
        follower.sent = None  # a command moved the eyes: go back to where they were
        follower.update([], 640, 8.0)
        self.assertAlmostEqual(sent[-1], sent[-2], delta=1)


class PauseTest(unittest.TestCase):
    def test_eyes_follow_again_after_a_command(self):
        tracker, follower = FaceTracker(None), mock.Mock()
        tracker.pause(5)
        now = time.monotonic()
        tracker._steer(follower, [], 640, now)
        follower.update.assert_not_called()
        tracker._steer(follower, [], 640, now + 6)
        follower.update.assert_called_once()

    def test_stopped_stays_stopped_and_a_dead_camera_is_not_an_empty_room(self):
        tracker, follower = FaceTracker(None), mock.Mock()
        tracker.follow(False)
        tracker._steer(follower, [], 640, time.monotonic())
        follower.update.assert_not_called()
        self.assertEqual(tracker.describe(), "The camera is off.")


if __name__ == "__main__":
    unittest.main()
