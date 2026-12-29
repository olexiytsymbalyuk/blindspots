# Audit

Find what matters to the project and appears nowhere in its rulebook.

**Standard or panel?** Run the standard audit, also when the owner says "full audit". It uses one strong reviewer. Run the panel only when the owner asks for the panel or the specialists. Never start it on your own: it uses about twice as much, and in testing it found no more.

## 1. Is there enough to audit?

Run `rulebook.py check` and `counts`. If the map has no purpose, or there are fewer than 10 rules, stop: say there isn't enough yet and suggest capturing or grilling. Start no agents. If `check` reports lines it can't read, show them first, because a reviewer would misread them too.

## 2. Standard audit

Start one `blindspot-reviewer`. It knows only what the brief tells it:

```
The project: <what it is, for whom and why, in two sentences. No rules, no details.>
Files, read all of them: <full paths of the map, every area note and Blind spots.md>
```

Don't list `raw/`, `audits/` or `Panel.md`, and don't add your own suspicions.

Drop a card only if the rulebook already has the item under any status, if it already waits in `Blind spots.md`, or if it would fit a different project unchanged. Keep the reviewer's order, statuses, examples and links. Don't look them up again.

If the reviewer fails or returns no cards, start it once more. If it fails again, save no audit note, and tell the owner that nothing was audited and why. Don't do the review yourself instead.

Go on with step 4.

## 3. Panel audit

### Choose the seats

Read the whole rulebook. If `Panel.md` exists, reuse it, and suggest a change only where the project has moved on.

Otherwise ask yourself who the owner would need to hire to design, build, run and sell exactly this project. Pick 5 to 7 seats, never more than 8:

- **Always:** one seat that speaks for the people who will use it, and one that judges scope, effort, money and legal matters.
- **The rest** are the fields where a mistake would hurt this project most, above all those the owner has said little about. Silence is a reason to add a seat, not to skip it.
- Name narrow, real professions, not "technical expert". For each seat, write what it covers and what it leaves to another seat, so that nothing is covered twice and nothing falls between two.

Save `Panel.md`. Show the panel in one short list and ask whether to change anything, then wait for the answer.

### Run the specialists

Start one `blindspot-specialist` per seat, **all in one message** so that they run in parallel. If the request says `panel=<model>`, start them with that model. They know only what the brief tells them:

```
Role: <profession>
You cover: <...>
Others cover: <seat: what it covers; one line each>
The project: <what it is, for whom and why, in two sentences. No rules, no details.>
Files, read all of them after your first step: <full paths of the map, every area note and Blind spots.md>
```

Don't list `raw/`, `audits/` or `Panel.md`, and don't add your own suspicions. They have to think independently.

If a specialist fails or returns no cards and no "well covered" list, start that seat once more. If it fails again, its field counts as **not audited**.

If no specialist could run at all, save no audit note. Tell the owner that nothing was audited and why.

### Merge

- Combine cards about the same gap. Keep the clearest wording and count the seats that raised it.
- Drop a card if the rulebook already has the item under any status, or if it already waits in `Blind spots.md`. A consequence that nobody has written down stays.
- Drop a card that would fit a different project unchanged.
- Order the rest by what it would cost to find out later.
- Leave examples and links as the specialists gave them. Don't look them up again.

Keep a list of what you dropped and why.

### Ask the advisor

Start one `blindspot-advisor` with the two project sentences, the same file paths, the panel and the merged cards in full. Apply its answer: drop its false alarms, add the cards it found, use its order and its statuses. If you disagree on one, keep the card and say so in the audit note.

If the advisor fails twice, continue without it and say so in the report.

## 4. Save and report

Number the cards from `rulebook.py next-finding`. Take the time from `date +%Y-%m-%dT%H:%M`. Add the cards to `Blind spots.md`, then save the audit note with who reviewed, all the cards and what was dropped. Formats are in [templates.md](templates.md).

Then tell the owner:

1. the 5 most important cards, each as two or three plain sentences that end with its question
2. how many more are waiting in `Blind spots.md`
3. which fields were **not** judged
4. the next step: going through the cards one by one
