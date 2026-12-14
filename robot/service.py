"""Owns every board. The only code that touches serial ports."""

from .boards import EYE_CENTER, Drive, Face, Hand
from .config import Config
from .link import BoardError, Link, open_serial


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

    def connect(self, log=lambda message: None) -> None:
        """Open every configured board. Opening restarts a board, which takes
        longer than a tool may, so do it before anyone asks for anything."""
        for name, link in self.links.items():
            if not link.port:
                continue
            try:
                if name == "face":
                    # A command, not just the port: the first one may go unanswered
                    self.face.look(EYE_CENTER)
                else:
                    link.open()
            except BoardError as error:  # tried again at the first command
                log(str(error))

    def status(self) -> dict:
        return {name: bool(link.port) for name, link in self.links.items()}

    def close(self) -> None:
        for link in self.links.values():
            link.close()
