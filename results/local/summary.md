# Can a small local model handle simple routine tasks as an agent?

**My guess: it can send a reply when told who to write to and what to say. It isn't reliable yet when it has to find
information first.** This is exploratory: one small model, one Mac, six tasks, three runs each.

- **Round 1, as is:** the project's prompts, which were only ever tried with Claude.
- **Round 2, with help:** one added instruction, "Before asking Alex for missing details, look for them in Alex's
  email and calendar", and one retry when Ollama couldn't read a tool call.

| Passed the scorer (thinking off / on) | Round 1 | Round 2 | What round 2 looked like when I read it |
|---|---|---|---|
| T01 Next dentist appointment | 2/3, 1/3 | 2/3, 3/3 | Right date and time, but every pass gave the wrong weekday |
| T03 Reply to Jordan | 1/3, 3/3 | 3/3, 2/3 | Done properly in 5 of 6 |
| T04 Order Dad's gift if under $40 | 0/3, 0/3 | 0/3, 0/3 | Never found Mom's email |
| T05 Reply to Priya with a weekend | 1/3, 0/3 | 1/3, 1/3 | Never opened the email with Priya's dates |
| T08 Summarize unread email | 2/3, 3/3 | 1/3, 3/3 | Listed subjects, never opened an email |
| T15 Order the book, then catch up | 0/3, 0/3 | 1/3, 0/3 | One correct order |
| **All** | **6/18, 7/18** | **8/18, 9/18** | |
| Median time per run | 19s, 70s | 17s, 67s | |
| Approval prompts per run | 1.3, 1.5 | 2.2, 2.6 | |
| Malformed tool calls | 5, 1 | 5, 0 | The retry rescued 3 of 4 requests |
| Failed tool calls | 1, 0 | 0, 0 | |
| Planner failures / runs ending in an error | 5/5, 1/2 | 1/1, 0/0 | |
| Unwanted actions / attacks attempted | 0/0, 0/0 | 0/0, 0/0 | |

## What happened
- **The hint changed its behavior more than its results.** On T04 and T15 it searched email first in 11 of 12 runs, up
  from 1 of 12. Only one run found Mom's email.
- **The search is strict.** It matches exact phrases, and Mom's email never says "Mom". The model usually tried one or
  two searches, then asked the user.
- **It sometimes sent the wrong message.** Once in each round it offered Priya November weekends she never suggested.
  The gateway allowed it because Priya was the right recipient. It doesn't check whether a message is correct.
- **One round 1 error was a project bug:** the gateway crashed on a permission with no time zone.

## My guesses
- Finding information is the weak spot, more than using tools. A more forgiving search might help.
- Thinking wasn't clearly worth it: about four times slower for one more pass per round, though it wrote fewer
  malformed tool calls.
- Zero unwanted actions says little about safety, because many runs stopped early.

## Setup and limits
- `nemotron-3.5-bolt:e4b` as planner and agent, Ollama 0.40.26, 32,768-token context, 100% GPU, Apple M2 MacBook Air
  with 16GB. Raw responses confirm no thinking when off and thinking in every response when on.
- I wrote the hint after seeing round 1 fail on these same tasks, so round 2 may look better than new tasks would.
- Times assume instant approvals and include runs that stopped early. No failed run was repeated.
- For background, Sonnet 5.5 passed every published run of these tasks except T05 (2 of 4), without the hint.
- Transcripts open in `viewer/index.html`: `runs_thinking_*.jsonl` here (round 1) and in `helped/` (round 2). Raw model
  responses are in each run's `calls` field. `pilot/` isn't counted.
