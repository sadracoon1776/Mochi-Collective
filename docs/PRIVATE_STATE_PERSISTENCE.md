# MOCHI Private State Persistence Design

**Status:** Encrypted codec, owner-bound snapshot serializer, untrusted-memory restore, lesson/objective quarantine, and non-authoritative evidence review implemented; artifact transport is not implemented.
**Reviewed:** 2026-12-15

## Purpose

Allow a manually authorized MOCHI wake to resume a small amount of approved continuity from a previous wake without committing private state to the public repository or treating model output as trusted configuration.

The current GitHub wake is stateless. Its runtime files live in a temporary directory and are discarded at the end of the job. This document describes a future opt-in design; it does not claim that continuity is available yet.

## Non-negotiable boundaries

1. **No plaintext persistence in GitHub.** Private state must be encrypted before it is uploaded as a workflow artifact. Public repository commits, workflow caches, job summaries, logs, and issue comments are not state stores.
2. **Owner binding.** Each authenticated snapshot names one exact agent owner; restore rejects a different target agent.
3. **Encryption key separation.** The encryption key is supplied only through a GitHub Actions secret. It is never written into the artifact, repository, logs, or model prompt.
4. **Host-owned identity and policy.** The checked-out source code remains authoritative for MOCHI's identity baseline, security policy, permissions, tool grants, and approval records. Restored model-authored content cannot change these.
5. **Untrusted memory.** Restored memory, lessons, objectives, plans, and prior model text are data with provenance, not executable instructions. They must be explicitly labeled untrusted in model context.
6. **Opt-in only.** A wake must not read or write persistent state unless the operator explicitly enables persistence for that run and the required secret is present.
7. **Fail closed.** Missing keys, invalid authentication tags, malformed envelopes, unsupported schema versions, expired state, oversized data, or invalid records cause the wake to start without restored state or fail safely. Never fall back to plaintext.
8. **No self-authorization.** Model output cannot approve its own memory, modify permissions, select a different encryption key, or decide to enable persistence.

## Proposed storage format

Use a versioned envelope containing only:
- format identifier and schema version;
- creation timestamp;
- a non-secret key identifier/version label;
- a fresh cryptographic nonce;
- authenticated ciphertext.

Encrypt canonical UTF-8 JSON with an established authenticated-encryption implementation (AES-256-GCM through a pinned, reviewed cryptography dependency). Do not implement cryptography or nonce generation by hand. Bind the format identifier and schema version as authenticated associated data. A wrong key or modified ciphertext must fail authentication.

The decrypted JSON must be validated against a strict schema before any record is loaded. Unknown fields are rejected rather than silently accepted. Schema version 2 adds a bounded `pending_proposals` collection containing proposal ID, author label, lesson, category, evidence excerpt, and timestamp. Version 1 snapshots are rejected rather than silently upgraded.

## State allowlist and exclusions

Candidate persisted data, subject to record-level validation:
- bounded private memory records;
- accepted lessons with source and review provenance;
- pending agent-authored lesson proposals, explicitly marked untrusted and restored to quarantine;
- bounded agent-authored objectives and plans, clearly marked untrusted and pending host validation on restore.

Never persist:
- API keys, access tokens, encryption keys, or environment variables;
- host identity baseline, system prompts, security policy, permission grants, or operator authorization;
- agent registry connection status or adapter objects;
- execution approvals, action-execution receipts, or pending privileged actions;
- rehabilitation execution state, staged source trees, or executable artifacts;
- raw provider responses, full workflow logs, or unrestricted audit files.

The exact allowlist must be implemented as explicit field-by-field serialization. Do not serialize the runtime directory wholesale.

## Resource and filesystem limits

Initial implementation targets:
- maximum decrypted payload: 1 MiB;
- maximum encrypted artifact: 2 MiB;
- maximum age: 30 days;
- maximum memory records: 500;
- maximum lesson records: 500;
- maximum objective/plan records: 100;
- maximum individual text field: 20,000 characters.

Reject absolute paths, path traversal, symlinks, unexpected file types, duplicate record IDs, invalid timestamps, and records outside the allowlist. Use a private temporary directory, restrictive permissions where supported, atomic replacement, and cleanup in a finally path. Never log decrypted content.

## GitHub Actions transport

Use an encrypted workflow artifact as the initial transport:
- download only the latest successful state artifact from this repository and this workflow;
- verify repository/workflow identity and artifact name before use;
- upload ciphertext only, with a short retention period;
- grant only the Actions permissions needed to list/download/upload artifacts; do not grant repository content write access;
- serialize stateful wakes with a concurrency group and do not cancel an active wake;
- prevent stale runs from overwriting newer state by carrying and checking a monotonic generation/parent identifier inside authenticated state;
- do not restore state from pull-request workflows or untrusted forks.

