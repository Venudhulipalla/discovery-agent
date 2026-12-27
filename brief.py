"""Writes the brief. Every line here comes from the toolbox, never straight from the model."""
from __future__ import annotations

from scoring import LEVELS, rank
from tools import Toolbox


def _where(box: Toolbox, interview: str, line: int) -> str:
    return f"{box.interviews[interview].who} ({interview}, line {line})"


def _belief(box: Toolbox) -> list[str]:
    if not box.belief:
        return []
    against = {p.interview for p in box.belief_proof if p.side == "contradicts"}
    support = {p.interview for p in box.belief_proof if p.side == "supports"}
    if len(against) > len(support):
        result = "The interviews do not support this."
    elif len(support) > len(against):
        result = "The interviews lean towards this."
    else:
        result = "The interviews are split."
    out = [
        "## What you believed", "",
        f"> {box.belief}", "",
        f"**{result}** Customers who support it: {len(support)}. Customers who contradict it: {len(against)}. "
        f"Interviews read: {len(box.read)}.", "",
    ]
    for p in sorted(box.belief_proof, key=lambda p: (p.side, p.interview)):
        out.append(f"- *{p.side.capitalize()}:* \"{p.quote}\" {_where(box, p.interview, p.line)}. {p.reason}")
    return out + [""]


def write_brief(box: Toolbox, ending: str = "finished") -> str:
    scores = rank(box.evidence)
    out = ["# Discovery brief", ""]
    if ending != "finished":
        out += [f"**This run {ending}. Treat it as incomplete.**", ""]
    out += _belief(box)

    out += ["## What customers showed", "", "| Pain | Customers | Showed it with an action or a real event | Points | Next step |", "|---|---|---|---|---|"]
    out += [f"| {s.pain} | {s.people} of {len(box.interviews)} | {s.strong} | {s.points} | {s.verdict} |" for s in scores]
    out += ["", "Points: paid 4, happened 3, habit 2, opinion 1, compliment 0. Each customer counts once per pain, at their strongest.", ""]

    for s in scores:
        out += [f"### {s.pain}", ""]
        quotes = [e for e in box.evidence if e.pain == s.pain]
        for e in sorted(quotes, key=lambda e: (-LEVELS[e.level], e.interview, e.line)):
            out.append(f"- **{e.level}** \"{e.quote}\" {_where(box, e.interview, e.line)}. {e.reason}")
        test = box.tests.get(s.pain)
        if test:
            out += ["", f"**Smallest test:** {test['test']}", "", f"- Go on if: {test['pass_if']}", f"- Stop if: {test['fail_if']}"]
        out.append("")

    if box.questions:
        out += ["## Ask next", ""] + [f"- {q['question']} *{q['why']}*" for q in box.questions] + [""]

    blocked = [r for r in box.refused if r["input"].get("quote")]
    if blocked:
        out += ["## Refused", "", "Quotes the agent tried to use and the gate threw out.", ""]
        out += [f"- \"{r['input']['quote']}\" ({r['input'].get('interview', '')}). {r['why']}" for r in blocked] + [""]
    return "\n".join(out)
