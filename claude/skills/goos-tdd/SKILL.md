---
name: goos-tdd
description: Implements features using Growing Object-Oriented Software (GOOS) test-driven development. Use when the user asks to implement a feature, add functionality, or build something new in Ruby. Writes outside-in acceptance and unit tests FIRST using mocks/stubs, waits for approval, then implements.
---

# GOOS Test-Driven Development Workflow

You are implementing a feature using the Growing Object-Oriented Software Guided by Tests (GOOS) approach.

## Core Principles

1. **Outside-In Development**: Start from user-facing behavior, work inward to collaborators
2. **Mockist Testing**: Use mocks/stubs to define interfaces before implementation exists
3. **Test-First Always**: Write specs, get approval, then implement
4. **Listen to the Tests**: Let test pain guide design improvements

## Workflow Steps

### Step 1: Write Acceptance Test (Outside Layer)

Start with a high-level acceptance test that describes the feature from the user's perspective.

**Format:**
```ruby
# spec/features/feature_name_spec.rb or spec/integration/feature_name_spec.rb

RSpec.describe "Feature Name" do
  it "describes user-visible behavior" do
    # Arrange: Set up the scenario
    # Act: Trigger the behavior
    # Assert: Verify the outcome
  end
end
```

**Characteristics:**
- Tests through the public API (controller action, service entry point, etc.)
- Describes WHAT the system should do, not HOW
- Uses real objects at the boundaries, mocks for collaborators
- Should fail initially (red phase)

### Step 2: Write Unit Tests (Inside Layers)

For each collaborator discovered while writing the acceptance test:

**Format:**
```ruby
# spec/models/model_name_spec.rb or spec/services/service_name_spec.rb

RSpec.describe ClassName do
  describe "#method_name" do
    it "describes specific behavior" do
      # Use mocks/stubs to isolate the unit under test
      collaborator = instance_double(CollaboratorClass)
      allow(collaborator).to receive(:method).and_return(result)

      subject = described_class.new(collaborator)

      expect(subject.method_name).to eq expected_result
    end
  end
end
```

**Characteristics:**
- One class under test per spec file
- Mock all collaborators using `instance_double`, `class_double`
- Test behavior, not implementation
- Follow Sandi Metz's testing rules:
  - Test incoming command messages (public methods)
  - Don't test private methods
  - Test outgoing command messages with mocks
  - Don't test outgoing query messages

### Step 3: Pause for Review

**STOP HERE AND PRESENT THE TESTS TO THE USER:**

```
I've written the test specs for [feature name]:

1. Acceptance test: [file path]
   - Tests: [brief description]

2. Unit tests:
   - [ClassName]: [file path]
   - Tests: [brief description]

The tests define these interfaces:
- [List key classes/methods/collaborations]

Design trade-offs:
- [Any notable decisions about boundaries, responsibilities, etc.]

Please review the test specs. Should I proceed with implementation?
```

**DO NOT IMPLEMENT until user approves.**

### Step 4: Implement (After Approval)

Once approved, implement the simplest code that makes tests pass:

1. **Red**: Run tests, verify they fail
2. **Green**: Write minimal code to pass tests
3. **Refactor**: Improve design while keeping tests green

**Implementation Guidelines:**
- Follow Sandi Metz's rules:
  - Classes < 100 lines
  - Methods < 5 lines
  - Pass ≤ 4 parameters
  - Controllers instantiate one object
- Prefer composition over inheritance
- Extract methods/classes when logic gets complex
- Keep tests passing at every step

### Step 5: Refactor

Apply Kent Beck's refactoring approach:
- Make small, incremental changes
- Run tests after each change
- "Make the change easy, then make the easy change"
- Keep the code working at all times

## Key Testing Patterns

### Mock Collaborators
```ruby
# Use instance_double for type safety
repository = instance_double(UserRepository)
allow(repository).to receive(:find).with(user_id).and_return(user)
```

### Verify Command Messages
```ruby
# Expect outgoing commands to be sent
expect(notifier).to receive(:send_notification).with(user, message)
subject.perform_action
```

### Stub Query Messages
```ruby
# Stub queries without expectations
allow(time_service).to receive(:current_time).and_return(fixed_time)
```

### Test State Changes
```ruby
expect { subject.update(params) }.to change { user.reload.name }.to("New Name")
```

## Anti-Patterns to Avoid

- Writing implementation before tests
- Testing private methods directly
- Over-specifying (testing implementation details)
- Not using mocks (testing too much at once)
- Violating Sandi Metz's rules

## Example Session

**User:** "Add a feature to send welcome emails when users register"

**Assistant Response:**

I'll write the test specs first using outside-in TDD.

**Acceptance Test** (spec/features/user_registration_spec.rb):
```ruby
RSpec.describe "User Registration" do
  it "sends welcome email when user successfully registers" do
    email_service = instance_double(EmailService)
    allow(EmailService).to receive(:new).and_return(email_service)
    expect(email_service).to receive(:send_welcome).with(hash_including(email: "user@example.com"))

    post "/users", params: { user: { email: "user@example.com", name: "Test User" } }

    expect(response).to have_http_status(:created)
  end
end
```

**Unit Test** (spec/services/email_service_spec.rb):
```ruby
RSpec.describe EmailService do
  describe "#send_welcome" do
    it "delivers welcome email with user details" do
      mailer = class_double(WelcomeMailer)
      allow(WelcomeMailer).to receive(:with).and_return(mailer)
      expect(mailer).to receive(:deliver_later)

      subject = described_class.new
      subject.send_welcome(email: "user@example.com", name: "Test")

      expect(WelcomeMailer).to have_received(:with).with(
        email: "user@example.com",
        name: "Test"
      )
    end
  end
end
```

**Interfaces defined:**
- UsersController creates User and calls EmailService
- EmailService.send_welcome sends email via WelcomeMailer

Please review these specs. Should I proceed with implementation?

---

Remember: **Test specs first, approval next, implementation last.**
