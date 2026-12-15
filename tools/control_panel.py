"""A window to move the eyes, hand and jaw by hand, laid out like the face board's
own web page (firmware/face/face.ino).

    python3 tools/control_panel.py [--fake]

It holds the robot's lock, so it cannot run beside the robot, and starting the
robot closes it.
"""

import dataclasses
import fcntl
import os
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from robot.config import ROOT, Config, load_env  # noqa: E402
from robot.link import BoardError  # noqa: E402
from robot.service import Robot  # noqa: E402

BLACK, GREEN, DARK, YELLOW, RED = "#0d1117", "#00ff00", "#00aa00", "#ffff00", "#cc0000"
FONT = ("Courier", 11, "bold")

HAND = (
    (("OPEN", "open"), ("FIST", "fist"), ("LIKE", "like"), ("PEACE", "peace")),
    (("OK", "ok"), ("POINT", "point"), ("SHAKE", "handshake"), ("THUMB UP", "thumbsup")),
    (("1", "number1"), ("2", "number2"), ("3", "number3"), ("4", "number4"), ("5", "number5")),
    (("THUMB DN", "thumbsdown"), ("PINCH", "pinch"), ("PINKY UP", "pinkyup"),
     ("PINKY+RING", "pinkyringup")),
    (("GIMME", "gimme"), ("I LOVE U", "iloveyou"), ("SWAG", "swag"), ("STOP", "stop")),
)


def take_lock():
    """The lock deploy/supervise.py uses, with our process ID in it so that
    starting or stopping the robot closes this window. None if it is taken."""
    (ROOT / "logs").mkdir(exist_ok=True)
    lock = (ROOT / "logs" / "robot.lock").open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return None
    lock.truncate(0)
    lock.write(str(os.getpid()))
    lock.flush()
    return lock


class Panel:
    def __init__(self, window: tk.Tk, robot: Robot):
        self.window, self.robot = window, robot
        self.jobs: queue.Queue = queue.Queue()
        self.results: queue.Queue = queue.Queue()
        self.status = tk.StringVar(value="Starting the board, about 10 seconds...")
        window.title("Robot Control")
        window.configure(bg=BLACK, padx=12, pady=8)
        tk.Label(window, textvariable=self.status, bg=BLACK, fg=YELLOW, font=FONT).pack()

        eyes = self.section("EYE CONTROL   60 = right, 100 = center, 130 = left")
        self.row(eyes, (("AUTO", self.send("EYE:AUTO")),
                        ("SCAN", self.send("EYE:CIRCUMSTANCES")),
                        ("DEMO", self.do("demo", robot.show_movements))))
        self.slider(eyes, 60, 130, 100, lambda v: self.do(f"eyes {v}", robot.face.look, v))

        hand = self.section("HAND CONTROL")
        for items in HAND:
            self.row(hand, [(label, self.send(f"HAND:{name}")) for label, name in items])

        jaw = self.section("JAW CONTROL   slide: 0 = closed, 100 = open")
        self.row(jaw, [(name, self.send(f"JAW:{name}"))
                       for name in ("OPEN", "CLOSE", "TALK", "YAWN", "CHEW")])
        self.row(jaw, (("STOP", self.send("JAW:STOP")),), RED)
        self.slider(jaw, 0, 100, 0,
                    lambda v: self.do(f"jaw {v}%", robot.face.jaw, v / 100))

        threading.Thread(target=self.work, daemon=True).start()
        self.do("ready", robot.connect, self.results.put)()
        window.after(100, self.show)

    def section(self, title: str) -> tk.LabelFrame:
        frame = tk.LabelFrame(self.window, text=title, bg=BLACK, fg=GREEN, font=FONT,
                              padx=6, pady=4)
        frame.pack(fill="x", pady=4)
        return frame

    def row(self, parent, buttons, colour: str = DARK) -> None:
        line = tk.Frame(parent, bg=BLACK)
        line.pack(fill="x")
        for label, press in buttons:
            tk.Button(line, text=label, command=press, font=FONT, bg=colour,
                      activebackground=GREEN, width=6, pady=4).pack(
                          side="left", expand=True, fill="x", padx=2, pady=2)

    def slider(self, parent, low, high, start, action) -> None:
        scale = tk.Scale(parent, from_=low, to=high, orient="horizontal", bg=BLACK,
                         fg=YELLOW, troughcolor="black", highlightthickness=0, font=FONT)
        scale.set(start)
        scale.pack(fill="x")
        # Send where it is let go, not every step on the way
        scale.bind("<ButtonRelease-1>", lambda _: action(scale.get())())

    def send(self, command: str):
        return self.do(command, self.robot.face.command, command)

    def do(self, name: str, job, *args):
        """A button press: run `job` off the window's thread, one at a time."""
        return lambda: self.jobs.put((name, job, args))

    def work(self) -> None:
        while True:
            name, job, args = self.jobs.get()
            try:
                job(*args)
                self.results.put(f"{name}: ok")
            except (BoardError, OSError) as error:
                self.results.put(f"FAILED: {error}")

    def show(self) -> None:
        while not self.results.empty():
            self.status.set(self.results.get())
        self.window.after(100, self.show)


def main() -> None:
    load_env()
    window = tk.Tk()
    lock = take_lock()
    if lock is None:
        window.withdraw()
        messagebox.showinfo("Robot Control", "The robot is running.\n\nPress Stop Robot "
                                             "first, then open Robot Control again.")
        return
    config, extra = Config.from_env(), ()
    if "--fake" in sys.argv:
        from robot.fake import FakeBoard, fake_opener

        config = Config(face_port="face")
        extra = (fake_opener({"face": FakeBoard("face")}),)
    elif not config.face_port:
        window.withdraw()
        messagebox.showerror("Robot Control", "FACE_PORT is not set in .env.")
        return
    # Only the face board: it moves the eyes and jaw, and relays to the hand
    config = dataclasses.replace(config, hand_port="", drive_port="")
    robot = Robot(config, *extra)
    Panel(window, robot)
    window.mainloop()
    robot.close()


if __name__ == "__main__":
    main()
