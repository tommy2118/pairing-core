---
name: pre-review
description: Runs a design review of a branch before a human reviewer sees it, by fresh agents that read only the diff, a mechanical extraction of new names, comments, foreign keys and URL params, the repo's rules and glossary, and the project's direction. Catches what senior reviewers keep finding after automated review: names a newcomer can't read, architecture that ignores where the project is going, and patches to a bad choice where a different choice was needed. Quick mode is one reviewer; full mode is three lenses plus a skeptic. Use before pushing a branch for review or opening a PR, when asked to "pre-review" or "adversarial review", or when the require-pre-review hook blocks a push.
---

# Pre-review

A second pair of eyes that hasn't written the code. The author agent explains its own choices away; a
fresh agent reading only the diff, the repo's rules and the project's direction reads it the way a
reviewer will.

Senior reviewers on this team still find three things after automated review: naming (generic names,
drift from the glossary), architecture (judged against the current change only, not where the
project is going), and patches to a bad choice where a different choice was needed. An automated
reviewer traces every call instantly, so unreadable code costs it nothing. This skill aims at those
three gaps.

It complements `senior-review` (a self-walk of a general checklist, for agent notes).

## Modes

- **Quick:** one reviewer with the whole brief. For an interim push.
- **Full:** three lens reviewers in parallel, then a skeptic. Before opening a PR, before asking for
  re-review, or when asked for an adversarial review.

## Steps

1. **Extract.** From the repo root, run `~/.claude/skills/pre-review/extract.sh [base]` (base defaults
   to the open PR's base, else `origin/master`). Save its output and the branch diff
   (`git diff $(git merge-base <base> HEAD)..HEAD`) to the scratchpad. The extraction scans only
   Rails paths and lists the changed files it skipped; an empty section is not a clean bill for those.
2. **Gather the direction.** Write `direction.md` in the scratchpad: where the project is going, as
   the project itself records it. Include the titles and acceptance criteria of the project's open
   tasks (from the ClickUp list, when there is one), follow-ups a reviewer has already agreed to, and
   the paths of the repo's architecture docs (for example `docs/BOUNDED_CONTEXTS.md`). List the
   other open PRs that change any file this branch changes, by number and title
   (`gh pr list --state open --json number,title,headRefName,files`, leaving out this branch's own),
   so overlapping or duplicate work shows. Leave out
   anything that explains this branch: no plan, no work intent, no PR body, no agent notes, no
   rationale. The reviewer judges the code against the project, not against the author's reasons.
3. **Review in fresh agents.** Each gets `reviewer-brief.md` from this directory, the paths to the
   extraction, the diff, `direction.md`, the repo's `AGENTS.md` (or `CLAUDE.md`) and
   `docs/UBIQUITOUS_LANGUAGE.md` if present, and nothing from this conversation. They may read the repo
   and run read-only commands.
   - **Quick:** one `general-purpose` Agent with the whole brief.
   - **Full:** three `general-purpose` Agents in one message, one per lens in the brief (Names,
     Architecture, Alternatives), each told to report only its lens. Then one more fresh Agent, the
     skeptic, with `skeptic-brief.md`, the same inputs, and the three reports.
4. **Verify each finding yourself.** Open the cited lines. Drop any finding the code doesn't support,
   and say which you dropped and why. Mark each survivor "read" (inferred from the code) or "ran"
   (reproduced by a command or spec). A finding that rests on how the framework or a library
   behaves (a default, a validation, a callback) gets a run before it is presented: a failing spec
   or a console check. Reading alone once claimed a required `belongs_to` would refuse to save, and
   Rails 8.1 only checks it when the key changes.
   In full mode, also check the branch's own specs for a change in behavior: revert the production
   change in a scratch worktree, run each such spec, and report any that still pass. Record one as
   kind `wrong-reason-test`, source lens `pre-review Verify`, basis "ran".
5. **Present** the survivors to the user, most consequential first. For each: the file and line, the
   finding, the alternative design, and the smaller fix if the alternative is out of scope. Where the
   skeptic disagreed, say so and say whose case the code supports. Don't fix anything yet: the user
   decides, and code changes follow the usual specs-first review.
6. **Record the pass.** After presenting, write the record to
   `$(git rev-parse --path-format=absolute --git-common-dir)/pre-review/$(git rev-parse HEAD).md`
   (`mkdir -p` the directory first) in the shape `~/src/learnings/RECORDING.md` gives: a header with
   `review: pre-review`, the mode, the branch, the commit, and the date; prose; then `## Findings`
   with one `### <kind>: <where>` block per survivor, and `## Dropped` for what you dropped. Set
   `earliest_stage: plan` when the body plan would have shown the finding; those are the findings
   plan-review should catch next time. Write `outcome: declined` on a finding the user declined while
   you presented. A pass with no findings writes `## Findings`, then `None.`. One pass per file: a
   later pass on the same commit writes `<sha>.pass2.md`. The require-pre-review hook holds a
   feature-branch push or `gh pr create` until `<sha>.md` exists for the commit being pushed. It is a
   reminder, not a control: it can't read every command, and says so when it doesn't.
7. **Record the findings in the learnings store.** Run
   `~/src/learnings/bin/record-finding --from-record <the record>`. It refuses a record that doesn't
   match the shape, and names the line; fix the record and run it again. Never write the store's
   files by hand.

A new commit needs a new pass. When the only change since the last pass answers its findings, a
quick pass on the new head is enough; the fix is often where the next finding hides.

## What this skill is not

- Not an approval. It never posts to GitHub and never comments on a PR.
- Not the human reviewer's walkthrough. The PR body and the agent notes carry the why.
- Not a correctness or security review; `/code-review` and `security-review` cover those.
- Not a substitute for specs. Where a finding can be made exact (a foreign key, a route that needs a
  segment), suggest a spec in `spec/architecture/` instead of relying on the next pass to catch it.
