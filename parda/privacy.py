"""Phase 4: De-identification (HMAC surrogate IDs, PII removal, pre-shift age, per-patient date shift)."""

from __future__ import annotations

import hashlib
import hmac
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from parda.config import resolve_hmac_key


def hmac_surrogate(key: bytes, namespace: str, raw_value: str | None) -> str | None:
    """Create a stable keyed HMAC surrogate ID with a namespace prefix."""
    if raw_value is None:
        return None
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    digest = hmac.new(key, f"{namespace}:{cleaned}".encode("utf-8"), hashlib.sha256).hexdigest()[:16]
    prefix = {"patient": "PT", "encounter": "ENC", "payer": "PAY"}.get(namespace, "ID")
    return f"{prefix}_{digest}"


def compute_patient_shift_days(key: bytes, patient_id: str, max_abs_days: int = 180) -> int:
    """Deterministic non-zero per-patient shift in [-max_abs_days, +max_abs_days]."""
    digest = hmac.new(key, f"date_shift:{patient_id}".encode("utf-8"), hashlib.sha256).digest()
    val = int.from_bytes(digest[:4], "big") % (2 * max_abs_days)
    # Map 0..(2*M-1) -> [-M..-1, +1..+M] so shift is never 0.
    offset = val - max_abs_days
    if offset >= 0:
        offset += 1
    return offset


def _age_sql(birth_expr: str, target_expr: str) -> str:
    return (
        f"(date_diff('year', {birth_expr}, {target_expr}) - "
        f"CASE WHEN (month({target_expr}) < month({birth_expr})) "
        f"OR (month({target_expr}) = month({birth_expr}) AND day({target_expr}) < day({birth_expr})) "
        f"THEN 1 ELSE 0 END)"
    )


def _load_temp_df(
    con: duckdb.DuckDBPyConnection,
    table_name: str,
    columns: list[str],
    rows: list[tuple[Any, ...]],
    empty_ddl: str,
) -> None:
    if not rows:
        con.execute(f"CREATE OR REPLACE TEMP TABLE {table_name} ({empty_ddl})")
        return
    df = pd.DataFrame(rows, columns=columns)
    tmp_view = f"_df_{table_name}"
    con.register(tmp_view, df)
    con.execute(f"CREATE OR REPLACE TEMP TABLE {table_name} AS SELECT * FROM {tmp_view}")
    con.unregister(tmp_view)


