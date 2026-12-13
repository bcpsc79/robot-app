"""Train models/hey_robot.onnx from computer-made voices. Not needed to run the robot.

    python3 tools/train_wake.py WORK_DIR

Run on a PC, with `pip install piper-tts onnx torch` and the deps/ packages.
WORK_DIR holds (see README.md for the addresses):
    voices/en_US-libritts_r-medium.onnx[.json]   904 speakers, used to train
    voices/en_GB-vctk-medium.onnx[.json]         109 other speakers, used to test
    data/acav_part.npy   sound that is not the wake word (part of ACAV100M)
    data/val.npy         11 hours of real audio, to count false wakes
Everything made is kept in WORK_DIR, so a second run is quicker.
"""

import io
import os
import sys
import wave
from pathlib import Path

import numpy as np
import torch
from piper import PiperVoice, SynthesisConfig
from scipy.signal import fftconvolve, resample_poly

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from openwakeword.utils import AudioFeatures  # noqa: E402

from agent.wake import WakeWord  # noqa: E402

RATE = 16000
LENGTH = 2 * RATE  # the model looks at 16 steps of 80 ms, made from 2 s
rng = np.random.default_rng(1)

WAKE = ["hey robot", "Hey, robot!", "hey robot.", "Hey robot?", "Hey, Robot."]
# Close to the wake word, or often said near a robot. None of these should wake it.
NOT_WAKE = [
    "hey", "robot", "the robot", "a robot", "this robot is great", "our school robot",
    "hey Robert", "hey Rob", "hey rabbit", "hey Ruby", "hey buddy", "hey brother",
    "hey there", "hello", "hello robot", "okay robot", "they robbed it", "hey, run about",
    "hey, what about it", "the rowboat", "robotics club", "hey Bob", "hey Google",
    "hey Siri", "Alexa", "hay rope", "a row of boats", "go about", "hey everyone",
    "good morning everyone", "please sit down", "what is your name", "go to sleep",
    "how are you today", "the programme will start soon", "thank you very much",
    "can you hear me", "one two three, testing", "where is the science fair",
    "I think they built it themselves", "look at that", "come here", "not today",
]


def speak(voice: PiperVoice, text: str, speakers: int) -> np.ndarray:
    """One clip at 16 kHz, by a random speaker at a random speed."""
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        voice.synthesize_wav(text, clip, syn_config=SynthesisConfig(
            speaker_id=int(rng.integers(speakers)), length_scale=rng.uniform(0.75, 1.4),
            noise_scale=rng.uniform(0.4, 0.9), noise_w_scale=rng.uniform(0.6, 1.0)))
    out.seek(0)
    with wave.open(out) as clip:
        rate = clip.getframerate()
        audio = np.frombuffer(clip.readframes(clip.getnframes()), np.int16) / 32768
    audio = resample_poly(audio, RATE, rate)
    loud = np.flatnonzero(np.abs(audio) > 0.02 * np.abs(audio).max())
    return audio[loud[0]:loud[-1] + 1].astype(np.float32)  # no silence at the ends


def clips(work: Path, name: str, voice_name: str, texts: list[str], count: int) -> list:
    path = work / f"{name}.npz"
    if path.exists():
        with np.load(path) as kept:
            return [kept[key] for key in kept.files]
    voice = PiperVoice.load(work / "voices" / f"{voice_name}.onnx")
    speakers = voice.config.num_speakers
    made = []
    for i in range(count):
        made.append(speak(voice, texts[i % len(texts)], speakers))
        if i % 500 == 0:
            print(f"{name}: {i}/{count}", flush=True)
    np.savez(path, *made)
    return made


