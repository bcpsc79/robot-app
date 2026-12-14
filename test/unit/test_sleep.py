import asyncio
import unittest

from agent.sleep import ASLEEP, AWAKE, WAKING, Sleeper

SECOND = 32000  # bytes of 16 kHz 16 bit audio


class Frame:
    def __init__(self, kind: str = "quiet", seconds: float = 0.1):
        self.kind = kind
        self.audio = bytes(int(seconds * SECOND))


class WakeWord:
    def __init__(self):
        self.say = False
        self.resets = 0

    def heard(self, audio):
        said, self.say = self.say, False
        return said

    def reset(self):
        self.resets += 1


class Brain:
    """Stands in for the model's session."""

    def __init__(self):
        self.works = True
        self.lost = False
        self.open = False
        self.wakes = 0

    async def wake(self):
        self.wakes += 1
        self.open, self.lost = self.works, False
        return self.works

    async def sleep(self):
        self.open = False


class SleepAndWake(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = 0.0
        self.sent, self.greetings = [], 0
        self.word, self.brain = WakeWord(), Brain()

        async def talking(audio):
            return self.kind == "speech"

        async def send(frame):
            self.assertTrue(self.brain.open, "audio sent without a session")
            self.sent.append(frame)

        async def greet():
            self.greetings += 1
            return 0.5

        self.robot = Sleeper(self.word, talking, self.brain, send, greet, timeout=25,
                             clock=lambda: self.now, start_task=asyncio.create_task)

    async def hear(self, kind="quiet", seconds=0.1):
        """Play `seconds` of audio, 0.1 s at a time."""
        frames = []
        for _ in range(round(seconds * 10)):
            self.now += 0.1
            self.kind = kind
            frames.append(Frame(kind))
            await self.robot.audio(frames[-1])
            await asyncio.sleep(0)  # let the connection task run
        return frames

    async def wake(self):
        self.word.say = True
        await self.hear(seconds=1.0)
        self.assertEqual(self.robot.state, AWAKE)

    async def test_talk_it_does_not_answer_cannot_keep_it_awake(self):
        await self.wake()
        await self.hear("speech", 40)
        self.assertEqual(self.robot.state, AWAKE)
        self.robot.bot_speaking = True  # a reply starts the count again
        await self.hear(seconds=1)
        self.robot.bot_speaking = False
        await self.hear("speech", 40)
        self.assertEqual(self.robot.state, AWAKE)
        await self.hear("speech", 10)
        self.assertEqual((self.robot.state, self.brain.open), (ASLEEP, False))

    async def test_nothing_is_sent_while_asleep(self):
        await self.hear("speech", 60)
        self.assertEqual((self.robot.state, self.sent, self.brain.wakes), (ASLEEP, [], 0))

    async def test_wake_word_alone_is_answered_with_yes(self):
        await self.wake()
        self.assertEqual((self.greetings, self.sent), (1, []))
        await self.hear("speech", 1)
        self.assertTrue(self.sent)

    async def test_words_right_after_the_wake_word_are_all_sent(self):
        before = await self.hear("speech", 5)
        self.word.say = True
        wake_word = await self.hear("speech")
        after = await self.hear("speech", 1.5)
        self.assertEqual(self.greetings, 0)
        # the last 2 s before it, then everything since, in order
        self.assertEqual(self.sent, before[-19:] + wake_word + after)

    async def test_sleeps_after_25_seconds_of_silence(self):
        await self.wake()
        await self.hear(seconds=23)
        self.assertEqual(self.robot.state, AWAKE)
        await self.hear(seconds=3)
        self.assertEqual((self.robot.state, self.brain.open), (ASLEEP, False))
        count = len(self.sent)
        await self.hear("speech", 5)
        self.assertEqual(len(self.sent), count)

    async def test_speech_keeps_it_awake(self):
        await self.wake()
        for _ in range(2):  # past the silence limit, short of the no-reply one
            await self.hear(seconds=20)
            await self.hear("speech", 1)
        self.assertEqual(self.robot.state, AWAKE)

    async def test_does_not_sleep_while_speaking_or_running_a_tool(self):
        await self.wake()
        self.robot.bot_speaking = True
        await self.hear(seconds=40)
        self.robot.bot_speaking = False
        self.robot.tools.add("1")
        await self.hear(seconds=40)
        self.assertEqual(self.robot.state, AWAKE)
        self.robot.tools.discard("1")
        await self.hear(seconds=26)
        self.assertEqual(self.robot.state, ASLEEP)

    async def test_go_to_sleep_waits_for_the_goodbye(self):
        await self.wake()
        self.robot.request_sleep()
        self.robot.bot_speaking = True
        await self.hear(seconds=5)
        self.assertEqual(self.robot.state, AWAKE)
        self.robot.bot_speaking = False
        await self.hear("speech", 3)  # noise does not cancel it
        self.assertEqual(self.robot.state, ASLEEP)

    async def test_says_why_it_slept(self):
        why = []
        self.robot.on_sleep = why.append
        for reason in ("silence", "asked", "chatter", "offline"):
            await self.wake()
            if reason == "offline":
                self.brain.lost = True
            elif reason != "silence":
                self.robot.request_sleep(reason)
            await self.hear(seconds=26)
        self.brain.works = False  # never got awake: nothing to report
        self.word.say = True
        await self.hear(seconds=2)
        self.assertEqual(why, ["silence", "asked", "chatter", "offline"])

    async def test_wakes_again_and_again(self):
        for _ in range(30):
            await self.wake()
            await self.hear(seconds=26)
            self.assertEqual(self.robot.state, ASLEEP)
        self.assertEqual((self.brain.wakes, self.word.resets), (30, 30))

    async def test_a_failed_connection_leaves_it_asleep_until_the_next_wake(self):
        self.brain.works = False
        self.word.say = True
        await self.hear(seconds=2)
        self.assertEqual((self.robot.state, self.sent, self.greetings), (ASLEEP, [], 0))
        self.brain.works = True
        await self.wake()

    async def test_a_lost_connection_puts_it_to_sleep(self):
        await self.wake()
        self.brain.lost = True
        await self.hear()
        self.assertEqual(self.robot.state, ASLEEP)

    async def test_slow_connection_keeps_the_words(self):
        ready = asyncio.Event()

        async def slow():
            await ready.wait()
            self.brain.open = True
            return True

        self.brain.wake = slow
        self.word.say = True
        said = await self.hear("speech", 3)
        self.assertEqual((self.robot.state, self.sent), (WAKING, []))
        ready.set()
        said += await self.hear("speech", 0.2)
        self.assertEqual(self.sent, said[:len(self.sent)])
        self.assertGreaterEqual(len(self.sent), 31)


if __name__ == "__main__":
    unittest.main()
