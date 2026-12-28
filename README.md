# Parda — *Answers, not identities.*

A privacy-first, offline-capable clinical data pipeline and safe aggregate query platform built with **Python**, **DuckDB**, **FastAPI**, **Typer**, **Pandas**, and **React + Vite**.

Parda converts raw multi-table clinical CSVs into a de-identified DuckDB store, answers aggregate cohort questions without exposing individual records or raw SQL, enforces small-cohort (`k >= 10`) and multi-query differencing (**Parda Shield**) protections, and cross-verifies results against an independent Pandas script that shares zero pipeline code.

---

## Research Question & Verified Result

> *How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?*

| Check | Result | Cohort Funnel (`total = 3,539`) |
|---|---|---|
| DuckDB Query API (`POST /api/query` / `/api/research-answer`) | **66** | `3,539` total → `382` Type 2 diabetes (`44054006`) → `215` metformin → `215` aged 18+ at first metformin → **66** HbA1c (`4548-4`) `> 5.7%` on a later calendar day |
| Standalone Pandas Script ([`scripts/verify_pandas.py`](scripts/verify_pandas.py)) | **66** | Exact match reading raw CSVs directly (zero `parda` imports) |

---

## Pipeline & Privacy Architecture

| Stage | Module | What It Does |
|---|---|---|
| **1. Ingest** | [`parda/ingest.py`](parda/ingest.py) | Validates folder layout and required headers (`patients.csv`, `conditions.csv`, `medications.csv`, `observations.csv`). Rejects malformed dates, impossible ranges, `DEATHDATE < BIRTHDATE`, `STOP < START` (`70` rows in `medications.csv`), duplicate patient IDs, non-numeric lab values, and missing numeric units. Every rejection is logged in `rejected_rows` with stage, file name, row number, and reason—**zero patient identifiers**. |
| **2. Normalize** | [`parda/normalize.py`](parda/normalize.py) | Keeps only known patients (`unknown_patient` rejected), deduplicates exact clinical rows (`1,249` rows in `observations.csv`), extracts written `YYYY-MM-DD` calendar dates without timezone shifts (`1,850,300` timestamps), maps medication strings to lowercase generic ingredients (`371,140` rows), converts sentinel `'null'` units (`1,539` rows) to `NULL`, and enforces one canonical unit per numeric LOINC code (`27,443` standardized; incompatible units rejected as `wrong_unit`). |
| **3. Privacy** | [`parda/privacy.py`](parda/privacy.py) | Drops 16 direct and geographic PII columns (`Id`, `SSN`, `DRIVERS`, `PASSPORT`, names, `BIRTHPLACE`, `ADDRESS`, `CITY`, `COUNTY`, `ZIP`, `LAT`, `LON`). Replaces patient, encounter, and payer IDs with keyed HMAC-SHA256 surrogates (`PT_...`, `ENC_...`, `PAY_...`). Uses `PARDA_HMAC_KEY` if set, or generates and reuses a random key in gitignored `data/.parda_hmac_key`. Computes exact integer ages **before** shifting all dates per patient (`[-180, +180]` days) across all four tables, then drops all staging tables. |
| **4. Query API & Shield** | [`parda/query_engine.py`](parda/query_engine.py), [`parda/shield.py`](parda/shield.py), [`parda/api.py`](parda/api.py) | Accepts structured filters only (diagnosis, drug by ingredient + age at first drug, lab threshold + later-day check, demographics). Rejects raw SQL (`422`) and record-level queries. Refuses any result where matching count `< 10` or complement `(total - count) < 10` (`403`, `patient_count: null`). **Parda Shield** refuses queries whose patient set (or complement) differs from an earlier answered set by `1–9` patients, and an outgoing **Leak Scanner** checks API and pipeline payloads. |
| **5. Website** | [`frontend/`](frontend/) | Offline-capable white-and-blue React + Vite multi-page UI (`Home`, `Explore`, `Pipeline Report`, `About / Docs`, `Privacy`, `Terms`). Calls only `/api/*` endpoints; never displays counts `< 10` or funnel stage drops `< 10`. |

---

## Quickstart (Pinned Dependencies, 100% Offline)

### 1. Backend & CLI Setup

