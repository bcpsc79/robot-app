"""The sleep gate: first stage after the microphone."""

import asyncio
import wave

from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADState
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    Frame,
    FunctionCallCancelFrame,
    FunctionCallInProgressFrame,
    FunctionCallResultFrame,
    InputAudioRawFrame,
    InputTextRawFrame,
    LLMMessagesAppendFrame,
    OutputAudioRawFrame,
)
from pipecat.processors.frame_processor import FrameProcessor

from robot.config import ROOT

from .sleep import Sleeper


class AlwaysReady:
    """For a model with no session to open or close."""

    lost = False
    earlier = None  # async () -> the messages a wake starts with

    def __init__(self, context):
        self._context = context

    async def wake(self) -> bool:
        self._context.set_messages(await self.earlier() if self.earlier else [])
        return True

    async def sleep(self) -> None:
        pass


class SleepGate(FrameProcessor):
    def __init__(self, wake_word, brain, timeout: float = 25.0, unanswered: float = 45.0):
        super().__init__()
        self._vad = SileroVADAnalyzer(sample_rate=16000)
        self._vad.set_sample_rate(16000)
        with wave.open(str(ROOT / "models" / "yes.wav")) as clip:
            self._yes = clip.readframes(clip.getnframes())
            self._yes_rate = clip.getframerate()
        self.sleeper = Sleeper(wake_word, self._talking, brain, self.push_frame, self._greet,
                               timeout=timeout, unanswered=unanswered,
                               start_task=asyncio.create_task, log=logger.info)

    async def _talking(self, audio: bytes) -> bool:
        # Not STARTING: that is any short noise, which would keep the robot awake
        return await self._vad.analyze_audio(audio) == VADState.SPEAKING

    async def _greet(self) -> float:
        await self.push_frame(
            OutputAudioRawFrame(audio=self._yes, sample_rate=self._yes_rate, num_channels=1))
        return len(self._yes) / 2 / self._yes_rate + 0.1

    async def process_frame(self, frame: Frame, direction):
        await super().process_frame(frame, direction)
        sleeper = self.sleeper
        if isinstance(frame, InputAudioRawFrame):
            await sleeper.audio(frame)  # it decides what goes on
            return
        if isinstance(frame, (LLMMessagesAppendFrame, InputTextRawFrame)) and not sleeper.awake:
            return  # camera notes and text are not for a sleeping robot
        if isinstance(frame, BotStartedSpeakingFrame):
            sleeper.bot_speaking = True
        elif isinstance(frame, BotStoppedSpeakingFrame):
            sleeper.bot_speaking = False
        elif isinstance(frame, FunctionCallInProgressFrame):
            sleeper.tools.add(frame.tool_call_id)
        elif isinstance(frame, (FunctionCallResultFrame, FunctionCallCancelFrame)):
            sleeper.tools.discard(frame.tool_call_id)
        await self.push_frame(frame, direction)
