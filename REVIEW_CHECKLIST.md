# Person 2 review checklist (5 December 2026)

This review checks the code against the Person 2 brief. Every result below comes from running the code, and nothing is hard-coded. The model and the historical outcomes were not changed. The model does **not** beat worst-rating-first: on 2015→2025, precision@20 is 25% for the model against 35% for worst-rating-first.

Legend: **Met**, **Partial**, **Missing**.

| # | Requirement | Status | Evidence (code · execution) |
|---|---|---|---|
| 1 | Recall@K for the model and both baselines | Met | `backtest.py:58` `precision_recall_at_k`, used for every method at `backtest.py:400`. On 2015→2025 recall@20 is: model 0.238, worst rating first 0.333, oldest first 0.190. |
| 2 | Same tie-break, cohort and K for every method | Met | Tie-break at `backtest.py:53` (score, then bridge ID), with `rules.tie_break` in the output. All methods are scored on the same `labels`/`ids` and the same `top_k` (`backtest.py:464`). Tie-adjusted metrics are at `backtest.py:70`; see the note below. |
| 3 | Five functions with exact signatures and fields | Met | Signatures match plan §3–5 (`data_loader.py:770`, `:862`, `prediction.py:814`, `:828`, `backtest.py:625`). The plan's fields were all present when the functions ran: `source_records`, `training_observations`, `warnings` and `risk_factors` in every prediction; `bridge_results[*].historical_condition_series` with `phase` before/after the cutoff. |
| 4 | Duplicates, missing years, incomplete rows | Met | `data_loader.py:479-484` keeps one row per bridge-year. The raw file has 0 duplicate rows (4,814 in, 4,814 out). Missing years: 4 bridges have gaps (largest 13 years); annual transitions only use records exactly one year apart. Incomplete rows: the 70 all-blank rows are `rated: false`. Every partly rated row has `N` (not applicable), not a blank; the patterns are 165 `N/num/num`, 14, 5 and 1 others, and 21 culvert-only. |
| 5 | Evidence with bridge ID, years and sources | Met | `prediction.py:681-715`. Each prediction carries `bridge_id` and `observation_year`, and its evidence lines give the years. `source_records` names `DERIVED_rating_history.csv` with the rated years and fields, and `DERIVED_bridges.csv` (identification only). Age and ADT go to `context`, not `risk_factors`. |
| 6 | Confusion matrix with a threshold set without test outcomes | Met | `backtest.py:483-493` has two pre-set thresholds. The fixed 0.5 gives TP 0, FP 0, TN 83, FN 21: no calibrated risk reaches 0.5 (highest 0.41). The event rate of the completed 2005→2015 window is 0.2368, known in 2015; it gives TP 14, FP 26, TN 57, FN 7, precision 0.35, recall 0.67. |
| 7 | Follow-up rule accepting a 2024 record | Met | `backtest.py:173-199`. NBI inspections run on a cycle of up to 24 months, so a 2024 rating with no Poor record can stand for 2025. **Sensitivity:** requiring a rated record in every year through 2025 changes nothing in any window. All 83 negatives in 2015→2025 already have a 2025 record, and the one excluded bridge (`A130240EFMUNNBI`) is excluded for a 3-year gap. The 2010→2015, 2015→2020 and 2020→2025 windows are also identical. |
| 8 | No future information | Met | Features: `test_features_use_only_past_records`. Training: `test_training_uses_only_annual_pairs_before_cutoff`. Calibration: `test_windows_end_by_as_of_year`. Predictions: `TestNoLeakage` (tampering with post-cutoff data changes nothing). Logistic regression: `test_future_records_do_not_change_logistic_predictions`. Survival: its own `TestNoLeakage`. Model selection used windows ending by 2015 (2005, 2008 and 2010 cutoffs; `model_card()`). 2010→2015 was one of those windows, which the README states. |
| 9 | xAI Grok and Groq agent; all five functions reachable | Met (fixed) | Tools now carry the plan's names `get_bridges` and `predict_all_bridges` (compact outputs; old names kept as aliases). `TOOL_SPECS` uses the chat-completions shape (Groq, xAI chat completions). New `responses_tool_specs()` gives xAI's flat Responses API shape and `xai_sdk_tools()` gives the native SDK objects (`prediction_tool_specs.py`). Not run against the live APIs (no keys used). Shapes checked against docs.grok.com and console.groq.com. |
| 10 | Person 3 financial engine | Met (fixed); dashboard backtest page **Partial** | Run against the team's real `ui-layer` backend code (`integrations`, `portfolio`, `financial`) with their bundled data (byte-identical to ours): 200 rows, identical IDs, `risk_probability` read directly, horizons 1–20 work, every dashboard cutoff (2005–2020, K 5–50) runs. **Fixed:** Poor bridges now return `risk_probability: None`, as the team mock does; before, they returned 1.0 and would have counted as "elevated risk". **Partial:** the dashboard's backtest page reads mock-only keys (see the table below), so it will show blanks until it reads the plan's keys. |
| 11 | Team backend and Docker access | Partial | **Fixed:** new `prediction_engine.py` exposes the five functions in one module, as `PREDICTION_MODULE` requires, and the loader accepts the team's `BRIDGE_DATA_DIR`. **Still needed, team side:** Docker mounts only `./backend` and Vercel bundles only `backend/{app,data/bridges}`. Either copy the 6 root modules into `backend/`, or mount the repo root, add it to `PYTHONPATH` and set `PREDICTION_MODULE=prediction_engine`. Docker is not installed here, so this was not run in a container. The `ui-layer` pins pandas 2.2.3 / NumPy 2.1.3, but tests ran on pandas 2.3.3 / NumPy 2.3.3. |
| 12 | Tests after corrections | Met | `python -m unittest discover -s tests`: 64 tests, all passing (run after the fixes). |

