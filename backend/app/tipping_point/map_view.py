"""Bridge map service: per-bridge risk over 0..N years, do-nothing vs act-now.

Funding is decided once (optimizer at `plan_years`); the per-year curves show how
that plan plays out. Act-now risk for funded bridges = do-nothing risk x (1 - E),
the same effectiveness assumption as the cost-of-waiting model.
"""
from __future__ import annotations

from functools import lru_cache

from app.tipping_point import integrations, portfolio
from app.tipping_point.optimizer import optimize_budget

FACE_AMBER = 0.25
FACE_RED = 0.5


@lru_cache(maxsize=4)
def _risk_by_year(max_years: int) -> dict[str, tuple[float | None, ...]]:
    """bridge_id -> P(poor within t years) for t = 0..max_years (index = years ahead)."""
    model = integrations.prediction()
    table: dict[str, list[float | None]] = {}
    for t in range(1, max_years + 1):
        for pred in model.predict_all_bridges(years=t):
            row = table.setdefault(str(pred["bridge_id"]), [0.0] * (max_years + 1))
            row[t] = integrations.probability_of(pred)
    return {k: tuple(v) for k, v in table.items()}


def _status_index(plan: dict) -> dict[str, tuple[str, str]]:
    out = {}
    for key, status in (("selected_bridges", "selected"), ("deferred_bridges", "deferred"),
                        ("excluded_bridges", "excluded"), ("mandatory_bridges", "mandatory")):
        for row in plan[key]:
            out[row["bridge_id"]] = (status, row.get("reason") or "")
    return out


def build_map(budget: float, effectiveness: float = 0.5, plan_years: int = 5, max_years: int = 10) -> dict:
    candidates = list(portfolio.candidates(plan_years, effectiveness))
    plan = optimize_budget(candidates, budget) if budget > 0 else None
    status = _status_index(plan) if plan else {}
    funded = {b["bridge_id"] for b in plan["selected_bridges"]} if plan else set()
    risk = _risk_by_year(max_years)
    model = integrations.prediction()

    bridges, do_nothing_sum, act_now_sum = [], [0.0] * (max_years + 1), [0.0] * (max_years + 1)
    for c in candidates:
        bid = c["bridge_id"]
        if c["condition"] == "P":
            p_dn = [1.0] * (max_years + 1)  # already Poor today
        else:
            p_dn = [round(p or 0.0, 4) for p in risk.get(bid, (0.0,) * (max_years + 1))]
        p_act = [round(p * (1 - effectiveness), 4) for p in p_dn] if bid in funded else list(p_dn)
        for t in range(max_years + 1):
            do_nothing_sum[t] += p_dn[t]
            act_now_sum[t] += p_act[t]
        st, reason = status.get(bid, ("mandatory" if c["mandatory"] else "not_planned", c.get("mandatory_reason") or ""))
        bridges.append({
            "bridge_id": bid,
            "lat": c["lat"], "lon": c["lon"],
            "town": c["town"], "cluster": c["cluster"],
            "facility": c["facility"], "feature": c["feature"],
            "year_built": c["year_built"], "adt": c["adt"],
            "condition": c["condition"], "mandatory": c["mandatory"],
            "funded": bid in funded, "status": st, "status_reason": reason,
            "p_do_nothing": p_dn, "p_act_now": p_act,
            "preventive_cost": c.get("preventive_cost"),
            "expected_acting_cost": c.get("expected_acting_cost"),
            "expected_waiting_cost": c.get("expected_waiting_cost"),
            "expected_net_benefit": c.get("expected_net_benefit"),
        })

    return {
        "is_mock": integrations.is_mock(model),
        "risk_model": integrations.module_name(model),
        "budget": budget,
        "effectiveness": effectiveness,
        "plan_years": plan_years,
        "max_years": max_years,
        "thresholds": {"amber": FACE_AMBER, "red": FACE_RED},
        "funded_count": len(funded),
        "allocated_budget": plan["allocated_budget"] if plan else 0.0,
        "total_expected_net_benefit": plan["total_expected_net_benefit"] if plan else 0.0,
        "optimization_method": plan["optimization_method"] if plan else None,
        "timeline": [
            {"year": t, "expected_poor_do_nothing": round(do_nothing_sum[t], 2), "expected_poor_act_now": round(act_now_sum[t], 2)}
            for t in range(max_years + 1)
        ],
        "bridges": bridges,
        "assumptions": [
            f"Faces: green < {FACE_AMBER:.0%}, amber {FACE_AMBER:.0%}-{FACE_RED:.0%}, red >= {FACE_RED:.0%} chance of being Poor, or Poor today.",
            f"Funding chosen once by the optimizer for a {plan_years}-year horizon; no re-planning in later years.",
            f"A funded repair reduces future risk by {effectiveness:.0%} (assumed effectiveness).",
            "Counts are expected values (sum of probabilities), not certainties.",
        ],
    }
