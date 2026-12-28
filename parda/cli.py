"""Offline-capable Typer CLI (`python -m parda run --data <folder>`)."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Optional

import duckdb
import typer
import uvicorn

from parda.config import DEFAULT_DATA_DIR, DEFAULT_DB_PATH
from parda.pipeline import run_pipeline
from parda.query_engine import (
    CohortQueryRequest,
    DemographicsFilter,
    DiagnosisFilter,
    DrugFilter,
    LabFilter,
    run_safe_query,
)
from parda.shield import assert_no_leaks

app = typer.Typer(
    name="parda",
    help="Parda — Privacy-first clinical data pipeline and safe query CLI (works 100% offline).",
    no_args_is_help=True,
)


@app.command()
def run(
    data: Path = typer.Option(
        ...,
        "--data",
        help="Path to folder containing patients.csv, conditions.csv, medications.csv, observations.csv.",
    ),
    db: Path = typer.Option(
        DEFAULT_DB_PATH,
        "--db",
        help="Output DuckDB database path for de-identified private tables.",
    ),
    as_of: Optional[str] = typer.Option(
        None,
        "--as-of",
        help="Optional reference YYYY-MM-DD date for age calculation and future-date bounds.",
    ),
    verify_pandas: bool = typer.Option(
        True,
        "--verify-pandas/--no-verify-pandas",
        help="Cross-verify research answer with standalone raw-CSV Pandas script.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit full structured pipeline report as JSON.",
    ),
) -> None:
    """Run the full Parda pipeline (ingest -> normalize -> privacy -> answer) on a data folder."""
    ref_date = date.fromisoformat(as_of) if as_of else None
    try:
        report = run_pipeline(
            data_dir=data,
            db_path=db,
            as_of_date=ref_date,
            verify_pandas=verify_pandas,
        )
    except (FileNotFoundError, ValueError) as exc:
        typer.secho(f"Pipeline failed: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from exc

    assert_no_leaks(report)
    if json_output:
        typer.echo(json.dumps(report, indent=2))
        return

    typer.secho("Parda Pipeline Completed", fg=typer.colors.GREEN, bold=True)
    typer.echo(f"Database written: {db}")
    typer.echo(f"HMAC key source:  {report['privacy']['hmac_key_source']}")
    typer.echo(f"Date shift range: {report['privacy']['date_shift_range_days']} days")
    typer.echo("\nIngest & Normalization Summary:")
    for tbl, info in report["ingest"]["tables"].items():
        norm_cnt = report["normalize"]["normalized_row_counts"][tbl]
        typer.echo(
            f"  - {tbl}.csv: total={info['total_rows']:,}, "
            f"ingest_rejected={info['rejected_rows']:,}, final_private={norm_cnt:,}"
        )

    typer.echo("\nNormalization Rules Affected:")
    for rule, count in report["normalize"]["rules_affected"].items():
        typer.echo(f"  - {rule}: {count:,}")

    typer.echo("\nRejected / Removed Rows (No Identifiers):")
    if not report["rejected_summary"]:
        typer.echo("  - None")
    else:
        for item in report["rejected_summary"]:
            typer.echo(
                f"  - [{item['stage']}] {item['file']} -> {item['reason']}: {item['count']:,}"
            )

    res = report["research"]
    typer.echo("\nResearch Question:")
    typer.echo(f"  {res['question']}")
    ans_display = "SUPPRESSED (<10 or complement <10)" if res["suppressed"] else str(res["answer_count"])
    typer.secho(f"  Answer (DuckDB Query API):   {ans_display}", fg=typer.colors.CYAN, bold=True)

    if report["pandas_verification"] is not None:
        pv = report["pandas_verification"]
        pv_disp = "SUPPRESSED" if pv["suppressed"] else str(pv["pandas_final_answer"])
        typer.echo(
            f"  Standalone Pandas verifier:  {pv_disp} "
            f"(matches={pv['matches_duckdb_final_answer']})"
        )


@app.command()
def query(
    db: Path = typer.Option(DEFAULT_DB_PATH, "--db", help="Path to de-identified DuckDB database."),
    dx_code: Optional[str] = typer.Option(None, "--dx-code", help="SNOMED diagnosis code."),
    dx_desc: Optional[str] = typer.Option(None, "--dx-desc", help="Diagnosis description substring."),
    drug: Optional[str] = typer.Option(None, "--drug", help="Generic drug ingredient name."),
    min_age_at_drug: Optional[int] = typer.Option(
        None, "--min-age-at-drug", help="Minimum patient age at first prescription of the drug."
    ),
    max_age_at_drug: Optional[int] = typer.Option(
        None, "--max-age-at-drug", help="Maximum patient age at first prescription of the drug."
    ),
    lab_code: Optional[str] = typer.Option(None, "--lab-code", help="LOINC lab code."),
    lab_op: str = typer.Option(">", "--lab-op", help="Comparison operator (>, >=, <, <=, ==, between)."),
    lab_val: Optional[float] = typer.Option(None, "--lab-val", help="Lab comparison threshold."),
    lab_val_max: Optional[float] = typer.Option(None, "--lab-val-max", help="Upper threshold for 'between'."),
    lab_unit: Optional[str] = typer.Option(None, "--lab-unit", help="Optional unit check/conversion."),
    lab_later_day: bool = typer.Option(
        False, "--lab-later-day", help="Require lab observation on a strictly later day than first drug start."
    ),
    min_age: Optional[int] = typer.Option(None, "--min-age", help="Minimum patient age."),
    max_age: Optional[int] = typer.Option(None, "--max-age", help="Maximum patient age."),
    gender: Optional[str] = typer.Option(None, "--gender", help="Gender (M or F)."),
) -> None:
    """Run a safe aggregate count query against the de-identified DuckDB database."""
    if not db.exists():
        typer.secho(f"Database not found: {db}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    req = CohortQueryRequest(
        diagnosis=DiagnosisFilter(code=dx_code, description=dx_desc) if (dx_code or dx_desc) else None,
        drug=DrugFilter(
            generic_name=drug,
            min_age_at_first_drug=min_age_at_drug,
            max_age_at_first_drug=max_age_at_drug,
        )
        if drug
        else None,
        lab=LabFilter(
            code=lab_code,
            op=lab_op,  # type: ignore[arg-type]
            value=lab_val,
            value_max=lab_val_max,
            unit=lab_unit,
            later_day_than_first_drug=lab_later_day,
        )
        if (lab_code and lab_val is not None)
        else None,
        demographics=DemographicsFilter(min_age=min_age, max_age=max_age, gender=gender)  # type: ignore[arg-type]
        if (min_age is not None or max_age is not None or gender is not None)
        else None,
    )

    con = duckdb.connect(str(db), read_only=True)
    try:
        resp = run_safe_query(con, req)
    finally:
        con.close()

    typer.echo(json.dumps(resp.model_dump(), indent=2))
    if not resp.allowed:
        raise typer.Exit(code=2)


@app.command()
def serve(
    db: Path = typer.Option(DEFAULT_DB_PATH, "--db", help="Path to de-identified DuckDB database."),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host."),
    port: int = typer.Option(8000, "--port", help="Bind port."),
) -> None:
    """Start the FastAPI backend server."""
    os.environ["PARDA_DB_PATH"] = str(db)
    uvicorn.run("parda.api:create_app", factory=True, host=host, port=port, reload=False)


@app.command()
def demo(
    data: Path = typer.Option(
        DEFAULT_DATA_DIR,
        "--data",
        help="Path to clinical CSV folder.",
    ),
    db: Path = typer.Option(
        DEFAULT_DB_PATH,
        "--db",
        help="DuckDB database path to build/query.",
    ),
) -> None:
    """Run an end-to-end demo: research answer via Query API, standalone Pandas verify, and refusal check."""
    typer.secho("=== 1. Running Pipeline (Offline, No Credentials) ===", bold=True)
    report = run_pipeline(data_dir=data, db_path=db, verify_pandas=True)
    res = report["research"]
    typer.echo(f"Question: {res['question']}")
    typer.secho(f"DuckDB Query API Answer: {res['answer_count']}", fg=typer.colors.GREEN, bold=True)
    typer.echo(f"Standalone Pandas Check: {report['pandas_verification']['pandas_final_answer']}")
    typer.echo("Safe Cohort Funnel:")
    for step in res["funnel"]:
        val = "SUPPRESSED" if step["suppressed"] else f"{step['count']:,}"
        typer.echo(f"  Stage {step['stage']}: {step['label']} -> {val}")

    typer.secho("\n=== 2. Safe Query vs Refused Single-Patient Query ===", bold=True)
    con = duckdb.connect(str(db), read_only=True)
    try:
        ok = run_safe_query(con, CohortQueryRequest(diagnosis=DiagnosisFilter(code="44054006")))
        typer.echo(f"Query SNOMED 44054006 (Diabetes): allowed={ok.allowed}, count={ok.patient_count}")

        bad = run_safe_query(con, CohortQueryRequest(drug=DrugFilter(generic_name="canagliflozin")))
        typer.echo(f"Query single-patient drug (canagliflozin): allowed={bad.allowed}, count={bad.patient_count}, reason={bad.refusal_reason}")
    finally:
        con.close()


if __name__ == "__main__":
    app()
