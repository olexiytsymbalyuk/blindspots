#!/usr/bin/env python3
"""Reads a project rulebook, checks it, counts it and says when it is ready.

Usage: rulebook.py check|counts|next-rule|next-finding|ready <project> [iteration]

Never changes a note. Exit codes: 0 fine, 1 problems found or not ready, 2 wrong usage.
"""
import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

STATUSES = ("decided", "planned", "prototype", "out", "open")
MAP_NOTE = "00 — Map.md"
WAITING_NOTE = "Blind spots.md"
AUDIT_TYPES = ("standard", "panel")
CLARITY_CHECK = "clarity"
SEPARATOR = " · "

AREA_NOTE = re.compile(r"^(\d\d) — (.+)\.md$")
RULE_START = re.compile(r"^\s*[-*]\s+R(\d+)\b")
# lines somebody clearly meant as a rule: "1. R2 ·", "- [ ] R2 ·", "- **R2** ·", "r2 ·"
MEANT_AS_RULE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?(?:\[.\]\s+)?(?:\*\*|__|~~)?[Rr](\d+)(?:\*\*|__|~~)?\s+·\s")
ITERATION = re.compile(r"^iteration (\d+)$")
ITERATION_LINE = re.compile(r"^\s*[-*]\s+Iteration (\d+) · defined (\S+)(?: · (.*))?")
CARD_START = re.compile(r"^##\s+F(\d+)\b")
CARD_FIELD = re.compile(r"^\s*[-*]\s+([^:]+):\s*(.*)$")
CARD_STATUS = re.compile(r"^(?:(?:decide now|planned), iteration \d+|prototype|out)$")
NEEDS = re.compile(r'\(needs:?\s+((?:["“”][^"“”]*["“”]|[^()"“”])*)\)', re.IGNORECASE)
HIDDEN_NEEDS = re.compile(r"\([^()]*\bneeds\b[^()]*\bR\d+[^()]*(?:\)|$)", re.IGNORECASE)
QUOTED = re.compile(r'["“”]([^"“”]*)["“”]')
SEPARATORS = re.compile(r"[,;]|\band\b")
CONFLICT = re.compile(r"\bconflicts with (R\d+(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)R\d+)*)", re.IGNORECASE)
WIKILINK = re.compile(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]")
BOLD_NAME = re.compile(r"^\*\*(.+?)\*\*")
NAME_LENGTH = 40
AUDIT_FIELD = re.compile(r"^(type|finished|checked):\s*['\"]?(.+?)['\"]?\s*$")
TIME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d")


@dataclass
class Rule:
    number: int
    status: str
    iteration: Optional[int]
    text: str
    area: str
    file: str
    line: int


@dataclass
class Link:
    kind: str  # "needs" or "conflict"
    target: Optional[int]  # None when no rule describes the thing yet
    thing: str = ""
    guess: bool = False


@dataclass
class Finding:
    number: int
    name: str
    kind: str
    fields: Dict[str, str] = field(default_factory=dict)
    file: str = ""
    line: int = 0


def note_name(path: Path) -> str:
    # macOS can store accented letters as two characters; compare and show one form
    return unicodedata.normalize("NFC", path.name)


def _lines(path: Path) -> List[str]:
    return path.read_text(encoding="utf-8").splitlines()


def area_notes(project: Path) -> List[Tuple[str, Path]]:
    notes = []
    for path in sorted(project.glob("*.md"), key=note_name):
        match = AREA_NOTE.match(note_name(path))
        if match and match.group(1) != "00":
            notes.append((match.group(2), path))
    return notes


def _scan_rules(project: Path) -> Tuple[List[Rule], List[str], int]:
    """Readable rules, problems, and the highest number seen even on broken lines."""
    rules, problems, highest = [], [], 0
    for area, path in area_notes(project):
        for line, raw in enumerate(_lines(path), start=1):
            start = RULE_START.match(raw) or MEANT_AS_RULE.match(raw)
            if not start:
                continue
            number, where = int(start.group(1)), "%s:%d" % (note_name(path), line)
            highest = max(highest, number)
            parts = raw.strip().split(SEPARATOR, 3)
            if len(parts) != 4 or not RULE_START.match(raw):
                problems.append(
                    "%s: can't read this rule, expected '- R1 · status · iteration 1 · text': %s" % (where, raw.strip())
                )
                continue
            _, status, placed, text = (part.strip() for part in parts)
            iteration = ITERATION.match(placed)
            if status not in STATUSES:
                problems.append("%s: R%d has unknown status '%s'" % (where, number, status))
            elif not iteration and placed != "unsorted":
                problems.append("%s: R%d: can't read the iteration '%s'" % (where, number, placed))
            elif status == "planned" and not iteration:
                problems.append("%s: R%d: planned rules need an iteration" % (where, number))
            else:
                value = int(iteration.group(1)) if iteration else None
                rules.append(Rule(number, status, value, text, area, note_name(path), line))
    read = {path for _, path in area_notes(project)}
    for path in sorted(set(project.glob("*.md")) - read, key=note_name):
        lost = [int(match.group(1)) for match in map(MEANT_AS_RULE.match, _lines(path)) if match]
        if lost:
            highest = max([highest] + lost)
            problems.append(
                "%s: R%d and any other rules here are not read. Rules belong in notes named like "
                "'02 — Storage.md', with two digits and a long dash" % (note_name(path), lost[0])
            )
    return rules, problems, highest


