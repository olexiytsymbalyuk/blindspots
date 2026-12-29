#!/usr/bin/env python3
"""Keeps an iteration closed until its decisions are made, and keeps Claude from coding before that.

Usage:
  gate.py state <project>                              is the gate open, and what is missing?
  gate.py start <project> <iteration> [--anyway WHY]   open it, and write that on the map
  gate.py connect <code folder> <project>              block coding there while the gate is closed
  gate.py disconnect <code folder>

Claude Code runs these two itself, as hooks in a connected folder:
  gate.py guard <code folder> <project>                may this change be made?
  gate.py brief <code folder> <project>                what Claude should know when a session starts

Exit codes: 0 fine or open, 1 closed or refused, 2 wrong usage or a blocked change.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

import rulebook
from charts import swap_file
from path_guard import same_folder

ALWAYS_OPEN = "prototypes"
STARTED = re.compile(r"^\s*[-*]\s+Iteration (\d+) · started (\S+)(?: · anyway: (.*))?")
OPENS_BY_FORCE = re.compile(r"gate\.py\b.*(?:--anyway|\bdisconnect\b)", re.DOTALL)
SCRIPT = '"$HOME/.claude/skills/blindspots/scripts/gate.py"'
SETTINGS = ".claude/settings.local.json"
HIDDEN = "settings.local.json\n.gitignore\n"  # also hides itself
REASONS_SHOWN = 5


# --- the state of the gate -------------------------------------------------------


@dataclass
class State:
    open: bool
    iteration: Optional[int]
    reasons: List[str] = field(default_factory=list)
    reminders: List[str] = field(default_factory=list)


def _numbers(rules: List[int]) -> str:
    return ", ".join("R%d" % number for number in rules)


def _newest_start(project: Path) -> Optional[Tuple[int, str]]:
    """The iteration that was started last and the reason if it was forced open."""
    defined, starts = rulebook.iterations(project), []
    for line in (project / rulebook.MAP_NOTE).read_text(encoding="utf-8").splitlines():
        match = STARTED.match(line)
        # a start from before the goal changed doesn't cover the new goal
        if match and int(match.group(1)) in defined and match.group(2) >= defined[int(match.group(1))][0]:
            starts.append((match.group(2), int(match.group(1)), (match.group(3) or "").strip()))
    return max(starts)[1:] if starts else None


def state(project: Path) -> State:
    try:
        if not (project / rulebook.MAP_NOTE).is_file():
            return State(False, None, ["there is no rulebook at %s" % project])
        newest = _newest_start(project)
        if newest is None:
            defined = sorted(rulebook.iterations(project))
            if not defined:
                return State(False, None, ["no iteration has been started", "no iterations are defined yet"])
            waiting = rulebook.ready(project, defined[0])[1]
            return State(False, defined[0], ["no iteration has been started"] + waiting)
        iteration, forced = newest
        reasons = rulebook.ready(project, iteration)[1]
        reminders = rulebook.reminders(project, iteration)
        for earlier in sorted(number for number in rulebook.iterations(project) if number < iteration):
            left = len(rulebook.unsettled(project, earlier))
            if left:
                reminders.insert(0, "iteration %d still has %d thing%s to settle" % (earlier, left, "" if left == 1 else "s"))
        added = rulebook.unchecked(project, iteration)
        if forced:
            return State(True, iteration, [], ["started anyway: %s" % forced] + reasons + reminders)
        if added:
            reminders.insert(0, "no clarity check has covered %s yet" % _numbers(added))
        return State(not reasons, iteration, reasons, reminders)
    except (OSError, ValueError) as error:
        return State(False, None, ["the rulebook at %s can't be read: %s" % (project, error)])


def start(project: Path, iteration: int, anyway: str = "") -> List[str]:
    """Writes the start on the map. Returns what stops it, and then changes nothing."""
    if iteration not in rulebook.iterations(project):
        return ["iteration %d is not defined in %s" % (iteration, rulebook.MAP_NOTE)]
    problem = rulebook.time_problem(rulebook.iterations(project)[iteration][0])
    if problem:  # a start could never be newer than such a time
        return ["%s: iteration %d: %s" % (rulebook.MAP_NOTE, iteration, problem)]
    if not anyway:
        if not rulebook.in_iteration(project, iteration):
            return ["iteration %d has no rules yet" % iteration]
        reasons = rulebook.ready(project, iteration)[1]
        if reasons:
            return reasons
        missing = rulebook.unchecked(project, iteration)
        if missing:
            return ["no clarity check yet for %s" % _numbers(missing)]
    entry = "- Iteration %d · started %s" % (iteration, datetime.now().strftime("%Y-%m-%dT%H:%M"))
    if anyway:
        entry += " · anyway: %s" % " ".join(anyway.split())
    note = project / rulebook.MAP_NOTE
    lines = note.read_bytes().decode("utf-8").splitlines(keepends=True)
    newline = "\r\n" if lines[0].endswith("\r\n") else "\n"
    place = next(
        index for index, line in enumerate(lines)
        for match in [rulebook.ITERATION_LINE.match(line)] if match and int(match.group(1)) == iteration
    ) + 1
    while place < len(lines) and STARTED.match(lines[place]):
        place += 1
    if not lines[place - 1].endswith("\n"):
        lines[place - 1] += newline
    lines.insert(place, entry + newline)
    swap_file(note, "".join(lines))
    return []


# --- what a shell command writes ---------------------------------------------------

UNKNOWN = "\0"  # stands for the part of a path that only the shell can tell
WRITING_SCRIPT = "\1"  # added to a command that is given a script which writes files
ARITHMETIC = re.compile(r"\$?\(\([^()\n]*\)\)|\[\[ [^\n]*? \]\]")
HEREDOC = re.compile(
    r"(?<!<)<<(?!<)-?[ \t]*([\"']?)([\w.-]+)\1([^\n]*)\n((?:(?s:.*?)\n)??)[ \t]*\2[ \t]*(?=\n|\)|\Z)"
)
TOKEN = re.compile(
    r"""(?P<comment>(?<![^\s;&|()])\#[^\n]*)
    |(?P<out>&>>?|\d*>>?\|?(?:&\d+|&-)?)
    |(?P<into><<<|<)
    |(?P<end>[|&;()\n])
    |(?P<word>(?:[^\s"'\\|&;()<>]|\\.|"(?:[^"\\]|\\.)*"|'[^']*')+)
    |(?P<space>[^\S\n]+)
    |(?P<unreadable>.)""",
    re.VERBOSE | re.DOTALL,
)
PIECE = re.compile(
    r"""\\(?P<escaped>.)|'(?P<single>[^']*)'|"(?P<double>(?:[^"\\]|\\.)*)"|(?P<plain>[^\\'"]+)""", re.DOTALL
)
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
SUBSTITUTION = re.compile(r"[$`].*", re.DOTALL)
ASSIGNMENT = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.DOTALL)

# words that come before the real command, and their options that take a value
PREFIXES = {
    "sudo": ("-u", "-g", "-C"), "env": ("-u",), "nice": ("-n",), "timeout": ("-s", "-k"),
    "xargs": ("-I", "-J", "-n", "-P", "-L", "-s", "-d", "-E", "-a", "-R"),
}
PREFIXES.update(dict.fromkeys(
    ("command", "nohup", "time", "exec", "then", "do", "else", "elif", "if", "while", "until", "!", "{"), ()
))
IN_PLACE = {"sed": re.compile(r"^(?:-[nErsuz]*i|--in-place)"), "perl": re.compile(r"^-[pnaelw0]*i")}
SCRIPT_FOLLOWS = re.compile(r"^(?:-[a-zA-Z0-9]*[ef]|--expression|--file)$")
# programs that put new files into the folder they run in
FILLS_FOLDER = {
    "git": ("apply", "am"), "npm": ("init", "create"), "pnpm": ("init", "create"), "yarn": ("init", "create"),
    "bun": ("init", "create"), "cargo": ("init", "new"), "dotnet": ("new",),
}
INTERPRETER = re.compile(r"^(?:python|node|ruby|perl|php|deno|bun)[\d.]*$")
WRITES_FILES = re.compile(
    r"write_text|write_bytes|\bopen\([^)]*,\s*(?:mode\s*=\s*)?[\"'][rbt]*[wax+]|writeFile|appendFile|createWriteStream"
    r"|shutil\.(?:copy|move)|os\.(?:replace|rename|remove|unlink)|\.unlink\(|File\.write"
)


def _value(word: str, variables: Dict[str, str]) -> str:
    """What the shell makes of a word. A part it alone can tell is cut off and marked UNKNOWN."""

    def piece(match: "re.Match[str]") -> str:
        if match.lastgroup in ("escaped", "single"):
            return match.group(match.lastgroup)
        text = VARIABLE.sub(lambda m: variables.get(m.group(1) or m.group(2), UNKNOWN), match.group(match.lastgroup))
        return SUBSTITUTION.sub(UNKNOWN, text)

    text = PIECE.sub(piece, word)
    if UNKNOWN not in text or text.startswith("-"):
        return os.path.expanduser(text)
    known = text.split(UNKNOWN)[0]
    # nothing known at the start means that the path could lead anywhere
    return os.path.expanduser(known[: known.rfind("/") + 1] if known else "/") + UNKNOWN


def written_files(command: str, folder: str) -> List[str]:
    """The paths a shell command obviously writes to. One with UNKNOWN in it can't be told exactly.

    This recognises the usual ways to change a file. It is not a full shell, and a program
    that writes files by itself goes unnoticed.
    """
    variables, targets = dict(os.environ), []  # type: Dict[str, str], List[str]
    words, redirect, outer = [], "", []  # type: List[str], str, List[str]

    def heredoc(match: "re.Match[str]") -> str:
        return " %s %s" % (WRITING_SCRIPT if WRITES_FILES.search(match.group(4)) else "", match.group(3))

    command = ARITHMETIC.sub("true", HEREDOC.sub(heredoc, command).replace("\\\n", " "))
    for match in TOKEN.finditer(command + "\n"):
        kind, text = match.lastgroup, match.group()
        if kind == "unreadable":
            return ["/" + UNKNOWN]
        if kind == "word":
            assignment = ASSIGNMENT.match(text)
            if redirect == "out":
                targets.append(os.path.join(folder, _value(text, variables)))
            elif redirect == "into":
                pass
            elif assignment and not words:
                variables[assignment.group(1)] = _value(assignment.group(2), variables)
            else:
                words.append(_value(text, variables))
                if WRITES_FILES.search(text):
                    words.append(WRITING_SCRIPT)
            redirect = ""
        elif kind in ("out", "into"):
            redirect = "" if "&" in text[1:] else kind
        elif kind == "end":
            redirect = ""
            words = _without_prefixes(words)
            targets.extend(os.path.join(folder, path) for path in _written_by(words))
            if words and words[0] in ("cd", "pushd"):
                goal = next((word for word in words[1:] if word == "-" or not word.startswith("-")), "~")
                folder = "/" + UNKNOWN if goal == "-" else os.path.join(folder, os.path.expanduser(goal))
            elif words and words[0] == "popd":
                folder = "/" + UNKNOWN
            words = []
            if text == "(":
                outer.append(folder)
            elif text == ")" and outer:
                folder = outer.pop()  # a cd inside brackets ends with them
    return targets


def _without_prefixes(words: List[str]) -> List[str]:
    """The real command behind sudo, xargs and the like."""
    words, from_input = list(words), False
    while words and words[0] in PREFIXES:
        prefix, named = words.pop(0), False
        while words and (words[0].startswith("-") or ASSIGNMENT.match(words[0])):
            option = words.pop(0)
            named = named or option[:2] in ("-I", "-J")
            if option in PREFIXES[prefix] and words:
                words.pop(0)
        if prefix == "timeout" and words:
            words.pop(0)
        if prefix == "xargs":
            words = ["/" + UNKNOWN if "{}" in word else word for word in words]
            from_input = not named
    return words + ["/" + UNKNOWN] if words and from_input else words


def _written_by(words: List[str]) -> Iterator[str]:
    """The files one simple command changes, judged by its name and arguments."""
    if not words:
        return
    if WRITING_SCRIPT in words:
        if any(INTERPRETER.match(os.path.basename(word)) for word in words):
            yield "."
        words = [word for word in words if word != WRITING_SCRIPT]
    name, plain = os.path.basename(words[0]) if words else "", [w for w in words[1:] if w and not w.startswith("-")]
    if name in ("tee", "touch", "rm", "mv"):
        yield from plain
    elif name in ("cp", "ln", "install", "rsync"):
        yield from (path for path in plain[-1:] if not re.match(r"^[^/]+:", path))  # not to another computer
    elif name in IN_PLACE and any(IN_PLACE[name].match(word) for word in words[1:]):
        yield from _files_after_script(words[1:])
    elif name == "dd":
        yield from (word[3:] for word in plain if word.startswith("of="))
    elif name == "find":
        yield from _written_by_find(words[1:])
    elif name == "patch" or (name == "npx" and any(word.startswith("create-") for word in plain[:1])):
        yield "."
    elif name == "git":
        folder = "."
        rest = words[1:]
        while rest and rest[0] in ("-C", "-c"):
            folder = rest[1] if rest[0] == "-C" and len(rest) > 1 else folder
            rest = rest[2:]
        if rest and rest[0] in FILLS_FOLDER["git"] and not {"--check", "--stat"} & set(rest):
            yield folder
    elif any(word in FILLS_FOLDER.get(name, ()) for word in plain[:1]):
        yield "."


def _files_after_script(words: List[str]) -> List[str]:
    """The files given to sed or perl, without the script itself."""
    files, given, skip = [], False, False
    for word in words:
        if skip:
            skip = False
        elif SCRIPT_FOLLOWS.match(word):
            given = skip = True
        elif word.startswith(("--expression=", "--file=")):
            given = True
        elif word and not word.startswith("-"):
            files.append(word)
    return files if given else files[1:]


def _written_by_find(words: List[str]) -> List[str]:
    """find changes files through -delete or through the command after -exec."""
    first = next((index for index, word in enumerate(words) if word.startswith(("-", "!"))), len(words))
    runs = next((index for index, word in enumerate(words) if word in ("-exec", "-execdir", "-ok", "-okdir")), None)
    if "-delete" in words or (runs is not None and any(_written_by(words[runs + 1:]))):
        return words[:first] or ["."]
    return []


# --- hooks ---------------------------------------------------------------------------


def _parts_inside(folder: Path, path: str) -> Optional[Tuple[str, ...]]:
    """Where a path lies inside a folder, or None when it is outside."""
    target = Path(os.path.realpath(path))
    for parent in [target] + list(target.parents):
        if same_folder(parent, folder):
            return target.relative_to(parent).parts
    return None


def _is_protected(path: str, code: Path, project: Path) -> bool:
    known, cut, _ = path.partition(UNKNOWN)
    if cut and _parts_inside(Path(known), str(code)) is not None:
        return True  # it starts above the code folder and could lead into it
    path = known
    inside = _parts_inside(code, path)
    return inside is not None and inside[:1] != (ALWAYS_OPEN,) and _parts_inside(project, path) is None


def _bullets(reasons: List[str]) -> str:
    shown = ["- %s" % reason for reason in reasons[:REASONS_SHOWN]]
    if len(reasons) > REASONS_SHOWN:
        shown.append("- and %d more" % (len(reasons) - REASONS_SHOWN))
    return "\n".join(shown)


def guard(code: Path, project: Path, payload: dict) -> Tuple[int, str]:
    """The exit code for Claude Code, and what to say with it."""
    tool, given = payload["tool_name"], payload["tool_input"]
    if tool == "Bash":
        command = given["command"]
        if OPENS_BY_FORCE.search(command):
            return 0, json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": "This opens the gate although decisions may be missing. Only you can allow it.",
            }})
        targets = written_files(command, payload.get("cwd") or str(code))
    else:
        targets = [given.get("file_path") or given["notebook_path"]]
    protected = [path for path in targets if _is_protected(path, code, project)]
    if not protected:
        return 0, ""
    now = state(project)
    if now.open:
        return 0, ""
    what = protected[0]
    if UNKNOWN in what:
        what = "something under %s (write the path out in full, so it can be told)" % what.partition(UNKNOWN)[0]
    return 2, (
        "blindspots: the gate is closed, so this can't be changed yet: %s\n%s\n"
        "Don't look for a way around this. Tell the owner what is missing and offer to settle it with /blindspots. "
        "Files in %s/ are always open for trying things out. Only the owner can decide to start anyway."
        % (what, _bullets(now.reasons), ALWAYS_OPEN)
    )


