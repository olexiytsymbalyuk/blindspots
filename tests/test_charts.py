import subprocess
import sys
from pathlib import Path

import pytest

import charts
import rulebook

SCRIPT = Path(charts.__file__)
MAP = "00 — Map.md"
ENERGY = "01 — Energy.md"
INDUSTRY = "02 — Industry.md"
PEOPLE = "03 — People.md"


def write(project, name, *lines):
    (project / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def read(project, name):
    return (project / name).read_text(encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    write(tmp_path, MAP, "# Iron Valley: map", "", "- Iteration 1 · defined 2026-01-02T10:00 · One town", "", "My own words.")
    write(tmp_path, ENERGY, "# Energy", "", "- R1 · decided · iteration 1 · **Coal mine:** digs coal",
          "- R2 · planned · iteration 3 · **Nuclear plant:** late game", "- R3 · out · unsorted · **Magic:** no magic")
    write(tmp_path, INDUSTRY, "# Industry", "", '- R4 · decided · iteration 1 · **Steel factory:** makes steel (needs R1, R6?, "iron ore")')
    write(tmp_path, PEOPLE, "# People", "", "- R5 · open · unsorted · **Strikes:** workers can strike",
          "- R6 · decided · iteration 1 · **Workers:** live in towns")
    return tmp_path


def many(project, count):
    rules = ["- R%d · decided · iteration 1 · **Idea %d:** x (needs R1)" % (n, n) for n in range(10, 10 + count)]
    write(project, INDUSTRY, "# Industry", "", *rules)


def chart(text, heading):
    """The lines of the Mermaid chart under a heading."""
    return text.split("## %s\n" % heading)[1].split("```mermaid\n")[1].split("```")[0]


# --- the tree --------------------------------------------------------------


def test_tree_goes_from_project_to_areas_to_ideas(project):
    charts.draw(project)
    tree = chart(read(project, MAP), "Idea tree")
    assert 'P(["Iron Valley"])' in tree and 'P --> A1["Energy"]' in tree
    assert 'A1 --> R1["R1 Coal mine"]:::decided' in tree


def test_tree_says_what_is_not_settled_and_leaves_out_what_is_ruled_out(project):
    charts.draw(project)
    text = read(project, MAP)
    tree = chart(text, "Idea tree")
    assert "R2 Nuclear plant · planned, iteration 3" in tree and "R5 Strikes · open" in tree
    assert "Magic" not in tree and "Not shown: 1 idea that was ruled out." in text


def test_a_big_project_shows_areas_with_counts(project):
    many(project, 41)
    charts.draw(project)
    text = read(project, MAP)
    assert "Idea 12" not in chart(text, "Idea tree")
    assert "Industry: 41 decided" in chart(text, "Idea tree")
    assert 'A1 -->|"41 links"| A2' in chart(text, "How it connects")
    assert "R12 Idea 12" in chart(read(project, INDUSTRY), "How it connects")


def test_connections_switch_to_areas_sooner_than_the_tree(project):
    # measured: beyond 25 connected ideas the text in a note gets smaller than 10 px
    many(project, 24)  # with the coal mine that is 25
    charts.draw(project)
    assert "R12 Idea 12" in chart(read(project, MAP), "How it connects")
    many(project, 25)
    charts.draw(project)
    text = read(project, MAP)
    assert "Idea 12" not in chart(text, "How it connects") and "R12 Idea 12" in chart(text, "Idea tree")


# --- connections -----------------------------------------------------------


def test_connections_run_downwards_because_chains_get_long(project):
    charts.draw(project)
    text = read(project, MAP)
    assert "flowchart TB\n" in chart(text, "How it connects") and "flowchart LR\n" in chart(text, "Idea tree")


def test_markers_stand_apart_from_the_text_around_them(project):
    charts.draw(project)
    text = read(project, MAP)
    start = next(line for line in text.splitlines() if line.startswith(charts.START))
    assert "\n\n" + start + "\n\n" in text and "\n\n" + charts.END + "\n" in text


def test_arrows_run_from_the_needed_idea_to_the_one_that_needs_it(project):
    charts.draw(project)
    drawn = chart(read(project, MAP), "How it connects")
    assert "R1 --> R4" in drawn
    assert "R6 -.-> R4" in drawn  # a guess
    assert 'M1["iron ore: no rule yet"]:::missing' in drawn and "M1 --> R4" in drawn
    assert "R5" not in drawn  # connected to nothing


def test_the_same_undescribed_thing_is_one_box(project):
    write(project, PEOPLE, "# People", "", '- R6 · decided · iteration 1 · Workers (needs "Food")', '- R7 · decided · iteration 1 · Soldiers (needs "food")')
    charts.draw(project)
    drawn = chart(read(project, MAP), "How it connects")
    assert drawn.lower().count("food: no rule yet") == 1


def test_contradiction_is_drawn_once_with_crosses(project):
    write(project, PEOPLE, "# People", "", "- R5 · open · unsorted · Fee? Conflicts with R6", "- R6 · open · unsorted · Free. Conflicts with R5")
    charts.draw(project)
    assert chart(read(project, MAP), "How it connects").count("x--x") == 1


def test_an_area_chart_names_the_area_of_its_neighbours(project):
    charts.draw(project)
    drawn = chart(read(project, INDUSTRY), "How it connects")
    assert "R1 Coal mine (Energy)" in drawn and '"R4 Steel factory"' in drawn


def test_an_area_without_connections_is_left_alone(project):
    write(project, "04 — Sound.md", "# Sound", "", "- R9 · decided · iteration 1 · Quiet")
    before = (project / "04 — Sound.md").read_bytes()
    charts.draw(project)
    assert (project / "04 — Sound.md").read_bytes() == before


def test_a_project_without_any_links_says_so(project):
    write(project, INDUSTRY, "# Industry", "", "- R4 · decided · iteration 1 · Steel")
    charts.draw(project)
    assert "No connections recorded yet." in read(project, MAP)


@pytest.mark.parametrize(
    "text, label",
    [
        ('**The "big" one:** x', "R8 The #quot;big#quot; one"),
        ("**Rank #1 <b>:** x", "R8 Rank #35;1 #lt;b#gt;"),
        ("**`code`:** x", "R8 code"),
        ("**Економіка:** x", "R8 Економіка"),
    ],
)
def test_labels_cannot_break_the_chart(project, text, label):
    write(project, "04 — Odd.md", "# Odd", "", "- R8 · decided · iteration 1 · " + text)
    charts.draw(project)
    assert '["%s"]' % label in chart(read(project, MAP), "Idea tree")


# --- loose ends ------------------------------------------------------------


def test_loose_ends(project):
    write(project, "04 — War.md", "# War", "", "- R8 · decided · iteration 1 · **Wizards:** cast spells (needs R3)")
    charts.draw(project)
    ends = read(project, MAP).split("## Loose ends\n")[1]
    assert "- Not connected to anything, Energy: Nuclear plant (R2)" in ends
    assert "- Not connected to anything, People: Strikes (R5)" in ends
    assert "- Nobody has described this yet: iron ore (needed by R4)" in ends
    assert "- Needs something that was ruled out: Wizards (R8) needs Magic (R3)" in ends
    assert "- Guess to confirm: Steel factory (R4) needs Workers (R6)" in ends


def test_a_dropped_idea_is_never_a_loose_end(project):
    write(project, ENERGY, "# Energy", "", "- R1 · decided · iteration 1 · Coal", '- R3 · out · unsorted · Magic (needs "mana")')
    charts.draw(project)
    assert "mana" not in read(project, MAP) and "Magic" not in read(project, MAP).split("## Loose ends")[1]


# --- writing into the owner's notes ----------------------------------------


def test_only_the_marked_part_of_a_note_changes(project):
    charts.draw(project)
    note = project / MAP
    note.write_text(note.read_text(encoding="utf-8") + "\nAdded below by hand.\n", encoding="utf-8")
    write(project, PEOPLE, "# People", "", "- R6 · decided · iteration 1 · **Miners:** live in towns")
    charts.draw(project)
    text = read(project, MAP)
    assert text.startswith("# Iron Valley: map\n\n- Iteration 1 · defined 2026-01-02T10:00 · One town\n\nMy own words.\n")
    assert text.endswith("\nAdded below by hand.\n")
    assert "Miners" in text and "Strikes" not in text and text.count(charts.START) == 1


def test_windows_line_endings_survive(project):
    (project / MAP).write_bytes("# Iron Valley: map\r\n\r\nMy own words.\r\n".encode("utf-8"))
    charts.draw(project)
    assert (project / MAP).read_bytes().startswith("# Iron Valley: map\r\n\r\nMy own words.\r\n".encode("utf-8"))


def test_drawing_twice_changes_nothing(project):
    charts.draw(project)
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in project.iterdir()}
    assert charts.draw(project) == ([], [])
    assert {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in project.iterdir()} == before


@pytest.mark.parametrize("damage", [
    lambda text: text.replace(charts.END, ""),
    lambda text: text.replace(charts.START, ""),
    lambda text: text + charts.START + "\n" + charts.END + "\n",
    lambda text: text.replace(charts.START, "@").replace(charts.END, charts.START).replace("@", charts.END),
])
def test_damaged_markers_stop_everything(project, damage):
    charts.draw(project)
    write(project, INDUSTRY, damage(read(project, INDUSTRY)))
    write(project, PEOPLE, "# People", "", "- R6 · decided · iteration 1 · Miners")
    before = {p.name: p.read_bytes() for p in project.iterdir()}
    changed, problems = charts.draw(project)
    assert changed == [] and len(problems) == 1 and INDUSTRY in problems[0]
    assert {p.name: p.read_bytes() for p in project.iterdir()} == before


@pytest.mark.parametrize("typed", ["- R7 · decided · iteration 1 · **Late fee:** two euros", "Just a thought."])
def test_text_typed_inside_the_chart_part_is_never_lost(project, typed):
    charts.draw(project)
    write(project, INDUSTRY, read(project, INDUSTRY).replace(charts.END, typed + "\n" + charts.END).rstrip("\n"))
    before = {p.name: p.read_bytes() for p in project.iterdir()}
    changed, problems = charts.draw(project)
    assert changed == [] and len(problems) == 1 and INDUSTRY in problems[0] and typed in problems[0]
    assert {p.name: p.read_bytes() for p in project.iterdir()} == before


def test_a_settled_contradiction_is_not_drawn(project):
    write(project, PEOPLE, "# People", "", "- R6 · decided · iteration 1 · Free. Conflicts with R3")
    charts.draw(project)
    assert "x--x" not in read(project, MAP)


def test_a_rule_that_cannot_be_read_stops_everything(project):
    write(project, PEOPLE, "# People", "", "- R6 decided no separators")
    before = {p.name: p.read_bytes() for p in project.iterdir()}
    changed, problems = charts.draw(project)
    assert changed == [] and "can't read this rule" in problems[0]
    assert {p.name: p.read_bytes() for p in project.iterdir()} == before


def test_charts_do_not_change_how_the_rulebook_reads(project):
    before = (rulebook.parse_rules(project), rulebook.next_rule(project), rulebook.ready(project, 1))
    charts.draw(project)
    assert (rulebook.parse_rules(project), rulebook.next_rule(project), rulebook.ready(project, 1)) == before


def test_command_line(project, tmp_path):
    def run(*args):
        return subprocess.run([sys.executable, str(SCRIPT)] + [str(a) for a in args], capture_output=True, text=True)

    first = run(project)
    assert (first.returncode, first.stdout) == (0, "Charts updated in: %s\n" % ", ".join([MAP, ENERGY, INDUSTRY, PEOPLE]))
    assert run(project).stdout == "Charts were already up to date.\n"
    (project / MAP).unlink()
    assert run(project).returncode == 1
    assert run(tmp_path / "nowhere").returncode == 2
