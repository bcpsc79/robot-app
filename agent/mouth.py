"""Chew for as long as the robot's voice is heard."""

import asyncio

from pipecat.frames.frames import BotStartedSpeakingFrame, BotStoppedSpeakingFrame
from pipecat.observers.base_observer import BaseObserver, FramePushed

from .camera import ask


class Mouth(BaseObserver):
    def __init__(self):
        super().__init__()
        self._speaking = False
        self._changed = asyncio.Event()

    async def on_push_frame(self, data: FramePushed) -> None:
        if isinstance(data.frame, (BotStartedSpeakingFrame, BotStoppedSpeakingFrame)):
            speaking = isinstance(data.frame, BotStartedSpeakingFrame)
            if speaking != self._speaking:  # each frame is seen at every stage
                self._speaking = speaking
                self._changed.set()

    async def run(self, robot_tools) -> None:
        """Told apart from the observer, so a slow board never delays the voice."""
        while True:
            await self._changed.wait()
            self._changed.clear()
            await ask(robot_tools, "chew", {"speaking": self._speaking})
