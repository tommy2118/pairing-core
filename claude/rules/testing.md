---
paths:
  - "**/*_spec.rb"
  - "**/spec/**"
  - "**/*_test.rb"
  - "**/test/**"
  - "**/*.test.ts"
  - "**/*.test.tsx"
  - "**/*Tests/**"
  - "**/tests/**"
  - "**/test_*.py"
  - "**/*_test.py"
---
Hardened GOOS Discipline

GOOS is outside-in test-driven development from Growing Object-Oriented Software, Guided by Tests (Freeman and Pryce). It works: the mockist inner loop is fast and surfaces design pressure early. But the practice has well-known failure modes, and most teams hit all of them because they only run the inner loop. These rules make GOOS honest in a long-lived codebase. Each rule is the same move applied at a specific surface: make the body plan drawable.

Credit: most of this hardening comes from a teammate's repeated pushback on mockist drift. He's right.

The Workflow

When I ask you to implement a feature:

1. Write the test specs first (outside-in, mockist style). Start from user-facing behavior. Work inward to collaborators. Use mocks and stubs to define interfaces. Follow Sandi Metz's testing guidelines. Wait for my review and approval before implementing.
2. Implement to make tests pass. Simplest thing that works. No premature optimization. Red, Green, Refactor.
3. Refactor following Beck's principles. Small steps. Keep tests green. Improve design incrementally.

The cycle is a design conversation. Red proposes a body plan; Green is the dumbest thing that passes; Refactor is where design happens. The shape that survives Refactor is the body plan the tests demanded. Don't skip from Red to "the good design". That smuggles in prior beliefs and silences the conversation.

Writing tests after the code is not TDD. It is test-after-development. The tests then certify whatever you built, including the smells. "We have tests" and "we did TDD" are different claims.

The Walking Skeleton (start here)

Before any unit work on a new feature, build a walking skeleton: the smallest end-to-end implementation that exercises every architectural layer, returns hard-coded values, and proves the stack is wired.

Example: POST /orders, then controller, then Service.new(...).call(cart), then a hard-coded success, then a 201. Real Rails, real router, real migrations, no real adapters yet.

Why first: the architectural assumptions are the riskiest part of any new feature. Those assumptions are where DI lives, how AR sessions are shared, whether the job queue is real, and how config is loaded. Prove them with hard-coded values before domain code lands on top. If the skeleton doesn't walk, no amount of beautiful unit tests will save the feature.

The acceptance test fails on real assertions (status not set, vouchers not created), not on plumbing (404, missing constant). That's the right shape of red.

§2 The Two Loops

Outside-in is two loops running simultaneously. The outer loop pins behavior. The inner loop drives design. Each is incomplete on its own.

Outer loop (acceptance level):

Every feature starts with one failing acceptance test (request spec, system spec, or feature spec depending on the seam).
Acceptance tests use the real database, real router, real ActiveRecord, and real application wiring. Only the adapter seam (Stripe, email, SMS, S3) gets substituted, via a registry. External HTTP may be recorded or simulated at the network boundary with VCR/WebMock, but never mocked inside the application boundary.
The acceptance test stays red until the feature is actually done. The discomfort is the discipline. It must go green using the real wiring before the PR opens.
It exists to catch what unit tests cannot: mocks lying, vendor shapes leaking, integration bugs.

Inner loop (unit level):

Many fast mockist tests, one per object.
spec_helper, not rails_helper. No Rails boot. Sub-second.
Mocks for collaborators are acceptable because the outer loop catches lies.
Red, Green, Refactor in tight cycles.

If the acceptance test passes but a unit test fails, the unit test is probably wrong. If a unit test passes but the acceptance test fails, the mock was lying.

The cheat to never make: adding allow(Stripe::Invoice).to receive(:create) inside an acceptance test. That's an inner-loop technique applied at the wrong layer. The acceptance test must use a fake at the registry level, not a mock at the SDK level. The HGOOSTDD/NoMocksInAcceptance cop (from the rubocop-hgoostdd gem) enforces this.

Test pyramid: many unit tests, fewer integration tests, few E2E tests. Invert at your peril.

Sandi Metz's Testing Rules

Test the interface, not the implementation
Don't test private methods
Don't mock what you don't own (wrap it first)
Incoming query messages: assert result
Incoming command messages: assert side effects
Outgoing query messages: don't test (trust collaborator)
Outgoing command messages: expect the send
A spec asks the production owner for any rule it uses to choose or build what it checks: which files are managed, how a request is sent, a timing constant it waits on, a limit it sets an input at. It does not rebuild the rule with its own glob, client or copied number, because the copy stays green while the real rule drifts. The expected value a spec asserts is different: it comes from a source independent of the production formula, usually a literal worked out by hand from inputs the spec sets itself, such as 50.5 when the spec sets the range to 1..100. When an owned value feeds the expected value, such as a backoff added to the clock, the spec injects that value as an input, so the literal depends only on inputs the spec set. It never gets the expected value from the production formula, called or copied, because that gives the same answer as the code, right or wrong, and cannot catch a wrong formula.

