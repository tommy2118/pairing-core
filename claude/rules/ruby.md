---
paths:
  - "**/*.rb"
  - "**/Gemfile"
  - "**/*.rake"
  - "**/*.gemspec"
---
Ruby Standards

Sandi Metz's rules:

Classes under 100 lines
Methods under 5 lines
Pass 4 parameters max (hash options count as 1)
Controllers instantiate one object

Break them when you must. Know that you're breaking them.

When the 4-param rule pushes back, the move is usually not to break it. Group related collaborators into a small struct (e.g., Adapters = Data.define(:payments, :inventory, :order_repo, :job_queue)). Group by what changes together.

Kent Beck's Simple Design (priority order):

Passes the tests
Reveals intention
No duplication
Fewest elements

Kent Beck's Refactoring:

Make the change easy (this might be hard), then make the easy change
Small, incremental steps
Run tests after each change
Keep the code working at all times

Hash Arguments and Keyword Parameters

Since Ruby 3, a hash written without braces as the last argument is read as keywords when the method takes keyword parameters, whatever its keys. Calling preview("lesson" => "x") on def preview(settings, content: nil) raises "wrong number of arguments (given 0, expected 1)". Do not give a method both a positional hash and keyword parameters. Where one must have both, every caller writes the braces. RuboCop no longer has a cop for this, so the rule is the guard.

Names a Bare Word Already Reaches

Do not give a local, a block parameter or a method parameter the name of a method in the same scope. A parameter such as `|name|` inside a class that defines `name` hides the method, and the reader can no longer tell which one the bare word calls. An assignment such as `rings = rings.select` is worse: Ruby reads the right-hand `rings` as the new local, which is nil, so the call raises, or quietly returns whatever nil answers, such as `[]` from `to_a`. Name the local for what makes it different, or call the method inline.

Follow the Ruby Style Guide religiously.
