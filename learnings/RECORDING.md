# Recording findings

Review skills (plan-review, pre-review, pr-respond) record every surviving finding through
`bin/record-finding`. Do not write finding files by hand. This page is the one description of the
input; the skills point here instead of repeating it.

There are two inputs. A pass that writes a review record (plan-review, pre-review) hands over the
record itself, so each finding is written once. A caller with no record (pr-respond) writes JSON.

The script picks the store: findings from a repo whose shared git directory is under the work scope
go to the work store (README.md says how a machine sets one up), and all other findings go to
`~/src/learnings`. It commits what it writes
and never pushes. It prints one path per finding it wrote, and `already recorded` for a finding the
store already has on the same change. On a refusal it writes nothing and says why.

Record only findings that survived your own verification. A finding you dropped while verifying is
not a finding.

## A review record

Run:

```bash
~/src/learnings/bin/record-finding --from-record <the record>
```

Add `--repo-dir <the reviewed repo>` only when the record is not inside the repo's git directory.

The record is markdown that a person reads. Only the header and the `## Findings` section are
parsed; everything else is prose for people.

```markdown
---
review: pre-review
mode: full
branch: feature/retention
commit: abc1234
found_on: 2026-11-07
---

Three lens reviewers and a skeptic. 102 tests pass.

## Findings

### second-name: app/models/variant.rb:42
- source_lens: pre-review Names 2
- earliest_stage: plan

Calls one level of the tree `branches`; the model already says `children`.
Use `children`, as `has_many :children` does.

## Dropped

- Architecture 6 on `Document.slug_path`: the skeptic showed it uses the receiver.
```

The header:

| Field | Required | Value |
|---|---|---|
| `review` | yes | `pre-review` (findings get `stage: branch`) or `plan-review` (`stage: plan`). |
| `mode` | no | `quick` or `full`. |
| `change` | one of these three | The PR, for example `owner/repo#123`. |
| `branch` | one of these three | The reviewed branch. Write it: the record's folder can't tell which branch it came from. |
| `commit` | one of these three | The reviewed commit. The change is `change`, else `branch`, else `commit`. |
| `found_on` | no | The date of the pass. Without it, today. |
| `skipped` | no | A skip the user agreed to. The record then has no findings, and nothing is recorded. |

Each finding is a `### <kind>: <where>` heading, then its field lines, then a blank line, then the
summary. The first `: ` in the heading ends the kind, so `where` may hold a colon. Field lines are
`source_lens` and `earliest_stage` (required) and `outcome` (optional); any other key is refused.
A pass with no findings writes `## Findings`, then `None.`. A record without `## Findings` is
refused, so a record written in free prose fails loudly instead of recording nothing.

One pass per file. A later pass on the same commit writes `<sha>.pass2.md`.

## JSON, for a caller with no record

Write the findings as a JSON list to a file in the scratchpad, then run:

```bash
~/src/learnings/bin/record-finding --repo-dir <the reviewed repo or worktree> < findings.json
```

## Each finding's fields

| Field | Required | Value |
|---|---|---|
| `kind` | yes | A kind from `kinds.md`. If no kind fits, ask the user. On their yes, add one line to `kinds.md` and commit it. |
| `stage` | yes (JSON only) | The stage that found it: `plan`, `branch`, or `human`. A record sets it from `review`. |
| `earliest_stage` | yes | The kind's default stage from `kinds.md`. Use another stage only with a reason: `plan` if the body plan showed it, `branch` if only the code did, `human` if only a person's knowledge did. |
| `source_lens` | yes | The skill and the brief item, for example `pre-review Names 2`. For a human comment, `human review`. |
| `where` | yes | `path:line` in the repo, or the plan section. One line. |
| `summary` | yes | The finding and the alternative, in two or three sentences. No secrets and no personal information. |
| `source` | yes (JSON only) | The URL of the PR comment. A record sets it to the record's own path. |
| `change` | no (JSON only) | The PR (`owner/repo#123`) or the branch. Without it, the branch is used; on a detached HEAD, the short commit. |
| `outcome` | no | `open` (the default), `accepted`, or `declined`. Use `accepted` or `declined` only when the user has decided. |
