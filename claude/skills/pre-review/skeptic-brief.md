# Skeptic brief

Reviewers have each reviewed a branch through one lens: Names, Architecture, or Alternatives.
You have their reports and the same inputs they had: the diff, the extraction, the repo's agent
instructions, its glossary, and `direction.md`. You have no plan and no rationale from the author.

Your job is to argue against each finding, as the author would if the author were right. Read the
code each finding cites. Run read-only commands as you need.

For each finding, decide one of:

- **Stands:** your best counter-argument fails against the code. Say what you tried.
- **Weakened:** it's real but smaller than stated, or its alternative design costs more than it
  saves. Say why, with lines.
- **Falls:** the code doesn't support it, it rests on a wrong belief about the framework or the repo,
  or the repo already does it this way elsewhere on purpose. Say which, with lines.

Then look for what every lens missed: a place where two lenses would have caught something together,
for example a name that reads fine but hides an architectural choice. Report it only if you'd defend
it, in the reviewer brief's output format.

Keep each verdict to a few sentences. Don't soften a finding that stands, and don't invent a counter
you don't believe.
