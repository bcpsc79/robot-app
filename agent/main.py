"""Voice agent: microphone -> speech to text -> LLM with the robot's tools -> voice.

    python3 -m agent.main [--fake]

Which services are used is set in .env (see agent/providers.py). With no
STT_PROVIDER and TTS_PROVIDER, the LLM must be a speech-to-speech service.
"""

import asyncio
import os
import sys

from mcp import StdioServerParameters
from pipecat.frames.frames import LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker, ProcessorUnusablePolicy
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.services.mcp_service import MCPClient
from pipecat.transports.local.audio import LocalAudioTransport, LocalAudioTransportParams
from pipecat.turns.user_mute import AlwaysUserMuteStrategy
from pipecat.workers.runner import WorkerRunner

from robot.config import ROOT, load_env

from . import providers
from .language import ReplyLanguage

PROMPT = """You are a school's humanoid robot. Reply in the language of the
person's latest sentence: English to an English sentence, Bangla (in Bangla
script) to a Bangla sentence. Use one or two short spoken sentences with no
symbols, emoji or lists.

You act only through your tools. To move, call the tool; never say you moved, are
moving or will move unless a tool call in this turn succeeded. If a tool fails,
say so plainly. If you have no tool for what was asked, say you cannot do it. If
you do not know a fact, say you do not know; never invent one. If you did not
understand what was said, ask the person to repeat it.
Do not drive unless someone clearly asks you to."""


async def build_pipeline(fake: bool) -> Pipeline:
    server_args = ["-m", "robot.server"] + (["--fake"] if fake else [])
    robot_tools = MCPClient(server_params=StdioServerParameters(
        command=sys.executable, args=server_args, cwd=str(ROOT), env=dict(os.environ)))
    tools = await robot_tools.tools()

    stt = providers.build("STT") if providers.provider("STT") else None
    # A speech-to-speech service opens its session before the context arrives,
    # so it has to be given the tools when it is created.
    llm = providers.build("LLM", args=None if stt else {"tools": tools},
                          system_instruction=PROMPT)
    tts = providers.build("TTS") if providers.provider("TTS") else None

    transport = LocalAudioTransport(LocalAudioTransportParams(
        audio_in_enabled=True, audio_out_enabled=True))
    # Without echo cancellation the robot would hear and answer itself.
    mute = os.environ.get("MUTE_WHILE_SPEAKING", "1") == "1"
    user, assistant = LLMContextAggregatorPair(
        LLMContext(tools=tools) if stt else LLMContext(),
        user_params=LLMUserAggregatorParams(
            user_mute_strategies=[AlwaysUserMuteStrategy()] if mute else []),
    )

    stages = [transport.input(), stt, user, llm,
              ReplyLanguage() if tts else None, tts, transport.output(), assistant]
    return Pipeline([stage for stage in stages if stage])


async def main() -> None:
    load_env()
    worker = PipelineWorker(
        await build_pipeline("--fake" in sys.argv),
        idle_timeout_secs=None,  # a robot waits as long as it takes
        processor_unusable_policy=ProcessorUnusablePolicy.END,  # exit; systemd restarts
    )
    runner = WorkerRunner(handle_sigint=True)
    await runner.add_workers(worker)
    if not providers.provider("STT"):
        # A speech-to-speech service ignores audio until it has been given the context.
        await worker.queue_frames([LLMRunFrame()])
    await runner.run()


if __name__ == "__main__":
    asyncio.run(main())
