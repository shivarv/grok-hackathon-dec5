"""MOCK of Person 2's prediction module (data_loader.py / prediction.py / backtest.py).

Implements the shared integration contract with a transparent heuristic so the
dashboard and optimizer work before the real Markov model lands. Replace by
setting PREDICTION_MODULE to Person 2's module path; it must expose the same
five functions. Everything here is labeled MOCK.

Leakage rule: every prediction uses only NBI records with year <= as_of_year.
"""
from __future__ import annotations

import math

from app.tipping_point.data import RATING_COLS, get_bridge_dao

IS_MOCK = True
MODEL_NAME = "MOCK heuristic (placeholder for Person 2 Markov model)"
LIMITATIONS = [
    "MOCK model: hand-set hazard rates, not trained on data.",
    "Poor condition does not mean structural failure.",
]


def _min_rating(row) -> float | None:
    vals = []
    for c in RATING_COLS:
        try:
            v = float(row.get(c))
        except (TypeError, ValueError):
            continue
        if not math.isnan(v):
            vals.append(v)
    return min(vals) if vals else None


def _history_df(bridge_id: str, as_of_year: int | None):
    h = get_bridge_dao().history_for(bridge_id)
    return h if as_of_year is None else h[h["NBI_YEAR"] <= as_of_year]


def _features(h, year: int) -> dict:
    now = h[h["NBI_YEAR"] == year]
    if now.empty:
        return {"min_rating": None, "age": None, "drop_10y": 0.0, "condition": None}
    row = now.iloc[0]
    rating = _min_rating(row)
    try:
        age = year - int(row.get("YEAR_BUILT_027"))
    except (TypeError, ValueError):
        age = None
    past = h[(h["NBI_YEAR"] >= year - 10) & (h["NBI_YEAR"] < year)]
    past_ratings = [r for r in (_min_rating(r) for _, r in past.iterrows()) if r is not None]
    drop = (max(past_ratings) - rating) if past_ratings and rating is not None else 0.0
    return {"min_rating": rating, "age": age, "drop_10y": float(drop), "condition": row["CONDITION"]}


def _probability(f: dict, years: int) -> float | None:
    rating = f["min_rating"]
    if rating is None or rating <= 4:
        return None  # already Poor or unknown
    hazard = 0.004 if rating >= 7 else 0.03
    if rating == 5:
        hazard *= 2.5
    if f["age"] is not None and f["age"] > 60:
        hazard *= 1.4
    if f["drop_10y"] >= 1:
        hazard *= 1.6
    return round(min(0.95, 1 - (1 - hazard) ** years), 4)


# ---- contract functions ----------------------------------------------------

def get_bridges() -> list[dict]:
    df = get_bridge_dao().bridges()
    cols = ["STRUCTURE_NUMBER_008", "TOWN", "CLUSTER", "BRIDGE_CONDITION", "FACILITY_CARRIED_007",
            "FEATURES_DESC_006A", "YEAR_BUILT_027", "ADT_029", "DETOUR_KILOS_019", "DECK_AREA"]
    return df[cols].where(df[cols].notna(), None).to_dict("records")


def get_bridge_history(bridge_id: str, as_of_year: int | None = None) -> list[dict]:
    h = _history_df(bridge_id, as_of_year)
    out = []
    for _, r in h.iterrows():
        out.append({
            "year": int(r["NBI_YEAR"]),
            "condition": r["CONDITION"],
            **{c: (int(r[c]) if isinstance(r[c], str) and r[c].isdigit() else None) for c in RATING_COLS},
        })
    return out


def predict_risk(bridge_id: str, years: int = 5, as_of_year: int = 2025) -> dict:
    h = _history_df(bridge_id, as_of_year)
    f = _features(h, as_of_year)
    p = _probability(f, years)
    warnings = list(LIMITATIONS)
    if f["condition"] is None:
        warnings.append(f"No NBI record for {as_of_year}.")
    elif p is None:
        warnings.append("Already in Poor condition: fair-to-poor risk not applicable.")
    return {
        "bridge_id": bridge_id,
        "as_of_year": as_of_year,
        "horizon_years": years,
        "current_condition": f["condition"],
        "risk_probability": p,
        "risk_factors": f,
        "supporting_records": len(h),
        "model": MODEL_NAME,
        "warnings": warnings,
    }


def predict_all_bridges(years: int = 5, as_of_year: int = 2025) -> list[dict]:
    return [predict_risk(bid, years, as_of_year) for bid in get_bridge_dao().bridge_ids()]


def run_backtest(cutoff_year: int = 2015, end_year: int = 2025, top_k: int = 20) -> dict:
    """Time machine: rank bridges that were Fair at cutoff, check who entered Poor by end_year."""
    hist = get_bridge_dao().history()
    horizon = end_year - cutoff_year
    cohort, excluded = [], {"no_record_at_cutoff": 0, "not_fair_at_cutoff": 0, "no_follow_up": 0}
    for bid, h in hist.groupby("CURRENT_STRUCTURE_NUMBER_008"):
        past = h[h["NBI_YEAR"] <= cutoff_year]  # only information available at cutoff
        f = _features(past, cutoff_year)
        if f["condition"] is None:
            excluded["no_record_at_cutoff"] += 1
            continue
        if f["condition"] != "F":
            excluded["not_fair_at_cutoff"] += 1
            continue
        later = h[(h["NBI_YEAR"] > cutoff_year) & (h["NBI_YEAR"] <= end_year)]
        if later.empty:
            excluded["no_follow_up"] += 1
            continue
        poor_years = later.loc[later["CONDITION"] == "P", "NBI_YEAR"]
        cohort.append({
            "bridge_id": bid,
            "predicted_probability": _probability(f, horizon) or 0.0,
            "age_at_cutoff": f["age"],
            "min_rating_at_cutoff": f["min_rating"],
            "became_poor": not poor_years.empty,
            "year_became_poor": int(poor_years.min()) if not poor_years.empty else None,
        })

    events = sum(c["became_poor"] for c in cohort)
    k = min(top_k, len(cohort))
    rankings = {
        "Model": sorted(cohort, key=lambda c: -c["predicted_probability"]),
        "Baseline: oldest first": sorted(cohort, key=lambda c: -(c["age_at_cutoff"] or 0)),
        "Baseline: worst current rating first": sorted(cohort, key=lambda c: (c["min_rating_at_cutoff"] or 9, -(c["age_at_cutoff"] or 0))),
    }
    methods = {}
    for name, ranked in rankings.items():
        hits = sum(c["became_poor"] for c in ranked[:k])
        methods[name] = {
            "precision_at_k": round(hits / k, 3) if k else None,
            "recall_at_k": round(hits / events, 3) if events else None,
            "correct": hits,
            "flagged": k,
        }
    brier = (
        round(sum((c["predicted_probability"] - c["became_poor"]) ** 2 for c in cohort) / len(cohort), 4) if cohort else None
    )
    return {
        "is_mock": IS_MOCK,
        "model": MODEL_NAME,
        "cutoff_year": cutoff_year,
        "end_year": end_year,
        "top_k": k,
        "evaluated_bridges": len(cohort),
        "excluded_bridges": excluded,
        "actual_events": events,
        "methods": methods,
        "model_brier_score": brier,
        "top_predictions": rankings["Model"][:k],
        "limitations": LIMITATIONS + [
            "Cohort is limited to bridges still in the 2025 inventory (survivorship bias).",
            "Bridges without follow-up records after the cutoff are excluded.",
        ],
    }
