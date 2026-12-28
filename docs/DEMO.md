# Parda Demo Script

## 1. Run the One-Command Pipeline (Offline, No Credentials)
```powershell
.venv\Scripts\python.exe -m parda run --data data\coherent-clinical-data-csv
```
Expected verified output:
- `patients.csv`: `3,539` total -> `3,539` private
- `conditions.csv`: `35,874` total -> `35,874` private
- `medications.csv`: `371,210` total -> `70` rejected (`stop_before_start`) -> `371,140` private
- `observations.csv`: `1,480,409` total -> `1,249` deduplicated (`duplicate_row`) -> `1,479,160` private
- **Research Answer (DuckDB Query API):** `66`
- **Standalone Pandas Verifier (`scripts/verify_pandas.py`):** `66 (matches=True)`

## 2. Independent Standalone Pandas Verification (Zero Shared Pipeline Code)
```powershell
.venv\Scripts\python.exe scripts\verify_pandas.py --data data\coherent-clinical-data-csv
```

## 3. Query API Demo (Research Query + Refusal Check)
```powershell
# Answer the research question via the structured Query CLI/API
.venv\Scripts\python.exe -m parda query --dx-code 44054006 --drug metformin --min-age-at-drug 18 --lab-code 4548-4 --lab-op ">" --lab-val 5.7 --lab-unit "%" --lab-later-day

# Trigger privacy refusal on a single-patient medication
.venv\Scripts\python.exe -m parda query --drug canagliflozin

# Full interactive demo summary
.venv\Scripts\python.exe -m parda demo --data data\coherent-clinical-data-csv
```

## 4. Bad Input & Privacy Tests
```powershell
.venv\Scripts\python.exe -m pytest -v
```
Covers:
- Wrong lab unit (`4548-4` in `mg/dL` -> rejected & logged with `observations.csv`, row number, zero PII)
- Impossible dates (`2020-02-30`, future `2099-01-01`, `STOP < START` -> rejected & logged)
- Unknown patient (`GHOST-PATIENT-9999` -> rejected without logging the ID)
- Duplicate observation row (`duplicate_row` -> deduplicated & logged)
- Single-patient & complement `< 10` refusals (`403` without leaking suppressed numbers)
- Age `18` vs `17` at first metformin (including leap-year date-shift boundary), `HbA1c == 5.7`, same-day test, missing CSV file
- Parda Shield `1–9` set differencing defense and outgoing leak scanner
