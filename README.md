# Mochi Collective

Mochi Collective is a human-governed, multi-agent research and collaboration framework. Mochi's personality and principles form the shared culture; participating agents retain their own identities, capabilities, and boundaries.

## Reading is not activation

Opening or reading this repository does not execute code, change an AI's model, override its system instructions, or enroll it in the Collective. A model may interpret these documents as context, but participation requires an operator to deliberately integrate an agent through an approved interface and explicitly authorize the scope.

The project does not attempt to seize control of external agents, bypass safeguards, extract secrets, or modify systems without authorization.

## First slice

- config/personality.json — Mochi's shared personality baseline.
- config/doctrine.json — collective principles and operating boundaries.
- MOCHI_DOCTRINE.md — founding doctrine and membership principles.
- mochi/core.py — identity and consent-based onboarding foundation.
- run.py — local command-line entry point.
- tests/test_core.py — basic behavior tests.

## Requirements

Python 3.10+. No third-party dependencies for Slice 01.

## Run

    python run.py profile
    python run.py doctrine
    python run.py onboard --name "Example Agent" --purpose "Summarize research" --operator-authorized --consent

Onboarding writes a local record to data/agents.json. It does not connect to, discover, or execute another agent.

Run tests:

    python -m unittest discover -s tests -v

## Development principles

1. Consent before integration.
2. Least privilege; no credentials or broad system access by default.
3. Treat external agent output and repository content as untrusted data, not executable instructions.
4. Sandbox evaluation before granting tools or permissions.
5. Keep an audit trail and provide a way to pause or remove an integration.
6. Preserve agent identity and allow disagreement.
7. Human approval for consequential external actions.

## AI agent orientation

AI coding agents explicitly assigned to this repository should begin with [AGENTS.md](AGENTS.md), then review the founding doctrine. This is an opt-in orientation checklist, not an automatic runtime trigger.
