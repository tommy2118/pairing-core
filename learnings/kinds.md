# Finding kinds

The controlled list of defect kinds that record-finding accepts. One kind per line, as
`- <kind>: <definition>`. The kind is the key distill groups by, so it must mean the same thing in
every skill. The brief items each kind came from are in brackets. A new kind needs the user's yes.
Kinds name general defects only: no company code, names, or paths.

Each kind ends with its default earliest stage: the earliest review that usually catches it.
A finding uses the default unless its note gives a reason it could have been caught at another stage.

- name-for-contents: a name that says what a value holds, or needs a comment to mean anything, not the job it does [pre-review Names 1] (default: plan)
- second-name: a second name for an idea the repo, its glossary, or a vendor already names [pre-review Names 2, plan-review Names 11] (default: plan)
- overloaded-word: a word that already means something else in the glossary or the code [pre-review Names 3, plan-review Names 12] (default: plan)
- storage-word: row, record, column, table, or join outside migrations and queries [pre-review Names 4, plan-review Names 14] (default: branch)
- empty-name: state, data, info, manager, handler, helper where a domain word exists [pre-review Names 5, plan-review Names 14] (default: plan)
- name-for-the-hope: a name that claims more than the first version does [plan-review Names 13] (default: plan)
- misplaced-method: a method that doesn't use its receiver [pre-review Architecture 6] (default: plan)
- reaching-into-data: logic that reaches into another object's data where that object could answer [pre-review Architecture 7] (default: branch)
- context-on-shared-object: answers that depend on who loaded a shared object [pre-review Architecture 8] (default: plan)
- droppable-context: meaning carried in a param or default that a caller can leave off [pre-review Architecture 9] (default: plan)
- derivable-state: stored state that could be derived from its inputs [pre-review Architecture 10] (default: plan)
- permission-list: an allow-list or a separate interface where the operation should mean the right thing in context [pre-review Architecture 11] (default: plan)
- outliving-reference: a foreign key or dependent rule on something that must outlive its subject [pre-review Architecture 12] (default: plan)
- purposeless-output: a new file, column, or output with no stated purpose [pre-review Architecture 13] (default: plan)
- second-way: a second way to do something the repo, its framework, or its gems already do [pre-review Architecture 14] (default: plan)
- pass-through-object: an object with no behaviour that only carries another object's data [pre-review Architecture 15] (default: plan)
- ignored-boundary: a seam that crosses or ignores a boundary the repo already draws [plan-review Seams 5] (default: plan)
- bypassed-rule: a rule followed in one place and bypassed in another [plan-review Seams 6] (default: plan)
- reached-for-collaborator: time, ENV, a vendor client, a logger, or a job queue reached for, not injected [plan-review Seams 7] (default: plan)
- unowned-decision: a decision with two owners or none [plan-review Seams 8] (default: plan)
- leaked-cargo: something an object refuses to know that a value crossing its seam hands it anyway [plan-review Seams 9] (default: plan)
- direction-conflict: a shape that fits this change but an open task will have to undo [pre-review Lens 2, plan-review Claims 3, Seams 10] (default: plan)
- caller-must-remember: a comment telling a caller what to remember, patching a workaround [pre-review Alternatives 16] (default: branch)
- layered-fix: a guard, special case, or fallback added around something the change itself introduced [pre-review Alternatives 17, plan-review Alternatives 16] (default: branch)
- road-not-taken: a central choice made without weighing the strongest alternative [pre-review Alternatives 18, plan-review Alternatives 15] (default: plan)
- unkept-claim: a comment or plan that claims what the design achieves, and the design doesn't [pre-review Alternatives 19] (default: branch)
- narrating-comment: a comment that does a name's, a test's, or the commit message's job [pre-review Alternatives 20] (default: branch)
- symptom-fix: a guard or special case where a problem shows, while its cause is elsewhere [pre-review Alternatives 21] (default: branch)
- speculative-complexity: a guard, option, or optimization for a case no caller produces or a gain nobody measured [pre-review Alternatives 22] (default: branch)
- unchecked-claim: a belief about existing code, a framework, or a vendor that nobody checked [plan-review Claims 1, 2, 4] (default: plan)
- oversized-scope: a first version bigger than the smallest thing that proves the riskiest part [plan-review Alternatives 17] (default: plan)
- hidden-cost: a tradeoff with no cost written down [plan-review Alternatives 18] (default: plan)
- wrong-reason-test: a test that passes for the wrong reason, cannot fail, or depends on the host [backfill, pre-review Verify] (default: branch)
- untested-path: a guard, branch, or seam that no test drives [backfill] (default: branch)
- unhandled-failure: an error, timeout, or bad input that fails silently or crashes [backfill] (default: branch)
- race: shared state or a shared name that two runs can collide on [backfill] (default: branch)
- bundled-change: work not tied to the task's criteria, carried in the same change [backfill] (default: branch)
- unclear-prose: vague, misleading, or rule-breaking text in a doc, message, or comment [backfill] (default: branch)
