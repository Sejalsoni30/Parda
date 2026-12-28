# Parda — One-Page Design Summary

## 1. Architecture & Pipeline Flow
1. **Ingest (`parda/ingest.py`):** Validates folder layout and required headers (`patients.csv`, `conditions.csv`, `medications.csv`, `observations.csv`), loads raw strings into DuckDB, and routes structural/temporal failures (missing keys/codes, duplicate patient IDs, invalid calendar dates like `2020-02-30`, future/pre-1900 dates, `DEATHDATE < BIRTHDATE`, `STOP < START`, non-numeric lab values, missing numeric units) into `rejected_rows` with **zero identifiers**.
2. **Normalize (`parda/normalize.py`):**
   - Drops records referencing unknown patients (`unknown_patient`) or preceding birth (`impossible_date`).
   - Removes exact duplicate clinical rows (`duplicate_row`) and converts sentinel `'null'` unit strings to `NULL`.
   - Extracts `YYYY-MM-DD` calendar dates **as written** (avoiding UTC-to-local boundary shifts across the 537,617 late-night/early-morning UTC observation rows).
   - Maps all RxNorm medication descriptions to lowercase generic ingredients (stripping dosages, routes, salts, brand brackets, and mapping brand-only contraceptive/pack names).
   - Enforces one canonical unit per numeric LOINC code (`[iU]/L` -> `U/L`, `mL/min` -> `mL/min/{1.73_m2}` for `33914-3`, `g/L` -> `g/dL` for `10834-0`, `mmol/mol` -> `%` for `4548-4`), rejecting incompatible units as `wrong_unit`.
3. **Privacy (`parda/privacy.py`):** Drops all direct and geographic quasi-identifiers (`SSN`, `DRIVERS`, `PASSPORT`, names, `ADDRESS`, `CITY`, `ZIP`, `LAT`, `LON`, `BIRTHPLACE`, `COUNTY`). Replaces patient, encounter, and payer UUIDs with keyed HMAC-SHA256 surrogate IDs. Computes exact calendar ages **before** applying a deterministic non-zero per-patient date shift (`[-180, +180]` days) uniformly across all four `private_*` tables, then drops all `raw_*` and `norm_*` staging tables.
4. **Research Cohort & Verification (`parda/cohort.py`):** Computes the target cohort on de-identified `private_*` tables (answer: **66** patients out of **3,539**) and cross-verifies against an independent vectorized Pandas implementation reading raw CSVs (**66**).
5. **Safe Query API, Parda Shield & Leak Scanner (`parda/query_engine.py`, `parda/shield.py`, `parda/api.py`):**
   - Parameterized structured queries only (`extra="forbid"` rejects arbitrary/SQL fields). Enforces `count >= 10` and `total - count >= 10` with a constant non-leaking refusal message.
   - **Parda Shield:** Tracks internal surrogate sets of earlier answered queries in the server session and refuses any new query whose matching set or complement differs from an earlier answered set by `1–9` patients.
   - **Leak Scanner:** Scans every outgoing JSON payload and Firestore audit entry for forbidden keys (`patient_id`, `ssn`, `address`, etc.), UUIDs, surrogate `PT_/ENC_/PAY_` IDs, and SSN patterns.
6. **Frontend & Firebase Audit (`frontend/`, `parda/firebase_auth.py`, `firestore.rules`):** React + Vite UI displays the research answer, safe cohort funnel, structured query builder, refusal banners, Shield status, and pipeline report. Firebase Auth (verified on backend via `firebase_admin`) + Firestore handle researcher login and non-identifying audit logs only (`firestore.rules` denies all direct browser access; CLI works 100% offline without Firebase or credentials).

## 2. Observed Data Limits & Omissions
- **Synthea `10834-0` (Globulin) unit quirk:** Upstream data labels 12,773 rows as `g/L` with numeric values `2.0–3.5` (which physiologically match `g/dL`) alongside 10 rows labeled `g/dL` (`2.4–4.0`). Rather than silently guessing, Parda applies strict SI stoichiometry (`1 g/L = 0.1 g/dL`) and reports the anomaly.
- **Medication `STOP < START`:** 70 rows in `medications.csv` have `STOP` 2–6 days before `START`; these are rejected and logged at ingest (`stop_before_start`). None are metformin rows.
- **Near-duplicate medication claims:** 66 medication pairs share `(PATIENT, ENCOUNTER, CODE, START, STOP)` with different `BASE_COST` (e.g., split billing); retained since costs differ and patient-level queries deduplicate by `patient_id`.
- **Omitted in core CLI:** Live external SNOMED/RxNorm API calls are omitted so the CLI runs completely offline.

## 3. Multi-Query Differencing Risk & Parda Shield Limits
Single-query `k >= 10` suppression does **not** stop a **differencing attack** across two individually safe queries (e.g., `Diabetes` = 382 vs. `Diabetes AND NOT rare_drug` = 381 reveals 1 patient).
**Implemented defense & known limits:**
- Complement protection (`total - count >= 10`) blocks `N - 1` complement subtraction, and **Parda Shield** blocks any query differing from an earlier answered set (or its complement) by `1–9` patients.
- **Limits:** Parda Shield blocks 2-query symmetric differences (`1–9`), but cannot alone defeat 3+ query linear reconstruction using disjoint sets of size `>= 10`, cross-session collusion across separate server restarts without shared persistent state, or unlimited exact-count queries (which require formal differential privacy noise + strict query budgets).

## 4. AI Log Summary
See [AI_LOG.md](../AI_LOG.md) for the complete log of real bugs caught and corrected during implementation.
