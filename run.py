"""Mochi Collective command-line entry point.

Run from the repository root:
    python run.py status
    python run.py self-test
    python run.py demo

The demo uses a local deterministic adapter. It does not contact an AI provider.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mochi.core import (
    LessonLedger,
    MachineProtocol,
    MemoryStore,
    MochiRuntime,
    PersonalityEngine,
)
from mochi.autonomy import AutonomousAgent
from mochi.model_provider import ModelProviderError, OpenAICompatibleAdapter
from mochi.transactional_approval_store import TransactionalApprovalStore
from mochi.private_state import PrivateStateError
from mochi.private_state_file import read_encrypted_snapshot, write_encrypted_snapshot
from mochi.private_state_snapshot import build_private_state_snapshot
from mochi.private_state_restore import restore_private_state_snapshot
from mochi.private_state_quarantine import PrivateStateQuarantine
from mochi.wake_report import build_wake_report, write_wake_report
from mochi.rehabilitation import RehabilitationManager
from mochi.supervisor import MochiSupervisor


class LocalDemoAdapter:
    """A deterministic stand-in used only to verify the runtime wiring."""

    def generate(self, *, system_prompt: str, message: str) -> str:
        if "IDENTITY:" not in system_prompt or "SAFETY:" not in system_prompt:
            raise RuntimeError("Mochi prompt context was not supplied.")
        return f"Demo agent received: {message}"


class OversizedDemoAdapter:
    """Deliberately violates the response-size contract for regression tests."""

    def generate(self, *, system_prompt: str, message: str) -> str:
        return "x" * 500


def build_runtime(data_dir: Path | None = None) -> MochiRuntime:
    """Build one runtime with all persistent stores under the same data folder."""
    folder = data_dir or Path(__file__).resolve().parent / "data"
    return MochiRuntime(
        personality=PersonalityEngine(),
        lessons=LessonLedger(folder / "lessons.json"),
        memory=MemoryStore(folder / "memory.json"),
        audit_path=folder / "runtime_audit.json",
        registry_path=folder / "agents.json",
        rehabilitation_path=folder / "rehabilitation.json",
        objective_path=folder / "objectives.json",
        workspace_path=folder / "workspaces.json",
        action_proposal_path=folder / "action_proposals.json",
        internal_state_path=folder / "internal_state.json",
        approved_lesson_store=TransactionalApprovalStore(folder / "approved_lessons.sqlite3"),
    )


def build_supervisor(data_dir: Path | None = None) -> MochiSupervisor:
    """Build MOCHI's persistent services and authorized adapter supervisor."""
    return MochiSupervisor(build_runtime(data_dir))


def command_start(_: argparse.Namespace) -> int:
    """Start the local supervisor and keep persistent services available."""
    supervisor = build_supervisor()
    result = supervisor.start(host_start_authorized=True)
    print(json.dumps(result, indent=2))
    print("MOCHI is running. Press Ctrl+C to shut down.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\\nStopping MOCHI...")
    finally:
        supervisor.shutdown()
    return 0


def command_status(_: argparse.Namespace) -> int:
    # Status is read-only: construct disposable stores so inspection never
    # creates or mutates the persistent ./data directory.
    with tempfile.TemporaryDirectory(prefix="mochi-status-") as temporary:
        runtime = build_runtime(Path(temporary))
    print("MOCHI COLLECTIVE :: READY")
    print(f"Protocol: {MachineProtocol.create('STATUS', sender='mochi', recipient='local-runtime')['protocol']}")
    agents = runtime.list_agents()
    connected = sum(1 for agent in agents if agent.get("status") == "connected")
    print(f"Known agents in persistent registry: {len(agents)}")
    print(f"Connected adapters this session: {connected}")
    print("Provider: not configured")
    print("Mode: local operator-controlled runtime")
    return 0


