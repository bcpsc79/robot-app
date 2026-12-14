"""One line-based serial connection to one board."""

import threading
import time
from typing import Callable, Optional

BAUD = 115200


class BoardError(Exception):
    """A board is missing, unplugged, silent or refused a command."""


def open_serial(port: str):
    """Open a NodeMCU port and wait out the reset that opening it can cause."""
    import serial  # imported here so tests run without pyserial

    handle = serial.Serial()
    handle.port, handle.baudrate = port, BAUD
    handle.timeout, handle.write_timeout = 0.1, 1.0
    handle.dtr = handle.rts = False
    handle.open()
    time.sleep(7.0)  # the face sketch answers about 6 s after a reset
    return handle


class Link:
    """Thread-safe request/reply. Reopens the port after a failure."""

    def __init__(self, name: str, port: str, opener: Callable = open_serial):
        self.name = name
        self.port = port
        self._opener = opener
        self._handle = None
        self._lock = threading.Lock()

    def send(
        self,
        line: str,
        reply: Optional[Callable[[str], Optional[str]]] = None,
        timeout: float = 1.0,
        retries: int = 0,
    ) -> Optional[str]:
        """Write a line. If `reply` is given, wait for a line it accepts.

        `reply` returns None for lines to skip (debug output), and a string
        for the answer. Only set `retries` for commands safe to repeat.
        """
        if not self.port:
            raise BoardError(f"{self.name} board is not configured")
        with self._lock:
            for attempt in range(retries + 1):
                try:
                    return self._exchange(line, reply, timeout)
                # TimeoutError is a subclass of OSError, so it must come first.
                # A slow board keeps its port: reopening would reset it.
                except TimeoutError as error:
                    if attempt == retries:
                        raise BoardError(f"{self.name} board did not reply to {line!r}") from error
                except OSError as error:  # SerialException is an OSError
                    self._drop()
                    if attempt == retries:
                        raise BoardError(f"{self.name} board unavailable: {error}") from error

    def open(self) -> None:
        """Open the port now, so the first command does not wait for it."""
        with self._lock:
            try:
                self._open()
            except OSError as error:
                raise BoardError(f"{self.name} board unavailable: {error}") from error

    def _open(self):
        if self._handle is None:
            self._handle = self._opener(self.port)

    def _exchange(self, line, reply, timeout):
        self._open()
        self._handle.reset_input_buffer()  # discard old debug output
        self._handle.write((line + "\n").encode())
        if reply is None:
            return None
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = self._handle.readline()
            if raw:
                answer = reply(raw.decode(errors="replace").strip())
                if answer is not None:
                    return answer
        raise TimeoutError

    def _drop(self):
        if self._handle is not None:
            try:
                self._handle.close()
            except OSError:
                pass
            self._handle = None

    def close(self):
        with self._lock:
            self._drop()
