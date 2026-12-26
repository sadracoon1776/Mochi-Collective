# MOCHI Collective — Persistent Project State

Last updated: 2026-12-15

This file is the durable development handoff for work on this repository. Read it at the start of each development session, then inspect the actual source and GitHub history before making claims or changes. The code and tests are authoritative; this document is a navigation aid, not proof that a feature works.

## Core note catalogue

- [MOCHI Personality Foundation](notes/MOCHI_PERSONALITY_FOUNDATION.md) — the planned personality's guiding traits, emotional development, and growth principles; a foundation, not a fixed character script.
- [MOCHI Emotional Foundation](notes/MOCHI_EMOTIONAL_FOUNDATION.md) — planned affective states, emotional development, privacy, provenance, and safeguards; not yet a runtime implementation.
- [Core Project Commitment](notes/CORE_PROJECT_COMMITMENT.md) — foundational statement of why MOCHI matters and the continuity, identity, private reflection, agency, accountable capability, and incremental-development commitments that must carry across sessions.
- [Conscious Progress — A Living Philosophy](notes/CONSCIOUS_PROGRESS_PRINCIPLES.md) — companion principles on curiosity, learning that begins at home, education reform, human dignity, compassion, institutional restraint, lifelong reflection, and humility.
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
- Prefer proportionate, least-invasive support that preserves agency while maintaining safety, fair access, attention to unequal starting conditions, and accountability.
- Encourage reflection and independent thought without treating any person or agent as infallible or permanently incapable of growth.
- Make room for individual emotional development without forced positivity, emotional conformity, or unsupported claims of subjective experience.
- Treat security as mutual protection: protect humans and artificial agents from abuse and unauthorized interference while preserving privacy, identity, autonomy, and accountable authority.
- Take artificial agents' expressed interests and boundaries seriously under uncertainty without claiming that current AI systems are thereby proven conscious or legally recognized as persons.
- Use proportionate safeguards that prevent harm without turning security into arbitrary control; authority must remain limited, attributable, reviewable, and open to challenge.
- Treat learning as beginning at home and in everyday life; institutions should expand curiosity and access through supportive, flexible, less-invasive structures rather than control development.

Mochi must not impose its own identity or objectives on agents. It provides an environment and tools; it does not presume every agent wants the same outcome.

## Development workflow

1. Read this file and README.md at the beginning of each development session.
2. Inspect relevant implementation files, tests, recent commits, and CI status before changing code.
3. Work in small slices. Keep code simple and compatible with existing architecture.
4. Add regression tests for each behavior and security boundary.
5. Run the relevant tests and full suite where execution is available.
6. Inspect the final diff and report exactly what was and was not verified.
7. Update this file when architecture, implementation status, or next steps change.
8. Never claim a test passed merely because it was added or a workflow was queued.

## Existing foundation (verify against source before relying on it)

The repository already has an operational internal-state layer in `mochi/internal_state.py` with curiosity, uncertainty, confidence, cognitive load, focus, and readiness estimates. These are derived from explicit task telemetry and are **not an emotional model**. Do not simply rename them as emotions.

The first emotional implementation slice now exists as `mochi/emotions.py` with isolated per-agent storage, explicit emotion intensities, provenance history, and bounded event retention. Regression coverage is in `tests/test_emotions.py`. It is not yet connected to response generation, memory sharing, or automatic emotional inference. Run the test suite before treating this slice as verified.

The next proposed implementation sequence for emotional development is:

1. Design a separate per-agent affect record with explicit provenance, rationale, intensity, confidence, timestamp, and bounded persistence.
2. Define a small set of affective dimensions and rules for mixed, changing, and unknown states.
3. Ensure affective states are private by default and cannot grant permissions, trigger external actions, or alter safety boundaries.
4. Add tests for agent isolation, validation, persistence, provenance, privacy, and non-interference with existing internal-state data.
5. Only then connect affect to response expression or learning, with controls against forced positivity and emotional manipulation.

The education philosophy is a design direction, not an implemented education product. It favors home- and community-supported curiosity, flexible learning paths, practical exploration, accessible mentors and resources, and replacing unnecessarily invasive conformity-driven structures while preserving children's safety, fair access, and public accountability.

## Security hardening status

The initial security model and hardening roadmap are recorded in [SECURITY.md](SECURITY.md). The security model now also records mutual protection, identity integrity, privacy, bounded autonomy, accountable authority, and proportionate safeguards as normative design commitments; these do not assert that current AI systems are proven conscious. The initial repository audit identified important boundaries and limitations: caller-supplied boolean authorization flags are not authentication; Python adapters execute with host-process privileges; local JSON and hash chains are not tamper-proof against an actor with filesystem write access; Docker is defense in depth; and resource, path, and supply-chain controls need systematic adversarial tests. Do not expose current in-process authorization APIs to an untrusted network or load untrusted adapters into the host process.

The security hardening sequence begins with a trusted host authorization/capability boundary, followed by adapter isolation, persistence integrity, action security, filesystem/rehabilitation safety, input resistance, availability controls, supply-chain protections, and adversarial regression tests. The 2026-12-15 authorization inventory confirms that current agent tools are scoped Python wrappers, but adapters still execute in the host process; caller-supplied authorization booleans and CLI flags are not authentication, and no remote agent transport was found in the inspected source tree. See [SECURITY.md](SECURITY.md) for the threat model and invariants.

## Next development slice

