"""Sleep mode: while asleep the microphone goes only to the wake word.

No Pipecat here, so the unit tests run anywhere. gate.py plugs it into the pipeline.
"""

import time
from collections import deque

ASLEEP, WAKING, AWAKE = "asleep", "waking", "awake"

KEEP_SECONDS = 2.0       # audio before the wake word was noticed that is kept
TAIL_SECONDS = 0.3       # still the end of "Hey Robot", not a new word
GREET_AFTER = 0.8        # no words by now = only the wake word was said
BYE_SECONDS = 2.0        # quiet after "go to sleep" before sleeping
BYTES_PER_SECOND = 32000  # 16 kHz, 16 bit, mono


class Sleeper:
    """wake_word: heard(audio) -> bool, reset()
    talking: async (audio) -> bool, is someone speaking?
    brain: async wake() -> bool, async sleep(), and `lost`
    send: async (frame), passes microphone audio on to the model
    greet: async () -> seconds, says "Yes?"
    """

    def __init__(self, wake_word, talking, brain, send, greet, timeout: float = 25.0,
                 unanswered: float = 45.0, clock=time.monotonic, start_task=None, log=lambda message: None):
        self.wake_word, self.talking, self.brain = wake_word, talking, brain
        self.send, self.greet = send, greet
        self.timeout, self.clock, self.start_task, self.log = timeout, clock, start_task, log
        self.unanswered = unanswered  # longest the robot stays awake without replying
        self.on_change = lambda state: None  # for the screen
        self.on_offline = lambda: None
        self.on_sleep = lambda why: None  # for the history
        self._state = ASLEEP
        self.bot_speaking = False
        self.tools: set[str] = set()  # ids of the tools now running
        self._before = deque()        # the last KEEP_SECONDS of audio
        self._before_bytes = 0

    @property
    def state(self) -> str:
        return self._state

    @state.setter
    def state(self, value: str) -> None:
        self._state = value
        self.on_change(value)

    def wake_now(self) -> None:
        """Wake without the wake word: someone touched the screen."""
        if self.state == ASLEEP:
            self._start_waking()

    @property
    def awake(self) -> bool:
        return self.state == AWAKE

    def request_sleep(self, why: str = "asked") -> None:
        self._bye = why

    async def audio(self, frame) -> None:
        """Every microphone frame comes here."""
        if self.state == ASLEEP:
            self._keep(frame)
            if self.wake_word.heard(frame.audio):
                self._start_waking()
        elif self.state == WAKING:
            await self._waking(frame)
        else:
            await self._awake(frame)

    def _keep(self, frame) -> None:
        self._before.append(frame)
        self._before_bytes += len(frame.audio)
        while self._before_bytes > KEEP_SECONDS * BYTES_PER_SECOND:
            self._before_bytes -= len(self._before.popleft().audio)

    def _start_waking(self) -> None:
        score = getattr(self.wake_word, "score", 0)  # none when woken by touch
        self.log(f"woken, wake word score {score:.2f}" if score else "woken")
        self.state = WAKING
        self._woke_at = self.clock()
        self._held = list(self._before)
        self._spoke = False
        self._connecting = self.start_task(self.brain.wake())

    async def _waking(self, frame) -> None:
        self._held.append(frame)
        since = self.clock() - self._woke_at
        if await self.talking(frame.audio) and since > TAIL_SECONDS:
            self._spoke = True
        if not self._connecting.done():
            return
        if not self._connecting.result():
            self.log("could not connect, asleep again")
            self.on_offline()
            await self._sleep()
        elif since >= GREET_AFTER:
            await self._wake()

    async def _wake(self) -> None:
        self.state = AWAKE
        self._bye = ""
        self._last = self._replied = self.clock()
        self._deaf_until = 0.0
        held, self._held = self._held, []
        if self._spoke:  # they went straight on: send all of it
            for frame in held:
                await self.send(frame)
        else:  # ignore the microphone while "Yes?" plays
            self._deaf_until = self.clock() + await self.greet()

    async def _awake(self, frame) -> None:
        now = self.clock()
        if self.brain.lost:
            self.log("connection lost, asleep")
            self.on_offline()
            await self._sleep("offline")
            return
        if now < self._deaf_until:
            self._last = now
            return
        talking = await self.talking(frame.audio)
        busy = self.bot_speaking or bool(self.tools)
        if busy:
            self._replied = now
        if busy or (talking and not self._bye):
            self._last = now
        if not busy and now - self._last >= (BYE_SECONDS if self._bye else self.timeout):
            await self._sleep(self._bye or "silence")
            return
        if now - self._replied >= self.unanswered:  # talk that is not for the robot
            await self._sleep(self._bye or "chatter")
            return
        await self.send(frame)

    async def _sleep(self, why: str = "") -> None:
        """why is empty if it never got as far as being awake."""
        if why:
            self.on_sleep(why)
        self.state = ASLEEP
        self.log("asleep, say 'Hey Robot'")
        self.bot_speaking = False
        self.tools.clear()
        self._before.clear()
        self._before_bytes = 0
        self.wake_word.reset()  # or it hears the old "Hey Robot" again
        await self.brain.sleep()
