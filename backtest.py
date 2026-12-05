"""Historical "time machine" backtest for Tipping Point AI (Person 2 module).

Question: standing in ``cutoff_year`` with only the data available then,
which Fair bridges would the model have flagged, and did they actually
enter Poor by ``end_year``?

Protocol (default 2015 -> 2025):

1. Train the Markov model only on annual transitions whose later year is
   <= cutoff_year (1997-2015).
2. Cohort: bridges with a rated NBI record in cutoff_year whose FHWA
   condition was Fair (lowest of Items 58/59/60/62 = 5 or 6).
3. Predict each bridge's probability of entering Poor within
   ``end_year - cutoff_year`` years, using only its records <= cutoff_year.
4. Outcome from the records in (cutoff_year, end_year] only: 1 if any rated
   record in that range is Poor; 0 only with sufficient follow-up (the last
   rated record is no earlier than ``end_year - (max_gap - 1)``, i.e. 2024 or
   2025 for the default 2025 end, and no gap between rated records is longer
   than ``max_gap`` years); otherwise the bridge is excluded, never silently
   labelled 0.
5. Compare against "oldest first" (age in cutoff_year from that year's
   record) and "worst rating first" (lowest rating in cutoff_year), plus the
   plain lowest-rating Markov chain and a logistic regression on historical
   features (plan P2), on the same cohort and the same K.
   Ties are broken by bridge id for every method; tie-adjusted (expected,
   random tie-break) precision is reported as well.

All numbers come from the data at run time; nothing is hard-coded.
"""

from __future__ import annotations

import copy
import math
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

import data_loader as dl
import prediction as pr

DEFAULT_MAX_GAP = 2
DEFAULT_THRESHOLD = 0.5  # fixed a priori ("more likely than not"); not tuned on outcomes


# ---------------------------------------------------------------------------
# Metrics (NumPy implementations; tests cross-check them against scikit-learn)
# ---------------------------------------------------------------------------


def _ranking(scores: dict[str, float], ids: list[str]) -> list[str]:
    """Highest score first; ties broken by bridge id (ascending) for every method."""
    return sorted(ids, key=lambda b: (-scores[b], b))


def precision_recall_at_k(ranked: list[str], labels: dict[str, int], k: int) -> dict[str, Any]:
    k = min(k, len(ranked))
    hits = sum(labels[b] for b in ranked[:k])
    positives = sum(labels.values())
    return {
        "k": k,
        "hits_at_k": int(hits),
        "precision_at_k": hits / k if k else None,
        "recall_at_k": hits / positives if positives else None,
    }


def tie_adjusted_hits_at_k(scores: dict[str, float], labels: dict[str, int], k: int) -> float:
    """Expected hits in the top k when ties are broken uniformly at random."""
    groups: dict[float, list[str]] = {}
    for b, s in scores.items():
        groups.setdefault(s, []).append(b)
    remaining, expected = min(k, len(scores)), 0.0
    for s in sorted(groups, reverse=True):
        members = groups[s]
        pos = sum(labels[b] for b in members)
        if len(members) <= remaining:
            expected += pos
            remaining -= len(members)
        else:
            expected += remaining * pos / len(members)
            remaining = 0
        if remaining == 0:
            break
    return expected


def average_precision(y_true: list[int], y_score: list[float]) -> float | None:
    """Same definition as sklearn.metrics.average_precision_score (ties = one threshold)."""
    y = np.asarray(y_true, dtype=float)
    s = np.asarray(y_score, dtype=float)
    n_pos = y.sum()
    if n_pos == 0:
        return None
    order = np.argsort(-s, kind="mergesort")
    y, s = y[order], s[order]
    distinct = np.where(np.diff(s))[0]
    idx = np.r_[distinct, len(s) - 1]
    tps = np.cumsum(y)[idx]
    fps = (idx + 1) - tps
    precision = tps / (tps + fps)
    recall = tps / n_pos
    recall_prev = np.r_[0.0, recall[:-1]]
    return float(np.sum((recall - recall_prev) * precision))


