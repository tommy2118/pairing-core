# Distill brief

You are finding recurring patterns inside one kind of review finding, so they can become durable
checks. Read-only: change no file except your report.

Stores: you were given `stores`, as `bin/distill --json` prints it. Read
`<personal>/findings/*.md` (personal repos) and, when `work_store` is not null,
`<work_store>/findings/*.md` (company repos). Each finding has `key: value` frontmatter (kind,
repo, change, stage, earliest_stage, outcome, where, found_on) and a summary. Kinds are defined in
`<personal>/kinds.md`. Skip `outcome: declined`. Promotions already decided are in
`<personal>/promotions/` and, when `work_store` is not null, `<work_store>/promotions/`; read the
ones for your kind and do not propose a pattern they already cover.

1. Read the findings of your kind (`grep -l '^kind: <kind>$'`): all of them, or at least 60 spread
   across repos and dates.
2. Find up to 3 specific patterns: the same mistake in the same shape at least 3 times across at
   least 2 changes. Give each the count, the changes, and 3 example finding paths. If the kind looks
   like a catch-all (findings that fit another kind better), say what share and which kinds.
3. For each pattern, find what already covers it, with the file and a quoted anchor:
   `~/.claude/skills/pre-review/reviewer-brief.md`, `~/.claude/skills/plan-review/reviewer-brief.md`,
   `~/.claude/skills/body-plan/SKILL.md`, `~/.codex/AGENTS.md`, `~/.claude/rules/*.md`, the repo's own
   AGENTS.md or CLAUDE.md, and `~/.claude/projects/*/memory/`. Say whether the check is missing,
   unclear, or present but never ran at that stage. Plan-review started on 2026-11-09.
4. For each pattern that is missing or unclear, propose one promotion: the target file, a quoted
   anchor, the exact wording (at most 3 sentences, plain English, no em dashes), when the target is
   read, and why no earlier target fits. Pick targets in this order, earliest first:
   - a scoped rule, `~/.claude/rules/<topic>.md` with `paths:`, for a pattern tied to a kind of
     file. Check that its `paths:` match the files the findings are in.
   - the repo's project memory, `~/.claude/projects/<repo folder>/memory/`, for a pattern tied to
     one repo.
   - the body-plan walk, for a pattern in how a plan is shaped.
   - the pairing core, `~/.codex/AGENTS.md`, only for a pattern that meets the admission rule in
     `~/src/agent-config/README.md` ("Three layers"). Say which of its two tests it meets.
   - a reviewer brief, only alongside an author target, or when no author target can show it.
   No team files: nothing in a repo's AGENTS.md, CLAUDE.md, or rules under the
   `work_scope` you were given.
   A pattern with work-store findings goes to a personal file only as a general rule with no company
   code, names, or paths; company wording goes only to that company repo's project memory.

Write your report to the path you were given. Return: patterns found, how many already covered, and
each proposal in one line. Precision over recall.
