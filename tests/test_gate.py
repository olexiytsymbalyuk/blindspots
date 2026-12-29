import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import gate

SCRIPT = Path(gate.__file__)
MAP = "00 — Map.md"
DEFINED = "- Iteration 1 · defined 2026-01-02T10:00 · One town"


@pytest.fixture
def project(tmp_path):
    """A rulebook whose iteration 1 passes every check."""
    folder = tmp_path / "notes" / "My game"
    (folder / "audits").mkdir(parents=True)
    write(folder / MAP, "# Game: map", "", "## Iterations", "", DEFINED, "- Iteration 2 · defined 2026-01-02T10:00 · Two towns", "", "## Areas")
    write(folder / "01 — Economy.md", "# Economy", "- R1 · decided · iteration 1 · **Prices:** set by hand", "- R2 · planned · iteration 2 · **Trade:** x")
    write(folder / "audits/2026-01-03-1.md", "---", "type: standard", "finished: 2026-01-03T10:00", "---")
    checked(folder, "R1")
    return folder


@pytest.fixture
def code(tmp_path):
    folder = tmp_path / "my code"
    (folder / "src").mkdir(parents=True)
    return folder


def write(path, *lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def add(path, line):
    path.write_text(path.read_text(encoding="utf-8") + line + "\n", encoding="utf-8")


def checked(project, rules, finished="2026-01-03T11:00", n=2):
    write(project / ("audits/2026-01-03-%d.md" % n), "---", "type: clarity", "finished: " + finished, "checked: " + rules, "---")


def run(*args, stdin=""):
    return subprocess.run([sys.executable, str(SCRIPT)] + [str(a) for a in args], input=stdin, capture_output=True, text=True)


def started_lines(project):
    return [line for line in (project / MAP).read_text(encoding="utf-8").splitlines() if "started" in line]


# --- starting ----------------------------------------------------------------


def test_start_opens_the_gate_and_writes_it_on_the_map(project):
    assert gate.state(project).open is False
    before = (project / MAP).read_text(encoding="utf-8").splitlines()
    assert gate.start(project, 1) == []
    after = (project / MAP).read_text(encoding="utf-8").splitlines()
    line = started_lines(project)[0]
    assert line.startswith("- Iteration 1 · started 20")
    assert after[after.index(DEFINED) + 1] == line
    assert [text for text in after if text != line] == before
    state = gate.state(project)
    assert (state.open, state.iteration, state.reasons) == (True, 1, [])


def test_start_refuses_and_changes_nothing_while_something_is_open(project):
    add(project / "01 — Economy.md", "- R3 · open · iteration 1 · Who sets prices?")
    before = (project / MAP).read_bytes()
    assert any("R3 is still open" in reason for reason in gate.start(project, 1))
    assert (project / MAP).read_bytes() == before


def test_start_needs_a_clarity_check_of_every_rule(project):
    add(project / "01 — Economy.md", "- R3 · decided · iteration 1 · **Taxes:** ten percent")
    assert gate.start(project, 1) == ["no clarity check yet for R3"]
    checked(project, "R3", n=3)
    assert gate.start(project, 1) == []


def test_a_clarity_check_from_before_the_iteration_was_defined_does_not_count(project):
    checked(project, "R1", finished="2026-01-02T09:00")
    assert gate.start(project, 1) == ["no clarity check yet for R1"]


def test_an_iteration_without_rules_cannot_start(project):
    write(project / "01 — Economy.md", "# Economy", "- R1 · decided · unsorted · **Prices:** set by hand")
    assert gate.start(project, 1) == ["iteration 1 has no rules yet"]


def test_the_gate_closes_again_when_a_new_question_appears(project):
    gate.start(project, 1)
    add(project / "01 — Economy.md", "- R3 · open · iteration 1 · Who sets prices?")
    state = gate.state(project)
    assert (state.open, state.reasons) == (False, ["R3 is still open: Who sets prices?"])


def test_a_rule_added_after_the_start_is_only_a_reminder(project):
    gate.start(project, 1)
    add(project / "01 — Economy.md", "- R3 · decided · iteration 1 · **Taxes:** ten percent")
    assert gate.state(project).open is True
    assert "R3" in run("state", project).stdout


def test_changing_the_goal_closes_the_gate(project):
    gate.start(project, 1)
    text = (project / MAP).read_text(encoding="utf-8")
    (project / MAP).write_text(text.replace("defined 2026-01-02T10:00 · One", "defined 2999-01-01T10:00 · One"), encoding="utf-8")
    assert gate.state(project).open is False


def test_start_anyway_needs_a_reason_and_keeps_it(project):
    add(project / "01 — Economy.md", "- R3 · open · iteration 1 · Who sets prices?")
    assert run("start", project, 1, "--anyway", "  ").returncode == 2
    assert started_lines(project) == []
    assert run("start", project, 1, "--anyway", "I want to see\nit move").returncode == 0
    assert started_lines(project)[0].endswith(" · anyway: I want to see it move")
    assert gate.state(project).open is True


def test_a_shortened_anyway_is_not_accepted(project):
    assert run("start", project, 1, "--any", "why").returncode == 2
    assert started_lines(project) == []


@pytest.mark.parametrize("when", ["30.12.2025", "tomorrow", "2999-01-01T10:00"])
def test_an_iteration_with_an_unusable_time_cannot_start(project, when):
    text = (project / MAP).read_text(encoding="utf-8")
    (project / MAP).write_text(text.replace("Iteration 1 · defined 2026-01-02T10:00", "Iteration 1 · defined " + when), encoding="utf-8")
    result = run("start", project, 1, "--anyway", "why")
    assert result.returncode == 1 and when in result.stdout
    assert started_lines(project) == []


def test_starting_the_next_iteration_mentions_what_the_last_one_left_open(project):
    add(project / "01 — Economy.md", "- R3 · open · iteration 1 · Who sets prices?")
    checked(project, "R2", n=3)
    assert gate.start(project, 2) == []
    assert any("iteration 1 still has 1 thing to settle" in reminder for reminder in gate.state(project).reminders)


def test_start_anyway_still_needs_a_defined_iteration(project):
    assert run("start", project, 7, "--anyway", "why not").returncode == 1


def test_the_newest_start_counts(project):
    gate.start(project, 1)
    assert gate.start(project, 2, anyway="trying") == []
    assert gate.state(project).iteration == 2


def test_start_keeps_the_line_endings(project):
    path = project / MAP
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    gate.start(project, 1)
    assert path.read_bytes().count(b"\n") == path.read_bytes().count(b"\r\n")


def test_state_says_what_blocks_the_first_iteration(project):
    add(project / "01 — Economy.md", "- R3 · open · iteration 1 · Who sets prices?")
    result = run("state", project)
    assert result.returncode == 1
    assert "closed" in result.stdout and "R3 is still open" in result.stdout


# --- the guard -----------------------------------------------------------------


def guard(code, project, tool, cwd=None, **tool_input):
    payload = {"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd or code)}
    return run("guard", code, project, stdin=json.dumps(payload))


@pytest.mark.parametrize("tool, field", [("Edit", "file_path"), ("Write", "file_path"), ("NotebookEdit", "notebook_path")])
def test_editing_code_is_blocked_until_the_start(project, code, tool, field):
    blocked = guard(code, project, tool, **{field: str(code / "src/new.py")})
    assert blocked.returncode == 2
    assert "src/new.py" in blocked.stderr and "no iteration has been started" in blocked.stderr
    gate.start(project, 1)
    assert guard(code, project, tool, **{field: str(code / "src/new.py")}).returncode == 0


def test_prototypes_notes_and_other_folders_stay_open(project, code, tmp_path):
    for path in (code / "prototypes/new/x.py", project / "01 — Economy.md", tmp_path / "elsewhere.txt"):
        assert guard(code, project, "Write", file_path=str(path)).returncode == 0


def test_a_way_back_out_of_prototypes_is_blocked(project, code):
    (code / "prototypes").mkdir()
    (code / "prototypes/link").symlink_to(code / "src")
    for path in ("prototypes/../src/x.py", "prototypes/link/x.py", "src/prototypes/x.py"):
        assert guard(code, project, "Write", file_path=str(code) + "/" + path).returncode == 2, path


@pytest.mark.parametrize(
    "command",
    [
        "echo x > src/a.py",
        "echo x>>src/a.py",
        "cat > src/a.py <<'EOF'\nprint(1)\nEOF",
        "ls | tee src/a.py",
        "sed -i '' 's/a/b/' src/a.py",
        "sed -i.bak s/a/b/ src/a.py",
        "perl -pi -e 's/a/b/' src/a.py",
        "touch src/a.py",
        "cp /etc/hosts src/a.py",
        "mv prototypes/a.py src/",
        "cd src && echo x > a.py",
        "cd prototypes && cp a.py ../src/a.py",
        "git apply fix.patch",
        "patch -p1 < fix.patch",
        "F=src/a.py; echo x > $F",
        "sudo FOO=1 touch src/a.py",
        "npm create vite@latest .",
        "npx create-react-app game",
        "echo 'unfinished > src/a.py",
        "(cd prototypes && ls) ; echo x > src/a.py",
        "cd prototypes && cd - && echo x > src/a.py",
        "pushd prototypes; popd; touch src/a.py",
        "find src -name '*.py' -exec sed -i '' 's/x/y/' {} +",
        "find . -name '*.py' -delete",
        "grep -rl x src | xargs -I{} sed -i '' 's/x/y/' {}",
        "grep -rlZ x src | xargs -0 sed -i s/x/y/",
        "sudo -u bob touch src/a.py",
        "sed -i '' 's/x/y/' src/a.py /tmp/b.py",
        "sed -i -e 's/x$/y/' src/a.py /tmp/b.py",
        "rm src/a.py",
        "mv src/a.py prototypes/",
        "python3 - <<'EOF'\nopen('src/a.py', 'w').write('x')\nEOF",
        "python3 -c \"from pathlib import Path; Path('src/a.py').write_text('$x')\"",
        "node -e \"require('fs').writeFileSync('src/a.js', '')\"",
        "for f in src/*.py; do sed -i '' s/a/b/ $f; done",
        "touch \\\n  src/a.py",
        "git -C src apply ../fix.patch",
        "echo x > src/$NAME.py",
    ],
)
def test_obvious_shell_writes_are_blocked(project, code, command):
    assert guard(code, project, "Bash", command=command).returncode == 2
    gate.start(project, 1)
    assert guard(code, project, "Bash", command=command).returncode == 0


@pytest.mark.parametrize(
    "command",
    [
        "ls -la src 2>/dev/null",
        "npm test 2>&1 | tail -5",
        "grep -n '>' src/a.py",
        'grep -c "a > b" src/a.py && git status',
        "echo x > prototypes/a.py",
        "cd prototypes && touch a.py",
        "cat > prototypes/a.sh <<'EOF'\necho hi > src/a.py\nEOF",
        "echo x > /tmp/blindspots-out.txt",
        "cp src/a.py prototypes/a.py",
        "sed -n 1,5p src/a.py",
        "python3 -m pytest &> /dev/null",
        "diff <(ls src) <(ls prototypes)",
        "# don't worry\nls",
        "OUT=/tmp; ls > $OUT/list.txt",
        "cd prototypes && npm init -y",
        "npm install && git commit -m 'a > b'",
        "ls > /tmp/x-$(date +%s).log",
        "ls > /tmp/out.$$",
        "echo x > prototypes/$NAME.py",
        "[[ $a > b ]] && ls",
        "echo $((5 > 3))",
        "git apply --check fix.patch",
        "git log --grep apply",
        "npm run create",
        "rsync -a src/ me@example.org:/srv/app",
        "find src -name '*.py' -exec grep -l x {} +",
        "find /tmp/x -name '*.pyc' -delete",
        "grep -rl x src | xargs -n 1 wc -l",
        "sed -i '' 's/x/y/' /tmp/b.py",
        "sed -i -e 's/x$/y/' prototypes/b.py",
        "python3 -c 'print(open(\"src/a.py\").read())'",
        "cd prototypes && python3 - <<'EOF'\nopen('a.txt', 'w').write('x')\nEOF",
        "cat > prototypes/a.py <<'EOF'\nopen('b', 'w')\nEOF",
        "grep -n 'write_text(' src/a.py",
    ],
)
def test_reading_testing_and_prototypes_are_not_blocked(project, code, command):
    result = guard(code, project, "Bash", command=command)
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


@pytest.mark.parametrize("words", ["start '{project}' 1 --anyway 'let me'", "disconnect '{code}'"])
def test_opening_the_gate_by_force_asks_the_owner(project, code, words):
    command = "python3 ~/.claude/skills/blindspots/scripts/gate.py " + words.format(project=project, code=code)
    result = guard(code, project, "Bash", command=command)
    decision = json.loads(result.stdout)["hookSpecificOutput"]
    assert (result.returncode, decision["permissionDecision"]) == (0, "ask")


@pytest.mark.parametrize("payload", ["", "not json", "{}", '{"tool_name": "Write", "tool_input": {}}'])
def test_a_broken_call_is_blocked(project, code, payload):
    assert run("guard", code, project, stdin=payload).returncode == 2


def test_a_missing_rulebook_blocks_writes_only(code, tmp_path):
    gone = tmp_path / "gone"
    result = guard(code, gone, "Write", file_path=str(code / "a.py"))
    assert result.returncode == 2 and str(gone) in result.stderr
    assert guard(code, gone, "Bash", command="ls").returncode == 0


# --- connecting ------------------------------------------------------------------


def settings(folder):
    return json.loads((folder / ".claude/settings.local.json").read_text(encoding="utf-8"))


def test_connect_adds_hooks_that_work_and_keeps_other_settings(project, code):
    (code / ".claude").mkdir()
    mine = {"model": "x", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}]}}
    (code / ".claude/settings.local.json").write_text(json.dumps(mine), encoding="utf-8")
    for _ in range(2):  # connecting twice must not add the hooks twice
        assert run("connect", code, project).returncode == 0
    now = settings(code)
    assert now["model"] == "x" and now["hooks"]["PreToolUse"][0] == mine["hooks"]["PreToolUse"][0]
    assert len(now["hooks"]["PreToolUse"]) == 2 and len(now["hooks"]["SessionStart"]) == 1
    hook = now["hooks"]["PreToolUse"][1]["hooks"][0]
    assert hook["onFailure"] == "block" and hook["command"].endswith("|| exit 2")
    command = hook["command"].replace('"$HOME/.claude/skills/blindspots/scripts/gate.py"', '"%s"' % SCRIPT)
    payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(code / "a.py")}, "cwd": str(code)})
    assert subprocess.run(["bash", "-c", command], input=payload, capture_output=True, text=True).returncode == 2
    assert run("disconnect", code).returncode == 0
    assert settings(code) == mine


