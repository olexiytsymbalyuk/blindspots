import json
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

import rulebook

SCRIPT = Path(rulebook.__file__)
MAP = "00 — Map.md"
ECONOMY = "01 — Economy.md"
WAITING = "Blind spots.md"


@pytest.fixture
def project(tmp_path):
    """A project whose iterations 1 and 2 were defined at 10:00 on Jan 2."""
    write(
        tmp_path,
        MAP,
        "# Map",
        "- Iteration 1 · defined 2026-01-02T10:00 · One town",
        "- Iteration 2 · defined 2026-01-02T10:00 · Two towns",
    )
    return tmp_path


def write(project, name, *lines):
    path = project / name
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def area(project, *rules, name=ECONOMY):
    """An area note: heading on line 1, blank line 2, rules from line 3."""
    return write(project, name, "# Area", "", *rules)


def card(number, status, name="Simulation tick"):
    return [
        "## F%d · %s · missing area" % (number, name),
        "- What it is: how often the economy recalculates",
        "- Why it matters: saves depend on it (R1)",
        "- Your call: fixed or variable?",
        "- Status: %s" % status,
        "- Raised by: 3 of 6",
        "",
    ]


def audit(project, finished, *cards, name="audits/2026-01-03-1.md"):
    return write(
        project,
        name,
        "---",
        "type: standard",
        "finished: %s" % finished,
        "---",
        "# Panel",
        "# Merged list",
        *cards,
        "# Dropped",
        "- Sound · already planned (R4)",
    )


# --- names and links -------------------------------------------------------


def only_rule(project, text):
    area(project, "- R1 · decided · iteration 1 · x", "- R2 · decided · iteration 1 · y", "- R5 · open · unsorted · " + text)
    return rulebook.parse_rules(project)[-1]


def test_needs_can_be_firm_guessed_or_not_described_yet(project):
    rule = only_rule(project, 'Factories run on coal (needs R1, R2?, "food, water") (Claude\'s pick)')
    assert rulebook.links(rule) == [
        rulebook.Link("needs", 1, "", False),
        rulebook.Link("needs", 2, "", True),
        rulebook.Link("needs", None, "food, water", False),
    ]
    assert rulebook.check(project) == []


def test_curly_quotes_work_too(project):
    assert rulebook.links(only_rule(project, "x (needs “food”)")) == [rulebook.Link("needs", None, "food", False)]


def test_contradictions_are_links(project):
    found = rulebook.links(only_rule(project, "Late fee? Conflicts with R1 and R2"))
    assert [(link.kind, link.target) for link in found] == [("conflict", 1), ("conflict", 2)]


def test_ordinary_words_in_brackets_are_not_a_link(project):
    assert rulebook.links(only_rule(project, "Ladders (needs a permit in some towns)")) == []
    assert rulebook.check(project) == []


@pytest.mark.parametrize(
    "needs, complaint",
    [
        ("R1, coal", "can't read the link 'coal'"),
        ("R99", "R99 doesn't exist"),
        ("R5", "R5 can't need itself"),
        ("R1 if it is big", "can't read the link 'R1 if it is big'"),
    ],
)
def test_check_reports_links_that_cannot_be_right(project, needs, complaint):
    only_rule(project, "x (needs %s)" % needs)
    problems = rulebook.check(project)
    assert len(problems) == 1 and problems[0].startswith("01 — Economy.md:5: R5") and complaint in problems[0]


@pytest.mark.parametrize("text", ["(needs R1 and R2)", "(needs: R1, R2)", "(needs R1; R2)", "(needs R1, and R2)"])
def test_natural_ways_to_write_two_needs(project, text):
    assert [link.target for link in rulebook.links(only_rule(project, "x " + text))] == [1, 2]
    assert rulebook.check(project) == []


