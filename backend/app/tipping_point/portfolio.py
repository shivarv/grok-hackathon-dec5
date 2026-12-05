"""Portfolio service: joins bridges + prediction module + financial engine."""
from __future__ import annotations

from functools import lru_cache

from app.tipping_point import integrations
from app.tipping_point.data import get_bridge_dao
from app.tipping_point.financial import estimate_cost

ELEVATED_RISK = 0.5
SCOUR_CRITICAL_CODES = {"0", "1", "2", "3"}  # NBI Item 113


def _num(v):
    try:
        f = float(v)
        return None if f != f else f
    except (TypeError, ValueError):
        return None


def _mandatory_reason(bridge) -> str | None:
    if bridge["BRIDGE_CONDITION"] == "P":
        return "Poor condition: route to engineering review, not preventive optimization"
    if str(bridge.get("SCOUR_CRITICAL_113", "")).strip() in SCOUR_CRITICAL_CODES:
        return "Scour critical (NBI Item 113): engineering action required"
    return None


@lru_cache(maxsize=32)
def candidates(years: int = 5, effectiveness: float = 0.5) -> tuple[dict, ...]:
    dao = get_bridge_dao()
    bridges = dao.bridges()
    predictions = integrations.prediction().predict_all_bridges(years=years)
    probs = {str(p["bridge_id"]): integrations.probability_of(p) for p in predictions}
    elevated = {str(p["bridge_id"]): p.get("elevated_risk") for p in predictions}
    rows = []
    for bid, b in bridges.iterrows():
        p = probs.get(bid)
        mandatory = _mandatory_reason(b)
        if p is not None:
            est = estimate_cost(bid, p, years, effectiveness)
        else:
            est = {"bridge_id": bid, "risk_probability": None, "preventive_cost": None, "expected_net_benefit": None,
                   "expected_waiting_cost": None, "expected_acting_cost": None, "break_even_effectiveness": None,
                   "traffic_detour_exposure": (_num(b["ADT_029"]) or 0) * (_num(b["DETOUR_KILOS_019"]) or 0)}
        rows.append({
            **est,
            "town": b["TOWN"],
            "cluster": b["CLUSTER"],
            "condition": b["BRIDGE_CONDITION"],
            "facility": b["FACILITY_CARRIED_007"],
            "feature": b["FEATURES_DESC_006A"],
            "year_built": b["YEAR_BUILT_027"],
            "adt": _num(b["ADT_029"]),
            "lat": b["LAT"],
            "lon": b["LON"],
            "mandatory": mandatory is not None,
            "elevated_risk": elevated.get(bid) if elevated.get(bid) is not None else (p is not None and p >= ELEVATED_RISK),
            "mandatory_reason": mandatory,
        })
    return tuple(rows)


def summary(years: int = 5, effectiveness: float = 0.5) -> dict:
    rows = candidates(years, effectiveness)
    favorable = [r for r in rows if not r["mandatory"] and (r.get("expected_net_benefit") or 0) > 0]
    model = integrations.prediction()
    return {
        "total_bridges": len(rows),
        "good": sum(r["condition"] == "G" for r in rows),
        "fair": sum(r["condition"] == "F" for r in rows),
        "poor": sum(r["condition"] == "P" for r in rows),
        "elevated_risk": sum(bool(r.get("elevated_risk")) for r in rows),
        # Real model: its own flag (top quarter of Fair bridges by risk); the threshold shown is the lowest
        # flagged risk, so "P(poor) >= threshold" selects the same bridges. Mock: fixed 0.5.
        "elevated_risk_threshold": min(
            (r["risk_probability"] for r in rows if r.get("elevated_risk") and r.get("risk_probability") is not None),
            default=ELEVATED_RISK,
        ),
        "mandatory_review": sum(r["mandatory"] for r in rows),
        "favorable_projects": len(favorable),
        "total_preventive_investment": round(sum(r["preventive_cost"] for r in favorable), 2),
        "total_net_benefit": round(sum(r["expected_net_benefit"] for r in favorable), 2),
        "horizon_years": years,
        "assumed_effectiveness": effectiveness,
        "risk_model": integrations.module_name(model),
        "risk_is_mock": integrations.is_mock(model),
    }