def roc_auc(y_true: list[int], y_score: list[float]) -> float | None:
    """Mann-Whitney AUC; ties count one half (same as sklearn.metrics.roc_auc_score)."""
    y = np.asarray(y_true, dtype=int)
    s = np.asarray(y_score, dtype=float)
    pos, neg = s[y == 1], s[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    greater = (pos[:, None] > neg[None, :]).sum()
    ties = (pos[:, None] == neg[None, :]).sum()
    return float((greater + 0.5 * ties) / (len(pos) * len(neg)))


def brier_score(y_true: list[int], y_prob: list[float]) -> float | None:
    if not y_true:
        return None
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(y_prob, dtype=float)
    return float(np.mean((p - y) ** 2))


def confusion_at_threshold(y_true: list[int], y_prob: list[float], threshold: float) -> dict[str, Any]:
    y = np.asarray(y_true, dtype=int)
    pred = (np.asarray(y_prob, dtype=float) >= threshold).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    return {
        "threshold": threshold,
        "true_positive": tp,
        "false_positive": fp,
        "true_negative": tn,
        "false_negative": fn,
        "precision": tp / (tp + fp) if (tp + fp) else None,
        "recall": tp / (tp + fn) if (tp + fn) else None,
    }


def calibration_table(y_true: list[int], y_prob: list[float], n_bins: int = 5) -> list[dict[str, Any]]:
    """Equal-count bins of predicted risk vs. observed event rate."""
    if not y_true:
        return []
    frame = pd.DataFrame({"y": y_true, "p": y_prob}).sort_values("p", kind="mergesort").reset_index(drop=True)
    bins = np.array_split(np.arange(len(frame)), min(n_bins, len(frame)))
    rows = []
    for k, idx in enumerate(bins, start=1):
        part = frame.iloc[idx]
        rows.append(
            {
                "bin": k,
                "bridges": int(len(part)),
                "mean_predicted": float(part["p"].mean()),
                "observed_rate": float(part["y"].mean()),
                "predicted_range": [float(part["p"].min()), float(part["p"].max())],
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Cohort and outcomes
# ---------------------------------------------------------------------------


def _outcome(bridge_id: str, cutoff_year: int, end_year: int, max_gap: int) -> dict[str, Any]:
    # Only records up to end_year are read, so a window never peeks past its own end.
    rows = dl.history_for(bridge_id, end_year)
    rated = rows[rows["rated"]]
    follow = rated[rated["year"] > cutoff_year]
    poor = follow[follow["overall_rating"] <= dl.POOR_MAX_RATING]
    if len(poor):
        first = int(poor["year"].iloc[0])
        return {"label": 1, "first_poor_year": first, "status": "entered_poor", "followup_years": int(len(follow))}
    years = [cutoff_year] + follow["year"].astype(int).tolist()
    gaps = np.diff(years) if len(years) > 1 else np.array([])
    if not len(follow):
        return {"label": None, "status": "excluded_no_followup", "reason": "No rated record after the cutoff year"}
    last_rated = int(follow["year"].max())
    if last_rated < end_year - (max_gap - 1):
        return {
            "label": None,
            "status": "excluded_short_followup",
            "reason": f"Last rated record {last_rated} is too early to rule out Poor by {end_year}",
        }
    if len(gaps) and gaps.max() > max_gap:
        return {
            "label": None,
            "status": "excluded_gap",
            "reason": f"Gap of {int(gaps.max())} years in follow-up records (max allowed {max_gap})",
        }
    return {"label": 0, "first_poor_year": None, "status": "not_poor", "followup_years": int(len(follow))}


def build_cohort(cutoff_year: int, end_year: int, max_gap: int = DEFAULT_MAX_GAP) -> dict[str, Any]:
    """Fair-at-cutoff cohort with outcomes, plus counts of everyone left out."""
    inv = dl.load_inventory()
    hist = dl.load_history()
    at_cut = hist[hist["year"] == cutoff_year].set_index("bridge_id")
    counts = {
        "inventory_bridges": int(len(inv)),
        "with_record_in_cutoff_year": int(len(at_cut)),
        "rated_in_cutoff_year": int(at_cut["rated"].sum()),
    }
    condition = at_cut.loc[at_cut["rated"], "condition"]
    counts["condition_in_cutoff_year"] = condition.value_counts().to_dict()
    fair_ids = sorted(condition[condition == "Fair"].index.tolist())
    counts["fair_in_cutoff_year"] = len(fair_ids)
    evaluated, excluded = [], []
    for bid in fair_ids:
        out = _outcome(bid, cutoff_year, end_year, max_gap)
        (evaluated if out["label"] is not None else excluded).append((bid, out))
    counts["excluded_insufficient_followup"] = len(excluded)
    counts["evaluated"] = len(evaluated)
    not_in_cohort = {
        "no_record_in_cutoff_year": int(len(inv) - len(at_cut)),
        "unrated_record_in_cutoff_year": int((~at_cut["rated"]).sum()),
        "good_in_cutoff_year": int((condition == "Good").sum()),
        "poor_in_cutoff_year": int((condition == "Poor").sum()),
    }
    return {"counts": counts, "not_in_cohort": not_in_cohort, "evaluated": evaluated, "excluded": excluded}


# ---------------------------------------------------------------------------
# Logistic regression comparison (plan P2: "compare against a logistic
# regression model using historical features")
# ---------------------------------------------------------------------------

#: Model inputs, fixed before the comparison was run on any evaluation window.
#: All come from data_loader.feature_table, i.e. records at or before the origin year.
#: Left out on purpose: years at the current rating and decreases to date, which
#: grow with the length of the record (1997 onward) and so differ between the
#: early training years and the test year.
LOGISTIC_FEATURES = (
    "rating_is_5",  # lowest rating 5 rather than 6 (every cohort bridge is Fair)
    "components_at_lowest",  # how many components share the lowest rating
    "decline_3y",  # drop of the lowest rating over the previous 3 years (0 if none or unknown)
    "improved_3y",  # lowest rating went up in the previous 3 years (repair)
    "age",  # years since built, from that year's record
    "reconstructed",  # a reconstruction year is on that year's record
    "log_adt",  # log(1 + ADT) as recorded that year
    "steel",  # Item 43A material 3 or 4
)
#: First origin year with a full look-back window (1997 + 3).
LOGISTIC_FIRST_ORIGIN = dl.RELIABLE_HISTORY_START_YEAR + dl.FEATURE_LOOKBACK_YEARS
#: L2 penalty on standardized coefficients: scikit-learn's default (C = 1). Not tuned.
LOGISTIC_L2 = 1.0


def _logistic_inputs(features: pd.DataFrame) -> pd.DataFrame:
    """Model inputs (before imputation and scaling) from ``data_loader.feature_table`` rows."""
    change = features["lowest_rating_change"].astype(float)
    inputs = pd.DataFrame(
        {
            "rating_is_5": (features["lowest_rating"] == 5).astype(float),
            "components_at_lowest": features["components_at_lowest"].astype(float),
            "decline_3y": (-change).clip(lower=0.0).fillna(0.0),
            "improved_3y": (features["rating_improvements_recent"] > 0).astype(float),
            "age": features["age"].astype(float),
            "reconstructed": features["reconstructed"].astype(float),
            "log_adt": np.log1p(features["adt"].astype(float)),
            "steel": features["steel"].astype(float),
        },
        index=features.index,
    )
    return inputs[list(LOGISTIC_FEATURES)]


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35.0, 35.0)))


