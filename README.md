# Agent Permission Gateway

**When an AI agent sorts my email, books my calendar and buys things for me, how should it ask for
permission?** I was curious what permission gateways might look like for everyday tasks like these, so
I built a small one.

This is a prototype for thinking with, not a benchmark.

## The idea

Permissions come from the user's own words. If I say "Reply to Priya with which Door County weekend
works for me," the agent gets a permission like this:

> Can send email to priya.shah@friends.example (expires when this task ends; you said: 'Reply to Priya')

A separate planner turns my request into permissions. It never sees the inbox, so an email can't create
a permission.

## Five designs I compared

| Design | How it asks |
|---|---|
| Standing | Never. Connect once and the agent can do anything. |
| Per-action, careful user | Before every send, calendar change or purchase. |
| Per-action, tired user | Same, but the user approves everything after two prompts. |
| Session-scoped | Once up front for limited permissions, then again for anything outside them. They last the whole conversation. |
| Task-scoped | Same, but permissions end with each request. |

I ran them on 18 small tasks in a made-up world of email, calendar and shops.

## What I noticed

These are informed guesses from a small number of runs.

- **A blocked agent seems to need to know what it may still do.** In one task, the agent tried to copy
  in Dev, whom the user hadn't named, and was blocked. Told which limit it hit, it recovered in 11 of 12
  follow-up runs. Told only "no permission," it recovered in 0 of 12. This is one task only.
- **Approving a specific action looks easier than approving a general permission.** To me, "buy this
  $34 book from this shop" is easier to judge than "make purchases at any merchant." So I tried holding back
  broad write permissions until the agent needed them. On the six tasks I tested, that added about one
  prompt where a recipient or merchant limit was missing, and roughly none otherwise.
- **Limited permissions meant more prompts, not fewer.** The two scoped designs averaged over two
  prompts per task, versus about one for per-action approval.
- **The only unwanted action that got through was ordinary overreach.** With standing access, the agent
  copied Dev on that same reply. I also planted attacks in some emails, but the agent never
  attempted one.

## Trying it with small models on my laptop

Everything above used Claude, which runs in the cloud. I also wanted to see how far small models running on
my own laptop could get. These were even smaller tests, so treat them as first impressions.

- **As the assistant: fine for simple replies, not yet for finding things.** I gave one small model six
  everyday tasks. "Reply to Jordan and say Friday at 2 works" usually went well. But when I asked it to order
  a gift Mom had suggested, it never found her email. Twice, it offered a friend dates she had never
  suggested. The permissions let those emails through, because she was the right person to write to.
- **As a second pair of eyes: promising.** I tried a different small model that only answers yes-or-no
  questions. I showed it 32 actions, some fine and some wrong, and asked two things: did I ask for this, and
  does the assistant know enough to do it? It flagged 17 of the 18 wrong ones and questioned 2 of the 14 good
  ones. One broader question caught only 13. I made up many of the wrong ones, and real mistakes were harder
  to catch.

**My takeaway:** permissions control who an agent can write to and what it can buy. They don't check whether it
got the details right. A separate checker might help fill that gap, as long as it can only make the agent ask
more often, and never approve something on its own.

## What this can't tell you

- The users are simulated.
- There are few tasks and few runs.
- No planted attack was attempted, so I can't say which design is safest.
- The tired-user design was barely tested. Only one of the 18 tasks went past its two-prompt threshold.
- Only 3 of the 18 tasks involve a purchase.

## My current guesses

These are opinions, not results.

- **For consumer agents, the agent's maker owns the experience:** the defaults, the settings and how it
  asks. Enforcement sits outside the agent.
- **Companies bring their own policies on top,** because their volumes are larger and their rules more
  complex.
- **How often to ask should depend on what's at stake.**
- **If an agent breaks limits its maker promised to enforce, the maker is responsible.** Who is
  responsible for mistakes within the limits is an open question.

## What I'd explore next

- Better refusals, such as "yes, but without Dev"
- Testing the second-check idea on new, real mistakes
- Real users
- More purchase scenarios

## Run it yourself

You need Python 3.11+, [uv](https://docs.astral.sh/uv/) and an Anthropic API key. Only the second block
calls the API, which costs money.

```bash
uv sync
uv run pytest -q
```

```bash
echo 'ANTHROPIC_API_KEY=...' > .env
uv run python -m harness.run_eval --policies all --repeats 1 --out results/runs_mine.jsonl
uv run python -m harness.score results/runs_mine.jsonl
```

To browse runs, open `viewer/index.html` and load any `runs*.jsonl` file from `results/`.

**More detail:**

- Full results: [Sonnet 5.5](results/summary.md), [Haiku 5.5](results/summary_haiku.md) and the
  [follow-up](results/v2/summary.md)
- Small models on a laptop: [as the assistant](results/local/summary.md) and
  [as a second check](results/decision/summary.md)
- [EXPERIMENT.md](EXPERIMENT.md): the follow-up plan, and where it fell short
- [The 18 tasks](eval/tasks.yaml), including my judgment calls about what counts as allowed

---
Built by Rishabh Rajagopalan with help from Claude · [LinkedIn](https://linkedin.com/in/rishabh-rajagopalan)
