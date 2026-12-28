"""Phase 5 + Phase 9: Privacy-preserving structured query engine (no raw SQL, no record-level data, k>=10)."""

from __future__ import annotations

from typing import Any, Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from parda.config import MIN_COHORT_SIZE
from parda.normalize import CANONICAL_LOINC_UNITS, UNIT_CONVERSIONS
from parda.shield import PardaShield, assert_no_leaks


class DiagnosisFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _has_value(self) -> "DiagnosisFilter":
        if not (self.code and self.code.strip()) and not (self.description and self.description.strip()):
            raise ValueError("DiagnosisFilter requires 'code' or 'description'.")
        return self


class DrugFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generic_name: str | None = None
    code: str | None = None
    min_age_at_first_drug: int | None = Field(default=None, ge=0, le=130)
    max_age_at_first_drug: int | None = Field(default=None, ge=0, le=130)

    @model_validator(mode="after")
    def _validate_drug(self) -> "DrugFilter":
        if not (self.generic_name and self.generic_name.strip()) and not (self.code and self.code.strip()):
            raise ValueError("DrugFilter requires 'generic_name' or 'code'.")
        if (
            self.min_age_at_first_drug is not None
            and self.max_age_at_first_drug is not None
            and self.max_age_at_first_drug < self.min_age_at_first_drug
        ):
            raise ValueError("DrugFilter 'max_age_at_first_drug' must be >= 'min_age_at_first_drug'.")
        return self


class LabFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str | None = None
    description: str | None = None
    op: Literal[">", ">=", "<", "<=", "==", "between"]
    value: float
    value_max: float | None = None
    unit: str | None = None
    later_day_than_first_drug: bool = False

    @model_validator(mode="after")
    def _validate_lab(self) -> "LabFilter":
        if not (self.code and self.code.strip()) and not (self.description and self.description.strip()):
            raise ValueError("LabFilter requires 'code' or 'description'.")
        if self.op == "between" and self.value_max is None:
            raise ValueError("LabFilter with op='between' requires 'value_max'.")
        if self.op == "between" and self.value_max is not None and self.value_max < self.value:
            raise ValueError("LabFilter 'value_max' must be >= 'value'.")
        return self


class DemographicsFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min_age: int | None = Field(default=None, ge=0, le=130)
    max_age: int | None = Field(default=None, ge=0, le=130)
    gender: Literal["M", "F"] | None = None


class CohortQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    diagnosis: DiagnosisFilter | None = None
    drug: DrugFilter | None = None
    lab: LabFilter | None = None
    demographics: DemographicsFilter | None = None

    @model_validator(mode="after")
    def _validate_query(self) -> "CohortQueryRequest":
        if not any([self.diagnosis, self.drug, self.lab, self.demographics]):
            raise ValueError("Provide at least one filter (diagnosis, drug, lab, or demographics).")
        if self.lab and self.lab.later_day_than_first_drug and not self.drug:
            raise ValueError("LabFilter with 'later_day_than_first_drug=True' requires a 'drug' filter.")
        return self


class SafeQueryResponse(BaseModel):
    allowed: bool
    patient_count: int | None
    total_patients: int
    min_cohort_threshold: int = MIN_COHORT_SIZE
    shield_blocked: bool = False
    refusal_reason: str | None = None
    query_summary: dict[str, Any]


def _normalize_lab_threshold(con: duckdb.DuckDBPyConnection, lab: LabFilter) -> tuple[float, float | None, str | None]:
    """Ensure any requested unit matches or safely converts to the test's canonical unit."""
    if not lab.unit:
        return lab.value, lab.value_max, None

    req_unit = lab.unit.strip()
    target_code = lab.code.strip() if lab.code else None
    if not target_code and lab.description:
        row = con.execute(
            "SELECT code FROM private_observations WHERE LOWER(description) = LOWER(?) LIMIT 1",
            [lab.description.strip()],
        ).fetchone()
        if row:
            target_code = row[0]

    if not target_code:
        return lab.value, lab.value_max, req_unit

    canonical = CANONICAL_LOINC_UNITS.get(target_code)
    if canonical is None:
        row = con.execute(
            "SELECT unit FROM private_observations WHERE code = ? AND value_type = 'numeric' LIMIT 1",
            [target_code],
        ).fetchone()
        canonical = row[0] if row else None

    if canonical is None or req_unit == canonical:
        return lab.value, lab.value_max, canonical

    if (target_code, req_unit) in UNIT_CONVERSIONS:
        tgt, factor, offset = UNIT_CONVERSIONS[(target_code, req_unit)]
        v1 = lab.value * factor + offset
        v2 = (lab.value_max * factor + offset) if lab.value_max is not None else None
        return v1, v2, tgt

    raise ValueError(f"Incompatible unit '{req_unit}' for lab {target_code}; canonical unit is '{canonical}'.")