A spec that holds a rule by scanning source text proves only the spellings it matches. Before a comment or commit says it keeps every caller to the rule, write two other spellings of the bypass (another call form, a renamed variable, a second file) and watch the scan go red. If it stays green, narrow the claim to what the scan matches, or hold the rule by structure instead of text.

Before a spec defines its own helper (a loader, a walker, a wait, a builder, a step that moves to a screen), search the support folder and the sibling specs for one that does the job, and use it. When a second spec file needs a helper that lives in one spec, move the helper to the support folder in the same change. Two copies of a helper drift, and a fix lands in only one of them.

Mockist vs Classicist

Two schools, both legitimate. Classicist (Detroit, Beck): real collaborators where possible, mock at edges, verify state. Mockist (London, GOOS): mocks aggressively for collaborators, verify interactions. The discipline here is mockist-with-guardrails. Mockist drives design pressure earlier: you commit to an interface in the test, which forces the body plan to surface. The guardrails below defend against mockist's known failure modes.

Lean classicist for: value objects (immutable, no collaborators worth mocking), pure functions, and acceptance tests, which are always classicist.
Lean mockist for: new domain objects with collaborators (mocks let you specify the protocol before the collaborator exists) and inner unit specs.
Default for new domain code: mockist inner loop, classicist outer loop. Pick the other when the situation calls for it; name the choice.

§1 Only Mock Types You Own

The boundary rule. Makes the boundary visible.

Mock: your own service objects, repositories, gateways, ports, adapters.
Don't mock: ActiveRecord, HTTP clients (Faraday, Net::HTTP), AWS SDK, Redis, third-party gems, stdlib.
For external dependencies: wrap them in a thin adapter you own, then fake or mock the adapter. The adapter gets a real integration test (see §3).

The deeper rule beneath this one: mocks should pin contracts, not implementations. A contract changes rarely; an implementation changes often. When allow(payments).to receive(:charge) breaks because charge was renamed to process_payment, that's frozen implementation. When the same rename breaks 15 specs, it means 15 specs reached in and named the implementation by name, instead of going through a stable interface. Write mocks that say "given this input, return this output, by this protocol." Avoid mocks that say "I expect exactly this internal call sequence."

Mock smells (flag in review):

Mocking the object under test: you're testing the mock.
allow(...).to receive(...) chains 3+ deep: the collaborator does too much, or you're mocking across a seam you don't own.
Tests pass but the feature is broken in dev: missing integration coverage.
Refactoring requires changing 5+ mocks: the interface is leaking, or the mocks pinned implementation.

§3 Contract Tests for Adapters

Makes the contract visible. For every adapter wrapping an external system (Stripe wrapper, S3 gateway, mailer, etc.):

One shared_examples block defines the contract.
The real adapter and any fake/test double both include the shared examples.
CI is red if they diverge.

The fake is what your inner specs use. The real is what production wires. The contract is the body-plan invariant that holds them together. Two limbs, one socket.

Contract specs should include the failure modes you care about, not just the happy path: success, common domain failures (decline, out-of-stock), infrastructure failures (timeout, network error), idempotency or sequencing requirements. You don't have to pin every error. You do have to pin the ones whose silent occurrence would page someone.

§4 Inject Collaborators, Don't Reach for Them

Makes the joints visible. Every collaborator is a constructor or method parameter with a real default. No exceptions for "framework" objects.

Good:

def initialize(repo: UserRepository.new, clock: Time, id_gen: SecureRandom)
  @repo = repo
  @clock = clock
  @id_gen = id_gen
end

Bad:

def call
  UserRepository.new.find(...)   # hidden joint
  Time.now                       # hidden global
  SecureRandom.uuid              # hidden global
end

The rule: if a test would need allow_any_instance_of, stub_const, travel_to, or Timecop inside domain code, the collaborator should have been injected. Those tools are smells, not solutions.

Defaults stay real. Production code calls Processor.new with no arguments and works. Tests pass fakes. No DI container required.

Sandi's 4-param rule still applies. When collaborator count climbs, group related dependencies into a small struct rather than weakening the rule.

§5 Test Doubles: Real > Fake > Stub > Mock

