---
name: plan-review
description: Reviews a plan before anything is built, by fresh agents that read only the plan, the repo it lands in, the repo's rules and glossary, and the project's direction. Works on a body plan, a work intent, a design doc, or a plan drawn in chat. Checks every claim the plan makes about existing code, the seams it draws, the names it adds, and the road not taken, and returns the findings plus a ledger of claims that still need proving. Quick mode is one reviewer; full mode is a reviewer per lens plus a skeptic. Use when asked to "review this plan", "pre-review the plan", "plan review", "poke holes in this design", or after a body plan is drawn and before tests are written.
---

# Plan review

A plan is cheap to change and expensive to build wrong. The author of a plan, human or agent, has
already argued themselves into it. A fresh agent that reads only the plan and the repo reads it the
way a senior reviewer will, before any test encodes it.

`pre-review` reviews a branch: code that exists. This skill reviews a plan: code that doesn't
exist yet. The most common miss in a plan isn't a bad name. It's a claim about how existing code
behaves ("the record is written on every build", "the dev error page shows the exception class")
that nobody checked. So the Claims lens comes first, and every run ends with a claims ledger.

## Modes

- **Quick:** one reviewer with the whole brief. For a plan still moving in conversation.
- **Full:** a reviewer per lens in parallel, then a skeptic. Before Prove, before writing the first
  spec, or when asked for an adversarial review.

## Steps

1. **Fix the plan in a file.** If the plan lives in this conversation, write it verbatim to the
   scratchpad as `plan.md`. Copy it as it stands: don't tidy it, don't add the reasons it was
   discussed. If it's already a file (a work intent in `plans/`, a design doc), use that path.
2. **Gather the direction.** Write `direction.md` in the scratchpad: where the project is going, as
   the project itself records it. The open tasks or issues on the project (ClickUp list, GitHub
   issues, whichever the repo uses), follow-ups already agreed, and the paths of the repo's
   architecture docs. Leave out this conversation and anything that argues for the plan. The
   reviewers judge the plan against the project, not against the author's reasons.

   Also run `~/src/learnings/bin/preflight --repo-dir <the repo>` and keep its output for step 4.
   Don't give it to the reviewers: they read the plan fresh, not through last month's list.
3. **Review in fresh agents.** Each gets `reviewer-brief.md` from this directory, the paths to
   `plan.md` and `direction.md`, the repo's `AGENTS.md` and `CLAUDE.md` (both when both exist), and
   its glossary if it has one, and nothing from this conversation. They read the repo and run
   read-only commands. When the plan crosses repos, give them each repo's path.
   - **Quick:** one `general-purpose` Agent with the whole brief.
   - **Full:** one `general-purpose` Agent per lens in the brief, in one message, each told to
     report only its lens and to write its whole report to `<lens>.md` beside `plan.md` before
     returning. Then one more fresh Agent, the skeptic, with `skeptic-brief.md`, the same inputs, and
     the paths to those files. Pass the files, not a summary: a condensed report drops the cited
     lines the skeptic needs to argue back.
4. **Verify each finding yourself.** Open the cited code. Drop any finding the code doesn't support,
   and say which you dropped and why. For each claim in the ledger, check the reviewer's verdict
   against the code. A claim about how a framework, a vendor or a tool behaves gets a run (a
   console check, a one-line script, a spec) before it is marked verified; reading alone isn't
   enough for those.

   Then check the plan against the preflight output from step 2. The plan should have a Preflight
   line that answers each item, or says it doesn't apply. An item the plan ignores, and that the plan
   does touch, is a finding of that item's kind.
5. **Present** the survivors to the user, most consequential first, then the claims ledger. For each
   finding: where in the plan, the finding, and the change to the plan that answers it. Where the
   skeptic disagreed, say so and say whose case the code supports. Don't edit the plan yet: the user
   decides. When `body-plan` runs this skill before it presents a plan, return the survivors and the
   ledger to `body-plan` instead; it presents them with the plan.
6. **Record the pass.** Write the findings and the ledger beside the plan as
   `<plan name>.review.md` when the plan is a file in `plans/`, otherwise in the scratchpad, naming
   the mode and the date. Unverified claims in the ledger are the plan's Prove list: offer them as
   that.

   Then write the record to
   `$(git rev-parse --path-format=absolute --git-common-dir)/plan-review/<branch>.md` (`mkdir -p`
   its directory first; a branch like `feature/x` makes a subdirectory) in the shape
   `~/src/learnings/RECORDING.md` gives: a header with `review: plan-review`, the mode, the branch,
   and the date; prose and the ledger; then `## Findings` with one `### <kind>: <where>` block per
   survivor. A contradicted claim from the ledger is a finding too: give it its own
   `### unchecked-claim: <where>` block. A pass with no findings writes `## Findings`, then `None.`.
   Create the feature branch first if it doesn't exist yet. The require-plan-review hook holds a
   spec write on the branch until this file exists, a spec written through Bash included. It is a
   reminder, not a control: it misses some Bash writes (`~/.claude/hooks/bash_writes.py` lists
   them), and it doesn't notice a changed plan. For a change with no body plan,
   the user may agree to skip; then the record's header says `skipped: <reason>` and has no findings.
7. **Record the findings in the learnings store.** Run
   `~/src/learnings/bin/record-finding --from-record <the record in the git directory>`. That copy
   outlives the scratchpad. It refuses a record that doesn't match the shape, and names the line;
   fix the record and run it again. Never write the store's files by hand.

A changed plan needs a new pass. When the only change answers the last pass, a quick pass is enough.

## What this skill is not

- Not a branch review. Once code exists, use `pre-review`.
- Not the drawing. `body-plan` draws or reads the plan; this skill reviews one that is drawn.
- Not a decision. It never edits the plan, approves it, or posts anywhere.
- Not Prove. It finds the claims that need proving; it doesn't run the spike.
