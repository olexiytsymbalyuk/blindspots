import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parent.parent
AGENTS = ("blindspot-specialist.md", "blindspot-advisor.md", "blindspot-reviewer.md", "blindspot-checker.md")


@pytest.fixture
def home(tmp_path):
    """A pretend home folder and a copy of the source, so nothing real is touched."""
    shutil.copytree(str(SOURCE / "skill"), str(tmp_path / "src/skill"), ignore=shutil.ignore_patterns("allowed_roots.txt"))
    shutil.copytree(str(SOURCE / "agents"), str(tmp_path / "src/agents"))
    shutil.copy(str(SOURCE / "install.sh"), str(tmp_path / "src"))
    (tmp_path / "Obsidian/claude-vault/projects").mkdir(parents=True)
    return tmp_path


def install(home, *args):
    env = dict(os.environ, HOME=str(home))
    return subprocess.run(["bash", str(home / "src/install.sh")] + list(args), env=env, capture_output=True, text=True)


def snapshot(home):
    return {str(p): p.read_bytes() for p in sorted((home / ".claude").rglob("*")) if p.is_file()}


def test_installs_skill_agents_and_allowed_folders(home):
    assert install(home).returncode == 0
    skill = home / ".claude/skills/blindspots"
    assert (skill / "SKILL.md").is_file()
    assert all((home / ".claude/agents" / name).is_file() for name in AGENTS)
    roots = (skill / "scripts/allowed_roots.txt").read_text().splitlines()
    assert roots == ["%s/Obsidian/claude-vault/projects" % home, "%s/.cache/blindspots-evals" % home]
    assert all(Path(root).is_dir() for root in roots)


@pytest.mark.parametrize("name", AGENTS)
def test_every_agent_is_guarded_and_can_only_read_and_search(name):
    head = (SOURCE / "agents" / name).read_text(encoding="utf-8").split("---")[1]
    assert re.search(r"\ntools: Read(, WebSearch)?\n", head)
    assert "onFailure: block" in head
    assert "path_guard.py\" || exit 2\n" in head  # blocks too when python3 or the script is missing


def test_no_agent_is_left_out_of_these_tests():
    assert sorted(p.name for p in (SOURCE / "agents").glob("*.md")) == sorted(AGENTS)


def test_stops_without_a_recent_python(home):
    old = home / "bin/python3"
    old.parent.mkdir()
    old.write_text("#!/bin/sh\nexit 1\n")
    old.chmod(0o755)
    env = dict(os.environ, HOME=str(home), PATH="%s:%s" % (old.parent, os.environ["PATH"]))
    result = subprocess.run(["bash", str(home / "src/install.sh")], env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "Python 3.9" in result.stderr
    assert not (home / ".claude").exists()


def test_running_twice_changes_nothing(home):
    install(home)
    before = snapshot(home)
    assert install(home).returncode == 0
    assert snapshot(home) == before


def test_works_again_after_the_download_was_moved(home):
    install(home)
    shutil.move(str(home / "src"), str(home / "moved"))
    result = subprocess.run(["bash", str(home / "moved/install.sh")], env=dict(os.environ, HOME=str(home)), capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (home / ".claude/skills/blindspots/SKILL.md").is_file()


def test_remembers_the_folder_from_last_time(home):
    (home / "my notes").mkdir()
    install(home, str(home / "my notes"))
    assert install(home).returncode == 0
    roots = (home / ".claude/skills/blindspots/scripts/allowed_roots.txt").read_text().splitlines()
    assert roots[0] == str(home / "my notes")


def test_updates_its_own_older_agent(home):
    install(home)
    agent = home / ".claude/agents" / AGENTS[0]
    agent.write_text(agent.read_text() + "old text\n")
    assert install(home).returncode == 0
    assert "old text" not in agent.read_text()


@pytest.mark.parametrize("taken", ["skills/blindspots/SKILL.md", "agents/blindspot-advisor.md"])
def test_stops_before_changing_anything_when_a_name_is_taken(home, taken):
    other = home / ".claude" / taken
    other.parent.mkdir(parents=True)
    other.write_text("someone else's")
    result = install(home)
    assert result.returncode != 0 and str(other.parent if "skills" in taken else other) in result.stderr
    assert snapshot(home) == {str(other): b"someone else's"}


@pytest.mark.parametrize("option", ["--help", "-h"])
def test_help_explains_the_installer_and_installs_nothing(home, option):
    result = install(home, option)
    assert result.returncode == 0 and "Usage: ./install.sh [projects-folder]" in result.stdout
    assert not (home / ".claude").exists()


def test_an_unknown_option_is_not_taken_for_a_folder(home):
    result = install(home, "--folder")
    assert result.returncode != 0 and "--folder" in result.stderr and "--help" in result.stderr
    assert not (home / ".claude").exists()


def test_stops_when_the_projects_folder_does_not_exist(home):
    result = install(home, str(home / "nowhere"))
    assert result.returncode != 0 and "nowhere" in result.stderr
    assert not (home / ".claude").exists()
