#!/usr/bin/env python3
"""Draws the idea charts of a project into its map and area notes.

Usage: charts.py <project>

Writes only between its own two marker lines, and adds them at the end of a note that has none.
If anything can't be read, no note is changed. Exit codes: 0 fine, 1 nothing changed because of
problems, 2 wrong usage.
"""
import argparse
import hashlib
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import rulebook
from rulebook import Link, Rule

START = "<!-- charts: drawn by blindspots, don't write here"  # followed by a fingerprint of the block
START_LINE = re.compile(re.escape(START) + r" · ([0-9a-f]{8}) -->")
END = "<!-- end of charts -->"
# Measured in a 700 px wide note: with more ideas than this, the text gets smaller than about 10 px.
TREE_LIMIT = 40
CONNECTED_LIMIT = 25
SIDEWAYS = ["flowchart LR"]
DOWNWARDS = [
    '%%{init: {"flowchart": {"nodeSpacing": 18, "rankSpacing": 36, "padding": 8, "wrappingWidth": 120}}}%%',
    "flowchart TB",
]
NO_LINKS = "No connections recorded yet."
LEGEND = (
    "An arrow goes from an idea to the one that needs it. Dotted means a guess to confirm. "
    "A line with crosses means both can't be true."
)
STYLES = {
    "area": "fill:#e8e8ee,stroke:#66667a,color:#111",
    "decided": "fill:#d5efdc,stroke:#2e7d46,color:#111",
    "planned": "fill:#dbe7fb,stroke:#3a66b0,color:#111",
    "prototype": "fill:#ebdff7,stroke:#7a4bb0,color:#111",
    "open": "fill:#fdf0c8,stroke:#a67c00,color:#111",
    "out": "fill:#eeeeee,stroke:#777777,color:#444",
    "missing": "fill:#fbdada,stroke:#b03a3a,color:#111,stroke-dasharray:5 4",
}
ESCAPES = {'"': "#quot;", "#": "#35;", "<": "#lt;", ">": "#gt;", "&": "#amp;", "`": "", "*": ""}

Pair = Tuple[Rule, Link]


def _label(text: str) -> str:
    return '["%s"]' % "".join(ESCAPES.get(letter, letter) for letter in text)


def _status(rule: Rule) -> str:
    if rule.status == "decided":
        return ""
    if rule.status == "planned":
        return " · planned, iteration %d" % rule.iteration
    return " · ruled out" if rule.status == "out" else " · " + rule.status


def _node(rule: Rule, seen_from: Optional[str] = None) -> str:
    elsewhere = " (%s)" % rule.area if seen_from and rule.area != seen_from else ""
    name = "R%d %s%s%s" % (rule.number, rulebook.short_name(rule), elsewhere, _status(rule))
    return "  R%d%s:::%s" % (rule.number, _label(name), rule.status)


def _mermaid(start: List[str], lines: List[str]) -> List[str]:
    used = [name for name in STYLES if any(line.endswith(":::" + name) for line in lines)]
    return ["```mermaid"] + start + lines + ["  classDef %s %s" % (n, STYLES[n]) for n in used] + ["```"]


def _pairs(rules: List[Rule]) -> List[Pair]:
    """Every link that still matters: a dropped idea needs nothing and contradicts nothing."""
    dropped = {rule.number for rule in rules if rule.status == "out"}
    return [
        (rule, link) for rule in rules if rule.number not in dropped
        for link in rulebook.links(rule) if not (link.kind == "conflict" and link.target in dropped)
    ]


def _plural(number: int, one: str, many: str) -> str:
    return "%d %s" % (number, one if number == 1 else many)


def tree(title: str, rules: List[Rule]) -> List[str]:
    shown = [rule for rule in rules if rule.status != "out"]
    if not shown:
        return ["No ideas recorded yet."]
    areas = list(dict.fromkeys(rule.area for rule in shown))
    big = len(shown) > TREE_LIMIT
    lines = ["  P(%s)" % _label(title)]
    for number, area in enumerate(areas, start=1):
        ideas = [rule for rule in shown if rule.area == area]
        statuses = [(s, sum(rule.status == s for rule in ideas)) for s in rulebook.STATUSES]
        counts = ": " + ", ".join("%d %s" % (count, s) for s, count in statuses if count) if big else ""
        lines.append("  P --> A%d%s:::area" % (number, _label(area + counts)))
        if not big:
            for rule in ideas:
                lines.append("  A%d --> %s" % (number, _node(rule).strip()))
    result = _mermaid(SIDEWAYS, lines)
    if big:
        result += ["", "With more than %d ideas, this shows only the areas." % TREE_LIMIT]
    left_out = len(rules) - len(shown)
    if left_out:
        words = "idea that was", "ideas that were"
        result += ["", "Not shown: %s ruled out." % _plural(left_out, *words)]
    return result


