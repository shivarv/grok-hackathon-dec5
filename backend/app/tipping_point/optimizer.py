"""Module B - Budget optimization (Person 3).

0/1 knapsack: choose preventive projects that maximize total expected net
benefit within the budget. Solved exactly with SciPy MILP; falls back to a
greedy benefit/cost heuristic (clearly labeled) if SciPy is unavailable.

Mandatory engineering / safety items are never traded off against money:
they are reported separately and do not compete for the preventive budget.
"""
from __future__ import annotations

import math


def _reason_excluded(c: dict) -> str | None:
    if c.get("mandatory"):
        return None
    cost, benefit = c.get("preventive_cost"), c.get("expected_net_benefit")
    if cost is None or benefit is None or c.get("risk_probability") is None:
        return "Insufficient cost or risk data"
    if cost <= 0:
        return "No preventive cost"
    if benefit <= 0:
        return "Net benefit is not positive under current assumptions"
    return None


def _solve_milp(costs: list[float], benefits: list[float], budget: float) -> list[int] | None:
    try:
        import numpy as np
        from scipy.optimize import Bounds, LinearConstraint, milp
    except ImportError:
        return None
    n = len(costs)
    res = milp(
        c=-np.asarray(benefits, dtype=float),
        constraints=LinearConstraint(np.asarray([costs], dtype=float), ub=[budget]),
        integrality=np.ones(n),
        bounds=Bounds(0, 1),
    )
    if not res.success:
        return None
    return [i for i, x in enumerate(res.x) if x > 0.5]


DP_UNIT = 100  # dollars per DP weight unit


def _solve_dp(costs: list[float], benefits: list[float], budget: float) -> list[int] | None:
    """Exact 0/1 knapsack by dynamic programming (no SciPy needed, e.g. on Vercel).

    Costs are rounded UP and the budget DOWN to $100 units, so the chosen set never
    exceeds the real budget; the result is optimal for the rounded costs.
    """
    try:
        import numpy as np
    except ImportError:
        return None
    W = int(budget // DP_UNIT)
    weights = [max(1, math.ceil(c / DP_UNIT)) for c in costs]
    dp = np.zeros(W + 1)
    keep = np.zeros((len(costs), W + 1), dtype=bool)
    for i, (w, b) in enumerate(zip(weights, benefits)):
        if w > W:
            continue
        cand = np.full(W + 1, -np.inf)
        cand[w:] = dp[: W + 1 - w] + b
        take = cand > dp
        dp = np.where(take, cand, dp)
        keep[i] = take
    chosen, cap = [], W
    for i in range(len(costs) - 1, -1, -1):
        if keep[i, cap]:
            chosen.append(i)
            cap -= weights[i]
    return sorted(chosen)


def _solve_greedy(costs: list[float], benefits: list[float], budget: float) -> list[int]:
    order = sorted(range(len(costs)), key=lambda i: benefits[i] / costs[i], reverse=True)
    chosen, spent = [], 0.0
    for i in order:
        if spent + costs[i] <= budget:
            chosen.append(i)
            spent += costs[i]
    return chosen


def _summary(c: dict, reason: str) -> dict:
    keys = ("bridge_id", "town", "condition", "risk_probability", "preventive_cost", "expected_net_benefit", "break_even_effectiveness")
    out = {k: c.get(k) for k in keys}
    cost, benefit = c.get("preventive_cost"), c.get("expected_net_benefit")
    out["benefit_cost_ratio"] = round(benefit / cost, 3) if cost and benefit is not None else None
    out["reason"] = reason
    return out


def optimize_budget(candidates: list[dict], budget: float) -> dict:
    """Select bridges to fund. `candidates` are estimate_cost() outputs (+ optional mandatory flag)."""
    assumptions = [
        "Objective: maximize total expected net benefit; each bridge funded at most once.",
        "Preventive costs exclude mobilization, traffic control and contingency.",
        "Mandatory safety/engineering items are listed separately and are not ranked by financial benefit.",
    ]
    mandatory = [_summary(c, c.get("mandatory_reason") or "Mandatory engineering review") for c in candidates if c.get("mandatory")]
    excluded, eligible = [], []
    for c in candidates:
        if c.get("mandatory"):
            continue
        reason = _reason_excluded(c)
        (excluded.append(_summary(c, reason)) if reason else eligible.append(c))

    costs = [float(c["preventive_cost"]) for c in eligible]
    benefits = [float(c["expected_net_benefit"]) for c in eligible]
    method = "MILP"
    chosen = _solve_milp(costs, benefits, budget) if eligible else []
    if chosen is None:
        method = "Exact 0/1 knapsack (dynamic programming, costs rounded up to $100)"
        chosen = _solve_dp(costs, benefits, budget)
    if chosen is None:
        method = "Greedy benefit/cost ratio (HEURISTIC, not guaranteed optimal)"
        chosen = _solve_greedy(costs, benefits, budget)
    chosen_set = set(chosen)

    selected, deferred = [], []
    for i, c in enumerate(eligible):
        if i in chosen_set:
            selected.append(_summary(c, "Selected: positive net benefit and fits the budget in the optimal mix"))
        elif costs[i] > budget:
            deferred.append(_summary(c, "Deferred: cost alone exceeds the budget"))
        else:
            deferred.append(_summary(c, "Deferred: a higher-benefit combination used the budget"))

    selected.sort(key=lambda r: r["expected_net_benefit"], reverse=True)
    deferred.sort(key=lambda r: r["expected_net_benefit"], reverse=True)
    allocated = round(sum(costs[i] for i in chosen), 2)

    return {
        "budget": budget,
        "allocated_budget": allocated,
        "remaining_budget": round(budget - allocated, 2),
        "selected_bridges": selected,
        "deferred_bridges": deferred,
        "excluded_bridges": excluded,
        "mandatory_bridges": mandatory,
        "total_expected_net_benefit": round(sum(benefits[i] for i in chosen), 2),
        "optimization_method": method,
        "assumptions": assumptions,
    }
