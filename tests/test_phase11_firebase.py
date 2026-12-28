"""Phase 11: Tests for Firebase token enforcement, Firestore rules, zero-PII audit logs, and offline CLI."""

from __future__ import annotations

import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from parda.api import create_app
from parda.firebase_auth import AuditLogger, InvalidAuthTokenError
from parda.pipeline import run_pipeline
from parda.shield import OutputLeakDetectedError, scan_for_leaks
from tests.test_parda_core import _build_base_dataset, _write_dataset


class _StubVerifier:
    def verify(self, id_token: str) -> dict[str, Any]:
        if id_token == "valid-researcher-token":
            return {"uid": "researcher-uid-42"}
        raise InvalidAuthTokenError("Invalid or expired Firebase ID token.")


class _FakeCollection:
    def __init__(self, store: list[dict[str, Any]]) -> None:
        self._store = store

    def add(self, doc: dict[str, Any]) -> None:
        self._store.append(dict(doc))


class _FakeFirestore:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    def collection(self, name: str) -> _FakeCollection:
        assert name == "audit_logs"
        return _FakeCollection(self.docs)


def test_firebase_auth_enforced_and_audit_log_contains_no_patient_data(tmp_path: Path) -> None:
    """Backend rejects unauthenticated/invalid tokens and writes non-identifying audit logs."""
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=24)
    _write_dataset(tmp_path, patients, conditions, medications, observations)
    db = tmp_path / "auth.duckdb"
    run_pipeline(tmp_path, db_path=db, hmac_key="auth-key", as_of_date=date(2026, 12, 28))

    fake_fs = _FakeFirestore()
    auditor = AuditLogger(firestore_client=fake_fs)
    app = create_app(
        db_path=db,
        require_auth=True,
        token_verifier=_StubVerifier(),
        audit_logger=auditor,
    )
    client = TestClient(app)

    # Health stays reachable without token
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health").json()["auth_required"] is True

    # Protected routes reject missing token (401) and bad token (401)
    assert client.get("/api/research-answer").status_code == 401
    assert client.post("/api/query", json={"diagnosis": {"code": "44054006"}}).status_code == 401
    assert (
        client.post(
            "/api/query",
            headers={"Authorization": "Bearer expired-bad-token"},
            json={"diagnosis": {"code": "44054006"}},
        ).status_code
        == 401
    )

    # Valid researcher token succeeds and records audit entry with zero patient data
    headers = {"Authorization": "Bearer valid-researcher-token"}
    resp = client.post("/api/query", headers=headers, json={"diagnosis": {"code": "44054006"}})
    assert resp.status_code == 200
    assert resp.json()["patient_count"] == 12

    assert len(fake_fs.docs) == 1
    logged = fake_fs.docs[0]
    assert logged["researcher_uid"] == "researcher-uid-42"
    assert logged["action"] == "cohort_query"
    assert logged["filter_categories"] == ["diagnosis"]
    assert logged["allowed"] is True
    assert logged["result_count"] == 12
    assert scan_for_leaks(logged, canary_strings=("First1", "SYNTH-0001", "123 Secret St")) == []


def test_audit_logger_blocks_patient_identifiers() -> None:
    """AuditLogger refuses to write any string resembling a patient ID or SSN."""
    auditor = AuditLogger(firestore_client=_FakeFirestore())
    with pytest.raises(OutputLeakDetectedError):
        auditor.log_event(
            researcher_uid="PT_abcdef1234567890",
            action="cohort_query",
            filter_categories=["diagnosis"],
            allowed=True,
            shield_blocked=False,
            result_count=12,
        )


def test_firestore_rules_deny_direct_client_access() -> None:
    """firestore.rules explicitly blocks all client reads and writes."""
    rules_path = Path(__file__).resolve().parent.parent / "firestore.rules"
    text = rules_path.read_text(encoding="utf-8")
    assert "allow read, write: if false;" in text


def test_frontend_only_calls_api_and_never_uses_firestore_or_duckdb() -> None:
    """Frontend source uses /api/* for all data/audit calls and never imports Firestore or DuckDB."""
    import re

    frontend_src = Path(__file__).resolve().parent.parent / "frontend" / "src"
    files = list(frontend_src.rglob("*.js")) + list(frontend_src.rglob("*.jsx"))
    assert len(files) >= 5
    combined = "\n".join(f.read_text(encoding="utf-8") for f in files)
    assert "firebase/firestore" not in combined
    assert "getFirestore" not in combined
    assert re.search(r"""(?:from|import)\s+['"][^'"]*duckdb""", combined) is None
    assert "coherent-clinical-data" not in combined

    # Every fetch() call in frontend/src must live in api.js targeting /api/*
    for f in files:
        text = f.read_text(encoding="utf-8")
        if f.name != "api.js":
            assert "fetch(" not in text

    api_text = (frontend_src / "api.js").read_text(encoding="utf-8")
    for endpoint in ("/api/health", "/api/query", "/api/research-answer", "/api/pipeline/report", "/api/audit/logs"):
        assert endpoint in api_text


def test_cli_runs_offline_without_firebase_or_credentials(tmp_path: Path) -> None:
    """CLI `python -m parda run` works offline without Firebase or env credentials."""
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=24)
    data_dir = tmp_path / "csvs"
    _write_dataset(data_dir, patients, conditions, medications, observations)
    db_out = tmp_path / "cli_offline.duckdb"

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "parda",
            "run",
            "--data",
            str(data_dir),
            "--db",
            str(db_out),
            "--as-of",
            "2026-12-28",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Parda Pipeline Completed" in proc.stdout
    assert "Answer (DuckDB private store): 12" in proc.stdout
    assert "Independent Pandas check:      12 (matches=True)" in proc.stdout
