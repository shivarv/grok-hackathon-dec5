"""Module A - Financial engine (Person 3).

Turns a deterioration probability into an expected-cost comparison:

    expected cost of waiting   = P * R
    expected cost of acting    = C + P * (1 - E) * R
    expected net benefit       = waiting - acting
    break-even effectiveness   = C / (P * R)

C (preventive cost) is priced from real 2026 MassDOT low bids
(DERIVED_unit_costs.csv, median across contracts, same unit only).
R (major rehabilitation) is the owner's NBI Item 94 improvement-cost estimate,
falling back to deck area x real bridge-structure bid price per m2.

Every result carries its sources, assumptions and warnings. This is a
decision-support estimate, not an engineering assessment.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from statistics import median

from app.tipping_point.data import DECK_ELEMENTS, JOINT_ELEMENTS, BridgeDataDAO, get_bridge_dao

# ---- unit conversions ----------------------------------------------------
M3_TO_CY = 1.30795
M2_TO_SY = 1.19599
M_TO_FT = 3.28084
TONNE_TO_SHORT_TON = 1.10231

# ---- engineering assumptions (all surfaced in the output) -----------------
DEFAULT_TREATMENT_SHARE = 0.10  # share of deck area needing patching when no element data
PATCH_DEPTH_M = 0.0762  # 3 in partial-depth repair
HMA_COURSE_THICKNESS_M = 0.0381  # 1.5 in per course (surface + protective)
HMA_DENSITY_T_PER_M3 = 2.35
DEFAULT_JOINTS_PER_BRIDGE = 2  # one at each abutment, when no joint element data

# Bridge-structure lump sums from the same 3 bid contracts, divided by each
# bridge's deck area (length x width from the 2025 statewide NBI file).
BRIDGE_STRUCTURE_BIDS = [
    # (bid item, project_id, bridge, low bid $, deck area m2)
    ("995.01", "612184", "R-05-015", 7_197_700, 24.1 * 26.4),
    ("995.01", "612159", "B-10-001", 5_590_000, 45.1 * 18.4),
    ("995.01", "608634", "D-06-001", 9_449_000, 113.1 * 8.4),
]


@dataclass(frozen=True)
class PriceSpec:
    key: str
    label: str
    pattern: str  # regex on item_description
    unit: str


PRICE_SPECS = [
    PriceSpec("deck_partial_removal", "Deck excavation, partial depth", r"DECK EXCAVATION \(PARTIAL DEPTH\)", "CY"),
    PriceSpec("rapid_concrete", "Rapid-setting concrete for repairs", r"^RAPID (?:SETTING CONCRETE|HARDENING CEMENTITIOUS)", "CY"),
    PriceSpec("fine_milling", "Pavement fine milling", r"^PAVEMENT FINE MILLING", "SY"),
    PriceSpec("bridge_surface_course", "Superpave bridge surface course 9.5", r"BRIDGE SURFACE COURSE - 9\.5", "TON"),
    PriceSpec("bridge_protective_course", "Superpave bridge protective course 9.5", r"BRIDGE PROTECTIVE COURSE - 9\.5", "TON"),
    PriceSpec("joint_seal", "Sawing and sealing joints at bridges", r"SEALING JOINTS IN ASPHALT PAVEMENT AT BRIDGES", "FT"),
]


@dataclass
class UnitPrice:
    key: str
    label: str
    unit: str
    median_low_bid: float
    observations: list[dict]


@lru_cache(maxsize=1)
def unit_prices() -> dict[str, UnitPrice]:
    """Median low-bid unit price per treatment item, never mixing units."""
    df = get_bridge_dao().unit_costs()
    prices: dict[str, UnitPrice] = {}
    for spec in PRICE_SPECS:
        rows = df[df["item_description"].str.contains(spec.pattern, flags=re.IGNORECASE, regex=True)]
        rows = rows[(rows["unit"] == spec.unit) & rows["low_bid_unit"].notna()]
        if rows.empty:
            continue
        prices[spec.key] = UnitPrice(
            key=spec.key,
            label=spec.label,
            unit=spec.unit,
            median_low_bid=float(median(rows["low_bid_unit"])),
            observations=[
                {
                    "item_no": r.item_no,
                    "project_id": r.project_id,
                    "source_pdf": r.source_pdf,
                    "item_description": r.item_description,
                    "unit": r.unit,
                    "quantity": r.quantity,
                    "low_bid_unit": r.low_bid_unit,
                }
                for r in rows.itertuples()
            ],
        )
    return prices


def replacement_cost_per_m2() -> float:
    return median(bid / area for _, _, _, bid, area in BRIDGE_STRUCTURE_BIDS)


def _num(value) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if f != f else f  # NaN check


def _deck_damage_share(dao: BridgeDataDAO, bridge_id: str) -> float | None:
    """(CS3 poor + CS4 severe) / total over deck elements, from inspection element data."""
    el = dao.elements_for(bridge_id)
    deck = el[el["ELEMENT_NO"].isin(DECK_ELEMENTS)]
    total = deck["TOTAL_QTY"].sum()
    if total <= 0:
        return None
    return float((deck["CS3_POOR"].sum() + deck["CS4_SEVERE"].sum()) / total)


def _joint_length_m(dao: BridgeDataDAO, bridge_id: str) -> float | None:
    el = dao.elements_for(bridge_id)
    joints = el[el["ELEMENT_NO"].isin(JOINT_ELEMENTS)]
    total = joints["TOTAL_QTY"].sum()
    return float(total) if total > 0 else None


def _line(key: str, quantity: float, prices: dict[str, UnitPrice], note: str) -> dict | None:
    p = prices.get(key)
    if p is None:
        return None
    return {
        "item": p.label,
        "quantity": round(quantity, 2),
        "unit": p.unit,
        "unit_price": p.median_low_bid,
        "cost": round(quantity * p.median_low_bid, 2),
        "basis": note,
        "bid_items": sorted({f"{o['item_no']} ({o['project_id']})" for o in p.observations}),
    }


def estimate_cost(
    bridge_id: str,
    risk_probability: float,
    years: int = 5,
    effectiveness: float = 0.5,
    *,
    treatment_share: float | None = None,
    preventive_cost_override: float | None = None,
    rehabilitation_cost_override: float | None = None,
) -> dict:
    """Expected cost of acting now vs waiting for one bridge.

    The four positional parameters are the contract shared with Person 1 (Grok
    tools). Keyword-only overrides power the dashboard's what-if controls.
    """
    dao = get_bridge_dao()
    bridge_id = str(bridge_id).strip()
    assumptions: list[str] = []
    warnings: list[str] = []
    cost_sources: list[dict] = []

    result: dict = {
        "bridge_id": bridge_id,
        "horizon_years": years,
        "risk_probability": risk_probability,
        "preventive_cost": None,
        "rehabilitation_cost": None,
        "expected_waiting_cost": None,
        "expected_acting_cost": None,
        "expected_net_benefit": None,
        "assumed_effectiveness": effectiveness,
        "break_even_effectiveness": None,
        "traffic_detour_exposure": None,
        "treatment_lines": [],
        "cost_sources": cost_sources,
        "assumptions": assumptions,
        "warnings": warnings,
    }

    bridge = dao.get_bridge(bridge_id)
    if bridge is None:
        warnings.append(f"Unknown bridge_id {bridge_id!r}.")
        return result

    if risk_probability is None or not 0 <= risk_probability <= 1:
        warnings.append("risk_probability must be between 0 and 1.")
        return result
    if not 0 <= effectiveness <= 1:
        warnings.append("effectiveness must be between 0 and 1.")
        return result

    deck_area = _num(bridge.get("DECK_AREA")) or 0.0
    deck_width = _num(bridge.get("DECK_WIDTH_MT_052")) or 0.0

    # ---- C: preventive cost --------------------------------------------
    prices = unit_prices()
    if preventive_cost_override is not None:
        C = float(preventive_cost_override)
        assumptions.append(f"Preventive cost set manually to ${C:,.0f}.")
    elif deck_area <= 0:
        C = None
        warnings.append("No deck area in NBI (e.g. culvert); preventive cost cannot be priced from deck quantities.")
    else:
        if treatment_share is not None:
            share = treatment_share
            assumptions.append(f"Patched share of deck set to {share:.0%} (user assumption).")
        else:
            data_share = _deck_damage_share(dao, bridge_id)
            if data_share is not None:
                share = data_share
                assumptions.append(f"Patched share of deck {share:.1%} = poor + severe deck quantities from element inspection data.")
            else:
                share = DEFAULT_TREATMENT_SHARE
                assumptions.append(f"Patched share of deck {share:.0%} (ASSUMPTION: no element data for this bridge).")

        patch_cy = deck_area * share * PATCH_DEPTH_M * M3_TO_CY
        tons_per_course = deck_area * HMA_COURSE_THICKNESS_M * HMA_DENSITY_T_PER_M3 * TONNE_TO_SHORT_TON
        joint_m = _joint_length_m(dao, bridge_id)
        if joint_m is not None:
            joint_note = f"{joint_m:.1f} m of joints from element inspection data"
        else:
            joint_m = DEFAULT_JOINTS_PER_BRIDGE * deck_width
            joint_note = f"ASSUMPTION: {DEFAULT_JOINTS_PER_BRIDGE} joints x deck width {deck_width:.1f} m"

        lines = [
            _line("deck_partial_removal", patch_cy, prices, f"{deck_area:,.0f} m2 deck x {share:.1%} x {PATCH_DEPTH_M * 39.37:.0f} in depth"),
            _line("rapid_concrete", patch_cy, prices, "Same volume as partial-depth removal"),
            _line("fine_milling", deck_area * M2_TO_SY, prices, "Full deck area"),
            _line("bridge_surface_course", tons_per_course, prices, "1.5 in course, 2.35 t/m3"),
            _line("bridge_protective_course", tons_per_course, prices, "1.5 in course, 2.35 t/m3"),
            _line("joint_seal", joint_m * M_TO_FT, prices, joint_note),
        ]
        missing = [s.label for s, line in zip(PRICE_SPECS, lines) if line is None]
        if missing:
            warnings.append("No bid price found for: " + ", ".join(missing))
        lines = [line for line in lines if line is not None]
        result["treatment_lines"] = lines
        C = round(sum(line["cost"] for line in lines), 2)
        assumptions.append(
            "Preventive package = partial-depth deck patching + mill and two-course bridge overlay + joint sealing, "
            "priced at the median 2026 MassDOT low bid per item (no mobilization, traffic control or contingency)."
        )
        for key in ("deck_partial_removal", "rapid_concrete", "fine_milling", "bridge_surface_course", "bridge_protective_course", "joint_seal"):
            if key in prices:
                p = prices[key]
                cost_sources.append({"use": "preventive", "item": p.label, "unit": p.unit, "median_low_bid": p.median_low_bid, "observations": p.observations})

    # ---- R: major rehabilitation cost ------------------------------------
    if rehabilitation_cost_override is not None:
        R = float(rehabilitation_cost_override)
        assumptions.append(f"Rehabilitation cost set manually to ${R:,.0f}.")
    else:
        item94 = _num(bridge.get("BRIDGE_IMP_COST_094"))
        if item94 and item94 > 0:
            R = item94 * 1000
            cost_sources.append({"use": "rehabilitation", "item": "NBI Item 94 bridge improvement cost (owner estimate, $ thousands)", "value": item94})
            assumptions.append("Major rehabilitation cost = NBI Item 94 improvement-cost estimate reported by the owner.")
        elif deck_area > 0:
            rate = replacement_cost_per_m2()
            R = round(deck_area * rate, 2)
            cost_sources.append({
                "use": "rehabilitation",
                "item": "Bridge structure lump-sum bids / deck area (median)",
                "rate_per_m2": round(rate, 2),
                "observations": [
                    {"item_no": i, "project_id": p, "bridge": b, "low_bid": bid, "deck_area_m2": round(a, 1)}
                    for i, p, b, bid, a in BRIDGE_STRUCTURE_BIDS
                ],
            })
            assumptions.append(f"No NBI Item 94 estimate; rehabilitation = deck area x ${rate:,.0f}/m2 from 2026 bridge-structure bids.")
        else:
            R = None
            warnings.append("No rehabilitation cost estimate available.")

    # ---- expected-cost model ---------------------------------------------
    P, E = risk_probability, effectiveness
    result["preventive_cost"] = C
    result["rehabilitation_cost"] = R
    if C is not None and R is not None:
        waiting = P * R
        acting = C + P * (1 - E) * R
        result["expected_waiting_cost"] = round(waiting, 2)
        result["expected_acting_cost"] = round(acting, 2)
        result["expected_net_benefit"] = round(waiting - acting, 2)
        if waiting > 0:
            be = C / waiting
            result["break_even_effectiveness"] = round(be, 4)
            if be > 1:
                warnings.append("Break-even effectiveness exceeds 100%: preventive work cannot pay back under this model.")
        else:
            warnings.append("Zero deterioration probability or rehab cost: break-even effectiveness undefined.")
        if waiting - acting < 0:
            warnings.append("Negative net benefit: not economically favorable under the selected assumptions.")
    assumptions.append(f"Preventive effectiveness E = {E:.0%} (ASSUMPTION, not evidence that a repair prevents deterioration).")

    # ---- public disruption indicator -------------------------------------
    adt = _num(bridge.get("ADT_029"))
    detour = _num(bridge.get("DETOUR_KILOS_019"))
    if adt is not None and detour is not None:
        result["traffic_detour_exposure"] = round(adt * detour, 1)
        if detour >= 199:
            warnings.append("NBI detour length is 199 km, which may mean no practical detour.")
    else:
        warnings.append("Missing ADT or detour length; traffic-detour exposure not computed.")

    return result