def fit_l2_logistic(
    X: np.ndarray, y: np.ndarray, l2: float = LOGISTIC_L2, max_iter: int = 100, tol: float = 1e-10
) -> tuple[np.ndarray, float, int]:
    """L2-penalized logistic regression by Newton's method (intercept not penalized).

    Minimizes ``sum(log-loss) + l2 / 2 * ||w||^2``, the objective of
    scikit-learn's ``LogisticRegression(C=1 / l2)``; a test checks they agree.
    Returns ``(coefficients, intercept, iterations)``.
    """
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    n, p = X.shape
    design = np.hstack([np.ones((n, 1)), X])
    penalty = np.full(p + 1, float(l2))
    penalty[0] = 0.0
    beta = np.zeros(p + 1)
    rate = min(max(float(y.mean()), 1e-6), 1 - 1e-6)
    beta[0] = math.log(rate / (1 - rate))

    def objective(b: np.ndarray) -> float:
        prob = np.clip(_sigmoid(design @ b), 1e-15, 1 - 1e-15)
        return float(-(y * np.log(prob) + (1 - y) * np.log(1 - prob)).sum() + 0.5 * (penalty * b * b).sum())

    current = objective(beta)
    iterations = 0
    for iterations in range(1, max_iter + 1):
        prob = _sigmoid(design @ beta)
        grad = design.T @ (prob - y) + penalty * beta
        hess = (design * (prob * (1 - prob))[:, None]).T @ design + np.diag(penalty)
        step = np.linalg.solve(hess, grad)
        scale = 1.0  # step halving keeps every Newton step downhill
        candidate, value = beta - step, objective(beta - step)
        while value > current + 1e-12 and scale > 1e-8:
            scale /= 2.0
            candidate = beta - scale * step
            value = objective(candidate)
        beta, current = candidate, value
        if np.max(np.abs(scale * step)) < tol:
            break
    return beta[1:], float(beta[0]), iterations


@lru_cache(maxsize=32)
def _logistic_model(cutoff_year: int, horizon: int, max_gap: int = DEFAULT_MAX_GAP) -> dict:
    """Fit the comparison model on windows whose outcomes were complete by ``cutoff_year``.

    Training rows: the Fair cohort of every origin year t >= LOGISTIC_FIRST_ORIGIN
    with t + horizon <= cutoff_year, labelled by the backtest's own follow-up rule.
    Features come from ``data_loader.feature_table(t)``. Nothing after
    ``cutoff_year`` is read, and the design (features, penalty) is fixed.
    """
    origins, frames, labels = [], [], []
    for t in range(LOGISTIC_FIRST_ORIGIN, int(cutoff_year) - int(horizon) + 1):
        cohort = build_cohort(t, t + int(horizon), max_gap)
        if not cohort["evaluated"]:
            continue
        ids = [b for b, _ in cohort["evaluated"]]
        frames.append(_logistic_inputs(dl.feature_table(t).loc[ids]))
        labels.extend(int(out["label"]) for _, out in cohort["evaluated"])
        origins.append(t)
    info: dict[str, Any] = {
        "method": f"L2-penalized logistic regression (lambda = {LOGISTIC_L2} on standardized features, "
        "scikit-learn's default C = 1; not tuned)",
        "features": list(LOGISTIC_FEATURES),
        "horizon_years": int(horizon),
        "training_origins": origins,
    }
    y = np.asarray(labels, dtype=float)
    if not frames or y.sum() == 0 or y.sum() == len(y):
        info["available"] = False
        info["reason"] = (
            f"No completed {horizon}-year windows with both outcomes between {LOGISTIC_FIRST_ORIGIN} and {cutoff_year}."
        )
        return info
    X = pd.concat(frames)
    impute = X.median().fillna(0.0)
    X = X.fillna(impute)
    mean = X.mean()
    scale = X.std(ddof=0).replace(0.0, 1.0)
    standardized = ((X - mean) / scale)[list(LOGISTIC_FEATURES)]
    coef, intercept, iterations = fit_l2_logistic(standardized.to_numpy(), y)
    info.update(
        {
            "available": True,
            "training_rows": int(len(y)),
            "training_bridges": int(X.index.nunique()),
            "training_events": int(y.sum()),
            "coefficients_standardized": {f: float(c) for f, c in zip(LOGISTIC_FEATURES, coef)},
            "intercept": intercept,
            "iterations": iterations,
            "feature_means": {f: float(mean[f]) for f in LOGISTIC_FEATURES},
            "feature_scales": {f: float(scale[f]) for f in LOGISTIC_FEATURES},
            "imputed_with": {f: float(impute[f]) for f in LOGISTIC_FEATURES},
            "note": "Rows repeat the same bridges at several origin years, so they are not independent. "
            "Positive coefficients raise the predicted risk.",
        }
    )
    return info


