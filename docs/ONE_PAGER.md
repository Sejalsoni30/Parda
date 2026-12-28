# Parda — One-Page Design Summary

## 1. Architecture & Pipeline Flow
1. **Ingest ([ingest.py](file:///d:/Parda/parda/ingest.py)):** Verifies folder layout and required headers for `patients.csv`, `conditions.csv`, `medications.csv`, and `observations.csv`. Loads raw strings into DuckDB and routes structural/temporal failures (missing keys/codes, duplicate patient IDs, invalid calendar dates like `2020-02-30`, future/pre-1900 dates, `DEATHDATE < BIRTHDATE`, `STOP < START`, non-numeric values, missing numeric units) into `rejected_rows(stage, source_table, source_file, source_row_num, reason, detail)` with **zero patient identifiers**.
2. **Normalize ([normalize.py](file:///d:/Parda/parda/normalize.py)):**
   - **Known patients:** Removes orphan records (`unknown_patient`) and events preceding birth (`impossible_date`).
   - **Blanks & duplicates:** Keeps clinically optional blanks (`DEATHDATE`, `STOP`, `ENCOUNTER`, `REASON*`) as `NULL`, converts sentinel `'null'` unit strings (`1,539` rows) to `NULL`, and deduplicates exact duplicate rows (`1,249` in `observations.csv`) into `rejected_rows`.
   - **Dates:** Extracts `YYYY-MM-DD` calendar dates **as written** (`1,850,300` timestamps normalized without UTC-to-local boundary shifts).
   - **Generic drugs & canonical units:** Maps RxNorm medication descriptions to lowercase generic ingredients (`371,140` rows) and enforces one canonical unit per numeric LOINC code (`[iU]/L -> U/L`, `mL/min -> mL/min/{1.73_m2}` for `33914-3`, `g/L -> g/dL` for `10834-0`, `mmol/mol -> %` for `4548-4`), rejecting incompatible units (`wrong_unit`).
3. **Privacy ([privacy.py](file:///d:/Parda/parda/privacy.py), [config.py](file:///d:/Parda/parda/config.py)):** Drops 16 direct/geographic PII columns (`SSN`, `DRIVERS`, `PASSPORT`, names, `ADDRESS`, `CITY`, `COUNTY`, `ZIP`, `LAT`, `LON`, `BIRTHPLACE`). Replaces `Id`, `ENCOUNTER`, and `PAYER` UUIDs with keyed HMAC-SHA256 surrogates using `PARDA_HMAC_KEY` or a generated key persisted in gitignored `data/.parda_hmac_key`. Computes exact integer ages **before** applying a deterministic non-zero per-patient date shift (`[-180, +180]` days) across all four `private_*` tables, then drops all staging tables.
4. **Query API, Research Answer & Standalone Verification ([query_engine.py](file:///d:/Parda/parda/query_engine.py), [cohort.py](file:///d:/Parda/parda/cohort.py), [verify_pandas.py](file:///d:/Parda/scripts/verify_pandas.py)):**
   - Supports validated structured filters for diagnosis, drug (by ingredient + `min_age_at_first_drug` / `max_age_at_first_drug`), lab value + `later_day_than_first_drug`, and demographics (`extra="forbid"`, parameterized SQL only, no record-level output).
   - Refuses counts `< 10` or complements `< 10` with a constant non-leaking message.
   - Answers the hackathon research question (**66** out of **3,539**) through the Query API and cross-verifies against [verify_pandas.py](file:///d:/Parda/scripts/verify_pandas.py) (reads raw CSVs directly, zero `parda` imports).
5. **Parda Shield & Leak Scanner ([shield.py](file:///d:/Parda/parda/shield.py)):** Scans all outgoing API and pipeline report payloads for forbidden keys, UUIDs, surrogate IDs, and SSNs. Tracks earlier answered cohort sets in memory and refuses follow-up queries differing by `1–9` patients.

## 2. Data Limits & Omissions
- **Synthea `10834-0` (Globulin) unit quirk:** Upstream data tags 12,773 rows as `g/L` with `g/dL`-scale values (`2.0–3.5`) alongside 10 rows tagged `g/dL` (`2.4–4.0`). Parda applies strict SI conversion (`0.1`) rather than silently altering values and reports the anomaly.
- **Medication `STOP < START`:** 70 rows in `medications.csv` have `STOP` 2–6 days before `START`; rejected and logged at ingest (`stop_before_start`, zero metformin rows).
- **Near-duplicate medication claims:** 66 medication pairs share `(PATIENT, ENCOUNTER, CODE, START, STOP)` with differing `BASE_COST`; retained as separate cost lines since patient-level cohort queries deduplicate by patient.
- **Omissions:** No user accounts/login/external auth services, and no live external terminology API calls so everything works 100% offline.

## 3. Multi-Query Differencing Risk & Parda Shield Limits
Single-query `k >= 10` suppression alone does not prevent **differencing attacks** (e.g., querying `Diabetes = 382` and `Diabetes AND NOT rare_drug = 381` reveals `1` patient).
- **Defenses:** Complement suppression (`total - count >= 10`) blocks `N - 1` complement subtraction, and **Parda Shield** blocks any follow-up query whose patient set or complement differs from an earlier answered set by `1–9` patients.
- **Known limits:** Parda Shield blocks 2-query symmetric differences (`1–9`), but cannot alone prevent 3+ query linear reconstruction using disjoint sets of size `>= 10`, cross-restart state resets, or unlimited exact-count queries (which require formal $(\epsilon, \delta)$-differential privacy noise and strict query budgets).

## 4. AI Log Summary
See [AI_LOG.md](../AI_LOG.md) for the chronological log of real bugs caught and corrected.