def test_brackets_inside_quotes_are_part_of_the_thing(project):
    rule = only_rule(project, 'x (needs R1, "workers (skilled) and tools")')
    assert [link.thing for link in rulebook.links(rule)] == ["", "workers (skilled) and tools"]


def test_a_need_hidden_in_another_bracket_is_reported(project):
    only_rule(project, "x (Claude's pick, needs R1)")
    assert "can't read the links in '(Claude's pick, needs R1)'" in rulebook.check(project)[0]


@pytest.mark.parametrize(
    "text, name",
    [
        ("**Steel factory:** turns coal into steel (needs R1)", "Steel factory"),
        ("**Steel factory** turns coal into steel", "Steel factory"),
        ("One currency only (Claude's pick)", "One currency only"),
        ("Bring it [[02 — Borrowing|back]] (needs R1)", "Bring it back"),
        ("Somebody who is already in has to vouch for you before you can join", "Somebody who is already in has to vouch…"),
    ],
)
def test_short_name_of_a_rule(project, text, name):
    assert rulebook.short_name(only_rule(project, text)) == name


# --- reading rules ---------------------------------------------------------


def test_rule_line_is_read_into_its_parts(project):
    area(project, "- R14 · decided · iteration 2 · Factories need coal")
    rule = rulebook.parse_rules(project)[0]
    assert (rule.number, rule.status, rule.iteration, rule.text) == (14, "decided", 2, "Factories need coal")
    assert (rule.area, rule.file, rule.line) == ("Economy", ECONOMY, 3)


def test_unsorted_rule_has_no_iteration(project):
    area(project, "- R15 · open · unsorted · Maybe workers can strike")
    assert rulebook.parse_rules(project)[0].iteration is None


def test_text_may_contain_the_separator(project):
    area(project, "- R1 · decided · iteration 1 · Price · tax · profit")
    assert rulebook.parse_rules(project)[0].text == "Price · tax · profit"


@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_cyrillic_area_name_is_parsed(project, form):
    # macOS can hand back "й" as two characters
    area(project, "- R1 · decided · iteration 1 · x", name=unicodedata.normalize(form, "02 — Торгівля й податки.md"))
    assert rulebook.parse_rules(project)[0].area == "Торгівля й податки"


def test_rules_in_the_map_and_raw_notes_are_ignored(project):
    write(project, MAP, "- R1 · decided · iteration 1 · an example in the map")
    write(project, "raw/2026-01-02.md", "- R2 · decided · iteration 1 · spoken words")
    assert rulebook.parse_rules(project) == []


# --- check -----------------------------------------------------------------


def test_clean_project_has_no_problems(project):
    area(project, "Some prose the owner added.", "- R1 · decided · iteration 1 · x", "- an ordinary bullet")
    write(project, WAITING, *card(1, "decide now, iteration 1"))
    assert rulebook.check(project) == []


def test_check_reports_duplicate_number_with_both_places(project):
    area(project, "- R1 · decided · iteration 1 · x")
    area(project, "- R1 · decided · iteration 1 · y", name="02 — Trade.md")
    assert rulebook.check(project) == ["02 — Trade.md:3: R1 is already used in 01 — Economy.md:3"]


def test_check_reports_broken_rule_line(project):
    area(project, "- R1 · decided · iteration 1 · x", "- R2 decided iteration 1 no separators")
    assert rulebook.check(project)[0].startswith("01 — Economy.md:4: can't read this rule")


def test_check_rejects_unknown_status(project):
    area(project, "- R3 · maybe · iteration 1 · x")
    assert "unknown status 'maybe'" in rulebook.check(project)[0]


def test_check_rejects_unreadable_iteration(project):
    area(project, "- R3 · decided · soon · x")
    assert "can't read the iteration 'soon'" in rulebook.check(project)[0]


def test_planned_rule_needs_an_iteration(project):
    area(project, "- R4 · planned · unsorted · x")
    assert "planned rules need an iteration" in rulebook.check(project)[0]


