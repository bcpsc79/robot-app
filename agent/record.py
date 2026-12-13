"""Write down the talk as it goes through the pipeline."""

from pipecat.frames.frames import (
    BotStoppedSpeakingFrame,
    LLMMessagesAppendFrame,
    TranscriptionFrame,
    TTSTextFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed

from .history import History, names_in


class Recorder(BaseObserver):
    def __init__(self, history: History, output):
        super().__init__()
        self.history = history
        self.output = output  # the output transport: what it passes on was said aloud
        self._seen: dict[int, None] = {}

    def _new(self, frame) -> bool:
        """A frame is seen at every step it takes."""
        if frame.id in self._seen:
            return False
        self._seen[frame.id] = None
        if len(self._seen) > 500:
            del self._seen[next(iter(self._seen))]
        return True

    async def on_push_frame(self, data: FramePushed) -> None:
        frame = data.frame
        if isinstance(frame, TranscriptionFrame):
            if self._new(frame):
                self.history.say("visitor", f"{frame.text} ")
        elif isinstance(frame, TTSTextFrame):
            if data.source is self.output and self._new(frame):
                space = "" if frame.includes_inter_frame_spaces else " "
                self.history.say("robot", frame.text + space)
        elif isinstance(frame, BotStoppedSpeakingFrame):
            self.history.flush()
        elif isinstance(frame, LLMMessagesAppendFrame) and self._new(frame):
            for message in frame.messages:
                note = str(message.get("content", "")).removeprefix("[Camera] ")
                self.history.person(names_in(note))
