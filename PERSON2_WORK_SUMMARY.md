# Person 2 work summary: Tipping Point AI prediction engine

Everything built for the Person 2 role (data engineering, predictive modelling and historical backtesting), as of 5 December 2026.

- **Target repository:** [shivarv/grok-hackathon-dec5](https://github.com/shivarv/grok-hackathon-dec5), branch `feature/prediction`.
- **Data source:** [Enlaye/Grokathon `data/bridges`](https://github.com/Enlaye/Grokathon/tree/main/data/bridges).
- **Status:** nothing is committed or pushed; you push it yourself (commands in [section 12](#12-how-to-run-and-push)).
- **Full documentation:** [PREDICTION_README.md](PREDICTION_README.md) (API, output fields, method, every result, limitations).

Every number in this file was re-checked against fresh output of this code. See [REVIEW_CHECKLIST.md](REVIEW_CHECKLIST.md) for the requirement-by-requirement review.

## 1. At a glance

- About 3,600 lines of Python in five modules: data loading, the Markov prediction model, the 2015→2025 backtest with baselines, a logistic-regression comparison, a survival analysis, and tool definitions for the Groq agent.
- 64 tests, all passing (about 70 s).
- Every P0 and P1 item in the plan is done, plus two of the five optional P2 items: the logistic-regression comparison and the survival analysis.
- **Headline result.** Standing in 2015 and predicting 2016-2025, the model's top 20 contained 5 bridges that entered Poor. Worst-rating-first found 7, oldest-first 4, and random selection would expect about 4. The model does not beat the simple worst-rating baseline, and every document says so, as the plan requires.

## 2. Status against the plan

### P0: must complete

| Plan item | Status | Where |
|---|---|---|
| Data loading and historical joins | Done | `data_loader.py`; history joined on `CURRENT_STRUCTURE_NUMBER_008` |
| Condition rating preprocessing | Done | FHWA rule: lowest of Items 58/59/60/62; `N` becomes `None`, never 0 |
| Markov transition matrix | Done | One annual chain per component; `prediction.transition_matrix()` |
| Deterioration probability calculation | Done | First passage to Poor; `prediction.predict_risk()` |
| Valid 2015-2025 backtest | Done | `backtest.run_backtest()` |
| Baseline comparison | Done | Oldest first, worst rating first, and the plain lowest-rating chain |
| Integration functions | Done | The five contract functions, plus 8 agent tools |

### P1: complete if time permits

| Plan item | Status | Where |
|---|---|---|
| Age-adjusted transition probabilities | Built and tested. Off by default because it did not help on the pre-2015 validation windows | `ModelConfig(age_bands=(0, 30, 60))` |
| Historical trend features | Done | `trend` and `historical_rating_change` in every prediction; `data_loader.feature_table()` |
| Multiple backtesting periods | Done | `backtest.run_backtest_windows()`: 2010→2015, 2015→2020, 2020→2025 |
| Probability calibration metrics | Done | Brier score, calibration bins, expected against observed events, hazard-scale calibration |
| Prediction explanations and uncertainty indicators | Done | `explanation`, `evidence`, `risk_factors` and a 90% interval (`risk_interval_90`) |

### P2: optional

| Plan item | Status |
|---|---|
| Logistic regression comparison | Done ([section 6](#logistic-regression-comparison-p2)) |
| Advanced survival analysis | Done: Kaplan-Meier curves, log-rank test and a yearly check of the model ([section 6](#survival-analysis-p2-time-to-poor)). A survival regression with covariates was not built. |
| Element-level deterioration modelling | Not possible over time: `DERIVED_elements.csv` is a 2025 snapshot of 104 bridges |
| Environmental exposure analysis | Not done: `PUBLIC_storm_events.csv` is in the data but unused |
| Statewide dataset expansion | Not done: the Grokathon `stretch/` folder has statewide 2025 files only, with no history |

### Testing requirements (plan section 12)

| Requirement | Tests |
|---|---|
| Bridge IDs retain leading zeros | `test_historical_ids_keep_leading_zeros`, `test_ids_are_strings_with_original_format` |
| Transition matrix rows sum to 1 | `test_rows_sum_to_one_and_poor_absorbs` |
| Probabilities are between 0 and 1 | `test_probabilities_bounded` (model and backtest), `test_structure_bounds_and_json` (survival) |
| First-passage risk does not decrease as the horizon grows | `test_first_passage_non_decreasing_in_horizon` |
| No future information enters historical predictions | `TestNoLeakage` (model and survival), `test_future_records_do_not_change_logistic_predictions`, `test_features_use_only_past_records` |
| Missing ratings are handled correctly | `test_not_applicable_is_never_zero`, `test_missing_ratings_are_unrated_not_zero` |
| Backtest metrics come from actual outcomes | `test_metrics_recomputed_from_actual_outcomes`, `test_outcomes_match_history`, `test_follow_up_rule_matches_history` |
| All functions return JSON-serializable results | `test_json_serializable`, `test_contract_keys_and_json`, `test_contract_fields_and_json`, `test_matrix_json`, `test_helper_functions_are_json_serializable` |

## 3. Files delivered

| File | Lines | What it does |
|---|---|---|
| `data_loader.py` | 1,000 | Reads `data/bridges`, applies the FHWA condition rule, joins the rating history and builds leak-free per-year features. Contract: `get_bridges()`, `get_bridge_history()`. |
| `prediction.py` | 966 | Component-level Markov chains with first passage to Poor, smoothing, posterior intervals, calibration and explanations. Contract: `predict_risk()`, `predict_all_bridges()`. |
| `backtest.py` | 817 | The historical time machine: baselines, tie-adjusted metrics, 5-year windows, model-selection variants and the logistic-regression comparison. Contract: `run_backtest()`. |
| `survival.py` | 632 | Time to Poor: Kaplan-Meier curves, the log-rank test and a year-by-year check of the model. |
| `prediction_tool_specs.py` | 176 | 8 agent tools (chat-completions shape for Groq/xAI, plus converters for xAI's Responses API and `xai_sdk`), and `call_tool()`. |
| `prediction_engine.py` | 23 | The five contract functions in one module, for the team backend's `PREDICTION_MODULE`. |
| `tests/` | 5 files | 64 tests: data 18, model 12, backtest 14, survival 15, agent tools 5. |
| `requirements-prediction.txt` | | pandas and NumPy. scikit-learn and SciPy are optional, for test cross-checks only. |
| `PREDICTION_README.md` | | Full documentation. |
| `data/bridges/` | 11 files | Copy of the Grokathon data folder: the CSVs plus `README.md`, `DATA_DICTIONARY.md` and `SOURCES.csv`. |
| `PERSON2_WORK_SUMMARY.md` | | This file. |

The contract functions use the plan's exact signatures:

| Function | Returns |
|---|---|
| `data_loader.get_bridges()` | 200 bridges, NBI 2025 |
| `data_loader.get_bridge_history(bridge_id, as_of_year=None)` | One row per NBI year up to `as_of_year` |
| `prediction.predict_risk(bridge_id, years=5, as_of_year=2025)` | Calibrated probability, 90% interval, risk curve, drivers and evidence |
| `prediction.predict_all_bridges(years=5, as_of_year=2025)` | 200 rows, not-yet-Poor bridges by risk first |
| `backtest.run_backtest(cutoff_year=2015, end_year=2025, top_k=20)` | Cohort, metrics, baselines, per-bridge results and warnings |

All outputs are plain JSON-serializable Python, probabilities are between 0 and 1, and results are cached per process.

## 4. Data handling

Checked against the files; `data_loader.data_summary()` reproduces these facts.

- **Bridges.** 200: 111 Fair, 50 Good and 39 Poor; 140 in Greater Boston and 60 in Western MA.
- **IDs.** Every file is read as text, so leading zeros survive. History joins on `CURRENT_STRUCTURE_NUMBER_008`. Report-style IDs such as `"B-16-017 4WU"` are accepted.
- **History.** 4,814 rows covering NBI 1992-2025. 1992-1996 cover only 8 bridges, so training starts in 1997 (126 bridges; 188 by 2015, 200 by 2025).
- **Condition rule.** The lowest of deck, superstructure, substructure and culvert, with the channel excluded as FHWA does. It reproduces the supplied condition for all 200 bridges and the supplied lowest rating on all 1,374 history rows that have one.
- **Missing ratings.** `N` (not applicable) becomes `None`, never 0. The 70 history rows with every rating blank are treated as missing.
- **Carried-forward inspections.** In 49.5% of consecutive-year records the inspection date is unchanged, so the rating was carried forward rather than re-inspected. Each row flags this.
- **Not used.** The `SIMULATED_*` files and the storm events are never read.

## 5. The model

- **Target.** The probability that a bridge's NBI rating is recorded as Poor (4 or below) at least once within *h* years. It does not predict structural failure.
- **Chains.** One annual transition matrix per component, with states 9, 8, 7, 6, 5 and an absorbing Poor state. A bridge's risk is 1 − Π(1 − p_c(h)), which assumes the components move independently.
- **Training.** Only pairs of records exactly one NBI year apart. As of 2025: 4,446 bridge-year pairs, 12,509 component transitions, 199 bridges.
- **Smoothing and uncertainty.** Component rows are shrunk toward the pooled rows (κ = 20). 300 posterior samples give the 90% interval.
- **Calibration.** P = 1 − (1 − P_raw)^λ, with λ fitted only on windows that had finished by the as-of year. As of 2025, λ = 0.5325 from 7 windows: 91 events observed, 91.1 expected after calibration, 155.4 before.
- **Model choice.** Component chains were chosen over a lowest-rating chain and age-adjusted variants using pre-2015 windows only.

Current output for the 111 Fair bridges, as of 2025:

| Horizon | Mean risk | Highest risk |
|---|---|---|
| 1 year | 1.6% | 4.5% |
| 3 years | 4.9% | 12.7% |
| 5 years | 8.3% | 19.9% |
| 10 years | 16.4% | 34.2% |

Nine bridges tie at the top 5-year risk: all three components at 5, 19.9% (90% interval 16.4-23.7%).

## 6. Results

### Main backtest: standing in 2015, predicting 2016-2025

Trained on 1997-2015 only (2,555 bridge-year pairs). 105 bridges were Fair in 2015: 104 were evaluated, 1 was excluded for a 3-year gap in its records, and 21 entered Poor.

| Method | Top-20 hits | Precision@20 | Avg precision | ROC-AUC | Brier |
|---|---|---|---|---|---|
| Tipping Point model | 5 | 25% | 0.309 | 0.697 | 0.150 |
| Worst rating first | 7 | 35% | 0.321 | 0.723 | – |
| Oldest first | 4 | 20% | 0.283 | 0.597 | – |
| Lowest-rating chain | 7 | 35% | 0.321 | 0.723 | 0.147 |
| Logistic regression | 5 | 25% | 0.336 | 0.713 | 0.161 |
| Random selection | about 4 | 20.2% | | | |

- The model **did not beat worst-rating-first**. It beat oldest-first and random selection. 19 of the 21 events started at rating 5.
- The calibrated probabilities predicted 22.6 events, and 21 happened. The uncalibrated chain predicted 34.5.

### 5-year windows (precision@20, average precision, ROC-AUC)

| Window | Model | Worst rating first | Oldest first | Logistic regression |
|---|---|---|---|---|
| 2010→2015 * | 20%, 0.189, 0.710 | 15%, 0.114, 0.624 | 5%, 0.086, 0.485 | 15%, 0.138, 0.617 |
| 2015→2020 | 10%, 0.120, 0.700 | 10%, 0.123, 0.742 | 5%, 0.075, 0.443 | 20%, 0.196, 0.820 |
| 2020→2025 | 20%, 0.221, 0.701 | 20%, 0.201, 0.706 | 15%, 0.237, 0.660 | 15%, 0.204, 0.713 |

\* One of the windows used to choose the model.

### Logistic regression comparison (P2)

- **Design.** Eight features from records at or before each origin year: rating 5 rather than 6, components at the lowest rating, 3-year decline, recent improvement, age, reconstruction, log traffic and steel. L2 penalty λ = 1, not tuned. Fitted in NumPy; a test matches scikit-learn to 1e-6. Trained only on cohorts whose outcomes were complete by the cutoff (2000-2005 for the 2015 test).
- **Ranking.** The highest average precision on 2015→2025 (0.336), but the same 5 of 20 hits as the model. Best of all methods on 2015→2020, behind the model on 2010→2015.
- **Probabilities.** The worst Brier score of the three probabilistic methods in all four windows.
- **Strongest signal.** Rating 5 rather than 6 in every fit (standardized coefficient +0.73 to +0.89).
- The main model was not switched.

### Survival analysis (P2): time to Poor

The same 2015 cohort, followed year by year: 105 bridges, one of them censored after 2016 by a 3-year gap.

| Years after 2015 | Observed, Kaplan-Meier (95% CI) | Model, mean predicted |
|---|---|---|
| 1 | 2.9% (0.9-8.6%) | 2.3% |
| 3 | 3.8% (1.5-9.9%) | 6.7% |
| 5 | 6.7% (3.3-13.5%) | 11.1% |
| 10 | 20.2% (13.6-29.2%) | 21.6% |

- **The count is right after calibration.** 23.4 first-Poor events expected and 21 observed (observed/expected 0.90, 95% CI 0.56-1.37). Before calibration the chain expected 39.2 (0.54, p = 0.003).
- **The timing is too even.** 11.9 events expected in years 1-5 against 7 observed, and 11.5 expected in years 6-10 against 14 observed.
- **Rating 6 is over-predicted.** 5.9 expected and 2 observed among 48 bridges (p = 0.10). Rating 5 was about right: 17.5 expected, 19 observed. The log-rank test separates the two ratings strongly (χ² 13.6, p = 0.0002).
- **Calibration lags change.** For the 2010, 2015 and 2020 cohorts, the calibrated model's observed/expected was 0.76, 0.90 and 1.63, as the event rate rose after 2020.

## 7. For Person 1: the Groq agent

- `prediction_tool_specs.TOOL_SPECS` defines 8 tools in the chat-completions format (Groq; xAI chat completions); `responses_tool_specs()` and `xai_sdk_tools()` give the xAI Responses / native SDK forms: `get_bridges`, `get_bridge`, `get_bridge_history`, `predict_risk`, `predict_all_bridges`, `run_backtest`, `run_backtest_windows` and `time_to_poor`.
- `call_tool(name, arguments)` runs a tool from the model's arguments, given as a dict or as the JSON string the model returns. Bad input comes back as `{"error": ...}` instead of an exception.
- The tools point at compact functions, so results stay small: about 1-8 KB with default arguments. The README has a ready tool-calling loop.

## 8. For Person 3: financial engine and dashboard

- **Which probability.** Use `risk_probability` (calibrated) from `predict_all_bridges(years)`, keeping the rows with `eligible_for_preventive`. The 39 Poor bridges have `risk_probability: null` (as the team backend's mock does). They are rehabilitation or replacement needs, not preventive candidates.
- **Dashboard values on the main test.** Precision@20: model 25%, worst rating first 35%, oldest first 20%. Bridges evaluated: 104. Actual events: 21. Correct top-20 picks: 5. These replace the plan's mock-up numbers (70%, 50%, 40%, 80, 25 and 14), which the plan marks as fictional.
- **Data for each page.** The time machine uses `run_backtest()` (each bridge's condition series, split before and after the cutoff). The risk explorer uses `predict_risk()` (risk curve, interval and evidence). The heatmap uses `transition_matrix()`. A time-to-Poor chart can use `survival_analysis()`.
- **Docker.** The backend container mounts only `./backend`. The README suggests a way to wire the modules in; it was not applied or tested.

## 9. Tests

`python -m unittest discover -s tests` runs 64 tests in about 70 s.

| File | Tests | Covers |
|---|---|---|
| `test_data_loader.py` | 18 | Rating parsing, the FHWA rule, channel exclusion, leading zeros, the history join, unrated rows, the `as_of_year` filter, units, JSON, report-style IDs, the feature table |
| `test_prediction.py` | 12 | Matrix rows and the absorbing Poor state, the training window, probability bounds, monotone horizons, Poor bridges, contract fields, invalid input, calibration windows and ranking, no leakage |
| `test_backtest.py` | 14 | Metrics against scikit-learn (with ties), tie-adjusted hits, Brier, contract keys, cohort accounting, metrics recomputed from outcomes, every label re-derived from the raw history, windows, the logistic fit and its leakage |
| `test_survival.py` | 15 | Kaplan-Meier and the log-rank test against a textbook example and SciPy, Byar's interval, a simulated calibration check, times re-derived from the history, agreement with the backtest, no leakage |
| `test_tool_specs.py` | 5 | Every spec maps to a function, small JSON results, error dicts, ambiguous IDs, JSON helpers |

## 10. What not to claim

- Don't present the model as beating the baselines. It ranks close to worst-rating-first, and adds calibrated probabilities, intervals and evidence that a rating sort cannot give.
- It predicts recorded NBI ratings under historical maintenance patterns. It does not predict structural failure, declare bridges unsafe, or estimate the effect of a repair.
- **Selection bias.** The history contains only bridges still in the 2025 inventory.
- **Small sample.** 200 bridges and 7-21 events per window; one bridge moves precision@20 by 5 points.
- **Independence.** Components are assumed to move independently. In the 2015 cohort, bridges with a single component at 5 entered Poor most often. In the 2000-2005 cohorts, bridges with all three components at 5 did.
- **Constant rates.** Rates are averaged over the training years, and the calibration lags changes such as the higher event rate after 2020.

## 11. Corrections made during review

Problems found while checking the work, all fixed:

- The backtest's description of its follow-up rule said a 2025 record was required, while the code accepted 2024 or later. The text was corrected, and a test now re-derives every label from the raw history.
- README wording that overstated things was fixed: how ambiguous IDs behave in each function, tool sizes ("with default arguments"), the list of Grokathon folders not copied, and several result descriptions.
- A claim that pre-2015 data did not show the 2015 "components at 5" pattern was replaced with counts (2000-2005 cohorts: 44 of 112, 15 of 42 and 9 of 15 for one, two and three components at 5).
- The test count, the documented output keys and a docstring's payload size were brought up to date.
- In the survival module, the leakage test exposed a crash when a test statistic is undefined; it now reports "undefined". Intervals before the first event, which showed a misleading "0.0-0.0", are now `null`.

## 12. How to run and push

Run:

```powershell
pip install -r requirements-prediction.txt
```

```powershell
python backtest.py
```

```powershell
python survival.py
```

```powershell
python -m unittest discover -s tests
```

`python prediction.py` prints the model card and the 10 Fair bridges with the highest 5-year risk.

Push (you do this yourself). All files are untracked on `feature/prediction`; `.gitignore` already excludes `__pycache__`:

```powershell
git add PREDICTION_README.md PERSON2_WORK_SUMMARY.md REVIEW_CHECKLIST.md backtest.py data_loader.py prediction.py prediction_engine.py survival.py prediction_tool_specs.py requirements-prediction.txt tests/ data/
```

```powershell
git commit -m "Add Person 2 prediction engine: data loader, Markov model, backtest, survival analysis, agent tools"
```

```powershell
git push -u origin feature/prediction
```

Leave `data/` out of `git add` if the team repository should not hold a copy of the data.