def brief(code: Path, project: Path) -> str:
    now = state(project)
    lines = ["This code folder is connected to the blindspots rulebook in %s." % project]
    if now.open:
        goal = rulebook.iterations(project)[now.iteration][1]
        rules = [rule.number for rule in rulebook.in_iteration(project, now.iteration)]
        lines += [
            "The gate is open for iteration %d: %s" % (now.iteration, goal),
            "Read its rules in the rulebook before coding, and build only those: %s." % (_numbers(rules) or "none yet"),
            "If something needs a decision that no rule answers, ask the owner and record it with /blindspots. "
            "Don't choose silently, and don't build anything planned for a later iteration.",
        ]
    else:
        lines += [
            "The gate is closed, so files here can't be changed yet, except in %s/." % ALWAYS_OPEN,
            _bullets(now.reasons),
            "If the owner wants to build, tell them this first and offer to settle it with /blindspots.",
        ]
    return "\n".join(lines + ["Doesn't block: %s" % reminder for reminder in now.reminders])


# --- connecting a code folder ----------------------------------------------------------


def _git(folder: Path, *args: str) -> str:
    try:
        done = subprocess.run(["git", "-C", str(folder)] + list(args), capture_output=True, text=True)
    except OSError:
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def _settings_file(code: Path) -> Path:
    # Claude Code reads the file at the top of a repository, also when it starts further down,
    # unless that is the home folder
    top = _git(code, "rev-parse", "--show-toplevel")
    return (Path(top) if top and not same_folder(Path(top), Path.home()) else code) / SETTINGS


