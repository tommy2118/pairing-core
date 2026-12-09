---
name: pr-review
description: Pre-reviews an open PR by reading agent-notes, cross-checking self_review claims against the actual code, walking the senior-review checklist on the full range, staging line-anchored comments, walking the author through them interactively, and batch-posting the survivors as a single GitHub review (event COMMENT — never APPROVE). Use for author self-review before marking a PR ready, or when asked to "pre-review this PR" / "walk me through PR #N" / "review the current branch."
---

# PR Review — Accuracy-Only Second-Opinion Pass

**This is the accuracy-only pass.** It does not teach a reviewer the *why* or the *arc*; the PR body and the agent notes do that. This skill is the narrow fact-check: it cross-checks the author's `self_review` claims against the actual diff, walks the senior-review checklist independently, stages line-anchored comments, walks the author through them, and batch-posts the survivors as a single GitHub review. Run it when you want a second opinion on accuracy, or when you already understand the PR and just want fact-checking.

**The author's first-pass review is the agent-notes themselves.** Writing `intent`, `reviewer_attention`, `self_review`, `trade_offs`, and `deviations_from_plan` at commit time *is* the author walking their own work critically. This skill is a second-pass fact-check on top of that first-pass.

The peer who opens the PR later sees two layers: the **author's voice** (via the PR body and the agent notes) and the **LLM's accuracy layer** (line comments from this skill, if run). Both belong on the PR.

**The LLM never approves.** `event` is always `COMMENT`. Approve / request-changes is a human decision downstream — this skill's job is to *raise*, not to gate.

## Inputs

- **A PR number or a branch with an open PR.** If no PR exists, abort and tell the user to `gh pr create` first.
- **Agent-notes in `refs/notes/agent`**, when they exist. Notes are written only for special cases (see `agent-notes`), so most commits have none. On a commit without a note, cross-check its commit message against the diff instead.
- **Plan file** (discovered the same way `agent-notes` discovers it). If absent, proceed and note it in the session summary.

## Flow

1. **Gather.** `git fetch origin refs/notes/agent:refs/notes/agent` (best-effort, don't fail if absent). Enumerate commits via `git log --format=%H <range>`. Load each note with `git notes --ref=refs/notes/agent show <sha>`, parse YAML. Resolve the PR via `gh pr view --json number,headRefOid,headRepositoryOwner,headRepository` to get `commit_id` (the head SHA) and the `owner/repo/number` triple.

2. **Cross-check every `self_review` claim.** For each entry in each slice:
   - **File:line claims** (e.g., *"Matches the policy-as-collaborator pattern in `lib/services/retry_service.rb:8`"*) — open the file, verify the claim is actually true. Wrong → finding.
   - **Factual claims** (e.g., *"TransmitPolicy is 42 lines, all methods ≤4 lines"*) — verify against the actual file. Off by more than ~5% → finding.
   - **Unverifiable claims** (e.g., *"matches existing style"*) — take as input, re-check as part of step 3.

3. **Walk the full range with [senior-review](../senior-review/SKILL.md).** Invoke the sibling skill against the combined diff. Compare its output against the union of the per-slice `self_review` maps. Anything the current walk surfaces that the author's per-slice walks missed → finding.

4. **Stage comments.** Each finding becomes a line-anchored comment:

   ```
   path: lib/foo.rb
   line: 51              # or start_line + line for a range
   side: RIGHT
   body: <one sentence of context> + <one sentence of ask>
   kind: verify | question | pushback | blocker   # internal only; drives the walk
   ```

   Sort: commit order → path → line. Empty staging list is legitimate and means *"walked everything, nothing load-bearing to raise."*

5. **Walk the author through.** Present one staged comment at a time, in this shape:

   ```
   [N/total] path:line  (kind)
     Note says: <relevant self_review or reviewer_attention entry>
     Verified:  <what you actually checked>
     Finding:   <one sentence>
     Action:    keep / drop / edit / demote?
   ```

   Actions: **keep** (posts it), **drop** (removes it), **edit** (revise body before posting), **demote** (lower severity: blocker → pushback → question → verify). **Blockers cannot be dropped** without an explicit "override" from the user.

6. **Batch-post as one GitHub review, then verify.** After the walk, single atomic POST to `/repos/{owner}/{repo}/pulls/{number}/reviews`:

   ```
   gh api -X POST /repos/{owner}/{repo}/pulls/{number}/reviews -f \
     commit_id=<head SHA> \
     event=COMMENT \
     body="<one-line summary: V verified, Q questions, P push-backs>" \
     -f comments='[...kept staged comments...]'
   ```

   **Verify against the response. Belt-and-suspenders against silent failures.** GitHub echoes the created comments in the response's `comments` array. Assert `len(response.comments) == len(staged)`. If fewer landed, diff by `path` + `line` to identify which failed (usually invalid path or out-of-range line), surface specifics to the user, and **do not report clean success**.

   If `gh api` itself fails, surface the error verbatim — do not retry silently and do not post comments individually as a fallback. The batched single-review semantic is load-bearing for the PR timeline.

## Finding discipline

You are reviewing **the author's review of the code**, not the code in isolation. The author already walked the senior-review checklist at commit time and captured their findings in `self_review`, `reviewer_attention`, `trade_offs`, and `deviations_from_plan`. Your job is to **verify that walk and catch what it missed**, not to re-do it from scratch.

A finding is something a senior reviewer would actually raise. **Yes:**

- Diff contradicts the note (undisclosed drift, understated scope, missing deviation)
- A `self_review` claim is factually wrong when you check it
- A Metz / Demeter / feature-envy issue the author's walk missed
- A `reviewer_attention` line where your reading differs from theirs
- Tests whose assertions don't match their description
- `lint: clean` that turns out to have silenced warnings or disabled cops

**No:**

- Style nits linters already caught
- Naming bikesheds unless actively misleading
- "I'd have done it differently" when the author's choice is defensible
- Anything the author explicitly covered in `trade_offs` — the author already thought about it; don't re-litigate

A clean branch with honest notes deserves a clean review — the author did the work up front. **Empty findings is a common and honest output**, not a sign the skill didn't try hard enough.

## Reference

- **Delegates to:** `senior-review` skill (the 12-question walk)
- **Reads notes written by:** `agent-notes` skill
- **Posts via:** `gh api -X POST /repos/{owner}/{repo}/pulls/{number}/reviews`
- **Never uses:** `event: APPROVE` or `event: REQUEST_CHANGES`
