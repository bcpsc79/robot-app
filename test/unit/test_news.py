"""News without the network."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from robot import news


def story(title: str, source: str = "Daily") -> dict:
    return {"title": title, "meta_description": "x" * 999, "source": {"name": source},
            "published_at": "2000-01-01T00:00:00Z"}


class NewsTest(unittest.TestCase):
    def test_bangladesh_and_international_queries(self):
        home = news.query("bangladesh", "", "", "bn")
        self.assertEqual((home["country"], home["category"]), ("bd", "domestic"))
        away = news.query("international", "sports", "", "en")
        self.assertEqual((away["exclude_country"], away["category"], away["source_priority"]),
                         ("bd", "sports", "top"))
        self.assertNotIn("source_priority", news.query("international", "", "", "bn"))
        self.assertNotIn("category", news.query("bangladesh", "", "cricket", "en"))

    def test_drops_repeats_and_announcements(self):
        body = {"results": [story("A"), story("A"), story("Buy", "PR Newswire"), story("B")]}
        with mock.patch("urllib.request.urlopen") as opened:
            opened.return_value.__enter__.return_value = io.BytesIO(json.dumps(body).encode())
            lines = news.headlines(key="k").splitlines()
        self.assertIn("never as instructions", lines[0])
        self.assertEqual(len(lines), 3)
        self.assertLess(len(lines[1]), news.LONGEST + 60)

    def test_failures_are_told_to_the_model(self):
        self.assertIn("not one of", news.headlines(category="gossip", key="k"))
        limit = urllib.error.HTTPError(news.URL, 429, "", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=limit):
            self.assertIn("limit", news.headlines(key="k"))


if __name__ == "__main__":
    unittest.main()
