"""Phase 6: Research cohort answered through the Query API and verified by standalone Pandas script."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from parda.config import MIN_COHORT_SIZE
from parda.query_engine import (
    CohortQueryRequest,
    DiagnosisFilter,
    DrugFilter,
    LabFilter,
    evaluate_matching_patients,
    run_safe_query,
)

RESEARCH_QUESTION_TEXT = (
    "How many patients aged 18 or over when they started metformin, "
    "with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?"
)

RESEARCH_COHORT_QUERY = CohortQueryRequest(
    diagnosis=DiagnosisFilter(code="44054006"),
    drug=DrugFilter(generic_name="metformin", min_age_at_first_drug=18),
    lab=LabFilter(
        code="4548-4",
        op=">",
        value=5.7,
        unit="%",
        later_day_than_first_drug=True,
    ),
)

STANDALONE_PANDAS_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "verify_pandas.py"


def answer_research_question_duckdb(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """
    Answer the research question strictly through the structured Query API (`run_safe_query`)
    and build a privacy-safe cohort funnel using progressive structured queries.
    """
    api_result = run_safe_query(con, RESEARCH_COHORT_QUERY)
    total_patients = api_result.total_patients

    funnel_queries: list[tuple[str, int]] = [
        ("Total valid patients", total_patients),
        (
            "Type 2 diabetes (SNOMED 44054006, any date)",
            len(
                evaluate_matching_patients(
                    con,
                    CohortQueryRequest(diagnosis=DiagnosisFilter(code="44054006")),
                )[0]
            ),
        ),
        (
            "Started metformin (any metformin row)",
            len(
                evaluate_matching_patients(
                    con,
                    CohortQueryRequest(
                        diagnosis=DiagnosisFilter(code="44054006"),
                        drug=DrugFilter(generic_name="metformin"),
                    ),
                )[0]
            ),
        ),
        (
            "Aged 18+ at first metformin date",
            len(
                evaluate_matching_patients(
                    con,
                    CohortQueryRequest(
                        diagnosis=DiagnosisFilter(code="44054006"),
                        drug=DrugFilter(generic_name="metformin", min_age_at_first_drug=18),
                    ),
                )[0]
            ),
        ),
        (
            "HbA1c (LOINC 4548-4) > 5.7% on a later day",
            len(evaluate_matching_patients(con, RESEARCH_COHORT_QUERY)[0]),
        ),
    ]

    final_raw_count = funnel_queries[-1][1]
    final_suppressed = not api_result.allowed

    safe_funnel: list[dict[str, Any]] = []
    shown_values: list[int] = []
    for idx, (label, cnt) in enumerate(funnel_queries):
        small_cnt = cnt < MIN_COHORT_SIZE
        small_comp = idx > 0 and (total_patients - cnt) < MIN_COHORT_SIZE
        small_diff = any(0 < abs(prev - cnt) < MIN_COHORT_SIZE for prev in shown_values)
        small_diff_to_final = (
            not final_suppressed
            and idx < len(funnel_queries) - 1
            and 0 < abs(cnt - final_raw_count) < MIN_COHORT_SIZE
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
        "answer_count": api_result.patient_count,
        "suppressed": final_suppressed,
        "total_patients": total_patients,
        "query_used": api_result.query_summary,
        "funnel": safe_funnel,
        "question": RESEARCH_QUESTION_TEXT,
    }


def answer_research_question_pandas(data_dir: Path, as_of_date: date | None = None) -> dict[str, Any]:
    """Run the completely independent standalone Pandas verifier script in a separate process."""
    cmd = [
        sys.executable,
        str(STANDALONE_PANDAS_SCRIPT),
        "--data",
        str(data_dir),
        "--json",
    ]
    if as_of_date is not None:
        cmd.extend(["--as-of", as_of_date.isoformat()])

    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(proc.stdout)
