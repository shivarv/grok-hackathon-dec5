# Tipping Point AI: prediction engine (Person 2)

Data loading, the deterioration model and the historical backtest. Branch `feature/prediction`.

It answers four questions from the plan. Which Fair bridges are most likely to enter Poor within 1, 3, 5 or 10 years? How fast are their ratings changing? Would the model have found them in 2015? Does it beat simple prioritisation?

> The model estimates the probability that a bridge's NBI condition rating is **recorded as Poor**. It does not predict structural failure, does not declare bridges unsafe, and does not estimate what a repair would prevent.

Every number below comes from running the code on this branch. To regenerate them, run `python backtest.py`, `python survival.py` and `python prediction.py`. Nothing is hard-coded.

## Quick start

```bash
pip install -r requirements-prediction.txt
python prediction.py                   # model card + top 10 Fair bridges by 5-year risk
python backtest.py                     # 2015->2025 backtest, 5-year windows, pre-2015 validation
python survival.py                     # time to Poor: Kaplan-Meier curves and a yearly check of the model
python -m unittest discover -s tests   # 64 tests, about 70 s
```

Tested with Python 3.13.7, pandas 2.3.3 and NumPy 2.3.3, plus scikit-learn 1.7.2 and SciPy 1.16.2 for the optional cross-check tests. All files also compile under Python 3.11. The backend image uses Python 3.12, but the tests have not been run on 3.12.

## Files

