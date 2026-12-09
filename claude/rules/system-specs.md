---
paths:
  - "**/spec/system/**"
  - "**/spec/features/**"
---
System Specs: A Click That Never Arrives

When a click in a system spec seems to do nothing, find where it stopped before touching waits, sleeps or timing. Add capture-phase listeners on document for pointerdown, mousedown, focusout, mouseup and click, wrap window.fetch, click, and read the log:

No events at all: the click never reached the page. That is the browser, not the app. The first suspect is Chrome's own UI over the page, proven once as the password leak warning Chrome opens after a sign-in with a known-leaked password (the usual factory "password123"). While it is open no native input reaches the page, yet script calls and elementFromPoint look normal, and a script-click fallback hides it. Turn it off in the driver's Chrome options (profile.password_manager_leak_detection: false did it in one Rails app) and keep a spec that proves the browser takes a native click after signing in.
It shows only in a newly started browser, so it flakes on the first example of a file and never in a loop inside one example. To reproduce, quit the driver (page.driver.quit) and sign in again on each pass.
A browser that fails to start, its first request refused or cut off (ECONNREFUSED, EOFError from create_session), is a different fault. Under parallel workers, ChromeDriver ports shared between workers can hand a new driver a port another worker's is still shutting down on. Give each worker its own port range (set it where the suite builds its ChromeDriver service), and never quit the suite's own driver to get a fresh browser; use a session of its own.
Events but no request: the handler returned early. Read it.
A request but no change: the server. Read its log.

An intermittent click needs several runs to judge, and a theory of its cause needs a run that makes it fail on purpose. Five green runs once "proved" a cause that a sixth disproved.
Do not make every click resilient by default. A click that should work and does not is a finding, and a blanket retry hides it.
