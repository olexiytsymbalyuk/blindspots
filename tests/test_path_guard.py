import json
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

import path_guard

SCRIPT = Path(path_guard.__file__)


@pytest.fixture
def vault(tmp_path):
    for name in ("projects/game", "projects-old", "secrets"):
        (tmp_path / name).mkdir(parents=True)
        (tmp_path / name / "x.md").write_text("x")
    return tmp_path


def denial(vault, path, tool="Read"):
    tool_input = {} if path is None else {"file_path": str(path)}
    return path_guard.denial({"tool_name": tool, "tool_input": tool_input}, [vault / "projects"])


def test_allows_a_note_inside_a_root(vault):
    assert denial(vault, vault / "projects/game/x.md") is None


def test_blocks_a_sibling_folder(vault):
    assert "outside" in denial(vault, vault / "secrets/x.md")


def test_blocks_dot_dot_escape(vault):
    assert "outside" in denial(vault, "%s/projects/game/../../secrets/x.md" % vault)


def test_blocks_a_link_that_points_outside(vault):
    link = vault / "projects/game/innocent.md"
    link.symlink_to(vault / "secrets/x.md")
    assert "outside" in denial(vault, link)


def test_accents_may_be_stored_as_one_or_two_characters(vault):
    one, two = unicodedata.normalize("NFC", "Війна"), unicodedata.normalize("NFD", "Війна")
    (vault / "projects" / one).mkdir()
    if not (vault / "projects" / two).exists():
        pytest.skip("this disk treats the two spellings as different folders")
    roots = [vault / "projects" / two]
    payload = {"tool_name": "Read", "tool_input": {"file_path": str(vault / "projects" / one / "x.md")}}
    assert path_guard.denial(payload, roots) is None


def test_blocks_a_root_name_prefix(vault):
    assert "outside" in denial(vault, vault / "projects-old/x.md")


def test_blocks_relative_path(vault, monkeypatch):
    # the agent's own folder may differ from the guard's, so a relative path proves nothing
    monkeypatch.chdir(vault / "projects/game")
    assert denial(vault, "x.md") is not None


def test_blocks_missing_file_path(vault):
    assert denial(vault, None) is not None


def test_blocks_any_tool_other_than_read(vault):
    assert denial(vault, vault / "projects/game/x.md", tool="Write") is not None


# --- as a real process, the way Claude Code runs it ------------------------


@pytest.fixture
def installed(vault):
    """A copy of the guard with its own roots file, so the real one is untouched."""
    folder = vault / "scripts"
    folder.mkdir()
    shutil.copy(str(SCRIPT), str(folder))
    (folder / "allowed_roots.txt").write_text("%s\n" % (vault / "projects"))
    return folder


def run(folder, stdin):
    return subprocess.run([sys.executable, str(folder / SCRIPT.name)], input=stdin, capture_output=True, text=True)


def reading(path):
    return json.dumps({"tool_name": "Read", "tool_input": {"file_path": str(path)}})


def test_exit_0_for_an_allowed_read(vault, installed):
    assert run(installed, reading(vault / "projects/game/x.md")).returncode == 0


def test_exit_2_with_the_reason_for_a_blocked_read(vault, installed):
    result = run(installed, reading(vault / "secrets/x.md"))
    assert result.returncode == 2 and result.stderr.startswith("blindspots guard: ")


def test_exit_2_when_roots_file_is_missing(vault, installed):
    (installed / "allowed_roots.txt").unlink()
    assert run(installed, reading(vault / "projects/game/x.md")).returncode == 2


@pytest.mark.parametrize("content", ["", "\n  \n", "projects\n", "/\n"])
def test_exit_2_when_roots_file_has_no_usable_folder(vault, installed, content):
    (installed / "allowed_roots.txt").write_text(content)
    assert run(installed, reading(vault / "projects/game/x.md")).returncode == 2


@pytest.mark.parametrize("stdin", ["", "not json", "[]", '{"tool_name": "Read", "tool_input": null}'])
def test_exit_2_on_input_it_does_not_understand(installed, stdin):
    result = run(installed, stdin)
    assert result.returncode == 2 and "Traceback" not in result.stderr
