"""Build the speech services from the environment, so any of them can be swapped.

For each stage (STT, LLM, TTS):

    <STAGE>_PROVIDER  a short name from PROVIDERS, or "package.module:ClassName"
                      for any other Pipecat service
    <STAGE>_MODEL     model name; empty uses Pipecat's default
    <STAGE>_OPTIONS   JSON object of further settings for that service
    <STAGE>_ARGS      JSON object of constructor arguments for that service
    <STAGE>_API_KEY   key; falls back to the provider's usual variable
    TTS_VOICE         voice name or ID

Services are imported only when chosen.
"""

import importlib
import json
import os

# name -> (class, usual key variable)
PROVIDERS = {
    "STT": {
        "gemini": ("pipecat.services.google.gemini_live.stt:GeminiSTTService", "GOOGLE_API_KEY"),
        "cartesia": ("pipecat.services.cartesia.stt:CartesiaSTTService", "CARTESIA_API_KEY"),
        "deepgram": ("pipecat.services.deepgram.stt:DeepgramSTTService", "DEEPGRAM_API_KEY"),
    },
    "LLM": {
        "gemini": ("pipecat.services.google.llm:GoogleLLMService", "GOOGLE_API_KEY"),
        # Speech to speech: leave STT_PROVIDER and TTS_PROVIDER empty.
        "gemini-live": ("pipecat.services.google.gemini_live.llm:GeminiLiveLLMService",
                        "GOOGLE_API_KEY"),
    },
    "TTS": {
        "cartesia": ("pipecat.services.cartesia.tts:CartesiaTTSService", "CARTESIA_API_KEY"),
        "gemini": ("pipecat.services.google.tts:GeminiTTSService", "GOOGLE_API_KEY"),
    },
}


def provider(stage: str) -> str:
    return os.environ.get(f"{stage}_PROVIDER", "").strip()


def settings_from_env(stage: str) -> dict:
    """The service settings given in the environment."""
    settings = json.loads(os.environ.get(f"{stage}_OPTIONS") or "{}")
    if model := os.environ.get(f"{stage}_MODEL"):
        settings["model"] = model
    if stage in ("TTS", "LLM") and (voice := os.environ.get(f"{stage}_VOICE")):
        settings["voice"] = voice
    return settings


def resolve(stage: str) -> tuple[str, str]:
    """The class path and API key for a stage."""
    name = provider(stage)
    if name in PROVIDERS[stage]:
        path, key_name = PROVIDERS[stage][name]
    elif ":" in name:
        path, key_name = name, f"{stage}_API_KEY"
    else:
        known = ", ".join(PROVIDERS[stage])
        raise SystemExit(f"{stage}_PROVIDER={name!r}: use {known} or package.module:ClassName")
    key = os.environ.get(f"{stage}_API_KEY") or os.environ.get(key_name)
    if not key:
        raise SystemExit(f"Set {key_name} in .env (needed by {stage}_PROVIDER={name})")
    return path, key


def build(stage: str, args: dict | None = None, **extra_settings):
    """Create the chosen service."""
    path, key = resolve(stage)
    module, _, class_name = path.partition(":")
    service = getattr(importlib.import_module(module), class_name)
    settings = {**extra_settings, **settings_from_env(stage)}
    args = {**(args or {}), **json.loads(os.environ.get(f"{stage}_ARGS") or "{}")}
    return service(api_key=key, settings=service.Settings(**settings), **args)