def _load(path: Path) -> dict:
    settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    hooks = settings.get("hooks", {}) if isinstance(settings, dict) else None
    if not isinstance(hooks, dict) or not all(
        isinstance(entries, list) and all(isinstance(entry, dict) for entry in entries) for entries in hooks.values()
    ):
        raise ValueError("it doesn't look like a settings file")
    return settings


def _connected_folder(entry: dict) -> Optional[Path]:
    """The code folder that one of our own hooks belongs to, or None for somebody else's hook."""
    for hook in entry.get("hooks") or []:
        command = str(hook.get("command", "")) if isinstance(hook, dict) else ""
        if SCRIPT in command:
            return Path(shlex.split(command)[3])
    return None


def _without_ours(settings: dict, code: Optional[Path] = None) -> dict:
    """The settings without our hooks: all of them, or only those for one folder and for folders that are gone."""

    def goes(entry: dict) -> bool:
        folder = _connected_folder(entry)
        return folder is not None and (code is None or not folder.is_dir() or same_folder(folder, code))

    hooks = {event: [entry for entry in entries if not goes(entry)] for event, entries in settings.get("hooks", {}).items()}
    rest = {key: value for key, value in settings.items() if key != "hooks"}
    kept = {event: entries for event, entries in hooks.items() if entries}
    return dict(rest, hooks=kept) if kept else rest


