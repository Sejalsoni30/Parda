"""Phase 3: Clinical data normalization (dates, generic drugs, units, duplicates, known patients)."""

from __future__ import annotations

import re
from typing import Any

import duckdb

# Brand-only medication names in Synthea/RxNorm that do not contain the generic ingredient.
BRAND_ONLY_TO_GENERIC: dict[str, str] = {
    "camila": "norethindrone",
    "errin": "norethindrone",
    "jolivette": "norethindrone",
    "estrostep fe": "norethindrone acetate / ethinyl estradiol / ferrous fumarate",
    "kyleena": "levonorgestrel",
    "liletta": "levonorgestrel",
    "mirena": "levonorgestrel",
    "levora": "levonorgestrel / ethinyl estradiol",
    "seasonique": "levonorgestrel / ethinyl estradiol",
    "natazia": "estradiol valerate / dienogest",
    "norinyl": "norethindrone / mestranol",
    "nuvaring": "etonogestrel / ethinyl estradiol",
    "ortho tri-cyclen": "norgestimate / ethinyl estradiol",
    "trinessa": "norgestimate / ethinyl estradiol",
    "verzenio": "abemaciclib",
    "yaz": "drospirenone / ethinyl estradiol",
}

# Canonical target unit per LOINC code (observed from Phase 1 + PDF spec for 4548-4).
CANONICAL_LOINC_UNITS: dict[str, str] = {
    "4548-4": "%",
    "33914-3": "mL/min/{1.73_m2}",
    "1742-6": "U/L",
    "1920-8": "U/L",
    "6768-6": "U/L",
    "10834-0": "g/dL",
    "2339-0": "mg/dL",
    "2345-7": "mg/dL",
    "2160-0": "mg/dL",
    "718-7": "g/dL",
}

# Explicit safe unit conversion functions: (LOINC_CODE, source_unit) -> (target_unit, factor, offset)
# target_value = source_value * factor + offset
UNIT_CONVERSIONS: dict[tuple[str, str], tuple[str, float, float]] = {
    ("4548-4", "mmol/mol"): ("%", 0.09148, 2.152),
    ("1742-6", "[iU]/L"): ("U/L", 1.0, 0.0),
    ("1920-8", "[iU]/L"): ("U/L", 1.0, 0.0),
    ("6768-6", "[iU]/L"): ("U/L", 1.0, 0.0),
    ("33914-3", "mL/min"): ("mL/min/{1.73_m2}", 1.0, 0.0),
    ("10834-0", "g/L"): ("g/dL", 0.1, 0.0),
}

_DOSAGE_FORMS = (
    "extended release oral tablet",
    "extended release oral capsule",
    "delayed release oral capsule",
    "delayed release oral tablet",
    "chewable tablet",
    "oral tablet",
    "oral capsule",
    "oral solution",
    "oral suspension",
    "injectable solution",
    "injectable suspension",
    "prefilled syringe",
    "pen injector",
    "auto-injector",
    "metered dose inhaler",
    "dry powder inhaler",
    "inhalant solution",
    "inhalation solution",
    "mucosal spray",
    "topical cream",
    "transdermal system",
    "transdermal patch",
    "vaginal ring",
    "intrauterine system",
    "drug implant",
    "injection",
)

_SALT_SUFFIXES = {
    "hydrochloride",
    "hydrocholoride",  # Typo present in Synthea's Amiodarone entry
    "hydrobromide",
    "acetate",
    "bitartrate",
    "succinate",
    "maleate",
    "tartrate",
    "mesylate",
    "besylate",
    "monohydrate",
    "propionate",
    "fumarate",
    "citrate",
    "bromide",
    "valerate",
    "sulfate",
}

_KEEP_SALT_COMPOUNDS = {
    "sodium chloride",
    "calcium carbonate",
    "ferrous sulfate",
}