def test_disconnect_removes_every_trace(project, code):
    run("connect", code, project)
    run("disconnect", code)
    assert list((code / ".claude").iterdir()) == []
    assert run("disconnect", code).returncode == 1


def test_settings_that_cannot_be_read_are_left_alone(project, code):
    (code / ".claude").mkdir()
    path = code / ".claude/settings.local.json"
    path.write_text("{ // mine\n}", encoding="utf-8")
    result = run("connect", code, project)
    assert result.returncode == 1 and "settings.local.json" in result.stderr
    assert path.read_text(encoding="utf-8") == "{ // mine\n}"


def test_connecting_part_of_a_repository_uses_its_top_folder_and_hides_the_file_from_git(project, code):
    subprocess.run(["git", "init", "-q", str(code)], check=True)
    assert run("connect", code / "src", project).returncode == 0
    assert "SessionStart" in settings(code)["hooks"]
    status = subprocess.run(["git", "-C", str(code), "status", "--porcelain", "-uall"], capture_output=True, text=True)
    assert status.stdout == ""


def test_a_renamed_folder_stays_blocked_and_can_be_disconnected(project, code):
    run("connect", code, project)
    moved = code.rename(code.parent / "renamed code")
    env = dict(os.environ, CLAUDE_PROJECT_DIR=str(moved))
    payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(moved / "a.py")}, "cwd": str(moved)})
    blocked = subprocess.run([sys.executable, str(SCRIPT), "guard", str(code), str(project)], input=payload, env=env, capture_output=True, text=True)
    assert blocked.returncode == 2
    assert run("disconnect", moved).returncode == 0
    assert not (moved / ".claude/settings.local.json").exists()