def logistic_predictions(
    bridge_ids: list[str], cutoff_year: int, horizon: int, max_gap: int = DEFAULT_MAX_GAP
) -> dict[str, float] | None:
    """Comparison-model probabilities for bridges rated in ``cutoff_year`` (``None`` if it cannot be fitted)."""
    model = _logistic_model(int(cutoff_year), int(horizon), int(max_gap))
    if not model["available"] or not bridge_ids:
        return None
    X = _logistic_inputs(dl.feature_table(int(cutoff_year)).loc[list(bridge_ids)])
    X = X.fillna(pd.Series(model["imputed_with"]))
    standardized = ((X - pd.Series(model["feature_means"])) / pd.Series(model["feature_scales"]))[list(LOGISTIC_FEATURES)]
    weights = np.array([model["coefficients_standardized"][f] for f in LOGISTIC_FEATURES])
    probs = _sigmoid(standardized.to_numpy() @ weights + model["intercept"])
    return {b: float(p) for b, p in zip(bridge_ids, probs)}


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------


def _method_metrics(name: str, scores: dict[str, float], labels: dict[str, int], top_k: int, probabilistic: bool) -> dict[str, Any]:
    ids = list(labels)
    ranked = _ranking(scores, ids)
    y = [labels[b] for b in ids]
    s = [scores[b] for b in ids]
    metrics = precision_recall_at_k(ranked, labels, top_k)
    k = metrics["k"]
    expected_hits = tie_adjusted_hits_at_k(scores, labels, top_k)
    positives = sum(y)
    metrics.update(
        {
            "method": name,
            "tie_adjusted_hits_at_k": expected_hits,
            "tie_adjusted_precision_at_k": expected_hits / k if k else None,
            "tie_adjusted_recall_at_k": expected_hits / positives if positives else None,
            "distinct_scores": int(len(set(s))),
            "average_precision": average_precision(y, s),
            "roc_auc": roc_auc(y, s),
        }
    )
    if probabilistic:
        metrics["brier_score"] = brier_score(y, s)
        metrics["expected_events"] = float(sum(s))
    metrics["ranking"] = ranked
    return metrics


