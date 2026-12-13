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
        )
