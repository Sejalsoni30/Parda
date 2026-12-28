"""Phase 2: CSV ingestion into DuckDB with non-identifying rejection logging."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from parda.config import MIN_VALID_DATE, REQUIRED_COLUMNS

# Matches YYYY-MM-DD or ISO-8601 timestamp with valid HH:MM:SS and optional offset/Z.
ISO_DATE_OR_TS_REGEX = (
    r"^\d{4}-\d{2}-\d{2}"
    r"(?:$|T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):?[0-5]\d)?$)"
)


def validate_data_folder(data_dir: Path) -> dict[str, Path]:
    """Verify that the folder exists and contains all four CSVs with expected headers."""
    if not data_dir.exists() or not data_dir.is_dir():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")

    paths: dict[str, Path] = {}
    for table, required_cols in REQUIRED_COLUMNS.items():
        csv_path = data_dir / f"{table}.csv"
        if not csv_path.is_file():
            raise FileNotFoundError(f"Missing required file: {csv_path}")

        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, None)

        if header is None:
            raise ValueError(f"CSV file is empty (no header): {csv_path}")

        missing_cols = [col for col in required_cols if col not in header]
        if missing_cols:
            raise ValueError(
                f"CSV {csv_path.name} missing required columns: {', '.join(missing_cols)}"
            )
        paths[table] = csv_path

    return paths


def _blank(expr: str) -> str:
    return f"({expr} IS NULL OR TRIM({expr}) = '')"


def _valid_date_expr(expr: str) -> str:
    return (
        f"(regexp_matches(TRIM({expr}), '{ISO_DATE_OR_TS_REGEX}') "
        f"AND TRY_CAST(substr(TRIM({expr}), 1, 10) AS DATE) IS NOT NULL)"
    )


def _parsed_date(expr: str) -> str:
    return f"TRY_CAST(substr(TRIM({expr}), 1, 10) AS DATE)"


def _split_table_with_audit(
    con: duckdb.DuckDBPyConnection,
    table_name: str,
    csv_path: Path,
    reason_cases: list[tuple[str, str, str]],
) -> dict[str, Any]:
    """Load one CSV into stg_<table>, log failures to rejected_rows, keep valid rows in raw_<table>."""
    escaped_path = csv_path.resolve().as_posix().replace("'", "''")
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE stg_{table_name} AS
        SELECT
            row_number() OVER () AS _row_num,
            *
        FROM read_csv(
            '{escaped_path}',
            header=true,
            all_varchar=true,
            strict_mode=false,
            null_padding=true,
            nullstr=''
        )
        """
    )

    reason_sql = "\n            ".join(
        f"WHEN {cond} THEN '{reason}'" for cond, reason, _ in reason_cases
    )
    detail_sql = "\n            ".join(
        f"WHEN {cond} THEN '{detail}'" for cond, _, detail in reason_cases
    )

    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE checked_{table_name} AS
        SELECT
            *,
            CASE
                {reason_sql}
                ELSE NULL
            END AS _reject_reason,
            CASE
                {detail_sql}
                ELSE NULL
            END AS _reject_detail
        FROM stg_{table_name}
        """
    )

    con.execute(
        f"""
        INSERT INTO rejected_rows (stage, source_table, source_file, source_row_num, reason, detail)
        SELECT 'ingest', '{table_name}', '{table_name}.csv', _row_num, _reject_reason, _reject_detail
        FROM checked_{table_name}
        WHERE _reject_reason IS NOT NULL
        """
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE raw_{table_name} AS
        SELECT * EXCLUDE (_reject_reason, _reject_detail)
        FROM checked_{table_name}
        WHERE _reject_reason IS NULL
        """
    )

    con.execute(f"DROP TABLE IF EXISTS checked_{table_name}")
    con.execute(f"DROP TABLE IF EXISTS stg_{table_name}")

    total = con.execute(
        f"""
        SELECT
            (SELECT COUNT(*) FROM raw_{table_name})
            + (SELECT COUNT(*) FROM rejected_rows WHERE stage='ingest' AND source_table='{table_name}')
        """
    ).fetchone()[0]
    loaded = con.execute(f"SELECT COUNT(*) FROM raw_{table_name}").fetchone()[0]
    rejected = total - loaded
    by_reason = con.execute(
        f"""
        SELECT reason, COUNT(*) AS cnt
        FROM rejected_rows
        WHERE stage='ingest' AND source_table='{table_name}'
        GROUP BY reason
        ORDER BY cnt DESC, reason
        """
    ).fetchall()

    return {
        "total_rows": total,
        "loaded_rows": loaded,
        "rejected_rows": rejected,
        "rejections_by_reason": {r: c for r, c in by_reason},
    }


