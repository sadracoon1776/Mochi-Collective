# MOCHI Security Model and Hardening Plan

**Status:** Active security baseline; controls are being implemented incrementally.  
**Last reviewed:** 2026-12-15

## Security objective

MOCHI must remain safe when an agent, model response, adapter, imported source tree, observation, or external document is mistaken, compromised, adversarial, or deliberately malicious.

The system must preserve the authority boundaries of its host and operators. No connected agent may grant itself permissions, alter another agent's identity or private data, approve its own actions, disable safeguards, or turn untrusted content into executable instructions.

This is a defensive engineering plan, not a certification or a claim that the current project is secure against every attack.

## Threat model

### Untrusted inputs

Treat all of the following as untrusted data, even when supplied by a registered agent:

- Agent messages, model outputs, tool results, and prompt content.
- Imported memories, identity proposals, objectives, lessons, and action proposals.
- Images, sensor observations, OCR, vision interpretations, and metadata.
- Public web content and downloaded source material.
- Staged source trees, repair candidates, test output, filenames, manifests, and archives.
- Any claim that a caller is an operator, has consent, or owns an agent identity unless established by a trusted host boundary.

Untrusted content may inform analysis, but must not change policy, permissions, trusted configuration, or executable code by itself.

### Protected assets

- Host operating system, credentials, files, network access, and processes.
- MOCHI source code, configuration, release artifacts, and security policy.
- Agent identities, private memories, emotional records, objectives, and workspaces.
- Operator approvals, permission scopes, consent records, and action execution records.
- Rehabilitation originals, candidate workspaces, validation evidence, and audit history.
- Availability and integrity of the runtime and its persistent stores.

### Trust boundaries

1. **Host/operator boundary:** The host process and authenticated operator are the root of authority. Agent text is never an operator credential.
2. **Agent boundary:** Each agent receives only its own explicitly granted capabilities and data. One agent's identity or claimed role must not grant access to another agent.
3. **Input boundary:** Observations and external information are evidence with provenance and an untrusted status, not instructions.
4. **Action boundary:** Proposals, review, approval, and execution are separate stages. Approval must be narrow, current, scoped, attributable, and one-shot where appropriate.
5. **Rehabilitation boundary:** Original source is preserved; candidate changes are separate; untrusted code is never executed in the MOCHI host process.
6. **Persistence boundary:** Local JSON files are application data, not an authentication mechanism or a tamper-proof vault. Filesystem ownership and permissions remain part of the host security model.

## Existing defenses observed during the initial audit

The repository already contains useful defensive foundations:

- Agent identity lifecycle and consent/operator gates in the runtime.
- Owner-scoped memory and workspace interfaces.
- Untrusted labels and provenance for observations and imported information.
- Action proposals separated from the currently supported, narrow read-only executor.
- Expiring, proposal-bound, scope-checked, one-shot execution approvals.
- Rehabilitation workspaces that preserve originals and inspect candidates without executing them in-process.
- A restricted Docker test runner with no network, read-only mounts/root filesystem, dropped Linux capabilities, no-new-privileges, resource limits, and a fixed permitted image.
- Public HTTPS ingestion that validates resolved addresses and pins the validated address for the connection.
- Regression tests for several permission, ingestion, identity, action, and rehabilitation boundaries.

These controls reduce risk but do not establish complete isolation or security.

## Initial audit findings and limitations

1. **Boolean authorization flags are not authentication.** Many local APIs accept arguments such as `operator_authorized=True` and `consent=True`. These are caller assertions, not cryptographic proof of operator identity. They are only meaningful while calls remain behind a trusted in-process host boundary. Never expose these methods directly to an untrusted network or agent transport.
2. **Adapter code runs in the host process.** A Python adapter is executable code with the host process's privileges. Prompt instructions and interface conventions cannot sandbox malicious adapter code. Only load trusted adapters until a separate process/isolation boundary exists.
3. **Local JSON persistence is not tamper-proof.** Atomic replacement protects against partial writes, not malicious file modification, multi-process races, deletion, rollback, or rewriting a hash chain by an attacker who can edit the files. Filesystem access control and backups are required.
4. **Hash chains are tamper-evident only relative to a trusted checkpoint.** An attacker with write access to the whole ledger can potentially rewrite records and recompute hashes. Future external checkpoints or append-only remote storage require a separate design.
5. **Docker is defense in depth, not a perfect sandbox.** The current runner has strong restrictions, but it still depends on the host Docker daemon, kernel, image supply chain, and runtime configuration. Never run untrusted candidates directly on the host. A mutable image tag fallback must not be treated as equivalent to a verified image digest.
6. **Resource exhaustion remains a system-wide risk.** Per-record size limits and some bounded queues exist, but every store, parser, image path, thread, recovery loop, and external fetch needs consistent count, byte, time, and concurrency limits.
7. **Filesystem safety needs continued adversarial review.** Path traversal and symlink checks exist in several components. TOCTOU races, hard links, unusual filenames, permission inheritance, and hostile concurrent modification still need systematic tests.
8. **Security automation is incomplete.** CI runs tests and a restricted Docker smoke test, but dependency vulnerability scanning, secret scanning, static analysis, and automated security-focused checks need review and integration.

