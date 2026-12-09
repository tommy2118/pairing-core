---
name: distill
description: Turns recurring review findings from the learnings stores (the personal store and any work store) into durable checks, with the user approving each one. Ranks the finding kinds, has fresh agents find narrow recurring patterns inside the top kinds and check what already covers them, verifies each proposal, presents them one decision at a time, and records every decision with bin/promote. Use when asked to "distill learnings", "what keeps coming up in review", "promote a learning", "turn findings into rules", or to land or withdraw a proposed promotion.
---

# Distill

Review findings repeat. A finding that comes back on change after change belongs where the author
reads it before making the mistake, so the reviews that follow find nothing. This skill finds those
patterns and asks the user, one at a time.

## Where a promotion lands

Pick the earliest place the author reads that fits the pattern. A review brief only teaches the
reviewer, so it comes last.

| Target | Read when | By |
|---|---|---|
| A scoped rule: `~/.claude/rules/<topic>.md` with `paths:` | a matching file is opened, while writing | Claude Code |
| The repo's project memory: `~/.claude/projects/<repo folder>/memory/` | every session in that repo | Claude Code |
| The body-plan walk: `~/.claude/skills/body-plan/SKILL.md` | while drawing a plan | Claude Code, Codex |
| The pairing core: `~/.codex/AGENTS.md` | every session, in every repo | Claude Code, Codex |
| A reviewer brief (pre-review, plan-review) | only inside a review | the reviewer |

- A pattern tied to one repo goes to its project memory. One tied to a kind of file goes to a scoped
  rule. One about how a plan is shaped goes to the body-plan walk. The pairing core and project
  memory are Layer 1: they load in every session. A pattern earns them only by the admission rule in
  ~/src/agent-config/README.md ("Three layers"), and the proposal says which of its two tests it
  meets. When in doubt, demote.
- A brief is a target only alongside an author target, as the safety net, or when no author target
  can show the pattern.
- Preflight already shows each repo's most common kinds before the plan. A promotion is for a
  pattern narrower than its kind.
- No team files while the review workflow is still the user's alone. That includes a repo's
  AGENTS.md, CLAUDE.md, or rules under the work scope (`stores.work_scope` from step 1).

A kind is too broad to promote. The Prove showed that the useful grain is a pattern inside a kind:
"a name kept after the change widened its job", not "bad names". Patterns come from reading the
findings, so agents do that part; the scripts only rank and record.

## Steps

1. **Rank.** Run `~/src/learnings/bin/distill --json --top 5`. Its `stores` names the `personal`
   store, the `work_store` and the `work_scope`; the last two are null when this machine has no work
   store. Read each row's `promotions`: a
   pattern with a `declined` or `landed` promotion is not proposed again. A row whose
   `after_promotion` is above zero is a landed check that is not working: say so first.
2. **Read in fresh agents.** One `general-purpose` Agent per kind, in one message, with
   `distill-brief.md` from this directory, the kind, its row, and `stores` from step 1. Each writes its report
   to the scratchpad and returns a summary. Pass nothing from this conversation.
3. **Verify each proposal yourself.** Open the target at its anchor and read 3 of the cited
   findings. Drop a proposal the findings don't support, or one an existing check already says
   plainly. Say which you dropped and why.
4. **Present** the survivors, most findings first. For each: the pattern, the count and changes, the
   target and anchor, when that target is read and by which tool, the exact wording, and what already
   covers it. Ask for one decision at a time.
5. **Record every decision** with `~/src/learnings/bin/promote` (JSON on stdin; fields in its
   docstring). Never write a promotion file by hand.
   - **Yes, personal target** (a scoped rule, a project memory, body-plan, the pairing core, a brief,
     kinds.md in the `personal` store): make the edit, then record `state: landed` with the text before and after. A new
     project memory also gets its line in that folder's `MEMORY.md`. After an edit to the pairing
     core, run the specs in ~/src/agent-config. If the core goes over its ceiling, move a line out of
     it in the same change, or stop and ask the user to raise the ceiling.
   - **Yes, team target** (a repo's AGENTS.md under the work scope): draft the wording for the
     user's PR and record `state: proposed`. When the PR merges, run `promote --land <file>`; if it closes, run
     `promote --withdraw <file>`.
   - **No:** record `state: declined`, so the next run doesn't propose it again.

## Rules

- Wording from a work-store finding goes into a personal file only as a general rule: no company code,
  names, or paths. Company-specific wording goes only into that company repo's own files.
- Point to a target by an anchor (a heading or a quoted line), not a line number.
- Never edit a team's file directly; the user takes it as a PR.
- Proposals change how every future review runs, so each one is the user's call. Agreement on one is
  not agreement on the next.

## What this skill is not

- Not a review. It reads findings that reviews already verified.
- Not re-filing. A finding filed under the wrong kind is noted in the report, not moved.
