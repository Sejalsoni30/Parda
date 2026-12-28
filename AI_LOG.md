# AI Log — Real Mistakes, Bugs Caught, and Corrections

Only actual mistakes, runtime issues, and corrections observed during development are recorded here.

1. **Empty workspace assumption & locating the source PDF (Turn 1–2)**
   - **What happened:** `d:\Parda` was initially empty and no PDF attachment appeared in the prompt attachments, so I paused and asked for the PDF and CSV path.
   - **Correction:** When instructed to `"continue by your side"`, I located `Dumroo-Hackathon-3-Clinical-Data-Platform.pdf` in `Downloads`, checked it against the prompt, created `.gitignore`, and downloaded/extracted the dataset from the PDF's SharePoint URL into `d:\Parda\data\`.

2. **PowerShell inline Python quoting failures (Phase 1 & 2)**
   - **What happened:** Passing Python snippets with nested single/double quotes inside `python -c "..."` failed in Windows PowerShell 5.1.
   - **Correction:** Switched to PowerShell here-strings (`@' ... '@ | python -`) and standalone `.py` scripts.

3. **DuckDB `executemany` hang on 224,643 encounter IDs (Phase 4)**
   - **What happened:** Initial `apply_privacy()` used `con.executemany("INSERT INTO _priv_enc_map VALUES (?, ?)", enc_map)` for 224,643 unique encounter IDs, causing the script to stall beyond 60 seconds (`task-104` cancelled).
   - **Correction:** Replaced row-by-row `executemany` with bulk `pandas.DataFrame` registration (`con.register` -> `CREATE TEMP TABLE ... AS SELECT * FROM ...`), cutting full pipeline runtime to ~36 seconds.

4. **Leap-year birthday edge case under per-patient date shifting (Phase 4 design check)**
   - **What happened:** Verified mathematically that shifting both `birth_date = 2002-02-28` and `start_date = 2020-02-28` by `+2` days crosses leap day `2020-02-29` (`2002-03-02` vs `2020-03-01`), which would falsely evaluate age as 17 instead of 18 if age were computed after date shifting.
   - **Correction:** Computed `age_years`, `age_at_start`, and `age_at_obs` **before** shifting dates and persisted integer ages in the `private_*` tables; added a multi-key leap-year test (`test_cohort_boundary_cases_age_18_hba1c_5_7_same_day_and_leap_shift`) to verify invariance.

5. **Generic drug parser splitting ratio slashes & brand packs (Phase 3)**
   - **What happened:** Running `extract_generic_drug_name()` across all 164 distinct drug strings revealed three edge-case errors: `NuvaRing 0.12/0.015 MG per 24HR 21 Day Vaginal Ring` became `etonogestrel / ethinyl estradiol / 21 day`, `Levora 0.15/30 28 Day Pack` became `levonorgestrel / ethinyl estradiol / 30`, and `Humulin` became `insulin / insulin human`.
   - **Correction:** Matched brand-only products upfront via `BRAND_ONLY_TO_GENERIC`, stripped numeric ratio slashes before splitting on `/`, and collapsed `insulin` / `regular insulin human` to `insulin human`.

6. **Slow Pandas `.apply()` and Pandas 3.1 all-`NaT` `datetime64[s]` crash (Phase 6 & 7)**
   - **What happened:** First Pandas verifier used `.apply(..., axis=1)` (~70s). After vectorizing with `.map()`, 5 of 7 Phase 7 tests failed with `TypeError: Invalid comparison between dtype=datetime64[s] and date` when `DEATHDATE` was completely blank (`pd.to_datetime(...).dt.date` produced `datetime64[s]` instead of `object`).
   - **Correction:** Removed `.dt.date` from `_parse_strict_date_series()` so all Pandas date columns stay uniformly `pd.Timestamp` / `datetime64` and compare cleanly against `pd.Timestamp(min_date)` / `pd.Timestamp(max_date)`.

7. **Funnel intermediate difference gap & refusal test substring match (Phase 6 & 7)**
   - **What happened:** The initial funnel suppression logic checked `prev_val` (only the immediately preceding step), which could fail to suppress a `1..9` drop across a skipped intermediate stage. Also, the first refusal test asserted `"1" not in refusal_reason`, which falsely matched `"10 patients"`, and a static UI test checking `"duckdb" not in combined.lower()` matched the UI status badge `"Private DuckDB Ready"`.
   - **Correction:** Updated `answer_research_question_duckdb()` to check differences against all earlier visible stages (`shown_values`) and against `final_count`, fixed the refusal test to check `\b1\b` plus identical refusal text across suppressed cases, and tightened the UI static check to inspect actual `import`/`fetch(` patterns.
