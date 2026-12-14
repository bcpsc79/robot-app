import sys
import threading
import unittest

try:
    from deploy.supervise import ScreenApp
except ImportError:  # the supervisor is for the Pi; Windows has no fcntl
    ScreenApp = None


@unittest.skipUnless(ScreenApp, "Linux only")
class ScreenAppTest(unittest.TestCase):
    def open(self, code):
        self.closed = threading.Event()
        app = ScreenApp(self.closed.set, [sys.executable, "-c", f"raise SystemExit({code})"],
                        retry_seconds=0.05)
        app.open()
        self.addCleanup(app.close)

    def test_closing_the_window_stops_the_robot(self):
        self.open(0)
        self.assertTrue(self.closed.wait(10))

    def test_a_crash_does_not(self):
        self.open(1)
        self.assertFalse(self.closed.wait(1))


if __name__ == "__main__":
    unittest.main()
