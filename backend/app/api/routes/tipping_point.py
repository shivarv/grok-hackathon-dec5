from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.tipping_point import audit, integrations, map_view, portfolio
from app.tipping_point.data import get_bridge_dao
from app.tipping_point.financial import estimate_cost
from app.tipping_point.optimizer import optimize_budget

router = APIRouter(prefix="/tp", tags=["tipping-point"])

Years = Query(5, ge=1, le=20)
Effectiveness = Query(0.5, ge=0, le=1)


@router.get("/summary")
def summary(years: int = Years, effectiveness: float = Effectiveness):
    return portfolio.summary(years, effectiveness)


@router.get("/bridges")
def bridges(years: int = Years, effectiveness: float = Effectiveness):
    keep = ("bridge_id", "town", "cluster", "condition", "facility", "feature", "year_built", "adt", "lat", "lon",
            "risk_probability", "preventive_cost", "rehabilitation_cost", "expected_waiting_cost", "expected_acting_cost",
            "expected_net_benefit", "break_even_effectiveness", "traffic_detour_exposure", "mandatory", "mandatory_reason")
    return [{k: r.get(k) for k in keep} for r in portfolio.candidates(years, effectiveness)]


@router.get("/bridges/{bridge_id}/cost")
def bridge_cost(
    bridge_id: str,
    years: int = Years,
    effectiveness: float = Effectiveness,
    risk_probability: float | None = Query(None, ge=0, le=1),
    treatment_share: float | None = Query(None, ge=0, le=1),
    preventive_cost: float | None = Query(None, ge=0),
    rehabilitation_cost: float | None = Query(None, ge=0),
):
    if get_bridge_dao().get_bridge(bridge_id) is None:
        raise HTTPException(404, f"Unknown bridge {bridge_id}")
    model = integrations.prediction()
    prediction = model.predict_risk(bridge_id, years=years)
    model_p = integrations.probability_of(prediction)
    p = risk_probability if risk_probability is not None else model_p
    if p is None:
        raise HTTPException(422, "No deterioration probability for this bridge (already Poor?). Pass risk_probability to override.")
    result = estimate_cost(
        bridge_id, p, years, effectiveness,
        treatment_share=treatment_share,
        preventive_cost_override=preventive_cost,
        rehabilitation_cost_override=rehabilitation_cost,
    )
    return {
        **result,
        "model_probability": model_p,
        "prediction": prediction,
        "risk_model": integrations.module_name(model),
        "risk_is_mock": integrations.is_mock(model),
    }


@router.get("/bridges/{bridge_id}/history")
def bridge_history(bridge_id: str):
    hist = get_bridge_dao().history_for(bridge_id)
    if hist.empty:
        raise HTTPException(404, f"No history for {bridge_id}")
    cols = {"DECK_COND_058": "deck", "SUPERSTRUCTURE_COND_059": "superstructure", "SUBSTRUCTURE_COND_060": "substructure", "CULVERT_COND_062": "culvert"}
    out = []
    for _, r in hist.iterrows():
        row = {"year": int(r["NBI_YEAR"]), "condition": r["CONDITION"]}
        for col, name in cols.items():
            v = r.get(col)
            row[name] = int(v) if isinstance(v, str) and v.isdigit() else None
        out.append(row)
    return out


class OptimizeRequest(BaseModel):
    budget: float = Field(gt=0)
    years: int = Field(5, ge=1, le=20)
    effectiveness: float = Field(0.5, ge=0, le=1)


@router.post("/optimize")
def optimize(req: OptimizeRequest):
    return optimize_budget(list(portfolio.candidates(req.years, req.effectiveness)), req.budget)


@router.get("/backtest")
def backtest(
    cutoff_year: int = Query(2015, ge=1997, le=2024),
    end_year: int = Query(2025, ge=1998, le=2025),
    top_k: int = Query(20, ge=1, le=200),
):
    if end_year <= cutoff_year:
        raise HTTPException(422, "end_year must be after cutoff_year")
    model = integrations.prediction()
    result = model.run_backtest(cutoff_year=cutoff_year, end_year=end_year, top_k=top_k)
    return {"is_mock": integrations.is_mock(model), "model": integrations.module_name(model), **result}


@router.get("/map")
def bridge_map(
    budget: float = Query(2_000_000, ge=0, le=50_000_000),
    effectiveness: float = Effectiveness,
    plan_years: int = Query(5, ge=1, le=20),
    max_years: int = Query(10, ge=1, le=20),
):
    """Per-bridge risk for 0..max_years under do-nothing and act-now (budget) scenarios."""
    return map_view.build_map(budget, effectiveness, plan_years, max_years)


@router.get("/trend")
def condition_trend():
    """Bridges per FHWA condition class per year (real NBI history)."""
    hist = get_bridge_dao().history()
    trend = (
        hist[hist["NBI_YEAR"] >= 1997]
        .groupby(["NBI_YEAR", "CONDITION"]).size().unstack(fill_value=0)
        .reindex(columns=["G", "F", "P"], fill_value=0)
    )
    return [{"year": int(y), "good": int(r["G"]), "fair": int(r["F"]), "poor": int(r["P"])} for y, r in trend.iterrows()]


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = []


@router.post("/chat")
def chat(req: ChatRequest):
    agent = integrations.agent()
    history = [m.model_dump() for m in req.history]
    reply = agent.run_agent(req.message, conversation_history=history)
    return {"reply": reply, "agent": integrations.module_name(agent), "is_mock": integrations.is_mock(agent)}


class AuditRequest(BaseModel):
    bridge_id: str
    recommendation: str
    action: Literal["approve", "edit", "reject"]
    reviewer: str = Field(min_length=1, max_length=100)
    note: str = ""
    assumptions: list[str] = []


@router.post("/audit", status_code=201)
def add_audit(req: AuditRequest):
    return audit.record(req.bridge_id, req.recommendation, req.action, req.reviewer, req.assumptions, req.note)


@router.get("/audit")
def list_audit():
    return audit.list_entries()
