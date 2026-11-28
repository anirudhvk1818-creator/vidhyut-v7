"""Normalize URLs in outgoing plain-text email bodies.

LLM-generated Markdown links can accidentally absorb following prose/newlines into
an href (for example ``[URL\n\nIs](URL\n\nIs)``). This module extracts the
first URL token, validates it, and emits a plain-text URL that mail clients can
recognize. It never guesses missing URL characters.
"""
from __future__ import annotations

import re
from html import unescape
from urllib.parse import urlsplit

_MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)", re.DOTALL)
_URL_TOKEN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_TRAILING_PUNCTUATION = ".,;:!?)]}"


def _first_url(value: str) -> str:
    value = unescape(str(value or "")).strip()
    # Some model outputs serialize line breaks as the two-character sequence\n.
    value = re.split(r"(?:\s|\\[nrt])+", value, maxsplit=1)[0]
    # Newlines/whitespace inside a URL are invalid. Treat the first whitespace
    # separated token as the URL and leave following prose outside the link.
    match = _URL_TOKEN.search(value)
    if not match:
        return ""
    url = match.group(0).rstrip(_TRAILING_PUNCTUATION)
    # Reject control characters and malformed / non-web destinations.
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return ""
    try:
        parsed = urlsplit(url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            return ""
        if parsed.username or parsed.password:
            return ""
        # Accessing .port also validates malformed port values.
        _ = parsed.port
    except (TypeError, ValueError):
        return ""
    return url


def sanitize_email_body(body: str) -> str:
    """Repair malformed Markdown URL targets and keep outgoing body plain text.

    Example:
      [https://example.com/repo\n\nIs](https://example.com/repo\n\nIs)
    becomes:
      https://example.com/repo

    Following prose remains in the message; no URL characters are invented.
    """
    text = str(body or "")

    def replace_link(match: re.Match) -> str:
        label, destination = match.group(1), match.group(2)
        url = _first_url(destination)
        if not url:
            raise ValueError("Email contains a malformed Markdown link. Correct or remove the link before sending.")
        label_text = unescape(label).strip()
        # If the label is itself a URL (common in generated email drafts),
        # output only the normalized URL. Otherwise preserve its descriptive text.
        label_url = _first_url(label_text)
        if label_url:
            return url
        return f"{label_text} ({url})" if label_text else url

    text = _MARKDOWN_LINK.sub(replace_link, text)

    # Clean bare URLs too, without consuming following sentence punctuation.
    def replace_bare(match: re.Match) -> str:
        raw = match.group(0)
        core = raw.rstrip(_TRAILING_PUNCTUATION)
        suffix = raw[len(core):]
        return (_first_url(core) or core) + suffix

    text = _URL_TOKEN.sub(replace_bare, text)
    return text
