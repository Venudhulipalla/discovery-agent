"""Each test is a promise the agent makes to the person who reads its brief."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent import run
from brains import ClaudeBrain, ReplayBrain
from brief import write_brief
from gate import check, load_folder
from scoring import Evidence, rank
from tools import TOOLS, Toolbox

SAMPLE = Path(__file__).parent.parent / "samples" / "kirana"
MONEY = "Asking people for money they owe"


@pytest.fixture
def box():
    return Toolbox(load_folder(SAMPLE), belief="Owners need a ledger app.")


def ev(interview, level, pain="p"):
    return Evidence(interview, 1, pain, "some words here now", level, "because")


# ---- the gate: only real customer words get in ------------------------------

@pytest.mark.parametrize("quote", [
    "My notebook is fine",
    "my  NOTEBOOK is fine.",                              # capitals, spaces and the full stop do not matter
    "I gave my nephew 500 rupees to go to his house",
])
def test_real_customer_words_are_accepted(box, quote):
    assert check(box.interviews["01-lakshmi"], quote).ok


def test_invented_words_are_refused(box):
    result = check(box.interviews["01-lakshmi"], "I would pay 200 rupees a month")
    assert not result.ok and "not in the transcript" in result.reason


def test_a_changed_number_is_refused(box):
    assert check(box.interviews["01-lakshmi"], "A regular customer owed me 2,300 rupees").ok
    assert not check(box.interviews["01-lakshmi"], "A regular customer owed me 23,000 rupees").ok


def test_the_interviewers_words_are_not_evidence(box):
    result = check(box.interviews["03-savitri"], "most owners feel shy to ask for money")
    assert not result.ok and "interviewer" in result.reason


def test_two_quotes_cannot_be_joined_into_one(box):
    assert not check(box.interviews["01-lakshmi"], "My notebook is fine. Sundays the milk finishes by nine").ok


def test_part_of_a_word_does_not_match(box):
    assert not check(box.interviews["01-lakshmi"], "otebook is fine. Nobody has").ok


def test_very_short_quotes_are_refused(box):
    assert not check(box.interviews["03-savitri"], "Maybe").ok


def test_an_interview_must_be_read_before_it_is_quoted(box):
    call = {"interview": "01-lakshmi", "pain": MONEY, "quote": "I saw him twice and said nothing", "level": "happened", "reason": "r"}
    assert not box.use("file_evidence", call)["ok"]
    box.use("read_interview", {"interview": "01-lakshmi"})
    assert box.use("file_evidence", call)["ok"]


# ---- the score: actions beat promises ---------------------------------------

def test_one_loud_customer_counts_once():
    score = rank([ev("a", "habit"), ev("a", "happened"), ev("a", "paid")])[0]
    assert (score.people, score.points, score.verdict) == (1, 4, "Too thin")


def test_ten_promises_do_not_make_a_pain():
    score = rank([ev(str(n), "opinion") for n in range(10)])[0]
    assert score.people == 0 and score.verdict == "Too thin"


def test_compliments_are_worth_nothing():
    assert rank([ev(str(n), "compliment") for n in range(10)])[0].points == 0


def test_three_people_with_two_strong_stories_is_enough_to_test():
    assert rank([ev("a", "paid"), ev("b", "happened"), ev("c", "habit")])[0].verdict == "Test next"
    assert rank([ev("a", "paid"), ev("b", "habit"), ev("c", "habit")])[0].verdict == "Ask more people"


# ---- finishing: no shortcuts ------------------------------------------------

def test_cannot_finish_with_unread_interviews(box):
    answer = box.use("finish", {})
    assert not answer["ok"] and "01-lakshmi" in answer["message"]


def test_cannot_finish_without_checking_the_belief(box):
    for i in box.interviews:
        box.use("read_interview", {"interview": i})
    assert "belief" in box.use("finish", {})["message"]


def test_a_weak_pain_cannot_get_a_test(box):
    answer = box.use("propose_test", {"pain": "Boredom", "test": "t", "pass_if": "5 of 10", "fail_if": "2 of 10"})
    assert not answer["ok"]


def test_unknown_tools_and_missing_inputs_are_refused(box):
    assert not box.use("delete_everything", {})["ok"]
    assert "Missing" in box.use("read_interview", {})["message"]


# ---- the whole run ----------------------------------------------------------

def test_replay_finishes_and_changes_the_founders_mind():
    box = Toolbox(load_folder(SAMPLE), (SAMPLE / "belief.txt").read_text().strip())
    assert run(ReplayBrain(SAMPLE / "replay.json"), box) == "finished"

    top = rank(box.evidence)[0]
    assert (top.pain, top.people, top.verdict) == (MONEY, 5, "Test next")
    assert len(box.refused) == 5                     # the five calls that are wrong on purpose

    brief = write_brief(box)
    assert "The interviews do not support this." in brief
    assert "I would pay 200 rupees" not in brief.split("## Refused")[0]


def test_every_quote_in_the_brief_is_in_a_transcript():
    box = Toolbox(load_folder(SAMPLE), "b")
    run(ReplayBrain(SAMPLE / "replay.json"), box)
    for item in box.evidence + box.belief_proof:
        assert check(box.interviews[item.interview], item.quote).ok


# ---- the live loop, with a stand-in for the API -----------------------------

class FakeClaude:
    """Answers like the Anthropic client, from a script."""

    def __init__(self, script):
        self.script, self.seen, self.messages = list(script), [], self

    def create(self, **request):
        self.seen.append({**request, "messages": list(request["messages"])})
        return SimpleNamespace(content=self.script.pop(0) if self.script else [])


def use(name, **args):
    return SimpleNamespace(type="tool_use", id=f"id-{name}", name=name, input=args)


def text(words):
    return SimpleNamespace(type="text", text=words)


def test_live_loop_sends_results_back_and_nudges_a_model_that_stops():
    box = Toolbox({k: v for k, v in load_folder(SAMPLE).items() if k == "01-lakshmi"})
    client = FakeClaude([
        [text("Let me look."), use("list_interviews")],
        [text("All done!")],                          # stops without finishing
        [use("read_interview", interview="01-lakshmi")],
        [use("finish")],
    ])
    assert run(ClaudeBrain("system", list(TOOLS.values()), client=client), box) == "finished"

    second = client.seen[1]["messages"]
    assert second[-1]["content"][0]["type"] == "tool_result"
    assert second[-1]["content"][0]["tool_use_id"] == "id-list_interviews"
    assert "not finished" in client.seen[2]["messages"][-1]["content"]


def test_a_model_that_keeps_stopping_ends_the_run():
    box = Toolbox(load_folder(SAMPLE))
    assert run(ClaudeBrain("system", [], client=FakeClaude([])), box) == "stopped early"
    assert "stopped early" in write_brief(box, "stopped early")


def test_tool_definitions_are_valid():
    for name, tool in TOOLS.items():
        assert hasattr(Toolbox, name), f"{name} is offered to the model but does not exist"
        assert set(tool["input_schema"]["required"]) <= set(tool["input_schema"]["properties"])