| File | Contents |
|---|---|
| `data_loader.py` | Reads `data/bridges` and applies the FHWA condition rule (`N` = not applicable). Joins history on `CURRENT_STRUCTURE_NUMBER_008` and builds per-year features, including a leak-free `feature_table(year)`. Contract: `get_bridges()`, `get_bridge_history()`. |
| `prediction.py` | Markov chains with first passage to Poor, plus calibration, uncertainty and explanations. Contract: `predict_risk()`, `predict_all_bridges()`. |
| `backtest.py` | Historical time machine: train up to the cutoff, predict the Fair cohort, then score against actual outcomes, the baselines and a logistic-regression comparison. Contract: `run_backtest()`. |
| `survival.py` | Time to Poor (plan P2 survival analysis): Kaplan-Meier curves with censoring, a log-rank test of starting rating 5 against 6, and a year-by-year check of the model's predicted risk against observed first-Poor events. |
| `prediction_tool_specs.py` | `TOOL_SPECS` (chat-completions tool definitions for Groq and xAI), `responses_tool_specs()` (xAI Responses API shape), `xai_sdk_tools()` and `call_tool()` for the agent. |
| `prediction_engine.py` | The five contract functions in one module, for the team backend's `PREDICTION_MODULE` setting. |
| `tests/` | 64 unittest tests covering data, model, leakage, backtest, survival analysis and the agent tools. |
| `data/bridges/` | Copy of [Enlaye/Grokathon `data/bridges`](https://github.com/Enlaye/Grokathon/tree/main/data/bridges). |
| `requirements-prediction.txt` | pandas and NumPy; scikit-learn and SciPy are optional, for test cross-checks only. |

## Data

`data/bridges/` holds the top-level files of the Grokathon folder: every CSV plus `README.md`, `DATA_DICTIONARY.md` and `SOURCES.csv`. Not copied:
- `bridges.sqlite`, which holds the same tables as the CSVs.
- `docs/`: PDF bid tabulations and inspection reports, the evidence documents that are Person 1's part.
- `rules/` and `templates/`.
- `stretch/`: the statewide 2025 NBI and element files.

The engine reads `DERIVED_bridges.csv` and `DERIVED_rating_history.csv`, and `DERIVED_elements.csv` for `get_elements()` only. It never reads the `SIMULATED_*` files or the storm events.

**Where the data is found:** `$TIPPING_POINT_DATA_DIR`, then `$BRIDGES_DATA_DIR`, then `$BRIDGE_DATA_DIR` (the team backend's variable), then the first `data/bridges` folder found by walking up from `data_loader.py`. If a CSV is missing, the loader falls back to `bridges.sqlite` in the same folder.

Facts checked against the files (`data_loader.data_summary()` reproduces them):

- **Bridges.** 200 in total: 111 Fair, 50 Good, 39 Poor. 140 are in Greater Boston and 60 in Western MA. All have coordinates.
- **Bridge ID.** `STRUCTURE_NUMBER_008`, a 15-character string such as `B160174WUDOTNBI`.
  - Characters 1-6 are the BR. DEPT. NO. (`B-16-017`); characters 7-9 are the BIN (`4WU`).
  - Every file is read as text, so leading zeros are kept.
- **History.**
  - 4,814 rows covering NBI 1992-2025, joined on `CURRENT_STRUCTURE_NUMBER_008`. Each row's own `STRUCTURE_NUMBER_008` is that year's numbering.
  - 1992-1996 cover only 8 bridges, so training starts in 1997. Coverage is 126 bridges in 1997, 188 in 2015 and 200 in 2025.
  - There are no duplicate bridge-years. 70 rows have every rating blank and are treated as missing.
- **Overall condition.**
  - The lowest of Items 58 (deck), 59 (superstructure), 60 (substructure) and 62 (culvert). Item 61 (channel) is excluded, as FHWA does.
  - Good is 7 or above, Fair is 5-6, Poor is 4 or below. `N` becomes `None`, never 0.
  - The rule reproduces the supplied condition for all 200 bridges, and the supplied `LOWEST_RATING` on all 1,374 history rows that have one.
- **Carried-forward inspections.** In 49.5% of consecutive-year records the Item 90 inspection date is unchanged. The rating was carried forward, not re-inspected. Each history row flags this as `inspection_carried_forward`.
- **Units.**
  - `deck_area` is in square metres (the published `DECK_AREA`), with `deck_area_sq_ft` and `deck_area_sq_yd` alongside. The SF and SY versions exist because MassDOT bid items in `DERIVED_unit_costs.csv` are priced per unit such as SF or SY.
  - `detour_km` is in km (Item 19): 199 means 199 km or more (4 bridges), and 0 means a ground-level bypass exists (21 bridges).
  - Coordinates are decimal degrees, with negative longitude.

## API

How every function behaves:

- **Return values.** Plain JSON-serializable Python: `int`, `float`, `str`, `bool`, `None`, lists and dicts. NumPy values are converted and missing values are `None`.
- **Caching.** Results are cached per process and returned as copies, so callers can modify them.
- **Probabilities** are between 0 and 1, never percentages.
- **Bridge IDs.** Any function that takes a `bridge_id` also accepts the report form `"B-16-017 4WU"`. An ambiguous form such as `"B-16-060"` (two bridges) is not resolved: `predict_risk` and `get_bridge_history_compact` return an `error` with the `candidates`, `get_bridge` returns `None`, and `get_bridge_history` returns `[]`.

### Integration contract (signatures from the plan)

| Function | Returns |
|---|---|
| `data_loader.get_bridges()` | `list[dict]`, 200 bridges, NBI 2025 |
| `data_loader.get_bridge_history(bridge_id, as_of_year=None)` | `list[dict]`, one row per NBI year up to `as_of_year` |
| `prediction.predict_risk(bridge_id, years=5, as_of_year=2025)` | `dict` |
| `prediction.predict_all_bridges(years=5, as_of_year=2025)` | `list[dict]`, 200 rows: not-yet-Poor by risk first, then Poor |
| `backtest.run_backtest(cutoff_year=2015, end_year=2025, top_k=20)` | `dict` |

### Extras

| Function | Use |
|---|---|
| `data_loader.get_bridge(bridge_id)` | One bridge record, or `None` |
| `data_loader.find_bridges(town=None, condition=None, cluster=None, limit=25)` | Compact filtered list |
| `data_loader.get_bridge_history_compact(bridge_id, as_of_year=None)` | Only the years in which a rating changed (about 0.9 KB) |
| `data_loader.get_elements(bridge_id)` | 2025 element condition states (104 bridges); never use for historical predictions |
| `data_loader.data_summary()` | The data facts above |
| `data_loader.feature_table(as_of_year)` | pandas DataFrame of predictive features for every bridge rated that year, built only from records up to that year |
| `prediction.predict_top_risks(years=5, as_of_year=2025, top_n=15, condition="Fair")` | Compact ranking (about 5 KB) |
| `prediction.transition_matrix(train_end_year=2025, unit="overall")` | Annual matrix and counts for a heatmap; `unit` is `overall`, `deck`, `superstructure`, `substructure` or `culvert` |
| `prediction.model_card(as_of_year=2025)` | Model description, calibration, assumptions and limits |
| `backtest.run_backtest_summary(cutoff_year=2015, end_year=2025, top_k=20)` | Headline numbers and the model's top-K picks (about 6 KB) |
| `backtest.run_backtest_windows(windows=((2010, 2015), (2015, 2020), (2020, 2025)), top_k=20)` | 5-year backtests |
| `backtest.compare_model_variants(cutoff_year, end_year, top_k=20, configs=None)` | Compare model variants on one window |
| `backtest.logistic_predictions(bridge_ids, cutoff_year, horizon)` | Logistic-regression comparison probabilities, trained only on windows complete by `cutoff_year` |
| `survival.survival_analysis(origin_year=2015, end_year=2025)` | Time to Poor for the bridges that were Fair in `origin_year`: Kaplan-Meier curves (all, rating 5, rating 6) with each model's mean predicted risk, the log-rank test, observed against expected events, and per-bridge times |
| `survival.survival_summary(origin_year=2015, end_year=2025)` | Compact version for the agent (about 3 KB) |
| `survival.survival_by_origin(origins=(2005, 2010, 2015, 2020), end_year=2025)` | Observed against expected events for several origin years |
| `survival.kaplan_meier(durations, events)`, `survival.logrank_test(durations, events, groups)` | The estimators, for any whole-year durations |
| `clear_caches()` in each of the four modules | Call all four after replacing the data files |

**Payload sizes (JSON):**
- Full outputs:
  - `get_bridges()`: 221 KB.
  - `predict_all_bridges(5)`: 764 KB.
  - `run_backtest()`: 318 KB.
  - `survival_analysis()`: 59 KB.
  - `get_bridge_history()` for one bridge: 22 KB.
- The compact functions return 0.8-8 KB. Send those to an LLM; send the full ones to code.

**Speed (measured on this laptop, one process):**
- First `predict_all_bridges(5)`: about 4-5 s. This fits the model and its calibration windows.
- Each new horizon: about 1-1.4 s.
- First `run_backtest()`: about 3.5 s. First `run_backtest_windows()`: about 12 s, because each window refits the Markov model, its calibration and the logistic regression.
- First `survival_analysis()` in a fresh process: about 3 s. `survival_by_origin()` adds about 7 s for the three other origin years.
- Cached calls: about 0.02 s.

Caches are per process, so warm them at server start (for example, call `predict_all_bridges(5)` and `run_backtest()`).

### Output fields

**`get_bridges()` record.**

| Group | Fields |
|---|---|
| Identity | `bridge_id`, `bdept_no`, `bin`, `town`, `cluster` |
| Condition | `current_rating` (lowest applicable component, 0-9), `condition` (Good/Fair/Poor), `lowest_components`, `component_ratings` (`deck`, `superstructure`, `substructure`, `culvert`), `channel_rating` (context only) |
| Age and traffic | `year_built`, `year_reconstructed`, `age` (2025 minus year built), `adt`, `adt_year`, `percent_trucks` |
| Size and detour | `deck_area` (m², same as `deck_area_m2`), `deck_area_sq_ft`, `deck_area_sq_yd`, `detour_km` |
| Location | `latitude`, `longitude`, `facility_carried`, `feature_crossed`, `location`, `owner_code` |
| Structure and status | `structure_kind`, `structure_type`, `open_closed_posted` (+ `_label`), `scour_critical_code` |
| Inspection | `inspection_date` (`"YYYY-MM"`), `inspection_frequency_months` |
| Provenance | `nbi_year`, `data_label` (`"DERIVED"`), `source` |

**`predict_risk()` / `predict_all_bridges()` record.**

| Field | Meaning |
|---|---|
| `risk_probability` | **Use this one.** Calibrated probability (0-1) of entering Poor at least once within `horizon_years` |
| `risk_interval_90` | 90% interval (5th-95th percentile) from parameter uncertainty |
| `risk_probability_raw`, `risk_interval_90_raw` | The same values before calibration |
| `risk_curve` | `[{years: 1..h, probability}]`: cumulative risk by year, for charts |
| `risk_by_component` | Each component's own risk (calibrated) |
| `observation_year`, `current_rating`, `current_condition`, `component_ratings`, `lowest_components` | The state the prediction starts from: the latest rated record up to `as_of_year` |
| `eligible_for_preventive` | `true` for Fair bridges, which form the preventive-maintenance pool |
| `already_poor` | Poor bridges have `risk_probability: null` (Fair-to-Poor risk does not apply). They need rehabilitation or replacement, not preventive work |
| `risk_rank_among_fair`, `risk_percentile_among_fair` | Rank among Fair bridges at this horizon |
| `elevated_risk` | Top quarter of Fair bridges (28 of 111) at this horizon; a relative flag, not a threshold |
| `historical_rating_change`, `historical_change_window` | Change in the lowest rating over the 10 years up to the state year |
| `trend` | The same window's drops, improvements, per-component changes and years at the current rating |
| `risk_factors` | Only what the model uses: component ratings and each one's own risk |
| `context` | Facts the default model does **not** use: trend, age, ADT, reconstruction |
| `explanation`, `evidence` | Plain-language sentences for the agent and the evidence panel |
| `source_records` | Dataset, bridge ID, NBI years and fields used |
| `warnings` | For example: stale record, already Poor, no record by `as_of_year` |
| `model`, `training_observations`, `model_details`, `calibration` | Provenance |

Edge cases:
- **No rated record by `as_of_year`** (possible only for historical as-of years): `risk_probability` is `None` and a warning explains why.
- **Unknown or ambiguous ID:** the function returns `{"error": ..., "candidates": [...], "risk_probability": None}`.
- **`years` outside 1-30:** raises `ValueError`.

**`run_backtest()`.**
- **Top-level keys.**
  - The contract keys: `cutoff_year`, `end_year`, `evaluated_bridges`, `excluded_bridges`, `actual_deterioration_events`, `top_k`, `model_metrics`, `baselines`, `bridge_results`, `warnings`.
  - Extras: `horizon_years`, `train_years`, `model`, `training_observations`, `correct_top_k_picks`, `event_rate`, `calibration`, `cohort_counts`, `not_in_cohort`, `excluded` (with reasons) and `rules` (the protocol in words).
  - `logistic_regression`: the comparison model's training origins, rows, events and standardized coefficients.
  - `comparison`: sentences generated from the numbers.
- **`model_metrics`.**
  - `hits_at_k`, `precision_at_k`, `recall_at_k`, plus tie-adjusted versions.
  - `average_precision`, `roc_auc`.
  - `brier_score` and `expected_events`, each with a `_raw` version.
  - `confusion_matrix_threshold`, `confusion_matrix_historical_rate`.
  - `calibration` bins, with a `_raw` version.
- **`baselines`.** `oldest_first`, `worst_rating_first`, `markov_rating_only` and `logistic_regression`, with the same ranking metrics, plus `random_expected_precision`. The two probabilistic ones also carry `brier_score` and `expected_events`.
- **`bridge_results`.** One entry per evaluated bridge, in model rank order:
  - **Identity:** `bridge_id`, `bdept_no`, `town`, `cluster`.
  - **State at cutoff:** `rating_at_cutoff`, `condition_at_cutoff`, `component_ratings_at_cutoff`, `age_at_cutoff`.
  - **Predictions:** `predicted_probability`, `predicted_interval_90`, `predicted_probability_raw`, `rating_only_markov_probability`, `logistic_regression_probability`.
  - **Ranks:** `model_rank`, `selected_by_model`, `oldest_first_rank`, `worst_rating_first_rank`, `logistic_regression_rank`.
  - **Outcome:** `actual_outcome`, `first_poor_year`, `years_to_poor`.
  - **Series:** `historical_condition_series` is `[{year, overall_rating, condition, phase}]` from 1997 to the end year. `phase` is `before_cutoff` or `after_cutoff`.

**`survival_analysis()`.**
- **`cohort`:** Fair bridges in the origin year, how many have follow-up, events and a count per follow-up status.
- **`groups`:** `all`, `rating_5` and `rating_6`, each with:
  - `curve`: one row per year with `at_risk`, `events`, `censored`, `survival` and `cumulative_incidence`, their 95% intervals (`null` before the first event), and `predicted_cumulative_risk` for each model.
  - `model_check`: for each model, `observed_events`, `expected_events`, `observed_to_expected` with its interval, `z`, `p_value` and `by_year`.
- **Also:** `logrank_rating_5_vs_6`, `models` (hazard scale and training years), `rules`, `findings` (sentences generated from the numbers), `bridges` (time, event and status per bridge) and `warnings`.

## For Person 1: agent tools

`prediction_tool_specs.TOOL_SPECS` defines 8 tools in the chat-completions `tools` format (Groq; xAI chat completions). `responses_tool_specs()` returns the same tools in the flat shape of xAI's Responses API, and `xai_sdk_tools()` builds them for the native `xai_sdk`. The plan's five agent tools keep their names:

- `get_bridges` (compact, filterable list; alias `find_bridges`)
- `get_bridge`
- `get_bridge_history`
- `predict_risk`
- `predict_all_bridges` (compact ranked list, `top_n` up to 200; alias `predict_top_risks`)
- `run_backtest`
- `run_backtest_windows`
- `time_to_poor` (the survival summary: "how quickly do Fair bridges become Poor?")

They point at the compact functions, so tool results stay small: about 1-8 KB with default arguments. `call_tool(name, arguments)` accepts the arguments as a dict or as the JSON string the model returns. Bad input comes back as `{"error": ...}` instead of an exception: unknown tool, invalid JSON, wrong argument names, `years` out of range, or an unknown bridge.

```python
import json
from prediction_tool_specs import TOOL_SPECS, call_tool

# client: any OpenAI-compatible chat client (Groq or xAI); add your own tools to TOOL_SPECS
response = client.chat.completions.create(model=MODEL, messages=messages, tools=TOOL_SPECS)
message = response.choices[0].message
if message.tool_calls:
    messages.append(message)  # the assistant turn that asked for the tools
    for call in message.tool_calls:
        result = call_tool(call.function.name, call.function.arguments)
        messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})
```

For the portfolio wrapper, call `prediction.predict_all_bridges(years)` in Python and keep the rows with `eligible_for_preventive`. Don't pass the 764 KB list to the model.

## For Person 3: financial engine and dashboard

```python
from data_loader import get_bridges
from prediction import predict_all_bridges

bridges = {b["bridge_id"]: b for b in get_bridges()}  # deck area, ADT, detour, location by bridge_id
candidates = [r for r in predict_all_bridges(years=5) if r["eligible_for_preventive"]]
for r in candidates:
    estimate_cost(r["bridge_id"], r["risk_probability"], years=r["horizon_years"])
```

Notes for the financial model:

- **Which probability.** Use `risk_probability` (the calibrated one), with the same `years` as the prediction horizon.
- **Poor bridges.** The 39 Poor bridges have `already_poor: true` and `risk_probability: null`, matching the team backend's mock. Keep them out of the preventive pool: they are rehabilitation or replacement needs, and the optimizer should not trade off mandatory safety work.
- **Ties.** Risk depends only on current component ratings, so bridges with the same ratings get the same risk.
  - The 111 Fair bridges take 23 distinct 5-year values.
  - Nine bridges tie at the top: all three components at 5, 19.9% (90% interval 16.4%-23.7%).
  - Cost, deck area, ADT and detour separate them in the financial model.

Dashboard mapping. The plan's mock-up cards map to these fields:

| Card | Field | Value on the main test |
|---|---|---|
| Current rating | `current_rating` | — |
| 5-year risk | `risk_probability` | — |
| Historical decline | `historical_rating_change` | — |
| Precision@20, model | `model_metrics.precision_at_k` | 25% |
| Precision@20, worst rating first | `baselines.worst_rating_first.precision_at_k` | 35% |
| Precision@20, oldest first | `baselines.oldest_first.precision_at_k` | 20% |
| Bridges evaluated | `evaluated_bridges` | 104 |
| Actual events | `actual_deterioration_events` | 21 |
| Correct top-20 picks | `correct_top_k_picks` | 5 |

Data for each page:

- **Historical time machine.**
  - `run_backtest()`: draw `bridge_results[*].historical_condition_series`, using `phase` to split before and after the cutoff.
  - Mark `selected_by_model`, `actual_outcome` and `first_poor_year`.
- **Bridge risk explorer.**
  - `predict_risk()`: `risk_curve`, `risk_interval_90`, `risk_by_component`, `evidence`.
  - `get_bridge_history()`: the yearly table.
- **Overview and map:** `get_bridges()` (coordinates and condition) and `predict_top_risks()`.
- **Transition heatmap:** `transition_matrix()`.
- **Time to Poor:** `survival_analysis()`. Draw `groups.<group>.curve[*].cumulative_incidence` as a step line with its interval, and `predicted_cumulative_risk.tipping_point_model` as the model's line.

**Wiring into the Docker backend (suggestion, not applied or tested here).** `docker-compose.yml` mounts only `./backend`, so these root-level modules are not visible inside the backend container. One way to wire them in:
- Add `pandas` and `numpy` to `backend/requirements.txt`; the image installs from it.
- In the `backend` service, add one line under `environment` and one under `volumes`, keeping the existing entries:

  ```yaml
      environment:
        # keep DATABASE_URL and CORS_ORIGINS
        PYTHONPATH: /prediction
      volumes:
        - ./backend:/code
        - .:/prediction:ro
  ```

  Backend code can then `import prediction`, and `data_loader` finds `/prediction/data/bridges` on its own.

The root `requirements.txt` serves only the Vercel function in `api/`. Serving predictions from Vercel would also need pandas, NumPy and the data files in that function's bundle.

## How the model works

1. **Target.** The probability that the FHWA overall condition is recorded as Poor (4 or below) at least once within *h* years. This is first passage, not "still Poor in year *h*".
2. **States.** Ratings 9, 8, 7, 6 and 5, plus one absorbing state, Poor. Making Poor absorbing turns P^h into a first-passage probability.
3. **Transitions.**
   - Only pairs of records exactly one NBI year apart are used, from 1997 up to the as-of year. A 5-year gap is never treated as one year, and unrated years break the chain.
   - As of 2025 the model trains on 4,446 bridge-year pairs: 12,509 component transitions from 199 bridges.
4. **Component chains.**
   - There is one annual matrix per component: deck, superstructure, substructure and culvert.
   - A bridge becomes Poor when its lowest component does, so risk is 1 - Π(1 - p_c(h)) over the components it has.
   - This assumes components move independently given their current ratings.
5. **Smoothing.**
   - Each component's rows are shrunk toward the pooled all-component rows with κ = 20 pseudo-observations. The pooled rows get a weak prior: half a count on "stay", half on "drop one".
   - Sparse states, such as rating 9 or culverts, therefore fall back to the pooled estimate smoothly.
   - κ is a fixed setting. On the pre-2015 validation windows, any κ from 5 to 100 changes average precision by at most 0.008.
6. **Uncertainty.** The model draws 300 samples from the Dirichlet posterior of every row, using the same hierarchy. `risk_interval_90` is the 5th-95th percentile of the resulting risks.
7. **Calibration.**
   - **Why.** The raw chain over-predicted the number of events in every past window, for example 34.5 expected against 21 observed for 2015→2025.
   - **Formula.** `risk_probability` applies one hazard-scale factor: P = 1 - (1 - P_raw)^λ. λ is fitted by maximum likelihood on earlier 5- and 10-year windows (cutoff 2003 or later) whose outcomes were complete by the as-of year.
   - **Ranking.** The transform is monotone, so it never changes the ranking.
   - **As of 2025:** λ = 0.5325, fitted on 7 windows from 2005 to 2025. Those windows had 91 observed events, against 91.1 expected after calibration and 155.4 raw.
   - **For the 2015 backtest:** λ = 0.5901, fitted on 2005-2010, 2010-2015 and 2005-2015 only.
8. **Personalisation.**
   - Effective-age bands (0-29, 30-59 and 60+ years since reconstruction or construction) were tested and did not help on pre-2015 validation, so they are off. `ModelConfig(age_bands=(0, 30, 60))` turns them on.
   - Traffic and structure-type segments were not added, to avoid over-splitting 200 bridges. The logistic-regression comparison uses them as features instead; see [its section](#logistic-regression-comparison-p2).
9. **Explanations.** `risk_factors` lists only model drivers. Trend, age, ADT and reconstruction are reported as `context`, because the model does not use them. This follows the plan's rule: don't claim age or traffic drive a prediction unless the model uses them.

Current output, for the 111 Fair bridges as of 2025:

| Horizon | Mean risk | Highest risk |
|---|---|---|
| 1 year | 1.6% | 4.5% |
| 3 years | 4.9% | 12.7% |
| 5 years | 8.3% | 19.9% |
| 10 years | 16.4% | 34.2% |

## Backtest results (measured)

### Main test: standing in 2015, predicting 2016-2025

- **Training:** annual transitions from 1997-2015 only, 2,555 bridge-year pairs.
- **Cohort:** the 105 bridges that were Fair in 2015.
  - Not in the cohort: 12 bridges with no 2015 record, 2 with an unrated 2015 record, 58 Good and 23 Poor.
- **Evaluated:** 104. One bridge was excluded: `A130240EFMUNNBI`, which has a 3-year gap in its follow-up records.
- **Outcome rule:**
  - 1 = any rated record in 2016-2025 shows Poor.
  - 0 = never Poor, with the last rated record in 2024 or later and no gap longer than 2 years.
  - Anything else is excluded, never counted as 0.
- **Events:** 21 bridges entered Poor (20.2%), with first-Poor years spread from 2016 to 2025.

| Method (top 20 of 104) | Hits | Precision@20 | Recall@20 | Tie-adjusted P@20 | Avg precision | ROC-AUC | Brier |
|---|---|---|---|---|---|---|---|
| Tipping Point model | 5 | 25% | 24% | 22.1% | 0.309 | 0.697 | 0.150 |
| Worst rating first | 7 | 35% | 33% | 33.3% | 0.321 | 0.723 | – |
| Oldest first | 4 | 20% | 19% | 20.0% | 0.283 | 0.597 | – |
| Lowest-rating Markov chain (uncalibrated) | 7 | 35% | 33% | 33.3% | 0.321 | 0.723 | 0.147 |
| Logistic regression (P2 comparison) | 5 | 25% | 24% | 25.0% | 0.336 | 0.713 | 0.161 |

Random selection would be expected to hit 20.2%, about 4 of 20.

Ties are broken by bridge ID for every method. The tie-adjusted column is the expected value under random tie-breaking. Worst-rating-first has only two distinct scores in a Fair cohort, so its raw P@20 depends on tie-breaking.

**The model did not beat worst-rating-first on this test.** It did beat oldest-first and random selection. The logistic regression had the highest average precision (0.336 against 0.321) but the same 5 of 20 hits as the model; see [its section](#logistic-regression-comparison-p2).
- **Why the baseline is hard to beat.** Ranking rating-5 bridges above rating-6 bridges captures most of the signal: 19 of the 21 events started at rating 5. The model's top 20 were all rating-5 bridges.
- **Where the model's extra ranking goes wrong.** Within rating 5, the model ranks bridges with several components at 5 highest, because of the independence assumption. In this cohort, bridges with a single component at 5 entered Poor most often. These figures were computed after the test and were not used to change the model:

  | Components at 5 | Entered Poor: 2015 cohort, 10 years | Entered Poor: 2000-2005 cohorts, 10 years |
  |---|---|---|
  | 1 | 11 of 27 | 44 of 112 |
  | 2 | 5 of 22 | 15 of 42 |
  | 3 | 3 of 8 | 9 of 15 |

  In the earlier cohorts, whose outcomes were known by 2015, bridges with all three components at 5 entered Poor most often (60%). A bridge counts once per cohort year there, so those rows are not independent. The 2015 pattern therefore did not show in the data available in 2015, and with 57 bridges it may be noise.

**Probabilities.**
- Calibration fixed most of the over-prediction: 22.6 expected events against 21 observed, where the raw chain predicted 34.5.
- Brier score: 0.150 calibrated, 0.168 raw.

Calibration by fifths of predicted risk:

| Mean predicted | 0.09 | 0.14 | 0.20 | 0.29 | 0.37 |
|---|---|---|---|---|---|
| Observed rate | 0.00 | 0.10 | 0.24 | 0.43 | 0.25 |
| Bridges | 21 | 21 | 21 | 21 | 20 |

Confusion matrices, with thresholds fixed before looking at outcomes:

- **0.5 ("more likely than not"):** flags nobody, because the highest calibrated risk was 0.41. TP 0, FP 0, TN 83, FN 21.
- **0.237, the event rate of the completed 2005-2015 window:** TP 14, FP 26, TN 57, FN 7. Precision 35%, recall 67%.

### Shorter 5-year windows (each retrained on data up to its own cutoff)

Each cell shows precision@20, average precision and ROC-AUC.

| Window | Bridges | Events | Model | Worst rating first | Oldest first | Logistic regression |
|---|---|---|---|---|---|---|
| 2010→2015 * | 82 | 7 | 20%, 0.189, 0.710 | 15%, 0.114, 0.624 | 5%, 0.086, 0.485 | 15%, 0.138, 0.617 |
| 2015→2020 | 104 | 7 | 10%, 0.120, 0.700 | 10%, 0.123, 0.742 | 5%, 0.075, 0.443 | 20%, 0.196, 0.820 |
| 2020→2025 | 113 | 14 | 20%, 0.221, 0.701 | 20%, 0.201, 0.706 | 15%, 0.237, 0.660 | 15%, 0.204, 0.713 |

\* 2010→2015 was one of the windows used to choose the model, so the model's lead there is not independent evidence.

| Window | λ | Expected events, calibrated (raw) | Observed | Brier, calibrated (raw) |
|---|---|---|---|---|
| 2010→2015 | 0.7572 | 11.6 (14.8) | 7 | 0.079 (0.086) |
| 2015→2020 | 0.5901 | 11.7 (18.7) | 7 | 0.064 (0.078) |
| 2020→2025 | 0.4876 | 8.9 (17.1) | 14 | 0.105 (0.104) |
| 2015→2025 | 0.5901 | 22.6 (34.5) | 21 | 0.150 (0.168) |

Reading:
- **Ranking.** Model ROC-AUC is about 0.70 in every window. On the windows not used for model selection (2015→2020, 2020→2025 and 2015→2025), the model ranks about as well as worst-rating-first or worse.
- **Against oldest-first.** The model beats oldest-first on every metric except average precision in 2020→2025.
- **Calibration.** It lowered the Brier score in three of the four windows. It under-predicted 2020→2025: 8.9 expected against 14 observed, after the 5-year event rate rose from 6.7% to 12.4%.
- **No method wins everywhere.** The logistic regression ranked best of all methods on 2015→2020 but below the model on 2010→2015. With 7-21 events per window, one or two bridges change these orderings.

### Logistic regression comparison (P2)

The plan's optional comparison: "compare against a logistic regression model using historical features". It is a comparison only; the main model was chosen before it existed and is not switched.

**Design.** The design was fixed in code before it was run on any evaluation window, and was not changed after.
- **Features.** Eight, each from that year's record or earlier (`data_loader.feature_table`):
  - lowest rating 5 rather than 6;
  - number of components at the lowest rating;
  - drop of the lowest rating over the previous 3 years;
  - any increase of the lowest rating in the previous 3 years (a repair);
  - age;
  - reconstruction on record;
  - log(1 + ADT);
  - steel structure.
- **Left out on purpose.** Years at the current rating and the count of decreases to date. Both grow with the length of the record from 1997, so they would differ between early training years and the test year for no physical reason.
- **Training rows.** The Fair cohort of every origin year from 2000 (the first year with a full 3-year look-back) whose outcome window ended by the cutoff. Each row is labelled with the backtest's own follow-up rule. For 2015→2025 that means origins 2000-2005 with their 10-year outcomes.
- **Fit.** L2 penalty λ = 1 on standardized features (scikit-learn's default C = 1, not tuned), fitted by Newton's method in NumPy. A test checks it against scikit-learn to 1e-6.
- **Caveat.** The same bridge appears at several origin years, so training rows are not independent.

| Window | Trained on origins | Training rows (bridges, events) | Expected vs observed events | Brier |
|---|---|---|---|---|
| 2010→2015 | 2000-2005 | 394 (87, 57) | 13.5 vs 7 | 0.097 |
| 2015→2020 | 2000-2010 | 794 (103, 111) | 16.5 vs 7 | 0.069 |
| 2020→2025 | 2000-2015 | 1,272 (131, 149) | 14.3 vs 14 | 0.106 |
| 2015→2025 | 2000-2005 | 394 (87, 104) | 29.8 vs 21 | 0.161 |

Standardized coefficients for the 2015→2025 test (positive raises the risk):

| Rating 5 | Components at lowest | 3-year decline | Recent improvement | Age | Reconstructed | log ADT | Steel |
|---|---|---|---|---|---|---|---|
| +0.73 | +0.26 | −0.06 | +0.20 | −0.04 | −0.23 | +0.38 | +0.33 |

Reading:
- **Ranking.** Mixed.
  - 2015→2025: the highest average precision (0.336) and a ROC-AUC of 0.713, between the model (0.697) and worst-rating-first (0.723). Its top 20 were all rating-5 bridges with 5 hits, and 10 of them overlap the model's top 20.
  - 2015→2020: the best of every method on every ranking metric (ROC-AUC 0.820, with only 7 events).
  - 2010→2015: ROC-AUC 0.617, below the model (0.710) and worst-rating-first (0.624). Its average precision of 0.138 is below the model's (0.189) but above worst-rating-first's (0.114).
- **Probabilities.** Worse than both Markov chains in all four windows (higher Brier), narrowly in 2020→2025 (0.106 against the model's 0.105). It has no recalibration step, so it carries the event rate of its training years forward.
  - It over-predicted the three windows where the rate fell, for example 29.8 expected against 21 observed for 2015→2025.
  - It matched 2020→2025: 14.3 expected against 14 observed.
- **What it learned.**
  - All four fits associated more components at the lowest rating with higher risk (+0.19 to +0.37), the same direction the Markov independence assumption gives. Three of those fits used only data up to 2015, which did not show the 2015 cohort's pattern (see the [components table](#main-test-standing-in-2015-predicting-2016-2025)).
  - Rating 5 rather than 6 was the strongest signal in every fit (+0.73 to +0.89).
  - Steel structures were consistently riskier (+0.29 to +0.43).
  - Age had almost no effect in three of the four fits.

The comparison does not change the conclusion: no method here clearly beats worst-rating-first, and a richer feature set did not separate itself with this little data.

### Survival analysis (P2): time to Poor

The plan's optional "advanced survival analysis". The backtest scores one horizon. This follows the same cohorts year by year, so its outcomes are the backtest's outcomes seen in more detail, not new evidence.

**Method** (`survival.py`; the rules were fixed before any result was looked at):
- **Time to Poor.** Years from the origin year to the first Poor record. Follow-up ends at the last rated record, or before a gap of more than 2 years between records; those bridges are censored.
- **Kaplan-Meier.** The share that has entered Poor by each year, with Greenwood 95% intervals on the log(-log) scale. A log-rank test compares bridges starting at rating 5 with those starting at 6.
- **Model check.** Each bridge's predicted risk curve, made with data up to the origin year, gives a hazard for each year. Summing the hazards over the years each bridge was still at risk gives the expected number of first-Poor events (E), which is compared with the observed number (O). O/E below 1 means the model expected too many. E differs from the backtest's expected count (22.6, a sum of 10-year probabilities) because it adds yearly hazards only over the years a bridge was still at risk.
- **Censoring barely matters here.** The history covers only bridges still in the 2025 inventory. In the 2015 cohort every bridge was followed to 2025 except `A130240EFMUNNBI`, censored after 2016 because of a 3-year gap. What the analysis adds is the timing.

**2015 cohort:** 105 bridges were Fair in 2015, and 21 entered Poor by 2025. Share that had entered Poor (the model columns are mean predicted risks):

| Years after 2015 | At risk | Observed, Kaplan-Meier (95% CI) | Model | Model before calibration | Lowest-rating chain |
|---|---|---|---|---|---|
| 1 | 105 | 2.9% (0.9-8.6%) | 2.3% | 3.8% | 3.0% |
| 3 | 100 | 3.8% (1.5-9.9%) | 6.7% | 11.0% | 8.8% |
| 5 | 97 | 6.7% (3.3-13.5%) | 11.1% | 17.8% | 14.2% |
| 10 | 87 | 20.2% (13.6-29.2%) | 21.6% | 33.1% | 26.5% |

By starting rating, over the 10 years:

| Starting rating | Bridges | Entered Poor | Observed by year 10 | Model mean | Expected events | O/E (95% CI) |
|---|---|---|---|---|---|---|
| 5 | 57 | 19 | 33.3% | 29.7% | 17.5 | 1.09 (0.66-1.70) |
| 6 | 48 | 2 | 4.3% | 12.0% | 5.9 | 0.34 (0.04-1.21) |
| All | 105 | 21 | 20.2% | 21.6% | 23.4 | 0.90 (0.56-1.37) |

The log-rank test of rating 5 against 6 gives χ² 13.6, p = 0.0002: 19 and 2 events observed, against 10.7 and 10.3 if the two curves were equal.

| Model, 2015 cohort | Expected | Observed | O/E (95% CI) | p |
|---|---|---|---|---|
| Tipping Point model (calibrated) | 23.4 | 21 | 0.90 (0.56-1.37) | 0.61 |
| Same model before calibration | 39.2 | 21 | 0.54 (0.33-0.82) | 0.003 |
| Lowest-rating chain (uncalibrated) | 29.3 | 21 | 0.72 (0.44-1.10) | 0.12 |

Reading:
- **Count: right after calibration.** The calibrated model expected 23.4 first-Poor events and 21 happened. Before calibration the chain expected 39.2, significantly too many (p = 0.003). That is the over-prediction the calibration step corrects.
- **Timing: too even.** The model expected 2.2 to 2.4 events every year (11.9 in years 1-5 and 11.5 in years 6-10). Observed: 7 in the first five years and 14 in the last five. The 5-year windows show the event rate rising after 2020, so this may be a change over calendar time rather than over the time a bridge spends at its rating. One cohort cannot separate the two.
- **Rating 6: too high.** The model's mean 10-year risk was 29.7% at rating 5 and 12.0% at rating 6, a ratio of 2.5. Observed, it was 33.3% and 4.3%, a ratio of 7.8. Rating 5 was about right: 17.5 expected and 19 observed. Rating 6 had 5.9 expected and 2 observed, which is not significant on its own with 2 events (p = 0.10).

**Other origin years.** Each model is trained only on data up to its origin year, and every cohort is followed to 2025. Each O/E cell has its 95% interval.

| Origin | Years | Bridges | Censored | Entered Poor | Kaplan-Meier | λ | Calibrated model O/E | Before calibration | Lowest-rating chain |
|---|---|---|---|---|---|---|---|---|---|
| 2005 | 20 | 76 | 0 | 35 | 46.1% | none | 0.64 (0.44-0.89) | 0.64 (0.44-0.89) | 0.83 (0.58-1.15) |
| 2010 | 15 | 82 | 1 | 26 | 32.0% | 0.7572 | 0.76 (0.50-1.12) | 0.58 (0.38-0.85) | 0.71 (0.46-1.04) |
| 2015 | 10 | 105 | 1 | 21 | 20.2% | 0.5901 | 0.90 (0.56-1.37) | 0.54 (0.33-0.82) | 0.72 (0.44-1.10) |
| 2020 | 5 | 113 | 0 | 14 | 12.4% | 0.4876 | 1.63 (0.89-2.73) | 0.80 (0.44-1.35) | 1.08 (0.59-1.81) |

Reading:
- No calibration window had finished by 2005, so the 2005 model is uncalibrated. Over 20 years it expected 55.0 events, and 35 happened.
- The calibrated model's O/E rises with the origin year, from 0.76 (2010) to 1.63 (2020). λ comes from earlier windows, and the 5-year event rate rose from 6.7% (2015→2020) to 12.4% (2020→2025), so the calibration lags the change. The backtest shows the same 2020→2025 under-prediction.
- The uncalibrated lowest-rating chain was closer to the observed count in 2005 and 2020, and the calibrated model in 2010 and 2015.
- Every row ends in 2025, so the rows share outcome years, and the 2005 and 2010 rows overlap the windows used to choose the model. They are not independent tests.

What this adds: the calibrated model got the 2015 cohort's 10-year count right, but not the timing within the decade or the split between ratings 5 and 6, and its calibration trails changes in the event rate. Rating 5 against rating 6 remains the strongest signal in the data.

### Model selection (pre-2015 windows only)

The model was chosen before the 2015→2025 test, using windows that ended by 2015. Each cell shows average precision and ROC-AUC.

| Window | Lowest-rating chain | + age bands | Component chains (chosen) | + age bands |
|---|---|---|---|---|
| 2005→2015 (76 bridges, 18 events) | 0.301, 0.626 | 0.334, 0.599 | 0.384, 0.675 | 0.383, 0.643 |
| 2008→2015 (82, 17) | 0.275, 0.644 | 0.263, 0.570 | 0.392, 0.719 | 0.397, 0.700 |
| 2010→2015 (82, 7) | 0.114, 0.624 | 0.147, 0.596 | 0.189, 0.710 | 0.159, 0.659 |

Out of sample, the simpler lowest-rating chain ranks exactly like worst-rating-first. It ranked better than the chosen model on 2015→2025, and on 2015→2020 apart from an equal precision@20. It was slightly worse on average precision in 2020→2025 (0.201 against 0.221). It was also about as well calibrated without any scaling (Brier 0.147 on 2015→2025). Switching to it now because of the 2015-2025 results would be tuning on the test set, so the choice made beforehand stays and the results are reported as they are.

For forward predictions from 2025, re-choosing the model on every window completed by 2025 would be legitimate. That has not been done.

## Leakage controls

- **Training:** only transitions whose later year is at or before the as-of year (the cutoff, in a backtest).
- **Bridge state:** the latest rated record at or before the as-of year. Age and reconstruction come from that same record, not from the 2025 inventory.
- **Calibration:** fitted only on windows that had finished by the as-of year.
- **Baselines:** use each bridge's 2015 record, not the 2025 inventory.
- **Outcomes:** read only records in (cutoff, end].
- **Never used for historical predictions:**
  - 2025 ratings and 2025 element data.
  - Current ADT.
  - Reconstructions after the cutoff.
  - Simulated work orders: the engine reads no `SIMULATED_*` file.
- **Logistic regression:** trains only on windows whose outcomes were complete by the cutoff, with features from records at or before each origin year. Its imputation values and scaling come from the training rows only.
- **Survival check:** the model curves are predictions as of the origin year; only the observed times come from later records.
- **Tests:**
  - `TestNoLeakage` sets every post-2015 rating to 0 (Poor) and checks that every as-of-2015 prediction, including its calibration, is unchanged.
  - The same tampering leaves the logistic regression's 2015 predictions unchanged.
  - It also leaves the survival check's model predictions unchanged, while its observed times change.
  - `feature_table(2010)` is identical whether or not later records exist.

## Limitations

- **Selection bias.** The history contains only bridges still in the 2025 inventory, so bridges replaced or removed before 2025 are missing. The backtest does not represent every Massachusetts bridge that existed in 2015. Survival analysis cannot fix this: censoring handles bridges whose records stop, not bridges missing from the file.
- **Carried-forward records.** About half of the annual records repeat the previous inspection, so many "no change" years are not new inspections.
- **Independence.** Components are assumed to move independently. The 2015 cohort suggests this over-ranks bridges with several components at the minimum. However, the logistic regression linked more components at the lowest rating to higher risk in every fit, and in the 2000-2005 cohorts bridges with all three components at 5 entered Poor most often. The 2015 pattern may be noise in a small cohort.
- **Constant rates.** The chains are time-homogeneous: rates are averaged over the training years, and changes in maintenance policy are not modelled. The survival check is consistent with this: the calibrated model's O/E rose from 0.76 for the 2010 cohort to 1.63 for the 2020 cohort.
- **Small sample.** 200 bridges and 7-21 events per window. One bridge moves precision@20 by 5 points.
- **Narrow intervals.** The 90% intervals cover transition-probability uncertainty only, not the calibration factor or the model's structure.
- **What it predicts.** Recorded ratings under historical maintenance patterns. Not structural failure, not what would happen without maintenance, and not the effect of a specific repair.
- **Element data.** `DERIVED_elements.csv` is a 2025 snapshot covering 104 bridges, so it cannot model deterioration over time.

## Tests

`python -m unittest discover -s tests` runs 64 tests in about 70 s. Together they cover all eight testing requirements in the plan.

- **Data.**
  - Rating parsing (`N` becomes `None`), the FHWA rule against the supplied condition, and the channel exclusion.
  - Leading zeros in IDs and the history join on `CURRENT_STRUCTURE_NUMBER_008`.
  - Unrated rows, the `as_of_year` filter, units and JSON.
- **Model.**
  - Matrix rows sum to 1 and Poor is absorbing.
  - Training uses only annual pairs up to the cutoff.
  - Probabilities stay in [0, 1], and first-passage risk never decreases as the horizon grows.
  - Calibration windows end by the as-of year, and calibration keeps the ranking.
- **Features.** `feature_table` matches a manual recomputation from the history and ignores later records.
- **Leakage.** Tampering with post-2015 records leaves the Markov model's, the logistic regression's and the survival check's as-of-2015 predictions unchanged.
- **Backtest.**
  - The metrics match scikit-learn, including ties, and are recomputed from actual outcomes.
  - Every label is re-derived from the raw history.
  - Cohort accounting and JSON output.
- **Logistic regression.**
  - The NumPy fit matches scikit-learn's `LogisticRegression` to 1e-6.
  - It trains only on windows complete by the cutoff.
  - Its probabilities stay in [0, 1].
- **Survival.**
  - Kaplan-Meier and the log-rank test reproduce a textbook example, the Freireich leukaemia remission data: survival 0.448 at week 23 and log-rank χ² 16.79. Both also match SciPy.
  - Byar's interval is within 1% of the exact Poisson interval.
  - On simulated data, O/E is close to 1 when the predicted hazards are right, and far below 1 when they are doubled.
  - Every bridge's time and event are re-derived from the raw history and agree with the backtest's labels.
  - Without censoring, the Kaplan-Meier share equals the backtest's event rate (2005→2015).
  - The model's 10-year value for each bridge equals what `predict_risk` serves.
- **Agent tools.**
  - Every tool spec maps to a function.
  - Each tool returns small JSON when called with JSON-string arguments.
  - Bad calls come back as `error` dicts.
  - Ambiguous IDs return candidates.
  - The helper functions are JSON-serializable.

## Not done (P2, optional in the plan)

The logistic regression comparison and the survival analysis are done (see above). Still open:

- Element-level deterioration modelling: not possible over time, because the element data is a 2025 snapshot.
- Environmental exposure: `PUBLIC_storm_events.csv` is in `data/bridges` but unused.
- Statewide dataset expansion: the Grokathon `stretch/` folder (not copied) has statewide 2025 files only.
- Survival regression: a hazard model with covariates, such as discrete-time proportional hazards, was not built. The survival analysis covers Kaplan-Meier curves, the log-rank test and the check of the model's yearly risk.

## Suggested demo framing

For "Would Tipping Point have worked in 2015?", show the measured numbers:

| Method | Top-20 picks that entered Poor |
|---|---|
| Model | 5 of 20 |
| Worst rating first | 7 of 20 |
| Oldest first | 4 of 20 |
| Logistic regression (comparison) | 5 of 20 |
| Random selection | about 4 of 20 |

Sorting by the current rating is a strong baseline. Claims the numbers support:

1. **The test is clean.** No information after 2015 is used (a test checks this), and every bridge is accounted for: 104 evaluated, 1 excluded, with reasons.
2. **Ranking is close to the best baseline.** The model ranks better than oldest-first and random selection, and close to worst-rating-first: ROC-AUC about 0.70 in every window, against 0.62-0.74 for worst-rating-first. A logistic regression on eight historical features did not clearly beat worst-rating-first or the model either: it was the best method in 2015→2020 and behind the model in 2010→2015.
3. **It adds probabilities.** The model gives calibrated probabilities for any horizon, with intervals and component-level evidence. The cost-of-waiting calculation needs those, and a rating sort cannot provide them. In the 2015 test it predicted 22.6 events and 21 happened.
4. **The survival check.** Counted year by year, the calibrated model expected 23.4 first-Poor events from the 2015 cohort, and 21 happened. It expected too many in the first five years (11.9 against 7) and among rating-6 bridges (5.9 against 2).

Don't present the model as beating the baselines.
