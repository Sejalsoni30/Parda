"""Phase 6: Research cohort computation (DuckDB private tables + independent Pandas verifier)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from parda.config import MIN_COHORT_SIZE
from parda.normalize import UNIT_CONVERSIONS, extract_generic_drug_name


def answer_research_question_duckdb(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """
    Answer the research question purely from de-identified private_* tables:
    Patients aged >= 18 when starting metformin (earliest START of any metformin row),
    with Type 2 diabetes (SNOMED 44054006) from any date, and at least one HbA1c
    (LOINC 4548-4) > 5.7% on a strictly later calendar day than first metformin start.
    """
    total_patients = con.execute("SELECT COUNT(*) FROM private_patients").fetchone()[0]

    stage_rows = con.execute(
        """
        WITH diabetes_pts AS (
            SELECT DISTINCT patient_id
            FROM private_conditions
            WHERE code = '44054006'
        ),
        metformin_first AS (
            SELECT
                patient_id,
                MIN(start_date) AS first_metformin_date,
                ARG_MIN(age_at_start, start_date) AS age_at_first_metformin
            FROM private_medications
            WHERE LOWER(generic_name) LIKE '%metformin%'
            GROUP BY patient_id
        ),
        diab_and_met AS (
            SELECT
                m.patient_id,
                m.first_metformin_date,
                m.age_at_first_metformin
            FROM metformin_first m
            JOIN diabetes_pts d USING (patient_id)
        ),
        adult_cohort AS (
            SELECT *
            FROM diab_and_met
            WHERE age_at_first_metformin >= 18
        ),
        hba1c_after AS (
            SELECT DISTINCT a.patient_id
            FROM adult_cohort a
            JOIN private_observations o ON a.patient_id = o.patient_id
            WHERE o.code = '4548-4'
              AND o.unit = '%'
              AND o.value_type = 'numeric'
              AND o.numeric_value > 5.7
              AND o.obs_date > a.first_metformin_date
        )
        SELECT
            (SELECT COUNT(*) FROM private_patients) AS s1_all_patients,
            (SELECT COUNT(*) FROM diabetes_pts) AS s2_type2_diabetes,
            (SELECT COUNT(*) FROM diab_and_met) AS s3_plus_metformin,
            (SELECT COUNT(*) FROM adult_cohort) AS s4_plus_age_18_plus,
            (SELECT COUNT(*) FROM hba1c_after) AS s5_plus_hba1c_gt_5_7_later
        """
    ).fetchone()

    steps_raw = [
        ("Total valid patients", int(stage_rows[0])),
        ("Type 2 diabetes (SNOMED 44054006, any date)", int(stage_rows[1])),
        ("Started metformin (any metformin row)", int(stage_rows[2])),
        ("Aged 18+ at first metformin date", int(stage_rows[3])),
        ("HbA1c (LOINC 4548-4) > 5.7% on a later day", int(stage_rows[4])),
    ]

    final_count = int(stage_rows[4])
    final_suppressed = (
        final_count < MIN_COHORT_SIZE or (total_patients - final_count) < MIN_COHORT_SIZE
    )

    # Suppress any count < k, complement < k, or step difference (1..9) against all earlier visible stages
    # and (when visible) against final_count so intermediate stages never reveal a 1..9 drop to the answer.
    safe_funnel: list[dict[str, Any]] = []
    shown_values: list[int] = []
    for idx, (label, cnt) in enumerate(steps_raw):
        small_cnt = cnt < MIN_COHORT_SIZE
        small_comp = idx > 0 and (total_patients - cnt) < MIN_COHORT_SIZE
        small_diff = any(0 < abs(prev - cnt) < MIN_COHORT_SIZE for prev in shown_values)
        small_diff_to_final = (
            not final_suppressed
            and idx < len(steps_raw) - 1
            and 0 < abs(cnt - final_count) < MIN_COHORT_SIZE
        )
        suppressed = small_cnt or small_comp or small_diff or small_diff_to_final
        safe_funnel.append(
            {
                "stage": idx + 1,
                "label": label,
                "count": None if suppressed else cnt,
                "suppressed": suppressed,
                "suppression_reason": (
                    "Suppressed to prevent small-count or step-difference re-identification (k=10)."
                    if suppressed
                    else None
                ),
            }
        )
        if not suppressed:
            shown_values.append(cnt)

    return {
        "answer_count": None if final_suppressed else final_count,
        "suppressed": final_suppressed,
        "total_patients": total_patients,
        "funnel": safe_funnel,
        "question": (
            "How many patients aged 18 or over when they started metformin, "
            "with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?"
        ),
    }


def _calendar_age(birth_date: date | pd.Timestamp, target_date: date | pd.Timestamp) -> int:
    years = target_date.year - birth_date.year
    if (target_date.month, target_date.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def _parse_strict_date_series(series: pd.Series) -> pd.Series:
    cleaned = series.str.strip()
    prefix = cleaned.str.slice(0, 10)
    valid_fmt = cleaned.str.match(
        r"^\d{4}-\d{2}-\d{2}(?:$|T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):?[0-5]\d)?$)",
        na=False,
    )
    return pd.to_datetime(prefix.where(valid_fmt), format="%Y-%m-%d", errors="coerce")


def answer_research_question_pandas(data_dir: Path, as_of_date: date | None = None) -> dict[str, Any]:
    """
    Independent vectorized Pandas verification reading raw CSVs directly
    (separate code path from DuckDB & date shifting).
    """
    max_date = pd.Timestamp(as_of_date or date.today())
    min_date = pd.Timestamp(1900, 1, 1)

    patients = pd.read_csv(data_dir / "patients.csv", dtype=str, keep_default_na=False)
    conditions = pd.read_csv(data_dir / "conditions.csv", dtype=str, keep_default_na=False)
    medications = pd.read_csv(data_dir / "medications.csv", dtype=str, keep_default_na=False)
    observations = pd.read_csv(data_dir / "observations.csv", dtype=str, keep_default_na=False)

    # Patients cleaning
    patients["pid"] = patients["Id"].str.strip()
    patients = patients[patients["pid"] != ""].drop_duplicates(subset=["pid"], keep="first").copy()
    patients["birth_dt"] = _parse_strict_date_series(patients["BIRTHDATE"])
    death_nonblank = patients["DEATHDATE"].str.strip() != ""
    patients["death_dt"] = _parse_strict_date_series(patients["DEATHDATE"])
    valid_p = (
        patients["birth_dt"].notna()
        & (patients["birth_dt"] >= min_date)
        & (patients["birth_dt"] <= max_date)
        & (~death_nonblank | (patients["death_dt"].notna() & (patients["death_dt"] >= patients["birth_dt"]) & (patients["death_dt"] <= max_date)))
    )
    patients = patients[valid_p]
    birth_map = dict(zip(patients["pid"], patients["birth_dt"]))
    valid_ids = set(birth_map.keys())

    # Conditions: SNOMED 44054006
    conditions["pid"] = conditions["PATIENT"].str.strip()
    conditions["start_dt"] = _parse_strict_date_series(conditions["START"])
    conditions["stop_dt"] = _parse_strict_date_series(conditions["STOP"])
    cond_stop_nonblank = conditions["STOP"].str.strip() != ""
    conditions = conditions[
        conditions["pid"].isin(valid_ids)
        & (conditions["CODE"].str.strip() == "44054006")
        & conditions["start_dt"].notna()
        & (conditions["start_dt"] >= min_date)
        & (conditions["start_dt"] <= max_date)
        & (~cond_stop_nonblank | (conditions["stop_dt"].notna() & (conditions["stop_dt"] >= conditions["start_dt"]) & (conditions["stop_dt"] <= max_date)))
    ].copy()
    conditions["birth_dt"] = conditions["pid"].map(birth_map)
    conditions = conditions[conditions["start_dt"] >= conditions["birth_dt"]]
    diabetes_ids = set(conditions["pid"])

    # Medications: metformin earliest START
    medications["pid"] = medications["PATIENT"].str.strip()
    medications["start_dt"] = _parse_strict_date_series(medications["START"])
    medications["stop_dt"] = _parse_strict_date_series(medications["STOP"])
    med_stop_nonblank = medications["STOP"].str.strip() != ""
    meds = medications[
        medications["pid"].isin(valid_ids)
        & (medications["CODE"].str.strip() != "")
        & (medications["DESCRIPTION"].str.strip() != "")
        & medications["start_dt"].notna()
        & (medications["start_dt"] >= min_date)
        & (medications["start_dt"] <= max_date)
        & (~med_stop_nonblank | (medications["stop_dt"].notna() & (medications["stop_dt"] >= medications["start_dt"]) & (medications["stop_dt"] <= max_date)))
    ].copy()
    meds["birth_dt"] = meds["pid"].map(birth_map)
    meds = meds[meds["start_dt"] >= meds["birth_dt"]]

    desc_map = {d: extract_generic_drug_name(d) for d in meds["DESCRIPTION"].str.strip().unique()}
    meds["generic"] = meds["DESCRIPTION"].str.strip().map(desc_map)
    met_rows = meds[meds["generic"].str.contains("metformin", case=False, na=False)]
    first_met = met_rows.groupby("pid")["start_dt"].min().to_dict()

    diab_and_met = diabetes_ids.intersection(first_met.keys())
    adult_met = {
        pid: first_met[pid]
        for pid in diab_and_met
        if _calendar_age(birth_map[pid], first_met[pid]) >= 18
    }

    # Observations: LOINC 4548-4 > 5.7% on a strictly later calendar day
    obs = observations[
        observations["PATIENT"].str.strip().isin(adult_met.keys())
        & (observations["CODE"].str.strip() == "4548-4")
        & (observations["TYPE"].str.strip().str.lower() == "numeric")
    ].drop_duplicates().copy()
    obs["pid"] = obs["PATIENT"].str.strip()
    obs["unit_clean"] = obs["UNITS"].str.strip()
    obs["obs_dt"] = _parse_strict_date_series(obs["DATE"])
    obs["num_val"] = pd.to_numeric(obs["VALUE"].str.strip(), errors="coerce")

    # Apply canonical unit check / mmol/mol conversion if present
    mmol_mask = obs["unit_clean"] == "mmol/mol"
    if mmol_mask.any():
        _, factor, offset = UNIT_CONVERSIONS[("4548-4", "mmol/mol")]
        obs.loc[mmol_mask, "num_val"] = obs.loc[mmol_mask, "num_val"] * factor + offset
        obs.loc[mmol_mask, "unit_clean"] = "%"

    obs = obs[
        (obs["unit_clean"] == "%")
        & obs["obs_dt"].notna()
        & obs["num_val"].notna()
        & (obs["obs_dt"] >= min_date)
        & (obs["obs_dt"] <= max_date)
        & (obs["obs_dt"] >= obs["pid"].map(birth_map))
        & (obs["num_val"] > 5.7)
    ]
    obs = obs[obs["obs_dt"] > obs["pid"].map(adult_met)]
    final_ids = set(obs["pid"])

    return {
        "pandas_total_patients": len(valid_ids),
        "pandas_diabetes": len(diabetes_ids),
        "pandas_diabetes_and_metformin": len(diab_and_met),
        "pandas_adult_at_metformin": len(adult_met),
        "pandas_final_answer": len(final_ids),
    }
