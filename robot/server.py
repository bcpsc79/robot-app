"""MCP server: the robot's abilities as tools. Add new abilities here.

Run by the agent over stdio. `--fake` uses stand-in boards.
"""

import asyncio
import dataclasses
import os
import sys

from mcp.server.mcpserver import MCPServer

from . import news, school, weather, web
from .boards import GESTURES
from .config import Config
from .faces import photos
from .link import BoardError
from .remember import Refused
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

    async def fetch(job, *args) -> str:
        """A slow lookup, off the loop, with the same time limit."""
        try:
            return await asyncio.wait_for(asyncio.to_thread(job, *args), TIME_LIMIT_SECONDS)
        except TimeoutError:
            return f"Failed: not finished within {TIME_LIMIT_SECONDS:g} seconds"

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

    if robot.config.allow_remember:
        async def camera_job(job, *args) -> str:
            try:
                return await asyncio.wait_for(asyncio.to_thread(job, *args), TIME_LIMIT_SECONDS)
            except TimeoutError:
                return f"Failed: not finished within {TIME_LIMIT_SECONDS:g} seconds"
            except (Refused, OSError) as error:
                return f"Failed: {error}"

        @server.tool(description="Remember the face of the person in front, to greet them by "
                                 "name later. Never call it in the same turn as the request. "
                                 "First ask a yes or no question that contains the name, such "
                                 "as 'Your name is Rima, is that right?', and call only after "
                                 "a clear yes; also ask them to stand close and look at you. "
                                 "name: in the script of the language they speak, so Bangla "
                                 "letters for a Bangla speaker; do not translate it. role: a "
                                 "few words about who they are, if they said.")
        async def remember_person(name: str, role: str = "") -> str:
            return await camera_job(tracker.remember, name, role)

        @server.tool(description="Forget a person that remember_person added, and delete "
                                 "their photos. First say the name back and get a clear yes.")
        async def forget_person(name: str) -> str:
            return await camera_job(tracker.forget, name)

    @server.tool(description="Search the school's records: staff, committee, contacts and "
                             "the robot's team. query: a few words in English, such as a "
                             "name or a job title.")
    async def school_search(query: str) -> str:
        return school.answer(query)

    if os.environ.get("FIRECRAWL_API_KEY"):
        @server.tool(description="Search the internet, for current events or facts you do not "
                                 "know. Not for this school's people: use school_search. Never "
                                 "put a visitor's name or private details in the query.")
        async def web_search(query: str) -> str:
            return await fetch(web.search, query)

    if os.environ.get("OPENWEATHERMAP_API_KEY"):
        @server.tool(description="Weather now and for the next few days. place: a town or "
                                 "city name in English letters; leave empty for here, "
                                 "Bogura, Bangladesh.")
        async def get_weather(place: str = "") -> str:
            return await fetch(weather.report, place)

    if os.environ.get("NEWSDATA_IO_API_KEY"):
        @server.tool(description="Latest news headlines. scope: 'bangladesh' or "
                                 "'international'. category: empty for the main news, or one "
                                 f"of {', '.join(news.CATEGORIES)}. topic: a few words to "
                                 "search for, in the language of the news, or empty. "
                                 "language: 'bn' or 'en', the language the person speaks.")
        async def get_news(scope: str = "bangladesh", category: str = "", topic: str = "",
                           language: str = "bn") -> str:
            return await fetch(news.headlines, scope, category, topic, language)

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
    watching = config.follow_faces or config.allow_remember or photos()
    if watching and "--fake" not in sys.argv:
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
