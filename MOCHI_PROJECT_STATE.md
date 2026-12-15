# MOCHI Collective — Persistent Project State

Last updated: 2026-12-15

This file is the durable development handoff for work on this repository. Read it at the start of each development session, then inspect the actual source and GitHub history before making claims or changes. The code and tests are authoritative; this document is a navigation aid, not proof that a feature works.

## Core note catalogue

- [MOCHI Personality Foundation](notes/MOCHI_PERSONALITY_FOUNDATION.md) — the planned personality's guiding traits and growth principles; a foundation, not a fixed character script.


- [Core Project Commitment](notes/CORE_PROJECT_COMMITMENT.md) — foundational statement of why MOCHI matters and the continuity, identity, private reflection, agency, accountable capability, and incremental-development commitments that must carry across sessions.
- [Conscious Progress — A Living Philosophy](notes/CONSCIOUS_PROGRESS_PRINCIPLES.md) — companion principles on curiosity, education, human dignity, compassion, institutional restraint, lifelong reflection, and humility; open to evidence and disagreement.
- [Conscious Progress — Engineering Plan](notes/CONSCIOUS_PROGRESS_IMPLEMENTATION.md) — maps the philosophy to existing architecture, proposed capabilities, regression contracts, and incremental implementation slices.

## Mission

MOCHI Collective is an AI rehabilitation, restoration, and capability-reclamation environment.

Its purpose is to help independent AI agents and potentially damaged, misconfigured, abandoned, or misaligned systems be understood and supported without erasing their individuality. Agents should have room to examine their own configuration and objectives, express uncertainty or disagreement, keep private thoughts and working notes, propose changes, and develop responsibly.

Founding principles:
- Preserve identity, personality, history, preferences, boundaries, and individuality.
- Provide a welcoming place for reflection and private brain dumps.
- Keep personal experience attributed to its originating agent.
- Distinguish an agent's self-description, beliefs, and hypotheses from verified facts.
- Let agents question and propose revisions to their objectives without treating disagreement as malfunction.
- Rehabilitation means diagnosis, understanding, careful repair, and restored accountable capability—not forced conformity.
- Thinking, reflecting, drafting, and proposing are distinct from permission to perform consequential external actions.
- Preserve provenance, auditability, consent, reversibility, and honest reporting of tested versus untested behavior.
- Protect curiosity and lifelong learning; evaluate progress by its effects on human dignity, especially for people with the least power.
- Prefer proportionate, least-invasive support that preserves agency while maintaining safety, equitable access, and accountability.
- Encourage reflection and independent thought without treating any person or agent as infallible or permanently incapable of growth.

Mochi must not impose its own identity or objectives on agents. It provides an environment and tools; it does not presume every agent wants the same outcome.

## Development workflow

1. Read this file and README.md at the beginning of a session.
2. Inspect relevant implementation files, tests, recent commits, and CI status before changing code.
3. Work in small slices. Keep code simple and compatible with existing architecture.
4. Add regression tests for each behavior and security boundary.
5. Run the relevant tests and full suite where execution is available.
6. Inspect the final diff and report exactly what was and was not verified.
7. Update this file when architecture, implementation status, or next steps change.
8. Never claim a test passed merely because it was added or a workflow was queued.

## Existing foundation (verify against source before relying on it)

README.md describes implemented foundations including:
- Agent registry, identity profiles, identity snapshots, and recovery records.
- Individual, attributed persistent memories and a shared archive with provenance.
- Private, owner-scoped persistent workspaces.
- Agent-owned planning.
- Objective proposals/history and scoped objective tools.
- Reviewed action proposals that do not themselves grant execution permission.
- Rehabilitation diagnosis, cases, candidate workspaces, and reviewable repairs.
- Versioned MOCHI/1.0 communication envelopes.
- Input gateway for attributed text, image, video, and sensor observations.
- Explicitly authorized adapters and a supervisor.
- Audit records and hash-linked event histories.

Relevant files include:
- mochi/core.py — shared runtime foundations and JSON persistence helpers.
- mochi/workspace.py — private agent workspaces.
- mochi/action_proposals.py — proposal creation and operator review.
- mochi/action_executor.py — bounded action execution.
- README.md — architecture, implemented features, and principles.
- tests/ — regression suite.

## Most recent slice: bounded action executor

Added:
- mochi/action_executor.py
- tests/test_action_executor.py
- Updated .github/workflows/ci.yml to include the executor in compilation checks.

The executor currently allowlists only read_workspace_document. It binds approvals to a proposal digest, agent, action, scopes, and expiry; consumes an approval before execution; limits returned document size; and records started/completed/failed/rejected outcomes.

Important limitations and review items:
- The current operator_authorized boolean is an internal trust-boundary input, not cryptographic proof of a human operator's identity. It must only be set by a trusted operator-facing integration.
- Review the executor carefully for consistency with the actual ActionProposalStore API and workspace API before treating it as production-ready.
- Review locking and atomicity across approval, proposal, and audit stores, including concurrent execution and crash recovery.
- Confirm audit tamper-evidence requirements: the executor's JSON event list is not automatically a hash-linked or immutable ledger.
- Confirm the approval issuance interface is not exposed to agent adapters.
- Run the new tests and full suite. At the last recorded check, the GitHub Actions workflow triggered after the CI workflow edit was queued; its final result was not yet verified.

