"""Keeps the skill's instructions and its help page in step."""
import re
from pathlib import Path

import pytest

import gate
import rulebook

SKILL = Path(__file__).resolve().parent.parent / "skill"
MAIN = (SKILL / "SKILL.md").read_text(encoding="utf-8")


def test_every_file_the_skill_points_to_exists():
    for note in SKILL.glob("*.md"):
        for link in re.findall(r"\]\(([^)#:]+\.md)\)", note.read_text(encoding="utf-8")):
            assert (SKILL / link).is_file(), "%s points to %s" % (note.name, link)


def test_help_is_offered():
    assert "`--help`" in MAIN and "[help.md](help.md)" in MAIN


@pytest.mark.parametrize("words", ["New project:", "New idea for", "Grill me", "iterations", "What am I missing?", "Run the panel", "go through the findings", "Start iteration 1", "Connect my code folder"])
def test_help_shows_how_to_start_every_job(words):
    assert words in (SKILL / "help.md").read_text(encoding="utf-8")


def test_the_example_formats_pass_the_checks(tmp_path):
    """The formats Claude copies have to be ones the scripts can read."""
    text = (SKILL / "templates.md").read_text(encoding="utf-8")
    clarity = re.search(r"```\n(---\nproject: \w+\ntype: clarity\n.*?)```", text, re.DOTALL).group(1)
    example = re.search(r"```\n(# Invoicing: map.*?)```", text, re.DOTALL).group(1)
    (tmp_path / "audits").mkdir()
    (tmp_path / "audits/2027-01-08-1.md").write_text(clarity, encoding="utf-8")
    (tmp_path / "00 — Map.md").write_text(example, encoding="utf-8")
    (tmp_path / "01 — Invoices.md").write_text("- R12 · decided · iteration 1 · x\n- R20 · decided · iteration 1 · y\n", encoding="utf-8")
    assert sorted(rulebook.iterations(tmp_path)) == [1, 2]
    assert rulebook.unchecked(tmp_path, 1) == [20]
    assert gate.state(tmp_path).iteration == 1