@lru_cache(maxsize=32)
def _run_backtest_cached(cutoff_year: int, end_year: int, top_k: int, max_gap: int, threshold: float, detail: bool) -> dict:
    if end_year <= cutoff_year:
        raise ValueError("end_year must be after cutoff_year")
    horizon = end_year - cutoff_year
    cohort = build_cohort(cutoff_year, end_year, max_gap)
    labels = {bid: out["label"] for bid, out in cohort["evaluated"]}
    outcomes = dict(cohort["evaluated"])
    ids = sorted(labels)
    warnings: list[str] = []

    model_preds = pr.predict_with_config(ids, horizon, cutoff_year, pr.DEFAULT_CONFIG, calibrate=True) if ids else {}
    rating_only = pr.predict_with_config(ids, horizon, cutoff_year, pr.RATING_ONLY_CONFIG) if ids else {}
    model_fit = pr.fit_model(cutoff_year, pr.DEFAULT_CONFIG)
    cal = pr.calibration(cutoff_year, pr.DEFAULT_CONFIG)
    logistic = _logistic_model(cutoff_year, horizon, max_gap)
    logistic_scores = logistic_predictions(ids, cutoff_year, horizon, max_gap)

    hist = dl.load_history()
    at_cut = hist[hist["year"] == cutoff_year].set_index("bridge_id")
    age = {b: (None if pd.isna(at_cut.at[b, "age"]) else int(at_cut.at[b, "age"])) for b in ids}
    rating = {b: int(at_cut.at[b, "overall_rating"]) for b in ids}

    scores = {
        "tipping_point_model": {b: float(model_preds[b]["risk_probability"]) for b in ids},
        "markov_rating_only": {b: float(rating_only[b]["risk_probability"]) for b in ids},
        "oldest_first": {b: float(age[b]) if age[b] is not None else -1.0 for b in ids},
        "worst_rating_first": {b: float(-rating[b]) for b in ids},
    }
    if any(a is None for a in age.values()):
        warnings.append("Some bridges have no year built in the cutoff-year record; they rank last for oldest-first.")
    if logistic_scores is not None:
        scores["logistic_regression"] = logistic_scores
    else:
        warnings.append(f"Logistic regression comparison skipped: {logistic.get('reason', 'empty cohort')}")

    probabilistic_methods = ("tipping_point_model", "markov_rating_only", "logistic_regression")
    results = {
        name: _method_metrics(name, sc, labels, top_k, probabilistic=name in probabilistic_methods)
        for name, sc in scores.items()
    }
    rank_of = {name: {b: i + 1 for i, b in enumerate(m["ranking"])} for name, m in results.items()}
    k = results["tipping_point_model"]["k"]

    y = [labels[b] for b in ids]
    p = [scores["tipping_point_model"][b] for b in ids]
    events = int(sum(y))
    base_rate = events / len(ids) if ids else None

    def strip(m: dict) -> dict:
        return {key: val for key, val in m.items() if key not in ("ranking", "method")}

    model_metrics = strip(results["tipping_point_model"])
    p_raw = [float(model_preds[b]["risk_probability_raw"]) for b in ids]
    model_metrics["brier_score_raw"] = brier_score(y, p_raw)
    model_metrics["expected_events_raw"] = float(sum(p_raw))
    model_metrics["confusion_matrix_threshold"] = confusion_at_threshold(y, p, threshold)
    # Second pre-specified threshold: the event rate of earlier windows with the same
    # horizon that had finished by the cutoff year (known in cutoff_year, not tuned).
    same_h = [w for w in cal.get("windows", []) if w["end_year"] - w["cutoff_year"] == horizon and w["bridges"]]
    if same_h:
        hist_rate = sum(w["events"] for w in same_h) / sum(w["bridges"] for w in same_h)
        cm_rate = confusion_at_threshold(y, p, round(hist_rate, 4))
        cm_rate["rule"] = "Flag if risk >= historical event rate of completed " + ", ".join(
            f"{w['cutoff_year']}-{w['end_year']}" for w in same_h
        ) + " window(s)"
        model_metrics["confusion_matrix_historical_rate"] = cm_rate
    model_metrics["calibration"] = calibration_table(y, p)
    model_metrics["calibration_raw"] = calibration_table(y, p_raw)

    bridge_results = []
    if detail:
        for b in results["tipping_point_model"]["ranking"]:
            pred = model_preds[b]
            out = outcomes[b]
            series = [
                {
                    "year": int(r["year"]),
                    "overall_rating": None if pd.isna(r["overall_rating"]) else int(r["overall_rating"]),
                    "condition": r["condition"],
                    "phase": "before_cutoff" if int(r["year"]) <= cutoff_year else "after_cutoff",
                }
                for _, r in dl.history_for(b, end_year).iterrows()
                if int(r["year"]) >= dl.RELIABLE_HISTORY_START_YEAR
            ]
            bridge_results.append(
                {
                    "bridge_id": b,
                    "bdept_no": pred["bdept_no"],
                    "town": pred["town"],
                    "cluster": pred["cluster"],
                    "rating_at_cutoff": rating[b],
                    "condition_at_cutoff": "Fair",
                    "component_ratings_at_cutoff": pred["component_ratings"],
                    "age_at_cutoff": age[b],
                    "predicted_probability": pred["risk_probability"],
                    "predicted_interval_90": pred["risk_interval_90"],
                    "predicted_probability_raw": pred["risk_probability_raw"],
                    "rating_only_markov_probability": rating_only[b]["risk_probability"],
                    "logistic_regression_probability": None if logistic_scores is None else logistic_scores[b],
                    "model_rank": rank_of["tipping_point_model"][b],
                    "selected_by_model": rank_of["tipping_point_model"][b] <= k,
                    "oldest_first_rank": rank_of["oldest_first"][b],
                    "worst_rating_first_rank": rank_of["worst_rating_first"][b],
                    "logistic_regression_rank": rank_of.get("logistic_regression", {}).get(b),
                    "actual_outcome": int(out["label"]),
                    "first_poor_year": out.get("first_poor_year"),
                    "years_to_poor": None if out.get("first_poor_year") is None else out["first_poor_year"] - cutoff_year,
                    "historical_condition_series": series,
                }
            )

    # Plain-language comparison computed from the numbers (never hard-coded).
    mp = results["tipping_point_model"]["precision_at_k"]
    comparison = []
    for name in ("worst_rating_first", "oldest_first", "markov_rating_only", "logistic_regression"):
        if name not in results:
            continue
        bp = results[name]["precision_at_k"]
        if mp is None or bp is None:
            continue
        rel = "higher than" if mp > bp else ("equal to" if mp == bp else "lower than")
        comparison.append(f"Model precision@{k} {mp:.0%} is {rel} {name.replace('_', ' ')} ({bp:.0%}).")
    if base_rate is not None:
        comparison.append(f"Random selection would be expected to hit {base_rate:.0%} (the event rate).")

    warnings.extend(
        [
            "Selection bias: the history only contains bridges that are still in the 2025 inventory, so bridges "
            "replaced or removed before 2025 are missing from the cohort.",
            f"About half of annual NBI records repeat the previous inspection (Item 90 unchanged); a {horizon}-year "
            "outcome is still well covered because ratings are recorded every year.",
            f"Small cohort ({len(ids)} bridges, {events} events): one bridge changes precision@{k} by {1 / k:.0%}." if k else "Empty cohort.",
            "The backtest validates condition predictions under historical maintenance; it does not show that a "
            "repair would prevent deterioration.",
        ]
    )
    if results["worst_rating_first"]["distinct_scores"] <= 2:
        warnings.append(
            "Worst-rating-first has only two distinct scores (5 or 6) in a Fair cohort, so its top-K depends on tie-breaking; "
            "see tie_adjusted_precision_at_k for its expected value under random tie-breaking."
        )

    return dl.to_jsonable(
        {
            "cutoff_year": cutoff_year,
            "end_year": end_year,
            "horizon_years": horizon,
            "train_years": [pr.DEFAULT_CONFIG.train_start_year, cutoff_year],
            "evaluated_bridges": len(ids),
            "excluded_bridges": len(cohort["excluded"]),
            "actual_deterioration_events": events,
            "event_rate": base_rate,
            "top_k": k,
            "correct_top_k_picks": results["tipping_point_model"]["hits_at_k"],
            "model": pr.DEFAULT_CONFIG.name,
            "training_observations": model_fit.n_bridge_year_pairs,
            "calibration": cal,
            "model_metrics": model_metrics,
            "baselines": {
                "oldest_first": strip(results["oldest_first"]),
                "worst_rating_first": strip(results["worst_rating_first"]),
                "markov_rating_only": strip(results["markov_rating_only"]),
                **(
                    {"logistic_regression": strip(results["logistic_regression"])}
                    if "logistic_regression" in results
                    else {}
                ),
                "random_expected_precision": base_rate,
            },
            "logistic_regression": copy.deepcopy(logistic),
            "comparison": comparison,
            "cohort_counts": cohort["counts"],
            "not_in_cohort": cohort["not_in_cohort"],
            "excluded": [{"bridge_id": b, **o} for b, o in cohort["excluded"]],
            "rules": {
                "cohort": f"Rated NBI record in {cutoff_year} with FHWA condition Fair (lowest of Items 58/59/60/62 = 5 or 6).",
                "positive": f"Any rated record in {cutoff_year + 1}-{end_year} with lowest rating <= 4.",
                "negative": f"No Poor record in {cutoff_year + 1}-{end_year}, last rated record in "
                f"{end_year - (max_gap - 1)} or later, and no follow-up gap over {max_gap} years.",
                "training": f"Annual transitions with later year <= {cutoff_year} (from {pr.DEFAULT_CONFIG.train_start_year}).",
                "tie_break": "Score descending, then bridge id ascending, for every method.",
                "threshold": f"Confusion matrix threshold fixed at {threshold} before looking at outcomes.",
                "calibration": "Model probabilities use a hazard scale fitted only on earlier windows that ended by the cutoff year.",
                "baseline_features": f"Age and rating come from each bridge's {cutoff_year} record, not the 2025 inventory.",
                "logistic_regression": (
                    f"Comparison model fitted on the Fair cohorts of "
                    + (f"{logistic['training_origins'][0]}-{logistic['training_origins'][-1]}" if logistic["training_origins"] else "no years")
                    + f", each labelled with its {horizon}-year outcome (complete by {cutoff_year}); "
                    "features come from records at or before each origin year; design fixed, not tuned."
                ),
            },
            "bridge_results": bridge_results,
            "warnings": warnings,
        }
    )


