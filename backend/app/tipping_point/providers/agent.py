"""Grok assistant provider: Person 1's agent plugs in here.

Set AGENT_PROVIDER=<module path> to a module exposing:

    run_agent(user_message: str) -> str

Until then, MockAgent answers a few question types by calling the real
financial engine and optimizer, and labels every reply as MOCK.
"""
from __future__ import annotations

import importlib
import re
from functools import lru_cache

from app.core.config import get_settings


def _parse_budget(text: str) -> float | None:
    m = re.search(r"\$?\s*([\d.,]+)\s*(million|m\b|k\b|thousand)?", text, re.IGNORECASE)
    if not m:
        return None
    value = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    if unit in ("million", "m"):
        value *= 1_000_000
    elif unit in ("k", "thousand"):
        value *= 1_000
    return value if value >= 1000 else None


class MockAgent:
    name = "MOCK assistant (placeholder for Person 1 Grok agent)"
    is_mock = True

    def run_agent(self, user_message: str) -> str:
        from app.tipping_point import portfolio
        from app.tipping_point.optimizer import optimize_budget

        text = user_message.strip()
        budget = _parse_budget(text)
        if budget:
            plan = optimize_budget(portfolio.candidates(), budget)
            top = plan["selected_bridges"][:5]
            lines = [f"- {b['bridge_id']} ({b['town']}): risk {b['risk_probability']:.0%}, cost ${b['preventive_cost']:,.0f}, net benefit ${b['expected_net_benefit']:,.0f}" for b in top]
            return (
                f"With ${budget:,.0f}, the optimizer ({plan['optimization_method']}) funds {len(plan['selected_bridges'])} bridges "
                f"for ${plan['allocated_budget']:,.0f}, with an expected net benefit of ${plan['total_expected_net_benefit']:,.0f}.\n"
                + "\n".join(lines)
                + "\n\n(MOCK reply: Person 1's Grok agent is not connected yet.)"
            )
        return (
            "I can answer budget questions, e.g. 'Which bridges should we invest in with $2 million?'\n\n"
            "(MOCK reply: Person 1's Grok agent is not connected yet.)"
        )


class ModuleAgent:
    is_mock = False

    def __init__(self, module_path: str) -> None:
        self.module = importlib.import_module(module_path)
        self.name = getattr(self.module, "AGENT_NAME", "Grok agent")

    def run_agent(self, user_message: str) -> str:
        return self.module.run_agent(user_message)


@lru_cache(maxsize=1)
def get_agent():
    path = get_settings().agent_provider
    return ModuleAgent(path) if path else MockAgent()
