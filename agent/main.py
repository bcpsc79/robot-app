"""Voice agent: microphone -> Gemini Live -> speaker, with the robot's tools.

    python3 -m agent.main [--fake]
"""

import asyncio
import os
import sys

from mcp import StdioServerParameters
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker, ProcessorUnusablePolicy
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair
from pipecat.services.google.gemini_live.llm import GeminiLiveLLMService
from pipecat.services.mcp_service import MCPClient
from pipecat.transports.local.audio import LocalAudioTransport, LocalAudioTransportParams
from pipecat.workers.runner import WorkerRunner

from robot.config import ROOT, load_env

PROMPT = """You are a school's humanoid robot. Reply in the speaker's language,
Bangla or English, in one or two short spoken sentences with no symbols or lists.
Use tools to move. Never claim you moved unless the tool succeeded.
Do not drive unless someone clearly asks you to."""


async def main() -> None:
    load_env()
    server_args = ["-m", "robot.server"] + (["--fake"] if "--fake" in sys.argv else [])
    robot_tools = MCPClient(server_params=StdioServerParameters(
        command=sys.executable, args=server_args, cwd=str(ROOT), env=dict(os.environ)))

    llm = GeminiLiveLLMService(
        api_key=os.environ["GOOGLE_API_KEY"],
        settings=GeminiLiveLLMService.Settings(
            model=os.environ.get("GEMINI_MODEL", "models/gemini-3.8-live"),
            voice=os.environ.get("GEMINI_VOICE", "Aoede"),
            system_instruction=PROMPT,
        ),
    )
    transport = LocalAudioTransport(LocalAudioTransportParams(
        audio_in_enabled=True, audio_out_enabled=True))
    user, assistant = LLMContextAggregatorPair(LLMContext(tools=await robot_tools.tools()))

    worker = PipelineWorker(
        Pipeline([transport.input(), user, llm, transport.output(), assistant]),
        idle_timeout_secs=None,  # a robot waits as long as it takes
        processor_unusable_policy=ProcessorUnusablePolicy.END,  # exit; systemd restarts
    )
    runner = WorkerRunner(handle_sigint=True)
    await runner.add_workers(worker)
    await runner.run()


if __name__ == "__main__":
    asyncio.run(main())
