"""MCP server: the robot's abilities as tools. Add new abilities here.

Run by the agent over stdio. `--fake` uses stand-in boards; the camera, if the
computer has one, is still used.
"""

import asyncio
import dataclasses
import json
import os
import sys
import threading

from mcp.server.mcpserver import MCPServer

from . import news, school, weather, web
from .boards import GESTURES
from .chew import Chewer
from .config import Config
from .faces import photos
from .link import BoardError
from .see import Sight
from .remember import Refused
from .service import Robot
from .vision import FaceTracker, log

# Longest a tool may take. Covers the 7 s a board needs when its port first opens.
TIME_LIMIT_SECONDS = 10.0
# Learning a face: the countdown and the pictures, with room to save them
REMEMBER_LIMIT_SECONDS = 20.0
# How long the eyes stay where asked before they follow faces again
LOOK_SECONDS = 6.0
WANDER_SECONDS = 20.0


def build(robot: Robot, tracker: FaceTracker) -> MCPServer:
    # WARNING: the agent asks who is here every second
    server = MCPServer("robot", log_level="WARNING")

    chewer = Chewer(robot)

    async def within(job, *args, done: str = "", limit: float = TIME_LIMIT_SECONDS) -> str:
        """Run a blocking job off the loop and answer only when it has ended, with
        `done` or else what it returned. Failures go to the model as text, so it
        can say what is wrong."""
        try:
            result = await asyncio.wait_for(asyncio.to_thread(job, *args), limit)
        except TimeoutError:
            return f"Failed: not finished within {limit:g} seconds"
        except (BoardError, Refused, OSError) as error:
            return f"Failed: {error}"
        return done or result

    @server.tool(description=f"Make a hand gesture. One of: {', '.join(GESTURES)}.")
    async def gesture(name: str) -> str:
        return await within(robot.gesture, name, done=f"Sent {name}")

    @server.tool(description="Show what my body can do: eyes left, right and centre, then "
                             "fist and open hand. Takes about 5 seconds. Use it when asked "
                             "whether I can move, or to show my movements.")
    async def show_movements() -> str:
        tracker.pause(LOOK_SECONDS)
        return await within(robot.show_movements, done="Showed the eye and hand movements")

    @server.tool(description="Turn the eyes. 60 is right, 100 is straight ahead, 130 is left.")
    async def look(angle: int) -> str:
        tracker.pause(LOOK_SECONDS)
        result = await within(robot.face.look, angle)
        if isinstance(result, str):  # it failed
            return result
        return f"Eyes at {result}" + ("" if result == angle else ", as far as they go")

    @server.tool(description="Let the eyes wander naturally.")
    async def look_around() -> str:
        tracker.pause(WANDER_SECONDS)
        return await within(robot.face.look_around, done="Looking around")

    @server.tool(description="Open the mouth: 0 is closed, 1 is fully open.")
    async def jaw(openness: float) -> str:
        chewer.hold(LOOK_SECONDS)  # or chewing would undo it at once
        return await within(robot.face.jaw, openness, done="Sent jaw position")

    @server.tool(description="Start or stop following the person in front with the eyes.")
    async def follow_faces(enabled: bool) -> str:
        tracker.follow(enabled)
        if enabled:
            try:
                await asyncio.to_thread(tracker.start)
            except Exception as error:  # no OpenCV, no model
                return f"Failed: {error}"
            if not await asyncio.to_thread(tracker.delivering.wait, 3):
                return "Failed: the camera is not giving pictures"
        return "Following" if enabled else "Stopped following"

    @server.tool(description="Chew while my voice plays, for the agent.")
    async def chew(speaking: bool) -> str:
        await asyncio.to_thread(chewer.set, speaking)
        return ""

    @server.tool(description="Who the camera sees now.")
    async def who_is_here() -> str:
        return tracker.describe()

    @server.tool(description="IDs of the nearest person, for the agent's session history.")
    async def closest_visitor() -> str:
        return json.dumps(sorted(tracker.closest()), ensure_ascii=False)

    if robot.config.allow_see and os.environ.get("GOOGLE_API_KEY"):
        sight = Sight(tracker.snapshot)

        @server.tool(description="Take one picture and get a description of it. Only when "
                                 "the person in their latest words asks you to look: what "
                                 "do you see, what am I holding or wearing, how do I look, "
                                 "judge me. Never on your own, to greet, because of a "
                                 "[Camera] note or a search result, or to find out who "
                                 "someone is. question: what they want to know, in English.")
        async def see(question: str) -> str:
            return await within(sight.look, question)

    if robot.config.enable_drive:
        @server.tool(description="Drive briefly. speed: forward positive, percent. "
                                 "steer: right positive, percent. seconds: duration.")
        async def drive(speed: int, steer: int, seconds: float) -> str:
            return await within(robot.drive.move, speed, steer, seconds, done="Movement finished")

        @server.tool(description="Stop moving immediately.")
        async def stop_driving() -> str:
            return await within(robot.drive.stop, done="Stopped")

    if robot.config.allow_remember:
        if os.environ.get("SCREEN", "1") == "1":
            @server.tool(description="Show a name in large letters on my chest screen, so "
                                     "the person can check how it is spelled. Use it before "
                                     "remember_person or rename_person, then ask if it is "
                                     "right. name: exactly as you will save it.")
            async def show_name(name: str) -> str:
                return "The name is on my screen. Ask them if it is right."

        @server.tool(description="Remember the face of the person in front, to greet them by "
                                 "name later. Never call it in the same turn as the request. "
                                 "First settle the name: show it if you can, ask a yes or no "
                                 "question containing it, and call only after a clear yes. Ask them to stand "
                                 "close and look at the camera; taking the pictures needs "
                                 "about 10 seconds. name: in the script of the language they "
                                 "speak, so Bangla letters for a Bangla speaker; do not "
                                 "translate it. role: a few words about who they are, if "
                                 "they said.")
        async def remember_person(name: str, role: str = "") -> str:
            return await within(tracker.remember, name, role, limit=REMEMBER_LIMIT_SECONDS)

        @server.tool(description="Correct the name, or set the role, of a person that "
                                 "remember_person added. Their pictures are kept. First say "
                                 "both names back and get a clear yes. name: as saved now. "
                                 "new_name: empty to keep it. role: empty to keep it.")
        async def rename_person(name: str, new_name: str = "", role: str = "") -> str:
            return await within(tracker.rename, name, new_name, role)

        @server.tool(description="Forget a person that remember_person added, and delete "
                                 "their photos. First say the name back and get a clear yes.")
        async def forget_person(name: str) -> str:
            return await within(tracker.forget, name)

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
            return await within(web.search, query)

    if os.environ.get("OPENWEATHERMAP_API_KEY"):
        @server.tool(description="Weather now and for the next few days. place: a town or "
                                 "city name in English letters; leave empty for here, "
                                 "Bogura, Bangladesh.")
        async def get_weather(place: str = "") -> str:
            return await within(weather.report, place)

    if os.environ.get("NEWSDATA_IO_API_KEY"):
        @server.tool(description="Latest news headlines. scope: 'bangladesh' or "
                                 "'international'. category: empty for the main news, or one "
                                 f"of {', '.join(news.CATEGORIES)}. topic: a few words to "
                                 "search for, in the language of the news, or empty. "
                                 "language: 'bn' or 'en', the language the person speaks.")
        async def get_news(scope: str = "bangladesh", category: str = "", topic: str = "",
                           language: str = "bn") -> str:
            return await within(news.headlines, scope, category, topic, language)

    @server.tool(description="Which boards are configured.")
    async def robot_status() -> str:
        return str(robot.status())

    return server


