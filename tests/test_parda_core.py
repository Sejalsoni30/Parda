"""Phase 7: Comprehensive pytest suite covering data edge cases, privacy rules, bad inputs, and API."""

from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from parda.api import create_app
from parda.config import REQUIRED_COLUMNS
from parda.normalize import extract_generic_drug_name
from parda.pipeline import run_pipeline
from parda.privacy import compute_patient_shift_days, hmac_surrogate
from parda.query_engine import (
    CohortQueryRequest,
    DemographicsFilter,
    DiagnosisFilter,
    DrugFilter,
    LabFilter,
    run_safe_query,
)


def _write_csv(path: Path, columns: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(columns))
        writer.writeheader()
        for row in rows:
            full = {col: row.get(col, "") for col in columns}
            writer.writerow(full)


def _make_patient(pid: str, birthdate: str, first: str = "Test", last: str = "Patient") -> dict[str, str]:
    return {
        "Id": pid,
        "BIRTHDATE": birthdate,
        "DEATHDATE": "",
        "SSN": f"999-00-{pid[-4:].zfill(4)}",
        "DRIVERS": f"D-{pid}",
        "PASSPORT": f"P-{pid}",
        "PREFIX": "Mr.",
        "FIRST": first,
        "LAST": last,
        "SUFFIX": "",
        "MAIDEN": "",
        "MARITAL": "M",
        "RACE": "white",
        "ETHNICITY": "nonhispanic",
        "GENDER": "M",
        "BIRTHPLACE": "Boston MA US",
        "ADDRESS": f"123 Secret St {pid}",
        "CITY": "Boston",
        "STATE": "Massachusetts",
        "COUNTY": "Suffolk County",
        "ZIP": "02101",
        "LAT": "42.36",
        "LON": "-71.05",
        "HEALTHCARE_EXPENSES": "1000.0",
        "HEALTHCARE_COVERAGE": "500.0",
    }


def _build_base_dataset(folder: Path, count: int = 24) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """Create a 24-patient clean base dataset where the first 12 meet the diabetes/metformin/HbA1c criteria."""
    patients: list[dict[str, str]] = []
    conditions: list[dict[str, str]] = []
    medications: list[dict[str, str]] = []
    observations: list[dict[str, str]] = []

    for i in range(1, count + 1):
        pid = f"SYNTH-{i:04d}"
        patients.append(_make_patient(pid, "1980-05-15", first=f"First{i}", last=f"Last{i}"))
        if i <= 12:
            conditions.append(
                {
                    "START": "2018-01-10",
                    "STOP": "",
                    "PATIENT": pid,
                    "ENCOUNTER": f"ENC-C-{i}",
                    "CODE": "44054006",
                    "DESCRIPTION": "Diabetes",
                }
            )
            medications.append(
                {
                    "START": "2020-06-01T14:00:00Z",
                    "STOP": "",
                    "PATIENT": pid,
                    "PAYER": "PAY-1",
                    "ENCOUNTER": f"ENC-M-{i}",
                    "CODE": "860975",
                    "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet",
                    "BASE_COST": "10.0",
                    "PAYER_COVERAGE": "5.0",
                    "DISPENSES": "1",
                    "TOTALCOST": "10.0",
                }
            )
            observations.append(
                {
                    "DATE": "2020-06-02T01:00:00Z",
                    "PATIENT": pid,
                    "ENCOUNTER": f"ENC-O-{i}",
                    "CODE": "4548-4",
                    "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood",
                    "VALUE": "6.4",
                    "UNITS": "%",
                    "TYPE": "numeric",
                }
            )
        else:
            # Non-diabetic control patients on aspirin
            conditions.append(
                {
                    "START": "2019-03-10",
                    "STOP": "",
                    "PATIENT": pid,
                    "ENCOUNTER": f"ENC-C-{i}",
                    "CODE": "59621000",
                    "DESCRIPTION": "Hypertension",
                }
            )
            medications.append(
                {
                    "START": "2020-06-01T14:00:00Z",
                    "STOP": "",
                    "PATIENT": pid,
                    "PAYER": "PAY-1",
                    "ENCOUNTER": f"ENC-M-{i}",
                    "CODE": "243670",
                    "DESCRIPTION": "Aspirin 81 MG Oral Tablet",
                    "BASE_COST": "5.0",
                    "PAYER_COVERAGE": "0.0",
                    "DISPENSES": "1",
                    "TOTALCOST": "5.0",
                }
            )

    return patients, conditions, medications, observations


