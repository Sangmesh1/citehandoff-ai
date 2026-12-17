"""Separator handling shared by the private phone form and public text masking."""

import re

# Treat formatting from pasted numbers as a space, including Unicode whitespace,
# zero-width separators, nonbreaking hyphens and typographic dashes.
PHONE_SEPARATOR = r"[\s\u200b\u2060\ufeff\u2010-\u2015\u2212-]"
CONTACT = re.compile(
    r"[^\s@<>]+@[^\s@<>]+"
    rf"|(?<!\w)[+(]?\d(?:(?:{PHONE_SEPARATOR}|[().])*\d){{6,}}(?!\w)"
)


def redact_contacts(text: str) -> str:
    """Normalize separators only within the match, leaving other punctuation intact."""
    return CONTACT.sub("[contact removed]", text)
