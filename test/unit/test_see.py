"""Looking on request, without the network or a camera."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from robot import see


def reply(text):
    body = {"candidates": [{"content": {"parts": [{"text": text}]}}]}
    return io.BytesIO(json.dumps(body).encode())


class SeeTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.picture = b"jpeg"
        self.sight = see.Sight(lambda: self.picture, clock=lambda: self.now)
        patcher = mock.patch("urllib.request.urlopen")
        self.opened = patcher.start()
        self.addCleanup(patcher.stop)
        self.opened.return_value.__enter__.side_effect = lambda: reply("A  red\ncup.")

    def test_sends_the_picture_and_the_question(self):
        self.assertEqual(self.sight.look("what is this"), "A red cup.")
        body = json.loads(self.opened.call_args[0][0].data)
        picture, question = body["contents"][0]["parts"]
        self.assertEqual(picture["inlineData"]["data"], "anBlZw==")
        self.assertEqual(question["text"], "what is this")

    def test_an_immediate_repeat_sends_nothing(self):
        self.sight.look("what is this")
        self.sight.look("what is this")
        self.assertEqual(self.opened.call_count, 1)
        self.now = see.AGAIN_SECONDS
        self.sight.look("what is this")
        self.assertEqual(self.opened.call_count, 2)

    def test_no_picture_sends_nothing(self):
        self.picture = None
        self.assertIn("camera is off", self.sight.look("what is this"))
        self.opened.assert_not_called()

    def test_failures_are_told_and_not_kept(self):
        self.opened.side_effect = urllib.error.HTTPError(see.API, 429, "", {}, None)
        self.assertIn("too many", self.sight.look("what is this"))
        self.opened.side_effect = None
        self.assertEqual(self.sight.look("what is this"), "A red cup.")


if __name__ == "__main__":
    unittest.main()
