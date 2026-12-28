# Parda Demo Script

## 1. Run the Full Pipeline (One Command, Offline)
```powershell
d:\Parda\.venv\Scripts\python.exe -m parda run --data d:\Parda\data\coherent-clinical-data-csv
```
Expected highlights:
- `patients`: 3,539 loaded -> 3,539 private
- `conditions`: 35,874 loaded -> 35,874 private
- `medications`: 371,210 total -> 70 rejected (`stop_before_start`) -> 371,140 private
- `observations`: 1,480,409 total -> 1,249 duplicates removed (`duplicate_row`) -> 1,479,160 private
- **Research Answer (DuckDB private store):** `66`
- **Independent Pandas verification:** `66 (matches=True)`

## 2. Query Demo (Safe vs. Suppressed)
```powershell
d:\Parda\.venv\Scripts\python.exe -m parda demo --data d:\Parda\data\coherent-clinical-data-csv
```
Shows:
- Allowed query (`SNOMED 44054006` Diabetes) -> `382` patients
- Refused single-patient query (`canagliflozin`) -> `allowed=False`, `patient_count=None`

## 3. Bad Input & Privacy Tests
```powershell
d:\Parda\.venv\Scripts\python.exe -m pytest -v
```
Demonstrates automated handling of:
- Wrong lab unit (`4548-4` in `mg/dL` -> rejected & logged with no patient ID)
- Impossible dates (`2020-02-30`, future `2099-01-01`, `STOP < START` -> rejected & logged)
- Unknown patient (`GHOST-PATIENT-9999` -> rejected without logging the ID)
- Duplicate observation row (`duplicate_row` -> deduplicated & logged)
- Single-patient & complement `< 10` queries (`403` refusal with constant non-leaking message)
- Boundary cohorts (`age == 18`, `HbA1c == 5.7`, same-day test, missing CSV file)