def test_connecting_again_after_a_rename_leaves_one_pair_of_hooks(project, code):
    run("connect", code, project)
    moved = code.rename(code.parent / "renamed code")
    run("connect", moved, project)
    assert [len(entries) for entries in settings(moved)["hooks"].values()] == [1, 1]


def test_another_spelling_of_the_folder_is_the_same_folder(project, code, tmp_path):
    (tmp_path / "link").symlink_to(code)
    run("connect", tmp_path / "link", project)
    run("connect", code, project)
    assert [len(entries) for entries in settings(code)["hooks"].values()] == [1, 1]
    assert run("disconnect", tmp_path / "link").returncode == 0


def test_disconnecting_the_repository_disconnects_its_parts(project, code):
    subprocess.run(["git", "init", "-q", str(code)], check=True)
    run("connect", code / "src", project)
    assert run("disconnect", code).returncode == 0
    assert not (code / ".claude/settings.local.json").exists()


def test_disconnect_works_when_a_repository_appeared_around_the_folder(project, code):
    run("connect", code, project)
    subprocess.run(["git", "init", "-q", str(code.parent)], check=True)
    assert run("disconnect", code).returncode == 0
    assert not (code / ".claude/settings.local.json").exists()


@pytest.mark.parametrize("existing", [None, "mine.txt"])
def test_the_settings_stay_out_of_a_repository_created_later(project, code, existing):
    if existing:
        (code / ".claude").mkdir()
        (code / ".claude/.gitignore").write_text(existing, encoding="utf-8")  # no newline at the end
    run("connect", code, project)
    run("connect", code, project)
    subprocess.run(["git", "init", "-q", str(code)], check=True)
    status = subprocess.run(["git", "-C", str(code), "status", "--porcelain", "-uall"], capture_output=True, text=True)
    assert "settings.local.json" not in status.stdout
    if existing:
        assert (code / ".claude/.gitignore").read_text(encoding="utf-8").splitlines() == ["mine.txt", "settings.local.json"]
        run("disconnect", code)
        assert "mine.txt" in (code / ".claude/.gitignore").read_text(encoding="utf-8")


