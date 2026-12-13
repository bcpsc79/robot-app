"""Tell the model who is in front of the robot, whenever that changes."""

import asyncio

from loguru import logger
from pipecat.frames.frames import LLMMessagesAppendFrame

from robot.presence import PREFIX

NOBODY = f"{PREFIX} nobody."


class Changes:
    """Which of the camera's reports are news."""

    def __init__(self):
        self._last = NOBODY

    def note(self, report: str) -> str | None:
        if not report.startswith(PREFIX) or report == self._last:
            return None  # camera off, an error, or nothing new
        self._last = report
        return f"[Camera] {report}"


async def watch(robot_tools, worker, awake=lambda: True, interval: float = 1.0) -> None:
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
            logger.info(note)
            # run_llm=False: the model reads it but does not start talking
            await worker.queue_frames([LLMMessagesAppendFrame(
                messages=[{"role": "user", "content": note}], run_llm=False)])
