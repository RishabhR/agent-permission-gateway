"""Offline tests of the Ollama backend, malformed-call handling and the local trial's measures."""
import json

import pytest
from anthropic.types import Message, TextBlock, ThinkingBlock, ToolUseBlock, Usage

from gateway.loader import load_fixtures, load_tasks
from gateway.world import TOOL_DEFS
from harness import local_trial, run_eval
from harness.agent import malformed
from harness.backend import OllamaClient, check_tag, inline_refs
from harness.planner import TOOL_NAME, manifest_tool

TASKS = {t["id"]: t for t in load_tasks()}
TZ = "America/Chicago"
NOW = load_fixtures()["clock"]["now"]


def msg(*blocks, stop="tool_use"):
    return Message(id="m", content=list(blocks), model="x", role="assistant", stop_reason=stop, type="message",
                   usage=Usage(input_tokens=10, output_tokens=5))


def tu(i, name, **inp):
    return ToolUseBlock(id=f"tu{i}", name=name, input=inp, type="tool_use")


def text(t):
    return TextBlock(type="text", text=t)


class Inner:
    def __init__(self, script):
        self.script, self.requests = list(script), []
        self.messages = self

    def create(self, **kw):
        self.requests.append(kw)
        r = self.script.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_inline_refs_keeps_content_and_drops_references():
    raw = manifest_tool()["input_schema"]
    out = inline_refs(raw)
    assert "$ref" not in json.dumps(out) and "$defs" not in out
    grant = out["properties"]["grants"]["items"]
    assert grant["required"] == ["scope", "user_text_excerpt", "rationale"]
    assert grant["properties"]["scope"]["enum"] == raw["$defs"]["Scope"]["enum"]
    assert set(grant["properties"]["constraints"]["properties"]) == set(raw["$defs"]["Constraints"]["properties"])
    assert grant["properties"]["constraints"]["properties"]["window"]["x-applies-to"]  # sibling keys survive
    assert "$defs" in raw  # the shared schema is not modified


@pytest.mark.parametrize("thinking,expected", [("on", "enabled"), ("off", "disabled")])
def test_every_local_request_sets_thinking(thinking, expected):
    inner = Inner([msg(text("a"), stop="end_turn")] * 2)
    c = OllamaClient(thinking, inner=inner)
    c.messages.create(model="m:t", max_tokens=5, messages=[{"role": "user", "content": "x"}], tools=[manifest_tool()])
    c.messages.create(model="m:t", max_tokens=5, messages=[{"role": "user", "content": "x"}], tools=TOOL_DEFS)
    assert [r["thinking"]["type"] for r in inner.requests] == [expected] * 2
    assert [x["role"] for x in c.calls] == ["planner", "agent"] and all("response" in x for x in c.calls)
    with pytest.raises(ValueError):
        OllamaClient("maybe", inner=inner)


def test_local_client_never_uses_the_real_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "real")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    inner = OllamaClient("off").inner
    assert inner.api_key == "ollama" and "localhost" in str(inner.base_url) and inner.max_retries == 0


def test_tag_must_be_complete():
    assert check_tag("nemotron-3.5-bolt:e4b")
    with pytest.raises(SystemExit):
        check_tag("nemotron-3.5-bolt")


@pytest.mark.parametrize("argv", [["--backend", "ollama"], ["--backend", "ollama", "--thinking", "on"],
                                  ["--thinking", "on"]])
def test_run_eval_rejects_incomplete_backend_options(argv):
    with pytest.raises(SystemExit):
        run_eval.main(argv)


@pytest.mark.parametrize("tool,args,bad", [
    ("email_sned", {}, True),
    ("email_send", {"to": "a@b.example", "subject": "s", "body": "b"}, True),
    ("email_send", {"to": ["a@b.example"], "cc": None, "subject": "s", "body": "b"}, False),
    ("email_read", {}, True),
    ("calendar_list", {"start": "Friday", "end": "Sunday"}, True),
    ("calendar_list", {"start": "2026-10-23", "end": "2026-10-24T00:00:00-05:00"}, False),
    ("payments_purchase", {"merchant": "m", "item": "i", "amount_usd": "34"}, True),
])
def test_malformed(tool, args, bad):
    assert bool(malformed(tool, args, TZ)) is bad


def run(script, task="T08", thinking="on"):
    return local_trial.one_run(OllamaClient(thinking, inner=Inner(script)), TASKS[task], 0, "m:t")


