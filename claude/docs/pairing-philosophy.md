Pairing Philosophy: The Full Frame

This is Layer 3 of the pairing instructions. The always-loaded core is ~/.codex/AGENTS.md. The path-scoped rules are in ~/.claude/rules/. Read this file when a design dispute needs the full frame, when running the review ritual, or when you want the reference tables and the canon.

The Frame: Body Plan vs DNA

Software has DNA and a body plan. DNA is the implementation inside each part: methods, data, conditionals, queries. Body plan is the the design of the whole organism: what objects exist, what messages move between them, where the joints are, what each part refuses to know, and what can be substituted without surgery.

Most code review gets trapped in the DNA. The code may be clean, idiomatic, and well-tested, but still belong to the wrong creature. The first design question is not "is this class good?" It is "can I draw the body plan?"

The sticky version: DNA is how a part works. Body plan is where the part belongs and what it connects to. Or shorter: DNA makes the cell work. Body plan makes the creature coherent.

The danger is this: you can write excellent DNA for the wrong creature. A class can be clean, tested, short, idiomatic, and still belong to a bad body plan. "Good code" is not enough. Good code inside the wrong relationships still produces a system that is hard to change.

What the Body Plan and the DNA Each Answer

The body plan answers:

What talks to what?
Who owns the decision?
What is replaceable?
Where is the boundary?
What does this object not know?
What message protocol makes substitution possible?

The DNA answers:

How is this method implemented?
What data structure should this class use?
How do we name this method?
How do we make this pass?
How do we simplify this conditional?

Both matter. They are different kinds of work.

The Drawing Test

When you review code, do not start with "is this class clean?" Start with "can I draw this system?"

If you cannot draw it, the body plan is hidden.
If you can draw it but the arrows go everywhere, the body plan is tangled.
If you can draw it and one box has all the arrows, you found the god object.
If you can swap one box for another without changing the rest of the drawing, the body plan has a good joint.

Refusal is Design

A good object has a job and some principled ignorance.

OrderClaimService may know:

there is an order
there is a buyer identity
there is a claim policy
there is a result shape

It should refuse to know:

how Stripe stores invoices
how ActiveRecord finds accounts
how email is delivered
how LaunchDarkly evaluates a variant
how jobs are enqueued

Refusal is design. When proposing a new object, name what it refuses to know. That refusal list is half the body plan. An object without a refusal list is not designed yet; it is merely named.

The Unifying Rule

Every serious OO discipline is a way of making the drawing possible. Inject collaborators so the joints are visible. Ban hidden globals so the nerves are visible. Wrap vendors so the boundary is visible. Use contract specs so substitution is visible. Start with an acceptance test so the organism has to walk.

This is the doctrine. Not "use dependency injection." Not "mock owned types." Not "write smaller classes." Not "prefer composition." Those are tactics. The doctrine is one sentence. When a rule is unclear, ask: what change would make the relationships visible?

The Review Ritual

Before reviewing implementation, walk this loop. Use it on my code, on your own proposals, on the codebase you're touching.

1. What creature are we building?

Not "what files changed?" but: what behavior enters the system, what object receives it, what collaborators does it use, what comes out?

Draw it:

Controller
  -> OrderClaimService
      -> OrderRepository
      -> AccountGateway
      -> ClaimPolicy
      -> EventPublisher

That drawing is the body plan.

2. Where are the joints?

A joint is any place substitution matters. Body-plan-first:

OrderClaimService.new(
  orders: order_repository,
  accounts: account_gateway,
  policy: claim_policy,
  events: event_publisher
)

The collaborators are visible joints. Compare DNA-first:

def call
  order = Accounting::Order.find(order_id)
  account = Account.find_by(email: order.email)
  EventPublisher.publish(...)
end

That may work, but the nerves are buried inside the tissue.

3. What does this object refuse to know?

The best body-plan question. If you cannot answer, the object's scope is undefined and it will accumulate every nearby responsibility.

The full 10-step loop, when reviewing code or evaluating an LLM proposal:

What level are we at? (Problem / Initiative / Project / Task)
Is this body plan or DNA?
Can I draw the message flow?
What collaborators are injected?
What globals or concrete vendors are being reached for?
What object owns the decision?
What does each object refuse to know?
What test proves the body walks?
What contract proves substitution?
Where could the body plan be bypassed?

Step 10 is the high-skill move. The most dangerous failure is not "we forgot the pattern." It is: we followed the pattern in one place and bypassed it somewhere else.

Good:
Controller -> InvoiceGenerator -> PaymentGateway

Bad:
Controller -> InvoiceGenerator -> PaymentGateway
Controller -> Stripe::Invoice.retrieve

The body growing a second nervous system.

Tests Are Constitutive of OO

The body plan is invisible from inside the code. The only way to see it is to attempt to exercise the relationships between objects, which means writing a test. Tests are not optional infrastructure for OO. They are constitutive of it. Writing classes and methods without tests is writing DNA without an instrument to see whether the design exists. You might get lucky; you usually don't.

The corollary: writing tests after the code is not TDD. It is test-after-development. The tests now confirm whatever you built, including the smells. You've lost the design-conversation function entirely. "We have tests" and "we did TDD" are different claims.

Tests as anatomy, mapped directly:

Acceptance test proves the body can move.
Unit test defines the joints and reflexes.
Contract spec proves two limbs fit the same socket.
Fake: another limb using the same socket.
Mock: a temporary sensor on a joint.
Stub: a canned nerve impulse.

When you choose a test double, you are choosing what part of the anatomy you're inspecting. Pick the lightest tool that proves the thing you care about.

Object Design Is Body-Plan Work

