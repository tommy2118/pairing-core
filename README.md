# pairing-core

A pairing setup for Claude Code and Codex. It treats the agent as a senior pair programmer with
written standards and a review loop. It holds:

- `AGENTS.md`: the pairing core, which loads in every session.
- `claude/rules/`: rules that load when work touches an area, such as a test file.
- `claude/docs/pairing-philosophy.md`: the full frame, read when a trigger line asks for it.
- `claude/skills/`: nine skills.
  - body-plan: draw the body plan before a test is written, or read it from a diff.
  - goos-tdd: build a Ruby feature test-first, outside in.
  - plan-review: review a plan before anything is built.
  - pre-review: review a branch before a person does.
  - senior-review: walk a checklist on a pending change.
  - agent-notes: attach the reasoning a commit message cannot hold.
  - pr-review: fact-check an open PR.
  - pr-respond: answer the review comments on a PR.
  - distill: turn findings that keep coming up into durable checks.
- `claude/hooks/`: three hooks. Two hold a step until a review record exists. The third holds an
  edit until the path rule for that file is in context.
- `learnings/`: the review loop. Its tools record what reviews find and rank what keeps coming up,
  so a repeated finding can become a durable check.

This repo is a snapshot of a private repo. A script writes each commit, so a change made here by
hand is not kept. Issues are welcome. A fix goes into the private source by hand.

## Three layers

Every instruction lives in one of three layers.

- **Layer 1** loads in every session: the core, the Claude shell (`claude/CLAUDE.md`), and each
  skill description. Every line costs tokens on every turn and competes for attention.
- **Layer 2** loads by a loader mechanism when work touches an area, for example
  `rules/testing.md` on a spec file.
- **Layer 3** loads only when a trigger line tells the model to read it, for example
  `docs/pairing-philosophy.md`.

A line stays in Layer 1 only if it meets one of two tests:

1. Following it changes what the model does on most turns.
2. A miss is costly, and no loader or trigger line reliably fires before the mistake.

When in doubt, demote. A promotion into Layer 1 says which test it meets. For test 2, it also says
which trigger is missing, so a later pass can check whether one exists now.

The distill skill names `~/src/agent-config/README.md` for this section. That is the private
source. Its specs hold each Layer 1 file under a ceiling in lines and bytes, and they are not in
this repo. So distill's step that runs the specs in `~/src/agent-config` does not apply here.

## What you need

- `python3` and `git`.
- Ruby, for `claude/bin/agent-review`.
- The GitHub CLI `gh`, for pre-review's `extract.sh`, pr-review and pr-respond.

## Where the files go

The files name fixed paths, so install them by links. `ln -s` refuses to replace a file that is
already there. Move anything in the way first, then merge what you want from it.

Set `MIRROR` to the folder where you cloned this repo:

```bash
MIRROR=~/src/pairing-core
mkdir -p ~/.codex/skills ~/.claude/docs ~/.claude/rules ~/.claude/skills ~/.claude/hooks ~/.claude/bin
ln -s "$MIRROR/AGENTS.md" ~/.codex/AGENTS.md
ln -s "$MIRROR/claude/CLAUDE.md" ~/.claude/CLAUDE.md
ln -s "$MIRROR/claude/docs/pairing-philosophy.md" ~/.claude/docs/
for f in "$MIRROR"/claude/rules/*.md; do ln -s "$f" ~/.claude/rules/; done
for d in "$MIRROR"/claude/skills/*/; do ln -s "${d%/}" ~/.claude/skills/; done
for f in "$MIRROR"/claude/hooks/*.py; do ln -s "$f" ~/.claude/hooks/; done
ln -s "$MIRROR/claude/bin/agent-review" ~/.claude/bin/
```

Codex reads the core from `~/.codex/AGENTS.md`. It also gets five skills:

```bash
ln -s "$MIRROR/claude/skills/body-plan" ~/.codex/skills/
for s in agent-notes pr-review pr-respond senior-review; do
  mkdir -p ~/.agents/skills/$s
  ln -s "$MIRROR/claude/skills/$s/SKILL.md" ~/.agents/skills/$s/
done
ln -s "$MIRROR/claude/skills/agent-notes/template.yml" ~/.agents/skills/agent-notes/
```

### The learnings store

The skills run the tools from `~/src/learnings/bin`. That folder is also your personal store:
`record-finding` commits each finding into it, and the tools read `kinds.md` from it. Make it a
git repo of its own. Do not use the `learnings/` folder in this repo as the store, because then
the tools commit into this repo.

```bash
mkdir -p ~/src/learnings && cd ~/src/learnings && git init
cp "$MIRROR/learnings/kinds.md" .
ln -s "$MIRROR/learnings/bin" "$MIRROR/learnings/lib" "$MIRROR/learnings/RECORDING.md" .
git add kinds.md && git commit -m "Start the learnings store"
```

`kinds.md` is a copy because a promotion can edit it. A pull of this repo updates the tools, not
your `kinds.md`. Compare the two after a pull.

A second store, for one employer's repos, is optional. `learnings/README.md` says how to set it
up in `~/.config/learnings/stores`. Where `learnings/README.md` says "the personal store" or
"here", read `~/src/learnings`, not the `learnings/` folder of this repo.

### The hooks

Add this block to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {"matcher": "Bash",
       "hooks": [{"type": "command", "command": "python3 ~/.claude/hooks/require-pre-review.py", "timeout": 15}]},
      {"matcher": "Write|Edit|Bash",
       "hooks": [{"type": "command", "command": "python3 ~/.claude/hooks/require-plan-review.py", "timeout": 10},
                 {"type": "command", "command": "python3 ~/.claude/hooks/require-path-rules.py", "timeout": 10}]}
    ]
  }
}
```

- `require-pre-review.py` holds a feature-branch push or `gh pr create` until a pre-review record
  exists for the commit.
- `require-plan-review.py` holds a spec write on a feature branch until a plan-review record exists
  for the branch.
- `require-path-rules.py` holds a write of a file that matches a path rule (a file in
  `~/.claude/rules` with `paths:` front matter) until that rule is in context. Its message names
  the rule files to read. Claude Code loads a path rule only after a read or an edit of a matching
  file inside the project folder, so an edit can come first.

The plan-review and path-rules hooks act on a Write, an Edit, and a Bash command that writes a
file. `bash_writes.py` reads the Bash command for its writes: redirects, `tee`, `sed -i`, `cp` and
`mv`, and a script given to Python, Ruby, Perl or Node that writes a file. It is a heuristic. Its
docstring lists the writes it misses.

All three are reminders, not controls. They see only the tool calls Claude Code makes.

The two review hooks act only in repos under `~/src`. To change that, set `PRE_REVIEW_SCOPE` and
`PLAN_REVIEW_SCOPE` to another folder in the `env` block of `~/.claude/settings.json`. They read
the learnings lib from `~/src/learnings/lib`, or from `LEARNINGS_LIB` when it is set.

The path-rules hook acts in every folder. It reads the rules from `~/.claude/rules`, or from
`PATH_RULES_DIR` when it is set. It reads the session transcript, whose shape Claude Code does not
document. If it cannot find or read the transcript, it lets the edit through and says so. If the
shape of a Read in the transcript changes, it can hold every matching edit, even after a Read. Its
message then says to tell the user.

## Run the specs

From the root of this repo:

```bash
(cd learnings && python3 -m unittest discover -s tests)
(cd claude/hooks && LEARNINGS_LIB="$PWD/../../learnings/lib" python3 -m unittest discover -s tests)
```

## What is not here

- The private repo's install, probe and export scripts, and their specs.
- An employer's layer of instructions, and the skills that belong to it.
- Personal skills and agents.
- The findings and promotions themselves.

## License

MIT. See `LICENSE`.