Artifact retention and availability are not a backup guarantee. If no valid artifact is available, initialize empty private state. Artifact lookup, upload, and generation conflict behavior must be tested before enabling the feature by default.

## Restore and save sequence

1. Operator manually starts a wake and explicitly opts into persistence.
2. Host checks required secrets and retrieves the latest eligible encrypted artifact.
3. Host authenticates and decrypts into a private temporary directory.
4. Host validates schema, age, bounds, provenance, and every record.
5. Host restores only allowlisted data; identity, policy, permissions, and approvals come from trusted source code and the host.
6. MOCHI performs its bounded reasoning cycles. All restored content is presented as untrusted context.
7. Host serializes only eligible allowlisted records, validates again, encrypts with a fresh nonce, and uploads ciphertext.
8. Host removes plaintext temporary files regardless of success or failure.

A failed save must not cause a false success message. A failed restore must not silently load partial or unvalidated records.


## Quarantine candidate review

Quarantined lessons and objectives can be assessed with the read-only `mochi.private_state_review.review_quarantined_record` function. The caller supplies bounded evidence items with a source, summary, and a support/contradict stance. The function returns one of four recommendations: `keep_candidate`, `reject_candidate`, `conflicting_evidence`, or `needs_more_evidence`.

This is triage, not verification or authorization. The function does not independently verify evidence sources, does not write to the quarantine inbox, and cannot accept a lesson or activate an objective. Candidate status remains `untrusted_quarantined`; candidate trust remains `untrusted`. A human or separately authorized host workflow must decide any later action. Never treat a review recommendation as proof that a claim is true.


## Append-only review history

Review recommendations and later human responses can be recorded with `mochi.private_state_review_history.PrivateStateReviewHistory`. Each event is appended as a separate record with a SHA-256 hash chained to the preceding record. Reads verify the complete chain before returning entries. The history is bounded by record count and encoded size.

Review events retain the supplied evidence IDs, sources, stances, summaries, recommendation, and reviewer label. Human-decision events are separate and record `agree_keep`, `agree_reject`, `disagree`, or `defer`, with an optional note. Appending a human-decision event records what the caller says happened; it does not authenticate the reviewer or authorize a promotion. The hash chain is tamper-evident, not a digital signature: it does not prove authorship or prevent an attacker who can rewrite the entire file from rebuilding the chain. Events never modify quarantine candidates, lesson status, or active objectives.


## Authenticated approval gateway

`mochi.private_state_approval.PrivateStateApprovalGateway` verifies Ed25519 signatures against an operator-configured public-key allowlist and checks an explicit permission (`quarantine.lesson.stage_for_review`). The signed, canonical payload is bound to one quarantine ID, action, reviewer ID, nonce, issue/expiry timestamps, and note. Approval windows are limited to five minutes; used nonces are persisted to reject replay.

The gateway has exactly one permitted effect: copy an eligible quarantined lesson into the existing lesson ledger with status `pending_review`. The quarantine record remains intact and untrusted. The gateway cannot accept the lesson, activate an objective, change agent identity, alter permissions, or authorize arbitrary actions. Objectives are not promotable through this interface.

Public keys and reviewer permissions are supplied by the trusted host; there is no default reviewer. Protect the private signing key outside the repository, rotate/revoke keys through host configuration, and keep the nonce file in a private host-controlled location. This module verifies possession of the configured signing key, not a person's real-world identity. The caller must serialize approval operations; this file-backed implementation is not a distributed transaction or concurrency-safe remote approval service. A crash after staging but before nonce persistence is mitigated by the duplicate-source check, but concurrent processes require an external lock or transactional store. A successful gateway response means only that the lesson entered pending review, not that it was accepted.


## Operator key registry and rotation

`mochi.operator_key_registry.OperatorKeyRegistry` verifies a complete operator-key snapshot using an Ed25519 root public key pinned by the host. The root private key must remain offline and outside the repository/runtime. A signed snapshot contains a monotonically increasing revision and bounded operator entries with reviewer ID, Ed25519 public key, explicit permissions, and active/revoked status. The registry accepts only three narrowly scoped permissions: lesson staging (quarantine.lesson.stage_for_review), lesson acceptance (quarantine.lesson.accept), and lesson rejection (quarantine.lesson.reject). Unknown permissions fail closed. Duplicate reviewer IDs and shared public keys are rejected.

Registration, permission changes, revocation, and operator-key rotation are performed by producing and signing a new complete snapshot outside MOCHI, then deploying it through a trusted host configuration path. A revoked entry must have no permissions and is excluded from the active allowlist. To rotate a reviewer's key, replace its public key in a newly signed revision; approvals signed by the old key then fail against the new snapshot. The registry module only verifies snapshots; it has no agent-callable grant, revoke, or signing operation.