def _scan_findings(note: Path) -> Tuple[List[Finding], List[str], int]:
    findings, problems, highest = [], [], 0
    current = None
    if not note.exists():
        return findings, problems, highest
    for line, raw in enumerate(_lines(note), start=1):
        if raw.startswith("#"):
            current = None
            start = CARD_START.match(raw)
            if not start:
                continue
            number = int(start.group(1))
            highest = max(highest, number)
            parts = raw[2:].strip().split(SEPARATOR)
            if len(parts) < 3:
                problems.append("%s:%d: can't read this card, expected 'F1 · name · kind': %s" % (note_name(note), line, raw))
                continue
            name = SEPARATOR.join(parts[1:-1]).strip()
            current = Finding(number, name, parts[-1].strip(), {}, note_name(note), line)
            findings.append(current)
        elif current is not None:
            match = CARD_FIELD.match(raw)
            if match:
                current.fields[match.group(1).strip()] = match.group(2).strip()
    return findings, problems, highest


def _scan_links(rule: Rule) -> Tuple[List[Link], List[str]]:
    """The links written in a rule, and the parts of a needs list that make no sense."""
    found, unreadable = [], []
    for group in NEEDS.findall(rule.text):
        quoted = QUOTED.findall(group)
        plain = QUOTED.sub('""', group)  # so that commas and "and" inside quotes don't count
        if not quoted and not re.search(r"R\d", plain):
            continue  # ordinary text, like "(needs a permit)"
        things = iter(quoted)
        for part in (part.strip() for part in SEPARATORS.split(plain)):
            number = re.match(r"^R(\d+)(\??)$", part)
            if part == '""':
                found.append(Link("needs", None, next(things).strip()))
            elif number:
                found.append(Link("needs", int(number.group(1)), "", bool(number.group(2))))
            elif part:
                unreadable.append("the link '%s'" % part)
    unreadable.extend("the links in '%s'" % text for text in HIDDEN_NEEDS.findall(NEEDS.sub("", rule.text)))
    for numbers in CONFLICT.findall(rule.text):
        found.extend(Link("conflict", int(number)) for number in re.findall(r"\d+", numbers))
    return found, unreadable


def links(rule: Rule) -> List[Link]:
    return _scan_links(rule)[0]


def short_name(rule: Rule) -> str:
    """The bold name at the start of a rule, or else its first few words."""
    text = WIKILINK.sub(r"\1", rule.text)
    bold = BOLD_NAME.match(text)
    if bold:
        return bold.group(1).strip().rstrip(":").strip()
    text = CONFLICT.sub("", NEEDS.sub("", text).replace("(Claude's pick)", "")).strip()
    if len(text) <= NAME_LENGTH:
        return text
    return text[: NAME_LENGTH + 1].rsplit(" ", 1)[0][:NAME_LENGTH].rstrip(" ,;:.") + "…"


def _link_problems(rules: List[Rule]) -> List[str]:
    problems, known = [], {rule.number for rule in rules}
    for rule in rules:
        where = "%s:%d: R%d" % (rule.file, rule.line, rule.number)
        found, unreadable = _scan_links(rule)
        for part in unreadable:
            problems.append("%s: can't read %s, expected (needs R4, R5?, \"a thing\")" % (where, part))
        for link in found:
            if link.target == rule.number:
                problems.append("%s can't %s itself" % (where, "need" if link.kind == "needs" else "contradict"))
            elif link.target is not None and link.target not in known:
                problems.append("%s: links to R%d, but R%d doesn't exist" % (where, link.target, link.target))
    return problems


def parse_rules(project: Path) -> List[Rule]:
    return _scan_rules(project)[0]


