<!--
Starter conventions file for a repository the Sentry autofix agent works on.
Copy it to the target repo as CLAUDE.md (at the root, or in a service folder
such as lambdas/ for conventions specific to that code), or merge it into an
existing CLAUDE.md. Fill in the TODOs with your team's actual decisions and
delete sections that don't apply. Any coding agent working in that repo reads
this file, so keep it about how the code should be written, not about autofix.
-->

# Engineering conventions

## Retries and backoff
- Use: TODO, the existing helper/decorator (e.g. `common/retry.py:with_retries`).
  Don't hand-roll retry loops.
- Defaults: TODO, e.g. 3 attempts, exponential backoff starting at 1s, capped
  at 30s, with jitter.
- Retry only errors that can be transient (timeouts, throttling, 5xx).
  Never retry 4xx validation errors.
- Lambdas: total retry time must stay well under the function timeout
  (TODO: state the timeout, e.g. 60s).

## Timeouts
- Outbound HTTP calls: TODO, e.g. connect 5s, read 30s. Always set one.
- Third-party audio/LLM APIs: TODO.

## Input validation
- Validate at the boundary where data enters (handler, API, queue consumer),
  and guard against the whole invalid range, not only the one value seen in
  an error. For example, durations and sizes must be `> 0`, not just `!= 0`.
- On invalid input: TODO, e.g. log a warning with the identifying IDs and
  skip the item, or raise `ValueError` that the handler turns into a 400.

## Errors and logging
- TODO: which exceptions to let reach Sentry and which to catch and log.
- Never swallow an exception without logging it.
- Don't log secrets, tokens or full user payloads.

## Tests
- TODO: how to run them (e.g. `cd lambdas/<name> && pytest`).
- Each bug fix adds a regression test for each distinct bad input it handles,
  plus one showing a valid input still works.

## Comments and docs
- When a change makes a comment, docstring or README statement wrong, update
  it in the same change.
