---
name: blindspots
description: Turns loose project ideas into a structured rulebook in Obsidian and finds what the owner never thought of. Use for a project's rulebook when the user shares new ideas for it ("new idea for the game", "запиши идею в проект"), wants to be questioned hard about it ("grill me on the economy", "погоняй меня по вопросам"), asks what a spec or plan is missing ("what am I missing?", "full audit", "run the panel", "find my blind spots", "чего не хватает в спеке"), wants to settle the findings ("let's go through the findings", "разберём находки"), or wants to start building ("start iteration 1", "are we ready to build?", "connect my code folder", "можно начинать?"). Not for reviewing code, and not for notes that belong to no project.
argument-hint: "[--help | New project: your ideas | What am I missing? | Start iteration 1]"
---

# Blind-spot finder

People get excited about an idea, start building, and miss the details that make it great. They can't ask about those details, because they don't know they exist. This skill finds them first.

**A blind spot is something that matters to the project and appears nowhere in its rulebook.** Something planned for later is not a blind spot. Neither is something ruled out, waiting for a prototype, or already listed as open.

## Help

If the request is `--help`, `-h`, `help` or empty, or asks how this skill works, show [help.md](help.md) and stop. Show it as it is, in the owner's language, with the real projects folder filled in (line 1 of `${CLAUDE_SKILL_DIR}/scripts/allowed_roots.txt`). Read nothing else and change nothing.

## Choose the job

| The owner | Job | Read |
|---|---|---|
| shares ideas | Capture | [capture.md](capture.md) |
| wants to be questioned, or wants help splitting the work into iterations | Grill | [grill.md](grill.md) |
| asks what is missing | Audit | [audit.md](audit.md) |
| wants to settle findings | Decide | [decide.md](decide.md) |
| wants to start building, or to connect the code folder | Start | [start.md](start.md) |

Read that file before starting, and [templates.md](templates.md) before writing any note. If a request fits none, show the help.

## Find the project

Projects are folders inside the folder on line 1 of `${CLAUDE_SKILL_DIR}/scripts/allowed_roots.txt`. A full path in the request wins over that. If the owner doesn't name a project, use the one this conversation is about. If that isn't clear, ask. Never open anything else in the vault. The review agents can only read inside that folder, so if a project lies somewhere else, say so before an audit and suggest running `install.sh` with the right folder.

Write notes with the normal file tools, not the Obsidian connector.

## In every job

- **The rulebook belongs to the owner.** Record what they said and decided. Mark every choice made for them with `(Claude's pick)`, and never present it as theirs.
- **The owner may be dictating,** so expect misheard words and unfinished sentences.
  - A slip that changes nothing, such as "there" for "their": write it correctly and say nothing.
  - A word, name or number that doesn't fit and would change what gets built: don't rely on it yet. Ask "I heard *steal*. Did you mean *steel*?" An unusual idea is not a misheard word, so don't question it for being odd.
  - When they correct themselves ("ten, no wait, twenty"), only the final version counts.
- **Explain each specialist term in one plain sentence** the first time it comes up. The owner may be new to the field.
- **Keep the script happy.** After changing notes, run `python3 "${CLAUDE_SKILL_DIR}/scripts/rulebook.py" check <project>`. Fix lines you just wrote. If a line the owner wrote is the problem, show it and ask. Never repair it silently.
- **Then refresh the overview:** "How it works" in every area whose rules changed, the counts per area on the map (`rulebook.py counts`) and the next step. Last, run `python3 "${CLAUDE_SKILL_DIR}/scripts/charts.py" <project>`, which redraws the charts from the rules.
- **Write notes in the language the owner uses for that project.** Keep the English name of technical terms.
- **Say where the gate stands.** If iterations are defined, end with one line from `python3 "${CLAUDE_SKILL_DIR}/scripts/gate.py" state <project>`: how many things still keep the next iteration closed, and the first of them. Leave it out if the gate is open.
- **Don't build past a closed gate.** If the owner asks for code of an iteration that hasn't been started, say what is missing first and use [start.md](start.md). Small tests in `prototypes/` are fine.
- **Never say that no blind spots are left.** Say what was checked and what wasn't.

If the request contains `--unattended`, nobody is there to answer: don't wait for replies, state each choice you made and continue.