def evaluate_matching_patients(
    con: duckdb.DuckDBPyConnection,
    query: CohortQueryRequest,
) -> tuple[set[str], int]:
    """Compute the internal set of matching surrogate patient_ids using parameterized SQL only."""
    total_patients = con.execute("SELECT COUNT(*) FROM private_patients").fetchone()[0]

    ctes: list[str] = []
    params: list[Any] = []
    joins: list[str] = []

    if query.demographics:
        d = query.demographics
        conds = ["1=1"]
        if d.min_age is not None:
            conds.append("age_years >= ?")
            params.append(d.min_age)
        if d.max_age is not None:
            conds.append("age_years <= ?")
            params.append(d.max_age)
        if d.gender is not None:
            conds.append("gender = ?")
            params.append(d.gender)
        ctes.append(f"demo_pts AS (SELECT patient_id FROM private_patients WHERE {' AND '.join(conds)})")
        joins.append("JOIN demo_pts USING (patient_id)")

    if query.diagnosis:
        dx = query.diagnosis
        conds = []
        if dx.code and dx.code.strip():
            conds.append("code = ?")
            params.append(dx.code.strip())
        if dx.description and dx.description.strip():
            conds.append("LOWER(description) LIKE ?")
            params.append(f"%{dx.description.strip().lower()}%")
        ctes.append(f"dx_pts AS (SELECT DISTINCT patient_id FROM private_conditions WHERE {' AND '.join(conds)})")
        joins.append("JOIN dx_pts USING (patient_id)")

    if query.drug:
        rx = query.drug
        rx_conds = []
        if rx.code and rx.code.strip():
            rx_conds.append("code = ?")
            params.append(rx.code.strip())
        if rx.generic_name and rx.generic_name.strip():
            ing = rx.generic_name.strip().lower()
            if "/" in ing:
                rx_conds.append("LOWER(generic_name) = ?")
                params.append(ing)
            else:
                rx_conds.append(
                    "(LOWER(generic_name) = ? "
                    "OR LOWER(generic_name) LIKE ? "
                    "OR LOWER(generic_name) LIKE ? "
                    "OR LOWER(generic_name) LIKE ?)"
                )
                params.extend([ing, f"{ing} / %", f"% / {ing}", f"% / {ing} / %"])

        age_conds = ["1=1"]
        if rx.min_age_at_first_drug is not None:
            age_conds.append("age_at_first_drug >= ?")
            params.append(rx.min_age_at_first_drug)
        if rx.max_age_at_first_drug is not None:
            age_conds.append("age_at_first_drug <= ?")
            params.append(rx.max_age_at_first_drug)

        ctes.append(
            f"""rx_first AS (
                SELECT
                    patient_id,
                    MIN(start_date) AS first_drug_date,
                    ARG_MIN(age_at_start, start_date) AS age_at_first_drug
                FROM private_medications
                WHERE {' AND '.join(rx_conds)}
                GROUP BY patient_id
            ),
            rx_pts AS (
                SELECT patient_id, first_drug_date
                FROM rx_first
                WHERE {' AND '.join(age_conds)}
            )"""
        )
        joins.append("JOIN rx_pts USING (patient_id)")

    if query.lab:
        lb = query.lab
        val1, val2, canonical_unit = _normalize_lab_threshold(con, lb)
        conds = ["o.value_type = 'numeric'"]
        if lb.code and lb.code.strip():
            conds.append("o.code = ?")
            params.append(lb.code.strip())
        if lb.description and lb.description.strip():
            conds.append("LOWER(o.description) LIKE ?")
            params.append(f"%{lb.description.strip().lower()}%")
        if canonical_unit:
            conds.append("o.unit = ?")
            params.append(canonical_unit)

        if lb.op == "between":
            conds.append("o.numeric_value BETWEEN ? AND ?")
            params.extend([val1, val2])
        else:
            op_sql = "=" if lb.op == "==" else lb.op
            conds.append(f"o.numeric_value {op_sql} ?")
            params.append(val1)

        if lb.later_day_than_first_drug:
            conds.append("o.obs_date > rx_pts.first_drug_date")
            ctes.append(
                f"""lab_pts AS (
                    SELECT DISTINCT o.patient_id
                    FROM private_observations o
                    JOIN rx_pts ON o.patient_id = rx_pts.patient_id
                    WHERE {' AND '.join(conds)}
                )"""
            )
        else:
            ctes.append(
                f"lab_pts AS (SELECT DISTINCT o.patient_id FROM private_observations o WHERE {' AND '.join(conds)})"
            )
        joins.append("JOIN lab_pts USING (patient_id)")

    sql = (
        f"WITH {', '.join(ctes)} "
        f"SELECT p.patient_id FROM private_patients p {' '.join(joins)}"
    )
    matched = {row[0] for row in con.execute(sql, params).fetchall()}
    return matched, total_patients


