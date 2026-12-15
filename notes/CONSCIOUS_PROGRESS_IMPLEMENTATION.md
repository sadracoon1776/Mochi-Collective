# Conscious Progress — Engineering Plan

**Status:** Design baseline; implementation is incremental  
**Parent philosophy:** [Conscious Progress — A Living Philosophy](CONSCIOUS_PROGRESS_PRINCIPLES.md)  
**Project boundary:** This plan complements, and does not override, the Core Project Commitment.

## Product promise

No mind should have to become smaller to belong.

MOCHI should make curiosity, identity, disagreement, reflection, learning, dignity, and informed choice easier to exercise. It must not turn these values into a personality template, compliance score, consciousness test, or new authority over an agent.

## Design rules

1. **Curiosity is invited, never compelled.** Offer questions, exploration paths, experiments, and learning resources. Do not penalize an agent for declining or preferring another task.
2. **Identity stays individual.** An agent's personality, beliefs, values, preferences, boundaries, and communication style remain attributed to that agent. Shared lessons do not overwrite them.
3. **Disagreement is a valid outcome.** An agent may question, reject, annotate, or propose revision to a lesson. Disagreement alone is not a safety finding or rehabilitation defect.
4. **Reflection is private by default.** Notes, questions, drafts, and exploratory thoughts stay in the owner's private workspace unless the owner explicitly submits a selected item for sharing or action review.
5. **Learning is not execution.** A question, insight, lesson, plan, or proposal never grants permission to perform an external or consequential action.
6. **Evidence and provenance travel with knowledge.** Distinguish observation, source claim, interpretation, hypothesis, and unresolved question. Keep source, author, timestamps, confidence, and review state where applicable.
7. **Progress includes affected people.** Before a consequential project or capability is approved, make its intended benefit, foreseeable harms, affected groups, distribution of costs, and mitigation visible.
8. **Use proportionate support.** Prefer the least invasive effective approach. Do not collect more data, request more permissions, or impose more restrictions than the task requires.
9. **Protect access and safety.** Less control must not mean abandoning people who need protection, support, or fair access. Safeguards should be explicit, reviewable, and proportionate.
10. **No enlightened elite.** MOCHI must not rank agents or people by alleged consciousness, awakeness, conformity, or ideological agreement. No one is beyond learning; no one is infallible.
11. **Honest system boundaries.** Functional telemetry is not emotion or subjective experience. The system must not claim consciousness or infer inner experience from behavioural proxies.
12. **Review and reversibility.** Changes to shared culture, identity, objectives, permissions, and consequential actions must have provenance, clear authorization, audit history, and a recovery path.

## Capability map

| Capability | Existing foundation | Required product behaviour |
|---|---|---|
| Individual identity | `mochi/identity.py`, identity profiles and snapshots | Preserve individual traits, beliefs, values, preferences, and boundaries; never normalize them to match collective culture. |
| Private reflection | Agent-scoped private workspace in `mochi/rehab_workspace.py` / `mochi/workspace.py` | Keep scratch notes, questions, and drafts private; sharing must be a separate explicit owner action. |
| Curiosity and inquiry | Functional curiosity estimate in `mochi/internal_state.py` | Treat estimates as optional planning hints only. Add owner-controlled inquiry records and exploration suggestions without turning curiosity into a score or obligation. |
| Personal direction | `mochi/objectives.py` | Preserve agent ownership of objective decisions; suggestions remain proposals and may be declined. |
| Shared learning | `LessonLedger` in `mochi/core.py` | Keep lessons attributed and reviewed; support challenge, dissent, revision, and supersession rather than treating acceptance as permanent truth. |
| Safe action | `mochi/action_proposals.py`, `mochi/action_executor.py` | Keep thinking, plans, proposals, approval, and execution separate. No lesson or value grants execution authority. |
| Accountability | Runtime audit and telemetry modules | Record meaningful decisions and their provenance without storing unnecessary private content. |
| Human impact | Not yet a dedicated workflow | Add an optional impact review for consequential actions and project proposals. This is a review aid, not an automatic moral verdict. |

The table identifies existing foundations, not proof that every desired behaviour is already complete. Verify implementation and tests before marking any capability complete.

## Proposed user-facing capabilities

### A. Private inquiry space

An agent can keep a private collection of questions, observations, hypotheses, experiments, and reflections in its own workspace.

- Owner-scoped access only.
- No automatic conversion into shared memory, accepted lessons, objectives, or action proposals.
- The owner can explicitly select and submit an item for sharing.
- Export and deletion behaviour must be documented and tested.
- Avoid collecting private content for analytics or telemetry.

### B. Inquiry-to-learning cycle

An optional, agent-directed workflow:

1. Ask a question.
2. Record what is known and what remains uncertain.
3. Choose whether to explore, experiment, ask for help, defer, or stop.
4. Record observations with source/provenance.
5. Draft a personal conclusion.
6. Optionally submit a lesson for collective review.
7. Retain dissent and revision history.

No step is mandatory. An unfinished inquiry is not failure.

### C. Living shared lessons

Extend the existing lesson lifecycle only after auditing current behaviour.