def _clean_single_ingredient(part: str) -> str:
    text = part.strip().lower()
    # Strip leading pack/volume/NDA/release modifiers
    text = re.sub(r"\babuse-deterrent\b", "", text)
    text = re.sub(r"\bnda\d+\b", "", text)
    text = re.sub(r"^\s*\d+(?:\.\d+)?\s*(?:hr|ml|actuat)\b\s*", "", text)
    text = re.sub(r"^\s*\d+(?:\.\d+)?\s*(?:hr|ml|actuat)\b\s*", "", text)
    text = re.sub(r"\b\d+\s+day\s+pack\b", "", text)

    # Remove strength expressions like "500 mg", "0.4 mg/actuat", "70 unt/ml", "0.12/0.015 mg per 24hr"
    text = re.sub(
        r"\b\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)?\s*"
        r"(?:mg|mcg|g|ml|l|unt|actuat|meq|%)"
        r"(?:\s*(?:/|per)\s*(?:\d+\s*)?(?:ml|hr|actuat|24hr|l))*\b",
        "",
        text,
    )
    text = re.sub(r"\b\d+(?:\.\d+)?\s*hr\b", "", text)

    for form in _DOSAGE_FORMS:
        text = re.sub(rf"\b{re.escape(form)}\b", "", text)

    # Remove formulation modifiers observed in Phase 1
    text = re.sub(r"\b(?:macrocrystals|modified|porcine|human\s+isophane|isophane)\b", "", text)
    text = re.sub(r"\s+", " ", text).strip(" ,;-/")

    if text in _KEEP_SALT_COMPOUNDS:
        return text

    # Strip trailing pharmaceutical salt words unless the drug itself is a simple salt compound
    tokens = text.split()
    while len(tokens) > 1 and (
        tokens[-1] in _SALT_SUFFIXES
        or tokens[-1] in {"sodium", "potassium"}
    ):
        tokens.pop()

    cleaned = " ".join(tokens).strip()
    if cleaned in ("insulin", "regular insulin human", "insulin human"):
        return "insulin human"
    return cleaned


def extract_generic_drug_name(description: str) -> str:
    """Normalize an RxNorm medication description into lowercase generic ingredient name(s)."""
    if not description or not description.strip():
        return ""

    raw = re.sub(r"\s+", " ", description.strip())

    # Special pattern: "Brand (Generic)" -> use parenthesized generic
    paren_match = re.match(r"^[^()]+\(([^()]+)\)\s*$", raw)
    if paren_match:
        raw = paren_match.group(1).strip()

    # Strip bracketed brand tags even when adjacent without space, e.g. "Carbamazepine[Tegretol]"
    no_brands = re.sub(r"\s*\[[^\]]*\]", "", raw).strip()

    # Match brand-only products upfront (e.g. "NuvaRing ...", "Levora ...", "Yaz ...")
    lowered = no_brands.lower()
    for brand, generic in BRAND_ONLY_TO_GENERIC.items():
        if lowered == brand or lowered.startswith(f"{brand} "):
            return generic

    # Remove dosage unit slashes and numeric ratio slashes (e.g. "0.15/30", "MG/ML") before splitting ingredients
    protected = re.sub(
        r"\b\d+(?:\.\d+)?/\d+(?:\.\d+)?(?:\s*(?:mg|mcg|g|ml|l|unt|actuat|meq|%)(?:\s*(?:/|per)\s*(?:\d+\s*)?(?:ml|hr|actuat|24hr|l))*)?",
        " ",
        no_brands,
        flags=re.IGNORECASE,
    )
    protected = re.sub(
        r"(\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|l|unt|actuat|meq|%)\s*/\s*(?:ml|hr|actuat|24hr|l)\b)",
        " ",
        protected,
        flags=re.IGNORECASE,
    )
    parts = [p for p in re.split(r"\s*/\s*", protected) if p.strip()]
    ingredients = [_clean_single_ingredient(p) for p in parts]
    ingredients = [ing for ing in ingredients if ing]

    seen: list[str] = []
    for ing in ingredients:
        if ing not in seen:
            seen.append(ing)
    return " / ".join(seen)


def _sentinel_to_null(expr: str) -> str:
    return (
        f"CASE WHEN {expr} IS NULL OR TRIM({expr}) = '' "
        f"OR LOWER(TRIM({expr})) IN ('null', 'na', 'n/a', 'none', 'nan') "
        f"THEN NULL ELSE TRIM({expr}) END"
    )