def _idea_chart(pairs: List[Pair], by_number: Dict[int, Rule], seen_from: Optional[str] = None) -> List[str]:
    nodes, edges, things, crossed = {}, [], {}, set()  # type: Dict[int, str], List[str], Dict[str, str], Set[frozenset]
    for rule, link in pairs:
        for number in (rule.number, link.target):
            if number is not None:
                nodes.setdefault(number, _node(by_number[number], seen_from))
        if link.kind == "conflict":
            both = frozenset((rule.number, link.target))
            if both not in crossed:
                crossed.add(both)
                edges.append('  R%d x--x|"contradiction"| R%d' % (rule.number, link.target))
        elif link.target is None:
            key = link.thing.casefold()
            if key not in things:
                things[key] = "M%d" % (len(things) + 1)
                edges.append("  %s%s:::missing" % (things[key], _label(link.thing + ": no rule yet")))
            edges.append("  %s --> R%d" % (things[key], rule.number))
        else:
            edges.append("  R%d %s R%d" % (link.target, "-.->" if link.guess else "-->", rule.number))
    return _mermaid(DOWNWARDS, [nodes[number] for number in sorted(nodes)] + edges)


def _area_chart(pairs: List[Pair], by_number: Dict[int, Rule], areas: List[str]) -> List[str]:
    needs, crossed = {}, {}  # type: Dict[Tuple[int, int], int], Dict[Tuple[int, int], Set[frozenset]]
    for rule, link in pairs:
        if link.target is None or by_number[link.target].area == rule.area:
            continue
        here, there = areas.index(rule.area) + 1, areas.index(by_number[link.target].area) + 1
        if link.kind == "needs":
            needs[(there, here)] = needs.get((there, here), 0) + 1
        else:
            pair = (min(here, there), max(here, there))
            crossed.setdefault(pair, set()).add(frozenset((rule.number, link.target)))
    if not needs and not crossed:
        return ["No links between areas yet. The area notes show the links inside each area."]
    used = sorted({number for pair in list(needs) + list(crossed) for number in pair})
    lines = ["  A%d%s:::area" % (number, _label(areas[number - 1])) for number in used]
    lines += ['  A%d -->|"%s"| A%d' % (a, _plural(n, "link", "links"), b) for (a, b), n in needs.items()]
    lines += [
        '  A%d x--x|"%s"| A%d' % (a, _plural(len(found), "contradiction", "contradictions"), b)
        for (a, b), found in crossed.items()
    ]
    note = "With more than %d connected ideas, this shows only the areas. Each area note has its own chart." % CONNECTED_LIMIT
    return _mermaid(DOWNWARDS, lines) + ["", note]


def connections(rules: List[Rule], area: Optional[str] = None) -> List[str]:
    """The chart for one area with its neighbours, or for the whole project."""
    by_number, pairs = {rule.number: rule for rule in rules}, _pairs(rules)
    if area:
        inside = {rule.number for rule in rules if rule.area == area}
        pairs = [(rule, link) for rule, link in pairs if rule.number in inside or link.target in inside]
    if not pairs:
        return [NO_LINKS]
    ideas = {number for rule, link in pairs for number in (rule.number, link.target or rule.number)}
    if area is None and len(ideas) > CONNECTED_LIMIT:
        return _area_chart(pairs, by_number, list(dict.fromkeys(rule.area for rule in rules)))
    return _idea_chart(pairs, by_number, area) + ["", LEGEND]


def loose_ends(rules: List[Rule]) -> List[str]:
    by_number, pairs = {rule.number: rule for rule in rules}, _pairs(rules)
    if not pairs:
        return ["Nothing is connected yet."]

    def named(rule: Rule) -> str:
        return "%s (R%d)" % (rulebook.short_name(rule), rule.number)

    connected = {number for rule, link in pairs for number in (rule.number, link.target)}
    alone, things, dropped, guesses = {}, {}, [], []  # type: Dict[str, List[str]], Dict[str, List], List[str], List[str]
    for rule in rules:
        if rule.status != "out" and rule.number not in connected:
            alone.setdefault(rule.area, []).append(named(rule))
    for rule, link in pairs:
        if link.kind != "needs":
            continue
        if link.target is None:
            things.setdefault(link.thing.casefold(), [link.thing, []])[1].append("R%d" % rule.number)
            continue
        needed = by_number[link.target]
        if needed.status == "out":
            dropped.append("- Needs something that was ruled out: %s needs %s" % (named(rule), named(needed)))
        if link.guess:
            guesses.append("- Guess to confirm: %s needs %s" % (named(rule), named(needed)))
    result = ["- Nobody has described this yet: %s (needed by %s)" % (t, ", ".join(by)) for t, by in things.values()]
    result += dropped + guesses
    result += ["- Not connected to anything, %s: %s" % (area, ", ".join(names)) for area, names in alone.items()]
    return result or ["None."]


