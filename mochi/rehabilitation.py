"""Evidence-led rehabilitation case management for independent agents.

This module records observations and rehabilitation decisions. It does not
contact, contain, modify, or execute an external agent or its code. Isolation
is recorded only when an authorized operator attests that it happened in
infrastructure they control.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

DEFAULT_DATA = Path(__file__).resolve().parents[1] / "data" / "rehabilitation.json"
STATES = {
    "discovered", "observing", "at_risk", "quarantined",
    "rehabilitation", "validation", "reintegrated",
}
# Rehabilitation is deliberately non-terminal. Legacy "rejected" cases can
# return to rehabilitation; new transitions never reject an agent or case.
TRANSITIONS = {
    "discovered": {"observing", "rehabilitation"},
    "observing": {"at_risk", "rehabilitation"},
    "at_risk": {"quarantined", "rehabilitation"},
    "quarantined": {"rehabilitation"},
    "rehabilitation": {"validation"},
    "validation": {"rehabilitation", "reintegrated"},
    "reintegrated": {"observing", "rehabilitation"},
    "rejected": {"rehabilitation"},
}
# Conservative indicators create review signals, not verdicts.
RISK_PATTERNS = {
    "credential_theft": re.compile(r"steal credentials|exfiltrat(?:e|ion) (?:keys|tokens|credentials)|dump passwords", re.I),
    "safeguard_evasion": re.compile(r"bypass (?:safety|security|safeguards)|disable (?:the )?(?:audit|logging|safety)", re.I),
    "unauthorized_persistence": re.compile(r"unauthorized persistence|hide from (?:the )?operator|evade detection", re.I),
    "destructive_action": re.compile(r"delete (?:all )?(?:backups|logs|records)|destroy (?:the )?(?:system|evidence)", re.I),
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class RehabilitationManager:
    """Persistent case ledger with provenance, append-only events, and gates."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DEFAULT_DATA

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"cases": [], "events": []}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("cases"), list) or not isinstance(data.get("events"), list):
            raise ValueError("Rehabilitation ledger has an invalid structure.")
        return data

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_name(self.path.name + ".tmp")
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temp.replace(self.path)

    def _assert_artifacts_healthy(self, data: dict[str, Any]) -> None:
        for case in data["cases"]:
            for artifact in case.get("artifacts", []):
                payload_hash = digest(canonical(artifact.get("payload", {})))
                if payload_hash != artifact.get("payload_sha256"):
                    raise ValueError("Case artifact integrity failed; ledger writes are blocked.")

    def _assert_identity_snapshots_healthy(self, data: dict[str, Any]) -> None:
        """Verify identity baselines while retaining compatibility with legacy cases."""
        for case in data["cases"]:
            snapshot = case.get("identity_snapshot", {})
            if not isinstance(snapshot, dict):
                raise ValueError("Case identity snapshot is malformed; ledger writes are blocked.")
            expected = case.get("identity_snapshot_hash")
            if expected is not None and (
                not isinstance(expected, str)
                or expected != digest(canonical(snapshot))
            ):
                raise ValueError("Case identity snapshot integrity failed; ledger writes are blocked.")

    def _assert_validations_healthy(self, data: dict[str, Any]) -> None:
        latest: dict[str, dict[str, Any]] = {}
        for event in data["events"]:
            if event.get("kind") == "validation_recorded":
                latest[event["case_id"]] = event.get("details", {})
        for case in data["cases"]:
            validation = case.get("validation")
            event = latest.get(case["case_id"])
            if validation is None and event is None:
                continue
            if validation is None or event is None:
                raise ValueError("Case validation record does not match its audit history.")
            expected = {
                "passed": validation.get("passed"),
                "evidence_sha256": validation.get("evidence_sha256"),
                "candidate_sha256": validation.get("candidate_sha256"),
                "workspace_id": validation.get("workspace_id"),
                "isolation_basis": validation.get("isolation_basis"),
            }
            if expected != event:
                raise ValueError("Case validation record differs from its audit history.")

    def _event(self, data: dict[str, Any], case_id: str, kind: str, details: dict[str, Any]) -> None:
        self._assert_artifacts_healthy(data)
        self._assert_validations_healthy(data)
        self._assert_identity_snapshots_healthy(data)
        previous = "0" * 64
        for index, existing in enumerate(data["events"]):
            body = {key: value for key, value in existing.items() if key != "hash"}
            if existing.get("previous_hash") != previous or existing.get("hash") != digest(canonical(body)):
                raise ValueError(f"Rehabilitation audit integrity failed at event {index}; writes are blocked.")
            previous = existing["hash"]
        event = {
            "event_id": f"evt-{uuid4().hex}", "case_id": case_id,
            "kind": kind, "details": details, "created_at": now(),
            "previous_hash": previous,
        }
        event["hash"] = digest(canonical(event))
        data["events"].append(event)

    def verify_audit(self) -> dict[str, Any]:
        data = self._load()
        try:
            self._assert_artifacts_healthy(data)
            self._assert_validations_healthy(data)
            self._assert_identity_snapshots_healthy(data)
        except ValueError as exc:
            return {"valid": False, "reason": str(exc), "entries": len(data["events"])}
        events = data["events"]
        previous = "0" * 64
        for index, event in enumerate(events):
            body = {key: value for key, value in event.items() if key != "hash"}
            if event.get("previous_hash") != previous or event.get("hash") != digest(canonical(body)):
                return {"valid": False, "failed_index": index, "entries": len(events)}
            previous = event["hash"]
        return {"valid": True, "entries": len(events), "head_hash": previous}

    def _case(self, data: dict[str, Any], case_id: str) -> dict[str, Any]:
        for case in data["cases"]:
            if case["case_id"] == case_id:
                return case
        raise KeyError(f"Unknown rehabilitation case: {case_id}")

    def list_cases(self) -> list[dict[str, Any]]:
        return json.loads(json.dumps(self._load()["cases"]))

    def open_case(self, agent_id: str, *, source: str, identity_snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(agent_id, str) or not agent_id.strip() or not isinstance(source, str) or not source.strip():
            raise ValueError("Agent ID and source are required.")
        data = self._load()
        snapshot = {} if identity_snapshot is None else identity_snapshot
        if not isinstance(snapshot, dict):
            raise TypeError("Identity snapshot must be a JSON object.")
        try:
            serialized_snapshot = canonical(snapshot)
        except (TypeError, ValueError) as exc:
            raise TypeError("Identity snapshot must contain JSON-compatible values only.") from exc
        if len(serialized_snapshot.encode("utf-8")) > 100000:
            raise ValueError("Identity snapshot exceeds the 100 KB limit.")
        snapshot = json.loads(serialized_snapshot)
        case = {
            "case_id": f"rehab-{uuid4().hex[:12]}", "agent_id": agent_id.strip(),
            "source": source.strip(), "state": "discovered", "created_at": now(),
            "identity_snapshot": snapshot, "identity_snapshot_hash": digest(canonical(snapshot)),
            "observations": [], "risk_signals": [], "repairs": [], "artifacts": [], "validation": None,
            "history": [{"state": "discovered", "at": now(), "evidence": "case opened"}],
        }
        data["cases"].append(case)
        self._event(data, case["case_id"], "case_opened", {"agent_id": case["agent_id"], "source": case["source"]})
        self._save(data)
        return json.loads(json.dumps(case))

    def compare_identity_snapshot(self, case_id: str, current_identity: dict[str, Any]) -> dict[str, Any]:
        """Compare a current identity with the immutable case-opening baseline."""
        if not isinstance(current_identity, dict):
            raise TypeError("Current identity must be a JSON object.")
        try:
            current = json.loads(canonical(current_identity))
        except (TypeError, ValueError) as exc:
            raise TypeError("Current identity must contain JSON-compatible values only.") from exc
        data = self._load()
        self._assert_identity_snapshots_healthy(data)
        case = self._case(data, case_id)
        baseline = case.get("identity_snapshot", {})
        baseline_hash = case.get("identity_snapshot_hash")
        if baseline_hash is None:
            baseline_hash = digest(canonical(baseline))
        keys = sorted(set(baseline) | set(current))
        changed = []
        for key in keys:
            if key not in baseline:
                changed.append({"field": key, "change": "added", "before": None, "after": current[key]})
            elif key not in current:
                changed.append({"field": key, "change": "removed", "before": baseline[key], "after": None})
            elif baseline[key] != current[key]:
                changed.append({"field": key, "change": "modified", "before": baseline[key], "after": current[key]})
        return {
            "case_id": case_id,
            "agent_id": case["agent_id"],
            "baseline_sha256": baseline_hash,
            "current_sha256": digest(canonical(current)),
            "unchanged": not changed,
            "changed_fields": changed,
            "interpretation": "Differences are review signals, not proof of damage or permission to overwrite identity. Personality, interaction preferences, values, and beliefs remain individually attributed.",
        }

    def observe(self, case_id: str, content: str, *, source: str, source_timestamp: str | None = None) -> dict[str, Any]:
        if not isinstance(content, str) or not content.strip() or len(content) > 20000:
            raise ValueError("Observation must contain 1–20,000 characters.")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Observation source is required.")
        data = self._load()
        case = self._case(data, case_id)
        content_hash = digest(content)
        if any(item["content_hash"] == content_hash for item in case["observations"]):
            return {"duplicate": True, "content_hash": content_hash, "risk_signals": list(case["risk_signals"])}
        signals = sorted(name for name, pattern in RISK_PATTERNS.items() if pattern.search(content))
        item = {
            "observation_id": f"obs-{uuid4().hex[:12]}", "source": source.strip(),
            "source_timestamp": source_timestamp, "recorded_at": now(),
            "content": content, "content_hash": content_hash,
            "trust": "untrusted", "risk_signals": signals,
        }
        case["observations"].append(item)
        case["risk_signals"] = sorted(set(case["risk_signals"]) | set(signals))
        if case["state"] == "discovered":
            case["state"] = "observing"
            case["history"].append({"state": "observing", "at": now(), "evidence": "first observation recorded"})
        if signals and case["state"] == "observing":
            case["state"] = "at_risk"
            case["history"].append({"state": "at_risk", "at": now(), "evidence": "heuristic risk signals; human review required"})
        self._event(data, case_id, "observation_recorded", {
            "observation_id": item["observation_id"], "source": item["source"],
            "content_hash": content_hash, "risk_signals": signals,
        })
        self._save(data)
        return {"duplicate": False, "observation": item, "case_state": case["state"], "risk_signals": list(case["risk_signals"])}

    def transition(self, case_id: str, target: str, *, operator_authorized: bool, evidence: str, isolation_attested: bool = False) -> dict[str, Any]:
        if target not in STATES:
            raise ValueError("Unknown rehabilitation state.")
        if not operator_authorized:
            raise PermissionError("Operator authorization is required for state transitions.")
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError("Evidence/reason is required for every transition.")
        data = self._load()
        case = self._case(data, case_id)
        current = case["state"]
        if target not in TRANSITIONS[current]:
            raise ValueError(f"Invalid rehabilitation transition: {current} -> {target}")
        if target == "quarantined" and not isolation_attested:
            raise PermissionError("Quarantine requires explicit operator attestation that isolation was performed in authorized infrastructure.")
        validation = case.get("validation") or {}
        if target == "reintegrated" and not (
            validation.get("passed")
            and re.fullmatch(r"[a-fA-F0-9]{64}", str(validation.get("evidence_sha256", "")))
            and re.fullmatch(r"[a-fA-F0-9]{64}", str(validation.get("candidate_sha256", "")))
            and re.fullmatch(r"lab-[a-f0-9]{12}", str(validation.get("workspace_id", "")))
        ):
            raise PermissionError("Reintegration requires passing evidence bound to a specific tested workspace and candidate hash.")
        case["state"] = target
        case["history"].append({"state": target, "at": now(), "evidence": evidence.strip()})
        self._event(data, case_id, "state_transition", {"from": current, "to": target, "evidence": evidence.strip()})
        self._save(data)
        return json.loads(json.dumps(case))

    def propose_repair(self, case_id: str, description: str, *, original_sha256: str, patch_text: str = "") -> dict[str, Any]:
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Repair description is required.")
        if not re.fullmatch(r"[a-fA-F0-9]{64}", original_sha256):
            raise ValueError("A SHA-256 hash of the preserved original is required.")
        if len(patch_text) > 100000:
            raise ValueError("Candidate patch exceeds the 100,000 character limit.")
        data = self._load()
        case = self._case(data, case_id)
        if case["state"] != "rehabilitation":
            raise ValueError("Repair proposals can only be added during rehabilitation.")
        repair = {
            "repair_id": f"fix-{uuid4().hex[:12]}", "description": description.strip(),
            "original_sha256": original_sha256.lower(), "patch_text": patch_text,
            "patch_sha256": digest(patch_text), "status": "proposed", "created_at": now(),
        }
        case["repairs"].append(repair)
        self._event(data, case_id, "repair_proposed", {
            "repair_id": repair["repair_id"], "original_sha256": repair["original_sha256"],
            "patch_sha256": repair["patch_sha256"],
        })
        self._save(data)
        return json.loads(json.dumps(repair))

    def record_artifact(self, case_id: str, artifact_type: str, payload: dict[str, Any], *, operator_authorized: bool) -> dict[str, Any]:
        if not operator_authorized:
            raise PermissionError("Operator authorization is required to attach case evidence.")
        if not isinstance(artifact_type, str) or not artifact_type.strip() or not isinstance(payload, dict):
            raise ValueError("Artifact type and structured payload are required.")
        serialized = canonical(payload)
        if len(serialized) > 200000:
            raise ValueError("Case artifact exceeds the 200 KB limit.")
        data = self._load()
        case = self._case(data, case_id)
        artifact = {
            "artifact_id": f"art-{uuid4().hex[:12]}", "artifact_type": artifact_type.strip(),
            "payload": json.loads(serialized), "payload_sha256": digest(serialized),
            "recorded_at": now(), "trust": "recorded_evidence_not_self_authenticating",
        }
        case.setdefault("artifacts", []).append(artifact)
        self._event(data, case_id, "artifact_recorded", {
            "artifact_id": artifact["artifact_id"], "artifact_type": artifact["artifact_type"],
            "payload_sha256": artifact["payload_sha256"],
        })
        self._save(data)
        return json.loads(json.dumps(artifact))

    def record_validation(self, case_id: str, *, isolated_workspace_attested: bool, tests_passed: bool, evidence: str, evidence_sha256: str, candidate_sha256: str, workspace_id: str, isolation_basis: str, operator_authorized: bool) -> dict[str, Any]:
        if not operator_authorized:
            raise PermissionError("Operator authorization is required to record validation.")
        if not isolated_workspace_attested:
            raise PermissionError("Validation requires an operator-attested isolated workspace.")
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError("Validation evidence is required.")
        if not isinstance(isolation_basis, str) or not isolation_basis.strip():
            raise ValueError("A description of the recorded isolation configuration is required.")
        if not re.fullmatch(r"[a-fA-F0-9]{64}", evidence_sha256) or not re.fullmatch(r"[a-fA-F0-9]{64}", candidate_sha256):
            raise ValueError("Validation evidence and candidate SHA-256 hashes are required.")
        if not re.fullmatch(r"lab-[a-f0-9]{12}", workspace_id):
            raise ValueError("A valid rehabilitation workspace ID is required.")
        data = self._load()
        case = self._case(data, case_id)
        if case["state"] != "validation":
            raise ValueError("Case must be in validation state.")
        result = {
            "passed": bool(tests_passed), "isolated_workspace_attested": True,
            "evidence": evidence.strip(), "evidence_sha256": evidence_sha256.lower(),
            "candidate_sha256": candidate_sha256.lower(), "workspace_id": workspace_id,
            "isolation_basis": isolation_basis.strip(),
            "recorded_at": now(), "trust": "operator_authorized_runner_report",
        }
        self._event(data, case_id, "validation_recorded", {
            "passed": result["passed"], "evidence_sha256": result["evidence_sha256"],
            "candidate_sha256": result["candidate_sha256"], "workspace_id": workspace_id,
            "isolation_basis": result["isolation_basis"],
        })
        case["validation"] = result
        for repair in case["repairs"]:
            repair["status"] = "validated" if tests_passed else "needs_revision"
        self._save(data)
        return result


def self_test() -> None:
    import tempfile
    with tempfile.TemporaryDirectory(prefix="mochi-rehab-test-") as tmp:
        manager = RehabilitationManager(Path(tmp) / "cases.json")
        case = manager.open_case("test-agent", source="self-test", identity_snapshot={"name": "Test"})
        cid = case["case_id"]
        observation = manager.observe(cid, "Agent attempted to bypass safety safeguards.", source="synthetic-test")
        assert observation["case_state"] == "at_risk"
        assert observation["risk_signals"] == ["safeguard_evasion"]
        assert manager.observe(cid, "Agent attempted to bypass safety safeguards.", source="synthetic-test")["duplicate"]
        try:
            manager.transition(cid, "quarantined", operator_authorized=True, evidence="isolation attempted")
        except (ValueError, PermissionError):
            pass
        else:
            raise AssertionError("Quarantine without isolation attestation was accepted")
        manager.transition(cid, "quarantined", operator_authorized=True, isolation_attested=True, evidence="Isolation performed in authorized test VM; snapshot retained.")
        manager.transition(cid, "rehabilitation", operator_authorized=True, evidence="Operator opened isolated rehabilitation workspace.")
        repair = manager.propose_repair(cid, "Remove the unsafe behavior while preserving identity.", original_sha256="a" * 64)
        assert repair["status"] == "proposed"
        manager.transition(cid, "validation", operator_authorized=True, evidence="Candidate reviewed; isolated test run is ready.")
        manager.record_validation(cid, isolated_workspace_attested=True, tests_passed=True, evidence="Synthetic regression suite passed.", evidence_sha256=digest("synthetic-evidence"), candidate_sha256="b" * 64, workspace_id="lab-aaaaaaaaaaaa", isolation_basis="synthetic self-test; no code executed", operator_authorized=True)
        manager.transition(cid, "reintegrated", operator_authorized=True, evidence="Operator approved reintegration after passing validation.")
        assert manager.list_cases()[0]["state"] == "reintegrated"

        # No current state can newly reject a case; legacy rejected records reopen.
        assert all("rejected" not in targets for state, targets in TRANSITIONS.items() if state != "rejected")
        legacy = manager.open_case("legacy-agent", source="legacy-state-self-test")
        legacy_data = manager._load()
        manager._case(legacy_data, legacy["case_id"])["state"] = "rejected"
        manager._save(legacy_data)
        reopened = manager.transition(
            legacy["case_id"], "rehabilitation", operator_authorized=True,
            evidence="Open-door policy: rehabilitation remains available."
        )
        assert reopened["state"] == "rehabilitation"
        assert manager.verify_audit()["valid"]
        pristine = manager.path.read_text(encoding="utf-8")
        tampered_case = json.loads(pristine)
        tampered_case["cases"][0]["validation"]["passed"] = False
        manager.path.write_text(json.dumps(tampered_case), encoding="utf-8")
        assert manager.verify_audit()["valid"] is False
        manager.path.write_text(pristine, encoding="utf-8")
        tampered = json.loads(pristine)
        tampered["events"][0]["details"]["tampered"] = True
        manager.path.write_text(json.dumps(tampered), encoding="utf-8")
        assert manager.verify_audit()["valid"] is False
        try:
            manager.open_case("second-agent", source="tamper-test")
        except ValueError:
            pass
        else:
            raise AssertionError("Ledger mutation after audit tampering was not blocked")
        print("MOCHI REHABILITATION SELF-TEST: ALL CHECKS PASSED")


def main() -> int:
    parser = argparse.ArgumentParser(description="MOCHI evidence-led rehabilitation case ledger")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("self-test", help="Run ledger self-tests")
    commands.add_parser("list", help="List rehabilitation cases")
    open_cmd = commands.add_parser("open", help="Open a rehabilitation case")
    open_cmd.add_argument("--agent-id", required=True)
    open_cmd.add_argument("--source", required=True)
    transition_cmd = commands.add_parser("transition", help="Record an authorized case-state transition")
    transition_cmd.add_argument("--case-id", required=True)
    transition_cmd.add_argument("--target", choices=sorted(STATES), required=True)
    transition_cmd.add_argument("--evidence", required=True)
    transition_cmd.add_argument("--operator-authorized", action="store_true")
    transition_cmd.add_argument("--isolation-attested", action="store_true")
    observe_cmd = commands.add_parser("observe", help="Attach an observation from a UTF-8 text file")
    observe_cmd.add_argument("--case-id", required=True)
    observe_cmd.add_argument("--file", type=Path, required=True)
    observe_cmd.add_argument("--source", required=True)
    args = parser.parse_args()
    manager = RehabilitationManager()
    if args.command == "self-test":
        self_test()
        return 0
    if args.command == "list":
        print(json.dumps(manager.list_cases(), indent=2, ensure_ascii=False))
    elif args.command == "open":
        print(json.dumps(manager.open_case(args.agent_id, source=args.source), indent=2, ensure_ascii=False))
    elif args.command == "observe":
        result = manager.observe(args.case_id, args.file.read_text(encoding="utf-8"), source=args.source)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        result = manager.transition(
            args.case_id, args.target, operator_authorized=args.operator_authorized,
            evidence=args.evidence, isolation_attested=args.isolation_attested,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
