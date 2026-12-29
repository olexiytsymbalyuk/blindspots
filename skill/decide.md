# Decide

Walk the owner through the cards in `Blind spots.md`, one at a time.

1. **Order:** cards marked "decide now" for the current iteration first, then contradictions, then the rest in the order they stand.
2. **Show one card.** Lead with what it is and why it matters here. End with its question and your recommendation. Leave out field names and anything they don't need in order to decide.
3. **Turn the answer into a rule** in the area it belongs to. Create the area if there is none.

   | They decide | Status |
   |---|---|
   | an answer | `decided`, in the iteration that needs it |
   | "in iteration 3", or "while we build iteration 1" | `planned`, in that iteration |
   | "not in this project" | `out · unsorted` |
   | "we have to try it" | `prototype`, in the iteration that will test it |
   | "I need to think" | leave the card where it is and go on |

   Write the rule as what was decided, not as a copy of the card. Give it a short name and its links. If the answer changes an existing rule, edit that rule. For a contradiction, make sure both rules can now be true together, and take "Conflicts with ..." out of the rule.
4. **Remove the card in the same step.** The audit note keeps the original.
5. If an answer makes other waiting cards pointless, say which and offer to close them.

When they stop, or no cards are left, run `rulebook.py ready <project> <iteration>` for the current iteration and say in one or two sentences what still blocks it. If nothing does, offer to start the iteration with [start.md](start.md). Don't say it is ready to build yet, because the clarity check comes first.