def ingest_csvs(
    con: duckdb.DuckDBPyConnection,
    data_dir: Path,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    """Ingest all four clinical CSVs into DuckDB raw tables and log every rejected row."""
    csv_paths = validate_data_folder(data_dir)
    max_date = (as_of_date or date.today()).isoformat()

    con.execute(
        """
        CREATE OR REPLACE TABLE rejected_rows (
            stage VARCHAR,
            source_table VARCHAR,
            source_file VARCHAR,
            source_row_num BIGINT,
            reason VARCHAR,
            detail VARCHAR
        )
        """
    )

    # 1. Patients (detect duplicate Id with a window count before splitting)
    p_path = csv_paths["patients"].resolve().as_posix().replace("'", "''")
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE pre_patients AS
        SELECT
            row_number() OVER () AS _row_num,
            *,
            COUNT(*) OVER (
                PARTITION BY TRIM(Id)
                ORDER BY 1
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) AS _id_seq
        FROM read_csv(
            '{p_path}',
            header=true,
            all_varchar=true,
            strict_mode=false,
            null_padding=true,
            nullstr=''
        )
        """
    )
    # Use _row_num ordering in window so duplicate detection is deterministic
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE stg_patients AS
        SELECT
            * EXCLUDE (_id_seq),
            row_number() OVER (PARTITION BY TRIM(Id) ORDER BY _row_num) AS _id_seq
        FROM pre_patients
        """
    )
    con.execute("DROP TABLE IF EXISTS pre_patients")

    pat_cases = [
        (_blank("Id"), "missing_patient_id", "Id column is blank"),
        ("_id_seq > 1", "duplicate_patient_id", "Duplicate Id in patients.csv"),
        (_blank("BIRTHDATE"), "missing_birthdate", "BIRTHDATE is blank"),
        (
            f"NOT {_valid_date_expr('BIRTHDATE')}",
            "invalid_date",
            "BIRTHDATE is not a valid calendar date",
        ),
        (
            f"NOT {_blank('DEATHDATE')} AND NOT {_valid_date_expr('DEATHDATE')}",
            "invalid_date",
            "DEATHDATE is not a valid calendar date",
        ),
        (
            f"{_parsed_date('BIRTHDATE')} < DATE '{MIN_VALID_DATE}' OR {_parsed_date('BIRTHDATE')} > DATE '{max_date}'",
            "impossible_date",
            f"BIRTHDATE outside [{MIN_VALID_DATE}, {max_date}]",
        ),
        (
            f"NOT {_blank('DEATHDATE')} AND ({_parsed_date('DEATHDATE')} < {_parsed_date('BIRTHDATE')} OR {_parsed_date('DEATHDATE')} > DATE '{max_date}')",
            "impossible_date",
            "DEATHDATE before BIRTHDATE or in future",
        ),
    ]
    pat_reason_sql = "\n            ".join(f"WHEN {c} THEN '{r}'" for c, r, _ in pat_cases)
    pat_detail_sql = "\n            ".join(f"WHEN {c} THEN '{d}'" for c, _, d in pat_cases)
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE checked_patients AS
        SELECT *,
            CASE {pat_reason_sql} ELSE NULL END AS _reject_reason,
            CASE {pat_detail_sql} ELSE NULL END AS _reject_detail
        FROM stg_patients
        """
    )
    con.execute(
        """
        INSERT INTO rejected_rows (stage, source_table, source_file, source_row_num, reason, detail)
        SELECT 'ingest', 'patients', 'patients.csv', _row_num, _reject_reason, _reject_detail
        FROM checked_patients WHERE _reject_reason IS NOT NULL
        """
    )
    con.execute(
        """
        CREATE OR REPLACE TABLE raw_patients AS
        SELECT * EXCLUDE (_id_seq, _reject_reason, _reject_detail)
        FROM checked_patients WHERE _reject_reason IS NULL
        """
    )
    con.execute("DROP TABLE IF EXISTS checked_patients")
    con.execute("DROP TABLE IF EXISTS stg_patients")

    pat_loaded = con.execute("SELECT COUNT(*) FROM raw_patients").fetchone()[0]
    pat_rej_rows = con.execute(
        "SELECT reason, COUNT(*) FROM rejected_rows WHERE stage='ingest' AND source_table='patients' GROUP BY reason ORDER BY 2 DESC"
    ).fetchall()
    pat_rejected = sum(c for _, c in pat_rej_rows)

    report: dict[str, Any] = {
        "as_of_date": max_date,
        "tables": {
            "patients": {
                "total_rows": pat_loaded + pat_rejected,
                "loaded_rows": pat_loaded,
                "rejected_rows": pat_rejected,
                "rejections_by_reason": {r: c for r, c in pat_rej_rows},
            }
        },
    }

    # 2. Conditions
    report["tables"]["conditions"] = _split_table_with_audit(
        con,
        "conditions",
        csv_paths["conditions"],
        [
            (_blank("PATIENT"), "missing_patient_ref", "PATIENT reference is blank"),
            (_blank("CODE"), "missing_code", "SNOMED CODE is blank"),
            (_blank("START"), "missing_start_date", "START date is blank"),
            (f"NOT {_valid_date_expr('START')}", "invalid_date", "START is not a valid date"),
            (
                f"NOT {_blank('STOP')} AND NOT {_valid_date_expr('STOP')}",
                "invalid_date",
                "STOP is not a valid date",
            ),
            (
                f"{_parsed_date('START')} < DATE '{MIN_VALID_DATE}' OR {_parsed_date('START')} > DATE '{max_date}'",
                "impossible_date",
                f"START outside [{MIN_VALID_DATE}, {max_date}]",
            ),
            (
                f"NOT {_blank('STOP')} AND ({_parsed_date('STOP')} < DATE '{MIN_VALID_DATE}' OR {_parsed_date('STOP')} > DATE '{max_date}')",
                "impossible_date",
                f"STOP outside [{MIN_VALID_DATE}, {max_date}]",
            ),
            (
                f"NOT {_blank('STOP')} AND {_parsed_date('STOP')} < {_parsed_date('START')}",
                "stop_before_start",
                "STOP calendar date is earlier than START calendar date",
            ),
        ],
    )

    # 3. Medications
    report["tables"]["medications"] = _split_table_with_audit(
        con,
        "medications",
        csv_paths["medications"],
        [
            (_blank("PATIENT"), "missing_patient_ref", "PATIENT reference is blank"),
            (_blank("CODE"), "missing_code", "RxNorm CODE is blank"),
            (_blank("DESCRIPTION"), "missing_description", "Drug DESCRIPTION is blank"),
            (_blank("START"), "missing_start_date", "START timestamp is blank"),
            (f"NOT {_valid_date_expr('START')}", "invalid_date", "START is not a valid date/timestamp"),
            (
                f"NOT {_blank('STOP')} AND NOT {_valid_date_expr('STOP')}",
                "invalid_date",
                "STOP is not a valid date/timestamp",
            ),
            (
                f"{_parsed_date('START')} < DATE '{MIN_VALID_DATE}' OR {_parsed_date('START')} > DATE '{max_date}'",
                "impossible_date",
                f"START outside [{MIN_VALID_DATE}, {max_date}]",
            ),
            (
                f"NOT {_blank('STOP')} AND ({_parsed_date('STOP')} < DATE '{MIN_VALID_DATE}' OR {_parsed_date('STOP')} > DATE '{max_date}')",
                "impossible_date",
                f"STOP outside [{MIN_VALID_DATE}, {max_date}]",
            ),
            (
                f"NOT {_blank('STOP')} AND {_parsed_date('STOP')} < {_parsed_date('START')}",
                "stop_before_start",
                "STOP calendar date is earlier than START calendar date",
            ),
        ],
    )

    # 4. Observations
    num_val = "TRY_CAST(TRIM(VALUE) AS DOUBLE)"
    report["tables"]["observations"] = _split_table_with_audit(
        con,
        "observations",
        csv_paths["observations"],
        [
            (_blank("PATIENT"), "missing_patient_ref", "PATIENT reference is blank"),
            (_blank("CODE"), "missing_code", "LOINC CODE is blank"),
            (_blank("DATE"), "missing_date", "Observation DATE is blank"),
            (f"NOT {_valid_date_expr('DATE')}", "invalid_date", "DATE is not a valid date/timestamp"),
            (
                f"{_parsed_date('DATE')} < DATE '{MIN_VALID_DATE}' OR {_parsed_date('DATE')} > DATE '{max_date}'",
                "impossible_date",
                f"DATE outside [{MIN_VALID_DATE}, {max_date}]",
            ),
            (_blank("VALUE"), "missing_value", "Observation VALUE is blank"),
            (
                f"LOWER(TRIM(COALESCE(TYPE, ''))) = 'numeric' AND ({num_val} IS NULL OR ISNAN({num_val}) OR ISINF({num_val}))",
                "non_numeric_value",
                "TYPE is numeric but VALUE is not a finite number",
            ),
            (
                "LOWER(TRIM(COALESCE(TYPE, ''))) = 'numeric' AND (UNITS IS NULL OR TRIM(UNITS) = '' OR LOWER(TRIM(UNITS)) IN ('null', 'na', 'n/a', 'none'))",
                "missing_unit_for_numeric",
                "Numeric observation is missing a valid UNITS string",
            ),
        ],
    )

    report["total_rejected_rows"] = sum(t["rejected_rows"] for t in report["tables"].values())
    return report
