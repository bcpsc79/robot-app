import json
import tempfile
import unittest
from pathlib import Path

from robot import school

# Made up
RECORDS = [
    {"name": "Contact", "newText": " +880-1700-000000 Head Clerk | +880 2 5555 PA, Main Road"},
    {"Position": "PRINCIPAL", "Name": "Col Test Person",
     "Institution": "Example Public School and College"},
    {"Employee Name": "Md. Rahim Uddin", "Designation": "Gardener",
     "Blood Group": "O+", "Joining Date": "01-01-2000"},
    {"Employee Name": "Md. Shajedul Karim", "Designation": "Senior Teacher",
     "Joining Date": "01-01-2001"},
]
README = """## 3. Team & Contributions

- **Ann Example:** Software
---
"""


class SchoolTest(unittest.TestCase):
    def setUp(self):
        self.data = school.clean(RECORDS, "Principal: Col Test Person\nChief Patron: X", README)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "school.json"
        self.path.write_text(json.dumps(self.data), encoding="utf-8")

    def test_private_details_are_not_copied(self):
        text = json.dumps(self.data)
        for private in ("1700-000000", "Head Clerk", "O+", "01-01-2000"):
            self.assertNotIn(private, text)
        self.assertIn("Main Road", text)

    def test_only_principal_chairman_and_developers_are_pinned(self):
        self.assertEqual(self.data["pinned"], {"Principal": "Col Test Person",
                                               "Robot developers": "Ann Example"})

    def test_roles_names_and_near_spellings(self):
        def first(query):
            return school.answer(query, self.path).splitlines()[0]

        self.assertIn("Col Test Person", first("who is the headmaster"))
        self.assertIn("Rahim Uddin", first("gardeners"))
        self.assertIn("Shajedul", first("Shajed sir"))
        self.assertIn("Main Road", first("school address"))
        self.assertIn("Ann Example", first("robot developer"))

    def test_nothing_found_says_so(self):
        for query in ("Rahim Chowdhury", "physics teacher", "zzz", "who is the"):
            self.assertIn("do not know", school.answer(query, self.path), query)

    def test_current_holder_replaces_the_old_one(self):
        data = school.clean(RECORDS, "Principal: Col Test Person", README,
                            "Principal: Col New Person\nChairman: Brig Other")
        self.assertNotIn("Col Test Person", json.dumps(data))
        self.assertEqual(data["pinned"]["Principal"], "Col New Person")
        self.assertEqual(data["pinned"]["Chairman"], "Brig Other")

    def test_one_of_several_in_a_post_can_be_replaced(self):
        records = [{"Position": "GUARDIAN MEMBER", "Name": n, "Institution": "Public School"}
                   for n in ("First", "Second")]
        data = school.clean(records, "", README, "Guardian Member: Third < First")
        self.assertEqual([e["name"] for e in data["entries"][:2]], ["Third", "Second"])

    def test_other_spellings_of_a_name(self):
        entries = [{"name": "Nargis Banu juhee", "role": "Senior Teacher", "aliases": []}]
        for query in ("Juhi", "Nargis Bano Juhi", "Juhi ma'am"):
            self.assertEqual(school.search(query, entries), entries, query)

    def test_bangla_alias(self):
        self.data["entries"][2]["aliases"] = ["রহিম উদ্দিন"]
        self.assertEqual(school.search("রহিম উদ্দিন", self.data["entries"]),
                         [self.data["entries"][2]])


if __name__ == "__main__":
    unittest.main()
