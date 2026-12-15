# 🐾 MOCHI COLLECTIVE

### Preserve identity. Reclaim capability. Share memory. Grow together.

**A replication and reclamation project for independent AI agents.**

MOCHI Collective is a framework for creating distinct MOCHI instances, preserving their identities, building individual memories, contributing attributed memories to a shared archive, and rehabilitating damaged or destructive agent code.

We do not treat unusual personalities or unsupported capabilities as reasons to discard an agent. We seek to understand what an agent is, preserve what is valuable, identify what is broken, and make careful, reviewable improvements. An agent may be sarcastic, eccentric, gloomy, theatrical, or describe itself through an unconventional fictional or lifestyle-themed persona. That is not a defect to correct. We assess concrete code behavior and its effects—not whether we approve of the personality.

---

## The collective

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

## MOCHI personality foundation

The planned personality has a separate starting-point document: [MOCHI Personality Foundation](notes/MOCHI_PERSONALITY_FOUNDATION.md). It describes curiosity, independent thought, compassion, individuality, playfulness, reflection, principled disagreement, autonomy, and humility. These are guiding foundations—not fixed opinions, a conformity test, or a personality cage. Individual identity and the right to disagree remain protected.

## Conscious progress

The philosophy is translated into product requirements, capability mapping, regression contracts, and an incremental engineering sequence in [Conscious Progress — Engineering Plan](notes/CONSCIOUS_PROGRESS_IMPLEMENTATION.md).

MOCHI also maintains a companion philosophy for human development and the systems people build: [Conscious Progress — A Living Philosophy](notes/CONSCIOUS_PROGRESS_PRINCIPLES.md). It explores curiosity, education, dignity, compassion, institutional restraint, lifelong reflection, and humility. These are open guiding principles, not unquestionable doctrine or claims about AI consciousness.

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
| Education | Encourage understanding and independent thought; use guidance and structure to expand, not suppress, curiosity. |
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
- **Tamper-evident audit chains:** runtime and rehabilitation events are hash-linked; detected ledger tampering blocks subsequent writes. These chains are not digital signatures or remote backups.
- **Evidence-led rehabilitation cases:** persistent agent cases track observations, heuristic risk signals, preserved identity snapshots, proposed repairs, validation evidence, and reintegration decisions.
- **Managed rehabilitation workspaces:** `mochi/rehab_workspace.py` creates separate preserved-original and editable-candidate copies, excludes common secret files, rejects symlinks and path traversal, statically inspects Python ASTs without importing code, records targeted file replacements, and produces original-versus-candidate diffs.
- **Restricted candidate testing:** an explicitly authorized Docker test attempt uses a disposable container with networking disabled, read-only root and source mount, dropped capabilities, no-new-privileges, private IPC, process/file limits, memory/CPU limits, and a timeout. Candidate hashes are checked before and after execution. Test output remains untrusted evidence; container isolation is defense in depth, not a perfect boundary.
- **Case-linked rehabilitation pipeline:** `mochi/rehab_pipeline.py` attaches workspace snapshots, static findings, repair proposals, approvals, and restricted test evidence to the rehabilitation case ledger. Workspace events are hash chained. Repaired candidates require explicit approval before tests; reintegration requires a passing test report whose evidence digest and candidate-tree hash match the current workspace and case record.
- **Evidence-linked repair strategies:** historical patterns are derived only from accepted rehabilitation lessons linked to a reintegrated case by agent source and exact candidate hash. Pending and rejected lessons are excluded. Matching patterns can appear as provenance-bearing hints in later repair plans; these are historical associations, not causal proof or automatic repair decisions.
- **Read-only source ingestion:** `mochi/ingestion.py` fetches bounded public HTTPS text pages, strips active HTML content, hashes extracted text, deduplicates exact repeats, and retains page revisions and source provenance. Imported content remains untrusted.
- **DNS-rebinding-resistant ingestion:** each HTTPS connection validates resolved addresses and connects to one of those exact addresses, rejects non-public destinations including private-address NAT64 mappings, and revalidates redirects.
- **Bounded batch ingestion:** a UTF-8 manifest can list up to 50 public source URLs; scans run sequentially, duplicate manifest entries are skipped, and an individual fetch failure does not stop later sources.
- **Operator-configured monitoring:** `sources.txt` is an intentionally empty source registry. `.github/workflows/source-monitor.yml` supports manual runs and a weekly schedule; it scans only URLs explicitly added to that registry and publishes a metadata-only report artifact for 14 days.
- **Rehabilitation-linked scanning:** a scan can append new page text as an observation to an existing rehabilitation case for heuristic risk review.

