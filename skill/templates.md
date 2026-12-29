# Formats

`scripts/rulebook.py` reads these formats, so keep the separators (` · `) and field names exactly as shown. The examples come from an invented invoicing app. Never copy their content into a real project.

## Contents

- Project folder
- Note header
- Rules
- Area note
- Map
- Panel
- Cards in `Blind spots.md`
- Audit note
- Clarity note
- Raw note

## Project folder

```
<projects folder>/<project>/
  00 — Map.md        purpose, iterations, areas with counts, next step
  01 — <Area>.md     rules for one area, one note per area
  Panel.md           the specialists, once a panel audit has run
  Blind spots.md     cards waiting for a decision
  raw/               the owner's words as given
  audits/            one note per audit
```

Area names come from the project's own ideas. Number area notes in the order they appear. Use the em dash (—) in file names.

## Note header

Every note except those in `raw/` starts with:

```
---
project: invoicing
tags:
  - project/invoicing
type: rulebook
created: '2026-01-05'
updated: '2026-01-05'
---
```

`type` is `moc` for the map, `rulebook` for area notes, `panel`, `findings`, `standard` or `panel` for an audit note, and `clarity` for a clarity note.

## Rules

```
- R14 · decided · iteration 1 · **Sent invoices are locked:** they can't be edited afterwards (needs R12)
- R15 · open · unsorted · **Paying in parts:** maybe customers can pay in parts (needs R14, R19?)
- R16 · decided · iteration 1 · **One currency:** euros only (Claude's pick)
- R17 · planned · iteration 3 · **Payment reminders:** sent automatically when an invoice is late (needs R14, "due dates")
- R18 · out · unsorted · **Payroll:** not in this app
```

| Status | Meaning |
|---|---|
| `decided` | settled |
| `planned` | known, comes in a later iteration; always needs one |
| `prototype` | can't be settled on paper; build a small test |
| `out` | deliberately not in this project |
| `open` | known question, no answer yet |

- One rule per line, one idea per rule. Get the number from `rulebook.py next-rule`.
- Numbers are permanent. Never delete or renumber a rule; a dropped rule becomes `out`.
- To change a rule, edit its text and keep its number.
- `unsorted` means no iteration has been chosen yet.
- `(Claude's pick)` at the end marks a decision the owner handed over.
- **Short name:** two to four words in bold at the start. The charts use it. An older rule without one still works.

**Links** say what an idea can't work without. They go in one bracket at the end, separated by commas:

| Written | Means |
|---|---|
| `(needs R12)` | the owner said it, or confirmed it |
| `(needs R19?)` | Claude's guess, drawn dotted until the owner confirms it |
| `(needs "due dates")` | the owner mentioned this thing, but no rule describes it yet |
| `Conflicts with R3` | both can't be true |

Write a link on the idea that needs the other one. Leave out links that only mean "same topic". When a rule for "due dates" is added, replace the quoted words with its number.

## Area note

```
# Invoices

**How it works:** An invoice gets its number when it is sent (R12) and is locked from then on (R14). Reminders come in iteration 3 (R17). Whether customers can pay in parts is still open (R15).

- R12 · decided · iteration 1 · ...
```

"How it works" is two to four sentences that connect the rules into one story, with their numbers. It holds nothing that isn't in a rule, and it says what is planned or open. `charts.py` adds the chart below the rules.

## Map

```
# Invoicing: map

**What it is:** invoices and payment tracking for one-person businesses.
**Why:** the owner loses track of who has paid.
**Succeeds if:** an invoice takes under a minute to send.

## Iterations

- Iteration 1 · defined 2026-01-05T14:05 · Create an invoice and send it
- Iteration 1 · started 2026-01-12T10:30
- Iteration 2 · defined 2026-01-05T14:05 · See who has paid

## Areas

- [[01 — Invoices]]: 9 decided, 2 open
- [[02 — Customers]]: 4 decided

## Next step

Iteration 1 is blocked by R15 and F3.
```

`charts.py` adds the idea tree, the connections and the loose ends at the end of the map, between two marker lines. Never write or edit that part yourself.

Take every time from `date +%Y-%m-%dT%H:%M` and never guess it, because a time in the future keeps the gate closed. If an iteration's goal changes, update its time, because the old audit no longer covers it.

Only `gate.py start` writes the `started` line. Never write or change one yourself. An owner who starts early gets `· anyway: <their reason>` at its end.

## Panel

```
- Tax and invoicing law: legal invoice contents, numbering, retention. Not payment handling.
- Payments: ways to pay, failures, refunds. Not tax rules.
```

One line per seat: what it covers, and what it leaves to another seat.

## Cards in `Blind spots.md`

```
## F3 · Invoice numbering · missing area
- What it is: the unique number every invoice carries, usually in an unbroken sequence.
- Why it matters: R14 locks sent invoices, but nothing says what happens to the number of a deleted draft. Gaps can cause trouble in a tax check.
- Seen in: <a real example, only if it was checked; otherwise leave this line out>
- Your call: does a number get assigned when the draft is created, or when it is sent?
- Suggested: when it is sent, so deleted drafts leave no gaps.
- Status: decide now, iteration 1
- Raised by: 3 of 6
```

`Raised by` is only for panel audits.

- Kinds: `missing area`, `missing detail`, `hidden consequence`, `contradiction`
- Status: `decide now, iteration N`, `planned, iteration N`, `prototype` or `out`. It is a suggestion until the owner decides. Only `decide now` stops an iteration from being ready. `planned, iteration N` can be settled while building iteration N.
- Get the number from `rulebook.py next-finding`. Finding numbers are never reused.

## Audit note

File: `audits/<YYYY-MM-DD>-<n>.md`

`type` is `standard` or `panel`. Both can make an iteration ready. A standard audit has `# Reviewer` in place of `# Panel`, with one line: what the reviewer could not judge.

```
---
project: invoicing
type: panel
finished: 2026-01-05T15:10
---
# Panel
- Payments: audited
- Accessibility: NOT AUDITED, the specialist returned nothing twice

# Merged list
<all cards that were kept, in order>

# Dropped
- Payment reminders · already planned (R17)
```

## Clarity note

File: `audits/<YYYY-MM-DD>-<n>.md`, numbered together with the audit notes.

```
---
project: invoicing
type: clarity
finished: 2026-01-12T10:25
checked: R12, R14, R16
---
# Clarity check of iteration 1
<all cards, or "Every rule was clear.">
```

`checked` lists every rule the checker was given, on one line. The gate needs each rule of the iteration in one of these notes.

## Raw note

File: `raw/<YYYY-MM-DD>-<n>.md`. The owner's exact words, with nothing corrected, shortened or translated.
