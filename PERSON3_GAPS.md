# Person 3: what was missing from the plan, and what this branch adds

Branch `feature/person3-integration`, made from `ui-layer` (5 December 2026). Nothing is committed or pushed.

## Already done on `ui-layer`

| Plan item | Where |
|---|---|
| Bid-price analysis; preventive cost = quantity × MassDOT unit price | `backend/app/tipping_point/financial.py` |
| Cost of waiting `P×R`; acting `C + P(1−E)R`; net benefit; break-even `C/(P×R)` | `financial.py` `estimate_cost()` |
| Sensitivity: horizon, effectiveness, treatment quantity, preventive cost, rehabilitation cost | Keyword overrides + Cost of Doing Nothing page sliders |
| Traffic-detour exposure `ADT × detour` | `financial.py` |
| 0/1 knapsack by SciPy MILP, exact DP fallback, greedy labelled heuristic | `optimizer.py` |
| Selected, deferred, excluded, mandatory bridges; allocated and remaining budget; net benefit; assumptions; method | `optimize_budget()` |
| Mandatory (Poor or scour-critical) never traded off; negative-benefit and insufficient-data projects excluded | `optimizer.py`, `portfolio.py` |
| Append-only audit log with reviewer, timestamp and assumptions | `audit.py`, Human review card |
| Pages: overview, time machine, risk explorer, cost of doing nothing, investment planner, assistant, approval | `frontend/src/features/tipping-point/` |

The plan says Streamlit; the team built React + FastAPI instead. That is a stack choice, not missing functionality, so it was left alone.

## Gaps found and fixed here

| Gap (plan item) | Fix |
|---|---|
| Ran on the MOCK risk model, not Person 2's (P0 "end-to-end investment recommendation") | Person 2 modules copied to `backend/person2/`; default `PREDICTION_MODULE=person2.prediction_engine` in `app/core/config.py` and `docker-compose.yml`; Vercel `includeFiles` now bundles `backend/person2`. The mock stays available by setting `PREDICTION_MODULE=app.tipping_point.mocks.prediction`. |
| "Elevated-risk bridges" (Page 1) used a fixed P ≥ 0.5, which gives 0 with the calibrated model (highest 5-year risk 0.20) | `portfolio.py` uses the model's own `elevated_risk` flag (top quarter of Fair bridges by risk). The summary threshold is the lowest flagged risk, so the existing card and filter work unchanged. With the mock, the fixed 0.5 is still used. |
| Time machine (Page 2) read mock-only keys, so it was blank with the plan's `run_backtest()` contract; no per-bridge trajectories, horizon or training cutoff | `BacktestSection.jsx` normalizes the plan contract (and still accepts the mock), adds a "Historical condition trajectory" chart for each flagged bridge, and shows the training cutoff and horizon. |
| Risk explorer (Page 3): risk factors and supporting inspection evidence were never shown | Bridge view adds "Why this risk: model evidence": explanation, 90% interval, risk factors, evidence, context and source records, all from `predict_risk()`. |

## Verified (team backend code run on the real model, bundled data)

- Overview: 200 bridges (50 Good, 111 Fair, 39 Poor), 28 elevated-risk, 39 routed to engineering review, 75 favourable projects.
- Optimizer at $2,000,000: MILP, 13 selected, 62 deferred, 86 excluded, 39 mandatory, $401.59 left, expected net benefit $11.29M. At $1,400,000 (−30%): 9 selected, $8.38M.
- Backtest 2015→2025: 104 evaluated, 21 events, 5 model hits; all 20 flagged bridges carry a condition series.
- Cost of B160174WUDOTNBI over 5 years: P 0.199, C $1.10M, R $52.1M, net benefit $4.08M; 7 evidence lines, 4 risk factors.

## Not verified / still open

- The frontend was **not built or run**: no Node packages are installed here. Run `npm install` and `npm run dev` in `frontend/` and open the Time machine and Cost of Doing Nothing pages.
- Docker is not installed here, so the stack was not started in containers. The backend code was run directly in Python with a stand-in for `app.core.config`, since `pydantic_settings` is not installed.
- The `ui-layer` pins pandas 2.2.3 / NumPy 2.1.3; the Person 2 tests ran on pandas 2.3.3 / NumPy 2.3.3.
- `backend/person2/` is a copy of the root modules on `feature/prediction`. After both branches merge, keep one copy (this one, since Docker and Vercel see it).
- The Grok assistant page still uses Person 1's mock agent; that is Person 1's module.
- Not built: P1 "dynamic budget comparison" side by side, and "funding justification generation" (Module 6, Person 1).
