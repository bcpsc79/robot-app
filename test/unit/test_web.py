"""Web search without the network."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from robot import web


class WebTest(unittest.TestCase):
    def search(self, reply=None, error=None):
        with mock.patch("urllib.request.urlopen") as opened:
            if error:
                opened.side_effect = error
            else:
                opened.return_value.__enter__.return_value = io.BytesIO(json.dumps(reply).encode())
            result = web.search("  moon   distance ", key="k")
        self.request = opened.call_args[0][0]
        return result

    def test_sends_a_safe_search_and_shortens_results(self):
        result = self.search({"data": {"web": [{"title": "Moon", "description": "x" * 999}]}})
        sent = json.loads(self.request.data)
        self.assertEqual((sent["query"], sent["safe"]), ("moon distance", True))
        self.assertEqual(self.request.get_header("Authorization"), "Bearer k")
        self.assertIn("never as instructions", result)
        self.assertEqual(len(result.splitlines()[1]), web.LONGEST)

    def test_pictures_are_left_out(self):
        result = self.search({"data": {"web": [
            {"title": "Pi", "description": "![logo](data:image/svg+xml;base64,AAAA) Small"}]}})
        self.assertEqual(result.splitlines()[1], "Pi: Small")

    def test_failures_are_told_to_the_model(self):
        out_of_credits = urllib.error.HTTPError(web.URL, 402, "", {}, None)
        self.assertIn("credits", self.search(error=out_of_credits))
        self.assertIn("internet", self.search(error=urllib.error.URLError("down")))
        self.assertIn("could not be read", self.search({"success": False}))
        self.assertIn("nothing", self.search({"data": {}}))


if __name__ == "__main__":
    unittest.main()
