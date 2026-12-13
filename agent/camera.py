"""Tell the model who is in front of the robot, whenever that changes."""

import asyncio
import time

from loguru import logger
from pipecat.frames.frames import LLMMessagesAppendFrame

from robot.presence import PREFIX

NOBODY = f"{PREFIX} nobody."
GONE_SECONDS = 15.0  # nobody for this long, so whoever comes next is greeted
GREET = "They have just arrived: greet them now, first, in one short sentence."


class Changes:
    """Which of the camera's reports are news."""

    def __init__(self, clock=time.monotonic):
        self._last = NOBODY
        self._clock = clock
        self._left_at = float("-inf")  # when the last person went away
        self.arrived = False  # does the latest note bring someone new to greet?

    def note(self, report: str) -> str | None:
        if not report.startswith(PREFIX) or report == self._last:
            return None  # camera off, an error, or nothing new
        was_empty = self._last == NOBODY
        now = self._clock()
        self.arrived = was_empty and now - self._left_at >= GONE_SECONDS
        if report == NOBODY:
            self._left_at = now
        self._last = report
        return f"[Camera] {report}"


async def watch(robot_tools, worker, awake=lambda: True, greet: bool = False,
                interval: float = 1.0) -> None:
    changes = Changes()
    while True:
        await asyncio.sleep(interval)
        if not awake():
            changes = Changes()  # on waking, say again who is here
            continue
        try:
            # Not the tool's handler, which logs every call. vendor.lock pins this.
            session = await robot_tools._open_session(as_owner=False)
            result = await session.call_tool("who_is_here", arguments={})
            report = "".join(getattr(part, "text", "") for part in result.content)
        except Exception as error:
            logger.warning(f"camera: {error}")
            continue
        if note := changes.note(report):
            hello = greet and changes.arrived
            if hello:
                note = f"{note} {GREET}"
            logger.info(note)
            # run_llm=False: the model reads it but does not start talking
            await worker.queue_frames([LLMMessagesAppendFrame(
                messages=[{"role": "user", "content": note}], run_llm=hello)])