def _fingerprint(lines: List[str]) -> str:
    kept = "\n".join(line.strip() for line in lines if line.strip())
    return hashlib.sha256(kept.encode("utf-8")).hexdigest()[:8]


def _place(text: str, block: List[str]) -> Tuple[str, str]:
    """The note with the block in place, and what is wrong if that can't be done safely."""
    newline = "\r\n" if "\r\n" in text else "\n"
    drawn = newline.join(["%s · %s -->" % (START, _fingerprint(block)), ""] + block + ["", END])
    if START not in text and END not in text:
        gap = "" if text.endswith("\n") else newline
        return text + gap + newline + drawn + newline, ""
    start, end = START_LINE.search(text), text.find(END)
    if not start or text.count(START) != 1 or text.count(END) != 1 or end < start.start():
        return text, "the chart markers are damaged. Delete the chart part with both marker lines, and it is drawn again"
    old = text[start.end():end].splitlines()
    if _fingerprint(old) != start.group(1):
        typed = next((line.strip() for line in old if rulebook.MEANT_AS_RULE.match(line)), "")
        if not typed:
            known = {line.strip() for line in block}
            typed = next((line.strip() for line in old if line.strip() and line.strip() not in known), "some text")
        return text, (
            "somebody edited the chart part, which gets redrawn. Move your own text above it (for example: %s), "
            "then delete the chart part with both marker lines" % typed
        )
    return text[:start.start()] + drawn + text[end + len(END):], ""


def swap_file(path: Path, text: str) -> None:
    """Swaps the whole file at once, so an interruption can't leave half a note."""
    target = path.resolve()
    temporary = target.with_name(".%s.new" % target.name)
    temporary.write_bytes(text.encode("utf-8"))
    if target.exists():
        shutil.copymode(str(target), str(temporary))
    os.replace(str(temporary), str(target))


def _title(project: Path, text: str) -> str:
    heading = re.search(r"^# (.+?)\s*$", text, re.MULTILINE)
    return re.sub(r"\s*:\s*map$", "", heading.group(1), flags=re.IGNORECASE) if heading else project.name


def draw(project: Path) -> Tuple[List[str], List[str]]:
    """Names of the notes that changed, and the problems that stopped everything."""
    map_note = project / rulebook.MAP_NOTE
    if not map_note.is_file():
        return [], ["there is no %s" % rulebook.MAP_NOTE]
    problems = rulebook.check(project)
    if problems:
        return [], problems
    rules = rulebook.parse_rules(project)
    linked = {number for rule, link in _pairs(rules) for number in (rule.number, link.target)}

    old = {map_note: map_note.read_bytes().decode("utf-8")}
    blocks = {map_note: ["## Idea tree", ""] + tree(_title(project, old[map_note]), rules)
              + ["", "## How it connects", ""] + connections(rules)
              + ["", "## Loose ends", ""] + loose_ends(rules)}
    for area, note in rulebook.area_notes(project):
        text = note.read_bytes().decode("utf-8")
        has_links = any(rule.area == area and rule.number in linked for rule in rules)
        if has_links or START in text or END in text:
            old[note] = text
            blocks[note] = ["## How it connects", ""] + connections(rules, area)

    changed = {}
    for note, block in blocks.items():
        new, problem = _place(old[note], block)
        if problem:
            problems.append("%s: %s" % (rulebook.note_name(note), problem))
        elif new != old[note]:
            changed[note] = new
    if problems:
        return [], problems
    for note, text in changed.items():
        swap_file(note, text)
    return [rulebook.note_name(note) for note in changed], []


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Draw the idea charts of a project into its notes.")
    parser.add_argument("project", type=Path)
    args = parser.parse_args(argv)
    if not args.project.is_dir():
        parser.error("no such project: %s" % args.project)
    changed, problems = draw(args.project)
    if problems:
        print("Charts not changed. Fix this first:")
        print("\n".join(problems))
        return 1
    print("Charts updated in: %s" % ", ".join(changed) if changed else "Charts were already up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
