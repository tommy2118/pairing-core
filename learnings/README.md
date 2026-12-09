# Learnings

The personal store of review findings, and the tooling for every store.

- `bin/record-finding` records findings from plan-review, pre-review, and pr-respond. See
  `RECORDING.md` for its input.
- `kinds.md` is the controlled list of defect kinds. Every store uses it.
- `findings/` holds one file per finding. A machine can also set up a work store, in
  `~/.config/learnings/stores`:

  ```
  work_store = /absolute/path/to/work/learnings
  work_scope = /absolute/path/to/work/repos
  ```

  Findings from repos under the work scope then go to the work store. Without that file, every
  finding goes here.

- `bin/distill` ranks the kinds in every store. The distill skill reads the top kinds for
  recurring patterns and proposes promotions into durable checks. Its `--json` output also names
  the stores it read, so the skill's agents read the same ones.
- `bin/promote` records each decision in `promotions/`: proposed, landed, declined, or withdrawn.
  The user approves each promotion.
- `bin/preflight` shows what reviews keep finding in a repo that a plan could have shown. body-plan
  reads it before drawing, and plan-review checks the plan answered it.
- `lib/learnings.py` holds what the tools share. No tool parses a store file another way.

Run the specs from this directory: `python3 -m unittest discover -s tests`.
