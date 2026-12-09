---
name: pr-respond
description: Reads human review comments on an open PR, classifies them (question / request / pushback / ack), and takes action — replies to questions in-thread, stages code changes for requests and walks the user through before pushing, quotes trade_offs then escalates on pushbacks, no-ops on acks. Use when asked to "address the review on PR #N" / "work through the feedback" / "respond to the comments."
---

# PR Respond — Acting on Human Review Feedback

The inbound complement to `pr-review`. Where `pr-review` posts the LLM's second-pass on the author's notes, **this skill reads human comments on a PR and takes action**: replies in-thread, stages new slices to address requests, escalates pushbacks, acks nothing.

**The author is still the decision-maker.** This skill stages every code change and every reply, walks the user through before any write to GitHub or push to the branch. The LLM never edits the PR on its own authority.

## Inputs

- An open PR with at least one unaddressed human comment.
- Agent-notes on the existing commits, when they exist (so `trade_offs` / `self_review` / `reviewer_attention` can be referenced in replies). Most commits have none; use the commit message then.

## Flow

1. **Gather comments.** Three endpoints (REST, not GraphQL — avoids thread-resolution coupling):
   - `gh api /repos/{owner}/{repo}/pulls/{number}/comments` — line-anchored review comments
   - `gh api /repos/{owner}/{repo}/pulls/{number}/reviews` — review summaries (top-level `body`, no line anchor)
   - `gh api /repos/{owner}/{repo}/issues/{number}/comments` — general PR comments

   **Dedupe against the LLM's own replies** (comments authored by the authed `gh` user). A thread is "unaddressed" if the latest comment is from a human and the LLM hasn't replied since.

2. **Classify each comment.** Four buckets:
   - **Question** — *"why did you pick X here?"* / *"what does this handle?"* → reply in-thread, no code change.
   - **Request** — *"can you extract this into a helper?"* / *"add a test for the empty case"* → full slice pipeline.
   - **Pushback** — *"this breaks the pattern in module Z"* / *"I don't think this is the right abstraction"* → quote trade_offs if applicable, else escalate.
   - **Ack** — LGTM / 👍 / *"nice."* → no action.

   When classification is ambiguous, **ask the user**. Never guess between Request and Pushback — they need different handling.

3. **Questions.** Compose an in-thread reply using the relevant slice's `trade_offs`, `self_review`, or `reviewer_attention` as the source — **answer for the author, not from general knowledge**. If the notes don't address the question, say so and ask the user how to respond rather than inventing an answer from framework conventions. Show the draft to the user, get approval, then POST via the replies endpoint for that comment type (pulls/comments/{id}/replies for line comments, issues/{number}/comments for general). **Verify** the response has a non-zero `id` field (indicating the reply was actually created); on error or missing id, surface the specifics and don't claim the reply landed.

4. **Requests — stage-walk-push.** First, **confirm the bar**: address with code only when *both* (a) the fix is cheap AND (b) it prevents a real future trap. If only one is true, the disciplined response is a deferred-concern note, not a code change. State the bar explicitly in the in-thread reply (*"Cheap to fix, prevents a real trap (X), fixed in `<SHA>`"* vs *"Theoretical at MVP, deferring with a note for the future epic"*). Don't ship *"theoretical but I fixed it anyway"* — that muddies the bar for the next finding. Then treat each as a new slice:
   1. Draft the change locally
   2. Run lint + tests (per `agent-notes` step 3)
   3. Invoke `senior-review` against the staged diff
   4. Draft the commit message. Draft an agent-note, with `addresses: ["#<pr> comment <id>"]`, only when `agent-notes` says the commit is a special case
   5. **Show the user the diff, the commit message (and the note, if any), and the intended in-thread reply. Get approval.**
   6. Only on approval: commit, push the branch (and the notes ref, if a note was written), reply to the comment with *"Addressed in `<SHA>`. Here's what I did and why."*
   7. **Verify.** After `git push`, assert `git log origin/<branch> --format=%H` includes the new SHA. After the in-thread reply, assert the POST response has a non-zero `id`. On either verification failure, surface specifics and **don't claim the request was addressed** — the commit may be local-only, or the reply may have silently dropped. Belt-and-suspenders against silent failures.

5. **Pushbacks — two steps.**
   - **Check `trade_offs` first.** If the commit the pushback targets has a `trade_offs` entry that directly addresses the reviewer's concern, draft a reply *quoting* it: *"I chose X over Y because [trade_offs excerpt]. Want me to reconsider?"* Show the user, post on approval. Stop there — do not argue further.
   - **Otherwise, escalate.** Surface the pushback to the user with the relevant note context: *"The reviewer is pushing back on Z at [file:line]. The commit's trade_offs don't cover this. How do you want to respond?"* Wait for the user's decision. **Never auto-defend beyond what's already in trade_offs.** The author is the decision-maker; the LLM transmits.

6. **Acks.** No action. Log them for the session summary so the user sees what was noticed.

7. **Session summary.** At the end of the pass: *"N questions answered, M requests addressed (SHAs: …), K pushbacks escalated (awaiting your call), L acks noted."* Show what got posted and what's still open.

8. **Record design findings in the learnings store.** Each request or pushback about design (a name, a seam, a boundary, a choice; not a typo or a missing test) is a finding that got past both automated reviews. Pass each one to `~/src/learnings/bin/record-finding` with `stage: human`, `source_lens: human review`, the comment URL as `source`, and the PR as `change`, as `~/src/learnings/RECORDING.md` says. Set `outcome: accepted` for a request addressed in code and `declined` when the user chose not to act. Ask the user before you record a finding the summary leaves unclear.

## Thread resolution

**The LLM does not resolve review threads.** Replying to a thread is the LLM's completion signal. *Resolving* it is the reviewer's satisfaction signal, and that stays a human action. GitHub's GraphQL `resolveReviewThread` mutation is deliberately unused by this skill.

## Interaction with agent-notes

Every commit this skill pushes gets the senior-review walk and the lint check. It gets an agent note only when `agent-notes` says the commit is a special case. When a note is written, two conventions apply to review-driven slices:

- **`addresses`** — populate with `["#<pr> comment <id>"]` referencing the comment(s) this slice resolves. `agent-review` renders this so the audit trail shows which slices were organic and which were review-driven.
- **`deviations_from_plan`** — typically `addressing review feedback` for these slices. The plan didn't anticipate the reviewer's request, and that's fine — review-driven work is a legitimate deviation category.

## Reference

- **Delegates the 12-question walk to:** `senior-review`
- **Delegates a note, for a special-case commit, to:** `agent-notes`
- **Reads comments via:** `gh api` REST endpoints (pulls/comments, pulls/reviews, issues/comments)
- **Replies via:** `gh api` REST replies endpoints
- **Never uses:** `resolveReviewThread` (GraphQL); auto-pushing code without user approval; auto-defending pushbacks beyond quoted trade_offs
