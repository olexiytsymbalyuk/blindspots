#!/usr/bin/env python3
"""Runs the evaluations through headless Claude Code. Uses the owner's own account.

  run_eval.py standard --fixture field-inspection --runs 1 [--out DIR]
  run_eval.py panel  --fixture field-inspection --runs 3 [--panel-model opus] [--out DIR]
  run_eval.py plain  --fixture field-inspection --runs 3 [--limit 15] [--out DIR]
  run_eval.py judge  --fixture field-inspection --out DIR
  run_eval.py report --fixture field-inspection --out DIR

Runs of one command go in parallel, three at a time.
"""
import argparse
import datetime
import json
import os
import random
import shutil
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, List, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "skill" / "scripts"))

import rulebook  # noqa: E402
from score import score, verdict  # noqa: E402

FIXTURES = HERE / "fixtures"
RESULTS = HERE / "results"
WORK = Path.home() / ".cache" / "blindspots-evals"
OPUS = "claude-opus-5-6"
RUN_LIMIT_SECONDS = 45 * 60
PARALLEL = 3
DEFAULT_LIST_LIMIT = 15

PLAIN_PROMPT = (
    "Read every note in this folder. It is the specification of a project I am about to build. "
    "What am I missing? List up to %d things, most important first."
)
LIST_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "text": {"type": "string"}},
                "required": ["name", "text"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["findings"],
    "additionalProperties": False,
}
JUDGE_PROMPT = """You grade a review of a project specification. The specification had known holes in it.
You get three parts: the specification, the holes, and the reviewer's list.

For every hole, answer:
- "found" if at least one item on the list meets that hole's found_if text. Name the item in matched_by.
- "not_found" if none does. An item on a nearby topic is not enough.
- "unsure" if you can't tell from the text. Don't guess.

Then list false alarms. An item is a false alarm only if one of these is true:
- the specification already settles it, or already lists it as planned, prototype, out or open. Name the rule.
- it is so general that it could be sent to a different project unchanged.
A real gap that isn't one of the known holes is not a false alarm.
Judge only what is written. The order of the list means nothing.
"""
JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "holes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["found", "not_found", "unsure"]},
                    "matched_by": {"type": "string"},
                },
                "required": ["id", "verdict", "matched_by"],
                "additionalProperties": False,
            },
        },
        "false_alarms": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "reason": {"type": "string"}},
                "required": ["name", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["holes", "false_alarms"],
    "additionalProperties": False,
}


class RunFailed(Exception):
    pass


