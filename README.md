# Blind-spot finder

Turns loose project ideas into a structured rulebook in Obsidian, then finds what you never thought of, before anything gets built. It works for any software project.

A blind spot is something that matters to the project and appears nowhere in its rulebook. Things you planned for later, ruled out or already listed as open don't count.

## The five jobs

Start a new Claude Code session and type `/blindspots --help` for a short guide, or just say what you want:

| Job | Say something like | What happens |
|---|---|---|
| Capture | "New idea for the game: ..." | Your words are saved as given, then split into numbered rules by area |
| Grill | "Grill me on the economy" | One question at a time, each with a recommended answer |
| Audit | "What am I missing?" | A reviewer reads the whole rulebook and lists the blind spots. You see the 5 most important first. |
| Decide | "Let's go through the findings" | One finding at a time. Your answers become rules. |
| Start | "Start iteration 1" | Opens the iteration for building, or tells you what to settle first |

An audit needs a stated purpose and at least 10 rules.

**Dictating works well.** Turn on Claude Code's own dictation with `/voice tap`. Your words are saved as they arrived, you are asked about words that seem misheard, and when you correct yourself, only the final version becomes a rule.

**The charts** are redrawn after every batch of ideas, and Obsidian shows them inside the notes:

- **Idea tree:** the project, its areas and the ideas in them
- **How it connects:** an arrow goes from an idea to the one that needs it. Dotted arrows are guesses that you can confirm.
- **Loose ends:** ideas connected to nothing, and things you mentioned but never described

They are drawn from the rules by a script. Change a rule, not the chart.

**Hints:** after each batch of ideas you get up to three short hints about what you just said, such as "Workers need food, but nothing says where it comes from." Things you plan for later never count as missing.

**The gate:** an iteration stays closed until its decisions are made. Say "start iteration 1", and it either opens or tells you what to settle first. It stays closed while rules contradict each other, a rule needs something undescribed, undecided or planned for later, a question is open, or a rule is so vague that two good builders would build different things. A script checks all of that for free except the last one, which takes one short review.

**Blocking code:** say "connect my code folder" once, and Claude Code can't change files there while the gate is closed. `prototypes/` always stays open, because some things have to be tried. You can say "start anyway" with a reason, which is written on the map. This is a strong guardrail and not a perfect lock. It works in Claude Code sessions opened in that folder, and it doesn't stop you or other programs. It catches Claude's editing tools and the usual ways to change files in the terminal, such as `>`, `sed -i`, `cp`, `rm` or a short Python script. It doesn't catch programs that write files by themselves, such as your own scripts, formatters, package managers, or git bringing back an older version.

**The specialist panel:** ask to "run the panel" and 5 to 7 specialists plus an advisor review the project instead of one reviewer. In testing both found 9 of 10 planted holes. So did plain Claude Opus 5.6 when it was asked "What am I missing?" with room for a long list, for about $0.41, so the review itself is not the special part. What this tool adds is the rulebook around it: your ideas structured and connected, known things kept out of the findings, and every finding turned into a decision. The panel used about twice as much (about $3.60 against $1.70 at API prices, from three runs and one run), so it never starts by itself.

## Where things are kept

Each project is a folder inside your projects folder: a map, one note per area, `Blind spots.md` for findings that wait for a decision, your raw words, and past audits.

## Install

You need [Claude Code](https://code.claude.com) 2.1.295 or newer and Python 3.9 or newer, on macOS or Linux. Obsidian is optional, because the notes are plain Markdown files, but it draws the charts for you.

```
git clone https://github.com/olexiytsymbalyuk/blindspots.git
cd blindspots
./install.sh ~/path/to/your/projects-folder
```

The folder must already exist. Without a path, it uses the folder from last time, or `~/Obsidian/claude-vault/projects` the first time.

Install it **once per computer**, not once per project, and keep the downloaded folder, because the skill runs from there. To update, run `git pull` and then `./install.sh` again.

The review agents can only read files and search the web, and they can only read inside the projects folder and the test folder.

## Remove

First disconnect every code folder you connected. Otherwise Claude Code can't change files or run commands there any more:

```
python3 ~/.claude/skills/blindspots/scripts/gate.py disconnect ~/path/to/your/code
```

If you removed the skill too early, delete the entries that mention `blindspots` from `.claude/settings.local.json` in that code folder, or at the top of its git repository.

Then:

```
rm ~/.claude/skills/blindspots ~/.claude/agents/blindspot-{reviewer,specialist,advisor,checker}.md
rm -r ~/.cache/blindspots-evals
```

This leaves your project notes alone.

## Tests

```
uv run --no-project --with pytest pytest tests -q
```

These are free. `tests/evals/run_eval.py` runs real audits and counts against your Claude usage limits. Results are in `tests/evals/results/`.

## Credits

Some ideas were adapted, in our own words, from these MIT-licensed skills:

- *grilling* from `mattpocock/skills`: ask first about the decision that other decisions wait for
- *interview-me* from `addyosmani/agent-skills`: don't accept answers that sound right but say nothing
- *pre-mortem* from `phuryn/pm-skills`: assume the project failed, then explain why
