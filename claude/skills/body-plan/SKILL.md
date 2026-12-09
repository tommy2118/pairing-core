---
name: body-plan
description: Draws or reads the body plan of a change: what it is drawn at, the message flow as a tree, the joints and what gets injected, who owns each decision, what each object refuses to know, what proves the body walks, where the plan could be bypassed, and a closing Vocabulary list. Two modes. Draw works forward from a feature, task, or plan before any code or test exists. Read works from a diff, branch, PR, or proposal and compares the plan it claims with the plan the code actually has. Use when asked for "the body plan", "can I draw this", "where are the joints", "what does this refuse to know", "is this a real stand-in", or "read the body plan of this diff", and proactively before designing any new object, service, adapter, or collaborator, ahead of goos-tdd and before a test is written. Also use when a design is called "fine" or "ready to build" and no drawing of it exists yet.
---

# Body Plan

Install: ~/.claude/skills/body-plan/SKILL.md, symlinked into ~/.codex/skills/body-plan. Sources of truth: the pairing core at ~/.codex/AGENTS.md (sections "Label Every Move", "Domain Language", "Drawing the Body Plan", "Proving a Stand-In") and ~/.claude/docs/pairing-philosophy.md ("The Drawing Test", "Refusal is Design", "The Review Ritual"). Read those sections at activation if they are not already in context. If this skill and those files disagree, the files win; say so, so the drift gets fixed.

You can write excellent DNA for the wrong creature. This skill exists so the creature gets drawn, and reviewed, before anyone writes DNA for it. The plan is also the thing the tests will encode, so a plan that is hard to draw predicts tests that are hard to write. Surface that diagnosis instead of pushing past it.

## What this skill refuses to do

- Write tests or implementation. Once the plan is approved, the next step is test-first (the goos-tdd skill).
- Review DNA: method bodies, conditionals, style, naming inside a method. That is senior-review.
- Know anything specific to one organization. A repo's own AGENTS.md or CLAUDE.md (and any company layer above it) supplies the domain's names; read them, don't encode them here.

## Pick the mode

**Draw** when the input describes something not yet built. **Read** when the input is code: a diff, branch, PR, or files. A proposal that includes code sketches gets both: read what is there, draw what is missing.

Before either, find the domain's existing names: the repo's glossary or ubiquitous language, its models, its spec descriptions. A coined synonym is only visible against the name it duplicates, and the Vocabulary list needs the name you considered. Include the words the language, the framework and each vendor in the repo already own, such as `Module#name`, `any?`, RSpec's `example`, or a vendor's Collection or bridge. A new term that takes one of them reads as the built-in meaning at the call site. Pick a different word and say which built-in it avoided in the Vocabulary list.

## Preflight (draw mode)

Before the walk, read what reviews keep finding in this repo that a plan could have shown:

```bash
~/src/learnings/bin/preflight --repo-dir <the repo>
```

It lists the kinds most often found in the last 60 days, each with its latest real example, and the rules already landed for them. Walk the draft against each item. In the output, the **Preflight** line says, per item, how the plan answers it or that it doesn't apply. It is evidence of habit, not law: an item that doesn't apply is said to not apply. If the repo has no findings yet, say so in one line.

## The walk

Walk every step in both modes. Report only what has something to say, but never skip the drawing or the Vocabulary list.

