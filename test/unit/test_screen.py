import json
import unittest
import urllib.request

from agent.screen_state import ScreenState
from agent.sleep import ASLEEP, WAKING, Sleeper
from robot.preview import Preview

from .test_sleep import Brain, WakeWord


def modes(messages):
    return [m["state"] for m in messages if m["type"] == "state"]


class ScreenStateTest(unittest.TestCase):
    def test_a_turn(self):
        screen = ScreenState()
        self.assertEqual(modes(screen.heard("hi")), ["thinking"])
        self.assertEqual(modes(screen.set_speaking(True)), ["speaking"])
        ended = screen.set_speaking(False)
        self.assertEqual([m["type"] for m in ended], ["turn_end", "state"])
        self.assertEqual(modes(ended), ["listening"])

    def test_tool(self):
        screen = ScreenState()
        self.assertEqual(screen.tool_started("1", "get_news")[0]["tool"], "get_news")
        self.assertEqual(screen.tool_ended("1", "done")[0]["result"], "done")
        self.assertEqual(screen.tool_ended("1", "done"), [])  # reported both ways

    def test_no_answer(self):
        screen = ScreenState()
        screen.heard("people talking to each other")
        self.assertEqual(modes(screen.give_up_waiting()), ["listening"])

    def test_asleep_clears_the_words(self):
        screen = ScreenState()
        screen.heard("my name is Rima")
        messages = screen.set_sleep("asleep")
        self.assertEqual(messages[0], {"type": "clear"})
        self.assertEqual(modes(messages), ["asleep"])


class TouchToWakeTest(unittest.TestCase):
    def test_wake_now(self):
        started = []
        sleeper = Sleeper(WakeWord(), None, Brain(), None, None,
                          start_task=lambda job: (job.close(), started.append(1)))
        states = []
        sleeper.on_change = states.append
        self.assertEqual(sleeper.state, ASLEEP)
        sleeper.wake_now()
        sleeper.wake_now()  # a second touch does nothing
        self.assertEqual((states, len(started)), ([WAKING], 1))


class Picture:
    shape = (480, 640, 3)

    def copy(self):
        return self


class PreviewTest(unittest.TestCase):
    def test_faces_only_when_watched(self):
        preview = Preview(0)
        self.addCleanup(preview.close)
        preview.publish(Picture(), [(1, 1, 1, 1)], 1.0)
        self.assertEqual(preview._count, 0)
        url = f"http://127.0.0.1:{preview._server.server_port}/faces"
        with urllib.request.urlopen(url, timeout=5) as stream:
            while not preview.viewers:
                pass
            preview.publish(Picture(), [(64, 48, 320, 240)], 2.0)
            line = stream.readline().decode()
        self.assertEqual(json.loads(line.removeprefix("data: ")),
                         {"faces": [[0.1, 0.1, 0.5, 0.5]], "shots": 0,
                          "wanted": 0, "countdown": 0, "hint": "", "name": ""})