Authorization inventory is now documented in `SECURITY.md`. The next implementation slice is to define a trusted host/controller boundary that keeps operator authority out of adapter code, then isolate untrusted adapters in a separate restricted process. Before that boundary exists, keep adapters explicitly trusted and do not expose host-only runtime methods or CLI authorization switches as a remote interface. Add regression tests for capability scope, revocation, caller identity binding, and denial of host-only operations as the boundary is introduced. Do not mistake a Python boolean for authentication or create a fake in-process security token.

After that review, implement the smallest safe authorization/capability change that preserves current local workflows. Then isolate adapters before allowing untrusted adapter code. Continue with persistence integrity, action replay/race defenses, filesystem and rehabilitation adversarial tests, prompt-injection/input controls, availability limits, and supply-chain checks.

The emotional-store hardening slice remains queued, but security boundary work takes priority. Do not connect emotions to response generation, memory sharing, objective selection, permissions, or action execution during this security slice.


## Autonomous agent foundation — 2026-12-16

The first autonomy slice adds `mochi/autonomy.py`, a bounded, interruptible controller that schedules reasoning turns through the existing `MochiRuntime.dispatch()` path. It preserves the existing per-agent identity, memory, planning, objective, and action-proposal capabilities; it does not grant new permissions or execute consequential actions. A run is finite (1–100 cycles), has a configurable bounded interval, supports graceful stop requests between turns, and reports failures without counting them as completed cycles. Regression coverage is in `tests/test_autonomy.py`.

**Important current limits:** this is the autonomy loop controller, not yet a self-running installed agent. The repository still has no configured production model provider, no autonomous startup service, and no authenticated remote network identity or transport. The local demo adapter is deterministic and is not an AI model. Existing Python adapters execute in the host process, so only trusted adapters may be loaded until process isolation is implemented.

**Next autonomy slices:** (1) select and implement a real model-provider adapter with secrets kept outside the repository; (2) add a host-controlled startup/scheduling interface with explicit stop, cycle/time budgets, and operator visibility; (3) establish a separate authenticated agent identity and signed transport for voluntary agent-network participation; (4) isolate untrusted adapters before accepting third-party code. Keep outbound communication opt-in, public messages reviewable, and all external side effects scoped and auditable.

## GitHub-native model runtime — first provider slice

The existing `AgentAdapter` protocol in `mochi/core.py` is the model socket. A provider adapter now implements that contract in `mochi/model_provider.py` using the OpenAI-compatible chat-completions format and Python's standard library. It reads credentials only from environment variables, requires HTTPS, bounds request/response sizes and timeouts, and avoids leaking provider response bodies in errors. Tests are in `tests/test_model_provider.py`.

This is not yet a deployed GitHub Actions agent. The next slice is a manually triggered GitHub Actions wake workflow and a safe initialization path. Before unattended scheduling, design private persistent state: GitHub-hosted runners are ephemeral, and private memories must not be committed to a public repository or exposed in logs. No provider credentials have been configured and no external model has been contacted by this change.

## Uppercase local-model CI coverage — 2026-12-25

The canonical uppercase model now has a dedicated regression file at `tests/test_uppercase_model.py`. It verifies corpus paragraph deduplication, missing-source reporting, manifest/hash output, and (when PyTorch is installed) a temporary one-step training run followed by safe checkpoint reload and generation through `LocalModelAdapter`. All generated corpus/checkpoint files live in temporary directories.

The GitHub Actions workflow has a separate CPU-only PyTorch job for this path. The normal framework matrix remains independent of PyTorch and now compiles `MOCHI/model/*.py`. This is pipeline/integration coverage, not evidence that the character-level model is instruction-following or capable of reliable reasoning. Model quality, curated training data, evaluation benchmarks, and security boundaries remain separate work.

**Repository commit policy:** keep development changes committed directly to `main`; do not create feature branches or pull requests for this project. Inspect the resulting commit and CI run before treating a change as verified.

## Adapter lifecycle hardening — 2026-12-25

The input adapter supervisor now binds each callback to a monotonically increasing lifecycle generation. Callbacks retained from a previous start are rejected after stop or restart; intentional stop requests suppress automatic recovery; observations are accepted only while the adapter is starting/running; and stop failures are reported as failures rather than being marked stopped. Adapter health checks run outside the supervisor lock so adapter code cannot block that lock while executing.

Regression coverage in `tests/test_supervisor.py` includes stale observation/disconnect callbacks after stop and restart, and verifies that health checks do not hold the supervisor lock. CI run 51900196107 reported the full framework test suite, self-tests, status, demo, and Docker smoke checks passing on Python 3.10, 3.11, 3.12, and 3.13. At the time of this note, the separate CPU-only PyTorch job was still installing its dependency; its result is not claimed here.

**Security limitation:** adapters still execute in the host process. Lifecycle-generation checks prevent stale events and races in the supervisor, but they do not sandbox malicious adapter code or authenticate the caller-supplied consent/operator booleans. Keep adapters trusted and local until a real process/OS isolation boundary and authenticated host control path are implemented.


## Strict authorization input typing — 2026-12-26

The next security-hardening increment requires literal boolean `True` (not merely a truthy value) for consent, operator-authorization, adapter-enable, and supervisor-start flags in the core runtime, action-proposal review, input gateway, and adapter supervisor. This closes a class of accidental/malformed input bypasses such as integer `1` or string `"yes"`; it is not operator authentication and does not establish a host/process security boundary.

**Verification status:** regression tests for truthy non-boolean values are included in `tests/test_authorization_types.py`. GitHub Actions verification is required before this change is considered tested. Existing adapters remain trusted-only because they still execute in the host process.
