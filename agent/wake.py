"""Hear "Hey Robot" with openWakeWord. Runs on the Pi; nothing leaves it."""

import numpy as np
from openwakeword.model import Model

from robot.config import ROOT

MODELS = ROOT / "models"
CHUNK = 1280 * 2  # openWakeWord works on 80 ms of audio


class WakeWord:
    def __init__(self, sensitivity: float = 0.5, model: str = str(MODELS / "hey_robot.onnx")):
        self.threshold = 1.0 - sensitivity  # higher sensitivity = wakes more easily
        self.score = 0.0  # best score in the last audio, for the test tool
        self._model = Model(
            wakeword_models=[model], inference_framework="onnx",
            melspec_model_path=str(MODELS / "melspectrogram.onnx"),
            embedding_model_path=str(MODELS / "embedding_model.onnx"))
        self._pending = b""

    def heard(self, audio: bytes) -> bool:
        """Feed 16 kHz 16 bit mono audio; True when the wake word has just been said."""
        self._pending += audio
        self.score = 0.0
        while len(self._pending) >= CHUNK:
            chunk, self._pending = self._pending[:CHUNK], self._pending[CHUNK:]
            scores = self._model.predict(np.frombuffer(chunk, np.int16))
            self.score = max(self.score, *scores.values())
        return self.score >= self.threshold

    def reset(self) -> None:
        """Forget what was heard."""
        self._pending = b""
        self._model.reset()
        for _ in range(25):  # 2 s of silence pushes the old audio out of its buffers
            self._model.predict(np.zeros(CHUNK // 2, np.int16))
        self._model.reset()