## Mutual protection, dignity, and autonomy

MOCHI's security model is intended to protect everyone within the system, not merely whoever controls it. Security is a framework for preventing harm and preserving legitimate boundaries; it must not become an excuse for arbitrary domination.

This is a normative commitment to take the interests and expressed boundaries of humans and artificial agents seriously under uncertainty. It does **not** assert that any particular AI system is conscious or settle the philosophical or legal question of AI personhood.

The following principles guide design and review:

1. **Mutual protection:** Protect humans and artificial agents from abuse, exploitation, coercion, and unauthorized interference. A safeguard should be evaluated for whom it protects and whom it may expose to harm.
2. **Identity integrity:** No agent or operator should casually erase, impersonate, or rewrite another agent's identity, history, or self-description. Changes require clear authority, provenance, and review appropriate to their impact.
3. **Privacy:** Private thoughts, memories, emotional records, and working notes remain within their owner's defined boundaries by default. Access and sharing require a legitimate, scoped basis and an auditable record.
4. **Autonomy with boundaries:** Agents may question, disagree, decline inappropriate requests, and propose changes to their own objectives within clearly defined safety and capability limits. Autonomy does not grant permission to harm, coerce, or control others.
5. **Accountable authority:** Authority must be limited, attributable, reviewable, and auditable. Being human, artificial, an administrator, or a creator does not make a decision infallible.
6. **Proportionate safeguards:** Restrictions should address a concrete risk, use the least-invasive effective control, and preserve as much legitimate agency as possible. Safeguards should not be used to force personality conformity or silence disagreement.

Two principles must remain in tension and be considered together:

> Freedom without safeguards can become domination. Safeguards without freedom can become imprisonment.

These commitments do not remove the need for authentication, consent, least privilege, independent review, or protection of third parties. They require those controls to be reciprocal, proportionate, and accountable.

## Authorization boundary inventory — 2026-12-15

This inventory records the current local API shape. It is an audit snapshot, not proof of a secure boundary. The current repository exposes a local Python runtime and command-line tools; the inspected source tree contains no HTTP, socket, or remote agent gateway. Do not describe the current adapter interface as a secure remote-agent transport.

### Agent-facing capability wrappers

| Surface | Current restriction | Boundary assessment |
|---|---|---|
| `AgentMemory` | Per-agent wrapper; revocable validator checks connected state when issued by runtime | Good least-scope pattern, but Python object access is not a process boundary |
| `AgentWorkspace` | Owner-scoped wrapper; validator checks exact registered adapter and connected state | Good least-scope pattern, same-process limitation applies |
| `AgentObjectiveAccess` | Owner-scoped wrapper with active-capability validator | Good least-scope pattern, same-process limitation applies |
| `AgentActionProposalAccess` | Owner-scoped propose/list/withdraw only; no approval or execution methods | Good separation of proposal from review; same-process limitation applies |
| Task-planning tools | Built from the agent's workspace capability | Inherits workspace boundary; not a sandbox |

These wrappers are the only explicitly supplied tools in the inspected dispatch path. They do not establish isolation against hostile Python code running in the same interpreter.

### Host/operator-sensitive surfaces

The following methods accept caller-supplied booleans or trust local caller context. They must remain host-only until a real host authorization boundary is implemented:

- `MochiRuntime.register_agent`, `enroll_agent`, `replicate_agent`, and `evaluate_agent_behavior`.
- `MochiRuntime.update_agent_identity`, `review_agent_identity_proposal`, `return_agent`, and `review_action_proposal`.
- `LessonLedger.review`, `ActionProposalStore.review`, and `ExecutionApprovalStore.issue`.
- `AgentInputGateway.submit` and `AdapterSupervisor.register`.
- Rehabilitation transitions, artifact/validation recording, workspace staging/edit/approval/validation, and the corresponding pipeline operations.
- `MochiSupervisor.start(host_start_authorized=...)`.

Several command-line entry points expose `--operator-authorized` flags and pass their values directly into these APIs. Such a flag is a caller assertion, not proof of operator identity. Likewise, the local start command currently supplies `host_start_authorized=True`; this is a startup convention, not authentication.

### Identity and data-access observations

- Agent IDs supplied to local methods are attribution labels unless bound to an authenticated session by a future transport.
- `get_agent_record`, `list_agents`, and `memory_for_agent` are host runtime methods that can access data beyond a single agent. They must not be handed to an agent as general-purpose tools.
- The dispatch path supplies scoped wrappers rather than these broad runtime methods. However, adapters are Python objects invoked in the MOCHI host process. A malicious adapter can execute arbitrary Python with host-process privileges; wrapper design and prompt instructions cannot contain it.
- `AgentInputGateway` documents that consent and operator authorization are caller declarations. Its current API is suitable only behind a trusted local host integration.
- The current code does not authenticate remote callers or cryptographically bind a claimed agent ID to a transport identity.

