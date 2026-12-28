# Parda — "Answers, not identities."

Parda turns raw clinical CSV files into a de-identified DuckDB database and answers aggregate cohort questions with zero record-level output. It blocks small counts, complement leaks, and multi-query differencing while running completely offline without login or external services.

---

## Setup

- **Python:** Tested on Python `3.12.10` (`3.12+` recommended).
- **Node.js (optional, for the web UI):** Tested on Node `v24.14.1` and npm `11.11.0`.

### 1. Install dependencies

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

*(Optional)* For the web UI:

```bash
cd frontend
npm ci
npm run build
cd ..
```

### 2. Download the data

Download the synthetic dataset zip (`coherent-clinical-data-csv.zip`, ~45 MB) from the Hackathon Problem 3 link:
https://dumrooai-my.sharepoint.com/:u:/g/personal/azizul_dumroo_ai/IQCNlCU_IShTT6RMLz9yHqSAAeS2A_P9ysTUT9b8mRa91F0?e=d6IsPb

Unzip it into a gitignored local folder such as `data/coherent-clinical-data-csv/` containing `patients.csv`, `conditions.csv`, `medications.csv`, and `observations.csv`. Never commit raw CSVs or `.duckdb` files.

---

## Run

### Set the HMAC key (optional)

If `PARDA_HMAC_KEY` is unset, Parda generates a random 32-byte hex key on first run and reuses it from the gitignored file `data/.parda_hmac_key`.

**Windows (PowerShell):**
```powershell
$env:PARDA_HMAC_KEY = "<your-local-hmac-key>"
```

**macOS / Linux:**
```bash
export PARDA_HMAC_KEY="<your-local-hmac-key>"
```

### One-command pipeline

**Windows (PowerShell):**
```powershell
.venv\Scripts\python.exe -m parda run --data data\coherent-clinical-data-csv
```

**macOS / Linux:**
```bash
.venv/bin/python -m parda run --data data/coherent-clinical-data-csv
```

### Tests (`pytest`)

**Windows (PowerShell):**
```powershell
.venv\Scripts\python.exe -m pytest -v
```

**macOS / Linux:**
```bash
.venv/bin/python -m pytest -v
```

### Website and API (`frontend/` + FastAPI)

**Windows (PowerShell):**
```powershell
# Terminal 1 (API on http://127.0.0.1:8000)
.venv\Scripts\python.exe -m parda serve --db data\parda.duckdb --port 8000

# Terminal 2 (Website on http://localhost:5173)
cd frontend
npm run dev
```

**macOS / Linux:**
```bash
# Terminal 1 (API on http://127.0.0.1:8000)
.venv/bin/python -m parda serve --db data/parda.duckdb --port 8000

# Terminal 2 (Website on http://localhost:5173)
cd frontend
npm run dev
```

---

## Research Question

> How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?

No patient IDs or answers are hardcoded in code. Reproduce the answer from any folder with the same CSV layout in three ways:

1. **One-command pipeline** (`parda run` runs the DuckDB Query API and invokes the independent Pandas script):
   - Windows: `.venv\Scripts\python.exe -m parda run --data data\coherent-clinical-data-csv`
   - macOS / Linux: `.venv/bin/python -m parda run --data data/coherent-clinical-data-csv`
2. **Structured Query CLI** (same structured filters used by `POST /api/query` and `GET /api/research-answer`):
   - Windows: `.venv\Scripts\python.exe -m parda query --dx-code 44054006 --drug metformin --min-age-at-drug 18 --lab-code 4548-4 --lab-op ">" --lab-val 5.7 --lab-unit "%" --lab-later-day`
   - macOS / Linux: `.venv/bin/python -m parda query --dx-code 44054006 --drug metformin --min-age-at-drug 18 --lab-code 4548-4 --lab-op ">" --lab-val 5.7 --lab-unit "%" --lab-later-day`
3. **Standalone raw-CSV Pandas script** (shares zero `parda` imports or code):
   - Windows: `.venv\Scripts\python.exe scripts\verify_pandas.py --data data\coherent-clinical-data-csv`
   - macOS / Linux: `.venv/bin/python scripts/verify_pandas.py --data data/coherent-clinical-data-csv`

---

## Pipeline

```text
4 CSVs (patients, conditions, medications, observations)
  |
  v
[1. Ingest]     -> Load as VARCHAR into DuckDB; log structural/date errors to rejected_rows
  |
  v
[2. Normalize]  -> Written YYYY-MM-DD dates, generic drugs, 1 unit/lab, dedup, known patients
  |
  v
[3. Privacy]    -> Drop 16 PII cols, HMAC surrogate IDs, compute ages, shift dates per patient
  |                (drop raw_* and norm_* staging tables)
  v
[4. Query API]  -> Structured filters only, k >= 10 & complement >= 10, Parda Shield, Leak Scanner
                   -> Safe aggregate counts (CLI + FastAPI + React/Vite UI)
```

---

## Data Rules

