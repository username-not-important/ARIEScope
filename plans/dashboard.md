# ARIES dashboard plan

Build a professional local dashboard that makes ARIES experiments easy to
configure, follow, and understand. Use existing run artifacts as the source of
evidence, with the original logs and verifier output available alongside the
readable summary.

## First version

- List previous runs with their configuration, status, duration, and outcomes.
- Start an experiment by choosing a profile, harness, benchmark, model, and
  task. Explain what will run and show when model use may incur charges.
- Show live progress as a readable timeline: model connection, sandbox start,
  agent execution, evaluation, and cleanup. Let users expand individual events
  for technical details.
- Summarize results in plain language, distinguishing harness completion from
  benchmark success. Show the agent's final response and relevant verifier
  checks, with links to the original evidence.
- Let users inspect agent messages and tool activity in order, and filter for
  commands, errors, model calls, and benchmark checks where evidence is available.
- Run locally, reading `runs/` artifacts and launching ARIES on the user's
  machine. Accept credentials privately and keep them out of profiles and logs.

## Later improvements

- Compare runs side by side by outcome, duration, model, harness, and available
  resource measurements. Show missing measurements as unavailable, not zero.
- Add deeper telemetry and exploration after the core run and result experience
  has been validated.

Preserve ARIES's existing task lifecycle, verifier isolation, credential
handling, and distinction between harness, evaluation, and cleanup outcomes.