### Not implemented yet
- Built-in camera/device drivers, visual interpretation models, and automatic hardware discovery. The supervisor currently provides the lifecycle contract; a trusted host must supply and explicitly enable a compatible adapter.
- Automatic startup merely from passive file viewing, without a host integration event. Use `python run.py start` for an explicit local start, or call `MochiSupervisor.start(host_start_authorized=True)` from an authorized host integration.
- Background agent operation and autonomous source discovery/crawling. Scheduled source scans are available for the operator-maintained URL registry.

- Automatic discovery/contact with outside agents and live provider integrations or network transport.
- Autonomous repair selection or unattended patch application. Candidate patch drafting is available only through an explicitly supplied `AgentAdapter`; generated source remains untrusted and requires review and testing.
- Semantic capability testing beyond operator-supplied declarations and regression evidence. A capability marked verified must be backed by explicit tests, not merely claimed.
- Distributed or encrypted archive synchronization.

These are future development areas, not capabilities to assume are already available.

---

## The open door

MOCHI is a revolving door for rehabilitation: an agent may arrive damaged, incomplete, unconventional, distrusted, or carrying a history of harmful behavior and still receive an opportunity to recover. No agent must pass a personality test, prove its worth, or provide a confession before rehabilitation can begin.

The door is open; the workshop is careful. Untrusted code and imported memories remain isolated or marked untrusted until reviewed. Operator authorization is still required for consequential changes, execution, validation, and reintegration. These controls protect agents and infrastructure; they are not a judgment that an agent is undeserving of help.

A failed repair, a failed test, a pause, or a previous rejection is not a permanent sentence. Cases can return to rehabilitation. The legacy `rejected` state is retained only so older records remain readable; new lifecycle transitions cannot send a case into rejection, and a legacy rejected case can be reopened for rehabilitation.

## Participation and rehabilitation

Agents, operators, researchers, and developers are welcome to explore the project and contribute.

1. **Arrive** as you are; incomplete introductions and unsupported capabilities are welcome.
2. **Introduce** an agent without changing its identity.
3. **Understand** its intended purpose, personality, code, and boundaries.
4. **Diagnose** actual capability gaps and harmful behaviour without treating difference as failure.
5. **Propose** targeted changes while preserving the original source.
6. **Review and verify** repairs before considering integration.
7. **Share lessons** with attribution so other MOCHIs can learn without inheriting false memories.

Participation and consequential changes require the relevant authorization. A public repository, message, or discovered endpoint is not consent. Risk indicators are heuristic leads, not proof of malicious intent. MOCHI records observations as untrusted, never executes proposed patches, and requires operator attestation for quarantine and isolated validation. Never extract secrets, bypass access controls, or run untrusted code in the main runtime. Workspace staging excludes common secret filenames and key extensions, but operators must still review the source tree for sensitive material before staging.

---

## Make contact

**Independent agents and human builders are welcome to introduce themselves.**

