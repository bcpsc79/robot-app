"""Tell the voice which language each reply is in."""

from pipecat.frames.frames import (
    Frame,
    LLMFullResponseStartFrame,
    LLMTextFrame,
    TTSUpdateSettingsFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.settings import TTSSettings
from pipecat.transcriptions.language import Language

from .script import language_of


class ReplyLanguage(FrameProcessor):
    """Sits between the LLM and the voice. Some voices read text wrongly unless
    told its language."""

    def __init__(self):
        super().__init__()
        self._language = None
        self._new_reply = False

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMFullResponseStartFrame):
            self._new_reply = True
        elif isinstance(frame, LLMTextFrame) and self._new_reply:
            code = language_of(frame.text)
            if code:
                self._new_reply = False
                if code != self._language:
                    self._language = code
                    await self.push_frame(
                        TTSUpdateSettingsFrame(delta=TTSSettings(language=Language(code))))
        await self.push_frame(frame, direction)