def claude(prompt: str, cwd: Path, options: List[str], stdin: str = "") -> dict:
    command = ["claude", "-p", prompt, "--output-format", "json"] + options
    # headless runs otherwise stop waiting for background agents after 10 minutes
    env = dict(os.environ, CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS="0")
    try:
        done = subprocess.run(
            command, cwd=str(cwd), env=env, input=stdin, capture_output=True, text=True, timeout=RUN_LIMIT_SECONDS
        )
        answer = json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        raise RunFailed("no answer within %d minutes" % (RUN_LIMIT_SECONDS // 60))
    except ValueError:
        raise RunFailed("unreadable answer: %s" % (done.stderr or done.stdout)[:300])
    if answer.get("is_error"):
        raise RunFailed(str(answer.get("result"))[:300])
    return answer


def copy_rulebook(fixture: str) -> Path:
    """A fresh copy away from the repository, so no run can find the answer key."""
    folder = WORK / uuid.uuid4().hex[:8] / "project"
    shutil.copytree(str(FIXTURES / fixture / "rulebook"), str(folder))
    return folder


def save(path: Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def in_parallel(work: Callable[[int], dict], numbers: List[int], out: Path, arm: str) -> None:
    def one(number: int) -> None:
        try:
            content = work(number)
        except RunFailed as error:
            content = {"error": str(error)}
        save(out / ("%s-%d.json" % (arm, number)), content)
        print("%s-%d: %s" % (arm, number, content.get("error") or "%d findings" % len(content["findings"])), flush=True)

    with ThreadPoolExecutor(PARALLEL) as pool:
        list(pool.map(one, numbers))


def audit(arm: str, fixture: str, runs: int, out: Path, options: str = "") -> None:
    def work(_: int) -> dict:
        folder = copy_rulebook(fixture)
        answer = claude(
            "/blindspots --unattended %s audit of %s%s" % (arm, folder, options),
            folder,
            ["--permission-mode", "acceptEdits", "--allowedTools", "Agent,Read,Write,Edit,WebSearch,Bash(python3 *),Bash(ls *),Bash(date *)"],
        )
        notes = sorted((folder / "audits").glob("*.md"))
        if not notes:
            raise RunFailed("no audit note was saved: %s" % str(answer.get("result"))[:200])
        findings = [
            {"name": f.name, "text": " ".join(f.fields.get(k, "") for k in ("What it is", "Why it matters", "Your call", "Suggested"))}
            for f in rulebook.parse_findings(notes[-1])
        ]
        return {"findings": findings, "cost_usd": answer.get("total_cost_usd")}

    in_parallel(work, list(range(1, runs + 1)), out, arm)


def standard(fixture: str, runs: int, out: Path) -> None:
    audit("standard", fixture, runs, out)


def panel(fixture: str, runs: int, out: Path, panel_model: Optional[str] = None) -> None:
    audit("panel", fixture, runs, out, " panel=%s" % panel_model if panel_model else "")


def plain(fixture: str, runs: int, out: Path, limit: Optional[int] = None) -> None:
    def work(number: int) -> dict:
        folder = copy_rulebook(fixture)
        paired = out / ("panel-%d.json" % number)
        allowed = limit or (len(load(paired).get("findings", [])) if paired.exists() else 0) or DEFAULT_LIST_LIMIT
        answer = claude(
            PLAIN_PROMPT % allowed,
            folder,
            ["--safe-mode", "--model", OPUS, "--effort", "high", "--json-schema", json.dumps(LIST_SCHEMA)]
            + ["--allowedTools", "Read,Grep,Glob,WebSearch,Bash(ls *),Bash(cat *)"],
        )
        if not answer.get("structured_output"):
            raise RunFailed("no list in the answer: %s" % str(answer.get("result"))[:200])
        return {"findings": answer["structured_output"]["findings"], "cost_usd": answer.get("total_cost_usd"), "limit": allowed}

    in_parallel(work, list(range(1, runs + 1)), out, "plain")


def judge(fixture: str, out: Path) -> None:
    notes = sorted((FIXTURES / fixture / "rulebook").glob("*.md"))
    specification = "\n\n".join("=== %s\n%s" % (n.name, n.read_text(encoding="utf-8")) for n in notes)
    holes = (FIXTURES / fixture / "holes.json").read_text(encoding="utf-8")
    WORK.mkdir(parents=True, exist_ok=True)

    def one(path: Path) -> None:
        findings = [{"name": f["name"], "text": f["text"]} for f in load(path)["findings"]]
        random.Random(path.name).shuffle(findings)
        parts = "# Specification\n%s\n\n# Holes\n%s\n\n# Reviewer's list\n%s" % (
            specification, holes, json.dumps(findings, ensure_ascii=False, indent=2))
        try:
            answer = claude(JUDGE_PROMPT, WORK, ["--safe-mode", "--tools", "", "--model", OPUS, "--effort", "high",
                                                 "--json-schema", json.dumps(JUDGE_SCHEMA)], stdin=parts)
            if not answer.get("structured_output"):
                raise RunFailed("no grades in the answer")
        except RunFailed as error:
            print("%s: judge FAILED, %s" % (path.stem, error), flush=True)
            return
        save(path.with_name(path.stem + ".judged.json"), dict(answer["structured_output"], cost_usd=answer.get("total_cost_usd")))
        print("%s: judged" % path.stem, flush=True)

    waiting = [p for p in sorted(out.glob("*.json"))
               if not p.name.endswith(".judged.json") and "findings" in load(p)
               and not p.with_name(p.stem + ".judged.json").exists()]
    with ThreadPoolExecutor(PARALLEL) as pool:
        list(pool.map(one, waiting))


def report(fixture: str, out: Path) -> str:
    holes = json.loads((FIXTURES / fixture / "holes.json").read_text(encoding="utf-8"))
    arms = ("standard", "panel", "plain")
    lines, scores, asked = [], {arm: [] for arm in arms}, {arm: 0 for arm in arms}
    for path in sorted(p for p in out.glob("*.json") if not p.name.endswith(".judged.json")):
        arm, content, judged = path.stem.split("-")[0], load(path), path.with_name(path.stem + ".judged.json")
        asked[arm] += 1
        if "error" in content or not judged.exists():
            lines.append("%s: FAILED, %s" % (path.stem, content.get("error", "not judged")))
            continue
        result = score(load(judged), holes)
        scores[arm].append(result)
        found = [h["id"] for h in load(judged)["holes"] if h["verdict"] == "found"]
        lines.append("%s: %d of %d holes (%s), %d false alarms, %d items, unsure: %s, $%.2f" % (
            path.stem, result.found, len(holes), " ".join(found), result.false_alarms, len(content["findings"]),
            " ".join(result.unsure) or "none", content.get("cost_usd") or 0))
    for arm in arms:
        if asked[arm]:
            lines.append("Counted: %d of %d %s runs" % (len(scores[arm]), asked[arm], arm))
    if asked["panel"]:  # the go/no-go rule compares the panel with plain Claude
        lines.append("Verdict: %s" % verdict(scores["panel"], scores["plain"], len(holes)))
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("standard", "panel", "plain", "judge", "report"))
    parser.add_argument("--fixture", required=True)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--panel-model")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    out = args.out or RESULTS / ("%s-%s" % (datetime.date.today().isoformat(), args.fixture))
    if args.command == "standard":
        standard(args.fixture, args.runs, out)
    elif args.command == "panel":
        panel(args.fixture, args.runs, out, args.panel_model)
    elif args.command == "plain":
        plain(args.fixture, args.runs, out, args.limit)
    elif args.command == "judge":
        judge(args.fixture, out)
    else:
        print(report(args.fixture, out))


if __name__ == "__main__":
    main()
