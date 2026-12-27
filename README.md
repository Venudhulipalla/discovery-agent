# Discovery agent

[![tests](https://github.com/Venudhulipalla/discovery-agent/actions/workflows/test.yml/badge.svg)](https://github.com/Venudhulipalla/discovery-agent/actions/workflows/test.yml)

An AI agent that reads your customer interviews and writes a product brief. It can only use words a customer really said.

You tell it what you believe. It looks for proof that you are wrong.

## What it found in the sample

Six shop owners (fictional, written for testing). The founder believes they need a digital ledger app to track credit.

> **The interviews do not support this.** Customers who support it: 0. Customers who contradict it: 3.

| Pain | Customers | Showed it with an action or a real event | Points | Next step |
|---|---|---|---|---|
| Asking people for money they owe | 5 of 6 | 4 | 16 | Test next |
| Arguing about how much is owed | 2 of 6 | 1 | 5 | Ask more people |
| Fresh stock runs out or goes to waste | 2 of 6 | 1 | 5 | Ask more people |
| Matching UPI payments to names | 2 of 6 | 1 | 5 | Ask more people |

Writing the debt down was never the problem. Asking a neighbour for the money is. One owner paid her nephew 500 rupees to go and ask. [Read the full brief](examples/brief.md).

## Try it, no key needed

```bash
git clone https://github.com/Venudhulipalla/discovery-agent
cd discovery-agent
python agent.py samples/kirana --replay
```

The replay plays saved decisions through the real tools. Five of them are wrong on purpose, so you can watch the gate refuse them:

```
REFUSED  file_evidence    most owners feel shy to ask for money
         The interviewer said this, not the customer.
REFUSED  file_evidence    I would pay 200 rupees a month for reminders
         These words are not in the transcript.
REFUSED  finish
         Not finished. Still unread: 04-prakash, 05-farida, 06-ravi.
```

## Use it on your own interviews

Put one `.md` file per interview in a folder. Start the interviewer's lines with `Q:` and the customer's with `A:`.

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=your-key
python agent.py my-interviews --belief "Clinics lose money because patients forget appointments"
```

It uses `claude-sonnet-5-6`. Set `DISCOVERY_MODEL` to use another model. Your transcripts are sent to the Claude API, so ask your customers first and take names out.

## How it works

```mermaid
flowchart LR
    A[Interviews and your belief] --> B[Claude decides the next step]
    B --> C{Gate: did the customer say this?}
    C -- no --> B
    C -- yes --> D[Evidence]
    D --> E[Score]
    E --> F[Brief]
```

An agent is a loop: think, act, look at the result, go again. Claude chooses the steps. Plain code decides what counts.

| It cannot | Because |
|---|---|
| Use words that are not in the transcript | Every quote is looked up, word for word |
| Count the interviewer's words | "Owners feel shy, right?" "Maybe." proves nothing |
| Let one loud customer win | Each customer counts once per pain |
| Turn promises into demand | "I would pay" is worth 1. Paying is worth 4 |
| Stop early | `finish` is refused while an interview is unread |
| Suggest a vague test | A test needs a number that means pass and one that means fail |

**What a quote is worth:** paid 4, happened 3, habit 2, opinion 1, compliment 0. The idea that actions beat opinions comes from customer discovery practice, best known from Rob Fitzpatrick's book *The Mom Test*.

## Tested, and not tested yet

- **Tested:** 23 checks cover the gate, the score, the refusals and the full loop, with a stand-in for the Claude API.
- **Not tested yet:** a live run on real interviews.
- **Known limit:** the gate stops invented quotes. It cannot tell when Claude picks a real quote and judges it badly. Each quote comes with a reason, so read the reasons.

## Files

| File | What it does |
|---|---|
| [`agent.py`](agent.py) | The loop |
| [`gate.py`](gate.py) | Checks every quote. No AI in here |
| [`tools.py`](tools.py) | Everything the agent is allowed to do |
| [`scoring.py`](scoring.py) | Turns quotes into a ranking |
| [`prompt.md`](prompt.md) | The instructions Claude gets |

MIT licence. Built with Claude.