def test_a_repository_in_the_home_folder_is_not_used(project, code, tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    env = dict(os.environ, HOME=str(tmp_path))
    subprocess.run([sys.executable, str(SCRIPT), "connect", str(code), str(project)], env=env, check=True, capture_output=True)
    assert "SessionStart" in settings(code)["hooks"]


@pytest.mark.parametrize("odd", ['{"hooks": {"PreToolUse": null}}', '{"hooks": {"PreToolUse": ["x"]}}', "[]"])
def test_odd_settings_are_left_alone_with_a_clear_message(project, code, odd):
    (code / ".claude").mkdir()
    (code / ".claude/settings.local.json").write_text(odd, encoding="utf-8")
    for result in (run("connect", code, project), run("disconnect", code)):
        assert result.returncode == 1 and "settings.local.json" in result.stderr and "Traceback" not in result.stderr
    assert (code / ".claude/settings.local.json").read_text(encoding="utf-8") == odd


def test_connect_refuses_folders_that_make_no_sense(project, code, tmp_path):
    (project / "app").mkdir()
    assert run("connect", project / "app", project).returncode == 1  # its files would count as notes
    assert run("connect", code, tmp_path).returncode == 1  # not a rulebook
    assert run("connect", Path.home(), project).returncode == 1
    assert run("connect", code / "missing", project).returncode == 1


# --- the message at the start of a session ----------------------------------------


def test_brief_tells_claude_what_may_be_built(project, code):
    closed = run("brief", code, project)
    assert closed.returncode == 0 and "closed" in closed.stdout and "prototypes/" in closed.stdout
    gate.start(project, 1)
    text = run("brief", code, project).stdout
    assert "iteration 1" in text and "One town" in text and "R1" in text and "R2" not in text


def test_brief_never_fails(code, tmp_path):
    result = run("brief", code, tmp_path / "gone")
    assert result.returncode == 0 and "gone" in result.stdout
