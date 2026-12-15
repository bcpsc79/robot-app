import threading
import time
import unittest

from robot.chew import Chewer
from robot.config import Config
from robot.fake import FakeBoard, fake_opener
from robot.link import BoardError, Link
from robot.service import Robot


class RobotTest(unittest.TestCase):
    def setUp(self):
        self.boards = {k: FakeBoard(k) for k in ("face", "hand", "drive")}
        config = Config(face_port="face", hand_port="hand", drive_port="drive",
                        max_drive_percent=40, max_drive_seconds=1.0)
        self.robot = Robot(config, fake_opener(self.boards))

    def test_face_skips_debug_lines_and_clamps(self):
        self.assertEqual(self.robot.face.look(500), 130)
        self.assertIn("EYE:MANUAL:130", self.boards["face"].received[0])

    def test_unknown_gesture_is_not_sent(self):
        with self.assertRaises(BoardError):
            self.robot.hand.gesture("dance")
        self.assertEqual(self.boards["hand"].received, [])

    def test_unplugged_hand_leaves_face_working(self):
        self.boards["hand"].broken = True
        with self.assertRaises(BoardError):
            self.robot.hand.gesture("peace")
        self.robot.face.look(100)

    def test_recovers_after_replug(self):
        self.boards["hand"].broken = True
        with self.assertRaises(BoardError):
            self.robot.hand.gesture("peace")
        self.boards["hand"].broken = False
        self.robot.hand.gesture("peace")
        self.assertEqual(self.boards["hand"].received, ["peace"])

    def test_drive_leaves_a_person_in_control(self):
        sent = []
        def command(line):
            sent.append(line)
            return "armed" if line == "arm" else "busy"
        self.robot.drive._command = command
        with self.assertRaises(BoardError):
            self.robot.drive.move(20, 0, 0.1)
        self.assertNotIn("stop", sent)

    def test_drive_is_limited_and_ends_with_stop(self):
        self.robot.drive.move(100, -100, 0.1)
        sent = self.boards["drive"].received
        self.assertEqual(sent[:2], ["arm", "move 40,-40"])
        self.assertEqual(sent[-1], "stop")

    def test_stop_interrupts_a_move(self):
        mover = threading.Thread(target=self.robot.drive.move, args=(20, 0, 1.0))
        start = time.monotonic()
        mover.start()
        time.sleep(0.1)
        self.robot.drive.stop()
        mover.join()
        self.assertLess(time.monotonic() - start, 0.8)

    def test_emergency_stop_is_never_cleared(self):
        self.boards["drive"].state = "estop"
        with self.assertRaises(BoardError):
            self.robot.drive.move(20, 0, 0.1)
        self.assertNotIn("reset", self.boards["drive"].received)

    def test_gesture_goes_through_face_without_hand_usb(self):
        robot = Robot(Config(face_port="face"), fake_opener(self.boards))
        robot.gesture("peace")
        self.assertIn("HAND:PEACE", self.boards["face"].received[0])

    def test_chewing_opens_and_shuts_until_told_to_stop(self):
        robot = Robot(Config(face_port="face"), fake_opener(self.boards))
        chewer = Chewer(robot, step=0.01)
        chewer.set(True)
        time.sleep(0.1)
        chewer.set(False)
        sent = list(self.boards["face"].received)
        self.assertIn("JAW:SET:0.70", sent[0])
        self.assertIn("JAW:SET:0.00", sent[-1])
        self.assertGreater(len(sent), 3)
        time.sleep(0.05)
        self.assertEqual(self.boards["face"].received, sent)

    def test_show_movements_moves_eyes_then_hand(self):
        robot = Robot(Config(face_port="face"), fake_opener(self.boards))
        robot.show_movements(wait=lambda seconds: None)
        sent = " ".join(self.boards["face"].received)
        order = ["EYE:MANUAL:130", "EYE:MANUAL:60", "EYE:MANUAL:100", "HAND:FIST", "HAND:OPEN"]
        self.assertEqual(sorted(order, key=sent.index), order)

    def test_connect_opens_the_boards_and_survives_a_missing_one(self):
        self.boards["face"].broken = True
        problems = []
        self.robot.connect(problems.append)
        self.assertIn("face board", problems[0])
        self.boards["face"].broken = False
        self.robot.connect(problems.append)
        self.assertEqual(len(problems), 1)
        self.assertIn("EYE:MANUAL:100", self.boards["face"].received[-1])

    def test_slow_reply_does_not_reopen_the_port(self):
        opened = []

        def opener(port):
            opened.append(port)
            return self.boards["hand"]  # never replies

        link = Link("face", "face", opener)
        with self.assertRaisesRegex(BoardError, "did not reply"):
            link.send("x", lambda line: line, timeout=0.05, retries=1)
        self.assertEqual(len(opened), 1)


if __name__ == "__main__":
    unittest.main()
