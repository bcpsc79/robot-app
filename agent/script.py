"""Which language a piece of text is written in."""


def language_of(text: str) -> str | None:
    """"bn" for Bangla script, "en" for Latin letters, None if it has neither."""
    for char in text:
        if "ঀ" <= char <= "৿":
            return "bn"
        if char.isascii() and char.isalpha():
            return "en"
    return None