```powershell
# Windows PowerShell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```bash
# macOS / Linux
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

*(Optional)* Set a custom HMAC secret via `PARDA_HMAC_KEY`; otherwise Parda automatically generates and reuses a random key in gitignored `data/.parda_hmac_key`:

```powershell
$env:PARDA_HMAC_KEY = "<optional-local-secret>"
```

### 2. Frontend Setup

```bash
cd frontend
npm ci
npm run build
```

---

## Running Parda

### One-Command Pipeline
Runs ingest, normalization, de-identification, Query API cohort answer, and standalone Pandas verification on any folder with the four CSVs (no internet or external credentials required):

```bash
.venv/Scripts/python.exe -m parda run --data data/coherent-clinical-data-csv
```

### Standalone Pandas Verification (No Shared Pipeline Code)

```bash
.venv/Scripts/python.exe scripts/verify_pandas.py --data data/coherent-clinical-data-csv
```

### Safe Cohort CLI Queries & Demo

```bash
# Answer the research question through the structured Query CLI
.venv/Scripts/python.exe -m parda query \
  --dx-code 44054006 \
  --drug metformin \
  --min-age-at-drug 18 \
  --lab-code 4548-4 \
  --lab-op ">" \
  --lab-val 5.7 \
  --lab-unit "%" \
  --lab-later-day

# Single-patient medication (refused with exit code 2 and count: null)
.venv/Scripts/python.exe -m parda query --drug canagliflozin

# Full end-to-end demo summary
.venv/Scripts/python.exe -m parda demo --data data/coherent-clinical-data-csv
```

### Local API & Web Dashboard

```bash
# Terminal 1: FastAPI server (http://127.0.0.1:8000)
.venv/Scripts/python.exe -m parda serve --port 8000

# Terminal 2: React + Vite UI (http://localhost:5173)
cd frontend && npm run dev
```

---

## FastAPI Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Service and DuckDB readiness status |
| `GET` | `/api/research-answer` | Research question answer (evaluated via Query API) and safe cohort funnel |
| `GET` | `/api/pipeline/report` | Ingest/normalized counts, rule impacts, non-identifying rejections, privacy summary, and Pandas check |
| `GET` | `/api/metadata/filters` | Normalized diagnoses, generic drug ingredients, and numeric lab units (no counts or records) |
| `GET` | `/api/shield/status` | Parda Shield tracked set counts, blocked query count, and documented limits |
| `POST` | `/api/query` | Structured aggregate count query (`200` allowed, `403` privacy/Shield refusal, `422` validation error) |

---

## Automated Tests

```bash
.venv/Scripts/python.exe -m pytest -v
```

15 tests cover missing files, wrong lab units, impossible dates, unknown patients, duplicate rows, single-patient and complement `< 10` refusals, exact `age == 18` (including leap-year date shifting), `HbA1c == 5.7`, same-day tests, persistent gitignored HMAC key files, Parda Shield `1–9` differencing & complement attacks, outgoing leak scanning, standalone Pandas independence, and UI/API constraints.

---

## Project Structure & Documentation

```text
parda/                  Core pipeline, DuckDB ingestion, normalization, privacy, Query API, Shield, CLI
scripts/verify_pandas.py Independent raw-CSV Pandas verifier (zero parda imports)
tests/                  Pytest suite (15 tests)
frontend/               React + Vite white-and-blue multi-page website
docs/ONE_PAGER.md       One-page design summary, data limits, omissions, and multi-query differencing analysis
docs/DEMO.md            Step-by-step live demo walkthrough
AI_LOG.md               Chronological log of real bugs caught and corrected
```

- [One-Page Design Summary](docs/ONE_PAGER.md)
- [Demo Script](docs/DEMO.md)
- [AI Log](AI_LOG.md)

---

## Data Attribution & Repository Hygiene

- **Synthetic Data Source:** **Coherent Data Set, MITRE, CC BY 4.0**. All patient records are synthetic; no real patient data is used.
- **No Data or Secrets Committed:** `data/`, `*.csv`, `*.duckdb`, `*.zip`, `.env`, `.parda_hmac_key`, `*.key`, `.venv/`, `frontend/node_modules/`, and `frontend/dist/` are excluded in [`.gitignore`](.gitignore).