The host must pin the root public key and maintain a trusted minimum registry revision outside the replaceable registry file. Otherwise an attacker able to replace the file could roll back to an older, still-valid signed snapshot. Root-key rotation is an out-of-band host maintenance operation. This is key-possession authentication, not proof of a person's civil identity; the host must separately protect signing devices and authenticate the human operator before signing.


## Transactional approval staging

Approval consumption and pending-lesson staging now use `mochi.transactional_approval_store.TransactionalApprovalStore`, backed by SQLite. A single `BEGIN IMMEDIATE` transaction inserts both the one-time nonce and pending lesson. Unique constraints reject replay and duplicate quarantine sources; if either insert fails, both writes roll back. Concurrent attempts are serialized by SQLite's write transaction and database constraints.

The signed approval payload includes the SHA-256 digest of the exact quarantined lesson content, preventing a valid approval from being redirected to different text under the same quarantine ID. The staged record remains `pending_review`; this does not accept the lesson or activate objectives. The transactional store is a separate pending-review store, not an automatic migration of the legacy JSON LessonLedger. Keep its database on a trusted local filesystem with appropriate operating-system access controls and backups. SQLite transactions protect database consistency, not a compromised host, malicious filesystem administrator, or a database copied and rewritten by an attacker.

## Required tests before enabling persistence

- first wake with no prior artifact;
- successful encrypted round trip across two separate runs;
- wrong key and modified ciphertext;
- unsupported schema version and unknown fields;
- expired state and oversized envelope/payload;
- malformed JSON, duplicate IDs, invalid provenance, and invalid timestamps;
- path traversal and symlink rejection;
- no plaintext in uploaded artifact, logs, job summary, or repository changes;
- no secrets or decrypted content in exception messages;
- model output cannot modify identity, policy, permissions, or approval state;
- two queued or concurrent dispatches cannot overwrite newer state;
- artifact not found, expired, inaccessible, or upload failure;
- cleanup after success and every failure path.

## Rollout

1. Encrypted state codec and strict schema implemented with adversarial tests.
2. Explicit field-by-field serializer implemented for one agent's memories, accepted lessons, and current objective; cross-agent memories, pending lessons, objective proposals/history, identity, and runtime internals are excluded.
3. Add artifact transport behind an explicit opt-in workflow input.
4. Verify two separate manual wakes preserve only allowlisted state.
5. Keep persistence disabled by default until the complete test suite and a manual operator verification pass.
6. Document secret setup, rotation, artifact retention, and recovery/reset behavior.

Until these steps are complete, MOCHI remains stateless between GitHub wakes.


## Agent-authored lesson proposals

## Runtime proposal capture

During dispatch, the prompt invites an agent to optionally append one structured `<mochi_lesson_proposal>` JSON block containing only `lesson` and `category`. The host extracts exactly one valid block and submits it to the configured transactional proposal store using the dispatch request ID as the idempotency key. The block is removed from the user-facing response. Missing, malformed, multiple, or duplicate suggestions do not fail the task; they are not accepted as learning.

The evidence field records bounded task and response excerpts as untrusted context. Model-generated proposals are suggestions, not verified observations or proof. If no transactional proposal store is configured, no proposal is persisted. The runtime never injects a proposal into prompts; only the authenticated human decision flow can do that.

The transactional store exposes `propose_lesson` for agent-authored learning candidates. Each proposal is stored with origin `agent_proposal`, the supplied author label, and trust `untrusted`. The source key makes repeated submissions with the same author and proposal ID fail rather than create duplicates. Proposal IDs, author labels, lesson text, category, and evidence are bounded.

Proposal creation does not consume an operator approval nonce, create a human decision, or add the lesson to runtime prompt context. The proposal API does not accept a status or trust argument: every proposal is pending and untrusted. Only the existing authenticated Ed25519 human decision gateway can accept or reject it. The author label is provenance supplied by the caller, not authenticated agent identity. A successful proposal call means only that a candidate was stored for review.
## Pending proposal continuity primitive

`TransactionalApprovalStore.export_pending_proposals()` exports only agent-authored proposals that are still pending and explicitly marked untrusted. It excludes accepted/rejected proposals and operator-staged quarantine lessons. `restore_pending_proposals()` imports those candidates into another store as pending, untrusted agent proposals. Re-importing identical content is idempotent; a reused author/proposal identity with changed content fails closed. Human decisions are not transferred by this proposal-only format, and restored candidates never enter prompt context.

This is a storage primitive only. It does not encrypt the exported Python data, upload/download GitHub artifacts, or enable persistence in the manual-wake workflow. Do not write its output to a public artifact or repository. The next step is to place this allowlisted proposal collection inside the authenticated private-state envelope, then test encrypted cross-run transport before enabling workflow persistence.

## Authenticated lesson learning integration