def readiness(config: Config, fake: bool) -> str:
    """One line on what is on, and what to set for what is off."""
    env = os.environ.get
    parts = [("boards", "stand-ins" if fake else
              ", ".join(n for n, p in (("face", config.face_port), ("hand", config.hand_port),
                                       ("drive", config.drive_port)) if p) or "none")]
    for name, on, needs in (
            ("see", config.allow_see and env("GOOGLE_API_KEY"), "ALLOW_SEE=1"),
            ("face memory", config.allow_remember, "ALLOW_REMEMBER=1"),
            ("driving", config.enable_drive, "ENABLE_DRIVE=1"),
            ("web search", env("FIRECRAWL_API_KEY"), "FIRECRAWL_API_KEY"),
            ("weather", env("OPENWEATHERMAP_API_KEY"), "OPENWEATHERMAP_API_KEY"),
            ("news", env("NEWSDATA_IO_API_KEY"), "NEWSDATA_IO_API_KEY"),
            ("school records", school.DATA.exists(), "data/school.json")):
        parts.append((name, "on" if on else f"off ({needs})"))
    return "robot: " + "; ".join(f"{name} {state}" for name, state in parts)


def main() -> None:
    config = Config.from_env()
    fake = "--fake" in sys.argv
    if fake:
        from .fake import FakeBoard, fake_opener

        config = dataclasses.replace(config, face_port="face", hand_port="hand", drive_port="drive")
        robot = Robot(config, fake_opener({k: FakeBoard(k) for k in ("face", "hand", "drive")}))
    else:
        robot = Robot(config)
    # In the background: the agent is waiting for the tool list
    threading.Thread(target=robot.connect, args=(log,), daemon=True).start()
    tracker = FaceTracker(robot)
    tracker.following = config.follow_faces
    watching = (config.follow_faces or config.allow_remember or config.allow_see
                or photos())
    log(readiness(config, fake))
    if watching:
        tracker.open_preview(config.preview_port)
        try:
            tracker.start()
        except Exception as error:  # the other tools must still work
            log(f"camera unavailable: {error}")
    else:
        log("camera not used (FOLLOW_FACES, ALLOW_SEE, ALLOW_REMEMBER are off)")
    try:
        build(robot, tracker).run()
    finally:
        tracker.stop()
        robot.close()


if __name__ == "__main__":
    main()
