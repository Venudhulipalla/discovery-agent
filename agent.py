"""Discovery agent: reads customer interviews and writes a product brief.

    python agent.py samples/kirana --replay      watch it work, no API key needed
    python agent.py my-interviews --belief "..."  run it live with Claude

The loop is the whole idea of an agent: think, act, look at the result, go again.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from brains import ClaudeBrain, ReplayBrain
from brief import write_brief
from gate import load_folder
from tools import TOOLS, Toolbox

HERE = Path(__file__).parent
MAX_TURNS = 60
MAX_NUDGES = 2


def run(brain, box: Toolbox, log=lambda event: None) -> str:
    """Let the brain use the tools until it finishes. Returns how the run ended."""
    messages: list = [{"role": "user", "content": "Read every interview and prepare the brief. Call finish when it is ready."}]
    nudges = 0
    for turn in range(1, MAX_TURNS + 1):
        reply = brain.reply(messages)
        if not reply.calls:
            if nudges == MAX_NUDGES:
                return "stopped early"
            nudges += 1
            if reply.content:
                messages.append({"role": "assistant", "content": reply.content})
            messages.append({"role": "user", "content": "The brief is not finished. Keep using the tools, then call finish."})
            continue

        messages.append({"role": "assistant", "content": reply.content})
        results = []
        for call in reply.calls:
            answer = box.use(call.name, call.input)
            log({"turn": turn, "tool": call.name, "input": call.input, "ok": answer["ok"], "message": answer.get("message", "")})
            results.append({
                "type": "tool_result",
                "tool_use_id": call.id,
                "content": json.dumps(answer, ensure_ascii=False),
                "is_error": not answer["ok"],
            })
        messages.append({"role": "user", "content": results})
        if box.finished:
            return "finished"
    return "ran out of turns"


def show(event: dict) -> None:
    detail = event["input"].get("quote") or event["input"].get("interview") or event["input"].get("question") or event["input"].get("test") or ""
    mark = "ok     " if event["ok"] else "REFUSED"
    print(f"  {event['turn']:>2}  {mark}  {event['tool']:<16} {detail[:78]}")
    if not event["ok"]:
        print(f"                {event['message']}")


def main() -> int:
    p = argparse.ArgumentParser(description="Turn customer interviews into a brief that shows its proof.")
    p.add_argument("folder", type=Path, help="folder with one .md transcript per interview")
    p.add_argument("--belief", default="", help="what you believe today, so the agent can try to prove you wrong")
    p.add_argument("--replay", action="store_true", help="play the saved decisions in replay.json instead of calling Claude")
    p.add_argument("--out", type=Path, default=Path("brief.md"))
    args = p.parse_args()

    belief_file = args.folder / "belief.txt"
    belief = args.belief or (belief_file.read_text(encoding="utf-8").strip() if belief_file.exists() else "")
    box = Toolbox(load_folder(args.folder), belief)

    if args.replay:
        brain = ReplayBrain(args.folder / "replay.json")
    else:
        brain = ClaudeBrain((HERE / "prompt.md").read_text(encoding="utf-8"), list(TOOLS.values()))

    events: list[dict] = []
    print(f"{len(box.interviews)} interviews. Belief to test: {belief or 'none given'}\n")
    ending = run(brain, box, log=lambda e: (events.append(e), show(e)))

    args.out.write_text(write_brief(box, ending), encoding="utf-8")
    args.out.with_suffix(".log.jsonl").write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n", encoding="utf-8")
    print(f"\nRun {ending}. {len(box.evidence)} quotes kept, {len(box.refused)} calls refused. Brief: {args.out}")
    return 0 if ending == "finished" else 1


if __name__ == "__main__":
    sys.exit(main())
