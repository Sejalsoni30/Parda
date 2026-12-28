# Parda — "Answers, not identities."

A privacy-first clinical data pipeline, safe aggregate query platform, and researcher audit portal built with Python, DuckDB, FastAPI, Typer, React + Vite, and optional Firebase Auth/Firestore.

## Core Guarantees
- **Audit-logged ingestion:** Every rejected or deduplicated row is recorded in `rejected_rows` with stage, source table, 1-based row number, and reason—**never patient IDs, names, SSNs, or addresses**.
- **Deterministic normalization:** Calendar dates (`YYYY-MM-DD`) are extracted strictly as written without timezone shifting; medication descriptions map to lowercase generic ingredients; lab measurements enforce one canonical unit per LOINC code; orphan records (`unknown_patient`) and exact duplicate rows are removed and logged.
- **De-identification:** Original patient, encounter, and payer IDs are replaced with keyed HMAC-SHA256 surrogate IDs (`PARDA_HMAC_KEY` env var, or ephemeral cryptographic random key if omitted). Names, SSNs, driver's licenses, passports, street addresses, cities, ZIPs, birthplaces, and GPS coordinates are dropped. Ages are computed **before** applying a deterministic per-patient date shift across all four tables.
- **Safe aggregate query API & Parda Shield:** Structured filters only—no raw SQL, no record-level responses. Any result with matching count `< 10` or complement `(total - count) < 10` is refused without revealing the suppressed count. **Parda Shield** also blocks queries whose matching patient set (or complement) differs from an earlier answered set by `1–9` patients, and an outgoing **Leak Scanner** inspects all API responses for forbidden keys, UUIDs, surrogate IDs, or SSNs.
- **Offline CLI + Optional Firebase:** The CLI (`python -m parda ...`) runs 100% offline with zero Firebase, internet, or credentials. When Firebase is configured for the web API, Firebase handles **researcher login and audit logs only** (`firestore.rules` denies all direct client reads/writes; backend verifies ID tokens and stores zero patient data).

## Setup (Pinned Versions)

### Backend & CLI
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Optional environment variables (see `.env.example`, never commit `.env` or service account JSON):
```powershell
$env:PARDA_HMAC_KEY = "your-local-32-byte-secret"
```

### Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run build
```

## Run the Pipeline & App

```powershell
# 1. Run full pipeline offline on any folder with the 4 CSVs
.venv\Scripts\python.exe -m parda run --data data\coherent-clinical-data-csv

# 2. Safe CLI cohort queries
.venv\Scripts\python.exe -m parda query --dx-code 44054006
.venv\Scripts\python.exe -m parda query --drug canagliflozin

# 3. End-to-end demo summary
.venv\Scripts\python.exe -m parda demo --data data\coherent-clinical-data-csv

# 4. Start FastAPI backend (port 8000) and React Vite frontend (port 5173)
.venv\Scripts\python.exe -m parda serve --port 8000
cd frontend; npm run dev
```

## Run Tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```

## Repository Hygiene
- Raw CSVs, `.duckdb` files, `.env` secrets, `node_modules/`, and Firebase service account JSONs are excluded in `.gitignore`.
- Never commit clinical datasets or secrets.
