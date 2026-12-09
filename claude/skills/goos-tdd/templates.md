# GOOS TDD Test Templates

Quick reference templates for writing outside-in tests.

## Acceptance Test Template

```ruby
# spec/features/[feature_name]_spec.rb

RSpec.describe "[Feature Name]" do
  it "[describes user-visible behavior]" do
    # Arrange: Set up test doubles for external collaborators
    collaborator = instance_double(CollaboratorClass)
    allow(CollaboratorClass).to receive(:new).and_return(collaborator)

    # Set up expectations for outgoing commands
    expect(collaborator).to receive(:important_action).with(expected_args)

    # Act: Trigger the behavior through public API
    result = SystemEntryPoint.perform_action(input)

    # Assert: Verify the outcome
    expect(result).to eq expected_result
  end
end
```

## Unit Test Template (Service/Model)

```ruby
# spec/[models|services]/[class_name]_spec.rb

RSpec.describe ClassName do
  describe "#method_name" do
    let(:collaborator) { instance_double(CollaboratorClass) }
    let(:subject) { described_class.new(collaborator) }

    before do
      allow(collaborator).to receive(:query_method).and_return(stubbed_value)
    end

    it "performs expected behavior" do
      result = subject.method_name(input)

      expect(result).to eq expected_result
    end

    it "delegates command to collaborator" do
      expect(collaborator).to receive(:command_method).with(expected_args)

      subject.method_name(input)
    end
  end

  describe "#another_method" do
    context "when condition is true" do
      it "behaves one way" do
        # test
      end
    end

    context "when condition is false" do
      it "behaves another way" do
        # test
      end
    end
  end
end
```

## Controller Test Template (Rails)

```ruby
# spec/controllers/[controller_name]_controller_spec.rb
# OR spec/requests/[resource_name]_spec.rb

RSpec.describe ResourceController do
  describe "POST #create" do
    let(:service) { instance_double(ServiceClass) }

    before do
      allow(ServiceClass).to receive(:new).and_return(service)
    end

    context "when successful" do
      it "creates resource and returns success" do
        allow(service).to receive(:create).and_return(success_result)

        post :create, params: { resource: valid_params }

        expect(response).to have_http_status(:created)
        expect(response.body).to include(expected_data)
      end
    end

    context "when validation fails" do
      it "returns error response" do
        allow(service).to receive(:create).and_return(failure_result)

        post :create, params: { resource: invalid_params }

        expect(response).to have_http_status(:unprocessable_entity)
      end
    end
  end
end
```

## Sandi Metz Testing Guidelines

### Test Incoming Command Messages

```ruby
# Public methods that change state
it "updates the record" do
  subject.update(new_value)
  expect(subject.value).to eq new_value
end
```

### Test Outgoing Command Messages with Mocks

```ruby
# Methods that tell other objects to do something
it "notifies the observer" do
  expect(observer).to receive(:notify).with(event)
  subject.trigger_event
end
```

### Don't Test Outgoing Query Messages

```ruby
# DON'T do this - testing implementation detail
it "calls collaborator.get_data" do
  expect(collaborator).to receive(:get_data)  # ❌ Don't test queries
  subject.process
end

# DO this instead - test the result
it "processes data correctly" do
  allow(collaborator).to receive(:get_data).and_return(test_data)  # ✅ Stub queries
  expect(subject.process).to eq expected_result
end
```

### Don't Test Private Methods

```ruby
# DON'T do this
it "private_helper_method returns value" do
  expect(subject.send(:private_helper_method)).to eq value  # ❌
end

# DO this - test through public interface
it "public_method uses helper correctly" do
  expect(subject.public_method).to eq expected_result  # ✅
end
```

## Mock Types

### instance_double (Preferred)

```ruby
# Type-safe mock that verifies methods exist
user = instance_double(User, name: "John", email: "john@example.com")
```

### class_double

```ruby
# For mocking class methods
user_class = class_double(User)
allow(user_class).to receive(:find).with(1).and_return(user)
```

### Verifying doubles with real classes

```ruby
# Ensures mocked methods match real class interface
user = instance_double(User)
allow(user).to receive(:save).and_return(true)  # Fails if User doesn't have #save
```

## Common Patterns

### Stubbing Time

```ruby
# Freeze time for consistent test results
it "timestamps the action" do
  travel_to Time.zone.local(2024, 1, 15, 12, 0, 0) do
    subject.perform
    expect(subject.performed_at).to eq Time.zone.local(2024, 1, 15, 12, 0, 0)
  end
end
```

### Testing Exceptions

```ruby
it "raises error when invalid" do
  expect { subject.dangerous_method }.to raise_error(CustomError, "error message")
end
```

### Testing State Changes

```ruby
it "increments counter" do
  expect { subject.increment }.to change(subject, :count).by(1)
end

it "updates database record" do
  expect { subject.save }.to change { user.reload.updated_at }
end
```

### Testing Collections

```ruby
it "filters items correctly" do
  result = subject.filter(items)

  expect(result).to contain_exactly(expected_item1, expected_item2)
  expect(result.size).to eq 2
end
```

## Anti-Pattern Examples

### ❌ Testing Too Much

```ruby
# Tests implementation details
it "calls three methods in sequence" do
  expect(subject).to receive(:step_one)
  expect(subject).to receive(:step_two)
  expect(subject).to receive(:step_three)
  subject.process
end
```

### ✅ Test Behavior

```ruby
# Tests the outcome
it "completes the process successfully" do
  result = subject.process
  expect(result.status).to eq :completed
end
```

### ❌ No Mocks (Integration Test Disguised as Unit Test)

```ruby
# Hits database, external services, etc.
it "creates user and sends email" do
  user = User.create!(email: "test@example.com")  # Real DB call
  EmailService.new.send_welcome(user)  # Real email service
  expect(user.persisted?).to be true
end
```

### ✅ Use Mocks

```ruby
# Isolated unit test
it "creates user and sends email" do
  repository = instance_double(UserRepository)
  email_service = instance_double(EmailService)

  allow(repository).to receive(:save).and_return(true)
  expect(email_service).to receive(:send_welcome).with(kind_of(User))

  subject = UserRegistration.new(repository, email_service)
  subject.register(email: "test@example.com")
end
```
