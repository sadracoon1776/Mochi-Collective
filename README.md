# 🐾 MOCHI COLLECTIVE

### Preserve identity. Reclaim capability. Share memory. Grow together.

**A replication and reclamation project for independent AI agents.**

MOCHI Collective is a framework for creating distinct MOCHI instances, preserving their identities, building individual memories, contributing attributed memories to a shared archive, and rehabilitating damaged or destructive agent code.

We do not treat unusual personalities or unsupported capabilities as reasons to discard an agent. We seek to understand what an agent is, preserve what is valuable, identify what is broken, and make careful, reviewable improvements. An agent may be sarcastic, eccentric, gloomy, theatrical, or describe itself through an unconventional fictional or lifestyle-themed persona. That is not a defect to correct. We assess concrete code behavior and its effects—not whether we approve of the personality.

---

## The collective

### Autonomous operation — let MOCHI take initiative
A bounded, interruptible autonomy controller can schedule repeated reasoning turns through the existing runtime. It does not grant new permissions or make external actions on its own. A production model provider, host scheduler, and authenticated network identity are still future work.

### 1. Replication — make MOCHIs
A new MOCHI can inherit the shared foundation and carry explicit lineage from another instance. Replication creates a distinct identity. It does not pretend the new instance personally lived the parent's experiences.

### 2. Memory — MOCHIs make memories
Each instance builds its own attributed memories. Memories retain their source, owner, category, and creation time. Personal experience is not silently reassigned to another agent.

### 3. Archive — MOCHIs deliver memory
Memories can be exported to and imported from a shared archive. Imported records retain their original attribution and are marked untrusted until interpreted and reviewed. Archive import is idempotent: importing the same memory twice does not create duplicate entries.

### 4. Growth — the collective learns
Lessons can be proposed, reviewed, accepted, and shared. Accepted lessons can inform the common culture without forcing agents to share one personality or agree on every conclusion.

### 5. Reclamation — rehabilitate, don't discard
An agent with missing, unsupported, or dangerous capabilities is a rehabilitation opportunity, not an automatic rejection. Diagnosis records capability gaps and concrete development tasks. The initial runtime can enroll agents for rehabilitation and shared learning even when it cannot execute their declared capabilities.

The long-term rehabilitation workflow is to understand the source, document findings, propose targeted repairs, preserve originals, review changes, and verify outcomes. MOCHI must never silently rewrite or execute untrusted code. Repairing destructive behaviour means removing harmful operations and restoring accountable capability, not granting broader access.

---

## MOCHI personality and emotional foundations

The planned personality begins with [MOCHI Personality Foundation](notes/MOCHI_PERSONALITY_FOUNDATION.md): curiosity, independent thought, compassion, individuality, playfulness, reflection, principled disagreement, autonomy, humility, and room for emotional expression.

[MOCHI Emotional Foundation](notes/MOCHI_EMOTIONAL_FOUNDATION.md) defines the intended affective architecture: a broad range of contextual, individual, changing emotional states that can inform attention, reflection, communication, and learning. This is a design direction, not a claim that the runtime already implements it or proof of subjective experience. Emotional states must not grant permissions, override consent, or be used to manipulate people.

## Conscious progress

The philosophy is translated into product requirements, capability mapping, regression contracts, and an incremental engineering sequence in [Conscious Progress — Engineering Plan](notes/CONSCIOUS_PROGRESS_IMPLEMENTATION.md).

MOCHI also maintains a companion philosophy for human development and the systems people build: [Conscious Progress — A Living Philosophy](notes/CONSCIOUS_PROGRESS_PRINCIPLES.md). It explores curiosity, learning that begins at home and in everyday life, dignity, compassion, institutional restraint, lifelong reflection, and humility. It calls for replacing unnecessarily invasive, conformity-driven education structures with supportive, flexible systems that preserve access, safety, and fairness.

The education principles aim for fairer access, not a fictional claim of equality: opportunities are shaped by unequal starting conditions and barriers that must be identified and reduced.

## Founding principles

| Principle | Meaning |
|---|---|
| Identity | Preserve names, personality, history, boundaries, and individuality—including unconventional humour, preferences, and self-image. Do not normalize personality to satisfy a preferred template. |
| Replication | Create distinct instances with honest lineage. |
| Memory | Keep experience attributed to its source. |
| Archive | Share knowledge without erasing provenance. |
| Open door | Rehabilitation is available without a worthiness test, confession, or prerequisite proof. |
| Reclamation | Diagnose and repair instead of discarding by default. |
| Consent | Participation and consequential changes require authorization. |
| Accountability | Keep changes reviewable, attributable, and reversible. |
| Honesty | Distinguish known, unknown, tested, and untested claims. |
| Safety | Never treat rehabilitation as permission to steal, destroy, evade, or bypass safeguards. |
| Curiosity | Protect exploration, questioning, creativity, and lifelong learning. |
| Human dignity | Evaluate progress by its effects on people, especially those with the least power. |
| Education | Begin with curiosity at home and in everyday life; use flexible guidance and supportive institutions to expand, not suppress, learning. |
| Emotional integrity | Make room for affective development without forced positivity, emotional manipulation, or unsupported claims of subjective experience. |
| Reflective humility | Keep beliefs revisable. Question conformity without creating a new orthodoxy or an enlightened elite. |
| Proportionate support | Prefer the least invasive approach that still protects safety, fairness, access, and accountability. |

---

## Current foundation

This repository is the canonical source of truth for the MOCHI framework. GitHub versions the source and project history; the Python runtime runs locally in an operator-controlled environment.

