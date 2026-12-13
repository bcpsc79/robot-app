"""Gemini Live that can be put to sleep: no session, so nothing can be sent."""

import asyncio

from loguru import logger
from pipecat.services.google.gemini_live.llm import GeminiLiveLLMService

WAKE_LIMIT_SECONDS = 8.0


class SleepyGemini(GeminiLiveLLMService):
    """Behaves like GeminiLiveLLMService until `sleeps` is set.

    With sleep on, a failing connection must not end the program (Pipecat's
    usual way): the robot goes back to sleep and tries again at the next wake.
    """

    Settings = GeminiLiveLLMService.Settings
    sleeps = False
    lost = False
    _wanted = True  # should there be a session?
    earlier = None  # async () -> the messages a new session starts with

    def start_asleep(self) -> None:
        """Call before the pipeline starts."""
        self.sleeps, self._wanted = True, False

    async def wake(self) -> bool:
        """Open a session with what `earlier` gives. False if that did not work."""
        self._wanted, self.lost = True, False
        self._consecutive_failures = 0
        self._session_resumption_handle = None
        if self._context:
            self._context.set_messages(await self.earlier() if self.earlier else [])
        try:
            async with asyncio.timeout(WAKE_LIMIT_SECONDS):
                await self._connect()
                while not (self._session and self._ready_for_realtime_input):
                    if self.lost:
                        return False
                    await asyncio.sleep(0.05)
        except Exception as error:
            logger.warning(f"Could not reach Gemini: {error!r}")
            return False
        return True

    async def sleep(self) -> None:
        self._wanted = False
        await self._disconnect()
        self._session_resumption_handle = None

    async def _connect(self, session_resumption_handle: str | None = None):
        if self._wanted:  # Pipecat also connects by itself at start
            await super()._connect(session_resumption_handle)

    async def _handle_connection_error(self, error: Exception) -> bool:
        if not self.sleeps:
            return await super()._handle_connection_error(error)
        self._consecutive_failures += 1
        logger.warning(f"Gemini connection: {error}")
        # Reconnect a session that was working; give up on one that never opened.
        if self._ready_for_realtime_input and self._consecutive_failures < 3:
            return True
        self.lost = True
        return False

    async def _handle_send_error(self, error: Exception):
        if not self.sleeps:
            return await super()._handle_send_error(error)
        if not self._disconnecting and self._session:
            logger.warning(f"Gemini send: {error}")
            self.lost = True
