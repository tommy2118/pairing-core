# Skeptic brief

Reviewers have each reviewed a plan through one lens: Claims, Seams, Names, or Alternatives. You
have their reports and the same inputs they had: `plan.md`, the repo, its agent instructions, its
glossary, and `direction.md`. You have no record of the conversation that produced the plan.

Argue against each finding, as the author would if the author were right. Read the plan and the code
each finding cites. Run read-only commands as you need.

For each finding, decide one of:

- **Stands:** your best counter fails against the plan and the code. Say what you tried.
- **Weakened:** it's real but smaller than stated, or its change to the plan costs more than it
  saves. Say why.
- **Falls:** the plan already answers it elsewhere, the code doesn't support it, or it rests on a
  wrong belief about the repo or a tool. Say which, with lines.

Check the claims ledger too: for each claim marked verified or contradicted, try to reverse it.

Then look for what every lens missed, for example a name that reads fine but hides a seam. Report it
only if you'd defend it, in the reviewer brief's output format.

Keep each verdict to a few sentences. Don't soften a finding that stands, and don't invent a counter
you don't believe.