def noise(kind: int, length: int, voices: list) -> np.ndarray:
    """Event noise: fan, hiss, claps, music, far-off chatter."""
    t = np.arange(length) / RATE
    if kind == 0:  # hiss
        return rng.standard_normal(length)
    if kind == 1:  # fan: low rumble
        return np.convolve(rng.standard_normal(length), np.ones(40) / 40, "same")
    if kind == 2:  # claps
        out = np.zeros(length)
        for start in rng.integers(0, length - 800, rng.integers(3, 15)):
            out[start:start + 800] += rng.standard_normal(800) * np.exp(-np.arange(800) / 120)
        return out
    if kind == 3:  # music: a few chords with overtones
        out = np.zeros(length)
        for part in np.array_split(np.arange(length), 4):
            for note in rng.choice([220, 262, 294, 330, 392, 440, 523], 3, replace=False):
                out[part] += sum(np.sin(2 * np.pi * note * n * t[part]) / n for n in (1, 2, 3))
        return out
    out = np.zeros(length)  # chatter: several people at once
    for _ in range(int(rng.integers(3, 8))):
        other = voices[rng.integers(len(voices))]
        out += np.roll(np.resize(other, length), rng.integers(length))
    return out


def room(audio: np.ndarray) -> np.ndarray:
    """The echo of a random room."""
    tail = int(RATE * rng.uniform(0.1, 0.5))
    echo = rng.standard_normal(tail) * np.exp(-6 * np.arange(tail) / tail) * rng.uniform(0.02, 0.1)
    echo[0] = 1
    return fftconvolve(audio, echo)[:len(audio)]


def place(clip: np.ndarray, voices: list, snr: tuple | None = (0, 30), lead: int = 0) -> np.ndarray:
    """The clip in a window, ending near its end as the detector will see it."""
    out = np.zeros(lead + LENGTH, np.float32)
    end = len(out) - int(rng.integers(0, int(0.2 * RATE)))
    clip = clip[-end:]
    out[end - len(clip):end] = clip
    if rng.random() < 0.5:
        out = room(out)
    if snr is not None:
        other = noise(int(rng.integers(5)), len(out), voices)
        level = np.sqrt(np.mean(clip ** 2)) / 10 ** (rng.uniform(*snr) / 20)
        out = out + other * level / (np.sqrt(np.mean(other ** 2)) + 1e-9)
    out = out * rng.uniform(0.05, 0.9) / (np.abs(out).max() + 1e-9)
    return (out * 32767).astype(np.int16)


def embed(features: AudioFeatures, windows: list) -> np.ndarray:
    done = []
    for start in range(0, len(windows), 2048):
        done.append(features.embed_clips(np.stack(windows[start:start + 2048]), batch_size=256,
                                         ncpu=os.cpu_count()).astype(np.float32))
        print(f"features: {min(start + 2048, len(windows))}/{len(windows)}", flush=True)
    return np.concatenate(done)


def train(positive: np.ndarray, negative: np.ndarray, background: np.ndarray) -> torch.nn.Module:
    torch.manual_seed(1)
    net = torch.nn.Sequential(
        torch.nn.Flatten(), torch.nn.Linear(16 * 96, 64), torch.nn.LayerNorm(64), torch.nn.ReLU(),
        torch.nn.Dropout(0.2), torch.nn.Linear(64, 64), torch.nn.ReLU(), torch.nn.Linear(64, 1))
    steps = 20000
    optimiser = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, steps)

    def pick(data, count):
        rows = np.sort(rng.integers(len(data), size=count))
        return torch.from_numpy(np.asarray(data[rows], np.float32))

    for step in range(steps):
        x = torch.cat([pick(positive, 128), pick(negative, 128), pick(background, 768)])
        y = torch.zeros(len(x), 1)
        y[:128] = 1
        # False wakes matter more the longer training goes on.
        weight = torch.where(y == 1, 1.0, 1.0 + 4.0 * step / steps)
        loss = torch.nn.functional.binary_cross_entropy_with_logits(net(x), y, weight=weight)
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
        schedule.step()
        if step % 2000 == 0:
            print(f"step {step} loss {loss.item():.4f}", flush=True)
    return torch.nn.Sequential(net, torch.nn.Sigmoid()).eval()