- **Blanks:** Missing required keys, codes, dates, numeric values, or numeric units are rejected at ingest. Optional clinical fields (`DEATHDATE`, `STOP`, `ENCOUNTER` in observations, `REASONCODE`, `REASONDESCRIPTION`) stay `NULL`. Sentinel strings (`'null'`, `'na'`, `'n/a'`, `'none'`, `'nan'`) are converted to `NULL` (affecting `1,539` rows in `observations.csv`).
- **Duplicates:** Duplicate `Id` values in `patients.csv` are rejected at ingest (`duplicate_patient_id`). Exact full-row duplicates in clinical tables are removed during normalization (`1,249` rows in `observations.csv`) and logged as `duplicate_row` with zero identifiers.
- **Units:** Enforces one canonical unit per numeric LOINC code (`[iU]/L` -> `U/L`, `mL/min` -> `mL/min/{1.73_m2}` for `33914-3`, `g/L` -> `g/dL` (`* 0.1`) for `10834-0`, `mmol/mol` -> `%` for `4548-4`; `27,443` rows standardized). Incompatible units are rejected as `wrong_unit`.
- **Dates:** Extracts the written `YYYY-MM-DD` calendar prefix with no timezone shift (`1,850,300` timestamps normalized). Rejects invalid calendar dates (such as `2020-02-30`), dates before `1900-01-01` or in the future, `DEATHDATE < BIRTHDATE`, `STOP < START` (`70` rows in `medications.csv`), and events before `BIRTHDATE`.
- **Unknown patients:** Records in `conditions.csv`, `medications.csv`, or `observations.csv` whose `PATIENT` does not match `patients.Id` are removed in normalization and logged as `unknown_patient`.

---

## Privacy

- **ID replacement:** Drops `Id`, `SSN`, `DRIVERS`, `PASSPORT`, `PREFIX`, `FIRST`, `LAST`, `SUFFIX`, `MAIDEN`, `BIRTHPLACE`, `ADDRESS`, `CITY`, `COUNTY`, `ZIP`, `LAT`, and `LON`. Replaces `Id`, `ENCOUNTER`, and `PAYER` with keyed HMAC-SHA256 surrogates (`PT_...`, `ENC_...`, `PAY_...`).
- **Date shift:** Computes `age_years`, `age_at_start`, and `age_at_obs` **before** shifting all dates for each patient by the same deterministic non-zero offset in `[-180, +180]` days across all four tables, then drops all `raw_*` and `norm_*` tables.
- **Small-count refusal:** Both `/api/query` and the cohort funnel suppress/refuse any count `< 10`, complement `(total - count) < 10`, or visible funnel stage difference of `1–9`, returning `patient_count: null` with a constant message.
- **Parda Shield & Leak Scanner:** Parda Shield tracks earlier answered patient sets in the server session and refuses any follow-up query whose patient set or complement differs by `1–9` patients (`403`). An outgoing Leak Scanner blocks forbidden keys, UUIDs, surrogate IDs, and SSN patterns on API and pipeline outputs.

---

## Bad Input Tests

Verified in [`tests/test_parda_core.py`](tests/test_parda_core.py) and [`tests/test_phase9_shield.py`](tests/test_phase9_shield.py):

| Test Input | Actual Response |
|---|---|
| Missing `observations.csv` | Raises `FileNotFoundError` naming the missing file |
| Wrong lab unit (`4548-4` in `mg/dL`) | Rejected at normalize (`wrong_unit`), logged in `rejected_rows` with `observations.csv` and row number, excluded from answer |
| Impossible dates (`2020-02-30`, `2099-01-01`, `STOP < START`) | Rejected at ingest (`invalid_date`, `impossible_date`, `stop_before_start`) and logged |
| Unknown patient (`GHOST-PATIENT-9999`) | Removed at normalize (`unknown_patient`), ID omitted from `rejected_rows.detail` |
| Duplicate observation row | Deduplicated at normalize (`duplicate_row`), extra copy logged in `rejected_rows` |
| Single-patient query (`canagliflozin`, count=1) & complement `< 10` | HTTP `403`, `allowed=false`, `patient_count=null`, constant non-leaking refusal message |
| Boundary cohort (`age == 18` with leap-year shift, `age == 17`, `HbA1c == 5.7`, same-day HbA1c) | `age == 18` included; `age == 17`, `HbA1c == 5.7`, and same-day test excluded (`13` matched across DuckDB & Pandas) |
| Raw SQL payload (`{"sql": "SELECT * ..."}`) | HTTP `422` validation rejection (`extra="forbid"`) |
| Sequential `1–9` patient differencing or complement differencing query | HTTP `403`, `shield_blocked=true`, `patient_count=null` |

---

## Limits and What Was Left Out

- **Synthea `10834-0` (Globulin) unit quirk:** Upstream data tags `12,773` rows as `g/L` with `g/dL`-scale numbers (`2.0–3.5`) alongside `10` rows tagged `g/dL` (`2.4–4.0`). Parda applies strict SI conversion (`0.1`) rather than altering numbers heuristically.
- **Near-duplicate medication claims:** `66` medication pairs share `(PATIENT, ENCOUNTER, CODE, START, STOP)` with differing `BASE_COST`; they are kept as separate cost lines since patient-level cohort queries count distinct patients.
- **Parda Shield scope:** Tracks sets in process memory and blocks 2-query symmetric differences (`1–9`), so it does not prevent 3+ query linear reconstruction using disjoint sets of size `>= 10` or cross-restart probing. Formal differential privacy noise was left out.
- **What was left out:** User login, Firebase/external auth, and live external SNOMED/RxNorm API calls were left out so the platform runs 100% offline.

---

## AI Usage

See [`AI_LOG.md`](AI_LOG.md) for the chronological record of real bugs, design corrections, and test fixes encountered while building Parda.

---

## Data Credit

Data source: **Coherent Data Set, MITRE, CC BY 4.0**. All patient records are 100% synthetic.
