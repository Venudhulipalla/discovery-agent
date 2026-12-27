"""Everything the agent is allowed to do.

Each tool answers with ok=True or ok=False and a plain message. A refusal goes
back to the model so it can correct itself, and it is also kept for the brief.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from gate import Interview, check, plain
from scoring import LEVELS, Evidence, rank


@dataclass
class BeliefProof:
    interview: str
    line: int
    side: str
    quote: str
    reason: str


@dataclass
class Toolbox:
    interviews: dict[str, Interview]
    belief: str = ""
    read: set[str] = field(default_factory=set)
    evidence: list[Evidence] = field(default_factory=list)
    belief_proof: list[BeliefProof] = field(default_factory=list)
    questions: list[dict] = field(default_factory=list)
    tests: dict[str, dict] = field(default_factory=dict)
    refused: list[dict] = field(default_factory=list)
    finished: bool = False

    # ---- the one door every call goes through -------------------------------

    def use(self, name: str, args: dict) -> dict:
        tool = TOOLS.get(name)
        if tool is None:
            return self._refuse(name, args, f"There is no tool called {name}.")
        missing = [k for k in tool["input_schema"].get("required", []) if not str(args.get(k, "")).strip()]
        if missing:
            return self._refuse(name, args, f"Missing: {', '.join(missing)}.")
        allowed = tool["input_schema"]["properties"]
        return getattr(self, name)(**{k: v for k, v in args.items() if k in allowed})

    def _refuse(self, tool: str, args: dict, why: str) -> dict:
        self.refused.append({"tool": tool, "input": args, "why": why})
        return {"ok": False, "message": why}

    def _quote_problem(self, interview: str, quote: str) -> tuple[str, int]:
        if interview not in self.interviews:
            return f"There is no interview called {interview}.", 0
        if interview not in self.read:
            return "Read this interview before you quote it.", 0
        result = check(self.interviews[interview], quote)
        return ("" if result.ok else result.reason), result.line

    # ---- reading ------------------------------------------------------------

    def list_interviews(self) -> dict:
        rows = [{"id": i.id, "who": i.who, "read": i.id in self.read} for i in self.interviews.values()]
        return {"ok": True, "interviews": rows, "founder_believes": self.belief or "Nothing stated."}

    def read_interview(self, interview: str) -> dict:
        if interview not in self.interviews:
            return self._refuse("read_interview", {"interview": interview}, f"There is no interview called {interview}.")
        self.read.add(interview)
        return {"ok": True, "transcript": self.interviews[interview].numbered()}

    # ---- filing -------------------------------------------------------------

    def file_evidence(self, interview: str, pain: str, quote: str, level: str, reason: str) -> dict:
        args = {"interview": interview, "pain": pain, "quote": quote, "level": level, "reason": reason}
        if level not in LEVELS:
            return self._refuse("file_evidence", args, f"Level must be one of: {', '.join(LEVELS)}.")
        problem, line = self._quote_problem(interview, quote)
        if problem:
            return self._refuse("file_evidence", args, problem)
        if any(e.interview == interview and e.pain == pain and plain(e.quote) == plain(quote) for e in self.evidence):
            return self._refuse("file_evidence", args, "You already filed this quote.")
        self.evidence.append(Evidence(interview, line, pain, quote, level, reason))
        return {"ok": True, "message": f"Filed. Found on line {line}."}

    def check_belief(self, interview: str, side: str, quote: str, reason: str) -> dict:
        args = {"interview": interview, "side": side, "quote": quote, "reason": reason}
        if side not in ("supports", "contradicts"):
            return self._refuse("check_belief", args, "Side must be 'supports' or 'contradicts'.")
        problem, line = self._quote_problem(interview, quote)
        if problem:
            return self._refuse("check_belief", args, problem)
        self.belief_proof.append(BeliefProof(interview, line, side, quote, reason))
        return {"ok": True, "message": f"Filed. Found on line {line}."}

    def open_question(self, question: str, why: str) -> dict:
        self.questions.append({"question": question, "why": why})
        return {"ok": True, "message": "Added to the list for the next interviews."}

    def propose_test(self, pain: str, test: str, pass_if: str, fail_if: str) -> dict:
        args = {"pain": pain, "test": test, "pass_if": pass_if, "fail_if": fail_if}
        ready = {s.pain for s in rank(self.evidence) if s.verdict == "Test next"}
        if pain not in ready:
            return self._refuse("propose_test", args, "This pain does not have enough proof to test yet.")
        if not (re.search(r"\d", pass_if) and re.search(r"\d", fail_if)):
            return self._refuse("propose_test", args, "A test needs a number that means pass and a number that means fail.")
        self.tests[pain] = args
        return {"ok": True, "message": "Test saved."}

    def finish(self) -> dict:
        unread = sorted(set(self.interviews) - self.read)
        if unread:
            return self._refuse("finish", {}, f"Not finished. Still unread: {', '.join(unread)}.")
        if self.belief and not self.belief_proof:
            return self._refuse("finish", {}, "Not finished. The founder's belief has not been checked.")
        untested = [s.pain for s in rank(self.evidence) if s.verdict == "Test next" and s.pain not in self.tests]
        if untested:
            return self._refuse("finish", {}, f"Not finished. Propose a test for: {', '.join(untested)}.")
        self.finished = True
        return {"ok": True, "message": "Brief is ready."}


def _tool(name: str, description: str, optional: tuple = (), **fields) -> dict:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": fields,
            "required": [k for k in fields if k not in optional],
        },
    }


def _text(description: str, **extra) -> dict:
    return {"type": "string", "description": description, **extra}


_INTERVIEW = _text("The interview id, for example 01-lakshmi")
_QUOTE = _text("The customer's exact words, copied from an A: line. At least 4 words.")

TOOLS = {
    t["name"]: t
    for t in [
        _tool("list_interviews", "List every interview and what the founder believes. Call this first."),
        _tool("read_interview", "Read one full transcript with line numbers.", interview=_INTERVIEW),
        _tool(
            "file_evidence",
            "File one quote that shows a customer has a pain. Use the same short pain name every time you mean the same pain.",
            interview=_INTERVIEW,
            pain=_text("Short name for the pain, in the customer's terms. Not a feature."),
            quote=_QUOTE,
            level=_text(
                "paid: spent money or real effort on a fix. happened: one real event. habit: happens in general. "
                "opinion: a wish or a promise. compliment: polite praise.",
                enum=list(LEVELS),
            ),
            reason=_text("One sentence: why this level and not the one above it."),
        ),
        _tool(
            "check_belief",
            "File a quote that supports or contradicts what the founder believes. Look hardest for quotes that contradict it.",
            interview=_INTERVIEW,
            side=_text("supports or contradicts", enum=["supports", "contradicts"]),
            quote=_QUOTE,
            reason=_text("One sentence on what this quote shows."),
        ),
        _tool(
            "open_question",
            "Add a question the next interviews must answer.",
            question=_text("Ask about the past, not about a future product."),
            why=_text("What decision the answer changes."),
        ),
        _tool(
            "propose_test",
            "Propose the smallest test for a pain whose verdict is 'Test next'.",
            pain=_text("The exact pain name you filed."),
            test=_text("Something that can be run in two weeks without building the product."),
            pass_if=_text("The result, with a number, that means go on."),
            fail_if=_text("The result, with a number, that means stop."),
        ),
        _tool("finish", "Finish. Refused while any interview is unread or any ready pain has no test."),
    ]
}
