"""Check the robot can run, then run it and start it again whenever it stops.

Used by start.sh. Standard library only, so it works when deps/ is broken.
"""

import fcntl
import logging
import os
import re
import signal
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from robot.config import Config, load_env  # noqa: E402  (needs only the standard library)

LOGS = ROOT / "logs"
LOCK = LOGS / "robot.lock"
FRAME_RATE = re.compile(r"^\d+ fps, ")  # printed every second by the camera
MODULES = ("agent.main", "robot.server", "cv2", "pyaudio", "serial", "openwakeword")
STOP_SECONDS = 20
FIRST_WAIT, LONGEST_WAIT = 5, 60  # seconds before starting again


def environment() -> dict:
    env = dict(os.environ, PYTHONPATH=str(ROOT / "deps"), PYTHONUNBUFFERED="1")
    env.setdefault("LOGURU_LEVEL", "INFO")  # DEBUG logs everything said
    return env


def problems() -> list[str]:
    """What would stop the robot from starting."""
    found = []
    if not os.environ.get("GOOGLE_API_KEY"):
        found.append("GOOGLE_API_KEY is empty: set it in .env")
    test = subprocess.run([sys.executable, "-c", "import " + ", ".join(MODULES)], cwd=ROOT,
                          env=environment(), capture_output=True, text=True)
    if test.returncode:
        why = (test.stderr.strip().splitlines() or ["unknown"])[-1]
        found.append(f"cannot load the program: {why}\n"
                     "  try: sudo apt install python3-opencv portaudio19-dev, then "
                     "rm -rf deps and run ./start.sh again")
    return found


def warnings() -> list[str]:
    config, found = Config.from_env(), []
    for name, port in (("face", config.face_port), ("hand", config.hand_port),
                       ("drive", config.drive_port)):
        if port and not os.path.exists(port):
            found.append(f"the {name} board is not plugged in")
    if os.environ.get("SCREEN", "1") == "1" and not (ROOT / "ui" / "dist" / "index.html").exists():
        found.append("the chest screen is not built (is Node.js 22 installed?)")
    return found


def screen_program() -> str | None:
    package = ROOT / "ui" / "node_modules" / "electron"
    try:
        return str(package / "dist" / (package / "path.txt").read_text().strip())
    except OSError:
        return None


def open_screen() -> None:
    """Open the chest screen at once; it says "Starting" until the robot is up.
    The agent's own try to open it then finds it already there."""
    program = screen_program()
    built = (ROOT / "ui" / "dist" / "index.html").exists()
    if os.environ.get("SCREEN", "1") == "1" and program and built:
        subprocess.Popen([program, str(ROOT / "ui")], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)


def close_screens() -> None:
    program, ui = screen_program(), str(ROOT / "ui")
    if not program:
        return
    for entry in Path("/proc").iterdir():
        try:
            # Electron rewrites its command line, so go by the program file
            if os.readlink(entry / "exe") != os.path.realpath(program):
                continue
            line = (entry / "cmdline").read_bytes().replace(b"\0", b" ").strip()
            if line.endswith(os.fsencode(f" {ui}")):  # not its helper processes
                os.kill(int(entry.name), signal.SIGTERM)
        except (OSError, ValueError):
            pass  # not a process, not ours to read, or gone already


def tell(text: str) -> None:
    """A message box, for someone who started the robot with a click."""
    if not sys.stdout.isatty() and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        try:
            subprocess.Popen(["zenity", "--error", "--no-markup", "--title=Robot",
                              f"--text={text}"], start_new_session=True)
        except OSError:
            pass  # no zenity: the text is still printed


def logger() -> logging.Logger:
    log = logging.getLogger("robot")
    log.setLevel(logging.INFO)
    to_file = RotatingFileHandler(LOGS / "robot.log", maxBytes=5_000_000, backupCount=3,
                                  encoding="utf-8")
    to_file.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(to_file)
    log.addHandler(logging.StreamHandler(sys.stdout))
    return log


class Stop(Exception):
    pass


def stop_asked(*_):
    raise Stop


def end(child: subprocess.Popen) -> None:
    """Ask the agent to shut down as Ctrl+C would, then make sure nothing is left."""
    if child.poll() is None:
        child.send_signal(signal.SIGINT)
        try:
            child.wait(STOP_SECONDS)
        except subprocess.TimeoutExpired:
            pass
    try:  # its own process group: the screen app would otherwise live on
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    child.wait()


def run(command=None) -> None:
    log = logger()
    for sign in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sign, stop_asked)
    command = command or [sys.executable, "-m", "agent.main"]
    wait, child = FIRST_WAIT, None
    try:
        while True:
            started = time.monotonic()
            child = subprocess.Popen(command, cwd=ROOT, env=environment(), text=True,
                                     errors="replace", start_new_session=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            for line in child.stdout:
                if not FRAME_RATE.match(line):
                    log.info(line.rstrip())
            code = child.wait()
            end(child)
            if time.monotonic() - started > LONGEST_WAIT:
                wait = FIRST_WAIT
            log.info(f"the robot stopped (code {code}); starting again in {wait} s")
            time.sleep(wait)
            wait = min(wait * 2, LONGEST_WAIT)
    except Stop:
        log.info("stopping")
        for sign in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sign, signal.SIG_IGN)  # let it finish shutting down
        if child:
            end(child)
        close_screens()


def main(action: str = "run") -> int:
    load_env()
    LOGS.mkdir(exist_ok=True)
    lock = LOCK.open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        running = False
    except BlockingIOError:
        running = True

    if action == "stop":
        if not running:
            print("The robot is not running.")
            return 0
        lock.seek(0)
        os.kill(int(lock.read()), signal.SIGTERM)
        fcntl.flock(lock, fcntl.LOCK_EX)  # returns once it has gone
        print("Stopped.")
        return 0

    if action == "run":
        open_screen()
        if running:
            print("The robot is already running. ./start.sh stop ends it.")
            return 0

    found = problems()
    for text in found:
        print(f"PROBLEM: {text}")
    for text in warnings():
        print(f"warning: {text}")
    if found:
        if action == "run":
            close_screens()
            tell("The robot cannot start.\n\n" + "\n".join(found))
        return 1
    if action == "check":
        print("Ready.")
        return 0
    lock.truncate(0)
    lock.write(str(os.getpid()))
    lock.flush()
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