def run_backtest(cutoff_year: int = 2015, end_year: int = 2025, top_k: int = 20) -> dict:
    """Train on data <= cutoff_year, predict Fair bridges, score against actual outcomes.

    Returns the integration-contract dict: cohort sizes, model metrics
    (precision/recall@K, average precision, ROC-AUC, Brier, confusion matrix,
    calibration), baselines (oldest first, worst rating first, the lowest-rating
    Markov chain and the logistic-regression comparison), per-bridge results
    with their condition series (``phase`` marks before/after the cutoff) and
    warnings. ``logistic_regression`` describes the comparison model's training
    data and coefficients.
    """
    return copy.deepcopy(
        _run_backtest_cached(int(cutoff_year), int(end_year), int(top_k), DEFAULT_MAX_GAP, DEFAULT_THRESHOLD, True)
    )


def run_backtest_summary(cutoff_year: int = 2015, end_year: int = 2025, top_k: int = 20) -> dict:
    """Headline backtest numbers for an LLM tool call (~6 KB, no yearly series)."""
    res = run_backtest(cutoff_year, end_year, top_k)
    picks = [
        {
            "rank": r["model_rank"],
            "bridge_id": r["bridge_id"],
            "town": r["town"],
            "rating_at_cutoff": r["rating_at_cutoff"],
            "predicted_probability": round(r["predicted_probability"], 3),
            "actual_outcome": r["actual_outcome"],
            "first_poor_year": r["first_poor_year"],
        }
        for r in res["bridge_results"]
        if r["selected_by_model"]
    ]

    def slim(m: dict) -> dict:
        keep = ["hits_at_k", "precision_at_k", "recall_at_k", "tie_adjusted_precision_at_k", "average_precision", "roc_auc", "brier_score", "brier_score_raw", "expected_events", "expected_events_raw"]
        return {k: m[k] for k in keep if k in m}

    return dl.to_jsonable(
        {
            "cutoff_year": res["cutoff_year"],
            "end_year": res["end_year"],
            "evaluated_bridges": res["evaluated_bridges"],
            "excluded_bridges": res["excluded_bridges"],
            "actual_deterioration_events": res["actual_deterioration_events"],
            "event_rate": res["event_rate"],
            "top_k": res["top_k"],
            "model": res["model"],
            "model_metrics": slim(res["model_metrics"]),
            "baselines": {k: (slim(v) if isinstance(v, dict) else v) for k, v in res["baselines"].items()},
            "comparison": res["comparison"],
            "model_top_k_picks": picks,
            "warnings": res["warnings"],
        }
    )