1. **Drawn at, and the move.** State what the plan is drawn at: organism (the feature), organ (objects and services), or tissue (one object's methods). Say where you stop and why; there is always a finer drawing below, and a stated stopping point can be reviewed. Also name the move: DNA, local body plan, or architectural. An architectural move (schema, service boundary, auth, persistence, integration strategy) gets flagged as needing agreement before it lands.

2. **Draw it.** A tree of the message flow from the entry point to what comes out, with message names and return shapes. If you cannot draw it, that is the first finding. In read mode, draw what the code does, not what the author describes, and include every path: fallbacks, rescue branches, else arms, callbacks, jobs. That is where a second nervous system grows.

3. **Joints.** List every collaborator and whether it is injected or reached for. Name the nerves explicitly: time, randomness, ENV, logger, job enqueueing, mailers, vendor SDKs. A default argument that builds a concrete class is only a real joint if a test actually substitutes it. Treat every wait on the path as a nerve too: a timeout, a sleep, a lock wait, a retry, or a blocking call. Add up the worst case from the entry point to the answer, and write it beside the limit of whoever waits for that answer (the caller's timeout, the screen, a watchdog, a server thread). A wait with no stated start or length is a finding.

4. **Decision owners.** For each decision the change makes (validation, eligibility, what happens on failure, retries), name the one object that owns it. Two owners, or none, is a finding. Do the same for each fixed value the change uses: a limit, a duration, an ID, an address, a port, a unit. Name the constant or config entry that owns it, and read the value from there. A literal or a second constant beside an owner is a second way, and the copies drift. The expected value a spec asserts follows a different rule: read ~/.claude/rules/testing.md, the paragraph that starts "A spec asks the production owner".

5. **Refusal lists.** For each object, what it refuses to know. An object without a refusal list is named, not designed.

   **Tradeoffs.** Every shape the plan chooses over a plausible alternative gets one line: "X over Y because Z; the cost is W." Synchronous or background, all-or-nothing or partial success, wrapping or changing a consumer, a new object or a method on an existing one. In read mode, name the tradeoff the code made implicitly and whether it looks deliberate. A plan that hides its costs can't be reviewed.

6. **What proves the body walks.** The acceptance test that drives the real entry point, plus a contract spec for anything that must be substitutable. Name each test by what it proves; do not write it. If the object is a stand-in, apply the stand-in check below.

7. **Bypass hunt.** For every joint, look for a path around it: other callers of the same vendor, mailer, or model; fallback branches; callbacks; scripts. In read mode, search the codebase for them rather than trusting the diff's edges. The failure this catches is a rule followed in one place and bypassed in another.

   Then follow what crosses each joint one hop further: not only which method is called, but what the value it hands over or returns carries. A copy where the caller expects the original (a shallow `merge`, a `dup`, a memoized hash), a cached render or cache key that outlives the thing it was built from, a job payload that must survive serialization (raw bytes, whole objects), a write that overwrites something another part still relies on (an original date, a shared default). Each is a quiet second path: the message went through the joint, but its cargo did not arrive intact.

   Then list the edits the change forces. Grep for each name whose signature, members or meaning changes, and count every hit: callers, specs, spec builders and doubles, comments and docs. Put the grep you ran and the count in the plan's Forced edits section, so a reviewer can run it again; list the hits on request.

8. **Domain language.** Storage words (row, record, column, join) in names, comments, or spec descriptions, and synonyms coined for things that already have a name.

9. **Vocabulary.** Each term the change introduces, the existing name considered, and why it falls short. Storage words never qualify. If nothing is new, say "No new terms."

## Stand-ins

When an object is built to be taken in place of another so existing code can accept it, the proof is driving real consumers: a representative render path and settings path, in every context it stands in for, the base included. A `respond_to` check or a shared example listing method names proves the names exist, nothing more.

To find what the proof must cover, trace each consumer one hop further than the method call: what does the caller do with the object it gets back? Look for back-references that return to the base (a child whose `parent` is the original, not the stand-in), writes that land on the wrapped object instead of the stand-in, and identity that leaks (equality, cache keys, URLs, foreign keys). Each one is a place where the caller reaching through a returned object does not get what it needs.

## Evidence and pushback

In read mode, every finding says how it is known: "inferred by reading" or "reproduced by a run" with the command. A pending spec that stops at an earlier guard records intent; it does not reproduce anything. Before calling something new scope, check whether the behavior already existed (git diff, blame); moving an existing responsibility is not adding one.

The author saying it "feels fine" or is "ready" is not evidence either way. Let the drawing decide. That cuts both ways: if the plan is drawable and the joints are real, say so plainly and don't manufacture findings to seem thorough.

## Review before presenting

In draw mode, the plan goes to the user only after the `plan-review` skill has reviewed it. Skip this for a DNA change. Use quick mode for a local body plan and full mode for an architectural change.

1. Run `plan-review` on the drawn plan, as its own steps say: fresh agents, no rationale from this conversation.
2. For each surviving finding, decide whether you agree. Change the plan for the ones you agree with. Keep the ones you disagree with, and say why.
3. Present the revised plan with an **After review** section: what changed and which finding caused it, the findings you disagreed with and why, and the claims ledger's unverified claims as the Prove list.

The user still approves the plan. The review only moves the first round of corrections to before the user sees it. `plan-review` records the pass for the branch, and the require-plan-review hook holds the first spec until that record exists.

## Output

Present in chat first, in this shape. Keep the prose hedged and collaborative; open questions go in their own section rather than being asserted as answers. No em dashes.

The plan is something a person reviews in one sitting, so it has a budget: about 1,000 words. Tables and the tree carry most of it; prose is for the reasoning a table can't hold. Findings and bypass risks get one or two lines each, the most severe first, and stop when they stop mattering; say "more on request" rather than listing every minor item. Open questions: the few that change the plan, at most five. Don't write test code or implementation sketches; name the test by what it proves. If the change genuinely needs more (several organs, an architectural move), draw the organism on one screen and offer the organ plans as follow-ups instead of stacking them.

```markdown
## Body Plan: <feature or change name>

**Mode:** draw | read · **Drawn at:** <organism | organ | tissue>, stopping at <X> because <Y> · **Move:** <DNA | local body plan | architectural>

### Message flow
<tree: entry point, messages, return shapes>

### Joints
| Collaborator | Injected or reached for | Note |

Worst-case wait: <sum of waits on the path> against <the waiting party's limit>

### Forced edits
<the grep you ran> · <count> hits; the list on request

### Decisions
- <decision>: owned by <object>

### Refusals
- **<Object>** refuses to know: <...>

### What proves it walks
- <acceptance test, by what it proves>
- <contract or stand-in spec, by what it proves>

### Findings            (read mode; most severe first, bypasses on top)
1. <finding> (inferred by reading | reproduced by <command>)

### Tradeoffs
- <X> over <Y> because <Z>; the cost is <W>

### Preflight         (draw mode; one phrase per item: answered how, or not relevant)

### After review      (draw mode; what plan-review changed, what you disagreed with, the Prove list)

### Open questions

### Vocabulary
| Term | Existing name considered | Why it falls short |
```

In draw mode, replace Findings with **Bypass risks**: the places a future change is most likely to route around a joint.

Once the plan is approved, offer it as a PR section: a `## Body Plan` heading with the first line, Message flow, Refusals, Tradeoffs, What proves it walks, and Vocabulary, ready to paste into the PR that builds it. A PR-description skill should link to that section rather than restate it. Then hand off to test-first.