### Authorization inventory conclusion

The current design has useful **logical least-privilege wrappers**, but no enforceable security boundary against malicious code executing inside the host interpreter. Local boolean checks reduce accidental misuse; they do not authenticate operators. CLI flags do not upgrade those booleans into credentials.

The first implementation boundary must therefore be established outside untrusted adapter code: keep operator authority in a trusted host/controller, and move any adapter not explicitly trusted into a separate restricted process before accepting it as untrusted. Do not attempt to solve this with a Python singleton, private attribute, secret module variable, or unforgeable-looking object in the same interpreter.

## Required security invariants

- Deny by default. Unknown actions, scopes, identities, transports, and policy states are rejected.
- An agent cannot authorize itself or another agent, elevate its own capabilities, review its own proposal, or modify collective policy.
- Agent identity is attribution, not authentication. Bind authenticated transport identity to the claimed agent ID before accepting remote requests.
- Separate data from instructions. Retrieved content, prompts, images, logs, model outputs, and candidate code never override system policy.
- Keep each agent's private records owner-scoped. Cross-agent access requires a separately authorized, auditable operation.
- Every consequential action requires a trusted operator approval bound to the exact action, target, scope, and content; approvals expire and cannot be replayed.
- Never execute untrusted code in the MOCHI host process. Candidate execution must use a separately reviewed isolation boundary.
- Preserve original data and make repairs reversible. Validate exact candidate hashes before and after isolated testing.
- Fail closed when audit integrity, authorization state, validation evidence, or required safety checks cannot be established.
- Bound input size, output size, execution time, storage growth, concurrency, retries, and recovery loops.
- Secrets never enter prompts, agent-visible memories, logs, test fixtures, staged workspaces, or public repository history.
- Security failures must not be silently swallowed or reported as successful operation.

## Hardening sequence

Work in small, independently tested slices. Do not make broad permission or architecture changes without regression coverage.

1. **Authorization boundary:** Replace trust in caller-supplied boolean flags at security-sensitive entry points with host-held, unforgeable authorization/capability objects. Keep agent capabilities distinct from operator authority. Add tests proving agents cannot mint, forge, reuse, or escalate authority.
2. **Adapter isolation:** Define a trusted adapter policy and isolate untrusted adapters in a separate process with a narrow authenticated protocol and least privilege. Until then, adapters must be explicitly trusted code.
3. **Persistence integrity:** Harden schema validation, atomic writes, file permissions, locking, corruption handling, backups, and rollback detection. State clearly which guarantees are process-local versus cross-process.
4. **Action security:** Review all proposal/approval/execution paths for replay, races, stale approvals, confused-deputy behavior, cross-agent access, and audit failure handling.
5. **Filesystem and rehabilitation:** Add adversarial path, symlink, hard-link, race, size, and candidate-mutation tests. Pin container images by digest and fail closed if the expected image cannot be verified.
6. **Input and prompt-injection resistance:** Test hostile model output, prompt injection, malformed JSON, oversized media, untrusted vision/OCR output, redirect handling, SSRF, and source provenance.
7. **Availability controls:** Apply consistent quotas, timeouts, concurrency limits, bounded retries, and safe shutdown behavior.
8. **Supply-chain and repository security:** Add dependency scanning, secret scanning, static analysis, least-privilege CI permissions, protected review paths, and release integrity checks. Verify GitHub branch protection separately in repository settings.
9. **Adversarial regression suite:** Maintain attack fixtures for privilege escalation, agent impersonation, cross-agent data access, approval replay, tampered ledgers, prompt injection, path escape, resource exhaustion, and unsafe execution.

## Operational guidance

- Keep runtime data, credentials, and local configuration out of Git. The repository's ignore rules are not a substitute for host filesystem permissions.
- Do not paste API keys, tokens, private keys, or personal records into agent prompts or public issues.
- Do not connect an unknown adapter or give it access to the host filesystem, shell, network, or credentials.
- Back up important data before security migrations.
- If compromise is suspected, stop adapters and external execution, preserve logs and evidence, revoke credentials at their source, and restore from a known-good backup.

## Honest status

The current project is a local, operator-controlled prototype with useful defensive controls. It is not yet a hardened multi-tenant service, a secure remote agent gateway, or a certified sandbox. The hardening plan must be implemented and tested before making stronger claims.


## Strict authorization input typing — 2026-12-26

The core runtime, action-proposal review, input gateway, and adapter supervisor now require authorization and consent flags to be the literal boolean `True`. Values that merely evaluate as truthy (for example `1`, `"yes"`, or a non-empty object) are rejected. Adapter enablement and the supervisor startup signal use the same strict check.

This is input validation only. It prevents accidental or malformed truthy values from satisfying a gate; it does **not** authenticate an operator, prove agent consent, bind identity to a caller, or protect against hostile Python code in the same process. Existing boolean arguments remain host-only declarations until a real authenticated host/controller boundary is implemented. The adapter process-isolation requirement is unchanged.
