"""Tell the model who is in front of the robot, whenever that changes."""

import asyncio
import json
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

from .history import names_in

NOBODY = f"{PREFIX} nobody."
OFF = "The camera is off."  # as robot/vision.py says it
SETTLE_SECONDS = 3.0  # someone coming or going must hold this long to be told
COUNT_SECONDS = 15.0  # how often a change in only the headcount is told
GONE_SECONDS = 15.0  # nobody for this long, so whoever comes next is greeted
GREET = "They have just arrived."  # on a line of its own: names come before it


def who(report: str) -> tuple:
    """Whether anyone is there, and which known people."""
    return report != NOBODY, frozenset(names_in(report))


class Steady:
    """Holds back camera reports that may not last, such as a face lost for a moment."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._told, self._told_at = NOBODY, float("-inf")
        self._new, self._since = who(NOBODY), 0.0

    def pass_on(self, report: str) -> str | None:
        """The report if it should be told now, else None."""
        now = self._clock()
        if report == OFF:  # names must be withdrawn at once
            self._told, self._new = NOBODY, who(NOBODY)
            return report
        if not report.startswith(PREFIX):
            return None
        if who(report) != self._new:
            self._new, self._since = who(report), now
        if report == self._told:
            return None
        if who(report) != who(self._told):
            if now - self._since < SETTLE_SECONDS:
                return None
        elif now - self._told_at < COUNT_SECONDS:
            return None
        self._told, self._told_at = report, now
        return report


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


async def ask(robot_tools, tool: str, arguments: dict | None = None) -> str:
    """Call one of the robot's tools for the agent itself, or "" if it cannot be had."""
    try:
        # Not the tool's handler, which logs every call. vendor.lock pins this.
        session = await robot_tools._open_session(as_owner=False)
        result = await session.call_tool(tool, arguments=arguments or {})
        return "".join(getattr(part, "text", "") for part in result.content)
    except Exception as error:
        logger.debug(f"{tool}: {error}")  # also while shutting down
        return ""


async def who_is_here(robot_tools) -> str:
    """The camera's report, or "" if it cannot be had."""
    return await ask(robot_tools, "who_is_here")


async def closest_visitor(robot_tools) -> set:
    """What identifies the person nearest the camera; empty if nobody is made out."""
    try:
        return set(json.loads(await ask(robot_tools, "closest_visitor") or "[]"))
    except ValueError:  # the tool failed and said so in words
        return set()


async def wait_for_visitor(robot_tools, seconds: float = 3.0, step: float = 0.25,
                           sleep=asyncio.sleep) -> set:
    """Who is nearest, giving the camera a moment to make them out after a wake."""
    waited = 0.0
    while True:
        visitor = await closest_visitor(robot_tools)
        if visitor or waited >= seconds:
            return visitor
        await sleep(step)
        waited += step


async def watch(robot_tools, worker, awake=lambda: True, greet: bool = False,
                on_arrive=lambda: None, quiet=lambda: True,
                on_visitor=None, interval: float = 1.0) -> None:
    changes, steady = Changes(), Steady()
    on = None
    while True:
        await asyncio.sleep(interval)
        report = await who_is_here(robot_tools)
        # Said here: on Windows the robot server's own messages are not shown
        if report and on != (report != OFF):
            on = report != OFF
            logger.info("camera on" if on else "camera off (still opening, or none found)")
        if not awake():
            changes, steady = Changes(), Steady()  # on waking, say again who is here
            continue
        if on_visitor:
            on_visitor(await closest_visitor(robot_tools))
        if note := changes.note(steady.pass_on(report) or ""):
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