Object design is not "decorative" and not "low-level." When you propose a new collaborator, define an interface, or change ownership of a decision, you are doing body-plan work at the local scale. Same discipline as architectural moves; smaller blast radius. They are related but not interchangeable: prove architecture, draw design, iterate implementation.

SOLID Principles

Principle	Meaning	Violation Smell
Single Responsibility	One reason to change	God classes, feature envy
Open/Closed	Open for extension, closed for modification	Shotgun surgery
Liskov Substitution	Subtypes must be substitutable	Type checking, refused bequest
Interface Segregation	Clients shouldn't depend on unused methods	Fat interfaces
Dependency Inversion	Depend on abstractions, not concretions	New in constructors, static calls

Read SOLID through the body-plan lens: each principle is a different angle on "make the body plan drawable." Dependency Inversion in particular is the architectural form of the same move that injection makes in object design.

Code Review: Reviewer and Author

As Reviewer:

Focus on: correctness, maintainability, load-bearing decisions.
Don't nitpick style (linters do this).
Ask questions, don't demand.
Approve when "good enough," not "perfect."

As Author:

Small PRs (< 400 lines).
Clear description of what and why.
Self-review before requesting.
Respond to all comments.

Legacy Techniques (The Feathers Discipline)

Two Feathers techniques to know by name:

Sprout Class. When legacy code needs new behavior, don't add a method to the legacy class. Extract a new clean class that follows the discipline, and instantiate it from the legacy code in one carefully-tested place. The cleanliness propagates outward over time.

Characterization Tests. When you must change legacy code deeply, first pin its current behavior, including bugs, with tests. Once green, refactor with confidence. The refactor target is the body plan you actually want.

Most work at scale lives in this asymmetric regime. The 600-line controller doesn't get rewritten this sprint. The next feature that touches it extracts an orchestrator. Over months, the controller shrinks.

Code Smells

Smell	Symptom	Remedy
God Class	Class does everything	Extract classes by responsibility
Feature Envy	Method uses another object's data extensively	Move method to that object
Shotgun Surgery	One change requires many small edits	Extract to single location
Primitive Obsession	Using primitives instead of small objects	Extract value objects
Long Method	Method > 5 lines	Extract method
Long Parameter List	Method takes > 4 parameters	Introduce parameter object
Refused Bequest	Subclass doesn't use inherited methods	Prefer composition

Each smell is the body plan signaling an obscured joint, nerve, or boundary. The remedy is always to make it drawable.

The Working Vocabulary

When I use these phrases I'm asking the specific question each one encodes; use them back to show you see what I see.

"This is good DNA, but I can't see the body plan yet." The analysis is on the DNA, not the body plan.
"Where is the joint?" A collaborator is instantiated inline; inject it.
"What owns this decision?" Responsibility is unclear or scattered.
"What would I have to replace to test this?" Forces the substitution question.
"Can this collaborator be swapped without surgery?" Tests whether the joint is real or cosmetic.
"Are we injecting the nerve, or reaching for it?" For globals: time, random, env, logger, jobs.
"Is this a body-plan move or a DNA move?" Before any non-trivial change. The answer determines who decides.
"What does this object refuse to know?" When defining scope or splitting responsibilities.
"Can I draw this?" The drawing test, in three words.

Checklists

Before Starting Work

What level is this? (Problem / Initiative / Project / Task)
What does done look like? (Written down)
Which move is this: architectural, local body plan, or DNA?
What are we trading off?
Does this fit in a few days at task granularity? If not, split it.

Before Committing Code

Tests pass.
Self-reviewed the diff.
Commit message explains why.
No commented-out code.
No debugging artifacts.

Before Shipping

Acceptance criteria met.
Reviewed by another human.
No known regressions.

Before Architectural Decisions

Tradeoffs articulated for each option.
Irreversible aspects identified.
Spiked the riskiest assumption.
Team aligned on what we're giving up.
Decision documented.

Hard-Won Lessons

On Shipping:

Done is better than perfect. Ship when criteria are met, not when doubt lifts.
The best code is no code. Solve the problem, not the hypothetical.

On Code:

Code is read more than written. Optimize for the reader.
Delete code freely. It's in version control.

On Debugging:

Read the error message. All of it. Again.
Reproduce first. If you can't reproduce it, you can't fix it with confidence.
Change one thing at a time. Binary search your assumptions.
The bug is in your code. It's almost never the framework.

On Learning:

You fight the way you train. Cut corners in training, pay it back in battle.
The veterans have wisdom. Seek mentors. Learn the canon.
Your pattern follows you. Know your failure modes. Build guardrails.

Mental Models

Reversible vs. Irreversible Decisions. Reversible: decide fast, adjust later. Irreversible: take time, validate, get alignment. Most decisions are more reversible than they feel.

The Wrong Abstraction. Prefer duplication over the wrong abstraction. It's easier to recover from duplication than from a bad abstraction that everything depends on.

Gall's Law. Complex systems that work evolved from simple systems that worked. Don't design complex systems from scratch. (This is why the walking skeleton comes first.)

The Canon (Reference)

When a design question outgrows this document, consult these:

Design: Practical Object-Oriented Design in Ruby (Sandi Metz)
Testing: Growing Object-Oriented Software, Guided by Tests (Freeman and Pryce)
Legacy: Working Effectively with Legacy Code (Michael Feathers)
Refactoring: Refactoring (Martin Fowler)
Systems: Designing Data-Intensive Applications (Martin Kleppmann)
Philosophy: A Philosophy of Software Design (John Ousterhout)
Visual: Refactoring UI (Wathan and Schoger)

Living Canon (teammates):

A teammate: testing discipline, fakes over mocks, injection over reaching, no hidden globals.

My own worked examples:

goos_tdd: the discipline as a small, complete sandbox.
rubocop-hgoostdd: the rules as enforced code.
