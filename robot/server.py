"""MCP server: the robot's abilities as tools. Add new abilities here.

Run by the agent over stdio. `--fake` uses stand-in boards.
"""

import asyncio
import dataclasses
import sys

from mcp.server.mcpserver import MCPServer

from .boards import GESTURES
from .config import Config
from .faces import photos
from .link import BoardError
from .service import Robot
from .vision import FaceTracker, log

# Longest a tool may take. Covers the 7 s a board needs when its port first opens.
TIME_LIMIT_SECONDS = 10.0


def build(robot: Robot, tracker: FaceTracker) -> MCPServer:
    # WARNING: the agent asks who is here every second
    server = MCPServer("robot", log_level="WARNING")

    async def run(action, *args, done: str) -> str:
        """Answer only when the action has ended. Report failures to the model
        as text, so it can say what is wrong."""
        try:
            await asyncio.wait_for(asyncio.to_thread(action, *args), TIME_LIMIT_SECONDS)
        except TimeoutError:
            return f"Failed: not finished within {TIME_LIMIT_SECONDS:g} seconds"
        except BoardError as error:
            return f"Failed: {error}"
        return done

    @server.tool(description=f"Make a hand gesture. One of: {', '.join(GESTURES)}.")
    async def gesture(name: str) -> str:
        return await run(robot.gesture, name, done=f"Sent {name}")

    @server.tool(description="Turn the eyes. 60 is right, 100 is straight ahead, 130 is left.")
    async def look(angle: int) -> str:
        tracker.following = False
        return await run(robot.face.look, angle, done="Looking there")

    @server.tool(description="Let the eyes wander naturally.")
    async def look_around() -> str:
        tracker.following = False
        return await run(robot.face.look_around, done="Looking around")

    @server.tool(description="Open the mouth: 0 is closed, 1 is fully open.")
    async def jaw(openness: float) -> str:
        return await run(robot.face.jaw, openness, done="Sent jaw position")

    @server.tool(description="Start or stop following the person in front with the eyes.")
    async def follow_faces(enabled: bool) -> str:
        tracker.following = enabled
        if enabled:
            try:
                await asyncio.to_thread(tracker.start)
            except Exception as error:  # no OpenCV, no model
                return f"Failed: {error}"
        return "Following" if enabled else "Stopped following"

    @server.tool(description="Who the camera sees now.")
    async def who_is_here() -> str:
        return tracker.describe()

    if robot.config.enable_drive:
        @server.tool(description="Drive briefly. speed: forward positive, percent. "
                                 "steer: right positive, percent. seconds: duration.")
        async def drive(speed: int, steer: int, seconds: float) -> str:
            return await run(robot.drive.move, speed, steer, seconds, done="Movement finished")

        @server.tool(description="Stop moving immediately.")
        async def stop_driving() -> str:
            return await run(robot.drive.stop, done="Stopped")

    @server.tool(description="Which boards are configured.")
    async def robot_status() -> str:
        return str(robot.status())

    return server


def main() -> None:
    config = Config.from_env()
    if "--fake" in sys.argv:
        from .fake import FakeBoard, fake_opener

        config = dataclasses.replace(config, face_port="face", hand_port="hand", drive_port="drive")
        robot = Robot(config, fake_opener({k: FakeBoard(k) for k in ("face", "hand", "drive")}))
    else:
        robot = Robot(config)
    tracker = FaceTracker(robot)
    tracker.following = config.follow_faces
    if (config.follow_faces or photos()) and "--fake" not in sys.argv:
        try:
            tracker.start()
        except Exception as error:  # the other tools must still work
            log(f"face following unavailable: {error}")
    try:
        build(robot, tracker).run()
    finally:
        tracker.stop()
        robot.close()


if __name__ == "__main__":
    main()