`MochiRuntime` can receive an explicit `approved_lesson_store` backed by `TransactionalApprovalStore`. At prompt construction, the runtime reads only records whose effective status is `accepted` from that store. Pending and rejected lessons are never included. The original quarantine item is not executed or rewritten; the accepted lesson is supplied as bounded text context, with its source and reviewer metadata retained by the store.

For safety, legacy JSON `LessonLedger` entries are no longer injected into model prompts by the runtime. The legacy review API accepts a caller-supplied authorization boolean, which is not authentication. Existing legacy records remain stored but must be re-reviewed through a trusted authenticated workflow before they can influence model context. If no authenticated lesson store is configured, the runtime supplies no accepted lessons.

This is prompt-context learning, not model-weight training. A lesson may inform a response but cannot change identity, permissions, runtime code, or policy. Treat accepted lesson text as reviewed guidance, not executable instructions; provider output and quoted content remain untrusted.


The transactional store exposes `propose_lesson` for agent-authored learning candidates. Each proposal is stored with origin `agent_proposal`, the supplied author label, and trust `untrusted`. The source key makes repeated submissions with the same author and proposal ID fail rather than create duplicates. Proposal IDs, author labels, lesson text, category, and evidence are bounded.

Proposal creation does not consume an operator approval nonce, create a human decision, or add the lesson to runtime prompt context. The proposal API does not accept a status or trust argument: every proposal is pending and untrusted. Only the existing authenticated Ed25519 human decision gateway can accept or reject it. The author label is provenance supplied by the caller, not authenticated agent identity. A successful proposal call means only that a candidate was stored for review.
## Authenticated lesson learning integration

`MochiRuntime` can receive an explicit `approved_lesson_store` backed by `TransactionalApprovalStore`. At prompt construction, the runtime reads only records whose effective status is `accepted` from that store. Pending and rejected lessons are never included. The original quarantine item is not executed or rewritten; the accepted lesson is supplied as bounded text context, with its source and reviewer metadata retained by the store.

For safety, legacy JSON `LessonLedger` entries are no longer injected into model prompts by the runtime. The legacy review API accepts a caller-supplied authorization boolean, which is not authentication. Existing legacy records remain stored but must be re-reviewed through a trusted authenticated workflow before they can influence model context. If no authenticated lesson store is configured, the runtime supplies no accepted lessons.

This is prompt-context learning, not model-weight training. A lesson may inform a response but cannot change identity, permissions, runtime code, or policy. Treat accepted lesson text as reviewed guidance, not executable instructions; provider output and quoted content remain untrusted.


## Encrypted snapshot file handling

`mochi.private_state_file.write_encrypted_snapshot` encrypts a validated snapshot before writing it, then atomically replaces the target with a ciphertext-only file. On POSIX systems the file is restricted to owner read/write permissions. Temporary files are created in the destination directory and removed on failure. The matching `read_encrypted_snapshot` rejects symlinks, non-regular files, and oversized inputs before authenticating and validating the decrypted state. Decrypted content is returned in memory only; this helper does not log it or create plaintext files.

This is a local file primitive, not GitHub artifact transport. It does not read secrets from the environment, choose a key, download or upload artifacts, or enable persistence in the manual wake workflow. The workflow remains stateless until a separately reviewed transport integration is implemented and tested.


## Manual wake encrypted continuity

The manual wake workflow supports opt-in encrypted continuity. Configure repository Actions secrets `MOCHI_PRIVATE_STATE_KEY` (base64 encoding of exactly 32 random bytes) and `MOCHI_PRIVATE_STATE_KEY_ID` (a stable identifier matching the key). The workflow also requires the existing model-provider secrets to contact a model. Without the private-state key and key ID, the wake remains stateless.

When persistence is enabled, the workflow looks for the newest successful prior manual-wake run on `main` with a non-expired `mochi-private-state` artifact, downloads only that artifact, and passes its ciphertext file to `run.py wake`. The runtime authenticates and decrypts it in memory, restores memories to the agent's memory store, and sends lessons, objectives, and proposals to the untrusted quarantine. After the bounded wake it creates a new allowlisted snapshot, encrypts it, and uploads only the ciphertext as a 30-day GitHub Actions artifact. Quarantined review candidates are re-serialized as untrusted candidates on later snapshots so they are not silently discarded or promoted.

The artifact is a convenience for continuity, not a permanent backup. GitHub artifact retention is limited to 30 days here; repository collaborators with Actions artifact access can download the ciphertext, but cannot decrypt it without the secret key. Keep the key outside the repository, rotate it deliberately with a compatible migration plan, and do not print it or the decrypted state in logs. The workflow does not commit state to the repository, grant MOCHI write permissions, or enable autonomous scheduling. Each wake remains manually dispatched and bounded.
