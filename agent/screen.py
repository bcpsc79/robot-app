"""The chest screen: tells the app in ui/ what the robot is doing.

A WebSocket on this computer only. The screen never opens the microphone or the
camera: sound levels come from here and pictures from robot/preview.py. The
robot works the same with no screen connected.
"""

import asyncio
import json
import os
import struct

from loguru import logger
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    FunctionCallCancelFrame,
    FunctionCallInProgressFrame,
    FunctionCallResultFrame,
    InputAudioRawFrame,
    OutputAudioRawFrame,
    TranscriptionFrame,
    TTSTextFrame,
    UserStartedSpeakingFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed
from websockets.asyncio.server import broadcast, serve

from robot.config import ROOT

from .screen_state import ScreenState

UI = ROOT / "ui"
WAIT_SECONDS = 8.0
# The app is loaded from a file; a web page open on the robot must not get in.
ORIGINS = [None, "file://"]


def port() -> int:
    return int(os.environ.get("SCREEN_PORT", "8765"))


class Screen(BaseObserver):
    def __init__(self, on_wake=lambda: None):
        super().__init__()
        self.state = ScreenState()
        self.output = None  # the output transport: what it passes on has been played
        self._on_wake = on_wake
        self._clients = set()
        self._timeout = None
        self._seen: dict[int, None] = {}

    def send(self, messages: list[dict]) -> None:
        for message in messages:
            broadcast(self._clients, json.dumps(message, ensure_ascii=False))

    def send_audio(self, frame) -> None:
        """4 bytes of sample rate, then 16 bit mono. Only for drawing the bars."""
        if self._clients and frame.num_channels == 1:
            broadcast(self._clients, struct.pack("<I", frame.sample_rate) + frame.audio)

    def set_sleep(self, state: str) -> None:
        self.send(self.state.set_sleep(state))

    def offline(self) -> None:
        self.send([{"type": "offline"}])

    def _config(self) -> dict:
        preview = int(os.environ.get("PREVIEW_PORT", "8766"))
        return {"type": "config",
                "camera": f"http://127.0.0.1:{preview}" if preview else "",
                "sleepCamera": os.environ.get("SCREEN_SLEEP_CAMERA", "always")}

    async def _client(self, socket) -> None:
        await socket.send(json.dumps(self._config()))
        await socket.send(json.dumps(self.state.snapshot()))
        self._clients.add(socket)
        try:
            async for text in socket:
                if text == '{"action":"wake"}':
                    self._on_wake()
        finally:
            self._clients.discard(socket)

    async def run(self) -> None:
        """Serve the screen, and start the app if SCREEN=1, until cancelled."""
        try:
            async with serve(self._client, "127.0.0.1", port(), origins=ORIGINS):
                # SCREEN_APP=0: deploy/supervise.py looks after the window
                if os.environ.get("SCREEN", "1") == "1" and os.environ.get("SCREEN_APP", "1") == "1":
                    await _keep_app_running()
                await asyncio.Future()
        except OSError as error:  # the robot must talk even without its screen
            logger.warning(f"screen unavailable: {error}")

    def _new(self, frame) -> bool:
        """A frame is seen at every step it takes; some steps are not the first."""
        if frame.id in self._seen:
            return False
        self._seen[frame.id] = None
        if len(self._seen) > 500:
            del self._seen[next(iter(self._seen))]
        return True

    async def on_push_frame(self, data: FramePushed) -> None:
        frame, state = data.frame, self.state
        if isinstance(frame, InputAudioRawFrame):
            if state.mode in ("listening", "thinking") and self._new(frame):
                self.send_audio(frame)
        elif isinstance(frame, (OutputAudioRawFrame, TTSTextFrame)):
            if data.source is self.output and self._new(frame):
                if isinstance(frame, TTSTextFrame):
                    self.send(state.said(frame.text))
                else:
                    self.send_audio(frame)
        elif isinstance(frame, TranscriptionFrame):
            if self._new(frame):
                self.send(state.heard(frame.text))
                self._wait()
        elif isinstance(frame, UserStartedSpeakingFrame):
            self.send(state.give_up_waiting())  # they are talking: listen
        elif isinstance(frame, (BotStartedSpeakingFrame, BotStoppedSpeakingFrame)):
            self.send(state.set_speaking(isinstance(frame, BotStartedSpeakingFrame)))
        elif isinstance(frame, FunctionCallInProgressFrame):
            if self._new(frame):
                self.send(state.tool_started(frame.tool_call_id, frame.function_name,
                                             frame.arguments))
        elif isinstance(frame, (FunctionCallResultFrame, FunctionCallCancelFrame)):
            result = str(getattr(frame, "result", ""))
            self.send(state.tool_ended(frame.tool_call_id, result))

    def _wait(self) -> None:
        if self._timeout:
            self._timeout.cancel()
        self._timeout = asyncio.get_running_loop().call_later(
            WAIT_SECONDS, lambda: self.send(self.state.give_up_waiting()))


def _electron() -> str | None:
    package = UI / "node_modules" / "electron"
    try:
        return str(package / "dist" / (package / "path.txt").read_text().strip())
    except OSError:
        return None


async def _keep_app_running(retry_seconds: float = 3.0) -> None:
    program = _electron()
    if not program or not (UI / "dist" / "index.html").exists():
        logger.warning("screen app not built: cd ui && npm ci && npm run build")
        return
    app = None
    try:
        while True:
            try:
                app = await asyncio.create_subprocess_exec(
                    program, str(UI), env={**os.environ, "SCREEN_PORT": str(port())})
                code = await app.wait()
            except OSError as error:
                logger.warning(f"screen app: {error}")
                return
            if code == 0:  # someone closed it on purpose
                return
            logger.warning(f"screen app stopped ({code}), starting it again")
            await asyncio.sleep(retry_seconds)
    finally:
        if app and app.returncode is None:
            app.terminate()
