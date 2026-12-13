"""See the chest screen with a real camera and the real face saving.

    PYTHONPATH=deps python3 -m test.hardware.screen      (PowerShell: see README)

No robot, microphone or API key needed; the boards are stand-ins. Faces go to a
temporary folder that is deleted on Ctrl+C. Build the screen first.
"""

import asyncio
import os
import tempfile
from pathlib import Path

from agent.screen import Screen
from robot.config import Config
from robot.fake import FakeBoard, fake_opener
from robot.service import Robot
from robot.vision import FaceTracker

PAUSE = 5.0  # seconds between rounds


async def step(screen, call, tool, arguments, job=None):
    """What the agent would tell the screen while the model uses a tool."""
    screen.send(screen.state.tool_started(call, tool, arguments))
    result = "shown"
    if job:
        try:
            result = await asyncio.to_thread(*job)
        except Exception as error:  # nobody there, too far away
            result = f"Failed: {error}"
        print(result, flush=True)
    screen.send(screen.state.tool_ended(call, result))
    await asyncio.sleep(PAUSE)
    return result


async def rounds(screen, tracker, folder):
    await asyncio.to_thread(tracker.delivering.wait)  # a laptop camera opens slowly
    await asyncio.sleep(PAUSE)  # the app opens
    number = 0
    while True:
        number += 1
        await step(screen, f"show{number}", "show_name", {"name": "Demo"})
        result = await step(screen, f"save{number}", "remember_person", {"name": "Demo"},
                            (tracker.remember, "Demo", "", folder))
        if not result.startswith("Failed"):
            await step(screen, f"name{number}", "rename_person",
                       {"name": "Demo", "new_name": "Rahim"},
                       (tracker.rename, "Demo", "Rahim", "", folder))
            await step(screen, f"gone{number}", "forget_person", {"name": "Rahim"},
                       (tracker.forget, "Rahim", folder))


async def main():
    config = Config.from_env()
    config = Config(face_port="face", camera=config.camera, allow_remember=True)
    robot = Robot(config, fake_opener({"face": FakeBoard("face")}))
    tracker = FaceTracker(robot)
    tracker.following = False
    tracker.open_preview(config.preview_port)
    tracker.start()
    screen = Screen()
    os.environ["SCREEN"] = "1"
    with tempfile.TemporaryDirectory() as folder:
        try:
            await asyncio.gather(screen.run(), rounds(screen, tracker, Path(folder)))
        finally:
            tracker.stop()
            robot.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
