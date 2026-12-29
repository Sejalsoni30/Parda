"""Phase 9: Tests for Parda Shield differencing defense and outgoing leak scanner."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from parda.api import create_app
from parda.pipeline import run_pipeline
from parda.shield import OutputLeakDetectedError, PardaShield, assert_no_leaks, scan_for_leaks
from tests.test_parda_core import _build_base_dataset, _make_patient, _write_dataset


def test_parda_shield_blocks_differencing_1_to_9_and_allows_10_plus(tmp_path: Path) -> None:
    """
    Create 40 patients:
    - 20 have Diabetes (SNOMED 44054006)
    - 19 of those 20 also have Hypertension (diff = 1 patient!) -> Shield MUST refuse 2nd query
    - 11 of those 20 have Asthma (diff = 9 patients!) -> Shield MUST refuse
    - 10 of those 20 have CKD (diff = 10 patients!) -> Shield MUST allow (>= 10 diff)
    """
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=40)
    # Give patients 1..20 Diabetes
    for i in range(1, 21):
        pid = f"SYNTH-{i:04d}"
        if i > 12:
            conditions[i - 1] = {
                "START": "2018-01-10",
                "STOP": "",
                "PATIENT": pid,
                "ENCOUNTER": f"ENC-D-{i}",
                "CODE": "44054006",
                "DESCRIPTION": "Diabetes",
            }
        # 19 of the 20 diabetics also have Hypertension (patient 20 does NOT)
        if i <= 19:
            conditions.append(
                {
                    "START": "2018-02-10",
                    "STOP": "",
                    "PATIENT": pid,
                    "ENCOUNTER": f"ENC-H-{i}",
                    "CODE": "59621000",
                    "DESCRIPTION": "Hypertension",
                }
            )
        # 11 of the 20 diabetics also have Asthma (diff = 9 from Diabetes!)
        if i <= 11:
            conditions.append(
                {
                    "START": "2018-03-10",
                    "STOP": "",
                    "PATIENT": pid,
                    "ENCOUNTER": f"ENC-A-{i}",
                    "CODE": "195967001",
                    "DESCRIPTION": "Asthma",
                }
            )
        # 10 of the 20 diabetics also have CKD (diff = 10 from Diabetes!)
        if i <= 10:
            conditions.append(
                {
                    "START": "2018-04-10",
                    "STOP": "",
                    "PATIENT": pid,
                    "ENCOUNTER": f"ENC-K-{i}",
                    "CODE": "431855005",
                    "DESCRIPTION": "Chronic kidney disease",
                }
            )
    # Give non-diabetic patient 21 Hypertension too? No, keep Hypertension strictly 19 of 20 diabetics so diff=1!
    for i in range(21, 41):
        conditions[i - 1] = {
            "START": "2019-01-01",
            "STOP": "",
            "PATIENT": f"SYNTH-{i:04d}",
            "ENCOUNTER": f"ENC-N-{i}",
            "CODE": "444814009",
            "DESCRIPTION": "Viral sinusitis",
        }

    _write_dataset(tmp_path, patients, conditions, medications, observations)
    db = tmp_path / "shield.duckdb"
    run_pipeline(tmp_path, db_path=db, hmac_key="shield-test-key", as_of_date=date(2026, 12, 28))

    app = create_app(db_path=db)
    client = TestClient(app)

    # 1. First query: Diabetes (count = 20, complement = 20) -> ALLOWED
    r1 = client.post("/api/query", json={"diagnosis": {"code": "44054006"}})
    assert r1.status_code == 200
    assert r1.json()["patient_count"] == 20

    # 2. Exact repeat -> ALLOWED (0 diff reveals nothing new)
    r_repeat = client.post("/api/query", json={"diagnosis": {"code": "44054006"}})
    assert r_repeat.status_code == 200
    assert r_repeat.json()["patient_count"] == 20

    # 3. Differencing by 1 patient (Diabetes + Hypertension = 19) -> BLOCKED by Shield
    r2 = client.post("/api/query", json={"diagnosis": {"code": "59621000"}})
    assert r2.status_code == 403
    assert r2.json()["allowed"] is False
    assert r2.json()["shield_blocked"] is True
    assert r2.json()["patient_count"] is None

    # 4. Differencing by 9 patients (Asthma = 11 vs Diabetes = 20) -> BLOCKED by Shield
    r3 = client.post("/api/query", json={"diagnosis": {"code": "195967001"}})
    assert r3.status_code == 403
    assert r3.json()["shield_blocked"] is True
    assert r3.json()["patient_count"] is None

    # 5. Differencing by 10 patients (CKD = 10 vs Diabetes = 20) -> ALLOWED
    r4 = client.post("/api/query", json={"diagnosis": {"code": "431855005"}})
    assert r4.status_code == 200
    assert r4.json()["patient_count"] == 10

    # 6. Check Shield status & limits
    st = client.get("/api/shield/status")
    assert st.status_code == 200
    st_body = st.json()
    assert st_body["answered_unique_sets"] == 2
    assert st_body["blocked_differencing_queries"] == 2
    assert len(st_body["limits"]) >= 3


def test_parda_shield_complement_differencing_defense() -> None:
    """Shield also blocks queries whose complement differs by 1-9 from an earlier answered set."""
    all_pts = {f"PT_{i:016x}" for i in range(40)}
    shield = PardaShield(min_diff=10)
    s1 = {f"PT_{i:016x}" for i in range(15)}
    ok1, _ = shield.check_and_record(s1, all_pts)
    assert ok1 is True

    # Complement of s2 is s1 + 1 extra patient -> differs from s1 by 1 patient!
    s2 = all_pts - (s1 | {f"PT_{15:016x}"})
    ok2, reason2 = shield.check_and_record(s2, all_pts)
    assert ok2 is False
    assert "Parda Shield" in (reason2 or "")


def test_leak_scanner_catches_identifiers_and_clean_api_passes(tmp_path: Path) -> None:
    """Leak scanner blocks UUIDs, surrogate IDs, SSNs, forbidden keys, and canary strings."""
    assert scan_for_leaks({"count": 42, "status": "ok"}) == []

    bad_payloads = [
        {"patient_id": "PT_1234567890abcdef"},
        {"note": "Matched PT_abcdef1234567890"},
        {"note": "Raw 550e8400-e29b-41d4-a716-446655440000"},
        {"note": "SSN 123-45-6789"},
        {"ssn": "x"},
    ]
    for payload in bad_payloads:
        findings = scan_for_leaks(payload)
        assert len(findings) >= 1
        with pytest.raises(OutputLeakDetectedError):
            assert_no_leaks(payload)

    assert scan_for_leaks({"msg": "Hello John"}, canary_strings=("John",)) != []

    # Verify real endpoints emit zero leaks (including canary names/addresses from fixtures)
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=24)
    observations.append(
        {
            "DATE": "2020-06-05T10:00:00Z",
            "PATIENT": "GHOST-CANARY-777",
            "ENCOUNTER": "ENC-GHOST",
            "CODE": "4548-4",
            "DESCRIPTION": "Hemoglobin A1c",
            "VALUE": "7.0",
            "UNITS": "%",
            "TYPE": "numeric",
        }
    )
    _write_dataset(tmp_path, patients, conditions, medications, observations)
    db = tmp_path / "scan.duckdb"
    run_pipeline(tmp_path, db_path=db, hmac_key="scan-key", as_of_date=date(2026, 12, 28))

    client = TestClient(create_app(db_path=db))
    for path in (
        "/api/health",
        "/api/pipeline/report",
        "/api/pipeline/rejections",
        "/api/pipeline/rejections?reason=unknown_patient&limit=5",
        "/api/research-answer",
        "/api/metadata/filters",
        "/api/shield/status",
    ):
        resp = client.get(path)
        assert resp.status_code == 200
        assert (
            scan_for_leaks(
                resp.json(),
                canary_strings=("First1", "123 Secret St", "SYNTH-0001", "GHOST-CANARY-777"),
            )
            == []
        )

    rej = client.get("/api/pipeline/rejections?reason=unknown_patient&limit=5").json()
    assert rej["total_matching"] == 1
    assert rej["rows"][0]["file"] == "observations.csv"
    assert rej["rows"][0]["reason"] == "unknown_patient"
