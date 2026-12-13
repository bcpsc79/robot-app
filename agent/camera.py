"""Tell the model who is in front of the robot, whenever that changes."""

import asyncio
import time

from loguru import logger
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    LLMMessagesAppendFrame,
    TranscriptionFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed

from robot.presence import PREFIX

NOBODY = f"{PREFIX} nobody."
OFF = "The camera is off."  # as robot/vision.py says it
GONE_SECONDS = 15.0  # nobody for this long, so whoever comes next is greeted
GREET = "They have just arrived."  # on a line of its own: names come before it


class Changes:
    """Which of the camera's reports are news."""

    def __init__(self, clock=time.monotonic):
        self._last = NOBODY
        self._clock = clock
        self._left_at = float("-inf")  # when the last person went away
        self.arrived = False  # does the latest note bring someone new to greet?

    def note(self, report: str) -> str | None:
        if report == OFF and self._last != NOBODY:
            # Whoever was named may no longer be there
            self._last, self._left_at, self.arrived = NOBODY, self._clock(), False
            return f"[Camera] {OFF}"
        if not report.startswith(PREFIX) or report == self._last:
            return None  # camera off, an error, or nothing new
        was_empty = self._last == NOBODY
        now = self._clock()
        self.arrived = was_empty and now - self._left_at >= GONE_SECONDS
        if report == NOBODY:
            self._left_at = now
        self._last = report
        return f"[Camera] {report}"


class Talk(BaseObserver):
    """When words were last heard or said: a face in mid-talk is nobody new."""

    def __init__(self, clock=time.monotonic):
        super().__init__()
        self._clock = clock
        self._at = float("-inf")

    async def on_push_frame(self, data: FramePushed) -> None:
        if isinstance(data.frame, (TranscriptionFrame, BotStartedSpeakingFrame,
                                   BotStoppedSpeakingFrame)):
            self._at = self._clock()

    def quiet(self) -> bool:
        return self._clock() - self._at >= GONE_SECONDS


async def who_is_here(robot_tools) -> str:
    """The camera's report, or "" if it cannot be had."""
    try:
        # Not the tool's handler, which logs every call. vendor.lock pins this.
        session = await robot_tools._open_session(as_owner=False)
        result = await session.call_tool("who_is_here", arguments={})
        return "".join(getattr(part, "text", "") for part in result.content)
    except Exception as error:
        logger.debug(f"camera: {error}")  # also while shutting down
        return ""


async def watch(robot_tools, worker, awake=lambda: True, greet: bool = False,
                on_arrive=lambda: None, quiet=lambda: True,
                interval: float = 1.0) -> None:
    changes = Changes()
    on = None
    while True:
        await asyncio.sleep(interval)
        report = await who_is_here(robot_tools)
        # Said here: on Windows the robot server's own messages are not shown
        if report and on != (report != OFF):
            on = report != OFF
            logger.info("camera on" if on else "camera off (still opening, or none found)")
        if not awake():
            changes = Changes()  # on waking, say again who is here
            continue
        if note := changes.note(report):
            arrived = changes.arrived and quiet()
            if arrived:
                on_arrive()
            hello = greet and arrived
            if hello:
                note = f"{note}\n{GREET}"
            logger.info(note)
            # run_llm=False: the model reads it but does not start talking
            await worker.queue_frames([LLMMessagesAppendFrame(
                messages=[{"role": "user", "content": note}], run_llm=hello)])
