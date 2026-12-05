"""Deterioration-risk provider: Person 2's model plugs in here.

Contract for the real model (set RISK_PROVIDER=<module path>, e.g.
"app.tipping_point.model.predict"). The module must expose:

    predict_risk(bridge_ids: list[str], years: int) -> dict[str, float | None]
        Probability (0-1) that each bridge becomes Poor within `years`.
        None = not applicable (e.g. already Poor).

    get_backtest(years: int) -> dict            (optional)
        Same shape as MockRiskProvider.get_backtest().

Until then, MockRiskProvider is used and every response is labeled MOCK.
"""
from __future__ import annotations

import importlib
import math
from functools import lru_cache

import pandas as pd

from app.core.config import get_settings
from app.tipping_point.data import RATING_COLS, get_bridge_dao

LATEST_NBI_YEAR = 2025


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


class MockRiskProvider:
    """Transparent heuristic stand-in for Person 2's model. NOT a trained model."""

    name = "MOCK heuristic (placeholder for Person 2 model)"
    is_mock = True

    @staticmethod
    def _probability(min_rating: float | None, age: float | None, recent_drop: float, years: int) -> float | None:
        if min_rating is None or min_rating <= 4:
            return None  # already Poor (or unknown): not a fair->poor transition
        hazard = 0.004 if min_rating >= 7 else 0.03
        if min_rating == 5:
            hazard *= 2.5
        if age is not None and age > 60:
            hazard *= 1.4
        if recent_drop >= 1:
            hazard *= 1.6
        return round(min(0.95, 1 - (1 - hazard) ** years), 4)

    @staticmethod
    def _features(hist: pd.DataFrame, year: int) -> tuple[float | None, float | None, float]:
        now = hist[hist["NBI_YEAR"] == year]
        if now.empty:
            return None, None, 0.0
        row = now.iloc[0]
        rating = _min_rating(row)
        try:
            age = year - int(row.get("YEAR_BUILT_027"))
        except (TypeError, ValueError):
            age = None
        past = hist[(hist["NBI_YEAR"] >= year - 10) & (hist["NBI_YEAR"] < year)]
        past_ratings = [r for r in (_min_rating(r) for _, r in past.iterrows()) if r is not None]
        drop = (max(past_ratings) - rating) if past_ratings and rating is not None else 0.0
        return rating, age, drop

    def predict_risk(self, bridge_ids: list[str], years: int) -> dict[str, float | None]:
        dao = get_bridge_dao()
        out = {}
        for bid in bridge_ids:
            rating, age, drop = self._features(dao.history_for(bid), LATEST_NBI_YEAR)
            out[bid] = self._probability(rating, age, drop, years)
        return out

    def get_backtest(self, years: int) -> dict:
        """Score the heuristic on real history: Fair bridges at year Y, did they turn Poor by Y + years?"""
        dao = get_bridge_dao()
        hist = dao.history()
        snapshot = LATEST_NBI_YEAR - years
        rows, threshold = [], 0.5
        for bid, h in hist.groupby("CURRENT_STRUCTURE_NUMBER_008"):
            snap = h[h["NBI_YEAR"] == snapshot]
            if snap.empty or snap.iloc[0]["CONDITION"] != "F":
                continue
            later = h[(h["NBI_YEAR"] > snapshot) & (h["NBI_YEAR"] <= snapshot + years)]
            actual = bool((later["CONDITION"] == "P").any())
            rating, age, drop = self._features(h, snapshot)
            p = self._probability(rating, age, drop, years) or 0.0
            rows.append({"bridge_id": bid, "predicted_probability": p, "actual_became_poor": actual, "min_rating_at_snapshot": rating})

        def score(pred: list[bool]) -> dict:
            actual = [r["actual_became_poor"] for r in rows]
            tp = sum(p and a for p, a in zip(pred, actual))
            fp = sum(p and not a for p, a in zip(pred, actual))
            fn = sum(a and not p for p, a in zip(pred, actual))
            return {
                "precision": round(tp / (tp + fp), 3) if tp + fp else None,
                "recall": round(tp / (tp + fn), 3) if tp + fn else None,
                "flagged": tp + fp,
                "true_positives": tp,
            }

        trend = (
            hist[hist["NBI_YEAR"] >= 1997]
            .groupby(["NBI_YEAR", "CONDITION"]).size().unstack(fill_value=0)
            .reindex(columns=["G", "F", "P"], fill_value=0)
        )
        return {
            "is_mock": True,
            "model_name": self.name,
            "horizon_years": years,
            "snapshot_year": snapshot,
            "evaluated_bridges": len(rows),
            "actual_transitions": sum(r["actual_became_poor"] for r in rows),
            "threshold": threshold,
            "methods": {
                "Model": score([r["predicted_probability"] >= threshold for r in rows]),
                "Baseline: lowest rating = 5": score([r["min_rating_at_snapshot"] == 5 for r in rows]),
                "Baseline: flag all Fair": score([True for _ in rows]),
            },
            "condition_trend": [
                {"year": int(y), "good": int(r["G"]), "fair": int(r["F"]), "poor": int(r["P"])} for y, r in trend.iterrows()
            ],
            "predictions": rows,
        }


class ModuleRiskProvider:
    """Adapter for Person 2's real model module."""

    is_mock = False

    def __init__(self, module_path: str) -> None:
        self.module = importlib.import_module(module_path)
        self.name = getattr(self.module, "MODEL_NAME", module_path)

    def predict_risk(self, bridge_ids: list[str], years: int) -> dict[str, float | None]:
        return self.module.predict_risk(bridge_ids, years)

    def get_backtest(self, years: int) -> dict:
        if not hasattr(self.module, "get_backtest"):
            return {"is_mock": False, "model_name": self.name, "unavailable": "Model module has no get_backtest()"}
        return {"is_mock": False, "model_name": self.name, **self.module.get_backtest(years)}


@lru_cache(maxsize=1)
def get_risk_provider():
    path = get_settings().risk_provider
    return ModuleRiskProvider(path) if path else MockRiskProvider()
