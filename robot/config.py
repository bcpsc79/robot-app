"""Settings, read from the environment and an optional .env file."""

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path = ROOT / ".env") -> None:
    """Load KEY=VALUE lines. Values already in the environment win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip())


@dataclass(frozen=True)
class Config:
    face_port: str = ""
    hand_port: str = ""
    drive_port: str = ""
    enable_drive: bool = False
    max_drive_percent: int = 40
    max_drive_seconds: float = 2.0
    camera: int = 0
    preview_port: int = 8766  # camera for the chest screen; 0 = none
    follow_faces: bool = True
    invert_eyes: bool = True  # checked on the robot
    eye_gain: float = 1.8
    camera_center: float = 0.26  # measured: where "straight ahead" is in the picture
    face_match: float = 0.363  # higher = fewer wrong names, more "unknown"
    allow_remember: bool = False  # may visitors be added by voice?
    allow_see: bool = False  # may a picture go to Google when someone asks?

    @classmethod
    def from_env(cls) -> "Config":
        load_env()
        env = os.environ.get
        return cls(
            face_port=env("FACE_PORT", ""),
            hand_port=env("HAND_PORT", ""),
            drive_port=env("DRIVE_PORT", ""),
            enable_drive=env("ENABLE_DRIVE", "0") == "1",
            max_drive_percent=int(env("MAX_DRIVE_PERCENT", "40")),
            max_drive_seconds=float(env("MAX_DRIVE_SECONDS", "2")),
            camera=int(env("CAMERA", "0")),
            preview_port=int(env("PREVIEW_PORT", "8766")),
            follow_faces=env("FOLLOW_FACES", "1") == "1",
            invert_eyes=env("INVERT_EYES", "1") == "1",
            eye_gain=float(env("EYE_GAIN", "1.8")),
            camera_center=float(env("CAMERA_CENTER", "0.26")),
            face_match=float(env("FACE_MATCH", "0.363")),
            allow_remember=env("ALLOW_REMEMBER", "0") == "1",
            allow_see=env("ALLOW_SEE", "0") == "1",
        )