def check_k_anonymity(count: int, total_patients: int, k: int = MIN_COHORT_SIZE) -> str | None:
    """Return a non-leaking refusal reason if count < k or complement (total - count) < k."""
    complement = total_patients - count
    if count < k or complement < k:
        return (
            f"Query refused: matching patient count or its complement is below "
            f"the privacy threshold (minimum {k} patients)."
        )
    return None


def run_safe_query(
    con: duckdb.DuckDBPyConnection,
    query: CohortQueryRequest,
    shield: PardaShield | None = None,
) -> SafeQueryResponse:
    """Execute a structured cohort count query enforcing k>=10, complement>=10, and optional Parda Shield."""
    matched_ids, total_patients = evaluate_matching_patients(con, query)
    count = len(matched_ids)
    refusal = check_k_anonymity(count, total_patients)

    summary = query.model_dump(exclude_none=True)
    if refusal is not None:
        resp = SafeQueryResponse(
            allowed=False,
            patient_count=None,
            total_patients=total_patients,
            shield_blocked=False,
            refusal_reason=refusal,
            query_summary=summary,
        )
        assert_no_leaks(resp.model_dump())
        return resp

    if shield is not None:
        all_ids = {r[0] for r in con.execute("SELECT patient_id FROM private_patients").fetchall()}
        shield_ok, shield_reason = shield.check_and_record(matched_ids, all_ids)
        if not shield_ok:
            resp = SafeQueryResponse(
                allowed=False,
                patient_count=None,
                total_patients=total_patients,
                shield_blocked=True,
                refusal_reason=shield_reason,
                query_summary=summary,
            )
            assert_no_leaks(resp.model_dump())
            return resp

    resp = SafeQueryResponse(
        allowed=True,
        patient_count=count,
        total_patients=total_patients,
        shield_blocked=False,
        refusal_reason=None,
        query_summary=summary,
    )
    assert_no_leaks(resp.model_dump())
    return resp


def list_safe_filter_catalog(con: duckdb.DuckDBPyConnection) -> dict[str, list[dict[str, Any]]]:
    """Return normalized codes/descriptions/units without exposing individual records or small counts."""
    diagnoses = [
        {"code": code, "description": desc}
        for code, desc in con.execute(
            "SELECT DISTINCT code, description FROM private_conditions ORDER BY description, code"
        ).fetchall()
    ]
    # Split compound generic strings into sorted distinct ingredients plus full generic names
    raw_drugs = [
        name
        for (name,) in con.execute(
            "SELECT DISTINCT generic_name FROM private_medications ORDER BY generic_name"
        ).fetchall()
    ]
    ingredient_set: set[str] = set()
    for name in raw_drugs:
        for part in name.split(" / "):
            cleaned = part.strip()
            if cleaned:
                ingredient_set.add(cleaned)
    drugs = [{"generic_name": ing} for ing in sorted(ingredient_set)]

    labs = [
        {"code": code, "description": desc, "unit": unit}
        for code, desc, unit in con.execute(
            """
            SELECT DISTINCT code, description, unit
            FROM private_observations
            WHERE value_type = 'numeric'
            ORDER BY description, code
            """
        ).fetchall()
    ]
    return {"diagnoses": diagnoses, "drugs": drugs, "labs": labs}