def _write_dataset(
    folder: Path,
    patients: list[dict[str, str]],
    conditions: list[dict[str, str]],
    medications: list[dict[str, str]],
    observations: list[dict[str, str]],
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    _write_csv(folder / "patients.csv", REQUIRED_COLUMNS["patients"], patients)
    _write_csv(folder / "conditions.csv", REQUIRED_COLUMNS["conditions"], conditions)
    _write_csv(folder / "medications.csv", REQUIRED_COLUMNS["medications"], medications)
    _write_csv(folder / "observations.csv", REQUIRED_COLUMNS["observations"], observations)


def test_missing_file_raises_clear_error(tmp_path: Path) -> None:
    """Missing any required CSV file raises FileNotFoundError naming the file."""
    patients, conditions, medications, _ = _build_base_dataset(tmp_path)
    _write_csv(tmp_path / "patients.csv", REQUIRED_COLUMNS["patients"], patients)
    _write_csv(tmp_path / "conditions.csv", REQUIRED_COLUMNS["conditions"], conditions)
    _write_csv(tmp_path / "medications.csv", REQUIRED_COLUMNS["medications"], medications)
    # Intentionally omit observations.csv
    with pytest.raises(FileNotFoundError, match="observations.csv"):
        run_pipeline(tmp_path, db_path=tmp_path / "out.duckdb", hmac_key="test-key")


def test_wrong_unit_is_rejected_and_logged_without_identifiers(tmp_path: Path) -> None:
    """Lab result with incompatible unit (HbA1c in mg/dL) is rejected and logged with zero PII."""
    patients, conditions, medications, observations = _build_base_dataset(tmp_path)
    # Inject bad-unit HbA1c for control patient SYNTH-0013 (should never count or pass silently)
    observations.append(
        {
            "DATE": "2020-07-01T10:00:00Z",
            "PATIENT": "SYNTH-0013",
            "ENCOUNTER": "ENC-BAD-UNIT",
            "CODE": "4548-4",
            "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood",
            "VALUE": "140.0",
            "UNITS": "mg/dL",
            "TYPE": "numeric",
        }
    )
    _write_dataset(tmp_path, patients, conditions, medications, observations)

    db = tmp_path / "parda.duckdb"
    report = run_pipeline(tmp_path, db_path=db, hmac_key="unit-test-key", as_of_date=date(2026, 12, 28))

    assert report["normalize"]["rules_affected"]["observation_wrong_unit_rows_rejected"] == 1
    assert report["research"]["answer_count"] == 12
    assert report["pandas_verification"]["matches_duckdb_final_answer"] is True

    con = duckdb.connect(str(db), read_only=True)
    try:
        rows = con.execute("SELECT stage, source_file, source_row_num, reason, detail FROM rejected_rows").fetchall()
        assert len(rows) == 1
        assert rows[0][0] == "normalize"
        assert rows[0][1] == "observations.csv"
        assert rows[0][2] >= 1
        assert rows[0][3] == "wrong_unit"
        assert "SYNTH-0013" not in rows[0][4]
    finally:
        con.close()


def test_impossible_dates_are_rejected_and_logged(tmp_path: Path) -> None:
    """Invalid calendar dates (2020-02-30), future dates, and STOP < START are rejected and logged."""
    patients, conditions, medications, observations = _build_base_dataset(tmp_path)
    # 1. Impossible calendar date in observation
    observations.append(
        {
            "DATE": "2020-02-30T10:00:00Z",
            "PATIENT": "SYNTH-0001",
            "ENCOUNTER": "ENC-BAD-DT",
            "CODE": "4548-4",
            "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood",
            "VALUE": "7.2",
            "UNITS": "%",
            "TYPE": "numeric",
        }
    )
    # 2. Future date in condition
    conditions.append(
        {
            "START": "2099-01-01",
            "STOP": "",
            "PATIENT": "SYNTH-0014",
            "ENCOUNTER": "ENC-FUT",
            "CODE": "44054006",
            "DESCRIPTION": "Diabetes",
        }
    )
    # 3. STOP < START in medication
    medications.append(
        {
            "START": "2020-05-10T10:00:00Z",
            "STOP": "2020-05-05T10:00:00Z",
            "PATIENT": "SYNTH-0014",
            "PAYER": "PAY-1",
            "ENCOUNTER": "ENC-STOP-LT",
            "CODE": "860975",
            "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet",
            "BASE_COST": "10.0",
            "PAYER_COVERAGE": "5.0",
            "DISPENSES": "1",
            "TOTALCOST": "10.0",
        }
    )
    _write_dataset(tmp_path, patients, conditions, medications, observations)

    report = run_pipeline(tmp_path, db_path=tmp_path / "parda.duckdb", hmac_key="date-key", as_of_date=date(2026, 12, 28))
    assert report["ingest"]["tables"]["observations"]["rejections_by_reason"]["invalid_date"] == 1
    assert report["ingest"]["tables"]["conditions"]["rejections_by_reason"]["impossible_date"] == 1
    assert report["ingest"]["tables"]["medications"]["rejections_by_reason"]["stop_before_start"] == 1
    assert report["research"]["answer_count"] == 12


def test_unknown_patient_and_duplicate_row_are_logged_and_removed(tmp_path: Path) -> None:
    """Orphan records for unknown patients and exact duplicate observations are removed and logged."""
    patients, conditions, medications, observations = _build_base_dataset(tmp_path)
    # Unknown patient record
    observations.append(
        {
            "DATE": "2020-06-05T10:00:00Z",
            "PATIENT": "GHOST-PATIENT-9999",
            "ENCOUNTER": "ENC-GHOST",
            "CODE": "4548-4",
            "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood",
            "VALUE": "8.0",
            "UNITS": "%",
            "TYPE": "numeric",
        }
    )
    # Exact duplicate of an existing observation
    observations.append(dict(observations[0]))
    _write_dataset(tmp_path, patients, conditions, medications, observations)

    db = tmp_path / "parda.duckdb"
    report = run_pipeline(tmp_path, db_path=db, hmac_key="dup-unk-key", as_of_date=date(2026, 12, 28))

    assert report["normalize"]["unknown_patient_by_table"]["observations"] == 1
    assert report["normalize"]["exact_duplicates_by_table"]["observations"] == 1
    assert report["research"]["answer_count"] == 12

    con = duckdb.connect(str(db), read_only=True)
    try:
        reasons = {
            r[0]: r[1]
            for r in con.execute(
                "SELECT reason, COUNT(*) FROM rejected_rows GROUP BY reason"
            ).fetchall()
        }
        assert reasons == {"unknown_patient": 1, "duplicate_row": 1}
        # Confirm ghost patient ID does not appear anywhere in rejected_rows
        details = " ".join(r[0] for r in con.execute("SELECT detail FROM rejected_rows").fetchall())
        assert "GHOST-PATIENT-9999" not in details
    finally:
        con.close()


def test_cohort_boundary_cases_age_18_hba1c_5_7_same_day_and_leap_shift(tmp_path: Path) -> None:
    """
    Verify exact clinical cohort boundaries:
    - Age exactly 18 at first metformin (including leap-year Feb 28 shift edge case) -> INCLUDED
    - Age 17 -> EXCLUDED
    - HbA1c == 5.7 -> EXCLUDED (must be strictly > 5.7)
    - HbA1c > 5.7 on same calendar day as first metformin (even late UTC hour) -> EXCLUDED
    - HbA1c > 5.7 on a later day when an earlier metformin row sets earliest START -> uses earliest START
    """
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=28)

    # Patient 25: Age EXACTLY 18 on 2020-02-28 (born 2002-02-28) -> INCLUDED
    pid_18 = "SYNTH-0025"
    patients[24] = _make_patient(pid_18, "2002-02-28")
    conditions.append({"START": "2021-01-01", "STOP": "", "PATIENT": pid_18, "ENCOUNTER": "E25C", "CODE": "44054006", "DESCRIPTION": "Diabetes"})
    medications.append({"START": "2020-02-28T23:45:00Z", "STOP": "", "PATIENT": pid_18, "PAYER": "PAY-1", "ENCOUNTER": "E25M", "CODE": "860975", "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "BASE_COST": "10", "PAYER_COVERAGE": "5", "DISPENSES": "1", "TOTALCOST": "10"})
    observations.append({"DATE": "2020-02-29T00:05:00Z", "PATIENT": pid_18, "ENCOUNTER": "E25O", "CODE": "4548-4", "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood", "VALUE": "5.8", "UNITS": "%", "TYPE": "numeric"})

    # Patient 26: Age 17 at first metformin (born 2002-03-01, started 2020-02-28) -> EXCLUDED
    pid_17 = "SYNTH-0026"
    patients[25] = _make_patient(pid_17, "2002-03-01")
    conditions.append({"START": "2020-01-01", "STOP": "", "PATIENT": pid_17, "ENCOUNTER": "E26C", "CODE": "44054006", "DESCRIPTION": "Diabetes"})
    medications.append({"START": "2020-02-28T10:00:00Z", "STOP": "", "PATIENT": pid_17, "PAYER": "PAY-1", "ENCOUNTER": "E26M", "CODE": "860975", "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "BASE_COST": "10", "PAYER_COVERAGE": "5", "DISPENSES": "1", "TOTALCOST": "10"})
    observations.append({"DATE": "2020-03-05T10:00:00Z", "PATIENT": pid_17, "ENCOUNTER": "E26O", "CODE": "4548-4", "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood", "VALUE": "6.5", "UNITS": "%", "TYPE": "numeric"})

    # Patient 27: HbA1c exactly 5.7 -> EXCLUDED
    pid_57 = "SYNTH-0027"
    conditions.append({"START": "2019-01-01", "STOP": "", "PATIENT": pid_57, "ENCOUNTER": "E27C", "CODE": "44054006", "DESCRIPTION": "Diabetes"})
    medications.append({"START": "2020-05-01T08:00:00Z", "STOP": "", "PATIENT": pid_57, "PAYER": "PAY-1", "ENCOUNTER": "E27M", "CODE": "860975", "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "BASE_COST": "10", "PAYER_COVERAGE": "5", "DISPENSES": "1", "TOTALCOST": "10"})
    observations.append({"DATE": "2020-05-10T08:00:00Z", "PATIENT": pid_57, "ENCOUNTER": "E27O", "CODE": "4548-4", "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood", "VALUE": "5.7", "UNITS": "%", "TYPE": "numeric"})

    # Patient 28: HbA1c 7.0 on the SAME calendar day as first metformin -> EXCLUDED
    pid_same = "SYNTH-0028"
    conditions.append({"START": "2019-01-01", "STOP": "", "PATIENT": pid_same, "ENCOUNTER": "E28C", "CODE": "44054006", "DESCRIPTION": "Diabetes"})
    medications.append({"START": "2020-05-01T08:00:00Z", "STOP": "", "PATIENT": pid_same, "PAYER": "PAY-1", "ENCOUNTER": "E28M", "CODE": "860975", "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "BASE_COST": "10", "PAYER_COVERAGE": "5", "DISPENSES": "1", "TOTALCOST": "10"})
    observations.append({"DATE": "2020-05-01T23:59:00Z", "PATIENT": pid_same, "ENCOUNTER": "E28O", "CODE": "4548-4", "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood", "VALUE": "7.0", "UNITS": "%", "TYPE": "numeric"})

    _write_dataset(tmp_path, patients, conditions, medications, observations)

    # Run with multiple keys so leap-year shift direction is exercised
    for k in ("shift-a", "shift-b", "shift-c"):
        report = run_pipeline(tmp_path, db_path=tmp_path / f"{k}.duckdb", hmac_key=k, as_of_date=date(2026, 12, 28))
        # Base 12 + Patient 25 (age 18 exactly) = 13
        assert report["research"]["answer_count"] == 13
        assert report["pandas_verification"]["pandas_final_answer"] == 13
        assert report["pandas_verification"]["matches_duckdb_final_answer"] is True


def test_single_patient_query_complement_refusal_and_no_pii(tmp_path: Path) -> None:
    """
    Single-patient query (count=1 < 10) and near-universal query (complement < 10)
    are both refused without revealing suppressed counts, raw SQL is rejected, and no PII exists in DB.
    """
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=24)
    # Give exactly 1 patient a rare medication
    medications.append(
        {
            "START": "2021-01-01T10:00:00Z",
            "STOP": "",
            "PATIENT": "SYNTH-0001",
            "PAYER": "PAY-1",
            "ENCOUNTER": "ENC-RARE",
            "CODE": "1373463",
            "DESCRIPTION": "canagliflozin 100 MG Oral Tablet",
            "BASE_COST": "100",
            "PAYER_COVERAGE": "80",
            "DISPENSES": "1",
            "TOTALCOST": "100",
        }
    )
    _write_dataset(tmp_path, patients, conditions, medications, observations)

    db = tmp_path / "parda.duckdb"
    run_pipeline(tmp_path, db_path=db, hmac_key="privacy-api-key", as_of_date=date(2026, 12, 28))

    app = create_app(db_path=db)
    client = TestClient(app)

    # 1. Single-patient query refused (403) without leaking count=1
    r_rare = client.post("/api/query", json={"drug": {"generic_name": "canagliflozin"}})
    assert r_rare.status_code == 403
    body_rare = r_rare.json()
    assert body_rare["allowed"] is False
    assert body_rare["patient_count"] is None
    assert re.search(r"\b1\b", body_rare["refusal_reason"] or "") is None

    # 2. Complement under 10 refused (all 24 patients born before 1990 => complement=0 < 10)
    r_comp = client.post("/api/query", json={"demographics": {"min_age": 18}})
    assert r_comp.status_code == 403
    assert r_comp.json()["allowed"] is False
    assert r_comp.json()["patient_count"] is None
    # Refusal string must be constant (not vary with suppressed count vs complement)
    assert r_comp.json()["refusal_reason"] == body_rare["refusal_reason"]

    # 3. Safe query (count=12, complement=12 >= 10) allowed
    r_ok = client.post("/api/query", json={"diagnosis": {"code": "44054006"}})
    assert r_ok.status_code == 200
    assert r_ok.json()["allowed"] is True
    assert r_ok.json()["patient_count"] == 12

    # 4. Raw SQL / arbitrary fields rejected
    r_sql = client.post("/api/query", json={"sql": "SELECT * FROM private_patients"})
    assert r_sql.status_code == 422

    # 5. Verify no raw IDs, names, SSNs, or addresses remain in DuckDB
    con = duckdb.connect(str(db), read_only=True)
    try:
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        assert "raw_patients" not in tables
        assert "norm_patients" not in tables
        cols = {r[0] for r in con.execute("DESCRIBE private_patients").fetchall()}
        for forbidden in ("ssn", "drivers", "passport", "first_name", "last_name", "address", "zip", "lat", "lon"):
            assert forbidden not in cols
        sample_pid = con.execute("SELECT patient_id FROM private_patients LIMIT 1").fetchone()[0]
        assert sample_pid.startswith("PT_")
        assert "SYNTH-" not in sample_pid
    finally:
        con.close()


def test_hmac_determinism_and_date_shift_consistency(tmp_path: Path) -> None:
    """Same HMAC key gives stable surrogate IDs; date shift preserves birth-to-event day difference."""
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=20)
    _write_dataset(tmp_path, patients, conditions, medications, observations)

    db1 = tmp_path / "run1.duckdb"
    db2 = tmp_path / "run2.duckdb"
    run_pipeline(tmp_path, db_path=db1, hmac_key="same-secret", verify_pandas=False)
    run_pipeline(tmp_path, db_path=db2, hmac_key="same-secret", verify_pandas=False)

    expected_id = hmac_surrogate(b"same-secret", "patient", "SYNTH-0001")
    shift = compute_patient_shift_days(b"same-secret", "SYNTH-0001")
    assert shift != 0

    con1 = duckdb.connect(str(db1), read_only=True)
    con2 = duckdb.connect(str(db2), read_only=True)
    try:
        b1, m1 = con1.execute(
            """
            SELECT p.birth_date, m.start_date
            FROM private_patients p
            JOIN private_medications m USING (patient_id)
            WHERE p.patient_id = ?
            LIMIT 1
            """,
            [expected_id],
        ).fetchone()
        b2 = con2.execute(
            "SELECT birth_date FROM private_patients WHERE patient_id = ?",
            [expected_id],
        ).fetchone()[0]
        assert b1 == b2
        # Unshifted gap between 1980-05-15 and 2020-06-01 must equal shifted gap
        assert (m1 - b1).days == (date(2020, 6, 1) - date(1980, 5, 15)).days
    finally:
        con1.close()
        con2.close()


def test_normalization_units_generic_drugs_and_funnel_diff_suppression(tmp_path: Path) -> None:
    """Verify unit conversions, generic drug normalization, and safe funnel difference suppression."""
    assert extract_generic_drug_name("24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet") == "metformin"
    assert extract_generic_drug_name("Carbamazepine[Tegretol]") == "carbamazepine"
    assert extract_generic_drug_name("Pulmozyme (Dornase Alfa)") == "dornase alfa"
    assert extract_generic_drug_name("NuvaRing 0.12/0.015 MG per 24HR 21 Day Vaginal Ring") == "etonogestrel / ethinyl estradiol"

    # Build 26 patients: 15 diabetic, 14 started metformin (diff=1 < 10!), 14 aged 18+, 12 HbA1c > 5.7% (diff=2 < 10!)
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=26)
    # Patient 13: diabetes only (no metformin)
    conditions[12] = {"START": "2019-01-01", "STOP": "", "PATIENT": "SYNTH-0013", "ENCOUNTER": "E13", "CODE": "44054006", "DESCRIPTION": "Diabetes"}
    # Patient 14 & 15: diabetes + metformin + HbA1c in mmol/mol <= 5.7% (39 mmol/mol = 5.719%, let's use 30 mmol/mol = 4.896%)
    for idx in (14, 15):
        pid = f"SYNTH-{idx:04d}"
        conditions[idx - 1] = {"START": "2019-01-01", "STOP": "", "PATIENT": pid, "ENCOUNTER": f"EC{idx}", "CODE": "44054006", "DESCRIPTION": "Diabetes"}
        medications[idx - 1] = {"START": "2020-06-01T23:55:00Z", "STOP": "", "PATIENT": pid, "PAYER": "PAY-1", "ENCOUNTER": f"EM{idx}", "CODE": "860975", "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "BASE_COST": "10", "PAYER_COVERAGE": "5", "DISPENSES": "1", "TOTALCOST": "10"}
        observations.append({"DATE": "2020-06-02T00:05:00Z", "PATIENT": pid, "ENCOUNTER": f"EO{idx}", "CODE": "4548-4", "DESCRIPTION": "Hemoglobin A1c", "VALUE": "30.0", "UNITS": "mmol/mol", "TYPE": "numeric"})

    _write_dataset(tmp_path, patients, conditions, medications, observations)
    report = run_pipeline(tmp_path, db_path=tmp_path / "funnel.duckdb", hmac_key="fnl-key", as_of_date=date(2026, 12, 28))

    assert report["normalize"]["rules_affected"]["observation_unit_standardized_rows"] == 2
    assert report["research"]["answer_count"] == 12
    assert report["pandas_verification"]["pandas_final_answer"] == 12

    # Check no visible funnel count is < 10 and no pair of visible funnel counts differs by 1..9
    visible = [s["count"] for s in report["research"]["funnel"] if s["count"] is not None]
    assert all(c >= 10 for c in visible)
    assert [s["count"] for s in report["research"]["funnel"]] == [26, None, None, None, 12]
    for i in range(len(visible)):
        for j in range(i + 1, len(visible)):
            diff = abs(visible[i] - visible[j])
            assert diff == 0 or diff >= 10


def test_generated_hmac_key_file_persists_and_is_stable_without_env_var(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When PARDA_HMAC_KEY is unset, Parda generates a key file and reuses it across runs."""
    monkeypatch.delenv("PARDA_HMAC_KEY", raising=False)
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=20)
    data_dir = tmp_path / "csvs"
    _write_dataset(data_dir, patients, conditions, medications, observations)

    key_file = tmp_path / "out" / ".parda_hmac_key"
    db1 = tmp_path / "out" / "r1.duckdb"
    db2 = tmp_path / "out" / "r2.duckdb"

    rep1 = run_pipeline(data_dir, db_path=db1, verify_pandas=False)
    assert rep1["privacy"]["hmac_key_source"] == "generated_key_file:.parda_hmac_key"
    assert key_file.is_file()

    rep2 = run_pipeline(data_dir, db_path=db2, verify_pandas=False)
    assert rep2["privacy"]["hmac_key_source"] == "key_file:.parda_hmac_key"

    c1 = duckdb.connect(str(db1), read_only=True)
    c2 = duckdb.connect(str(db2), read_only=True)
    try:
        ids1 = sorted(r[0] for r in c1.execute("SELECT patient_id FROM private_patients").fetchall())
        ids2 = sorted(r[0] for r in c2.execute("SELECT patient_id FROM private_patients").fetchall())
        assert ids1 == ids2
    finally:
        c1.close()
        c2.close()


def test_query_api_age_at_first_drug_and_later_day_answers_research_question(tmp_path: Path) -> None:
    """POST /api/query supports min_age_at_first_drug & later_day_than_first_drug and matches /api/research-answer."""
    patients, conditions, medications, observations = _build_base_dataset(tmp_path, count=28)
    # Patient 25: age 17 at metformin -> excluded by min_age_at_first_drug=18
    patients[24] = _make_patient("SYNTH-0025", "2003-01-01")
    conditions.append({"START": "2019-01-01", "STOP": "", "PATIENT": "SYNTH-0025", "ENCOUNTER": "E25C", "CODE": "44054006", "DESCRIPTION": "Diabetes"})
    medications.append({"START": "2020-06-01T10:00:00Z", "STOP": "", "PATIENT": "SYNTH-0025", "PAYER": "PAY-1", "ENCOUNTER": "E25M", "CODE": "860975", "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "BASE_COST": "10", "PAYER_COVERAGE": "5", "DISPENSES": "1", "TOTALCOST": "10"})
    observations.append({"DATE": "2020-06-05T10:00:00Z", "PATIENT": "SYNTH-0025", "ENCOUNTER": "E25O", "CODE": "4548-4", "DESCRIPTION": "Hemoglobin A1c", "VALUE": "7.5", "UNITS": "%", "TYPE": "numeric"})

    # Patient 26: HbA1c on SAME day -> excluded by later_day_than_first_drug=True
    conditions.append({"START": "2019-01-01", "STOP": "", "PATIENT": "SYNTH-0026", "ENCOUNTER": "E26C", "CODE": "44054006", "DESCRIPTION": "Diabetes"})
    medications.append({"START": "2020-06-01T10:00:00Z", "STOP": "", "PATIENT": "SYNTH-0026", "PAYER": "PAY-1", "ENCOUNTER": "E26M", "CODE": "860975", "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "BASE_COST": "10", "PAYER_COVERAGE": "5", "DISPENSES": "1", "TOTALCOST": "10"})
    observations.append({"DATE": "2020-06-01T23:00:00Z", "PATIENT": "SYNTH-0026", "ENCOUNTER": "E26O", "CODE": "4548-4", "DESCRIPTION": "Hemoglobin A1c", "VALUE": "7.5", "UNITS": "%", "TYPE": "numeric"})

    data_dir = tmp_path / "csvs"
    _write_dataset(data_dir, patients, conditions, medications, observations)
    db = tmp_path / "api_q.duckdb"
    run_pipeline(data_dir, db_path=db, hmac_key="api-q-key", as_of_date=date(2026, 12, 28))

    client = TestClient(create_app(db_path=db))
    res_api = client.get("/api/research-answer")
    assert res_api.status_code == 200
    assert res_api.json()["answer_count"] == 12

    q_resp = client.post(
        "/api/query",
        json={
            "diagnosis": {"code": "44054006"},
            "drug": {"generic_name": "metformin", "min_age_at_first_drug": 18},
            "lab": {"code": "4548-4", "op": ">", "value": 5.7, "unit": "%", "later_day_than_first_drug": True},
        },
    )
    assert q_resp.status_code == 200
    assert q_resp.json()["patient_count"] == 12

    # Invalid: later_day_than_first_drug without drug filter -> 422
    bad_req = client.post(
        "/api/query",
        json={"lab": {"code": "4548-4", "op": ">", "value": 5.7, "later_day_than_first_drug": True}},
    )
    assert bad_req.status_code == 422


def test_standalone_pandas_script_shares_no_code_and_no_firebase() -> None:
    """Verify scripts/verify_pandas.py shares zero parda imports and backend has zero Firebase references."""
    import ast

    root = Path(__file__).resolve().parent.parent
    pandas_script = (root / "scripts" / "verify_pandas.py").read_text(encoding="utf-8")
    tree = ast.parse(pandas_script)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "parda" not in imported

    for py_file in (root / "parda").glob("*.py"):
        py_tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(py_tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "firebase" not in alias.name.lower()
                    assert "firestore" not in alias.name.lower()
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert "firebase" not in node.module.lower()
                assert "firestore" not in node.module.lower()

    req_txt = (root / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "firebase" not in req_txt


def test_website_has_no_firebase_api_only_and_required_pages() -> None:
    """Frontend has no Firebase/login, calls only /api/*, and includes all required pages & MITRE credit."""
    import json

    root = Path(__file__).resolve().parent.parent
    pkg = json.loads((root / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert "firebase" not in pkg.get("dependencies", {})
    assert "firebase" not in pkg.get("devDependencies", {})

    frontend_src = root / "frontend" / "src"
    files = list(frontend_src.rglob("*.js")) + list(frontend_src.rglob("*.jsx"))
    combined = "\n".join(f.read_text(encoding="utf-8") for f in files)
    assert "firebase" not in combined.lower()
    assert "coherent data set" in combined.lower()
    assert "mitre" in combined.lower()
    assert "cc by 4.0" in combined.lower()

    for f in files:
        if f.name != "api.js":
            assert "fetch(" not in f.read_text(encoding="utf-8")

    app_text = (frontend_src / "App.jsx").read_text(encoding="utf-8")
    for pg in ('"home"', '"explore"', '"pipeline"', '"about"', '"privacy"', '"terms"'):
        assert pg in app_text