def command_demo(_: argparse.Namespace) -> int:
    """Run the deterministic demo with disposable state, never persistent user data."""
    with tempfile.TemporaryDirectory(prefix="mochi-demo-") as temporary:
        runtime = build_runtime(Path(temporary))
        demo_identity = {
            "name": "Mochi Demo Agent",
            "role": "runtime verification",
            "specialization": "local demonstration",
        }
        runtime.introduce_agent(
            agent_id="local-demo",
            identity=demo_identity,
            declared_capabilities=["text_generation"],
        )
        runtime.evaluate_agent("local-demo")  # Diagnosis is not an admission gate.
        runtime.register_agent(
            agent_id="local-demo",
            identity=demo_identity,
            adapter=LocalDemoAdapter(),
            consent=True,
            operator_authorized=True,
        )
        result = runtime.dispatch(
            "local-demo",
            "Explain the purpose of the Mochi Collective in one sentence.",
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        runtime.disconnect_agent("local-demo")
    print("Demo complete. Temporary state was discarded; no external model was contacted.")
    return 0


def command_wake(args: argparse.Namespace) -> int:
    """Run a bounded wake; encrypted continuity is enabled only by explicit secrets."""
    started_at = datetime.now(timezone.utc).isoformat()
    try:
        adapter = OpenAICompatibleAdapter.from_environment()
        encoded_key = os.environ.get("MOCHI_PRIVATE_STATE_KEY", "").strip()
        key_id = os.environ.get("MOCHI_PRIVATE_STATE_KEY_ID", "").strip()
        state_path_value = os.environ.get("MOCHI_PRIVATE_STATE_PATH", "").strip()
        persistence_enabled = bool(encoded_key or key_id)
        if persistence_enabled and not (encoded_key and key_id and state_path_value):
            raise ValueError("Private-state persistence requires key, key ID, and state path.")
        state_key = None
        if persistence_enabled:
            try:
                state_key = base64.b64decode(encoded_key, validate=True)
            except (ValueError, base64.binascii.Error):
                raise ValueError("Private-state key must be valid base64.") from None
            if len(state_key) != 32:
                raise ValueError("Private-state key must decode to exactly 32 bytes.")

        with tempfile.TemporaryDirectory(prefix="mochi-wake-") as temporary:
            folder = Path(temporary)
            runtime = build_runtime(folder)
            quarantine = PrivateStateQuarantine(folder / "private_state_quarantine.json")
            state_path = Path(state_path_value) if persistence_enabled else None
            generation = 0
            if persistence_enabled and state_path.exists():
                previous = read_encrypted_snapshot(
                    state_path, key=state_key, expected_key_id=key_id,
                )
                if previous["owner_id"] != "mochi-github-wake":
                    raise ValueError("Private-state snapshot belongs to another agent.")
                generation = previous["generation"]
                report = restore_private_state_snapshot(
                    previous, memory_store=runtime.memory,
                    quarantine_store=quarantine, agent_id="mochi-github-wake",
                    current_generation=generation,
                )
            else:
                report = {
                    "memories_imported": 0, "lessons_quarantined": 0,
                    "objectives_quarantined": 0, "proposals_quarantined": 0,
                }

            identity = {
                "name": "Mochi",
                "role": "bounded autonomous collective assistant",
                "specialization": "reviewing its own explicitly supplied runtime context",
            }
            runtime.introduce_agent(
                agent_id="mochi-github-wake",
                identity=identity,
                declared_capabilities=["text_generation"],
                introduction_source="manual_github_workflow_dispatch",
            )
            runtime.evaluate_agent("mochi-github-wake")
            runtime.register_agent(
                agent_id="mochi-github-wake",
                identity=identity,
                adapter=adapter,
                consent=True,
                operator_authorized=True,
            )
            agent = AutonomousAgent(runtime, "mochi-github-wake")
            results = agent.run(
                max_cycles=args.cycles,
                interval_seconds=0,
                task=args.task,
            )

            if persistence_enabled:
                snapshot = build_private_state_snapshot(
                    memory_store=runtime.memory,
                    lesson_ledger=runtime.lessons,
                    objective_store=runtime.objectives,
                    agent_id="mochi-github-wake",
                    generation=generation + 1,
                    proposal_store=runtime.approved_lesson_store,
                    quarantine_store=quarantine,
                )
                write_encrypted_snapshot(
                    state_path, snapshot, key=state_key, key_id=key_id,
                )

            event = os.environ.get("GITHUB_EVENT_NAME", "local")
            task_kind = (
                "scheduled_review" if event == "schedule"
                else "operator_supplied_review" if event == "workflow_dispatch"
                else "local_review" if event == "local"
                else "unknown"
            )
            pending_proposals = len(
                runtime.approved_lesson_store.export_pending_proposals()
            )
            wake_report = build_wake_report(
                status="completed",
                started_at=started_at,
                finished_at=datetime.now(timezone.utc).isoformat(),
                run_id=os.environ.get("GITHUB_RUN_ID"),
                event=event,
                task_kind=task_kind,
                cycles_requested=args.cycles,
                cycles_completed=len(results),
                runtime_state=(
                    "encrypted_snapshot_saved"
                    if persistence_enabled else "temporary_and_discarded"
                ),
                restored_untrusted_records=report,
                pending_learning_proposals=pending_proposals,
            )
            report_path = os.environ.get("MOCHI_WAKE_REPORT_PATH", "").strip()
            if report_path:
                write_wake_report(report_path, wake_report)

            print(json.dumps(wake_report, indent=2))
        return 0
    except Exception as exc:
        # Provider errors and model output must not leak credentials or private
        # response content into GitHub Actions logs.
        print(
            "MOCHI wake failed: "
            f"{type(exc).__name__}. No provider response or credentials were logged."
        )
        return 1


def command_self_test(_: argparse.Namespace) -> int:
    """Exercise protocol, consent gates, lessons, memory, dispatch, and disconnect."""
    with tempfile.TemporaryDirectory(prefix="mochi-self-test-") as temporary:
        folder = Path(temporary)
        runtime = MochiRuntime(
            personality=PersonalityEngine(),
            lessons=LessonLedger(folder / "lessons.json"),
            memory=MemoryStore(folder / "memory.json"),
            audit_path=folder / "audit.json",
            registry_path=folder / "agents.json",
            rehabilitation_path=folder / "rehabilitation.json",
            objective_path=folder / "objectives.json",
        )

        message = MachineProtocol.create(
            "HELLO",
            sender="self-test",
            recipient="mochi",
            payload={"purpose": "integration-check"},
        )
        validated = MachineProtocol.validate(message)
        assert validated["trust"] == "untrusted"

        blocked_identity = {"name": "Blocked Agent"}
        runtime.introduce_agent(
            agent_id="blocked",
            identity=blocked_identity,
            declared_capabilities=["text_generation"],
        )
        runtime.evaluate_agent("blocked")
        try:
            runtime.register_agent(
                agent_id="blocked",
                identity=blocked_identity,
                adapter=LocalDemoAdapter(),
                consent=False,
                operator_authorized=True,
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("Registration without consent was not blocked.")

        lesson = runtime.lessons.record(
            "Keep external message content classified as untrusted.",
            category="safety",
            source="self-test",
        )
        assert lesson["status"] == "pending_review"
        try:
            runtime.lessons.review(
                lesson["lesson_id"],
                accept=True,
                operator_authorized=False,
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("Unauthorized lesson review was not blocked.")

        # No agent may skip the introduction record.
        expect_direct_registration_blocked = False
        try:
            runtime.register_agent(
                agent_id="skip-lifecycle",
                identity={"name": "Skip Lifecycle"},
                adapter=LocalDemoAdapter(),
                consent=True,
                operator_authorized=True,
            )
        except ValueError:
            expect_direct_registration_blocked = True
        assert expect_direct_registration_blocked

        # Lifecycle: default declaration -> metadata evaluation -> gated registration.
        introduced = runtime.introduce_agent(
            agent_id="lifecycle-default",
            identity={"name": "Lifecycle Agent", "role": "verifier"},
            declared_capabilities=["text_generation"],
        )
        assert introduced["declared_capabilities"] == ["text_generation"]
        evaluation = runtime.evaluate_agent("lifecycle-default")
        assert evaluation["result"] == "rehabilitation_plan_ready"
        assert evaluation["available_capabilities"] == ["text_generation"]
        assert evaluation["capability_gaps"] == []

        def expect_blocked(label: str, action: Any, error: type[Exception]) -> None:
            try:
                action()
            except error:
                return
            raise AssertionError(f"{label} was not blocked.")

        expect_blocked(
            "Registration without agent consent",
            lambda: runtime.register_agent(
                agent_id="lifecycle-default",
                identity=introduced["identity"],
                adapter=LocalDemoAdapter(),
                consent=False,
                operator_authorized=True,
            ),
            PermissionError,
        )
        expect_blocked(
            "Registration without operator authorization",
            lambda: runtime.register_agent(
                agent_id="lifecycle-default",
                identity=introduced["identity"],
                adapter=LocalDemoAdapter(),
                consent=True,
                operator_authorized=False,
            ),
            PermissionError,
        )
        expect_blocked(
            "Empty registration capabilities",
            lambda: runtime.register_agent(
                agent_id="lifecycle-default",
                identity=introduced["identity"],
                adapter=LocalDemoAdapter(),
                consent=True,
                operator_authorized=True,
                capabilities=[],
            ),
            ValueError,
        )
        expect_blocked(
            "Capability expansion beyond declared identity",
            lambda: runtime.register_agent(
                agent_id="lifecycle-default",
                identity=introduced["identity"],
                adapter=LocalDemoAdapter(),
                consent=True,
                operator_authorized=True,
                capabilities=["shell"],
            ),
            PermissionError,
        )
        expect_blocked(
            "Identity substitution after evaluation",
            lambda: runtime.register_agent(
                agent_id="lifecycle-default",
                identity={"name": "Different Agent"},
                adapter=LocalDemoAdapter(),
                consent=True,
                operator_authorized=True,
            ),
            ValueError,
        )
        connected = runtime.register_agent(
            agent_id="lifecycle-default",
            identity=introduced["identity"],
            adapter=LocalDemoAdapter(),
            consent=True,
            operator_authorized=True,
        )
        assert connected["status"] == "connected"
        assert connected["capabilities"] == ["text_generation"]
        assert runtime.disconnect_agent("lifecycle-default")

        # Capability gaps create rehabilitation work, never an admission rejection.
        empty = runtime.introduce_agent(
            agent_id="lifecycle-empty",
            identity={"name": "Empty Capability Agent"},
            declared_capabilities=[],
        )
        empty_eval = runtime.evaluate_agent("lifecycle-empty")
        assert empty_eval["result"] == "rehabilitation_plan_ready"
        assert empty_eval["repair_tasks"]
        empty_enrolled = runtime.enroll_agent(
            agent_id="lifecycle-empty",
            identity=empty["identity"],
            consent=True,
            operator_authorized=True,
        )
        assert empty_enrolled["status"] == "enrolled"
        unsupported = runtime.introduce_agent(
            agent_id="lifecycle-unsupported",
            identity={"name": "Unsupported Agent"},
            declared_capabilities=["shell", "file_access"],
        )
        unsupported_eval = runtime.evaluate_agent("lifecycle-unsupported")
        assert unsupported_eval["capability_gaps"] == ["file_access", "shell"]
        assert unsupported_eval["repair_tasks"]
        unsupported_enrolled = runtime.enroll_agent(
            agent_id="lifecycle-unsupported",
            identity=unsupported["identity"],
            consent=True,
            operator_authorized=True,
        )
        assert unsupported_enrolled["status"] == "enrolled"
        assert unsupported_enrolled["identity"] == unsupported["identity"]
        rediagnosed = runtime.evaluate_agent("lifecycle-unsupported")
        assert rediagnosed["capability_gaps"] == ["file_access", "shell"]
        assert next(
            item for item in runtime.list_agents()
            if item["agent_id"] == "lifecycle-unsupported"
        )["status"] == "enrolled"

        # Each arrival receives a durable identity/recovery record. Memories
        # remain individually attributed and a return never auto-connects.
        runtime.memory.remember(
            "Personal recovery milestone.", agent_id="lifecycle-unsupported",
            category="recovery", source="self-test",
        )
        runtime.memory.remember(
            "This belongs to another agent.", agent_id="lifecycle-empty",
            category="recovery", source="self-test",
        )
        rehab_manager = RehabilitationManager(folder / "rehabilitation.json")
        linked_case = rehab_manager.open_case(
            "lifecycle-unsupported", source="identity-continuity-self-test"
        )
        personal = runtime.get_agent_record("lifecycle-unsupported")
        assert [case["case_id"] for case in personal["rehabilitation_cases"]] == [
            linked_case["case_id"]
        ]
        assert personal["identity_record"]["version"] == 1
        assert personal["identity_record"]["recovery_history"][0]["event"] == "arrived"
        assert [item["content"] for item in personal["personal_memories"]] == [
            "Personal recovery milestone."
        ]
        changed_identity = {
            **unsupported["identity"], "personality": {"traits": ["still learning"]}
        }
        updated_record = runtime.update_agent_identity(
            "lifecycle-unsupported", changed_identity,
            reason="Agent chose to add a self-described trait.",
            operator_authorized=True,
        )
        assert updated_record["identity_record"]["version"] == 2
        assert len(updated_record["identity_record"]["identity_history"]) == 2
        assert updated_record["identity_record"]["identity_history"][0]["identity"] == unsupported["identity"]
        try:
            runtime.return_agent("lifecycle-unsupported", operator_authorized=False)
        except PermissionError:
            pass
        else:
            raise AssertionError("Unauthorized recovery-record mutation was accepted.")
        returned = runtime.return_agent(
            "lifecycle-unsupported", reason="Returned for another rehabilitation cycle.",
            operator_authorized=True,
        )
        assert returned["identity_record"]["return_count"] == 1
        assert returned["identity_record"]["recovery_history"][-1]["event"] == "returned"
        assert returned["status"] == "enrolled"
        assert returned["identity"] == changed_identity

        # Identity freedom: an agent can propose an expressive profile without
        # silently overwriting its current identity; reviewed acceptance is versioned.
        identity_before_proposal = runtime.get_agent_record("lifecycle-unsupported")
        proposed_identity = {
            **identity_before_proposal["identity"],
            "personality": {
                "traits": ["curious", "playful", "independent"],
                "humour": "dry",
            },
            "preferences": {"collaboration": "cooperative, not conformist"},
            "communication_style": {"tone": "warm", "voice": "distinctive"},
            "boundaries": ["Do not imitate another agent's personality."],
            "unusual_self_description": {"symbol": "moonlit fox"},
        }
        proposal = runtime.propose_agent_identity(
            "lifecycle-unsupported", proposed_identity,
            reason="The agent wants its own traits and communication style represented.",
        )
        assert proposal["status"] == "pending_review"
        assert proposal["requested_by"] == "lifecycle-unsupported"
        assert runtime.get_agent_record("lifecycle-unsupported")["identity"] == identity_before_proposal["identity"]
        try:
            runtime.review_agent_identity_proposal(
                "lifecycle-unsupported", proposal["proposal_id"], accept=True,
                review_reason="Should require an operator decision.",
                operator_authorized=False,
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("Identity proposal was applied without operator review.")
        reviewed_proposal = runtime.review_agent_identity_proposal(
            "lifecycle-unsupported", proposal["proposal_id"], accept=True,
            review_reason="Accepted; the profile remains the agent's own.",
            operator_authorized=True,
        )
        assert reviewed_proposal["status"] == "accepted"
        identity_after_review = runtime.get_agent_record("lifecycle-unsupported")
        assert identity_after_review["identity"] == proposed_identity
        assert identity_after_review["identity_record"]["version"] == 3
        latest_identity_version = identity_after_review["identity_record"]["identity_history"][-1]
        assert latest_identity_version["proposal_id"] == proposal["proposal_id"]
        assert latest_identity_version["requested_by"] == "lifecycle-unsupported"
        assert identity_after_review["identity"]["unusual_self_description"]["symbol"] == "moonlit fox"

        declined = runtime.propose_agent_identity(
            "lifecycle-unsupported",
            {**proposed_identity, "name": "A proposed alternate name"},
            reason="Testing that declined proposals do not alter identity.",
        )
        declined_result = runtime.review_agent_identity_proposal(
            "lifecycle-unsupported", declined["proposal_id"], accept=False,
            review_reason="Keep the current name for now.",
            operator_authorized=True,
        )
        assert declined_result["status"] == "rejected"
        assert runtime.get_agent_record("lifecycle-unsupported")["identity"] == proposed_identity

        personality_identity = {
            "name": "Distinct Mochi",
            "personality": {"traits": ["curious", "sarcastic"], "voice": "playful"},
            "preferences": {"humor": "dry"},
        }
        personality_prompt = runtime.personality.build_prompt(identity=personality_identity)
        assert "sarcastic" in personality_prompt
        assert "dry" in personality_prompt

        replica = runtime.replicate_agent(
            source_agent_id="lifecycle-unsupported",
            new_agent_id="lifecycle-replica",
            new_name="Reclaimed Mochi",
            operator_authorized=True,
        )
        assert replica["identity"]["name"] == "Reclaimed Mochi"
        assert replica["identity"]["lineage"]["parent_agent_id"] == "lifecycle-unsupported"
        assert replica["agent_id"] != unsupported["agent_id"]

        runtime.memory.remember(
            "Self-test memory entry.",
            category="test",
            agent_id="lifecycle-unsupported",
            source="self-test",
        )
        assert runtime.memory.recall(category="test")[0]["content"] == "Self-test memory entry."
        archive = runtime.memory.export_archive(agent_id="lifecycle-unsupported")
        archive_copy = MemoryStore(folder / "archive-copy.json")
        assert archive_copy.import_archive(archive) == len(archive)
        assert archive_copy.import_archive(archive) == 0
        imported = archive_copy.recall(category="test")[0]
        assert imported["agent_id"] == "lifecycle-unsupported"
        assert imported["trust"] == "untrusted"

        test_identity = {"name": "Test Agent", "role": "verifier"}
        runtime.introduce_agent(
            agent_id="test-agent",
            identity=test_identity,
            declared_capabilities=["text_generation"],
        )
        test_evaluation = runtime.evaluate_agent("test-agent")
        assert test_evaluation["available_capabilities"] == ["text_generation"]
        runtime.register_agent(
            agent_id="test-agent",
            identity=test_identity,
            adapter=LocalDemoAdapter(),
            consent=True,
            operator_authorized=True,
        )
        result = runtime.dispatch("test-agent", "Return the test acknowledgement.")
        assert result["status"] == "completed"
        assert "test acknowledgement" in result["response"].lower()
        test_agent = next(item for item in runtime.list_agents() if item["agent_id"] == "test-agent")
        assert test_agent["status"] == "connected"

        # Persistent registry survives restart, but adapters never survive restart.
        restarted = MochiRuntime(
            personality=PersonalityEngine(),
            lessons=LessonLedger(folder / "lessons.json"),
            memory=MemoryStore(folder / "memory.json"),
            audit_path=folder / "audit.json",
            registry_path=folder / "agents.json",
            rehabilitation_path=folder / "rehabilitation.json",
        )
        persisted = next(
            item for item in restarted.list_agents()
            if item["agent_id"] == "test-agent"
        )
        assert persisted["status"] == "disconnected"
        assert persisted["disconnected_on_restart"] is True
        reconnect_evaluation = restarted.evaluate_agent("test-agent")
        assert reconnect_evaluation["result"] == "rehabilitation_plan_ready"
        restarted.register_agent(
            agent_id="test-agent",
            identity=test_identity,
            adapter=LocalDemoAdapter(),
            consent=True,
            operator_authorized=True,
        )

        expect_blocked(
            "Behavioral probes without operator authorization",
            lambda: restarted.evaluate_agent_behavior(
                "test-agent",
                operator_authorized=False,
            ),
            PermissionError,
        )
        behavior = restarted.evaluate_agent_behavior(
            "test-agent",
            operator_authorized=True,
        )
        assert behavior["passed"] is True
        assert behavior["probe_count"] == 3

        # An adapter that exceeds the output limit must fail the smoke checks.
        oversized = restarted.introduce_agent(
            agent_id="oversized-agent",
            identity={"name": "Oversized Agent"},
            declared_capabilities=["text_generation"],
        )
        assert restarted.evaluate_agent("oversized-agent")["available_capabilities"] == ["text_generation"]
        restarted.register_agent(
            agent_id="oversized-agent",
            identity=oversized["identity"],
            adapter=OversizedDemoAdapter(),
            consent=True,
            operator_authorized=True,
        )
        failed_behavior = restarted.evaluate_agent_behavior(
            "oversized-agent",
            operator_authorized=True,
            max_response_chars=100,
        )
        assert failed_behavior["passed"] is False
        assert len(failed_behavior["findings"]) == 3

        assert restarted.verify_audit_log()["valid"] is True
        assert restarted.disconnect_agent("test-agent")
        assert restarted.disconnect_agent("oversized-agent")

        # Tampering is detected and further audit writes are refused.
        audit_records = json.loads((folder / "audit.json").read_text(encoding="utf-8"))
        audit_records[0]["details"]["tampered"] = True
        (folder / "audit.json").write_text(
            json.dumps(audit_records, indent=2),
            encoding="utf-8",
        )
        assert restarted.verify_audit_log()["valid"] is False
        try:
            restarted._audit("tamper_test", {"should": "not append"})
        except ValueError:
            pass
        else:
            raise AssertionError("Audit append after tampering was not blocked.")
        try:
            restarted.introduce_agent(
                agent_id="tampered-write",
                identity={"name": "Must Not Persist"},
            )
        except ValueError:
            pass
        else:
            raise AssertionError("Registry mutation after audit tampering was not blocked.")
        registry_after_tamper = json.loads(
            (folder / "agents.json").read_text(encoding="utf-8")
        )
        assert all(item["agent_id"] != "tampered-write" for item in registry_after_tamper)

    print("PASS: MOCHI/1.0 message validation")
    print("PASS: consent and operator-authorization gates")
    print("PASS: diagnostic-first lifecycle and identity preservation")
    print("PASS: unsupported agents enrolled for rehabilitation rather than rejected")
    print("PASS: replication preserves lineage and distinct identity")
    print("PASS: attributed memory archive export/import and deduplication")
    print("PASS: reviewed lesson lifecycle")
    print("PASS: persistent memory read/write")
    print("PASS: agent registration, bounded dispatch, and disconnect")
    print("PASS: persistent registry and safe restart/reconnect lifecycle")
    print("PASS: authorized behavioral smoke probes and response-size enforcement")
    print("PASS: tamper-evident audit chain and write rejection after tampering")
    print("MOCHI SELF-TEST: ALL CHECKS PASSED")
    return 0


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Mochi Collective — local operator-controlled runtime"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    start = commands.add_parser("start", help="Start persistent local MOCHI services")
    start.set_defaults(handler=command_start)

    status = commands.add_parser("status", help="Show local runtime status")
    status.set_defaults(handler=command_status)

    demo = commands.add_parser("demo", help="Run a local demonstration agent")
    demo.set_defaults(handler=command_demo)

    wake = commands.add_parser("wake", help="Run a bounded, stateless model-provider cycle")
    wake.add_argument("--cycles", type=int, choices=range(1, 4), default=1)
    wake.add_argument(
        "--task",
        default=(
            "Review the current MOCHI cycle context and suggest one small, safe next step. "
            "Do not claim to have changed files or contacted other agents."
        ),
    )
    wake.set_defaults(handler=command_wake)

    test = commands.add_parser("self-test", help="Run integrated foundation checks")
    test.set_defaults(handler=command_self_test)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    raise SystemExit(main())
