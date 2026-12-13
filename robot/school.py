"""School facts the robot can look up.

    python3 -m robot.school --build     # needs gh; writes data/school.json
    python3 -m robot.school <query>     # try a search

The source is the team's earlier robot repo. Blood groups, joining dates and
mobile numbers are not copied. robot/school_current.txt names who holds a post
now and replaces the old holder; edit it when that changes, then rebuild. Where
several people share a post, "Post: new name < old name" replaces only that one. data/school.json is not committed: copy it to the
Pi by hand. To add a Bangla spelling, put it in an entry's "aliases"; rebuilding
keeps them.
"""

import json
import re
import subprocess
import sys

import jellyfish
from rapidfuzz import fuzz, process

from .config import ROOT

DATA = ROOT / "data" / "school.json"
CURRENT = ROOT / "robot" / "school_current.txt"  # "Post: name" lines
REPO = "raiyanruhan/BCPSC-Robot"
BRANCH = "Brain-Update"
TEAM_REPO = "bcpsc79/robot-docs"  # its README lists who built the robot
RESULTS = 5
CLOSE = 82  # rapidfuzz ratio (of 100) at which two words count as the same
MOBILE = re.compile(r"(?:\+?880[-\s]?|\b0)1\d(?:[-\s]?\d){8}")
# Words that do not tell one entry from another
IGNORED = set("""a an the is are of in at on for to and or who whom what which where when how
many much does do tell me about your our this that name school college bogura bogra cantonment
public bcpsc sir madam maam mr mrs ms md mst dr""".split())
# Other words people use for a role
ALSO = {"principal": ["headmaster", "head"], "chairman": ["chairperson"]}


def clean(records, exclusive: str, readme: str, current: str = "") -> dict:
    """The entries to search, and the few names the model is always told."""
    entries = []

    def person(name, role):
        entries.append({"name": " ".join(name.split()), "role": " ".join(role.split()),
                        "aliases": []})

    def fact(text, keywords):
        entries.append({"text": " ".join(text.split()), "keywords": keywords, "aliases": []})

    for record in records:
        if "Employee Name" in record:
            role = record.get("Designation", "Staff")
            if left := record.get("Leaving Date"):
                role += f" (left {left})"
            person(record["Employee Name"], role)
        elif "Position" in record:
            role = record["Position"].title()
            if record.get("Duty"):
                role += f", {record['Duty']}"
            institution = record.get("Institution", "")
            if "Public School" not in institution:
                role += f", of {institution}"
            person(record["Name"], role)
        elif "newText" in record:
            # Drop each part that carries a mobile number, with its label
            parts = [p for p in record["newText"].split("|") if not MOBILE.search(p)]
            if parts:
                fact(f"{record.get('name', '')}: {' '.join(parts)}",
                     "contact phone number telephone email address office time hours "
                     "location code eiin")

    pinned = {}
    for line in exclusive.splitlines():
        role, sep, name = line.partition(":")
        if sep and role.strip().lower() in ("principal", "chairman"):
            pinned[role.strip().title()] = name.strip()

    for line in current.splitlines():
        post, sep, name = (part.strip() for part in line.partition(":"))
        if not sep:
            continue
        name, _, old = name.partition(" < ")
        held = [e for e in entries
                if e.get("role", "").split(",")[0].casefold() == post.casefold()
                and (not old or e["name"] in (old, name))]
        for entry in held:
            entry["name"] = name
        if not held:
            person(name, post)
        if post.lower() in ("principal", "chairman"):
            pinned[post.title()] = name

    team = re.search(r"^## [\d. ]*Team.*?\n(.*?)(?=^---|^## |\Z)", readme, re.M | re.S)
    developers = []
    for name, work in re.findall(r"^- \*\*(.+?):\*\*\s*(.+)$", team[1] if team else "", re.M):
        developers.append(name)
        person(name, f"Robot developer: {work}")
    pinned["Robot developers"] = ", ".join(developers)
    return {"pinned": pinned, "entries": entries}


def load(path=DATA) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"pinned": {}, "entries": []}


def pinned(path=DATA) -> str:
    """Lines for the system prompt."""
    lines = [f"{key}: {value}" for key, value in load(path)["pinned"].items() if value]
    return "\n".join(["Key people:"] + lines) if lines else ""


def words(text: str) -> list:
    # Not \w+, which cuts Bangla words at their vowel signs
    joined = re.sub("['’]", "", text.casefold())  # ma'am stays one word
    found = re.split(r"[\s,.;:!?()\[\]\"/|&+\-।]+", joined)
    return [w for w in found if len(w) > 1 and w not in IGNORED]


def likeness(word: str, have: list) -> float:
    """How well the best of `have` matches: by spelling, or else by sound, as
    names are written many ways in English letters (Juhi, Juhee)."""
    if close := process.extractOne(word, have, scorer=fuzz.ratio, score_cutoff=CLOSE):
        return close[1]
    heard = jellyfish.metaphone(word) if word.isascii() else ""
    if len(heard) > 1 and any(jellyfish.metaphone(h) == heard for h in have if h.isascii()):
        return CLOSE
    return 0


def search(query: str, entries: list) -> list:
    """Matching entries, best first. More than half the query's words must match,
    so that one common name does not answer a question about someone else."""
    wanted = words(query)
    scored = []
    for position, entry in enumerate(entries):
        role = entry.get("role", "")
        extra = [w for key, more in ALSO.items() if role.casefold() == key for w in more]
        have = words(" ".join([entry.get("name", ""), role, entry.get("text", ""),
                               entry.get("keywords", ""), *entry["aliases"]])) + extra
        matched = [score for w in wanted if (score := likeness(w, have))]
        if wanted and len(matched) * 2 > len(wanted):
            # On a tie, a person comes before a paragraph that mentions the word
            scored.append((-len(matched), -sum(matched), "text" in entry, position, entry))
    return [entry for *_, entry in sorted(scored, key=lambda s: s[:4])]


def answer(query: str, path=DATA) -> str:
    """The school_search tool's reply."""
    entries = load(path)["entries"]
    if not entries:
        return "The school records are not installed. Say you do not know."
    found = search(query, entries)
    if not found:
        return "Nothing in the school records matches. Say you do not know."
    lines = [e.get("text") or f"{e['name']}: {e['role']}" for e in found[:RESULTS]]
    if len(found) > RESULTS:
        lines.append(f"(showing {RESULTS} of {len(found)} matches)")
    return "\n".join(lines)


def build(path=DATA):
    def fetch(url):
        return subprocess.run(["gh", "api", url, "-H", "Accept: application/vnd.github.raw"],
                              check=True, capture_output=True).stdout.decode("utf-8-sig")

    school = f"repos/{REPO}/contents/Data/School"
    result = clean(json.loads(fetch(f"{school}/All%20Details.json?ref={BRANCH}")),
                   fetch(f"{school}/exclusive.txt?ref={BRANCH}"),
                   fetch(f"repos/{TEAM_REPO}/readme"),
                   CURRENT.read_text(encoding="utf-8"))

    def key(entry):
        return tuple(entry.get(k) for k in ("name", "role", "text"))

    aliases = {key(e): e["aliases"] for e in load(path)["entries"]}
    for entry in result["entries"]:
        entry["aliases"] = aliases.get(key(entry), [])
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(result['entries'])} entries in {path}")
    print(pinned(path))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--build"]:
        build()
    else:
        print(answer(" ".join(sys.argv[1:])))
