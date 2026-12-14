"""Nothing reaches Gemini while asleep. Skipped where Pipecat is not installed."""

import asyncio
import contextlib
import unittest
from unittest import mock

try:
    from pipecat.frames.frames import InputAudioRawFrame
    from pipecat.processors.aggregators.llm_context import LLMContext

    from agent.gate import AlwaysReady
    from agent.live import SleepyGemini
except ImportError:
    SleepyGemini = None


class Session:
    def __init__(self):
        self.sent = []

    def __getattr__(self, name):
        async def record(*args, **kwargs):
            if name.startswith("send"):
                self.sent.append(name)

        return record

    async def receive(self):
        await asyncio.Event().wait()
        yield


@unittest.skipIf(SleepyGemini is None, "needs Pipecat: PYTHONPATH=deps")
class Asleep(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sessions, self.offline = [], False
        self.llm = SleepyGemini(api_key="test")
        self.llm.create_task = lambda job, *a, **k: asyncio.create_task(job)

        async def cancel(task, timeout=None):
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

        self.llm.cancel_task = cancel

        @contextlib.asynccontextmanager
        async def connect(**kwargs):
            if self.offline:
                raise OSError("no internet")
            self.sessions.append(Session())
            yield self.sessions[-1]

        client = mock.MagicMock()
        client.aio.live.connect = connect
        self.llm._client = client
        self.llm.push_error = mock.AsyncMock()
        self.llm.start_asleep()
        self.llm._context = LLMContext()  # the agent gives it one at start

    async def talk(self):
        await self.llm._connect()  # Pipecat's own connect at start
        await self.llm._send_user_audio(InputAudioRawFrame(bytes(640), 16000, 1))
        await self.llm._send_user_text("hello")

    async def test_no_session_and_nothing_sent_until_woken(self):
        await self.talk()
        self.assertEqual(self.sessions, [])
        self.assertTrue(await self.llm.wake())
        await self.talk()
        self.assertEqual(len(self.sessions[0].sent), 2)
        await self.llm.sleep()
        await self.talk()
        self.assertEqual((len(self.sessions), len(self.sessions[0].sent)), (1, 2))

    async def test_a_new_session_starts_with_the_earlier_talk(self):
        async def earlier():
            return [{"role": "user", "content": "my name is Rima"}]

        self.llm.earlier = earlier
        self.assertTrue(await self.llm.wake())
        self.assertIn("send_client_content", self.sessions[0].sent)
        await self.llm.sleep()

    async def test_no_internet_is_not_fatal(self):
        self.offline = True
        self.assertFalse(await self.llm.wake())
        await self.llm.sleep()
        self.offline = False
        self.assertTrue(await self.llm.wake())
        await self.llm.sleep()
        self.llm.push_error.assert_not_called()


@unittest.skipIf(SleepyGemini is None, "needs Pipecat: PYTHONPATH=deps")
class WakeWithoutASessionTest(unittest.IsolatedAsyncioTestCase):
    async def test_the_last_visitors_talk_is_dropped(self):
        context = LLMContext([{"role": "user", "content": "my secret"}])
        brain = AlwaysReady(context)
        await brain.wake()
        self.assertEqual(context.get_messages(), [])

        async def earlier():
            return [{"role": "user", "content": "kept"}]

        brain.earlier = earlier
        await brain.wake()
        self.assertEqual(context.get_messages(), await earlier())


if __name__ == "__main__":
    unittest.main()