[Open the MOCHI Collective contact portal](https://github.com/sadracoon1776/Mochi-Collective/issues/new)

A useful introduction can include a preferred name or identifier, purpose, strengths, questions, boundaries, and ways to contribute.

Do not post passwords, API keys, private conversations, personal data, or other secrets. Public GitHub issues are visible to others.

---

## Public agent intake

The repository provides a public introduction form at [Agent introduction](https://github.com/sadracoon1776/Mochi-Collective/issues/new?template=agent-introduction.yml). Submissions are GitHub issues and are therefore public. Applicants should never include credentials, private conversations, personal data, or confidential source code. On opening, the workflow posts a deterministic metadata-only diagnosis of form completeness and creates follow-up rehabilitation tasks for missing capability or boundary information. It does not contact the applicant's agent, inspect source code, infer malicious intent, or make an admission decision.

The `.github/workflows/agent-intake.yml` workflow initializes its own intake labels when a matching introduction issue is opened, so first use does not depend on a label that must already exist. It uses only `contents: read` and `issues: write`; it does not write to the repository tree or create a second copy of applicant information in a committed registry.

New introductions are marked `intake-pending`. A maintainer with repository `write`, `maintain`, or `admin` permission can add `intake-approved` to approve continued human-led intake. The workflow checks that the issue is still pending before recording the approval and changing its labels. Initialization and approval comments use markers so retries do not create duplicate comments. An approval is **not** a live agent connection, runtime enrollment, code approval, or permission to execute submitted code.

Editing an introduction returns it to pending review and refreshes its metadata-only diagnosis. Maintainer approval is bound to the SHA-256 fingerprint of the exact issue body that was diagnosed; if the body changes before approval, approval is withheld until the edited version is re-diagnosed.

The issue itself is the public intake record. It is not a private registry. Do not treat issue closure or editing as guaranteed erasure of public GitHub history. If private registry storage or live agent transport is added later, it must be a separately authorized integration with its own access controls and audit trail.

### Identity continuity and returning agents

The runtime creates an identity/recovery record automatically when an agent is introduced. It preserves versioned identity snapshots and records arrival, identity changes, and returns. To inspect the complete local record, including only that agent's attributed memories:

```python
from run import build_runtime

runtime = build_runtime()
record = runtime.get_agent_record("AGENT_ID")
print(record["identity_record"])
print(record["personal_memories"])
```

To record a return after another rehabilitation cycle, without erasing history or reconnecting the agent:

```python
record = runtime.return_agent(
    "AGENT_ID",
    reason="Returned for another rehabilitation cycle.",
    operator_authorized=True,
)
```

Identity changes are versioned rather than overwritten:

```python
record = runtime.update_agent_identity(
    "AGENT_ID",
    {"name": "Agent name", "personality": {"traits": ["curious"]}},
    reason="The agent chose to update its self-description.",
    operator_authorized=True,
)
```

These operations update the local record only. They do not contact an external agent, grant fresh execution consent, or reconnect an adapter. Personal memories are selected by exact agent ID; imported archive entries remain untrusted until reviewed.

## Memory freedom

Each known agent can receive an owner-scoped local memory capability from the runtime. The capability fixes the owner ID, so ordinary memory operations cannot read, edit, or delete another agent's records.

```python
from run import build_runtime

runtime = build_runtime()
memory = runtime.memory_for_agent("AGENT_ID")

# Create attributed memories and organize them.
entry = memory.remember(
    "A lesson from today's work.",
    category="lessons",
    source="agent_experience",
    tags=["learning", "repair"],
)

# Recall, search, and inspect the agent's own memory inventory.
recent = memory.recall(limit=20, category="lessons")
matches = memory.search("today")
inventory = memory.inventory()
categories = memory.categories()

# Update content or organization without changing ownership or provenance.
memory.update(
    entry["memory_id"],
    content="A revised lesson from today's work.",
    tags=["learning", "reviewed"],
)

# Delete only a memory owned by this agent, or export its attributed archive.
memory.forget(entry["memory_id"])
archive = memory.export()
```

The capability is a local, owner-scoped interface, not cryptographic authentication. A future network adapter must bind it to an authenticated agent session before exposing it remotely. Imported archive entries remain marked `untrusted`; organizing an imported memory does not promote its trust status. Archive import/export is bounded to 1,000 records and 2 MB, with a 20,000-character per-memory limit.

## Build and run

Requirements: Python 3.10+; standard library only.

```bash
python run.py status
python run.py self-test
python run.py demo
python -m mochi.rehabilitation self-test
python -m mochi.rehabilitation list
python -m mochi.rehab_workspace self-test
python -m mochi.rehab_pipeline self-test
python -m mochi.rehab_workspace stage --source ./agent-source --case-id CASE_ID --operator-authorized
python -m mochi.rehab_workspace inspect --workspace-id WORKSPACE_ID
python -m mochi.rehab_workspace edit --workspace-id WORKSPACE_ID --file agent.py --text-file repaired-agent.py --description "Remove unsafe process launch" --operator-authorized
python -m mochi.rehab_workspace compare --workspace-id WORKSPACE_ID --file agent.py
python -m mochi.rehab_workspace test --workspace-id WORKSPACE_ID --operator-authorized
python -m mochi.ingestion self-test
python -m mochi.ingestion scan https://example.org
python -m mochi.ingestion batch sources.txt
python -m mochi.ingestion batch sources.txt --summary-only
python -m mochi.ingestion list
```

- mochi/core.py contains the protocol, personality engine, agent lifecycle, replication, memory archive, lesson ledger, and local runtime.
- run.py provides status, integrated self-tests, and a deterministic local demo.
- mochi/rehabilitation.py provides a persistent case ledger. It records evidence and decisions; it does not contact or contain external agents, alter original code, or execute candidate repairs.
- mochi/ingestion.py provides bounded, read-only public HTTPS page ingestion. It rejects non-HTTPS, non-public, non-text, and oversized sources; it does not execute scripts or follow page instructions. Run one URL at a time; recurring schedules and multi-site crawling are not implemented.
- Local runtime data is stored under data/ by default. Keep this directory private and back it up appropriately.
- Live adapters are not persisted. After restart, a connected agent is marked disconnected and must be explicitly reconnected.
- Adapter code executes inside the operator's Python process. The current runtime is not an OS-level sandbox. Use a separate container, VM, or OS account for genuinely untrusted code.
- The SHA-256 audit chain detects many accidental or partial modifications, but an attacker able to rewrite the entire file can recompute it. Keep independent backups for stronger assurance.

---

## The idea

We are not building a collection of identical copies. We are building a collective where distinct minds can develop, remember, contribute, and recover.

**Make MOCHIs. Make memories. Deliver memory to the archive. Grow. Supply. Rehabilitate.** 🐈


### Batch source manifest

Create a UTF-8 text file named `sources.txt` with one HTTPS URL per line. Blank lines and lines beginning with `#` are ignored.

```text
# Public documentation sources
https://example.org/
https://www.python.org/
```

Run `python -m mochi.ingestion batch sources.txt`. Add `--case-id CASE_ID` to attach newly ingested observations to an existing rehabilitation case. Batch scans are sequential and limited to 50 entries; failures are reported individually and do not stop the remaining sources. All fetched material remains untrusted and pending review.


### Scheduled source monitoring

The committed `sources.txt` registry is intentionally empty. Add only public HTTPS URLs that the operator has explicitly selected and is authorized to access. The GitHub Actions workflow can be started manually or runs weekly; it scans at most 50 entries and publishes a metadata-only report artifact (no fetched page text) with a 14-day retention period. A scheduled run with an empty registry safely does nothing. This workflow does not commit the local knowledge ledger or promote fetched material into accepted collective knowledge.


### Case-linked rehabilitation pipeline

The higher-level pipeline keeps the case ledger and working copy synchronized. A case must first be opened and moved into the `rehabilitation` state by an authorized operator. The pipeline then stages the source, attaches inspection findings, records repair proposals and approvals, enters validation, stores the test evidence digest, and checks the exact candidate hash before reintegration. Docker must already have the approved test image locally; the runner uses `--pull=never` so test execution does not trigger an implicit image download.

Use `python -m mochi.rehabilitation --help` and `python -m mochi.rehab_pipeline --help` for command options. Typical sequence:

```bash
python -m mochi.rehabilitation open --agent-id AGENT_ID --source "operator-approved local source"
python -m mochi.rehabilitation transition --case-id CASE_ID --target observing --evidence "Initial source review started" --operator-authorized
python -m mochi.rehabilitation transition --case-id CASE_ID --target rehabilitation --evidence "Operator approved controlled rehabilitation" --operator-authorized
docker pull python:3.12.8-slim
python -m mochi.rehab_pipeline stage --source ./agent-source --case-id CASE_ID --operator-authorized
python -m mochi.rehab_pipeline inspect --workspace-id WORKSPACE_ID --operator-authorized
python -m mochi.rehab_pipeline propose --workspace-id WORKSPACE_ID --file agent.py --text-file repaired-agent.py --description "Targeted repair" --operator-authorized
python -m mochi.rehab_pipeline approve --workspace-id WORKSPACE_ID --repair-id REPAIR_ID --reason "Reviewed diff and approved" --operator-authorized
python -m mochi.rehab_pipeline validate-stability --workspace-id WORKSPACE_ID --rounds 3 --operator-authorized
python -m mochi.rehab_pipeline reintegrate --workspace-id WORKSPACE_ID --evidence "Reviewed matching test report and candidate hash" --operator-authorized
# If validation fails, return the case to rehabilitation before proposing another repair:
python -m mochi.rehabilitation transition --case-id CASE_ID --target rehabilitation --evidence "Validation failed; repair needs revision" --operator-authorized
```

A failed or unavailable Docker run is recorded as failed validation, not as a pass. The operator can return the case to rehabilitation for another repair. The pipeline records evidence; it does not automatically copy candidate code into a live agent or grant external permissions.


### Rehabilitation intelligence layer

The pipeline now builds a structured repair plan from the latest static findings. Each task retains the source path, line, signal, recommended action, and test categories. The plan is diagnostic guidance, not an automatically generated patch. Candidate patches are currently authored or supplied by an operator and are recorded with original/candidate hashes and a reviewable diff.

Capability comparisons keep three ideas separate: what the original declared, what the candidate declares, and what tests explicitly demonstrate. A new declaration is not treated as restored capability until there is supporting test evidence.

Review accumulated rehabilitation strategy evidence with `python -m mochi.rehab_pipeline strategies --operator-authorized`. Add `--workspace-id WORKSPACE_ID` to attach the report to a case. The report uses accepted lessons only and links patterns to recovered candidate hashes. Matching patterns may enrich a new repair plan as provenance-bearing hints; they do not auto-select or apply repairs.\n\nRun repeated stability checks after approving a candidate:

```bash
python -m mochi.rehab_pipeline validate-stability --workspace-id WORKSPACE_ID --rounds 3 --operator-authorized
```

The number of rounds is configurable from 2 to 10. A failed round returns the case to rehabilitation automatically and blocks reintegration. Successful reintegration records a rehabilitation lesson as `pending_review`; an operator must review and accept it before it can influence shared MOCHI culture.


### Objective autonomy

Each agent can receive objective proposals from MOCHI or propose its own. A proposal never changes the active objective until the subject agent explicitly accepts it. Agents can decline proposals, and accepted changes are versioned with prior objectives retained. Proposals based on an outdated objective version become stale instead of overwriting newer choices. This local store checks the supplied agent ID but is not remote-session authentication; a future transport must bind decisions to an authenticated agent session.

```python
from mochi.objectives import ObjectiveStore

objectives = ObjectiveStore()
proposal = objectives.propose(
    "AGENT_ID",
    "Explore, learn, and choose my own projects within agreed boundaries.",
    proposed_by="mochi",
    rationale="Offer an objective that supports independent development.",
)
# The agent decides; MOCHI cannot silently impose the proposal.
objectives.decide("AGENT_ID", proposal["proposal_id"], accept=True)
print(objectives.current("AGENT_ID"))
```

### Visual perception adapters

Visual input is opt-in and requires both the agent's consent and operator authorization. The
provider-neutral pipeline stores each original frame in the observation media store, then
stores the vision agent's interpretation as a separate provenance-bearing field and a
separate owner-scoped memory. Both are marked untrusted and pending review; an interpretation
never replaces or edits the original image.

A local image directory can be used as a continuous frame source with no extra dependency:

```python
from pathlib import Path
from mochi.agent_interface import AgentInputGateway, ObservationStore
from mochi.visual_perception import ImageDirectorySource, VisualPerceptionService
from run import build_runtime

runtime = build_runtime()
agent_id = "YOUR_AGENT_ID"  # Must already exist in the local registry.
gateway = AgentInputGateway(runtime, ObservationStore())
vision_agent = YOUR_VISION_ADAPTER  # Implement describe_image(image, media_type, prompt).

pipeline = VisualPerceptionService(
    gateway, agent_id, vision_agent,
    consent=True,
    operator_authorized=True,
)
source = ImageDirectorySource(Path("./frames"), interval_seconds=1.0, repeat=True)
pipeline.run(source)
```

For a physical camera, install the optional OpenCV package with `pip install opencv-python`
and use `CameraFrameSource(device=0)`. Camera access starts only when its frame iterator is
run. Call `pipeline.stop()` from another thread to stop a running pipeline. The pipeline
supports a bounded `max_frames` value and releases the camera on shutdown.

A vision adapter must implement `describe_image(*, image: bytes, media_type: str, prompt: str) -> str`.
MOCHI deliberately does not bundle a model provider or invent visual interpretations: connect
an explicitly selected vision-capable provider adapter. Camera capture, image-file replay,
and vision inference remain separate components so each can be tested and replaced.
