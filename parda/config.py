"""Shared constants, schemas, and runtime configuration for Parda."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

MIN_COHORT_SIZE: int = 10
MIN_VALID_DATE: str = "1900-01-01"

DEFAULT_DATA_DIR: Path = Path("data/coherent-clinical-data-csv")
DEFAULT_DB_PATH: Path = Path("data/parda.duckdb")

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


def resolve_hmac_key(explicit_key: str | None = None) -> tuple[bytes, str]:
    """Return (key_bytes, source_label) without ever hardcoding a secret."""
    if explicit_key:
        return explicit_key.encode("utf-8"), "explicit"
    env_key = os.environ.get("PARDA_HMAC_KEY")
    if env_key:
        return env_key.encode("utf-8"), "env:PARDA_HMAC_KEY"
    # Ephemeral key for offline/CLI runs when no env var is provided.
    return secrets.token_bytes(32), "ephemeral_random"