def _save(path: Path, settings: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    swap_file(path, json.dumps(settings, ensure_ascii=False, indent=2) + "\n")


def connect(code: Path, project: Path) -> str:
    """Adds the hooks to the folder's personal settings. Returns what is wrong, if anything."""
    if not code.is_dir():
        return "there is no folder at %s" % code
    if not (project / rulebook.MAP_NOTE).is_file():
        return "there is no rulebook at %s" % project
    if _parts_inside(project, str(code)) is not None:
        return "the code folder can't lie inside the rulebook's folder, because notes can always be changed"
    if _parts_inside(code, str(Path.home())) is not None:
        return "%s holds your whole home folder. Choose the project's own code folder" % code
    path = _settings_file(code)
    settings = _without_ours(_load(path), code)
    call = "python3 %s %%s %s %s" % (SCRIPT, shlex.quote(str(code)), shlex.quote(str(project)))
    hooks = settings.setdefault("hooks", {})
    hooks.setdefault("PreToolUse", []).append({
        "matcher": "Edit|Write|NotebookEdit|Bash",
        # both: "exit 2" also blocks on versions that don't know onFailure
        "hooks": [{"type": "command", "command": call % "guard" + " || exit 2", "timeout": 10, "onFailure": "block"}],
    })
    hooks.setdefault("SessionStart", []).append(
        {"hooks": [{"type": "command", "command": call % "brief", "timeout": 10}]}
    )
    _hide_from_git(path)
    _save(path, settings)
    return ""


def _hide_from_git(path: Path) -> None:
    """Keeps the personal settings out of commits, also when the repository is only created later."""
    path.parent.mkdir(exist_ok=True)
    ignore = path.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_text(HIDDEN, encoding="utf-8")
        return
    text = ignore.read_bytes().decode("utf-8")
    if path.name not in text.splitlines():
        swap_file(ignore, text + ("" if not text or text.endswith("\n") else "\n") + path.name + "\n")


def disconnect(code: Path) -> str:
    """Removes all of our hooks from the folder, also those written before it was moved or renamed."""
    found = False
    for path in {_settings_file(code), code / SETTINGS}:
        settings = _load(path)
        rest = _without_ours(settings)
        if rest == settings:
            continue
        found = True
        if rest:
            _save(path, rest)
            continue
        path.unlink()
        ignore = path.parent / ".gitignore"
        if ignore.exists() and ignore.read_text(encoding="utf-8") == HIDDEN:
            ignore.unlink()
    return "" if found else "%s is not connected" % code


# --- command line --------------------------------------------------------------------


def _show(now: State) -> None:
    name = "iteration %d" % now.iteration if now.iteration else "this project"
    print("The gate for %s is %s." % (name, "open" if now.open else "closed"))
    for reason in now.reasons:
        print("- %s" % reason)
    for reminder in now.reminders:
        print("Doesn't block: %s" % reminder)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Keep an iteration closed until its decisions are made.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("state", "start"):
        commands.add_parser(name, allow_abbrev=False).add_argument("project", type=Path)
    commands.choices["start"].add_argument("iteration", type=int)
    commands.choices["start"].add_argument("--anyway", metavar="WHY", help="the owner's reason for not waiting")
    for name in ("connect", "disconnect", "guard", "brief"):
        commands.add_parser(name).add_argument("code", type=Path)
    for name in ("connect", "guard", "brief"):
        commands.choices[name].add_argument("project", type=Path)
    args = parser.parse_args(argv)

    if args.command in ("guard", "brief") and not args.code.is_dir():
        # the folder was moved or renamed after it was connected
        args.code = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    if args.command == "guard":
        try:
            code, message = guard(args.code, args.project, json.load(sys.stdin))
        except Exception as error:  # a guard that breaks must not let the change through
            code, message = 2, "blindspots: the gate could not run (%s: %s)" % (type(error).__name__, error)
        if message:
            print(message, file=sys.stderr if code else sys.stdout)
        return code
    if args.command == "brief":
        print(brief(args.code, args.project))
        return 0
    if args.command in ("connect", "disconnect"):
        code_folder = Path(os.path.abspath(str(args.code)))
        try:
            if args.command == "connect":
                problem = connect(code_folder, Path(os.path.abspath(str(args.project))))
            else:
                problem = disconnect(code_folder)
        except (OSError, ValueError) as error:
            problem = "can't change %s: %s" % (_settings_file(code_folder), error)
        print("gate.py: %s" % problem if problem else "Done: %s" % _settings_file(code_folder),
              file=sys.stderr if problem else sys.stdout)
        return 1 if problem else 0
    if not (args.project / rulebook.MAP_NOTE).is_file():
        parser.error("there is no rulebook at %s" % args.project)
    if args.command == "start":
        if args.anyway is not None and not args.anyway.strip():
            parser.error("--anyway needs the owner's reason")
        reasons = start(args.project, args.iteration, args.anyway or "")
        if reasons:
            _show(State(False, args.iteration, reasons))
            return 1
    now = state(args.project)
    _show(now)
    return 0 if now.open else 1


if __name__ == "__main__":
    sys.exit(main())
