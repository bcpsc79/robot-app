import unittest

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

    def test_commands_are_steady_and_return_to_centre(self):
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
        follower.update([], 640, 7.0)
        self.assertEqual(sent[-1], 100)


if __name__ == "__main__":
    unittest.main()