**Tie-adjusted vs actual top-K.** The actual top-K is the ranked list after the bridge-ID tie-break: these are the bridges flagged, and `precision_at_k`/`hits_at_k` count them. The tie-adjusted value is the expected number of hits if bridges tied at the cut-off were chosen at random. It shows how much of a result is tie-break luck and is not a selection.

| Method, 2015→2025 | Actual hits / precision@20 | Tie-adjusted hits / precision |
|---|---|---|
| Model | 5 / 25% | 4.43 / 22.1% |
| Worst rating first | 7 / 35% | 6.67 / 33.3% |
| Oldest first | 4 / 20% | 4.00 / 20.0% |

Worst-rating-first ties all 57 rating-5 bridges, which hold 19 events. The model has 7 bridges tied at the 20th score (ranks 20–26, 3 events).

**Dashboard backtest page (`ui-layer` `BacktestSection.jsx`) to plan contract:**

| Mock key | Plan contract key |
|---|---|
| `methods[name].precision_at_k/recall_at_k/correct/flagged` | `model_metrics` and `baselines.<method>`: `precision_at_k`, `recall_at_k`, `hits_at_k`, `k` |
| `actual_events` | `actual_deterioration_events` |
| `model_brier_score` | `model_metrics.brier_score` |
| `top_predictions[*].became_poor/year_became_poor/min_rating_at_cutoff` | `bridge_results` with `selected_by_model`: `actual_outcome`, `first_poor_year`, `rating_at_cutoff` |
| `limitations` | `warnings` |
| `excluded_bridges` (dict) | `excluded_bridges` (int), with `cohort_counts`/`not_in_cohort` for the breakdown |

**Changes made in this review:** `prediction.py` (Poor → `None`), `data_loader.py` (`BRIDGE_DATA_DIR`), `prediction_tool_specs.py` (plan tool names, xAI converters), new `prediction_engine.py`, and updated tests (`test_prediction.py`, `test_tool_specs.py`) and docs. Nothing is committed or pushed.
