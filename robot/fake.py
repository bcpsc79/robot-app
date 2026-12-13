"""Stand-in boards that answer like the sketches, for work without hardware."""

import json


class FakeBoard:
    def __init__(self, kind: str):
        self.kind = kind
        self.received = []
        self.broken = False
        self.state = "disarmed"
        self._out = []

    def write(self, data: bytes):
        if self.broken:
            raise OSError("unplugged")
        line = data.decode().strip()
        self.received.append(line)
        if self.kind == "face":
            command = json.loads(line)["command"]
            self._out += ['{"location":"debug","message":"noise"}',
                          json.dumps({"status": "ok", "command": command})]
        elif self.kind == "drive":
            if line == "arm" and self.state != "estop":
                self.state = "armed"
            elif line == "stop" and self.state != "estop":
                self.state = "disarmed"
            self._out.append(self.state)

    def readline(self) -> bytes:
        return (self._out.pop(0) + "\n").encode() if self._out else b""

    def reset_input_buffer(self):
        self._out.clear()

    def close(self):
        pass


def fake_opener(boards: dict):
    """Ports are named after the board kind: "face", "hand", "drive"."""
    return lambda port: boards[port]