def run_backtest_windows(windows: tuple[tuple[int, int], ...] = ((2010, 2015), (2015, 2020), (2020, 2025)), top_k: int = 20) -> dict:
    """Several shorter backtests, each retrained on data up to its own cutoff."""
    rows = []
    for cutoff, end in windows:
        res = _run_backtest_cached(int(cutoff), int(end), int(top_k), DEFAULT_MAX_GAP, DEFAULT_THRESHOLD, False)
        m, b = res["model_metrics"], res["baselines"]
        lr = b.get("logistic_regression", {})
        rows.append(
            {
                "cutoff_year": cutoff,
                "end_year": end,
                "evaluated_bridges": res["evaluated_bridges"],
                "events": res["actual_deterioration_events"],
                "top_k": res["top_k"],
                "model_precision_at_k": m["precision_at_k"],
                "model_tie_adjusted_precision_at_k": m["tie_adjusted_precision_at_k"],
                "model_average_precision": m["average_precision"],
                "model_roc_auc": m["roc_auc"],
                "model_brier": m["brier_score"],
                "model_brier_raw": m["brier_score_raw"],
                "hazard_scale": res["calibration"]["hazard_scale"],
                "worst_rating_first_precision_at_k": b["worst_rating_first"]["precision_at_k"],
                "worst_rating_first_tie_adjusted_precision_at_k": b["worst_rating_first"]["tie_adjusted_precision_at_k"],
                "worst_rating_first_average_precision": b["worst_rating_first"]["average_precision"],
                "worst_rating_first_roc_auc": b["worst_rating_first"]["roc_auc"],
                "oldest_first_precision_at_k": b["oldest_first"]["precision_at_k"],
                "oldest_first_average_precision": b["oldest_first"]["average_precision"],
                "oldest_first_roc_auc": b["oldest_first"]["roc_auc"],
                "markov_rating_only_average_precision": b["markov_rating_only"]["average_precision"],
                "logistic_regression_precision_at_k": lr.get("precision_at_k"),
                "logistic_regression_average_precision": lr.get("average_precision"),
                "logistic_regression_roc_auc": lr.get("roc_auc"),
                "logistic_regression_brier": lr.get("brier_score"),
                "event_rate": res["event_rate"],
            }
        )
    return dl.to_jsonable({"windows": rows, "note": "Each window retrains on transitions up to its own cutoff year."})


def compare_model_variants(cutoff_year: int, end_year: int, top_k: int = 20, configs: dict[str, pr.ModelConfig] | None = None) -> dict:
    """Score alternative model configurations on one window (used for pre-2015 validation)."""
    if configs is None:
        configs = {
            "rating_only_pooled": pr.ModelConfig(level="overall"),
            "rating_only_age_adjusted": pr.ModelConfig(level="overall", age_bands=(0, 30, 60)),
            "component_pooled": pr.ModelConfig(level="component"),
            "component_age_adjusted": pr.ModelConfig(level="component", age_bands=(0, 30, 60)),
        }
    cohort = build_cohort(cutoff_year, end_year)
    labels = {bid: out["label"] for bid, out in cohort["evaluated"]}
    ids = sorted(labels)
    horizon = end_year - cutoff_year
    out = {}
    for name, cfg in configs.items():
        preds = pr.predict_with_config(ids, horizon, cutoff_year, cfg)
        sc = {b: float(preds[b]["risk_probability"]) for b in ids}
        m = _method_metrics(name, sc, labels, top_k, probabilistic=True)
        m.pop("ranking")
        out[name] = m
    return dl.to_jsonable(
        {
            "cutoff_year": cutoff_year,
            "end_year": end_year,
            "evaluated": len(ids),
            "events": int(sum(labels.values())),
            "variants": out,
        }
    )


def clear_caches() -> None:
    _run_backtest_cached.cache_clear()
    _logistic_model.cache_clear()


