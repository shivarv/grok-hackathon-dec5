"""MOCK of Person 1's agent module (agent.py).

Contract: run_agent(user_message: str, conversation_history: list | None = None) -> str
Replace by setting AGENT_MODULE to Person 1's module path. Rule-based, no LLM.
"""
from __future__ import annotations

import re

IS_MOCK = True
AGENT_NAME = "MOCK assistant (placeholder for Person 1 Grok agent)"
FOOTER = "\n\n(MOCK reply: Person 1's Grok agent is not connected yet.)"


def _parse_budget(text: str) -> float | None:
    m = re.search(r"\$\s*([\d.,]+)\s*(million|m\b|k\b|thousand)?|([\d.,]+)\s*(million|k\b|thousand)", text, re.IGNORECASE)
    if not m:
        return None
    raw, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    value = float(raw.replace(",", ""))
    unit = (unit or "").lower()
    if unit in ("million", "m"):
        value *= 1_000_000
    elif unit in ("k", "thousand"):
        value *= 1_000
    return value if value >= 1000 else None


def _last_budget(history: list | None) -> float | None:
    for msg in reversed(history or []):
        if msg.get("role") == "user":
            b = _parse_budget(msg.get("content", ""))
            if b:
                return b
    return None


def _plan_text(budget: float) -> tuple[str, dict]:
    from app.tipping_point import portfolio
    from app.tipping_point.optimizer import optimize_budget

    plan = optimize_budget(list(portfolio.candidates()), budget)
    lines = [
        f"- {b['bridge_id']} ({b['town']}): risk {b['risk_probability']:.0%}, cost ${b['preventive_cost']:,.0f}, net benefit ${b['expected_net_benefit']:,.0f}"
        for b in plan["selected_bridges"][:5]
    ]
    text = (
        f"With ${budget:,.0f}, the optimizer ({plan['optimization_method']}) funds {len(plan['selected_bridges'])} bridges "
        f"for ${plan['allocated_budget']:,.0f}, expected net benefit ${plan['total_expected_net_benefit']:,.0f}.\n" + "\n".join(lines)
    )
    return text, plan


def run_agent(user_message: str, conversation_history: list | None = None) -> str:
    text = user_message.strip()

    cut = re.search(r"(reduce|cut|lower).*?(\d+(?:\.\d+)?)\s*%", text, re.IGNORECASE)
    previous = _last_budget(conversation_history)
    if cut and previous:
        new_budget = previous * (1 - float(cut.group(2)) / 100)
        before, p1 = _plan_text(previous)
        after, p2 = _plan_text(new_budget)
        dropped = {b["bridge_id"] for b in p1["selected_bridges"]} - {b["bridge_id"] for b in p2["selected_bridges"]}
        return (
            f"Budget reduced from ${previous:,.0f} to ${new_budget:,.0f}.\n{after}\n\n"
            f"No longer funded: {', '.join(sorted(dropped)) or 'none'}. "
            f"Net benefit changes by ${p2['total_expected_net_benefit'] - p1['total_expected_net_benefit']:,.0f}." + FOOTER
        )

    budget = _parse_budget(text)
    if budget:
        return _plan_text(budget)[0] + FOOTER

    return "I can answer budget questions, e.g. 'Which bridges should we invest in with $2 million?', then 'Reduce the budget by 30%'." + FOOTER
