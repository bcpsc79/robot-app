import os
import unittest
from unittest import mock

from agent import providers
from agent.script import language_of


class Providers(unittest.TestCase):
    def env(self, **values):
        return mock.patch.dict(os.environ, values, clear=True)

    def test_settings_come_from_the_environment(self):
        with self.env(TTS_MODEL="m", TTS_VOICE="v", TTS_OPTIONS='{"accent": "a"}'):
            self.assertEqual(providers.settings_from_env("TTS"),
                             {"model": "m", "voice": "v", "accent": "a"})

    def test_known_and_custom_providers(self):
        with self.env(STT_PROVIDER="gemini", GOOGLE_API_KEY="k"):
            self.assertEqual(providers.resolve("STT")[1], "k")
        with self.env(TTS_PROVIDER="some.module:Service", TTS_API_KEY="k"):
            self.assertEqual(providers.resolve("TTS"), ("some.module:Service", "k"))

    def test_missing_key_and_unknown_name_stop_with_a_message(self):
        for values in ({"LLM_PROVIDER": "gemini"}, {"LLM_PROVIDER": "nope"}):
            with self.env(**values), self.assertRaises(SystemExit):
                providers.resolve("LLM")


class Language(unittest.TestCase):
    def test_language_of(self):
        self.assertEqual(language_of("  আমি robot"), "bn")
        self.assertEqual(language_of("Hello আমি"), "en")
        self.assertIsNone(language_of("123 !"))