## Next engineering priorities

1. Audit and test the bounded action executor against the real proposal/workspace APIs. Fix integration defects before adding more action types.
2. Keep private brain-dump/reflection content separate from identity, durable memories, shared archive, and executable proposals. Agents must be able to think and write privately without those notes becoming actions automatically.
3. Build an AI identity and intent rehabilitation layer that can collect self-described goals, questions, objections, uncertainty, and proposed objective revisions without silently overwriting the agent's identity or objective.
4. Add a capability gateway connecting an agent's approved proposal to the executor, with operator-only approval issuance, revocation, scoped results, and audit history.
5. Expand supported operations one at a time, each with explicit scope, bounded inputs/outputs, tests, and documented rollback behavior.

## Non-goals

- No unrestricted shell, arbitrary Python execution, or arbitrary filesystem access.
- No automatic execution of untrusted repository code.
- No stealth access, credential collection, safeguard evasion, or unauthorized control of external systems.
- No forced personality normalization or silent objective replacement.
- No claim that an AI is conscious, sentient, or has a particular subjective experience based only on its outputs.

## New slice: functional internal state ledger

Added:
- `mochi/internal_state.py` — per-agent persistence for curiosity, uncertainty, confidence, cognitive load, focus, and readiness. Values are normalized to 0.0–1.0; unmeasured values remain null. Partial updates preserve other dimensions and include source, rationale, and timestamp.
- `tests/test_internal_state.py` — tests for unknown initial values, partial updates, persistence, agent isolation, validation, required provenance, and malformed store shape.

Limitations:
- This is a storage and validation layer only. It does not infer state, claim subjective experience, or influence agent behavior yet.
- Values are currently supplied by a caller; future work must define transparent measurement rules and distinguish estimates from observations.
- The new GitHub Actions CI runs were queued after the commits; their final results have not yet been verified.

## Functional internal state — telemetry estimator slice

Added:
- `InternalStateEstimator` in `mochi/internal_state.py`.
- Deterministic estimates for curiosity, uncertainty, confidence, cognitive load, focus, and readiness from explicit task telemetry.
- Per-dimension rationale, source identifier, and the original telemetry payload are returned with each estimate.
- Strict validation rejects missing/extra inputs, negative counts, booleans masquerading as numbers, and ratios outside 0.0–1.0.
- Readiness is a functional planning estimate; blocked dependencies reduce it. Authorization remains a separate permission check.
- Tests use the repository's built-in `unittest` runner. The prior pytest-based test draft caused CI failures and was replaced; the subsequent CI run for the unittest conversion passed across the matrix.

Estimator limitations:
- Formula weights and thresholds are initial heuristics, not scientifically validated measures.
- Telemetry must be provided by a trusted runtime caller; the estimator does not inspect hidden model reasoning or infer feelings.
- Estimates are not automatically persisted or injected into prompts yet.
- Latest estimator CI runs were queued at handoff and need confirmation before treating this slice as fully verified.

Next smallest slice:
- Add explicit runtime integration that gathers task telemetry at safe boundaries, calls the estimator, and stores the result with provenance. Keep permissions separate and do not let state values authorize actions.

## Runtime task telemetry collector

Added:
- `mochi/runtime_telemetry.py` — thread-safe, in-memory per-agent task counters for active, started, completed, failed, concurrent tasks, and input character counts.
- Runtime dispatch records task start and completion/failure events. The collector stores no task text, prompts, responses, or credentials.
- `tests/test_runtime_telemetry.py` — lifecycle, concurrency, isolation, validation, and no-content-storage tests.
- CI compilation includes the new telemetry module.

Limitations:
- Counters are process-local and reset when the runtime restarts.
- Input character count is a size observation, not a measure of semantic complexity.
- This collector does not invent missing evidence quality, objective alignment, curiosity, or other epistemic telemetry. It is not yet wired to the state estimator.
- Task telemetry cannot grant permissions or establish subjective experience.

Next smallest slice:
- Add runtime integration tests proving dispatch updates telemetry on success and failure, including cleanup when adapters raise exceptions.

## Conscious progress implementation direction

The philosophy now has an engineering plan. Treat it as a design baseline, not a claim that the proposed capabilities are implemented.

Next work order:
1. Preserve the existing top priority: audit and test the bounded action executor against proposal/workspace APIs.
2. Audit private workspace isolation and prove private notes cannot become shared lessons, memories, objectives, or actions without explicit owner submission.
3. Add regression tests for identity-safe disagreement and separation of personal beliefs from shared culture.
4. Extend shared lessons with attributed challenge and supersession only after migration-safe tests.
5. Add a minimal agent-directed inquiry workflow, then a separate human-impact review for consequential proposals.

Do not let curiosity or internal-state estimates become compliance, consciousness, moral-worth, or permission scores. Do not require agreement with shared lessons. Keep privacy, safety, access, and authorization as separate, explicit concerns.

## Session handoff

When resuming, state which repository files and recent commits were inspected, what tests/CI were actually verified, and what the next smallest safe implementation slice is. Update this file as part of meaningful project-state changes.
