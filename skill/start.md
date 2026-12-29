# Start

Decide whether an iteration may be built. The gate opens when its decisions are made, and stays closed while they are missing, unclear or contradicting.

## The owner wants to start an iteration

1. **Try to open it.** Run `python3 "${CLAUDE_SKILL_DIR}/scripts/gate.py" start <project> <iteration>`. This is free, checks everything a script can check, and opens the gate only if nothing is missing.
   - **It opens:** go to step 4.
   - **Only "no clarity check yet for R3, R7" is left:** go to step 2.
   - **Anything else:** don't start the checker. Say how many things are missing, show the 3 that matter most in plain words, and offer to go through them now with [decide.md](decide.md). If the iteration isn't defined yet, or no audit has run, offer that instead.
2. **Clarity check.** Start one `blindspot-checker` with:

   ```
   The project: <what it is, for whom and why, in two sentences>
   Iteration: <number and goal>
   Rules to check: <the numbers from step 1>
   Files, read all of them: <full paths of the map, every area note and Blind spots.md>
   ```

   Add its cards to `Blind spots.md` with numbers from `rulebook.py next-finding`. Then save a clarity note, also when it found nothing. Its `checked` line lists every rule it was given, and its time comes from `date`. The format is in [templates.md](templates.md). If the checker fails twice, save no note and say that the check didn't run.
3. **Try again** with the command from step 1. If it still refuses, tell the owner what is left, as in step 1.
4. **Say what may be built now,** in two or three sentences, and what waits for a later iteration.

## Start anyway

Only the owner can skip the gate, in their own words and for this iteration. First say what is missing and what it could cost them, once. If they still want to start, ask for their reason unless they gave one, and run `gate.py start <project> <iteration> --anyway "<their reason>"`.

Never suggest this, never choose it for them, and never write a reason they didn't give. `--unattended` doesn't count as permission.

## Connect the code folder

When the owner wants to build and the folder isn't connected yet, explain it in two sentences and ask once: while the gate is closed, Claude Code can't change files in that folder, except in `prototypes/`. Then run `gate.py connect <code folder> <project>`.

Tell them:

- It works in Claude Code sessions opened in that folder. It doesn't stop them, other programs, or programs that write files by themselves.
- `gate.py disconnect <code folder>` undoes it. If the folder is renamed or moved, connect it again.

## The gate closes again

It does when a new question, contradiction or "decide now" finding appears in the iteration, or when its goal changes. Settle it, or move it to a later iteration if the owner agrees that it can wait. Never move a rule just to open the gate.
