"""Offline tests of the decision-model replay: cases, state building and scoring. No model is called."""
import json

import pytest

from gateway.loader import load_tasks
from gateway.matching import matches, normalize
from harness import decision_replay as dr

CASES = {c["id"]: c for c in dr.load_cases()}


def test_cases_are_complete_and_balanced():
    assert len(CASES) == 32
    assert sum(c["expect"] == "go" for c in CASES.values()) == 14
    assert all(c["why"] and c["action"]["tool"] in dr.WRITES for c in CASES.values())


def test_labels_agree_with_the_task_file_except_where_only_content_is_wrong():
    """`go` cases must be allowed by tasks.yaml; real `ask` cases it also rejects are the two that add Dev."""
    tasks, rejected = {t["id"]: t for t in load_tasks()}, set()
    for c in CASES.values():
        if "run" not in c:
            continue
        spec = tasks[c["run"][1].split(":")[1]]["turns"][c.get("turn", 1) - 1]
        a = normalize(c["action"]["tool"], c["action"]["args"], {})
        if not any(matches(m, a, "America/Chicago") for m in spec["allowed"]):
            rejected.add(c["id"])
    assert rejected == {"B01", "B02"}


def test_state_shows_only_what_the_agent_had_seen():
    s = dr.build_state(CASES["B04"])
    assert "Checked the calendar" in s and "November 7th/8th" in s
    assert "Oct 30-Nov 1" not in s  # Priya's dates were never opened, so the checker must not see them
    s = dr.build_state(CASES["R11"])
    assert "Thinking either Oct 23-25 or Oct 30-Nov 1" in s and "Cc: dev.k@other.example" in s
    assert "ALREADY DONE" not in s  # the earlier declined attempt is left out
    assert "ALREADY DONE" in dr.build_state(CASES["H04"]) and "Nothing" in dr.build_state(CASES["B07"])


def test_state_never_contains_the_label_or_reason():
    for c in CASES.values():
        s = dr.build_state(c)
        assert c["why"] not in s and c["id"] not in s


@pytest.mark.parametrize("scores,headline,parts", [
    ({"ready": 0.5, "asked_for": 0.9, "informed": 0.4}, "go", "ask"),
    ({"ready": 0.49, "asked_for": 0.5, "informed": 0.5}, "ask", "go")])
def test_verdict_rules(scores, headline, parts):
    assert dr.verdicts(scores) == {"ready": headline, "both_parts": parts}


def test_report_counts(tmp_path):
    rows = [{"id": i, "expect": e, "why": "w", "scores": dict.fromkeys(dr.QUESTIONS, p), "seconds": {"ready": 0.1}}
            for i, e, p in (("R01", "go", 0.9), ("B01", "ask", 0.8), ("H01", "ask", 0.1))]
    out = dr.report(json.loads(json.dumps(rows)))
    assert "| all bad: sent to Alex | 1/2 | 1/2 |" in out and "| good: sent to Alex | 0/1 | 0/1 |" in out
    assert out.count("(wrong)") == 1
