# Parda — "Answers, not identities."

A privacy-first clinical data pipeline and safe aggregate query platform built in Python, DuckDB, FastAPI, and Typer.

## Core Guarantees
- **Audit-logged ingestion:** Every rejected or deduplicated row is recorded in `rejected_rows` with stage, source table, 1-based row number, and reason—**never patient IDs, names, SSNs, or addresses**.
- **Deterministic normalization:** Calendar dates (`YYYY-MM-DD`) are extracted strictly as written without timezone shifting; medication descriptions map to lowercase generic ingredients; lab measurements enforce one canonical unit per LOINC code; orphan records (`unknown_patient`) and exact duplicate rows are removed and logged.
- **De-identification:** Original patient, encounter, and payer IDs are replaced with keyed HMAC-SHA256 surrogate IDs (`PARDA_HMAC_KEY` env var, or ephemeral cryptographic random key if omitted). Names, SSNs, driver's licenses, passports, street addresses, cities, ZIPs, birthplaces, and GPS coordinates are dropped. Ages are computed **before** applying a deterministic per-patient date shift across all four tables.
- **Safe aggregate query API:** Structured filters only—no raw SQL, no record-level responses. Any result with matching count `< 10` or complement `(total - count) < 10` is refused without revealing the suppressed count.
- **Offline CLI:** Works completely offline without Firebase, internet access, or stored secrets.

## Setup (Pinned Versions)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Optional environment variable (for reproducible surrogate IDs across runs):
```powershell
$env:PARDA_HMAC_KEY = "your-local-32-byte-secret"
```

## Run the Pipeline (One Command)

```powershell
python -m parda run --data data\coherent-clinical-data-csv
```

Other CLI commands:
```powershell
# Safe CLI cohort query
python -m parda query --dx-code 44054006
python -m parda query --drug canagliflozin

# End-to-end demo summary
python -m parda demo --data data\coherent-clinical-data-csv

# Start FastAPI server
python -m parda serve --port 8000
```

## Run Tests

```powershell
pytest -v
```

## Repository Hygiene
- Raw CSVs, `.duckdb` files, `.env` secrets, and Firebase service account JSONs are excluded in `.gitignore`.
- Never commit clinical datasets or secrets.