def parse_findings(note: Path) -> List[Finding]:
    return _scan_findings(note)[0]


def check(project: Path) -> List[str]:
    rules, problems, _ = _scan_rules(project)
    first_use = {}  # type: Dict[int, Rule]
    for rule in rules:
        first = first_use.setdefault(rule.number, rule)
        if first is not rule:
            problems.append(
                "%s:%d: R%d is already used in %s:%d" % (rule.file, rule.line, rule.number, first.file, first.line)
            )
    problems.extend(_link_problems(rules))
    problems.extend(_time_problems(project))
    findings, card_problems, _ = _scan_findings(project / WAITING_NOTE)
    problems.extend(card_problems)
    for finding in findings:
        status = finding.fields.get("Status", "")
        if not CARD_STATUS.match(status):
            problems.append(
                "%s:%d: can't read the status of F%d: '%s'" % (finding.file, finding.line, finding.number, status)
            )
    return problems


def counts(project: Path) -> Dict[str, Dict[str, int]]:
    result = {}  # type: Dict[str, Dict[str, int]]
    for rule in parse_rules(project):
        area = result.setdefault(rule.area, {})
        area[rule.status] = area.get(rule.status, 0) + 1
    return result


def next_rule(project: Path) -> int:
    return _scan_rules(project)[2] + 1


def next_finding(project: Path) -> int:
    notes = [project / WAITING_NOTE] + sorted((project / "audits").glob("*.md"))
    return max(_scan_findings(note)[2] for note in notes) + 1


def iterations(project: Path) -> Dict[int, Tuple[str, str]]:
    """When each iteration was defined, and its goal."""
    note, found = project / MAP_NOTE, {}  # type: Path, Dict[int, Tuple[str, str]]
    for match in map(ITERATION_LINE.match, _lines(note) if note.exists() else []):
        if match:
            found.setdefault(int(match.group(1)), (match.group(2), (match.group(3) or "").strip()))
    return found


def time_problem(text: str) -> str:
    """Why a time can't be compared with others, or an empty text. They are compared as text."""
    if not TIME.match(text):
        return "can't read the time '%s', expected one like 2026-12-30T14:05" % text
    if text[:16] > datetime.now().strftime("%Y-%m-%dT%H:%M"):
        return "the time %s lies in the future" % text
    return ""


def _time_problems(project: Path) -> List[str]:
    problems, note = [], project / MAP_NOTE
    for line, raw in enumerate(_lines(note) if note.exists() else [], start=1):
        match = ITERATION_LINE.match(raw)
        problem = time_problem(match.group(2)) if match else ""
        if problem:
            problems.append("%s:%d: iteration %s: %s" % (MAP_NOTE, line, match.group(1), problem))
    for name, fields in _review_fields(project):
        if fields.get("type") in AUDIT_TYPES + (CLARITY_CHECK,):
            problem = time_problem(fields.get("finished", ""))
            if problem:
                problems.append("audits/%s: finished: %s" % (name, problem))
    return problems


def _review_fields(project: Path) -> List[Tuple[str, Dict[str, str]]]:
    return [
        (note_name(note), dict(match.groups() for match in map(AUDIT_FIELD.match, _lines(note)[:20]) if match))
        for note in sorted((project / "audits").glob("*.md"))
    ]


def _reviews(project: Path, kinds: Tuple[str, ...], since: str) -> List[Dict[str, str]]:
    """The header fields of every audit note of these kinds that finished after a moment."""
    return [
        fields for _, fields in _review_fields(project)
        if fields.get("type") in kinds and not time_problem(fields.get("finished", "")) and fields["finished"] >= since
    ]


def in_iteration(project: Path, iteration: int) -> List[Rule]:
    return [rule for rule in parse_rules(project) if rule.iteration == iteration and rule.status != "out"]


def unchecked(project: Path, iteration: int) -> List[int]:
    """Rules of an iteration that no clarity check has covered since it was defined."""
    since = iterations(project)[iteration][0]
    seen = {
        int(number) for fields in _reviews(project, (CLARITY_CHECK,), since)
        for number in re.findall(r"\bR(\d+)\b", fields.get("checked", ""))
    }
    return [rule.number for rule in in_iteration(project, iteration) if rule.number not in seen]


def _label(rule: Rule) -> str:
    return "R%d (%s)" % (rule.number, short_name(rule))


