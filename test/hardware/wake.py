"""Count wake words heard by the real microphone. Nothing is sent anywhere.

    PYTHONPATH=deps python3 -m test.hardware.wake          # Ctrl+C to end

Missed wakes: say "Hey Robot" a counted number of times and compare.
False wakes: leave it running where the robot will stand, without saying it.
"""

import os
import time

import pyaudio

from agent.wake import WakeWord
from robot.config import load_env

NEAR = 0.1  # scores above this but below the threshold are shown too


def main() -> None:
    load_env()
    word = WakeWord(float(os.environ.get("WAKE_SENSITIVITY", "0.5")))
    audio = pyaudio.PyAudio()
    stream = audio.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True,
                        frames_per_buffer=1280)
    start = time.monotonic()
    wakes, peak, quiet = 0, 0.0, 0
    print(f"Listening, threshold {word.threshold:.2f}")
    try:
        while True:
            word.heard(stream.read(1280, exception_on_overflow=False))
            peak = max(peak, word.score)
            quiet = 0 if word.score >= NEAR else quiet + 1
            if peak and quiet > 12:  # one second after it: that was one attempt
                woke = peak >= word.threshold
                wakes += woke
                print(f"{time.strftime('%H:%M:%S')} {'WAKE' if woke else 'near miss'} "
                      f"{peak:.2f}   wakes so far: {wakes}", flush=True)
                peak = 0.0
    except KeyboardInterrupt:
        pass
    print(f"\n{wakes} wakes in {(time.monotonic() - start) / 60:.1f} minutes")


if __name__ == "__main__":
    main()
