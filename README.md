# Parda — "Answers, not identities."

A privacy-first, offline-capable clinical data pipeline and safe aggregate query platform built with Python, DuckDB, FastAPI, Typer, and React + Vite.

## Core Guarantees
- **Audit-logged ingestion:** Every rejected or deduplicated row is logged in `rejected_rows` with stage, source CSV filename, 1-based row number, and reason—**never patient IDs, names, SSNs, or addresses**.
- **Deterministic normalization:** Written `YYYY-MM-DD` calendar dates are preserved without timezone shifting; medication descriptions map to lowercase generic ingredients; lab tests enforce one canonical unit per LOINC code; orphan records (`unknown_patient`) and exact duplicate rows are removed and logged.
- **De-identification:** Original patient, encounter, and payer IDs are replaced with keyed HMAC-SHA256 surrogate IDs (`PT_...`, `ENC_...`, `PAY_...`). If `PARDA_HMAC_KEY` is unset, Parda generates and reuses a random 32-byte hex key inside gitignored `data/.parda_hmac_key`. Direct and geographic PII columns (`SSN`, `DRIVERS`, `PASSPORT`, names, `ADDRESS`, `CITY`, `COUNTY`, `ZIP`, `LAT`, `LON`, `BIRTHPLACE`) are dropped. Ages are computed **before** applying a deterministic per-patient date shift across all four tables.
- **Safe aggregate query API & Parda Shield:** Structured filters only (`diagnosis`, `drug` by ingredient + `min_age_at_first_drug`, `lab` + `later_day_than_first_drug`, `demographics`)—no raw SQL, no record-level output. Refuses any query where matching count `< 10` or complement `(total - count) < 10`. **Parda Shield** refuses follow-up queries whose patient set (or complement) differs from an earlier answered set by `1–9` patients, and an outgoing **Leak Scanner** checks API and pipeline outputs.
- **Offline, zero login:** Runs 100% locally with no login, no Firebase, no internet, and no hardcoded IDs or secrets.

## Setup (Pinned Versions)

### Backend & CLI
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Optional environment variable (if omitted, Parda uses gitignored `data/.parda_hmac_key`):
```powershell
$env:PARDA_HMAC_KEY = "your-local-secret"
```

### Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run build
```

## Run the Pipeline & App

```powershell
# 1. One-command pipeline on any folder with the 4 CSVs (runs standalone Pandas verification too)
.venv\Scripts\python.exe -m parda run --data data\coherent-clinical-data-csv

# 2. Standalone raw-CSV Pandas verification (shares zero pipeline code)
.venv\Scripts\python.exe scripts\verify_pandas.py --data data\coherent-clinical-data-csv

# 3. Safe CLI queries (including age at first drug & lab on a later day)
.venv\Scripts\python.exe -m parda query --dx-code 44054006 --drug metformin --min-age-at-drug 18 --lab-code 4548-4 --lab-op ">" --lab-val 5.7 --lab-unit "%" --lab-later-day
.venv\Scripts\python.exe -m parda query --drug canagliflozin

# 4. End-to-end demo summary
.venv\Scripts\python.exe -m parda demo --data data\coherent-clinical-data-csv

# 5. Start FastAPI backend (port 8000) and React Vite website (port 5173)
.venv\Scripts\python.exe -m parda serve --port 8000
cd frontend; npm run dev
```

## Run Tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```

## Data Attribution & Hygiene
- Synthetic clinical data source: **Coherent Data Set, MITRE, CC BY 4.0**.
- Raw CSVs, `.duckdb` files, `.env`, and generated `.parda_hmac_key` files are excluded in `.gitignore` and never committed.