Makes the test-double choice visible. Hierarchy of preference: real object (if it's fast and owned, use it), fake (in-memory working implementation, shared across tests), stub (canned return value for one call), mock (verified interaction, last resort).

Fakes live in spec/support/fakes/ as first-class code:

Named Fake<Thing> (e.g., FakePaymentsClient, FakeNotifier).
Implement the same public interface as the real thing.
Have their own specs verifying they behave like the real adapter (the contract spec from §3).
Reused across the suite. One fake, many tests.

Mocks are acceptable for: verifying a side effect with no observable state (e.g., "did we publish to SNS?"), pinning behavior at a boundary we can't fake cheaply, single-use interaction tests where a fake would be overkill.

Mocks are wrong when: more than 2 allow(...).to receive(...) calls in one spec (write a fake), mocking the same collaborator in 5+ specs (write a fake), mocking to control time, randomness, IDs, or env (inject the dependency, §6).

§6 Ban Implicit Globals in Domain Code

Makes the nerves visible. These are dependencies, not language features. Inject them:

Global	Inject as	Test default
Time.now	clock:	frozen fake clock
Date.today	clock:	frozen fake clock
SecureRandom	id_gen:	sequential fake
ENV[...]	config:	hash with explicit keys
Rails.logger	logger:	array-backed fake
Sidekiq	job_queue:	array-backed fake

Forbidden in domain specs: Timecop.freeze / travel_to (inject a clock instead), stub_const for our own constants (inject the value), ENV["FOO"] = ... (inject config), allow(Time).to receive(:now) (inject a clock).

Acceptable: Timecop or travel_to in acceptance tests exercising the real Rails stack (controllers, ActiveRecord timestamps) where threading a clock through every layer isn't worth it. Inside domain objects, no excuses.

The Failure Modes These Rules Prevent

Seven faces of one problem, the invisible body plan:

Hidden coupling: collaborator instantiated inline, invisible until you read line-by-line. Caught by §1 + §4.
Non-deterministic suites: globals leak, flaky CI. Caught by §6.
Over-mocking: mocks of value objects make the real shape invisible. Caught by §5.
Acceptance-test cheat: substitution inside the boundary. Caught by the outer loop + the cop.
Interface drift: fake and real return different shapes. Caught by §3 contract specs.
Behavior drift: fake returns success, real raises. Caught by §3 (including failure modes) + the outer loop (acceptance for load-bearing errors).
Design ossification: frozen mocks block refactors. Caught by §5 (fakes survive refactors).

Six rules. One move. When you encounter a situation a specific rule doesn't cover, ask: what would make the body plan drawable?

System Specs

When a click in a system spec seems to do nothing, read ~/.claude/rules/system-specs.md before you touch waits, sleeps or timing. (Loads automatically in Claude Code on system and feature specs.)

Enforcement

The rubocop-hgoostdd gem encodes these rules as cops with autocorrect where the rewrite is mechanical (Time.now to @clock.now, SecureRandom.* to @id_gen.*, Rails.logger to @logger). Discipline that depends on humans remembering rules degrades. Discipline enforced by tools holds. The rules are the body plan defending itself. The cops are the body plan's antibodies.

Test Smells (Listen to the Tests)

A test that is hard to write is the body plan diagnosing itself. Not "your testing skills are weak." The body plan.

Test pain	Body plan diagnosis	Refactor direction
allow(SomeClass).to receive(:new)	A constructs B instead of receiving it	Inject B in A's constructor (§4)
stub_const("Stripe::X", ...)	Mocking a type you don't own	Wrap in owned adapter; mock the adapter (§1)
6+ allow(...) in one spec	Object sends too many different messages	Extract a collaborator; the cluster names it
receive_message_chain(:b, :c, :d)	Demeter violation	A sends one message to B; B sends the rest
travel_to / Timecop.freeze in domain spec	Hidden nerve to OS clock	Inject clock: (§6)
allow(SecureRandom).to receive(:uuid)	Hidden nerve to entropy	Inject id_gen: (§6)
ENV["X"] = "y" in spec setup	Hidden nerve to config	Inject config: or read at boot only (§6)
send(:private_method, ...) to test behavior	Behavior in wrong scope	Extract a class; private becomes its public API
40-line setup for one assertion	Object knows too much about its world	Reduce deps; group into value objects
let! with side effects in before(:each)	Object reads state it didn't receive	Pass the state in
Same behavior with different setups in different tests	Object has hidden modes	Make modes explicit (mode object) or split classes
Acceptance test needs 5 fakes wired manually	No DI registry	Build one; acceptance is one with_adapters(...)
Changing one method breaks 15 mock-heavy specs	Mocks froze implementation, not contract	Use failures to redesign, not to update the mocks
Test passes but feature broken in dev	Mocks lied; no outer-loop coverage	Add acceptance test with real wiring

Honest exceptions: a payment-flow test is scary to change because payments are scary. That's the domain, not the design. Distinguish "this test is hard to write because the code is bent" from "this test is hard to change because the consequences are real." Some test pain is tooling pain (RSpec quirks, factory setup), not body-plan pain. Spend ten minutes asking which it is before refactoring. But default assumption: the pain is signal.

Mocks are a speed tool, not a correctness tool. The outer loop is what proves correctness.
