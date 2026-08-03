"""Brand-mention detection: case-insensitive, word-boundary alias
matching plus simple list-position heuristics."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..config_loader import Brand

# "Country Road" is also a common English phrase -- default every match to
# needs_review=1 regardless of heuristic confidence, so a human confirms it
# in the dashboard rather than trusting the heuristic blindly.
AMBIGUOUS_BRAND_NAMES = {"Country Road"}

_NUMBERED_LINE_RE = re.compile(r"^\s*(\d+)[.)]\s+")
_BULLET_LINE_RE = re.compile(r"^\s*[-*•]\s+")
_ALL_BULLET_LINES_RE = re.compile(r"^\s*[-*•]\s+", re.MULTILINE)

# "Country Road Group" names the parent company, not the Country Road brand
# itself -- e.g. "Trenery (Country Road Group)" is a mention of Trenery, not
# of Country Road. Skip alias matches immediately followed by "Group" and
# keep looking for a genuine standalone mention.
_GROUP_SUFFIX_RE = re.compile(r"^\s+group\b", re.IGNORECASE)

SNIPPET_CONTEXT_CHARS = 40


@dataclass
class MentionResult:
    mentioned: bool
    position_rank: int | None
    matched_snippet: str | None
    needs_review: bool


def _alias_pattern(alias: str) -> re.Pattern:
    return re.compile(rf"\b{re.escape(alias)}\b", re.IGNORECASE)


def _position_rank(text: str, match_start: int) -> int | None:
    line_start = text.rfind("\n", 0, match_start) + 1
    line = text[line_start:]

    numbered = _NUMBERED_LINE_RE.match(line)
    if numbered:
        return int(numbered.group(1))

    if _BULLET_LINE_RE.match(line):
        preceding_text = text[:line_start]
        return len(_ALL_BULLET_LINES_RE.findall(preceding_text)) + 1

    return None


def detect_mention(text: str, brand: Brand) -> MentionResult:
    for alias in brand.aliases:
        for match in _alias_pattern(alias).finditer(text):
            if _GROUP_SUFFIX_RE.match(text[match.end():]):
                continue

            snippet_start = max(0, match.start() - SNIPPET_CONTEXT_CHARS)
            snippet_end = min(len(text), match.end() + SNIPPET_CONTEXT_CHARS)

            return MentionResult(
                mentioned=True,
                position_rank=_position_rank(text, match.start()),
                matched_snippet=text[snippet_start:snippet_end].strip(),
                needs_review=brand.name in AMBIGUOUS_BRAND_NAMES,
            )

    return MentionResult(mentioned=False, position_rank=None, matched_snippet=None, needs_review=False)
