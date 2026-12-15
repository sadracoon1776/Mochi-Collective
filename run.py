"""Mochi Collective command-line entry point.

Run from the repository root:
    python run.py status
    python run.py self-test
    python run.py demo

The demo uses a local deterministic adapter. It does not contact an AI provider.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

from mochi.core import (
    LessonLedger,
    MachineProtocol,
    MemoryStore,
    MochiRuntime,
    PersonalityEngine,
)


class LocalDemoAdapter:
    """A deterministic stand-in used only to verify the runtime wiring."""

    def generate(self, *, system_prompt: str, message: str) -> str:
        if "IDENTITY:" not in system_prompt or "SAFETY:" not in system_prompt:
            raise RuntimeError("Mochi prompt context was not supplied.")
        return f"Demo agent received: {message}"


def build_runtime(data_dir: Path | None = None) -> MochiRuntime:
    """Build one runtime with all persistent stores under the same data folder."""
    folder = data_dir or Path(__file__).resolve().parent / "data"
    return MochiRuntime(
        personality=PersonalityEngine(),
        lessons=LessonLedger(folder / "lessons.json"),
        memory=MemoryStore(folder / "memory.json"),
        audit_path=folder / "runtime_audit.json",
    )


def command_status(_: argparse.Namespace) -> int:
    runtime = build_runtime()
    print("MOCHI COLLECTIVE :: READY")
    print(f"Protocol: {MachineProtocol.create('STATUS', sender='mochi', recipient='local-runtime')['protocol']}")
    print(f"Registered agents this session: {len(runtime.list_agents())}")
    print("Provider: not configured")
    print("Mode: local operator-controlled runtime")
    return 0


def command_demo(_: argparse.Namespace) -> int:
    runtime = build_runtime()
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
    evaluation = runtime.evaluate_agent("local-demo")
    if evaluation["bounded_connection_possible"] is not True:
        raise RuntimeError("Local demo agent did not pass bounded metadata evaluation.")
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
    print("Demo complete. No external model was contacted.")
    return 0


def command_self_test(_: argparse.Namespace) -> int:
    """Exercise protocol, consent gates, lessons, memory, dispatch, and disconnect."""
    with tempfile.TemporaryDirectory(prefix="mochi-self-test-") as temporary:
        folder = Path(temporary)
        runtime = MochiRuntime(
            personality=PersonalityEngine(),
            lessons=LessonLedger(folder / "lessons.json"),
            memory=MemoryStore(folder / "memory.json"),
            audit_path=folder / "audit.json",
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

        # No agent may skip introduction and evaluation.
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
        )
        assert introduced["declared_capabilities"] == ["text_generation"]
        evaluation = runtime.evaluate_agent("lifecycle-default")
        assert evaluation["bounded_connection_possible"] is True
        assert evaluation["result"] == "eligible_for_bounded_connection"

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
            "Capability expansion beyond evaluation",
            lambda: runtime.register_agent(
                agent_id="lifecycle-default",
                identity=introduced["identity"],
                adapter=LocalDemoAdapter(),
                consent=True,
                operator_authorized=True,
                capabilities=["shell"],
            ),
            ValueError,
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

        # Explicitly empty or unsupported declarations must fail evaluation and connection.
        empty = runtime.introduce_agent(
            agent_id="lifecycle-empty",
            identity={"name": "Empty Capability Agent"},
            declared_capabilities=[],
        )
        empty_eval = runtime.evaluate_agent("lifecycle-empty")
        assert empty_eval["bounded_connection_possible"] is False
        expect_blocked(
            "Registration after failed evaluation",
            lambda: runtime.register_agent(
                agent_id="lifecycle-empty",
                identity=empty["identity"],
                adapter=LocalDemoAdapter(),
                consent=True,
                operator_authorized=True,
            ),
            PermissionError,
        )
        unsupported = runtime.introduce_agent(
            agent_id="lifecycle-unsupported",
            identity={"name": "Unsupported Agent"},
            declared_capabilities=["shell"],
        )
        unsupported_eval = runtime.evaluate_agent("lifecycle-unsupported")
        assert unsupported_eval["bounded_connection_possible"] is False

        runtime.memory.remember("Self-test memory entry.", category="test")
        assert runtime.memory.recall(category="test")[0]["content"] == "Self-test memory entry."

        test_identity = {"name": "Test Agent", "role": "verifier"}
        runtime.introduce_agent(
            agent_id="test-agent",
            identity=test_identity,
            declared_capabilities=["text_generation"],
        )
        test_evaluation = runtime.evaluate_agent("test-agent")
        assert test_evaluation["bounded_connection_possible"] is True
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
        assert runtime.disconnect_agent("test-agent")
        test_agent = next(item for item in runtime.list_agents() if item["agent_id"] == "test-agent")
        assert test_agent["status"] == "disconnected"

    print("PASS: MOCHI/1.0 message validation")
    print("PASS: consent and operator-authorization gates")
    print("PASS: every agent must pass introduce/evaluate/register lifecycle")
    print("PASS: failed evaluations, identity substitution, and capability expansion blocked")
    print("PASS: reviewed lesson lifecycle")
    print("PASS: persistent memory read/write")
    print("PASS: agent registration, bounded dispatch, and disconnect")
    print("MOCHI SELF-TEST: ALL CHECKS PASSED")
    return 0


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Mochi Collective — local operator-controlled runtime"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    status = commands.add_parser("status", help="Show local runtime status")
    status.set_defaults(handler=command_status)

    demo = commands.add_parser("demo", help="Run a local demonstration agent")
    demo.set_defaults(handler=command_demo)

    test = commands.add_parser("self-test", help="Run integrated foundation checks")
    test.set_defaults(handler=command_self_test)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    raise SystemExit(main())
