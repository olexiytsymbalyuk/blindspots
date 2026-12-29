"""Drives run_eval.py against a stand-in for the claude command."""
import json
import os
import stat
import sys
from pathlib import Path

import pytest

import run_eval

FAKE = '''#!%s
import json, os, sys
from pathlib import Path
log = Path(os.environ["FAKE_LOG"])
call = {"args": sys.argv[1:], "stdin": sys.stdin.read(), "cwd": os.getcwd(),
        "files": sorted(p.name for p in Path(".").rglob("*") if p.is_file())}
with log.open("a") as f:
    f.write(json.dumps(call) + "\\n")
answer = json.loads(os.environ["FAKE_ANSWER"])
if "/blindspots" in " ".join(sys.argv) and os.environ.get("FAKE_AUDIT"):
    Path("audits").mkdir(exist_ok=True)
    Path("audits/2027-01-01-1.md").write_text(os.environ["FAKE_AUDIT"], encoding="utf-8")
print(json.dumps(answer))
''' % sys.executable

AUDIT = """---
type: standard
finished: 2027-01-01T10:00
---
# Merged list
## F1 · Lost tablet · missing area
- What it is: a stolen device
- Status: decide now, iteration 1
## F2 · Glare · missing area
- What it is: sunlight
- Status: out
# Dropped
- Login · covered (R39)
"""


@pytest.fixture
def claude(tmp_path, monkeypatch):
    binary = tmp_path / "bin/claude"
    binary.parent.mkdir()
    binary.write_text(FAKE)
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", "%s:%s" % (binary.parent, os.environ["PATH"]))
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "log"))
    monkeypatch.setattr(run_eval, "WORK", tmp_path / "work")

    def configure(answer, audit=""):
        monkeypatch.setenv("FAKE_ANSWER", json.dumps(answer))
        monkeypatch.setenv("FAKE_AUDIT", audit)

    configure.calls = lambda: [json.loads(line) for line in (tmp_path / "log").read_text().splitlines()]
    return configure


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def test_panel_run_saves_the_cards_of_the_audit_note(claude, tmp_path):
    claude({"is_error": False, "result": "done", "total_cost_usd": 1.5}, AUDIT)
    run_eval.panel("field-inspection", 1, tmp_path / "out")
    saved = load(tmp_path / "out/panel-1.json")
    assert [f["name"] for f in saved["findings"]] == ["Lost tablet", "Glare"]
    assert saved["cost_usd"] == 1.5


@pytest.mark.parametrize("arm, asks_for", [("standard", "--unattended standard audit of"), ("panel", "--unattended panel audit of")])
def test_each_audit_asks_for_its_own_kind(claude, tmp_path, arm, asks_for):
    claude({"is_error": False, "result": "done", "total_cost_usd": 1}, AUDIT)
    getattr(run_eval, arm)("field-inspection", 1, tmp_path / "out")
    assert len(load(tmp_path / ("out/%s-1.json" % arm))["findings"]) == 2
    assert asks_for in " ".join(claude.calls()[-1]["args"])


def test_report_on_one_audit_alone_gives_no_verdict(tmp_path):
    judged = {"holes": [{"id": "H1", "verdict": "found"}], "false_alarms": []}
    (tmp_path / "standard-1.json").write_text(json.dumps({"findings": [], "cost_usd": 1}))
    (tmp_path / "standard-1.judged.json").write_text(json.dumps(judged))
    text = run_eval.report("field-inspection", tmp_path)
    assert "standard-1: 1 of 10 holes" in text and "1 of 1 standard runs" in text
    assert "Verdict" not in text


def test_no_run_can_see_the_answer_key(claude, tmp_path):
    claude({"is_error": False, "result": "", "total_cost_usd": 0, "structured_output": {"findings": []}}, AUDIT)
    run_eval.panel("field-inspection", 1, tmp_path / "out")
    run_eval.plain("field-inspection", 1, tmp_path / "out")
    fixtures = str(run_eval.FIXTURES)
    for call in claude.calls():
        assert "holes.json" not in call["files"] and "00 — Map.md" in call["files"]
        assert not call["cwd"].startswith(fixtures) and fixtures not in " ".join(call["args"])


def test_plain_may_list_as_many_as_its_paired_panel_run(claude, tmp_path):
    claude({"is_error": False, "result": "", "total_cost_usd": 0, "structured_output": {"findings": []}}, AUDIT)
    run_eval.panel("field-inspection", 1, tmp_path / "out")
    run_eval.plain("field-inspection", 1, tmp_path / "out")
    assert "List up to 2 things" in " ".join(claude.calls()[-1]["args"])


@pytest.mark.parametrize("answer", [{"is_error": True, "result": "limit reached"}, {"is_error": False, "result": "ok"}])
def test_a_failed_run_is_recorded_as_failed_not_as_zero_findings(claude, tmp_path, answer):
    # second case: the run ended normally but wrote no audit note
    claude(answer)
    run_eval.panel("field-inspection", 1, tmp_path / "out")
    saved = load(tmp_path / "out/panel-1.json")
    assert saved["error"] and "findings" not in saved


def test_judge_gets_the_holes_but_not_which_arm_wrote_the_list(claude, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "panel-1.json").write_text(json.dumps({"findings": [{"name": "Lost tablet", "text": "stolen"}]}))
    judgement = {"holes": [{"id": "H2", "verdict": "found", "matched_by": "Lost tablet"}], "false_alarms": []}
    claude({"is_error": False, "result": "", "total_cost_usd": 0, "structured_output": judgement})
    run_eval.judge("field-inspection", out)
    assert load(out / "panel-1.judged.json")["holes"] == judgement["holes"]
    call = claude.calls()[-1]
    assert "Lost tablet" in call["stdin"] and '"H10"' in call["stdin"]
    assert "panel" not in (call["stdin"] + " ".join(call["args"])).lower()


def test_report_leaves_out_failed_runs_and_names_them(tmp_path):
    good = {"holes": [{"id": "H%d" % n, "verdict": "found"} for n in range(1, 9)], "false_alarms": []}
    weak = {"holes": [{"id": "H1", "verdict": "found"}], "false_alarms": []}
    for name, content in {
        "panel-1.json": {"findings": [], "cost_usd": 2}, "panel-1.judged.json": good,
        "panel-2.json": {"error": "limit reached"},
        "plain-1.json": {"findings": [], "cost_usd": 1}, "plain-1.judged.json": weak,
    }.items():
        (tmp_path / name).write_text(json.dumps(content))
    text = run_eval.report("field-inspection", tmp_path)
    assert "panel-2: FAILED, limit reached" in text
    assert "Verdict: pass" in text and "1 of 2 panel runs" in text