@pytest.mark.parametrize("name", ["02 - Storage.md", "02 – Storage.md", "2 — Storage.md", "Storage.md", MAP])
def test_check_reports_rules_in_a_note_that_is_not_read(project, name):
    path = project / name
    before = path.read_text(encoding="utf-8") if path.exists() else ""
    path.write_text(before + "- R7 · open · iteration 1 · Where are files kept?\n", encoding="utf-8")
    problems = rulebook.check(project)
    assert len(problems) == 1 and problems[0].startswith(name) and "'02 — Storage.md'" in problems[0]
    assert rulebook.next_rule(project) == 8


@pytest.mark.parametrize("start", ["1. R2", "+ R2", "- [ ] R2", "- **R2**", "- r2", "R2"])
def test_check_reports_a_rule_with_an_unusual_start(project, start):
    area(project, "- R1 · decided · iteration 1 · x", start + " · open · iteration 1 · What now?")
    problems = rulebook.check(project)
    assert len(problems) == 1 and problems[0].startswith("01 — Economy.md:4: can't read this rule")
    assert rulebook.next_rule(project) == 3


def test_check_reports_waiting_card_with_unreadable_status(project):
    write(project, WAITING, *card(5, "whenever"))
    assert rulebook.check(project) == ["Blind spots.md:1: can't read the status of F5: 'whenever'"]


def test_check_reports_card_heading_it_cannot_read(project):
    write(project, WAITING, "## F6 Sound", "- Status: out")
    assert rulebook.check(project)[0].startswith("Blind spots.md:1: can't read this card")


def test_check_never_changes_files(project):
    path = area(project, "- R1 · decided · iteration 1 · x  ", "- R1 broken")
    before = path.read_bytes()
    rulebook.check(project)
    assert path.read_bytes() == before


# --- counting and numbering ------------------------------------------------


def test_counts_per_area_and_status(project):
    area(project, "- R1 · decided · iteration 1 · x", "- R2 · decided · iteration 1 · y", "- R3 · out · unsorted · z")
    area(project, "- R4 · open · iteration 1 · x", name="02 — Trade.md")
    assert rulebook.counts(project) == {"Economy": {"decided": 2, "out": 1}, "Trade": {"open": 1}}


def test_next_rule_is_highest_plus_one(project):
    assert rulebook.next_rule(project) == 1
    area(project, "- R1 · decided · iteration 1 · x", "- R7 · out · unsorted · y")
    assert rulebook.next_rule(project) == 8


def test_next_rule_skips_the_number_of_a_broken_line(project):
    area(project, "- R1 · decided · iteration 1 · x", "- R9 broken by hand")
    assert rulebook.next_rule(project) == 10


def test_next_finding_also_counts_old_audits(project):
    assert rulebook.next_finding(project) == 1
    write(project, WAITING, *card(2, "out"))
    audit(project, "2026-01-03T12:00", *card(9, "prototype"))
    assert rulebook.next_finding(project) == 10


def test_card_is_read_into_its_parts(project):
    note = write(project, WAITING, *(card(3, "out") + card(4, "prototype", name="Sound")))
    first, second = rulebook.parse_findings(note)
    assert (first.number, first.name, first.kind, first.line) == (3, "Simulation tick", "missing area", 1)
    assert first.fields["Why it matters"] == "saves depend on it (R1)"
    assert (second.number, second.name, second.fields["Status"]) == (4, "Sound", "prototype")


# --- readiness -------------------------------------------------------------

NO_AUDIT = (False, ["no audit since iteration 1 was defined"])


def test_not_ready_without_a_full_audit(project):
    area(project, "- R1 · decided · iteration 1 · x")
    assert rulebook.ready(project, 1) == NO_AUDIT


def test_not_ready_when_audit_is_older_than_the_iteration(project):
    area(project, "- R1 · decided · iteration 1 · x")
    audit(project, "2026-01-02T09:59")
    assert rulebook.ready(project, 1) == NO_AUDIT


