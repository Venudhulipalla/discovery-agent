"""The gate: a quote counts only if a customer really said it.

The model proposes quotes. This file checks them against the transcript with
plain text matching. There is no AI here on purpose, so nothing can talk its
way past it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MIN_WORDS = 4
SPEAKERS = {"Q": "interviewer", "A": "customer"}


@dataclass
class Turn:
    line: int
    speaker: str
    text: str


@dataclass
class Interview:
    id: str
    who: str
    turns: list[Turn]

    def numbered(self) -> str:
        """The transcript as the model sees it, with line numbers."""
        tag = {"interviewer": "Q", "customer": "A"}
        return "\n".join(f"{t.line}. {tag[t.speaker]}: {t.text}" for t in self.turns)


@dataclass
class Verdict:
    ok: bool
    line: int = 0
    reason: str = ""


def load(path: Path) -> Interview:
    """Read one transcript. Lines start with 'Q:' or 'A:'. Other lines continue the turn above."""
    who, turns = path.stem, []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        if text.lower().startswith("who:"):
            who = text[4:].strip()
        elif text[:2] in ("Q:", "A:"):
            turns.append(Turn(number, SPEAKERS[text[0]], text[2:].strip()))
        elif turns:
            turns[-1].text += " " + text
    if not turns:
        raise ValueError(f"{path.name} has no lines that start with 'Q:' or 'A:'")
    return Interview(path.stem, who, turns)


def load_folder(folder: Path) -> dict[str, Interview]:
    interviews = [load(p) for p in sorted(folder.glob("*.md"))]
    if not interviews:
        raise FileNotFoundError(f"No .md transcripts found in {folder}")
    return {i.id: i for i in interviews}


def plain(text: str) -> str:
    """Ignore capitals, spacing and curly quotes. Everything else must match."""
    for fancy, simple in {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"}.items():
        text = text.replace(fancy, simple)
    return re.sub(r"\s+", " ", text).strip().casefold()


def check(interview: Interview, quote: str) -> Verdict:
    """Did the customer say exactly this?"""
    wanted = plain(quote).strip(" .,;:!?\"'")
    if len(wanted.split()) < MIN_WORDS:
        return Verdict(False, reason=f"Too short. Quote at least {MIN_WORDS} words so the meaning is clear.")

    pattern = re.compile(r"(?<!\w)" + re.escape(wanted) + r"(?!\w)")
    said_by = {"customer": 0, "interviewer": 0}
    for turn in interview.turns:
        if not said_by[turn.speaker] and pattern.search(plain(turn.text)):
            said_by[turn.speaker] = turn.line

    if said_by["customer"]:
        return Verdict(True, line=said_by["customer"])
    if said_by["interviewer"]:
        return Verdict(False, said_by["interviewer"], "The interviewer said this, not the customer.")
    return Verdict(False, reason="These words are not in the transcript.")
