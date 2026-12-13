"""What the screen should show, worked out from what the agent is doing.

No Pipecat or sockets here, so the unit tests run anywhere. screen.py feeds it.
Every method returns the messages to send to the screen.
"""


class ScreenState:
    def __init__(self):
        self.sleep = "awake"  # "asleep", "waking" or "awake"; stays awake with sleep mode off
        self.speaking = False
        self.waiting = False  # heard someone, the model has not answered yet
        self.tools: dict[str, str] = {}  # id -> name of the tools now running
        self.people: dict[str, str] = {}  # id -> whose name a tool is about
        self._sent = None

    @property
    def mode(self) -> str:
        if self.sleep != "awake":
            return self.sleep
        if self.speaking:
            return "speaking"
        return "thinking" if self.waiting or self.tools else "listening"

    def snapshot(self) -> dict:
        call_id = next(reversed(self.tools), None)
        return {"type": "state", "state": self.mode, "tool": self.tools.get(call_id),
                "person": self.people.get(call_id, "")}

    def _changes(self) -> list[dict]:
        now = self.snapshot()
        if now == self._sent:
            return []
        self._sent = now
        return [now]

    def set_sleep(self, state: str) -> list[dict]:
        self.sleep = state
        if state != "awake":
            self.speaking = self.waiting = False
            self.tools.clear()
            self.people.clear()
        # The last visitor's words must not stay on the screen
        cleared = [{"type": "clear"}] if state == "asleep" else []
        return cleared + self._changes()

    def set_speaking(self, speaking: bool) -> list[dict]:
        ended = self.speaking and not speaking
        self.speaking = speaking
        if speaking:
            self.waiting = False
        return ([{"type": "turn_end"}] if ended else []) + self._changes()

    def heard(self, text: str) -> list[dict]:
        self.waiting = not self.speaking
        return [{"type": "caption", "from": "user", "text": text}] + self._changes()

    def said(self, text: str) -> list[dict]:
        return [{"type": "caption", "from": "assistant", "text": text}]

    def give_up_waiting(self) -> list[dict]:
        """The model may rightly stay silent, such as to people talking together."""
        self.waiting = False
        return self._changes()

    def tool_started(self, call_id: str, name: str, arguments=None) -> list[dict]:
        self.tools[call_id] = name
        arguments = arguments or {}
        self.people[call_id] = str(arguments.get("new_name") or arguments.get("name") or "")
        return self._changes()

    def tool_ended(self, call_id: str, result: str = "") -> list[dict]:
        name = self.tools.pop(call_id, None)
        if name is None:
            return []
        ended = {"type": "tool_result", "tool": name, "result": result,
                 "person": self.people.pop(call_id, "")}
        return [ended] + self._changes()