def _contradictions(project: Path, iteration: int) -> Tuple[List[str], List[str]]:
    """Contradictions that touch an iteration: those that block it, and those that can wait."""
    rules = {rule.number: rule for rule in parse_rules(project) if rule.status != "out"}
    pairs = {
        tuple(sorted((rule.number, link.target)))
        for rule in rules.values() for link in links(rule) if link.kind == "conflict" and link.target in rules
    }
    now, later = [], []
    for one, other in ((rules[a], rules[b]) for a, b in sorted(pairs)):
        if iteration not in (one.iteration, other.iteration):
            continue
        mine, its = (one, other) if one.iteration == iteration else (other, one)
        if its.iteration is not None and its.iteration > iteration:
            # a later plan may replace an earlier rule, so this doesn't have to be settled yet
            later.append("%s contradicts %s, which comes in iteration %d" % (_label(mine), _label(its), its.iteration))
        else:
            now.append("%s and %s contradict each other" % (_label(one), _label(other)))
    return now, later


def _unmet_needs(project: Path, iteration: int) -> List[str]:
    reasons, rules = [], {rule.number: rule for rule in parse_rules(project)}
    for rule in in_iteration(project, iteration):
        if rule.status == "open":
            continue  # it blocks by itself already
        for link in links(rule):
            if link.kind != "needs":
                continue
            if link.target is None:
                reasons.append('%s needs "%s", and no rule describes it' % (_label(rule), link.thing))
                continue
            needed = rules.get(link.target)
            if needed is None:
                continue  # check() reports this one
            if link.guess:
                problem = ", but that is a guess nobody has confirmed"
            elif needed.status == "out":
                problem = ", which is ruled out"
            elif needed.status == "open" and needed.iteration != iteration:
                problem = ", which is still open"
            elif needed.iteration is None:
                problem = ", which has no iteration yet"
            elif needed.iteration > iteration:
                problem = ", which comes in iteration %d" % needed.iteration
            else:
                continue
            reasons.append("%s needs %s%s" % (_label(rule), _label(needed), problem))
    return reasons


def unsettled(project: Path, iteration: int) -> List[str]:
    """The decisions that an iteration still waits for, most important first."""
    reasons = _contradictions(project, iteration)[0] + _unmet_needs(project, iteration)
    for rule in in_iteration(project, iteration):
        if rule.status == "open":
            reasons.append("R%d is still open: %s" % (rule.number, rule.text))
    for finding in parse_findings(project / WAITING_NOTE):
        if finding.fields.get("Status") == "decide now, iteration %d" % iteration:
            reasons.append("F%d needs a decision: %s" % (finding.number, finding.name))
    return reasons


def ready(project: Path, iteration: int) -> Tuple[bool, List[str]]:
    """Whether everything a script can check is settled, and what isn't."""
    if iteration not in iterations(project):
        return False, ["iteration %d is not defined in %s" % (iteration, MAP_NOTE)]
    # an unreadable line could be hiding an open question, so problems block too
    reasons = check(project) + unsettled(project, iteration)
    if not _reviews(project, AUDIT_TYPES, iterations(project)[iteration][0]):
        reasons.append("no audit since iteration %d was defined" % iteration)
    return not reasons, reasons


def reminders(project: Path, iteration: int) -> List[str]:
    """Worth knowing before building an iteration, but no reason to wait."""
    return _contradictions(project, iteration)[1] + [text for text in [without_iteration(project)] if text]


def without_iteration(project: Path) -> str:
    """A reminder about ideas that no iteration has claimed yet, or an empty text."""
    waiting = [rule for rule in parse_rules(project) if rule.iteration is None and rule.status != "out"]
    if not waiting:
        return ""
    undecided = sum(rule.status == "open" for rule in waiting)
    return "%d %s no iteration yet, %d of them open." % (
        len(waiting), "rule has" if len(waiting) == 1 else "rules have", undecided)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Check a project rulebook. Never changes a note.")
    parser.add_argument("command", choices=("check", "counts", "next-rule", "next-finding", "ready"))
    parser.add_argument("project", type=Path)
    parser.add_argument("iteration", type=int, nargs="?")
    args = parser.parse_args(argv)
    if not args.project.is_dir():
        parser.error("no such project: %s" % args.project)
    if args.command == "ready" and args.iteration is None:
        parser.error("ready needs an iteration number")
    if args.command == "check":
        problems = check(args.project)
    elif args.command == "ready":
        problems = ready(args.project, args.iteration)[1]
        for reminder in reminders(args.project, args.iteration):
            print("Doesn't block: " + reminder)
    else:
        if args.command == "counts":
            print(json.dumps(counts(args.project), ensure_ascii=False, indent=2))
        else:
            print(next_rule(args.project) if args.command == "next-rule" else next_finding(args.project))
        return 0
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
