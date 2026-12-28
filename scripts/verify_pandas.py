"""
Standalone Pandas verification script.

Reads the four raw CSVs directly and shares ZERO code or imports with the
`parda` DuckDB pipeline. Can be executed independently:
    python scripts/verify_pandas.py --data data/coherent-clinical-data-csv
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd

_ISO_DATE_RE = (
    r"^\d{4}-\d{2}-\d{2}"
    r"(?:$|T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):?[0-5]\d)?$)"
)


def _parse_written_calendar_dates(series: pd.Series) -> pd.Series:
    cleaned = series.astype(str).str.strip()
    valid_fmt = cleaned.str.match(_ISO_DATE_RE, na=False)
    return pd.to_datetime(cleaned.str.slice(0, 10).where(valid_fmt), format="%Y-%m-%d", errors="coerce")


def _age_in_years(birth_ts: pd.Timestamp, event_ts: pd.Timestamp) -> int:
    years = event_ts.year - birth_ts.year
    if (event_ts.month, event_ts.day) < (birth_ts.month, birth_ts.day):
        years -= 1
    return years


def _is_metformin_description(desc: str) -> bool:
    # Standalone ingredient match without importing parda.normalize
    text = re.sub(r"\[[^\]]*\]", "", str(desc)).lower()
    return bool(re.search(r"\bmetformin\b", text))


def compute_research_answer(data_dir: Path, as_of: date | None = None) -> dict[str, int]:
    """Compute the research cohort directly from raw CSV files using Pandas only."""
    max_ts = pd.Timestamp(as_of or date.today())
    min_ts = pd.Timestamp(1900, 1, 1)

    patients = pd.read_csv(data_dir / "patients.csv", dtype=str, keep_default_na=False)
    conditions = pd.read_csv(data_dir / "conditions.csv", dtype=str, keep_default_na=False)
    medications = pd.read_csv(data_dir / "medications.csv", dtype=str, keep_default_na=False)
    observations = pd.read_csv(data_dir / "observations.csv", dtype=str, keep_default_na=False)

    # 1. Valid patients
    patients["pid"] = patients["Id"].str.strip()
    patients = patients[patients["pid"] != ""].drop_duplicates(subset=["pid"], keep="first").copy()
    patients["birth_ts"] = _parse_written_calendar_dates(patients["BIRTHDATE"])
    patients["death_ts"] = _parse_written_calendar_dates(patients["DEATHDATE"])
    has_death = patients["DEATHDATE"].str.strip() != ""
    patients = patients[
        patients["birth_ts"].notna()
        & (patients["birth_ts"] >= min_ts)
        & (patients["birth_ts"] <= max_ts)
        & (~has_death | (patients["death_ts"].notna() & (patients["death_ts"] >= patients["birth_ts"]) & (patients["death_ts"] <= max_ts)))
    ]
    birth_by_pid = dict(zip(patients["pid"], patients["birth_ts"]))
    valid_pids = set(birth_by_pid.keys())

    # 2. Type 2 Diabetes (SNOMED 44054006) on any valid date >= birth
    conditions["pid"] = conditions["PATIENT"].str.strip()
    conditions["start_ts"] = _parse_written_calendar_dates(conditions["START"])
    conditions["stop_ts"] = _parse_written_calendar_dates(conditions["STOP"])
    has_cond_stop = conditions["STOP"].str.strip() != ""
    conditions = conditions[
        conditions["pid"].isin(valid_pids)
        & (conditions["CODE"].str.strip() == "44054006")
        & conditions["start_ts"].notna()
        & (conditions["start_ts"] >= min_ts)
        & (conditions["start_ts"] <= max_ts)
        & (~has_cond_stop | (conditions["stop_ts"].notna() & (conditions["stop_ts"] >= conditions["start_ts"]) & (conditions["stop_ts"] <= max_ts)))
    ].copy()
    conditions = conditions[conditions["start_ts"] >= conditions["pid"].map(birth_by_pid)]
    diabetes_pids = set(conditions["pid"])

    # 3. Earliest metformin START per patient
    medications["pid"] = medications["PATIENT"].str.strip()
    medications["start_ts"] = _parse_written_calendar_dates(medications["START"])
    medications["stop_ts"] = _parse_written_calendar_dates(medications["STOP"])
    has_med_stop = medications["STOP"].str.strip() != ""
    meds = medications[
        medications["pid"].isin(valid_pids)
        & (medications["CODE"].str.strip() != "")
        & (medications["DESCRIPTION"].str.strip() != "")
        & medications["start_ts"].notna()
        & (medications["start_ts"] >= min_ts)
        & (medications["start_ts"] <= max_ts)
        & (~has_med_stop | (medications["stop_ts"].notna() & (medications["stop_ts"] >= medications["start_ts"]) & (medications["stop_ts"] <= max_ts)))
    ].copy()
    meds = meds[meds["start_ts"] >= meds["pid"].map(birth_by_pid)]
    met_flags = {d: _is_metformin_description(d) for d in meds["DESCRIPTION"].unique()}
    met_rows = meds[meds["DESCRIPTION"].map(met_flags)]
    first_met_by_pid = met_rows.groupby("pid")["start_ts"].min().to_dict()

    diab_and_met = diabetes_pids.intersection(first_met_by_pid.keys())

    # 4. Aged 18+ when starting metformin
    adult_met_pids = {
        pid: first_met_by_pid[pid]
        for pid in diab_and_met
        if _age_in_years(birth_by_pid[pid], first_met_by_pid[pid]) >= 18
    }

    # 5. At least one HbA1c (LOINC 4548-4) > 5.7% on a strictly later calendar day
    obs = observations[
        observations["PATIENT"].str.strip().isin(adult_met_pids.keys())
        & (observations["CODE"].str.strip() == "4548-4")
        & (observations["TYPE"].str.strip().str.lower() == "numeric")
    ].drop_duplicates().copy()
    obs["pid"] = obs["PATIENT"].str.strip()
    obs["unit_clean"] = obs["UNITS"].str.strip()
    obs["obs_ts"] = _parse_written_calendar_dates(obs["DATE"])
    obs["val_num"] = pd.to_numeric(obs["VALUE"].str.strip(), errors="coerce")

    mmol_mask = obs["unit_clean"] == "mmol/mol"
    if mmol_mask.any():
        obs.loc[mmol_mask, "val_num"] = obs.loc[mmol_mask, "val_num"] * 0.09148 + 2.152
        obs.loc[mmol_mask, "unit_clean"] = "%"

    obs = obs[
        (obs["unit_clean"] == "%")
        & obs["obs_ts"].notna()
        & obs["val_num"].notna()
        & (obs["obs_ts"] >= min_ts)
        & (obs["obs_ts"] <= max_ts)
        & (obs["obs_ts"] >= obs["pid"].map(birth_by_pid))
        & (obs["val_num"] > 5.7)
    ]
    obs = obs[obs["obs_ts"] > obs["pid"].map(adult_met_pids)]
    final_pids = set(obs["pid"])

    return {
        "pandas_total_patients": len(valid_pids),
        "pandas_diabetes": len(diabetes_pids),
        "pandas_diabetes_and_metformin": len(diab_and_met),
        "pandas_adult_at_metformin": len(adult_met_pids),
        "pandas_final_answer": len(final_pids),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Standalone raw-CSV Pandas verification for Parda.")
    parser.add_argument("--data", type=Path, required=True, help="Folder containing the 4 raw CSVs.")
    parser.add_argument("--as-of", type=str, default=None, help="Optional reference YYYY-MM-DD date.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    ref_date = date.fromisoformat(args.as_of) if args.as_of else None
    result = compute_research_answer(args.data, as_of=ref_date)
    if args.json:
        print(json.dumps(result))
    else:
        print("Standalone Pandas Verification (Raw CSVs, Zero Shared Pipeline Code):")
        for k, v in result.items():
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