def false_wakes(model: torch.nn.Module, frames: np.ndarray, threshold: float) -> int:
    """Separate wakes on a long stretch of features; 2 s apart to count again."""
    windows = np.lib.stride_tricks.sliding_window_view(frames, (16, 96))[:, 0]
    count, last = 0, -100
    with torch.no_grad():
        for start in range(0, len(windows), 4096):
            scores = model(torch.from_numpy(np.array(windows[start:start + 4096], np.float32)))
            for i in np.flatnonzero(scores.numpy()[:, 0] >= threshold) + start:
                if i - last > 25:
                    count, last = count + 1, i
    return count


def main() -> None:
    work = Path(sys.argv[1])
    models = ROOT / "models"
    spoken = clips(work, "wake", "en_US-libritts_r-medium", WAKE, 5000)
    other = clips(work, "other", "en_US-libritts_r-medium", NOT_WAKE, 6000)

    features = AudioFeatures(melspec_model_path=str(models / "melspectrogram.onnx"),
                             embedding_model_path=str(models / "embedding_model.onnx"),
                             inference_framework="onnx")
    positive = embed(features, [place(c, other) for c in spoken for _ in range(4)])
    negative = embed(features, [place(c, other) for c in other for _ in range(3)]
                     # half a wake word, and noise with nobody speaking
                     + [place(c[:len(c) // 2], other) for c in spoken[:1500]]
                     + [place(noise(i % 4, RATE, other).astype(np.float32) * 0.1, other, None)
                        for i in range(2000)])
    # The first part of a very large .npy file (float16, 16 x 96 per example).
    path = work / "data" / "acav_part.npy"
    background = np.memmap(path, np.float16, "r", offset=128,
                           shape=((path.stat().st_size - 128) // (16 * 96 * 2), 16, 96))
    print(f"{len(positive)} positive, {len(negative)} close, {len(background)} background")

    model = train(positive, negative, background)
    out = models / "hey_robot.onnx"
    torch.onnx.export(model, torch.zeros(1, 16, 96), str(out), input_names=["features"],
                      output_names=["hey_robot"], opset_version=13, dynamo=False)

    # --- How good is it? Voices the training never heard, and real audio. ---
    real = np.load(work / "data" / "val.npy")
    hours = len(real) * 0.08 / 3600
    tested = clips(work, "test_wake", "en_GB-vctk-medium", WAKE, 200)
    others = clips(work, "test_other", "en_GB-vctk-medium", NOT_WAKE, 200)

    detector = WakeWord(0.5, str(out))

    def best(clip, snr) -> float:
        """The highest score while the clip plays."""
        detector.reset()
        audio = place(clip, others, snr, lead=RATE // 2).tobytes() + bytes(RATE)  # 0.5 s after
        top = 0.0
        for i in range(0, len(audio), 2560):
            detector.heard(audio[i:i + 2560])
            top = max(top, detector.score)
        return top

    spoken_scores = [np.array([best(c, snr) for c in tested])
                     for snr in (None, (20, 20), (10, 10), (0, 0))]
    close_scores = np.array([best(c, (20, 20)) for c in others])

    print(f"\nsensitivity threshold | false wakes in {hours:.1f} h real audio | close words "
          "that woke it | missed: no noise, 20 dB, 10 dB, 0 dB")
    for sensitivity in (0.05, 0.2, 0.35, 0.5, 0.65, 0.8):
        threshold = 1.0 - sensitivity
        print(f"{sensitivity:.2f} {threshold:.2f} | {false_wakes(model, real, threshold)} | "
              f"{(close_scores >= threshold).sum()}/{len(others)} | "
              + ", ".join(f"{(x < threshold).sum()}/{len(tested)}" for x in spoken_scores),
              flush=True)


if __name__ == "__main__":
    main()
