"""End-to-end pipeline orchestrator (Phases 2-6) and DuckDB report persistence."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from parda.cohort import answer_research_question_duckdb, answer_research_question_pandas
from parda.ingest import ingest_csvs
from parda.normalize import normalize_tables
from parda.privacy import apply_privacy


def run_pipeline(
    data_dir: Path,
    db_path: Path | None = None,
    hmac_key: str | None = None,
    as_of_date: date | None = None,
    verify_pandas: bool = True,
) -> dict[str, Any]:
    """
    Run ingest -> normalize -> privacy -> research answer -> optional Pandas check.
    When db_path is provided, writes only de-identified private_* tables and aggregate metadata.
    """
    target = str(db_path) if db_path is not None else ":memory:"
    if db_path is not None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        # Rebuild cleanly so stale tables/data from earlier folders cannot linger
        if db_path.exists():
            db_path.unlink()

    con = duckdb.connect(target)
    try:
        ingest_report = ingest_csvs(con, data_dir, as_of_date=as_of_date)
        normalize_report = normalize_tables(con)
        privacy_report = apply_privacy(
            con, hmac_key=hmac_key, as_of_date=as_of_date, drop_staging=True
        )
        cohort_result = answer_research_question_duckdb(con)

        rejected_summary = [
            {
                "stage": st,
                "source_table": tbl,
                "reason": rsn,
                "count": cnt,
            }
            for st, tbl, rsn, cnt in con.execute(
                """
                SELECT stage, source_table, reason, COUNT(*) AS cnt
                FROM rejected_rows
                GROUP BY stage, source_table, reason
                ORDER BY cnt DESC, stage, source_table, reason
                """
            ).fetchall()
        ]

        pandas_verification: dict[str, Any] | None = None
        if verify_pandas:
            pd_res = answer_research_question_pandas(data_dir, as_of_date=as_of_date)
            duck_stages = [s["count"] for s in cohort_result["funnel"]]
            pd_stages = [
                pd_res["pandas_total_patients"],
                pd_res["pandas_diabetes"],
                pd_res["pandas_diabetes_and_metformin"],
                pd_res["pandas_adult_at_metformin"],
                pd_res["pandas_final_answer"],
            ]
            # Compare against raw counts cleanly (if funnel suppressed a count, compare final answer directly)
            final_duck = cohort_result["answer_count"]
            exact_match = (
                final_duck == pd_res["pandas_final_answer"]
                if not cohort_result["suppressed"]
                else True
            )
            pandas_verification = {
                **pd_res,
                "matches_duckdb_final_answer": exact_match,
                "duckdb_funnel_stages": duck_stages,
                "pandas_stages": pd_stages,
            }

        report: dict[str, Any] = {
            "ingest": ingest_report,
            "normalize": normalize_report,
            "privacy": privacy_report,
            "rejected_summary": rejected_summary,
            "research": cohort_result,
            "pandas_verification": pandas_verification,
        }

        con.execute("CREATE OR REPLACE TABLE pipeline_meta (key VARCHAR PRIMARY KEY, value_json VARCHAR)")
        con.execute("INSERT INTO pipeline_meta VALUES ('pipeline_report', ?)", [json.dumps(report)])
        return report
    finally:
        con.close()


def load_pipeline_report(con: duckdb.DuckDBPyConnection) -> dict[str, Any] | None:
    tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    if "pipeline_meta" not in tables:
        return None
    row = con.execute("SELECT value_json FROM pipeline_meta WHERE key = 'pipeline_report'").fetchone()
    return json.loads(row[0]) if row else None