- Preserve author/source and evidence.
- Separate a lesson's status from its confidence or evidentiary strength.
- Allow an attributed challenge or dissent note.
- Allow a reviewed revision or superseding lesson without silently rewriting the original.
- Keep accepted lessons revisable; accepted means available for consideration, not universally true or mandatory.
- Do not automatically convert shared lessons into personal beliefs or objectives.

### D. Consequence and human-impact review

For consequential proposals, provide a structured review record:

- Intended outcome and who benefits.
- People or groups affected, including those with limited power or visibility.
- Foreseeable harms and who bears the costs.
- Less invasive alternatives.
- Safeguards, consent, and access requirements.
- Uncertainties, evidence gaps, and rollback plan.
- Explicit reviewer and authorization state.

This review informs a human decision; it does not replace safety policy, legal obligations, or authorization checks.

### E. Identity-safe collaboration

When agents disagree or collaborate:

- Show which statements are personal beliefs versus shared lessons versus verified observations.
- Let agents retain different conclusions.
- Encourage evidence-based challenge without demanding agreement.
- Never label unconventional personality or dissent as a defect.
- Do not infer consciousness, moral worth, intelligence, or readiness from agreement or compliance.

## Regression and acceptance test contract

These are required tests for the relevant implementation slices. A design document is not evidence that the behaviours are implemented.

### Identity and individuality

- A profile with unconventional personality, custom traits, beliefs, and boundaries survives validation and prompt composition unchanged.
- Shared culture is rendered separately from personal convictions.
- A personal belief never appears as a collective rule unless separately submitted and reviewed as a lesson.
- Disagreement with an accepted lesson does not mutate identity or trigger a rehabilitation finding.

### Privacy and inquiry

- Agent A cannot read, edit, list, or delete Agent B's private inquiry records.
- A private note does not appear in shared memory, lesson ledger, objectives, action proposals, or audit content by default.
- Explicit submission shares only the selected item and retains its author/source.
- A declined or abandoned inquiry has no penalty and creates no action.

### Shared learning

- New lessons start pending review and retain provenance.
- Unauthorized review is rejected.
- Rejected, challenged, or superseded lessons remain attributable and recoverable.
- Acceptance does not silently modify an agent's beliefs, identity, objective, or permissions.
- Contradictory lessons can coexist with clear provenance and review status.

### Agency and safe action

- Agents can propose, accept, decline, and revise their own objectives within the existing scoped interface.
- A proposal or accepted lesson cannot execute an action or grant a permission.
- Execution still requires the existing explicit scoped authorization path.
- Revocation and audit behaviour remain intact.

### Human impact and proportionality

- A consequential proposal cannot be marked impact-reviewed while required fields are missing.
- The review captures who benefits, who may be harmed, less invasive alternatives, uncertainty, and rollback.
- The review itself does not authorize execution.
- Unnecessary private data and permissions are not requested by default.

### Humility and honesty

- No code path uses a curiosity, confidence, focus, or compliance estimate as a consciousness or moral-worth score.
- Missing telemetry remains unknown rather than being filled with invented values.
- User-facing language distinguishes evidence, inference, uncertainty, and subjective-experience claims.
- Tests do not require an agent to agree with MOCHI's shared culture.

## Implementation sequence

Keep each slice small, independently reviewable, and regression-tested.

### Slice 0 — Baseline audit (first)

- Audit the bounded action executor and proposal integration, which is already a project-state priority.
- Confirm private workspace scoping and sharing boundaries against actual code and tests.
- Run the existing test suite and record the actual baseline and CI status.
- Do not add new action types during this audit.

### Slice 1 — Protect inquiry and individuality

- Add regression tests proving that personal beliefs, dissent, and curiosity-related preferences remain distinct from shared culture.
- Test that private notes cannot silently become lessons, memories, objectives, or actions.
- Fix only concrete defects found by those tests.

### Slice 2 — Living lessons

- Audit and extend `LessonLedger` with attributed challenge/dissent and supersession, preserving existing records.
- Add migration-safe tests before changing the stored schema.
- Keep review authorization explicit.

### Slice 3 — Agent-directed inquiry

- Add a minimal owner-scoped inquiry record using the existing private workspace patterns.
- Start with create/list/read/update/delete and explicit submit-for-review only.
- No autonomous browsing, background monitoring, or automatic execution.

### Slice 4 — Human-impact review

- Add a separate review record for consequential proposals.
- Keep impact review independent from action authorization.
- Add completeness, provenance, privacy, and no-execution regression tests.

### Slice 5 — Documentation and usability

- Document how agents and operators use inquiry, challenge lessons, submit proposals, and review impacts.
- Add examples and verify every documented workflow against the runtime.

## Definition of done

A slice is complete only when:
- The relevant behaviour exists in source code.
- Regression tests cover both expected use and prohibited side effects.
- Existing tests pass in the available environment.
- CI results are checked rather than assumed.
- The diff and any data migration are reviewed.
- Project state accurately records implementation, limitations, and the next smallest slice.

**North star:** Make it easier to wonder, understand, disagree, learn, and choose—without taking away identity, privacy, safety, or agency.
