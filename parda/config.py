"""Shared constants, schemas, and runtime configuration for Parda."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

MIN_COHORT_SIZE: int = 10
MIN_VALID_DATE: str = "1900-01-01"

DEFAULT_DATA_DIR: Path = Path("data/coherent-clinical-data-csv")
DEFAULT_DB_PATH: Path = Path("data/parda.duckdb")
DEFAULT_HMAC_KEY_PATH: Path = Path("data/.parda_hmac_key")

REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "patients": (
        "Id",
        "BIRTHDATE",
        "DEATHDATE",
        "SSN",
        "DRIVERS",
        "PASSPORT",
        "PREFIX",
        "FIRST",
        "LAST",
        "SUFFIX",
        "MAIDEN",
        "MARITAL",
        "RACE",
        "ETHNICITY",
        "GENDER",
        "BIRTHPLACE",
        "ADDRESS",
        "CITY",
        "STATE",
        "COUNTY",
        "ZIP",
        "LAT",
        "LON",
        "HEALTHCARE_EXPENSES",
        "HEALTHCARE_COVERAGE",
    ),
    "conditions": ("START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"),
    "medications": (
        "START",
        "STOP",
        "PATIENT",
        "PAYER",
        "ENCOUNTER",
        "CODE",
        "DESCRIPTION",
        "BASE_COST",
        "PAYER_COVERAGE",
        "DISPENSES",
        "TOTALCOST",
        "REASONCODE",
        "REASONDESCRIPTION",
    ),
    "observations": (
        "DATE",
        "PATIENT",
        "ENCOUNTER",
        "CODE",
        "DESCRIPTION",
        "VALUE",
        "UNITS",
        "TYPE",
    ),
}


def resolve_hmac_key(
    explicit_key: str | None = None,
    key_file: Path | None = None,
) -> tuple[bytes, str]:
    """
    Resolve the HMAC secret key without hardcoding secrets:
    1) explicit_key if passed,
    2) PARDA_HMAC_KEY environment variable if set,
    3) generate/reuse a random key stored in a gitignored file.
    """
    if explicit_key:
        return explicit_key.encode("utf-8"), "explicit"

    env_key = os.environ.get("PARDA_HMAC_KEY")
    if env_key:
        return env_key.encode("utf-8"), "env:PARDA_HMAC_KEY"

    target = key_file or DEFAULT_HMAC_KEY_PATH
    if target.is_file():
        existing = target.read_text(encoding="utf-8").strip()
        if existing:
            return existing.encode("utf-8"), f"key_file:{target.name}"

    target.parent.mkdir(parents=True, exist_ok=True)
    generated = secrets.token_hex(32)
    target.write_text(generated, encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return generated.encode("utf-8"), f"generated_key_file:{target.name}"
