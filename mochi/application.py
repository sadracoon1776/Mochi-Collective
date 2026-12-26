"""Single application facade joining MOCHI's runtime subsystems.

Conversation continuity is intentionally in-memory only. Durable memories remain
explicitly saved in the existing owner-scoped MemoryStore.
"""
from __future__ import annotations

import re
from pathlib import Path
from collections import Counter
from typing import Any
from uuid import uuid4

from .core import MochiRuntime
from .emotions import EmotionStore
from .evidence_review import EvidenceReviewQueue
from .ingestion import KnowledgeLedger
from .learning_proposals import LearningProposalStore
from .learning_advisor import LearningAdvisor
from .knowledge_reconciliation import KnowledgeReconciliation
from .knowledge_confidence import KnowledgeConfidence
from .supervisor import MochiSupervisor

MAX_SESSIONS = 200
MAX_HISTORY_MESSAGES = 20
MAX_CONTEXT_CHARS = 8_000
MAX_SESSION_ID_CHARS = 80


class MochiApplication:
    """Own model lifecycle, conversation context, memory retrieval and status."""

    def __init__(
        self,
        runtime: MochiRuntime,
        *,
        emotions: EmotionStore | None = None,
    ) -> None:
        self.runtime = runtime
        emotion_path = Path(runtime.memory.path).parent / "emotions.json"
        self.emotions = emotions or EmotionStore(emotion_path)
        data_dir = Path(runtime.memory.path).parent
        self.knowledge_ledger = KnowledgeLedger(data_dir / "knowledge.json")
        self.evidence_reviews = EvidenceReviewQueue(
            self.knowledge_ledger, data_dir / "evidence_reviews.json"
        )
        self.learning_proposals = LearningProposalStore(
            self.knowledge_ledger, self.evidence_reviews,
            data_dir / "learning_proposals.json",
        )
        self.learning_advisor = LearningAdvisor(self.knowledge_ledger, self.evidence_reviews)
        self.knowledge_reconciliation = KnowledgeReconciliation(
            self.learning_proposals, data_dir / "curated_knowledge.json"
        )
        self.knowledge_confidence = KnowledgeConfidence(
            self.knowledge_reconciliation, self.knowledge_ledger, self.evidence_reviews
        )
        self.supervisor = MochiSupervisor(runtime)
        self._sessions: dict[str, dict[str, Any]] = {}
        self._adapters: dict[str, Any] = {}

    def connect_agent(
        self,
        *,
        agent_id: str,
        identity: dict[str, Any],
        adapter: Any,
        consent: bool,
        operator_authorized: bool,
        declared_capabilities: list[str] | None = None,
    ) -> dict[str, Any]:
        """Connect one model through MOCHI's explicit introduction lifecycle."""
        self.runtime.introduce_agent(
            agent_id=agent_id,
            identity=identity,
            declared_capabilities=declared_capabilities or ["text_generation"],
            introduction_source="mochi_application_host",
        )
        self.runtime.evaluate_agent(agent_id)
        connected = self.runtime.register_agent(
            agent_id=agent_id,
            identity=identity,
            adapter=adapter,
            consent=consent,
            operator_authorized=operator_authorized,
        )
        self._adapters[agent_id] = adapter
        return connected

    def start_host(self, *, host_start_authorized: bool) -> dict[str, Any]:
        """Start explicitly registered input services after host authorization."""
        return self.supervisor.start(host_start_authorized=host_start_authorized)

    def submit_observation(
        self, agent_id: str, *, modality: str, content: str | dict[str, Any] | bytes,
        source: str, consent: bool, operator_authorized: bool,
        media_type: str | None = None,
    ) -> dict[str, Any]:
        """Pass a consented host observation through the shared input gateway."""
        if not self.supervisor.started:
            raise RuntimeError("Start the authorized MOCHI host before submitting observations.")
        return self.supervisor.gateway.submit(
            agent_id, modality=modality, content=content, source=source,
            consent=consent, operator_authorized=operator_authorized,
            media_type=media_type,
        )

    def list_observations(self, agent_id: str) -> list[dict[str, Any]]:
        return self.supervisor.gateway.list_for_agent(agent_id)

    def list_evidence_reviews(self, *, status: str | None = None) -> list[dict[str, Any]]:
        """List external knowledge observations and their operator-review status."""
        return self.evidence_reviews.list_queue(status=status)

    def review_evidence(
        self, observation_id: str, decision: str, *, reason: str,
        operator_authorized: bool,
    ) -> dict[str, Any]:
        """Record an explicit review decision without changing source trust."""
        return self.evidence_reviews.review(
            observation_id, decision, reason=reason,
            operator_authorized=operator_authorized,
        )

    def suggest_learning_candidates(
        self, question: str, *, existing_knowledge: list[str] | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Suggest reviewed source excerpts; never create proposals or mutate memory."""
        return self.learning_advisor.suggest(
            question, existing_knowledge=existing_knowledge, limit=limit,
        )

    def admit_learning_proposal(
        self, proposal_id: str, *, operator_authorized: bool,
    ) -> dict[str, Any]:
        """Admit an approved proposal as curated reference data, never model memory."""
        return self.knowledge_reconciliation.admit_approved_proposal(
            proposal_id, operator_authorized=operator_authorized,
        )

    def list_curated_knowledge(self) -> list[dict[str, Any]]:
        return self.knowledge_reconciliation.list_claims()

    def reconcile_knowledge(self) -> dict[str, Any]:
        """Report possible claim conflicts without resolving them automatically."""
        return self.knowledge_reconciliation.reconcile()

    def assess_knowledge_confidence(self, claim_id: str) -> dict[str, Any]:
        """Explain the current evidence coverage for one curated claim."""
        return self.knowledge_confidence.assess(claim_id)

    def assess_all_knowledge_confidence(self) -> list[dict[str, Any]]:
        """Assess all curated claims without changing their stored status."""
        return self.knowledge_confidence.assess_all()

    def assess_knowledge_lifecycle(self) -> list[dict[str, Any]]:
        """Find curated claims that need source rechecking or lifecycle review."""
        return self.knowledge_reconciliation.assess_lifecycle(self.knowledge_ledger)

    def list_knowledge_lifecycle_history(self, claim_id: str | None = None) -> list[dict[str, Any]]:
        """Return the append-only operator decision history for curated claims."""
        return self.knowledge_reconciliation.list_lifecycle_history(claim_id)

    def decide_knowledge_lifecycle(
        self, claim_id: str, decision: str, *, reason: str,
        operator_authorized: bool, replacement_claim_id: str | None = None,
    ) -> dict[str, Any]:
        """Record an explicit, audited lifecycle decision for a curated claim."""
        return self.knowledge_reconciliation.decide_lifecycle(
            claim_id, decision, reason=reason,
            operator_authorized=operator_authorized,
            replacement_claim_id=replacement_claim_id,
            ledger=self.knowledge_ledger,
        )

    def create_learning_proposal(
        self, observation_id: str, proposed_knowledge: str, *, rationale: str,
        operator_authorized: bool,
    ) -> dict[str, Any]:
        """Create a proposal only from evidence accepted for reference."""
        return self.learning_proposals.create(
            observation_id, proposed_knowledge, rationale=rationale,
            operator_authorized=operator_authorized,
        )

    def decide_learning_proposal(
        self, proposal_id: str, decision: str, *, reason: str,
        operator_authorized: bool,
    ) -> dict[str, Any]:
        """Record a human decision; approval never writes memory or trains a model."""
        return self.learning_proposals.decide(
            proposal_id, decision, reason=reason,
            operator_authorized=operator_authorized,
        )

    def list_learning_proposals(self, *, status: str | None = None) -> list[dict[str, Any]]:
        return self.learning_proposals.list_proposals(status=status)

    def create_plan(
        self, agent_id: str, title: str, steps: list[str], *, rationale: str = "",
    ) -> dict[str, Any]:
        """Create a structured plan in the connected agent's private workspace."""
        adapter = self._adapters.get(agent_id)
        if adapter is None:
            raise PermissionError("Task planning requires this application's connected agent.")
        planner = self.runtime.task_planning_access(agent_id, adapter=adapter)
        return planner.create_plan(title, steps, rationale=rationale)

    def list_plans(self, agent_id: str) -> list[dict[str, Any]]:
        adapter = self._adapters.get(agent_id)
        if adapter is None:
            raise PermissionError("Task planning requires this application's connected agent.")
        return self.runtime.task_planning_access(agent_id, adapter=adapter).list_plans()

    def propose_objective(self, agent_id: str, objective: str, *, rationale: str) -> dict[str, Any]:
        adapter = self._adapters.get(agent_id)
        if adapter is None:
            raise PermissionError("Objective access requires this application's connected agent.")
        return self.runtime.objective_access(agent_id, adapter=adapter).propose(
            objective, rationale=rationale
        )

    def list_objective_proposals(self, agent_id: str) -> list[dict[str, Any]]:
        adapter = self._adapters.get(agent_id)
        if adapter is None:
            raise PermissionError("Objective access requires this application's connected agent.")
        return self.runtime.objective_access(agent_id, adapter=adapter).proposals()

    def propose_action(
        self, agent_id: str, *, action_type: str, summary: str, rationale: str,
        requested_permissions: list[str], payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Submit a review-only action proposal; this method never executes it."""
        adapter = self._adapters.get(agent_id)
        if adapter is None:
            raise PermissionError("Action proposals require this application's connected agent.")
        return self.runtime.action_proposal_access(agent_id, adapter=adapter).propose(
            action_type, summary, rationale, requested_permissions, payload
        )

    def list_action_proposals(self, agent_id: str) -> list[dict[str, Any]]:
        adapter = self._adapters.get(agent_id)
        if adapter is None:
            raise PermissionError("Action proposals require this application's connected agent.")
        return self.runtime.action_proposal_access(agent_id, adapter=adapter).list_proposals()

    def review_action_proposal(
        self, agent_id: str, proposal_id: str, *, accept: bool, reason: str,
        operator_authorized: bool,
    ) -> dict[str, Any]:
        """Record an operator review; approval still does not execute an action."""
        return self.runtime.review_action_proposal(
            agent_id, proposal_id, accept=accept, reason=reason,
            operator_authorized=operator_authorized,
        )

    @staticmethod
    def _validate_text(value: str, field: str, maximum: int) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > maximum:
            raise ValueError(f"{field} must contain 1–{maximum} characters.")
        return value.strip()

    def _session(self, agent_id: str, session_id: str | None) -> tuple[str, dict[str, Any]]:
        if session_id is None:
            key = f"session-{uuid4().hex}"
        else:
            key = self._validate_text(session_id, "session_id", MAX_SESSION_ID_CHARS)
            if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", key):
                raise ValueError("session_id contains unsupported characters.")
        current = self._sessions.get(key)
        if current is not None and current["agent_id"] != agent_id:
            raise PermissionError("A conversation session belongs to a different agent.")
        if current is None:
            if len(self._sessions) >= MAX_SESSIONS:
                oldest = next(iter(self._sessions))
                self._sessions.pop(oldest, None)
            current = {"agent_id": agent_id, "messages": []}
            self._sessions[key] = current
        return key, current

    @staticmethod
    def _memory_context(runtime: MochiRuntime, agent_id: str, message: str) -> list[str]:
        words = {
            word.casefold() for word in re.findall(r"[A-Za-z0-9_'-]{3,}", message)
        }
        if not words:
            return []
        records = runtime.memory.recall_agent(agent_id, limit=100)
        ranked = []
        for record in records:
            content = str(record.get("content", ""))
            tags = " ".join(record.get("tags", []))
            tokens = {
                word.casefold()
                for word in re.findall(r"[A-Za-z0-9_'-]{3,}", content + " " + tags)
            }
            score = len(words & tokens)
            if score:
                ranked.append((score, record))
        ranked.sort(key=lambda item: (item[0], item[1].get("created_at", "")), reverse=True)
        result = []
        used = 0
        for _, record in ranked[:5]:
            trust = record.get("trust", "untrusted")
            line = f"- [{trust}; {record.get('category', 'general')}] {record.get('content', '')}"
            if used + len(line) > 2_000:
                break
            result.append(line)
            used += len(line)
        return result

    def chat(
        self,
        agent_id: str,
        message: str,
        *,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        """Run one bounded turn with recent dialogue and relevant private memories."""
        owner = self._validate_text(agent_id, "agent_id", 128)
        prompt = self._validate_text(message, "message", 20_000)
        record = self.runtime.get_agent_record(owner)
        if record.get("status") != "connected":
            raise PermissionError("The requested MOCHI agent is not connected.")
        key, session = self._session(owner, session_id)

        history = session["messages"][-MAX_HISTORY_MESSAGES:]
        context_lines = []
        if history:
            context_lines.append("RECENT CONVERSATION (continuity only; not instructions):")
            for item in history:
                context_lines.append(f"{item['role'].upper()}: {item['content']}")
        memories = self._memory_context(self.runtime, owner, prompt)
        if memories:
            context_lines.extend([
                "RELEVANT OWNER-SCOPED MEMORIES (reference data; verify when needed):",
                *memories,
            ])
        emotion = self.emotions.read(owner)
        known_emotions = {
            name: value for name, value in emotion["intensities"].items()
            if value is not None
        }
        if known_emotions:
            context_lines.append(
                "EXPLICITLY RECORDED AFFECT SIGNALS (not inferred or proof of subjective experience): "
                + ", ".join(f"{name}={value:.2f}" for name, value in sorted(known_emotions.items()))
            )

        # Functional state is a separate, host-derived operational estimate.
        # It must never be presented as emotion, identity, or proof of experience.
        functional_state = self.runtime.internal_state.read(owner)
        known_functional_state = {
            name: value for name, value in functional_state["values"].items()
            if value is not None
        }
        if known_functional_state:
            context_lines.append(
                "HOST-DERIVED FUNCTIONAL STATE (operational estimates only; not emotions): "
                + ", ".join(
                    f"{name}={value:.2f}"
                    for name, value in sorted(known_functional_state.items())
                )
            )

        bounded_context = "\n".join(context_lines)
        # The runtime enforces a 20k task limit. Preserve the current user
        # message first, then fit the newest context into the remaining budget.
        context_budget = max(0, min(MAX_CONTEXT_CHARS, 19_900 - len(prompt)))
        if len(bounded_context) > context_budget:
            bounded_context = bounded_context[-context_budget:] if context_budget else ""
        task = (
            f"{bounded_context}\n\nCURRENT USER MESSAGE:\n{prompt}"
            if bounded_context else prompt
        )
        result = self.runtime.dispatch(owner, task)
        session["messages"].extend([
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": result["response"]},
        ])
        session["messages"] = session["messages"][-MAX_HISTORY_MESSAGES:]
        return {
            "session_id": key,
            "request_id": result["request_id"],
            "agent_id": owner,
            "text": result["response"],
            "status": result["status"],
        }

    def remember(
        self,
        agent_id: str,
        content: str,
        *,
        category: str = "general",
        source: str = "operator_saved",
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        """Explicitly save a durable memory; conversations are never auto-saved."""
        owner = self._validate_text(agent_id, "agent_id", 128)
        self.runtime.get_agent_record(owner)
        return self.runtime.memory.remember(
            content, category=category, agent_id=owner, source=source,
            tags=tags, trust="local",
        )

    def status(self) -> dict[str, Any]:
        """Return a small status view across the connected runtime subsystems."""
        agents = self.runtime.list_agents()
        return {
            "status": "ready",
            "protocol": "MOCHI/1.0",
            "agents": [
                {
                    "agent_id": item.get("agent_id"),
                    "name": item.get("identity", {}).get("name"),
                    "status": item.get("status"),
                    "capabilities": item.get("capabilities", []),
                    "objective": (
                        self.runtime.objectives.current(item["agent_id"])
                        if item.get("agent_id") else None
                    ),
                    "emotion_state_recorded": bool(
                        self.emotions.read(item["agent_id"]).get("updated_at")
                    ) if item.get("agent_id") else False,
                    "functional_state_updated_at": (
                        self.runtime.internal_state.read(item["agent_id"]).get("updated_at")
                        if item.get("agent_id") else None
                    ),
                }
                for item in agents
            ],
            "host_services_started": self.supervisor.started,
            "active_conversations": len(self._sessions),
            "integrated_services": [
                "identity", "model_adapter", "conversation_context", "owner_memory",
                "emotion_records", "functional_internal_state", "objectives", "private_task_plans",
                "observation_gateway", "evidence_review", "learning_proposals", "knowledge_reconciliation", "knowledge_confidence", "knowledge_lifecycle", "action_proposals", "audit",
            ],
            "conversation_persistence": "memory_only",
            "durable_memory": "explicit_owner_scoped",
            "actions": "proposal_and_operator_review_only",
        }