def normalize_tables(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Apply Phase 3 normalization rules and log removed rows with non-identifying reasons."""
    rules_affected: dict[str, int] = {}

    # 1. Patients: extract written calendar dates and trim strings
    ts_pat_birth = con.execute(
        "SELECT COUNT(*) FROM raw_patients WHERE BIRTHDATE LIKE '%T%'"
    ).fetchone()[0]
    ts_pat_death = con.execute(
        "SELECT COUNT(*) FROM raw_patients WHERE DEATHDATE IS NOT NULL AND DEATHDATE LIKE '%T%'"
    ).fetchone()[0]

    con.execute(
        f"""
        CREATE OR REPLACE TABLE norm_patients AS
        SELECT
            TRIM(Id) AS patient_id,
            TRY_CAST(substr(TRIM(BIRTHDATE), 1, 10) AS DATE) AS birth_date,
            CASE
                WHEN {_sentinel_to_null('DEATHDATE')} IS NULL THEN NULL
                ELSE TRY_CAST(substr(TRIM(DEATHDATE), 1, 10) AS DATE)
            END AS death_date,
            {_sentinel_to_null('SSN')} AS ssn,
            {_sentinel_to_null('DRIVERS')} AS drivers,
            {_sentinel_to_null('PASSPORT')} AS passport,
            {_sentinel_to_null('PREFIX')} AS prefix,
            {_sentinel_to_null('FIRST')} AS first_name,
            {_sentinel_to_null('LAST')} AS last_name,
            {_sentinel_to_null('SUFFIX')} AS suffix,
            {_sentinel_to_null('MAIDEN')} AS maiden_name,
            {_sentinel_to_null('MARITAL')} AS marital,
            {_sentinel_to_null('RACE')} AS race,
            {_sentinel_to_null('ETHNICITY')} AS ethnicity,
            {_sentinel_to_null('GENDER')} AS gender,
            {_sentinel_to_null('BIRTHPLACE')} AS birthplace,
            {_sentinel_to_null('ADDRESS')} AS address,
            {_sentinel_to_null('CITY')} AS city,
            {_sentinel_to_null('STATE')} AS state,
            {_sentinel_to_null('COUNTY')} AS county,
            {_sentinel_to_null('ZIP')} AS zip,
            TRY_CAST(LAT AS DOUBLE) AS lat,
            TRY_CAST(LON AS DOUBLE) AS lon,
            TRY_CAST(HEALTHCARE_EXPENSES AS DOUBLE) AS healthcare_expenses,
            TRY_CAST(HEALTHCARE_COVERAGE AS DOUBLE) AS healthcare_coverage
        FROM raw_patients
        """
    )

    # 2. Known-patients check + pre-birth check for conditions, medications, observations
    unknown_counts: dict[str, int] = {}
    prebirth_counts: dict[str, int] = {}

    for tname, date_col in [
        ("conditions", "START"),
        ("medications", "START"),
        ("observations", "DATE"),
    ]:
        con.execute(
            f"""
            CREATE OR REPLACE TEMP TABLE ref_checked_{tname} AS
            SELECT
                r.*,
                p.patient_id IS NOT NULL AS _known_patient,
                CASE
                    WHEN p.patient_id IS NOT NULL
                         AND TRY_CAST(substr(TRIM(r.{date_col}), 1, 10) AS DATE) < p.birth_date
                    THEN TRUE ELSE FALSE
                END AS _before_birth
            FROM raw_{tname} r
            LEFT JOIN norm_patients p ON TRIM(r.PATIENT) = p.patient_id
            """
        )

        con.execute(
            f"""
            INSERT INTO rejected_rows (stage, source_table, source_file, source_row_num, reason, detail)
            SELECT
                'normalize',
                '{tname}',
                '{tname}.csv',
                _row_num,
                CASE WHEN NOT _known_patient THEN 'unknown_patient' ELSE 'impossible_date' END,
                CASE
                    WHEN NOT _known_patient THEN 'PATIENT does not exist in patients.csv'
                    ELSE '{date_col} date precedes patient BIRTHDATE'
                END
            FROM ref_checked_{tname}
            WHERE NOT _known_patient OR _before_birth
            """
        )

        unk, preb = con.execute(
            f"""
            SELECT
                COUNT(*) FILTER (WHERE NOT _known_patient),
                COUNT(*) FILTER (WHERE _known_patient AND _before_birth)
            FROM ref_checked_{tname}
            """
        ).fetchone()
        unknown_counts[tname] = unk
        prebirth_counts[tname] = preb

        con.execute(
            f"""
            CREATE OR REPLACE TEMP TABLE valid_ref_{tname} AS
            SELECT * EXCLUDE (_known_patient, _before_birth)
            FROM ref_checked_{tname}
            WHERE _known_patient AND NOT _before_birth
            """
        )
        con.execute(f"DROP TABLE IF EXISTS ref_checked_{tname}")

    rules_affected["unknown_patient_rows_removed"] = sum(unknown_counts.values())
    rules_affected["pre_birth_event_rows_removed"] = sum(prebirth_counts.values())

    # 3. Exact deduplication (excluding _row_num) across conditions, medications, observations
    dup_counts: dict[str, int] = {}
    for tname, cols in [
        ("conditions", ["START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"]),
        (
            "medications",
            [
                "START", "STOP", "PATIENT", "PAYER", "ENCOUNTER", "CODE", "DESCRIPTION",
                "BASE_COST", "PAYER_COVERAGE", "DISPENSES", "TOTALCOST", "REASONCODE", "REASONDESCRIPTION",
            ],
        ),
        ("observations", ["DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"]),
    ]:
        part_expr = ", ".join(f"COALESCE(TRIM({c}), '')" for c in cols)
        con.execute(
            f"""
            CREATE OR REPLACE TEMP TABLE deduped_{tname} AS
            SELECT
                *,
                row_number() OVER (PARTITION BY {part_expr} ORDER BY _row_num) AS _dup_seq
            FROM valid_ref_{tname}
            """
        )
        con.execute(
            f"""
            INSERT INTO rejected_rows (stage, source_table, source_file, source_row_num, reason, detail)
            SELECT 'normalize', '{tname}', '{tname}.csv', _row_num, 'duplicate_row', 'Exact duplicate row in {tname}.csv'
            FROM deduped_{tname}
            WHERE _dup_seq > 1
            """
        )
        dups = con.execute(f"SELECT COUNT(*) FROM deduped_{tname} WHERE _dup_seq > 1").fetchone()[0]
        dup_counts[tname] = dups

        con.execute(
            f"""
            CREATE OR REPLACE TEMP TABLE clean_src_{tname} AS
            SELECT * EXCLUDE (_dup_seq)
            FROM deduped_{tname}
            WHERE _dup_seq = 1
            """
        )
        con.execute(f"DROP TABLE IF EXISTS deduped_{tname}")
        con.execute(f"DROP TABLE IF EXISTS valid_ref_{tname}")

    rules_affected["exact_duplicate_rows_removed"] = sum(dup_counts.values())

    # 4. Calendar date normalization (written YYYY-MM-DD prefix, no timezone shift)
    ts_cond = con.execute(
        "SELECT COUNT(*) FROM clean_src_conditions WHERE START LIKE '%T%' OR (STOP IS NOT NULL AND STOP LIKE '%T%')"
    ).fetchone()[0]
    ts_med = con.execute(
        "SELECT COUNT(*) FROM clean_src_medications WHERE START LIKE '%T%' OR (STOP IS NOT NULL AND STOP LIKE '%T%')"
    ).fetchone()[0]
    ts_obs = con.execute(
        "SELECT COUNT(*) FROM clean_src_observations WHERE DATE LIKE '%T%'"
    ).fetchone()[0]
    rules_affected["calendar_dates_extracted_from_timestamps"] = ts_pat_birth + ts_pat_death + ts_cond + ts_med + ts_obs

    # 5. Conditions normalized table
    con.execute(
        f"""
        CREATE OR REPLACE TABLE norm_conditions AS
        SELECT
            TRIM(PATIENT) AS patient_id,
            {_sentinel_to_null('ENCOUNTER')} AS encounter_id,
            TRIM(CODE) AS code,
            TRIM(DESCRIPTION) AS description,
            TRY_CAST(substr(TRIM(START), 1, 10) AS DATE) AS start_date,
            CASE
                WHEN {_sentinel_to_null('STOP')} IS NULL THEN NULL
                ELSE TRY_CAST(substr(TRIM(STOP), 1, 10) AS DATE)
            END AS stop_date
        FROM clean_src_conditions
        """
    )
    con.execute("DROP TABLE IF EXISTS clean_src_conditions")

    # 6. Medications normalized table with generic drug names
    distinct_descs = con.execute(
        "SELECT DISTINCT TRIM(DESCRIPTION) FROM clean_src_medications"
    ).fetchall()
    drug_map_rows = [(d[0], extract_generic_drug_name(d[0])) for d in distinct_descs]
    con.execute("CREATE OR REPLACE TEMP TABLE drug_name_map (raw_desc VARCHAR, generic_name VARCHAR)")
    con.executemany("INSERT INTO drug_name_map VALUES (?, ?)", drug_map_rows)

    con.execute(
        f"""
        CREATE OR REPLACE TABLE norm_medications AS
        SELECT
            TRIM(m.PATIENT) AS patient_id,
            {_sentinel_to_null('m.ENCOUNTER')} AS encounter_id,
            {_sentinel_to_null('m.PAYER')} AS payer_id,
            TRIM(m.CODE) AS code,
            TRIM(m.DESCRIPTION) AS raw_description,
            d.generic_name AS generic_name,
            TRY_CAST(substr(TRIM(m.START), 1, 10) AS DATE) AS start_date,
            CASE
                WHEN {_sentinel_to_null('m.STOP')} IS NULL THEN NULL
                ELSE TRY_CAST(substr(TRIM(m.STOP), 1, 10) AS DATE)
            END AS stop_date,
            TRY_CAST(m.BASE_COST AS DOUBLE) AS base_cost,
            TRY_CAST(m.PAYER_COVERAGE AS DOUBLE) AS payer_coverage,
            TRY_CAST(m.DISPENSES AS BIGINT) AS dispenses,
            TRY_CAST(m.TOTALCOST AS DOUBLE) AS total_cost,
            {_sentinel_to_null('m.REASONCODE')} AS reason_code,
            {_sentinel_to_null('m.REASONDESCRIPTION')} AS reason_description
        FROM clean_src_medications m
        JOIN drug_name_map d ON TRIM(m.DESCRIPTION) = d.raw_desc
        """
    )
    meds_generic_changed = con.execute(
        "SELECT COUNT(*) FROM norm_medications WHERE lower(raw_description) <> generic_name"
    ).fetchone()[0]
    rules_affected["medication_rows_normalized_to_generic"] = meds_generic_changed
    con.execute("DROP TABLE IF EXISTS drug_name_map")
    con.execute("DROP TABLE IF EXISTS clean_src_medications")

    # 7. Observations sentinel cleanup + one canonical unit per lab test + canonical description
    sentinel_units_cleaned = con.execute(
        "SELECT COUNT(*) FROM clean_src_observations WHERE UNITS IS NOT NULL AND LOWER(TRIM(UNITS)) IN ('null', 'na', 'n/a', 'none', 'nan')"
    ).fetchone()[0]
    rules_affected["observation_sentinel_units_nulled"] = sentinel_units_cleaned

    # Determine canonical unit per numeric LOINC code (explicit rules first, then dominant observed unit)
    observed_units = con.execute(
        """
        SELECT TRIM(CODE) AS code, TRIM(UNITS) AS unit, COUNT(*) AS cnt
        FROM clean_src_observations
        WHERE LOWER(TRIM(TYPE)) = 'numeric'
        GROUP BY 1, 2
        ORDER BY 1, cnt DESC, unit
        """
    ).fetchall()
    canonical_for_code: dict[str, str] = dict(CANONICAL_LOINC_UNITS)
    for code, unit, _ in observed_units:
        if code not in canonical_for_code:
            canonical_for_code[code] = unit

    # Build explicit unit-resolution map for every observed (CODE, UNITS) pair
    distinct_code_units = con.execute(
        """
        SELECT DISTINCT TRIM(CODE) AS code, LOWER(TRIM(TYPE)) AS obs_type, TRIM(UNITS) AS unit
        FROM clean_src_observations
        """
    ).fetchall()

    unit_rule_rows: list[tuple[str, str, str, str | None, float, float, bool, str | None]] = []
    for code, obs_type, unit in distinct_code_units:
        if obs_type != "numeric":
            norm_u = None if (unit is None or unit.lower() in ("null", "na", "n/a", "none", "nan", "")) else unit
            unit_rule_rows.append((code, obs_type, unit or "", norm_u, 1.0, 0.0, False, None))
            continue

        expected_unit = canonical_for_code[code]
        if unit == expected_unit:
            unit_rule_rows.append((code, obs_type, unit, expected_unit, 1.0, 0.0, False, None))
        elif (code, unit) in UNIT_CONVERSIONS:
            target_u, factor, offset = UNIT_CONVERSIONS[(code, unit)]
            unit_rule_rows.append((code, obs_type, unit, target_u, factor, offset, False, None))
        else:
            unit_rule_rows.append(
                (
                    code,
                    obs_type,
                    unit or "",
                    expected_unit,
                    1.0,
                    0.0,
                    True,
                    f"Incompatible unit '{unit}' for LOINC {code}; expected '{expected_unit}'",
                )
            )

    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE unit_rules (
            code VARCHAR,
            obs_type VARCHAR,
            raw_unit VARCHAR,
            target_unit VARCHAR,
            factor DOUBLE,
            offset_val DOUBLE,
            reject_flag BOOLEAN,
            reject_detail VARCHAR
        )
        """
    )
    con.executemany("INSERT INTO unit_rules VALUES (?, ?, ?, ?, ?, ?, ?, ?)", unit_rule_rows)

    # Canonical description per LOINC code (most frequent description)
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE loinc_desc_map AS
        SELECT code, description AS canonical_description
        FROM (
            SELECT
                TRIM(CODE) AS code,
                TRIM(DESCRIPTION) AS description,
                COUNT(*) AS cnt,
                row_number() OVER (PARTITION BY TRIM(CODE) ORDER BY COUNT(*) DESC, TRIM(DESCRIPTION)) AS rn
            FROM clean_src_observations
            GROUP BY 1, 2
        )
        WHERE rn = 1
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE obs_unit_checked AS
        SELECT
            o.*,
            ur.target_unit,
            ur.factor,
            ur.offset_val,
            ur.reject_flag,
            ur.reject_detail,
            ld.canonical_description
        FROM clean_src_observations o
        JOIN unit_rules ur
          ON TRIM(o.CODE) = ur.code
         AND LOWER(TRIM(o.TYPE)) = ur.obs_type
         AND COALESCE(TRIM(o.UNITS), '') = ur.raw_unit
        JOIN loinc_desc_map ld ON TRIM(o.CODE) = ld.code
        """
    )

    con.execute(
        """
        INSERT INTO rejected_rows (stage, source_table, source_file, source_row_num, reason, detail)
        SELECT 'normalize', 'observations', 'observations.csv', _row_num, 'wrong_unit', reject_detail
        FROM obs_unit_checked
        WHERE reject_flag
        """
    )

    wrong_unit_cnt, converted_unit_cnt = con.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE reject_flag),
            COUNT(*) FILTER (
                WHERE NOT reject_flag
                  AND LOWER(TRIM(TYPE)) = 'numeric'
                  AND TRIM(UNITS) <> target_unit
            )
        FROM obs_unit_checked
        """
    ).fetchone()
    rules_affected["observation_wrong_unit_rows_rejected"] = wrong_unit_cnt
    rules_affected["observation_unit_standardized_rows"] = converted_unit_cnt

    con.execute(
        f"""
        CREATE OR REPLACE TABLE norm_observations AS
        SELECT
            TRIM(PATIENT) AS patient_id,
            {_sentinel_to_null('ENCOUNTER')} AS encounter_id,
            TRY_CAST(substr(TRIM(DATE), 1, 10) AS DATE) AS obs_date,
            TRIM(CODE) AS code,
            canonical_description AS description,
            LOWER(TRIM(TYPE)) AS value_type,
            CASE
                WHEN LOWER(TRIM(TYPE)) = 'numeric'
                THEN ROUND(TRY_CAST(TRIM(VALUE) AS DOUBLE) * factor + offset_val, 6)
                ELSE NULL
            END AS numeric_value,
            CASE
                WHEN LOWER(TRIM(TYPE)) = 'text' THEN TRIM(VALUE)
                ELSE NULL
            END AS text_value,
            target_unit AS unit
        FROM obs_unit_checked
        WHERE NOT reject_flag
        """
    )

    con.execute("DROP TABLE IF EXISTS obs_unit_checked")
    con.execute("DROP TABLE IF EXISTS unit_rules")
    con.execute("DROP TABLE IF EXISTS loinc_desc_map")
    con.execute("DROP TABLE IF EXISTS clean_src_observations")

    norm_counts = {
        t: con.execute(f"SELECT COUNT(*) FROM norm_{t}").fetchone()[0]
        for t in ("patients", "conditions", "medications", "observations")
    }
    return {
        "normalized_row_counts": norm_counts,
        "rules_affected": rules_affected,
        "unknown_patient_by_table": unknown_counts,
        "pre_birth_by_table": prebirth_counts,
        "exact_duplicates_by_table": dup_counts,
    }