def apply_privacy(
    con: duckdb.DuckDBPyConnection,
    hmac_key: str | None = None,
    key_file: Path | None = None,
    as_of_date: date | None = None,
    drop_staging: bool = True,
) -> dict[str, Any]:
    """Produce de-identified private_* tables from norm_* tables."""
    key_bytes, key_source = resolve_hmac_key(hmac_key, key_file=key_file)
    ref_date = (as_of_date or date.today()).isoformat()

    # 1. Build patient privacy mapping (HMAC ID + deterministic date shift)
    patient_rows = con.execute("SELECT patient_id FROM norm_patients").fetchall()
    pat_map = [
        (
            pid,
            hmac_surrogate(key_bytes, "patient", pid),
            compute_patient_shift_days(key_bytes, pid),
        )
        for (pid,) in patient_rows
    ]
    _load_temp_df(
        con,
        "_priv_pat_map",
        ["patient_id", "parda_id", "shift_days"],
        pat_map,
        "patient_id VARCHAR, parda_id VARCHAR, shift_days INTEGER",
    )

    # 2. Build HMAC maps for encounters and payers so zero raw UUIDs survive
    enc_rows = con.execute(
        """
        SELECT DISTINCT encounter_id FROM (
            SELECT encounter_id FROM norm_conditions WHERE encounter_id IS NOT NULL
            UNION
            SELECT encounter_id FROM norm_medications WHERE encounter_id IS NOT NULL
            UNION
            SELECT encounter_id FROM norm_observations WHERE encounter_id IS NOT NULL
        )
        """
    ).fetchall()
    enc_map = [(eid, hmac_surrogate(key_bytes, "encounter", eid)) for (eid,) in enc_rows]
    _load_temp_df(
        con,
        "_priv_enc_map",
        ["raw_id", "parda_enc_id"],
        enc_map,
        "raw_id VARCHAR, parda_enc_id VARCHAR",
    )

    payer_rows = con.execute(
        "SELECT DISTINCT payer_id FROM norm_medications WHERE payer_id IS NOT NULL"
    ).fetchall()
    payer_map = [(pid, hmac_surrogate(key_bytes, "payer", pid)) for (pid,) in payer_rows]
    _load_temp_df(
        con,
        "_priv_payer_map",
        ["raw_id", "parda_payer_id"],
        payer_map,
        "raw_id VARCHAR, parda_payer_id VARCHAR",
    )

    # 3. Private patients table: compute age BEFORE shifting; drop names, SSN, drivers, passport, address, city, zip, lat, lon, birthplace, county
    ref_expr = f"COALESCE(p.death_date, DATE '{ref_date}')"
    con.execute(
        f"""
        CREATE OR REPLACE TABLE private_patients AS
        SELECT
            pm.parda_id AS patient_id,
            {_age_sql('p.birth_date', ref_expr)}::INTEGER AS age_years,
            (p.birth_date + CAST(pm.shift_days AS INTEGER))::DATE AS birth_date,
            CASE
                WHEN p.death_date IS NULL THEN NULL
                ELSE (p.death_date + CAST(pm.shift_days AS INTEGER))::DATE
            END AS death_date,
            (p.death_date IS NOT NULL) AS is_deceased,
            p.marital,
            p.race,
            p.ethnicity,
            p.gender,
            p.state,
            p.healthcare_expenses,
            p.healthcare_coverage
        FROM norm_patients p
        JOIN _priv_pat_map pm ON p.patient_id = pm.patient_id
        """
    )

    # 4. Private conditions: compute age_at_start BEFORE shifting, then shift start/stop
    con.execute(
        f"""
        CREATE OR REPLACE TABLE private_conditions AS
        SELECT
            pm.parda_id AS patient_id,
            em.parda_enc_id AS encounter_id,
            c.code,
            c.description,
            {_age_sql('p.birth_date', 'c.start_date')}::INTEGER AS age_at_start,
            (c.start_date + CAST(pm.shift_days AS INTEGER))::DATE AS start_date,
            CASE
                WHEN c.stop_date IS NULL THEN NULL
                ELSE (c.stop_date + CAST(pm.shift_days AS INTEGER))::DATE
            END AS stop_date
        FROM norm_conditions c
        JOIN norm_patients p ON c.patient_id = p.patient_id
        JOIN _priv_pat_map pm ON c.patient_id = pm.patient_id
        LEFT JOIN _priv_enc_map em ON c.encounter_id = em.raw_id
        """
    )

    # 5. Private medications: compute age_at_start BEFORE shifting, then shift start/stop
    con.execute(
        f"""
        CREATE OR REPLACE TABLE private_medications AS
        SELECT
            pm.parda_id AS patient_id,
            em.parda_enc_id AS encounter_id,
            py.parda_payer_id AS payer_id,
            m.code,
            m.raw_description,
            m.generic_name,
            {_age_sql('p.birth_date', 'm.start_date')}::INTEGER AS age_at_start,
            (m.start_date + CAST(pm.shift_days AS INTEGER))::DATE AS start_date,
            CASE
                WHEN m.stop_date IS NULL THEN NULL
                ELSE (m.stop_date + CAST(pm.shift_days AS INTEGER))::DATE
            END AS stop_date,
            m.base_cost,
            m.payer_coverage,
            m.dispenses,
            m.total_cost,
            m.reason_code,
            m.reason_description
        FROM norm_medications m
        JOIN norm_patients p ON m.patient_id = p.patient_id
        JOIN _priv_pat_map pm ON m.patient_id = pm.patient_id
        LEFT JOIN _priv_enc_map em ON m.encounter_id = em.raw_id
        LEFT JOIN _priv_payer_map py ON m.payer_id = py.raw_id
        """
    )

    # 6. Private observations: compute age_at_obs BEFORE shifting, then shift obs_date
    con.execute(
        f"""
        CREATE OR REPLACE TABLE private_observations AS
        SELECT
            pm.parda_id AS patient_id,
            em.parda_enc_id AS encounter_id,
            {_age_sql('p.birth_date', 'o.obs_date')}::INTEGER AS age_at_obs,
            (o.obs_date + CAST(pm.shift_days AS INTEGER))::DATE AS obs_date,
            o.code,
            o.description,
            o.value_type,
            o.numeric_value,
            o.text_value,
            o.unit
        FROM norm_observations o
        JOIN norm_patients p ON o.patient_id = p.patient_id
        JOIN _priv_pat_map pm ON o.patient_id = pm.patient_id
        LEFT JOIN _priv_enc_map em ON o.encounter_id = em.raw_id
        """
    )

    # Collect shift stats without storing raw shift offsets alongside surrogate IDs permanently
    shift_min, shift_max = con.execute(
        "SELECT MIN(shift_days), MAX(shift_days) FROM _priv_pat_map"
    ).fetchone()

    con.execute("DROP TABLE IF EXISTS _priv_pat_map")
    con.execute("DROP TABLE IF EXISTS _priv_enc_map")
    con.execute("DROP TABLE IF EXISTS _priv_payer_map")

    if drop_staging:
        for t in ("patients", "conditions", "medications", "observations"):
            con.execute(f"DROP TABLE IF EXISTS raw_{t}")
            con.execute(f"DROP TABLE IF EXISTS norm_{t}")

    return {
        "hmac_key_source": key_source,
        "surrogate_patients": con.execute("SELECT COUNT(*) FROM private_patients").fetchone()[0],
        "surrogate_encounters": len(enc_map),
        "surrogate_payers": len(payer_map),
        "date_shift_range_days": [shift_min, shift_max],
        "dropped_pii_columns": [
            "Id", "SSN", "DRIVERS", "PASSPORT", "PREFIX", "FIRST", "LAST",
            "SUFFIX", "MAIDEN", "BIRTHPLACE", "ADDRESS", "CITY", "COUNTY", "ZIP", "LAT", "LON",
        ],
        "staging_tables_dropped": drop_staging,
    }