@pytest.mark.parametrize("finished, counts", [("tomorrow", False), ("'2026-01-03T12:00'", True), ("2026-01-03T12:00:30", True)])
def test_an_audit_needs_a_real_time(project, finished, counts):
    audit(project, finished)
    assert rulebook.ready(project, 1)[0] is counts


@pytest.mark.parametrize("kind, counts", [("standard", True), ("panel", True), ("sketch", False)])
def test_only_standard_and_panel_audits_count(project, kind, counts):
    note = audit(project, "2026-01-03T12:00", *card(9, "out"))
    note.write_text(note.read_text(encoding="utf-8").replace("type: standard", "type: " + kind), encoding="utf-8")
    assert rulebook.ready(project, 1) == ((True, []) if counts else NO_AUDIT)
    assert rulebook.next_finding(project) == 10  # its card numbers are taken either way


def test_decide_now_finding_blocks_only_its_own_iteration(project):
    audit(project, "2026-01-03T12:00")
    write(project, WAITING, *card(3, "decide now, iteration 1"))
    assert rulebook.ready(project, 1) == (False, ["F3 needs a decision: Simulation tick"])
    assert rulebook.ready(project, 2) == (True, [])


def test_open_rule_blocks_but_prototype_and_unsorted_do_not(project):
    audit(project, "2026-01-03T12:00")
    area(
        project,
        "- R1 · open · iteration 1 · How are prices set?",
        "- R2 · prototype · iteration 1 · x",
        "- R3 · open · unsorted · y",
    )
    assert rulebook.ready(project, 1) == (False, ["R1 is still open: How are prices set?"])


def test_not_ready_when_the_iteration_is_not_in_the_map(project):
    audit(project, "2026-01-03T12:00")
    assert rulebook.ready(project, 7) == (False, ["iteration 7 is not defined in 00 — Map.md"])


def test_not_ready_while_a_line_cannot_be_read(project):
    # a hand-broken line could be hiding an open question
    audit(project, "2026-01-03T12:00")
    area(project, "- R1 open iteration 1 broken")
    ok, reasons = rulebook.ready(project, 1)
    assert not ok and reasons[0].startswith("01 — Economy.md:3: can't read this rule")


@pytest.mark.parametrize(
    "need, target, reason",
    [
        ('"food"', "", "R1 (Tanks) needs \"food\", and no rule describes it"),
        ("R2", "open · unsorted", "R1 (Tanks) needs R2 (Steel), which is still open"),
        ("R2", "out · unsorted", "R1 (Tanks) needs R2 (Steel), which is ruled out"),
        ("R2", "decided · unsorted", "R1 (Tanks) needs R2 (Steel), which has no iteration yet"),
        ("R2", "planned · iteration 3", "R1 (Tanks) needs R2 (Steel), which comes in iteration 3"),
        ("R2?", "decided · iteration 1", "R1 (Tanks) needs R2 (Steel), but that is a guess nobody has confirmed"),
    ],
)
def test_a_need_that_is_not_settled_blocks(project, need, target, reason):
    audit(project, "2026-01-03T12:00")
    steel = ["- R2 · %s · **Steel:** made in a factory" % target] if target else []
    area(project, "- R1 · decided · iteration 1 · **Tanks:** heavy (needs %s)" % need, *steel)
    assert rulebook.ready(project, 1) == (False, [reason])
    assert rulebook.ready(project, 2) == (True, [])


def test_needs_from_the_same_or_an_earlier_iteration_are_fine(project):
    audit(project, "2026-01-03T12:00")
    area(
        project,
        "- R1 · decided · iteration 1 · a",
        "- R2 · prototype · iteration 2 · b",
        "- R3 · decided · iteration 2 · c (needs R1, R2)",
        '- R4 · out · iteration 2 · d (needs "magic")',
    )
    assert rulebook.ready(project, 2) == (True, [])


