"""Owns every board. The only code that touches serial ports."""

from .boards import Drive, Face, Hand
from .config import Config
from .link import Link, open_serial


class Robot:
    def __init__(self, config: Config, opener=open_serial):
        self.config = config
        self.links = {
            "face": Link("face", config.face_port, opener),
            "hand": Link("hand", config.hand_port, opener),
            "drive": Link("drive", config.drive_port, opener),
        }
        self.face = Face(self.links["face"])
        self.hand = Hand(self.links["hand"])
        self.drive = Drive(self.links["drive"], config.max_drive_percent, config.max_drive_seconds)

    def gesture(self, name: str) -> None:
        """Use the hand's own USB link if set, else relay through the face."""
        (self.hand if self.config.hand_port else self.face).gesture(name)

    def status(self) -> dict:
        return {name: bool(link.port) for name, link in self.links.items()}

    def close(self) -> None:
        for link in self.links.values():
            link.close()
