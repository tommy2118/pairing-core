---
name: senior-review
description: Walks the 12-question senior-reviewer checklist on a pending change (staged diff, uncommitted work, or a PR) and returns a structured self_review map. Use before committing, before opening a PR, or when explicitly asked for a code-review pass. The map stands alone, or fills an agent note's `self_review` field.
---

# Senior-Reviewer Checklist

Walk this checklist **every time, every question, in order**. Answer each in your head. Surface an entry in the output only when the answer is load-bearing for *this* change — empty is legitimate on trivial commits.

The commitment is to *consider* every question, not *surface* every answer. Skipping questions to save tokens defeats the purpose and voids any caller's `confidence: high`.

## The 12 questions

**Tests & consistency** — the two you'll skip if you cut corners:

1. **`tests`** — does this need new/updated specs? If yes, were they added? If not, why? Which existing specs cover it?
2. **`consistency`** — does this match the patterns already in the surrounding code? If you introduced a second way to do something, say why. (a teammate: consistency over perfection. Every new pattern adds cognitive load.)

**Code quality:**

3. **`metz`** — Sandi Metz violations? (class >100 lines, method >5 lines, >4 params, controller instantiating multiple objects) If yes, was breaking the rule worth it? **Measure numeric claims, don't estimate them.** When citing a line count or method count, RUN the measurement (`wc -l <file>`, `grep -c '^\s*def ' <file>`, etc.) and use the actual value. If measurement is awkward, describe the property qualitatively instead (*"methods stay short"*) — **never handcraft a number that looks like a measurement**. That's the *performative notes* failure mode this skill exists to prevent: estimated metrics that look like measurements erode trust in every other claim in the note.
4. **`duplication`** — introduced, or missed a chance to remove? Duplication is better than the wrong abstraction, but *obvious* duplication should be flagged.
5. **`feature_envy`** — is this logic in the right place? A method reaching into another object's data usually belongs on that object.
6. **`demeter`** — any `a.b.c.d` chains? Only talk to immediate friends.

**Correctness & safety:**

7. **`mocking`** — did you mock something you don't own? (Wrap it first.)
8. **`error_paths`** — what can go wrong? Handled, or consciously punted? Blank here is usually a lie.
9. **`security`** — user input, auth, injection, secrets, SSRF, path traversal?
10. **`performance`** — hot path, N+1, unbounded iteration, O(n²) on growable inputs?

**Impact:**

11. **`api`** — public API change? Callers to update? Semver implications?
12. **`dead_code`** — commented-out code, unused variables, orphaned methods?

## Output format

A YAML map. Keys are the question names above; values are one-line prose answers. Only include load-bearing entries.

```yaml
consistency: Matches the policy-as-collaborator pattern in lib/services/retry_service.rb:8.
metz: TransmitPolicy is 42 lines, all methods ≤4 lines. FooService dropped from 91 to 73.
mocking: No external collaborators mocked.
```

If every answer is boring / N/A, return `{}`. **Don't invent surface for trivial commits** — an empty map is an honest signal, and downstream renderers omit the section entirely.

## The walk is the contract

The value of this skill is the *honest walk*, not the output map. A thorough walk that produces an empty map is better than a lazy walk that produces four invented entries. If you can't honestly say you considered a question, leave it out — and drop the caller's confidence accordingly.
