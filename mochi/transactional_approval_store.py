"""Transactional SQLite storage for authenticated quarantine approvals."""
from __future__ import annotations
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

class TransactionalApprovalStore:
    """Atomically consume approval nonces and stage pending lessons."""
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS consumed_approvals (nonce TEXT PRIMARY KEY, reviewer_id TEXT NOT NULL, quarantine_id TEXT NOT NULL, consumed_at TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS pending_lessons (lesson_id TEXT PRIMARY KEY, lesson TEXT NOT NULL, category TEXT NOT NULL, source TEXT NOT NULL UNIQUE, evidence TEXT NOT NULL, status TEXT NOT NULL CHECK(status = 'pending_review'), created_at TEXT NOT NULL, reviewed_at TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS lesson_decisions (lesson_id TEXT PRIMARY KEY REFERENCES pending_lessons(lesson_id), decision TEXT NOT NULL CHECK(decision IN ('accepted', 'rejected')), reviewer_id TEXT NOT NULL, note TEXT NOT NULL, decided_at TEXT NOT NULL)")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(pending_lessons)")}
            for name, declaration in (("origin", "TEXT NOT NULL DEFAULT 'operator_approval'"), ("proposed_by", "TEXT NOT NULL DEFAULT 'operator'"), ("trust", "TEXT NOT NULL DEFAULT 'untrusted'")):
                if name not in columns:
                    db.execute(f"ALTER TABLE pending_lessons ADD COLUMN {name} {declaration}")

    def _connect(self):
        db = sqlite3.connect(str(self.path), timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def stage_once(self, *, nonce: str, reviewer_id: str, quarantine_id: str, lesson: str, evidence: str) -> dict[str, Any]:
        if not all(isinstance(v, str) and v.strip() for v in (nonce, reviewer_id, quarantine_id, lesson)):
            raise ValueError("Approval staging fields must be non-empty strings.")
        if len(lesson) > 20000 or len(evidence) > 5000:
            raise ValueError("Approval staging content exceeds its limit.")
        source = "private_state_quarantine:" + quarantine_id
        lesson_id = "lesson-" + uuid.uuid4().hex[:12]
        created_at = datetime.now(timezone.utc).isoformat()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO consumed_approvals(nonce, reviewer_id, quarantine_id, consumed_at) VALUES (?, ?, ?, ?)", (nonce, reviewer_id, quarantine_id, created_at))
            db.execute("INSERT INTO pending_lessons(lesson_id, lesson, category, source, evidence, status, created_at, reviewed_at) VALUES (?, ?, ?, ?, ?, ?, ?, NULL)", (lesson_id, lesson.strip(), "restored_private_state", source, evidence, "pending_review", created_at))
            db.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            if "consumed_approvals.nonce" in str(exc):
                raise PermissionError("Approval has already been used.") from exc
            if "pending_lessons.source" in str(exc):
                raise ValueError("This quarantined lesson has already been staged.") from exc
            raise
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()
        return {"lesson_id": lesson_id, "lesson": lesson.strip(), "category": "restored_private_state", "source": source, "evidence": evidence, "status": "pending_review", "created_at": created_at, "reviewed_at": None}

    def propose_lesson(self, *, proposal_id: str, proposed_by: str, lesson: str, category: str = "general", evidence: str = "") -> dict[str, Any]:
        """Stage an agent-authored lesson as untrusted; this never authorizes it."""
        if not all(isinstance(v, str) and v.strip() for v in (proposal_id, proposed_by, lesson, category)):
            raise ValueError("Proposal ID, author, lesson, and category are required.")
        if not isinstance(evidence, str):
            raise ValueError("Proposal evidence must be text.")
        if len(proposal_id) > 128 or len(proposed_by) > 128:
            raise ValueError("Proposal identity fields exceed their limit.")
        if len(lesson) > 20000 or len(category) > 80 or len(evidence) > 5000:
            raise ValueError("Proposal content exceeds its limit.")
        source = "agent_proposal:" + proposed_by.strip() + ":" + proposal_id.strip()
        lesson_id = "lesson-" + uuid.uuid4().hex[:12]
        created_at = datetime.now(timezone.utc).isoformat()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO pending_lessons(lesson_id, lesson, category, source, evidence, status, created_at, reviewed_at, origin, proposed_by, trust) VALUES (?, ?, ?, ?, ?, 'pending_review', ?, NULL, 'agent_proposal', ?, 'untrusted')", (lesson_id, lesson.strip(), category.strip(), source, evidence.strip(), created_at, proposed_by.strip()))
            db.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            if db.in_transaction: db.execute("ROLLBACK")
            if "pending_lessons.source" in str(exc):
                raise ValueError("This proposal has already been submitted.") from exc
            raise
        except Exception:
            if db.in_transaction: db.execute("ROLLBACK")
            raise
        finally:
            db.close()
        return {"lesson_id": lesson_id, "lesson": lesson.strip(), "category": category.strip(), "source": source, "evidence": evidence.strip(), "status": "pending_review", "created_at": created_at, "reviewed_at": None, "origin": "agent_proposal", "proposed_by": proposed_by.strip(), "trust": "untrusted"}
    def review_once(self, *, nonce: str, reviewer_id: str, lesson_id: str, decision: str, note: str) -> dict[str, Any]:
        """Atomically consume a decision nonce and record one final human decision."""
        if decision not in {"accepted", "rejected"}:
            raise ValueError("Lesson decision must be accepted or rejected.")
        if not all(isinstance(v, str) and v.strip() for v in (nonce, reviewer_id, lesson_id)):
            raise ValueError("Decision fields must be non-empty strings.")
        if not isinstance(note, str) or len(note) > 4000:
            raise ValueError("Decision note is invalid.")
        decided_at = datetime.now(timezone.utc).isoformat()
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM pending_lessons WHERE lesson_id = ?", (lesson_id,)).fetchone() is None:
                raise KeyError("Pending lesson was not found.")
            db.execute("INSERT INTO consumed_approvals(nonce, reviewer_id, quarantine_id, consumed_at) VALUES (?, ?, ?, ?)", (nonce, reviewer_id, "decision:" + lesson_id, decided_at))
            db.execute("INSERT INTO lesson_decisions(lesson_id, decision, reviewer_id, note, decided_at) VALUES (?, ?, ?, ?, ?)", (lesson_id, decision, reviewer_id, note, decided_at))
            db.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            if db.in_transaction: db.execute("ROLLBACK")
            if "consumed_approvals.nonce" in str(exc):
                raise PermissionError("Approval has already been used.") from exc
            if "lesson_decisions.lesson_id" in str(exc):
                raise PermissionError("This lesson already has a final human decision.") from exc
            raise
        except Exception:
            if db.in_transaction: db.execute("ROLLBACK")
            raise
        finally:
            db.close()
        return {"lesson_id": lesson_id, "status": decision, "reviewer_id": reviewer_id, "note": note, "decided_at": decided_at}

    def list(self, *, status: str | None = None) -> list[dict[str, Any]]:
        if status not in {None, "pending_review", "accepted", "rejected"}:
            raise ValueError("Unsupported lesson status.")
        with self._connect() as db:
            rows = db.execute("""SELECT p.*, COALESCE(d.decision, 'pending_review') AS effective_status,
                d.reviewer_id AS decision_reviewer, d.note AS decision_note, d.decided_at AS reviewed_at
                FROM pending_lessons p LEFT JOIN lesson_decisions d ON d.lesson_id = p.lesson_id
                ORDER BY p.created_at, p.lesson_id""").fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["status"] = item.pop("effective_status")
            item["reviewer_id"] = item.pop("decision_reviewer")
            item["decision_note"] = item.pop("decision_note")
            if status is None or item["status"] == status: items.append(item)
        return items

    def accepted_lessons(self) -> list[dict[str, Any]]:
        """Return only human-accepted lessons in the runtime prompt schema."""
        return [
            {
                "lesson_id": item["lesson_id"],
                "lesson": item["lesson"],
                "category": item["category"],
                "source": item["source"],
                "evidence": item["evidence"],
                "status": "accepted",
                "reviewed_at": item["reviewed_at"],
                "reviewer_id": item["reviewer_id"],
                "decision_note": item["decision_note"],
            }
            for item in self.list(status="accepted")
        ]

    def get(self, lesson_id: str) -> dict[str, Any] | None:
        return next((item for item in self.list() if item["lesson_id"] == lesson_id), None)

    def has_nonce(self, nonce: str) -> bool:
        with self._connect() as db:
            row = db.execute("SELECT 1 FROM consumed_approvals WHERE nonce = ?", (nonce,)).fetchone()
        return row is not None
