"""Learning a new face from the camera, and forgetting it again.

Used by the remember_person, rename_person and forget_person tools
(ALLOW_REMEMBER=1). No camera code here: the caller passes what the camera saw, so it can be tested
without OpenCV.
"""

import shutil
import unicodedata

from .faces import EXTENSIONS, FACES

MARKER = ".added-by-robot"  # only folders with this file may be forgotten
SAMPLES = 5            # good frames needed
MIN_WIDTH = 120        # pixels of 640; a person about an arm or two away
MIN_SCORE = 0.9        # detector confidence
NEARER = 0.6           # anyone else must be narrower than this part of the main face
LONGEST_NAME = 60      # characters
LONGEST_ROLE = 80
JOINERS = "‌‍"  # used inside some Bangla words


class Refused(Exception):
    """Why a person was not remembered or forgotten, in words for the model."""


def clean_name(name: str) -> str:
    """The name as a safe folder name. Letters of any script are kept."""
    name = " ".join(unicodedata.normalize("NFC", name).split())
    # M: Bangla vowel signs are marks, which str.isalnum() rejects
    bad = [c for c in name
           if unicodedata.category(c)[0] not in "LMN" and c not in " .-'" + JOINERS]
    if bad:
        raise Refused(f"a name cannot contain {bad[0]!r}")
    name = name.strip(" .-'")
    if not any(unicodedata.category(c)[0] == "L" for c in name):
        raise Refused("that is not a name")
    if len(name) > LONGEST_NAME:
        raise Refused("the name is too long")
    return name


def clean_role(role: str) -> str:
    return " ".join(role.split())[:LONGEST_ROLE]


def same(a: str, b: str) -> bool:
    def key(text):
        return unicodedata.normalize("NFC", text).casefold()
    return key(a) == key(b)


def main_face(found):
    """The one face to learn from YuNet's detections (in full-frame pixels).

    Returns (index, "") or (None, why not).
    """
    if not len(found):
        return None, "I cannot see a face"
    order = sorted(range(len(found)), key=lambda i: -found[i][2])
    best = found[order[0]]
    if best[2] < MIN_WIDTH:
        return None, "the face is too far away; come closer"
    if len(order) > 1 and found[order[1]][2] >= best[2] * NEARER:
        return None, "more than one person is close; only one should stand in front"
    if best[-1] < MIN_SCORE:
        return None, "the face is not clear; look at the camera"
    return order[0], ""


def folder_of(name, folder=FACES):
    """The existing folder for this name, ignoring letter case, or None."""
    if folder.is_dir():
        for path in folder.iterdir():
            if path.is_dir() and same(path.name, name):
                return path
    return None


def check(name, features, bank, folder=FACES) -> bool:
    """Is it safe to save these features under `name`?

    Returns True if this person is already saved under this name.
    """
    matches = [bank.match(f) for f in features]
    other = next((m for m in matches if m and not same(m, name)), None)
    if other:
        raise Refused(f"I already know this face as {other}")
    known = any(same(m, name) for m in matches if m)
    if folder_of(name, folder) and not known:
        raise Refused(f"I already have someone called {name}, and this face does not match")
    if not all(bank.similar(features[0], f) for f in features[1:]):
        raise Refused("the face changed while I was looking; stay still and try again")
    return known


def save(name, role, images, folder=FACES):
    """Write the encoded photos and role to a new folder. Never overwrites."""
    target = folder / name
    partial = folder / f".new-{name}"  # photos() must not see a half-written person
    folder.mkdir(exist_ok=True)
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir()
    try:
        files = [f"{i}.jpg" for i in range(1, len(images) + 1)]
        for file, data in zip(files, images):
            (partial / file).write_bytes(data)
        if role:
            (partial / "info.txt").write_text(role + "\n", encoding="utf-8")
            files.append("info.txt")
        (partial / MARKER).write_text("\n".join(files), encoding="utf-8")
        if folder_of(name, folder):
            raise Refused(f"I already have someone called {name}")
        partial.rename(target)
    finally:
        shutil.rmtree(partial, ignore_errors=True)


def added_by_voice(name, folder, verb):
    """The folder of someone save() added. The team's people are left alone."""
    target = folder_of(clean_name(name), folder)
    if not target:
        raise Refused(f"I do not have anyone called {name}")
    if not (target / MARKER).is_file():
        raise Refused(f"{target.name} was added by the team, so I cannot {verb} them")
    return target


def rename(name, new_name, role="", folder=FACES) -> tuple[str, str]:
    """Give someone added by voice another name, and a new role if one is given.

    Returns the old and new folder names.
    """
    target = added_by_voice(name, folder, "rename")
    old, new_name = target.name, clean_name(new_name or target.name)
    other = folder_of(new_name, folder)
    if other and other != target:
        raise Refused(f"I already have someone called {new_name}")
    if new_name != old:
        target = target.rename(folder / new_name)
    if role := clean_role(role):
        marker, info = target / MARKER, target / "info.txt"
        files = marker.read_text(encoding="utf-8").splitlines()
        if info.exists() and info.name not in files:
            raise Refused("the team wrote their details, so I cannot change them")
        info.write_text(role + "\n", encoding="utf-8")
        if info.name not in files:
            marker.write_text("\n".join([*files, info.name]), encoding="utf-8")
    return old, new_name


def forget(name, folder=FACES) -> str:
    """Delete what save() wrote. Returns the folder's name."""
    target = added_by_voice(name, folder, "forget")
    marker = target / MARKER
    for file in marker.read_text(encoding="utf-8").splitlines():
        (target / file).unlink(missing_ok=True)
    marker.unlink()
    if any(p.suffix.lower() in EXTENSIONS for p in target.iterdir()):
        return target.name  # the team added photos since; leave theirs
    if not any(target.iterdir()):
        target.rmdir()
    return target.name
