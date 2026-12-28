# AI Log — Real Mistakes, Bugs Caught, and Corrections

Only actual mistakes, runtime issues, and user corrections observed during development are recorded here.

1. **Empty workspace & locating the source PDF (Turn 1–2)**
   - **What happened:** `d:\Parda` was initially empty and no PDF attachment appeared in the prompt attachments, so I paused and asked for the PDF and CSV path.
   - **Correction:** When instructed to `"continue by your side"`, I located `Dumroo-Hackathon-3-Clinical-Data-Platform.pdf` in `Downloads`, checked it against the prompt, created `.gitignore`, and downloaded/extracted the dataset from the PDF's SharePoint URL into gitignored `d:\Parda\data\`.

2. **PowerShell inline Python quoting failures (Phase 1 & 2)**
   - **What happened:** Passing Python snippets with nested single/double quotes inside `python -c "..."` failed in Windows PowerShell 5.1.
   - **Correction:** Switched to PowerShell here-strings (`@' ... '@ | python -`) and standalone `.py` scripts.

3. **DuckDB `executemany` hang on 224,643 encounter IDs (Phase 4)**
   - **What happened:** Initial `apply_privacy()` used `con.executemany("INSERT INTO _priv_enc_map VALUES (?, ?)", enc_map)` for 224,643 unique encounter IDs, stalling beyond 60 seconds (`task-104` cancelled).
   - **Correction:** Replaced row-by-row `executemany` with bulk `pandas.DataFrame` registration (`con.register` -> `CREATE TEMP TABLE ... AS SELECT * FROM ...`), cutting full pipeline runtime to ~36 seconds.

4. **Leap-year birthday edge case under per-patient date shifting (Phase 4)**
   - **What happened:** Shifting both `birth_date = 2002-02-28` and `start_date = 2020-02-28` by `+2` days crosses leap day `2020-02-29` (`2002-03-02` vs `2020-03-01`), which would falsely compute age 17 instead of 18 if age were calculated after date shifting.
   - **Correction:** Computed `age_years`, `age_at_start`, and `age_at_obs` **before** shifting dates and persisted integer ages in the `private_*` tables; added multi-key leap-year test assertions.

5. **Generic drug parser splitting ratio slashes & brand packs (Phase 3)**
   - **What happened:** Running `extract_generic_drug_name()` across all 164 distinct drug strings produced three edge-case errors: `NuvaRing 0.12/0.015 MG per 24HR 21 Day Vaginal Ring` became `etonogestrel / ethinyl estradiol / 21 day`, `Levora 0.15/30 28 Day Pack` became `levonorgestrel / ethinyl estradiol / 30`, and `Humulin` became `insulin / insulin human`.
   - **Correction:** Matched brand-only products upfront via `BRAND_ONLY_TO_GENERIC`, stripped numeric ratio slashes before splitting on `/`, and collapsed `insulin` / `regular insulin human` to `insulin human`.

6. **Slow Pandas `.apply()` and Pandas 3.1 all-`NaT` `datetime64[s]` crash (Phase 6 & 7)**
   - **What happened:** First Pandas verifier used `.apply(..., axis=1)` (~70s). After vectorizing with `.map()`, 5 tests failed with `TypeError: Invalid comparison between dtype=datetime64[s] and date` when `DEATHDATE` was completely blank (`pd.to_datetime(...).dt.date` produced `datetime64[s]` instead of `object`).
   - **Correction:** Removed `.dt.date` so all Pandas date columns stay uniformly `pd.Timestamp` / `datetime64`.

7. **Funnel intermediate difference gap & string-match test bugs (Phase 6 & 7)**
   - **What happened:** Initial funnel suppression only checked `prev_val` (the immediately preceding stage) rather than all visible stages and `final_count`. Also, `"1" not in refusal_reason` matched `"10 patients"`, and a static frontend test checking `"duckdb" not in combined.lower()` matched the UI status badge `"Private DuckDB Ready"`.
   - **Correction:** Checked pairwise differences against all earlier visible stages and `final_count`, fixed refusal assertions to `\b1\b`, and used AST/import checks for static tests.

8. **Audit corrections after final specification override (Step 1–2)**
   - **What happened:** Earlier builds included Firebase Auth/Firestore (overridden by `"NO Firebase and no login"`), generated an in-memory ephemeral HMAC key rather than persisting to a gitignored file when `PARDA_HMAC_KEY` was unset, lacked `age at first drug` and `lab on a later day` filters in the Query API, and imported `parda.normalize` inside the Pandas verifier.
   - **Correction:** Removed all Firebase/login backend code and dependencies, persisted generated HMAC keys to gitignored `data/.parda_hmac_key`, added `min_age_at_first_drug` and `later_day_than_first_drug` to `CohortQueryRequest` so the research question runs directly through `/api/query`, moved independent verification into standalone [verify_pandas.py](file:///d:/Parda/scripts/verify_pandas.py) with zero `parda` imports, and converted `requirements.txt` from PowerShell UTF-16 BOM to UTF-8.