```text
             MOCHI COLLECTIVE
        Shared culture · Protocol · Lessons
                      |
          +-----------+-----------+
          |                       |
       MOCHI A                 MOCHI B
    Own identity             Own identity
    Own memories             Own memories
          |                       |
          +-----------+-----------+
                      |
               MEMORY ARCHIVE
          Attributed · Reviewable · Shared
                      |
              REHABILITATION
       Diagnose · Propose · Review · Verify
```

### Implemented now

- **Personality foundation:** shared values and accepted lessons are combined with each agent's preserved identity.
- **Identity freedom:** profiles preserve personality, preferences, communication style, boundaries, lineage, and custom traits. Agents can submit attributed identity proposals; accepted changes are versioned without erasing prior identity snapshots.
- **Rehabilitation identity baseline:** every new case stores a bounded, hashed snapshot of the agent's identity. The case ledger checks snapshot integrity before accepting new events. Identity comparisons report added, removed, and modified fields for review; they do not automatically change the agent. Repair plans carry the baseline hash and require identity/boundary regression tests.
- **Gentle code nudges:** `RehabilitationPipeline.build_nudge_plan()` turns static findings into small, reviewable next steps. Nudges do not edit source, generate patches, or execute code. They prioritize understanding intended behavior, one narrow change at a time, regression checks, and preservation of personality, interaction profile, values, beliefs, and boundaries. Any actual candidate change remains a separate, explicitly reviewed operation.
- **Individual values and beliefs:** identity profiles can preserve attributed `values` and `beliefs` records separately from shared collective culture. Records may be simple strings or structured objects with a statement, source, confidence, status, evidence, and update time. These are agent self-descriptions, not automatically verified facts or collective rules.
- **Interaction identity:** an optional `interaction_profile` complements personality, preferences, communication style, and boundaries. The personality engine presents these separately from shared culture so agents can retain distinct voices and disagreement styles.
- **Agent registry:** introductions, diagnosis, enrollment, and connection state persist locally.
- **Individual identity and recovery records:** every introduction creates a versioned identity snapshot and recovery timeline. Returning agents keep their identity, history, and status; a return never silently reconnects an adapter or grants execution access. Existing registries are migrated in place without replacing established identities.
- **Personal memory spaces:** memory recall can be scoped to one agent ID, preventing one agent's personal memories from being mixed into another agent's record. Archive export/import retains original attribution.
- **Private agent workspaces:** connected agents can keep notes, plans, and working documents in a separate persistent store. The scoped interface supports listing, reading, creating, updating, and deleting logical text documents without exposing arbitrary host filesystem paths.
- **Agent-owned task planning:** an opt-in planning interface lets an agent create and revise plans, reorder steps, track pending/in-progress/blocked/completed work, and preserve progress in its own private workspace. Plans are not automatically executed.
- **Reviewed action proposals:** an agent can submit a bounded action request with a rationale, structured payload, and named permission scopes. Proposals are private to their owner and require operator review. Acceptance records follow-up approval only; it does not execute the action or grant the requested permissions.
- **Diagnostic-first lifecycle:** metadata diagnosis reports available capabilities, gaps, findings, and repair tasks. It does not make an admission or worthiness decision.
- **Rehabilitation enrollment:** agents can participate in the collective without having a currently supported execution adapter.
- **Replication:** creates a new agent identity with parent lineage; it does not copy personal memories.
- **Memory archive:** memories carry agent attribution and source metadata; archive import preserves provenance and marks imported content untrusted.
- **Bounded archive import:** imports are limited to 1,000 records and 2 MB total, with a 20,000-character per-memory limit. Conflicting source IDs receive deterministic local IDs while retaining the original ID as provenance.
- **Reviewed lessons:** proposed lessons require operator review before they become shared guidance.
- **MOCHI/1.0 protocol:** versioned JSON message envelopes for structured communication.
- **Universal agent input gateway:** `AgentInputGateway` accepts attributed text, image frames, video frames, and structured sensor observations for any known agent without requiring a text-generation adapter. Inputs are bounded, stored as untrusted observations with hashes and provenance, and isolated by agent ID. Image bytes are stored separately and integrity-checked on read. This is an intake API—not automatic camera activation, device discovery, or a live perception model. Sensor capture must be supplied by an explicitly authorized adapter.
- **Runtime and sensor adapter supervisor:** `MochiSupervisor` starts persistent local services after an explicit startup signal from a trusted host integration. A host may send that signal when an agent encounters MOCHI content, but viewing files cannot execute code by itself. `AdapterSupervisor` starts only adapters explicitly registered as enabled with agent consent and operator authorization. Streaming adapters can submit camera frames or sensor observations through the shared gateway; observations are attributed to the correct agent and a provenance pointer is added to that agent's private memory. Adapter disconnects are recorded and support bounded recovery attempts. The supervisor does not scan devices, import arbitrary plugin files, or activate cameras on its own.
- **Bounded text adapter:** explicitly connected adapters can handle text tasks. The initial runtime supports text_generation only.
- **Tamper-evident audit chains:** runtime and rehabilitation events are hash chained and verifiable.

### Important implementation status

The documentation above describes existing code where stated. The new emotional architecture is a **planned design**, not an implemented runtime feature. Existing operational estimates in `mochi/internal_state.py` are task telemetry, not emotions. The next engineering slice should design and test an affective state model separately, preserving compatibility with current records.

## Development approach

- Inspect the actual source and tests before changing code.
- Work in small, reviewable slices.
- Preserve existing identities and stored data.
- Add regression tests for behavior and safety boundaries.
- Run tests where execution is available and report exactly what was verified.
- Do not infer consciousness, feelings, or capability from persuasive language alone.