@pytest.mark.parametrize("placed", ["decided · iteration 1", "open · unsorted"])
def test_a_contradiction_blocks_once(project, placed):
    audit(project, "2026-01-03T12:00")
    area(
        project,
        "- R1 · decided · iteration 1 · **Coins:** towns pay taxes. Conflicts with R2",
        "- R2 · %s · **Barter:** no money. Conflicts with R1" % placed,
    )
    assert rulebook.ready(project, 1) == (False, ["R1 (Coins) and R2 (Barter) contradict each other"])
    assert rulebook.ready(project, 2) == (True, [])


def test_a_contradiction_with_a_later_iteration_is_only_a_reminder(project):
    audit(project, "2026-01-03T12:00")
    area(project, "- R1 · decided · iteration 1 · **Coins:** x", "- R2 · planned · iteration 2 · **Barter:** y. Conflicts with R1")
    result = run("ready", project, 1)
    assert result.returncode == 0
    assert "Doesn't block: R1 (Coins) contradicts R2 (Barter), which comes in iteration 2" in result.stdout


def test_what_the_owner_must_settle_comes_before_the_missing_audit(project):
    area(project, "- R1 · open · iteration 1 · What now?", '- R2 · decided · iteration 1 · x (needs "y")')
    reasons = rulebook.ready(project, 1)[1]
    assert [r[:2] for r in reasons] == ["R2", "R1", "no"]


@pytest.mark.parametrize("when", ["30.12.2025", "tomorrow", "2026-01-02", "2999-01-01T10:00"])
def test_check_reports_times_that_cannot_be_compared(project, when):
    write(project, MAP, "# Map", "- Iteration 1 · defined %s · One town" % when)
    audit(project, "2026-01-03T12:00")
    problems = rulebook.check(project)
    assert len(problems) == 1 and problems[0].startswith(MAP + ":2") and when in problems[0]
    write(project, MAP, "# Map", "- Iteration 1 · defined 2026-01-02T10:00 · One town")
    audit(project, when)
    problems = rulebook.check(project)
    assert len(problems) == 1 and problems[0].startswith("audits/2026-01-03-1.md") and when in problems[0]


def test_ready_counts_rules_without_an_iteration(project):
    audit(project, "2026-01-03T12:00")
    area(project, "- R1 · decided · iteration 1 · x", "- R2 · open · unsorted · y", "- R3 · decided · unsorted · z", "- R4 · out · unsorted · w")
    result = run("ready", project, 1)
    assert "2 rules have no iteration yet, 1 of them open." in result.stdout


def test_ready_when_all_three_conditions_hold(project):
    audit(project, "2026-01-03T12:00")
    area(project, "- R1 · decided · iteration 1 · x")
    write(project, WAITING, *card(3, "planned, iteration 2"))
    assert rulebook.ready(project, 1) == (True, [])


# --- command line ----------------------------------------------------------


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT)] + [str(a) for a in args], capture_output=True, text=True)


def test_command_line_exit_codes_and_output(project):
    area(project, "- R1 · decided · iteration 1 · x", name="01 — Економіка.md")
    assert run("check", project).returncode == 0
    assert run("next-rule", project).stdout == "2\n"
    assert run("next-finding", project).stdout == "1\n"
    assert json.loads(run("counts", project).stdout) == {"Економіка": {"decided": 1}}
    not_ready = run("ready", project, 1)
    assert (not_ready.returncode, not_ready.stdout) == (1, "no audit since iteration 1 was defined\n")
    audit(project, "2026-01-03T12:00")
    assert run("ready", project, 1).returncode == 0
    area(project, "- R2 broken", name="02 — Trade.md")
    assert run("check", project).returncode == 1


def test_command_line_names_a_missing_project(tmp_path):
    result = run("check", tmp_path / "nowhere")
    assert result.returncode == 2 and "no such project" in result.stderr
