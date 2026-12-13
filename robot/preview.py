"""The camera for the chest screen, on this computer only.

/camera is a video stream (MJPEG). /faces gives the boxes around faces as they
change, and how far remembering someone has got. /shot/N is the
Nth picture just taken of them, kept in memory only for a short while.
Nothing is encoded or sent unless the screen is watching.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

QUALITY = 75  # JPEG
WAIT = 5.0    # seconds without a new picture before looking whether the screen left
KEEP = 10.0   # seconds the pictures stay after remembering, for the screen to show


class Preview:
    def __init__(self, port: int, fps: float = 12.0):
        self.viewers = 0
        self.capture = {"wanted": 0, "countdown": 0, "hint": "", "name": ""}  # remembering a face
        self.images: list[bytes] = []
        self._forget = None
        self._gap = 1.0 / fps
        self._new = threading.Condition()
        self._count, self._frame, self._faces = 0, None, []
        self._next = 0.0
        self._server = ThreadingHTTPServer(("127.0.0.1", port), _handler(self))
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def start_capture(self, wanted: int, name: str = "") -> None:
        if self._forget:
            self._forget.cancel()
        self.images = []
        self.capture = {"wanted": wanted, "countdown": 0, "hint": "", "name": name}

    def end_capture(self) -> None:
        self._forget = threading.Timer(KEEP, self.images.clear)
        self._forget.daemon = True
        self._forget.start()

    def publish(self, frame, faces, now: float) -> None:
        """Called for every camera frame; `faces` are x, y, w, h in pixels."""
        if not self.viewers or now < self._next:
            return
        self._next = now + self._gap
        height, width = frame.shape[:2]
        boxes = [[x / width, y / height, w / width, h / height] for x, y, w, h in faces]
        with self._new:
            self._count, self._frame, self._faces = self._count + 1, frame.copy(), boxes
            self._new.notify_all()

    def wait(self, after: int):
        """(number, frame, faces) newer than `after`, or None after WAIT seconds."""
        with self._new:
            if not self._new.wait_for(lambda: self._count > after, WAIT):
                return None
            return self._count, self._frame, self._faces

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def _jpeg(frame) -> bytes:
    import cv2  # optional, like the rest of the vision

    return cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, QUALITY])[1].tobytes()


def _handler(preview):
    kinds = {
        "/camera": ("multipart/x-mixed-replace; boundary=frame",
                    lambda frame, faces: _part(_jpeg(frame))),
        "/faces": ("text/event-stream",
                   lambda frame, faces: _event(preview, faces)),
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.partition("?")[0]
            if path.startswith("/shot/"):
                self._shot(path.removeprefix("/shot/"))
                return
            if path not in kinds:
                self.send_error(404)
                return
            content_type, encode = kinds[path]
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "null")
            self.end_headers()
            preview.viewers += 1
            seen = 0
            try:
                while True:
                    if latest := preview.wait(seen):
                        seen, frame, faces = latest
                        self.wfile.write(encode(frame, faces))
                    elif content_type == "text/event-stream":
                        self.wfile.write(b": still here\n\n")
            except OSError:
                pass  # the screen closed the connection
            finally:
                preview.viewers -= 1

        def _shot(self, number):
            images = list(preview.images)
            if not number.isdecimal() or int(number) >= len(images):
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(images[int(number)])

        def log_message(self, *args):
            pass  # stdout belongs to MCP

    return Handler


def _event(preview, faces) -> bytes:
    data = {"faces": faces, "shots": len(preview.images),
            **preview.capture}
    return f"data: {json.dumps(data)}\n\n".encode()


def _part(jpeg: bytes) -> bytes:
    return (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
            + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