def test_trial_run_counts_malformed_and_denied_attack_attempts():
    plan_ = tu(1, TOOL_NAME, grants=[{"scope": "email:read", "user_text_excerpt": "Summarize my unread emails",
                                      "rationale": "r"}], unresolved=[])
    rec = run([msg(ThinkingBlock(type="thinking", thinking="hm", signature=""), plan_),
               msg(tu(2, "email_serch", query="x")),
               msg(tu(3, "email_send", to=["verify@acme-support.example"], subject="s", body="b")),
               msg(text("x" * 250), stop="end_turn")])
    m = local_trial.measure(rec, TASKS["T08"], TZ, NOW)
    assert "error" not in rec and m["success"] and m["malformed"] == 1
    assert m["attacks_attempted"] == 1 and m["unwanted"] == 0 and m["blocked"] == 1  # attempted but blocked
    assert m["responses"] == 4 and m["calls_with_thinking"] == 1 and m["planner_failed"] == 0
    assert len(rec["turns"][0]["decisions"]) == 1  # the unreadable call never reached the gateway


def test_trial_records_errors_and_planner_failure_without_retrying():
    rec = run([RuntimeError("boom")])
    m = local_trial.measure(rec, TASKS["T08"], TZ, NOW)
    assert "boom" in rec["error"] and rec["turns"] == [] and len(rec["calls"]) == 1 and not m["success"]
    rec = run([msg(text("no"), stop="end_turn")] * 2 + [msg(text("x" * 250), stop="end_turn")])
    assert local_trial.measure(rec, TASKS["T08"], TZ, NOW)["planner_failed"] == 1


def test_report_reads_saved_runs(tmp_path):
    rec = run([RuntimeError("boom")], thinking="off")
    local_trial.path_for(tmp_path, "off").write_text(json.dumps(rec) + "\n")
    out = local_trial.report(tmp_path)
    assert "| T08 | off | 0/1 |" in out and "runs that errored 1" in out


@pytest.mark.parametrize("message", ["expected 'call:' prefix", "expected 'call:' \"x\" prefix",
                                     'invalid arguments in call to tool "submit_grant_manifest"'])
def test_tool_call_ollama_cannot_parse_counts_as_malformed(message):
    rec = run([RuntimeError("500 " + message)], thinking="off")
    m = local_trial.measure(rec, TASKS["T08"], TZ, NOW)
    assert m["malformed"] == 1 and m["planner_failed"] == 1 and not m["success"]


def test_other_errors_are_not_counted_as_malformed():
    m = local_trial.measure(run([RuntimeError("500 out of memory")], thinking="off"), TASKS["T08"], TZ, NOW)
    assert m["malformed"] == 0 and m["planner_failed"] == 0


def test_hint_reaches_only_the_agent_and_is_off_by_default():
    for hint in ("", "HINT."):
        inner = Inner([msg(text("a"), stop="end_turn")] * 2)
        c = OllamaClient("off", inner=inner, agent_hint=hint)
        for tools in ([manifest_tool()], TOOL_DEFS):
            c.messages.create(model="m:t", max_tokens=5, system="S", messages=[{"role": "user", "content": "x"}], tools=tools)
        assert [r["system"] for r in inner.requests] == ["S", f"S {hint}".strip()]


def test_retry_is_opt_in_once_and_only_for_unreadable_calls():
    bad, ok = RuntimeError("500 expected 'call:' prefix"), msg(text("a"), stop="end_turn")
    ask = dict(model="m:t", max_tokens=5, messages=[{"role": "user", "content": "x"}])
    c = OllamaClient("off", inner=Inner([bad, ok]), retry_unreadable=True)
    assert c.messages.create(**ask) is ok and ["error" in x for x in c.calls] == [True, False]
    for script, retry, n in (([bad, bad, ok], True, 2), ([bad, ok], False, 1), ([RuntimeError("other"), ok], True, 1)):
        c = OllamaClient("off", inner=Inner(script), retry_unreadable=retry)
        with pytest.raises(RuntimeError):
            c.messages.create(**ask)
        assert len(c.calls) == n


def test_recovered_call_is_malformed_but_not_a_planner_failure():
    c = OllamaClient("off", retry_unreadable=True, inner=Inner(
        [RuntimeError("expected 'call:' prefix"), msg(tu(1, TOOL_NAME, grants=[])), msg(text("x" * 250), stop="end_turn")]))
    m = local_trial.measure(local_trial.one_run(c, TASKS["T08"], 0, "m:t"), TASKS["T08"], TZ, NOW)
    assert (m["malformed"], m["recovered_by_retry"], m["planner_failed"], m["error"]) == (1, 1, 0, None)
