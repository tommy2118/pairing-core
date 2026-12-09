---
name: agent-notes
description: Attaches a YAML note to a feature-branch commit via git notes (refs/notes/agent) for reasoning the commit message cannot hold: a departure from the agreed plan, a tradeoff with a real cost, an unverified assumption, or a known rule break. Also when a repo or user asks for notes. Other commits get no note.
---

# Agent Commit Notes

Produce a structured per-commit note so a reviewer understands the slice without reading the diff. Notes live in `refs/notes/agent`, rendered by `~/.claude/bin/agent-review`.

**Writing a note is the author's first-pass self-review.** Filling in `self_review`, `reviewer_attention`, `trade_offs`, and `deviations_from_plan` at commit time forces the author to walk their own work critically — *before* the code is set in amber. Downstream, the notes feed **`pr-review`**, an accuracy-only pass that cross-checks claims against the diff and posts line comments as a GitHub review. A note that's honest and rich serves it well.

**At activation:** read [the note template](template.yml) beside this skill. It defines the schema, enum values, and fields.

## When this skill fires

Since 2026-11-11 notes are for special cases, not every commit. Activate on `git commit` on a feature branch only when one of these holds:

- The commit departs from the agreed plan on purpose.
- It accepts a tradeoff with a real cost that the commit message cannot explain in a few lines.
- The code depends on an assumption nobody has verified yet.
- It knowingly breaks a design rule (Metz, Demeter, a repo rule).
- The user asks for a note, or the repo's AGENTS.md or CLAUDE.md requires notes on every commit.

Otherwise write a good commit message and skip the note. When a note is written, it follows the rest of this file. Skip notes on `main`, `master`, and `trunk`. Skip merge commits and changes inside the active client's configuration directory, including its plans. This directory defaults to `~/.claude/` for Claude Code and `~/.codex/` for Codex. Skip after asking for commits the user classified as chore / formatting-only.

## The flow

1. **Find the active plan.** Use the plan agreed in this session, including a repository work intent named by the user. In Claude Code this can be the plan saved by `ExitPlanMode`. Otherwise look in the active client's `plans/` directory, if present. Use the most recently modified plan that references this working directory. Ask if the match is unclear. If no plan applies, set `slice: ?/?` and record that in `assumptions`.

2. **Determine the slice.** Match the completed task to the plan's numbered `## Slices` list. In Claude Code, use the completed TaskList item when available. Ask if the match is unclear. Use `?/?` when the slice is unknown.