def _print_report(cutoff_year: int = 2015, end_year: int = 2025, top_k: int = 20) -> None:
    res = run_backtest(cutoff_year, end_year, top_k)
    m, b = res["model_metrics"], res["baselines"]
    print(f"Backtest {res['cutoff_year']} -> {res['end_year']} (train {res['train_years'][0]}-{res['train_years'][1]}, "
          f"{res['training_observations']} bridge-year transitions)")
    c = res["cohort_counts"]
    print(f"  Fair in {cutoff_year}: {c['fair_in_cutoff_year']} | evaluated: {res['evaluated_bridges']} | "
          f"excluded (follow-up): {res['excluded_bridges']} | entered Poor: {res['actual_deterioration_events']} "
          f"({res['event_rate']:.1%})")
    print(f"  Not in cohort: {res['not_in_cohort']}")
    header = f"  {'method':24s} {'hits@K':>6s} {'P@K':>6s} {'R@K':>6s} {'tieP@K':>7s} {'AP':>6s} {'AUC':>6s} {'Brier':>6s}"
    print(header)
    rows = [("tipping_point_model", m)] + [(k, v) for k, v in b.items() if isinstance(v, dict)]
    for name, v in rows:
        brier = f"{v['brier_score']:.3f}" if v.get("brier_score") is not None else "   -  "
        print(f"  {name:24s} {v['hits_at_k']:6d} {v['precision_at_k']:6.0%} {v['recall_at_k']:6.0%} "
              f"{v['tie_adjusted_precision_at_k']:7.1%} {v['average_precision']:6.3f} {v['roc_auc']:6.3f} {brier:>6s}")
    print(f"  random selection expected P@K: {b['random_expected_precision']:.1%}")
    cal = res["calibration"]
    print(f"  calibration: hazard scale {cal['hazard_scale']} fitted on "
          + ", ".join(f"{w['cutoff_year']}-{w['end_year']}" for w in cal["windows"]))
    print(f"  expected events: calibrated {m['expected_events']:.1f}, raw {m['expected_events_raw']:.1f}, "
          f"observed {res['actual_deterioration_events']} | Brier calibrated {m['brier_score']:.3f}, raw {m['brier_score_raw']:.3f}")
    for key in ("confusion_matrix_threshold", "confusion_matrix_historical_rate"):
        cm = m.get(key)
        if cm:
            print(f"  confusion @ {cm['threshold']:.3f}: TP {cm['true_positive']} FP {cm['false_positive']} "
                  f"TN {cm['true_negative']} FN {cm['false_negative']}" + (f"  ({cm['rule']})" if "rule" in cm else ""))
    print("  calibration (equal-count bins): " + "; ".join(
        f"pred {r['mean_predicted']:.2f} vs obs {r['observed_rate']:.2f} (n={r['bridges']})" for r in m["calibration"]))
    lr = res["logistic_regression"]
    if lr.get("available"):
        lrm = b["logistic_regression"]
        print(f"  logistic regression: trained on Fair cohorts {lr['training_origins'][0]}-{lr['training_origins'][-1]} "
              f"({lr['training_rows']} rows, {lr['training_bridges']} bridges, {lr['training_events']} events); "
              f"expected events {lrm['expected_events']:.1f}")
        print("    standardized coefficients: " + ", ".join(
            f"{k} {v:+.2f}" for k, v in lr["coefficients_standardized"].items()) + f", intercept {lr['intercept']:+.2f}")
    for line in res["comparison"]:
        print("  " + line)


if __name__ == "__main__":
    _print_report()
    print()
    print("Additional 5-year windows (each retrained up to its own cutoff):")
    for w in run_backtest_windows()["windows"]:
        print(f"  {w['cutoff_year']}->{w['end_year']}: n={w['evaluated_bridges']} events={w['events']} | "
              f"model P@{w['top_k']}={w['model_precision_at_k']:.0%} AP={w['model_average_precision']:.3f} "
              f"AUC={w['model_roc_auc']:.3f} Brier={w['model_brier']:.3f} | worst-rating P@{w['top_k']}="
              f"{w['worst_rating_first_precision_at_k']:.0%} AP={w['worst_rating_first_average_precision']:.3f} | "
              f"oldest P@{w['top_k']}={w['oldest_first_precision_at_k']:.0%} AP={w['oldest_first_average_precision']:.3f}"
              + ("" if w["logistic_regression_average_precision"] is None else
                 f" | logistic P@{w['top_k']}={w['logistic_regression_precision_at_k']:.0%} "
                 f"AP={w['logistic_regression_average_precision']:.3f} AUC={w['logistic_regression_roc_auc']:.3f} "
                 f"Brier={w['logistic_regression_brier']:.3f}"))
    print()
    print("Pre-2015 validation used to choose the model (2015-2025 outcomes not used):")
    for cut, end in [(2005, 2015), (2008, 2015), (2010, 2015)]:
        v = compare_model_variants(cut, end)
        line = ", ".join(f"{k} AP={x['average_precision']:.3f}/AUC={x['roc_auc']:.3f}" for k, x in v["variants"].items())
        print(f"  {cut}->{end} (n={v['evaluated']}, events={v['events']}): {line}")
