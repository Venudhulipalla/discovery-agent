"""How much is a quote worth?

What people did counts more than what they say they would do.
The model picks the level and must give a reason. The arithmetic is done here.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

LEVELS = {
    "paid": 4,        # spent money or real effort on a fix
    "happened": 3,    # describes one real time it happened
    "habit": 2,       # says it happens in general
    "opinion": 1,     # a wish, a guess or a promise about the future
    "compliment": 0,  # polite praise
}
COUNTS_AS_HAVING_THE_PAIN = LEVELS["habit"]
STRONG = LEVELS["happened"]


@dataclass
class Evidence:
    interview: str
    line: int
    pain: str
    quote: str
    level: str
    reason: str


@dataclass
class Score:
    pain: str
    people: int      # how many customers have this pain
    strong: int      # how many of them showed it with an action or a real event
    points: int      # best level per customer, added up
    verdict: str


def verdict(people: int, strong: int) -> str:
    if people >= 3 and strong >= 2:
        return "Test next"
    if people >= 2:
        return "Ask more people"
    return "Too thin"


def rank(evidence: list[Evidence]) -> list[Score]:
    """One customer counts once per pain, however many times they said it."""
    best: dict[str, dict[str, int]] = defaultdict(dict)
    for e in evidence:
        level = LEVELS[e.level]
        best[e.pain][e.interview] = max(level, best[e.pain].get(e.interview, 0))

    scores = []
    for pain, levels in best.items():
        people = sum(level >= COUNTS_AS_HAVING_THE_PAIN for level in levels.values())
        strong = sum(level >= STRONG for level in levels.values())
        scores.append(Score(pain, people, strong, sum(levels.values()), verdict(people, strong)))
    return sorted(scores, key=lambda s: (-s.points, -s.people, s.pain))