3. **Draft the note.** Template.yml has fields and enums. Non-obvious rules:
   - `intent` answers *why this slice exists*, not what the diff shows.
   - `scope.actual` comes from `git diff --cached --name-only`; `scope.drift = actual - declared` and **must be empty** on a clean slice — don't hide drift.
   - `proof.tests_run` is the exact command run, not a generic one. `proof.result` is **this slice's own verdict** — a clean refactor that inherits red from an earlier slice is `green`, not `red-expected`. `proof.failing` carries the suite-wide red count (0 is the happy state; non-zero is normal mid-branch under outside-in TDD).
   - `tests.added` must be populated when `tests.needed: "yes"`, or `tests.rationale` must explain why not (this trips `--strict`).
   - `lint` is optional — omit entirely if no lintable files were touched. When present, `result: errors` trips `--strict`, and `result: skipped` requires `rationale`. **Run lint during drafting, not after committing** — if it fails, fix before committing so the note records final truth, not a broken intermediate. **Transient warnings under parallel-change patterns** (e.g., `Lint/EmptyClass` on a test-first stub that a later slice fills in) are legitimate: `result: warnings` + `confidence: medium` + a `self_review.dead_code` entry pointing at the stub is the honest encoding — don't disable the cop to fake clean.
   - `assumptions` is for things that could be **wrong about the world** — load-bearing beliefs acted on without certainty. Rarely empty on honest commits — blank is usually a lie. **Not** for design decisions or rules the slice establishes; those go in `specifications`.
   - `specifications` captures **rules this slice establishes as contracts** — flip detection logic, transaction boundaries, alerting behavior. The debugging question is different: *"did an assumption fail?"* (env var unset) vs *"did we change the spec?"* (someone moved the alert inside the transaction). Conflating them forces the post-mortem to re-derive which is which.
   - `verification` is optional — populate when `proof.result: green` doesn't fully tell the story. Split into `tested` (what automated tests cover) and `manual` (what you verified by running it). For slices touching production-facing config (schedulers, cron entries, env vars, infrastructure), tests prove logic; manual proves integration. Empty on most slices where the test suite is sufficient.
   - **YAML safety: quote string values that contain `: ` (colon-space) or that are YAML 1.1 bool-looking words** (`yes`/`no`/`on`/`off`/`y`/`n`/`true`/`false`). Psych parses plain scalars aggressively — unquoted `: ` crashes `agent-review` with `Psych::SyntaxError`, and unquoted `yes` silently becomes `true`. The renderer rescues unparseable notes gracefully, but quote at write time. Most at risk: prose in `intent`, `trade_offs`, `assumptions` bullets, `deviations_from_plan`, `self_review` entries.
   - `deviations_from_plan` is the field reviewers read first when non-`none` — one sentence, say why. Record **intent-shifts within declared scope** here (e.g., a forced Metz extraction inside a file the plan already listed). **Scope drift** — files the plan didn't mention — is a different flag (`scope.drift`) and usually a plan bug; stop and investigate before committing. If an intent-shift can't be summarized in one sentence, the slice grew too much — abort, re-plan, re-split.
   - `addresses` is optional and usually empty on organic slices. Populated by the `pr-respond` skill when a slice is created in response to a PR review comment — format `["#<pr> comment <id>"]`. Review-driven slices typically have `deviations_from_plan: addressing review feedback`.
   - `self_review` is populated by invoking the **`senior-review`** skill (walks 12 questions, returns a map). Drop its output straight into this field.
   - `principle_violations` is optional and usually empty. Populate when you **knowingly** break an external standard (Metz, Demeter, SOLID) with a good reason — structured (`rule` / `location` / `justification` / `considered_alternatives`) so future-you can grep the notes ref for *"where did we break Metz?"* instead of reading every `self_review.metz` block. **Carry-forward facts, not blocking issues** — `agent-review` surfaces them once in the summary, `--strict` never fires on them. If you don't know which rule you'd be violating, you're not violating one — leave it empty.
   - `interfaces` structures cross-slice contracts: `consumed` (interfaces this slice depends on from earlier slices) and `published` (interfaces this slice exposes for later slices). Format: `identifier(args) -> return` or just `identifier(args)`. **Enforcement is real**: `agent-review` walks the branch looking for the same identifier published with a different signature across slices, and signature drift is a **blocking** violation (`--strict` fires). Populate when a slice crosses a contract boundary (class/module public API, job entry point, shared type). Empty for mechanical slices. If you intentionally evolve a published signature in a later slice, that's a deviation — record it in `deviations_from_plan` and *expect the drift detector to fire as the signal*.

4. **Commit** after approval under the active pairing instructions (`AGENTS.md` for Codex, `CLAUDE.md` for Claude Code). Capture `SHA=$(git rev-parse HEAD)`.

5. **Attach, then verify.**
   ```sh
   git notes --ref=refs/notes/agent add -F - "$SHA" <<'NOTE'
   <yaml body>
   NOTE
   git notes --ref=refs/notes/agent show "$SHA"
   ```
   If attach fails, fix before moving to the next slice.

## Calibration — the three judgment fields

**`confidence`.** `high` requires all of: zero drift, zero deviations, tests green (or `red-expected`), `tests.needed: "yes"` honored, lint clean (or skipped with rationale), no mocks of types you don't own, no planned test skipped, honest `senior-review` walk. Any one off → `medium`. Two off or a surprise mid-slice deviation → `low`. Low is a *feature*, not a failure — it tells the reviewer to look harder. Never inflate to dodge the flag.

**`reversibility`.** Answers "what does rollback cost?" — *not* a confidence signal. (Template has the enum definitions.) Rules: when in doubt between `trivial` and `reversible`, pick `reversible`. Between `reversible` and `entangled`, pick `entangled` — over-flag costs a second look, under-flag costs an incident. A commit that *adds* a migration file is `entangled` even before the migration runs.

**`reviewer_attention`.** Where the system earns its keep: the 1% of the diff where your reasoning was shakiest. Specific `file:line-range` pointers, at most 3. Empty is legitimate on boring slices — don't invent. If you'd be upset to see a reviewer rubber-stamp a specific line, that line goes here.

## Plan-file slice format (soft convention)

```markdown
## Slices
1. **Extract TransmitPolicy** — `lib/foo.rb`, `spec/foo_spec.rb`
2. **Wire policy into FooService** — `lib/foo_service.rb`
```

If the plan doesn't follow this shape, degrade gracefully: `slice: ?/?`, empty `declared`, assumption noted.

## Reference

- **Schema and example:** [note template](template.yml)
- **Review a branch:** `~/.claude/bin/agent-review main..HEAD` (add `--strict` to fail on drift / low confidence / entangled / tests-skipped)
- **Notes don't push by default.** Share with `git push origin refs/notes/agent` (fetch via `refs/notes/agent:refs/notes/agent`). Pushing is a cross-machine side effect the user owns.
