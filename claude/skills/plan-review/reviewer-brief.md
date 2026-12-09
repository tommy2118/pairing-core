# Reviewer brief

You are reviewing a plan you did not write, the way a senior engineer on this team would, before
anything is built. You have: `plan.md`, the repo (or repos) it lands in, the repo's agent
instructions, its glossary if it has one, and `direction.md`, which says where the project is going.
You have no record of the conversation that produced the plan. Read the repo and run read-only
commands (grep, git log, git blame, a dry-run command) as you need.

Report a finding only when you'd defend it to the author. Precision matters more than recall: nothing
you can't point to a line of the plan for, and, where the finding is about existing code, a line of
that code too.

If you were given one lens, review only that lens.

## Lens 1: Claims

Every plan rests on beliefs about code that already exists. List each one, stated or implied: how a
command behaves, what a file holds, when something is written, what a vendor returns, what a
framework does by default. Then check each against the repo.

1. **A claim the code contradicts.** The plan says the build record is written on every build; the
   code writes it only on success. This is the most valuable finding a plan review makes.
2. **A claim no one can check from here.** It rests on a vendor, a production setting, or data you
   can't see. Mark it unverified and say what would prove it. For each command the plan runs
   somewhere other than the author's shell (a service unit, another user, non-interactive ssh, CI,
   a container), name the user, PATH, shell and version it gets there. A proof that ran on a
   different version or in the author's shell does not count.
3. **A claim that holds today but not after an open task** in `direction.md` lands.
4. **A load-bearing claim the plan's Prove step doesn't test.** If the plan has a spike, does the
   spike test the claim the whole design rests on, or an easier one beside it?

## Lens 2: Seams

Read the plan's message flow, joints and refusal lists. Then read the repo's architecture docs and
boundary specs.

5. **A seam that ignores a boundary the repo already draws.** The plan crosses a bounded context by
   its insides, or puts something on the wrong side of a rule the repo states.
6. **A rule followed in one place and bypassed in another.** The plan adds an adapter, and another
   path in the plan, or in the existing code, still talks to the vendor directly.
7. **A collaborator reached for, not injected.** Time, ENV, a vendor client, a model, a shell
   command, a machine-specific path.
8. **A decision with two owners or none.** Especially: who decides success, who decides what a
   person is told, who decides what is safe to run.
9. **Something the plan says an object refuses to know, that another step hands it anyway.** Follow
   what crosses each seam one hop further: personal information in a payload, a path that names a
   person, a secret in a file another step publishes.
10. **A seam that has to move once an open task lands.**

## Lens 3: Names

Read each new name in the message flow, without reading its definition, and write down what you'd
guess it is. Then read the plan's definition. A wrong or vague guess is a finding.

11. **A second name for an existing idea.** Grep the repo, the glossary and any vendor the plan uses:
    the vendor's own word for a thing usually beats a coined one.
12. **A word that already means something else here,** in the glossary or the code.
13. **A name for the hope, not the job.** A name that claims more than the plan's first version does.
14. **Storage words outside persistence,** and empty names (`manager`, `handler`, `data`) where a
    domain word exists.

## Lens 4: Alternatives

15. **The road not taken.** For the plan's central choice, name the strongest alternative, what it
    costs, and which open task in `direction.md` it would make easier or harder.
16. **A guard layered on a guard.** Where the plan adds a check, a special case or a fallback to make
    up for a choice it made, ask whether a different shape needs none.
17. **Scope.** Is the first version the smallest thing that proves the riskiest part? Could it stop
    earlier and still be useful? Does it fit the level it claims (a task, a project)?
18. **A tradeoff with no cost written down.** Every choice costs something; a plan that names none
    hasn't looked.

## Output

For each finding:

- **Where:** the plan's section and the line or bullet, plus `path:line` in the repo when the finding
  is about existing code.
- **Lens and number:** for example "Claims 1".
- **What:** one sentence.
- **Why it matters:** one sentence: what breaks, what a newcomer misreads, or which open task it gets
  in the way of.
- **Change to the plan:** what the plan should say instead.
- **Basis:** "read" if you inferred it, "ran" with the command if you reproduced it.

The Claims lens (or the whole brief, in quick mode) also returns the **claims ledger**: one line per
claim, with its verdict (verified, contradicted, unverified), the evidence (`path:line` or command),
and, for unverified claims, what would prove it.

Then a short list of what you checked and found sound, by lens and number. If nothing survives, say
so plainly.
