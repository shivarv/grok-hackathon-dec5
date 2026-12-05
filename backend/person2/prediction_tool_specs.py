"""Function-calling specs for the Person 2 (data + prediction) tools.

OpenAI-compatible ``tools`` entries for chat completions (Groq, and xAI's
chat completions endpoint); ``responses_tool_specs()`` gives the flat shape of
xAI's Responses API and ``xai_sdk_tools()`` the native xai_sdk objects. Person 1 can import ``TOOL_SPECS`` and ``call_tool``
into ``tools.py``. The specs point at the compact functions so tool results
stay small (a few KB each); the full contract functions
(``get_bridges``, ``get_bridge_history``, ``predict_all_bridges``,
``run_backtest``) remain available to Python callers such as the dashboard
and the financial engine.
"""

from __future__ import annotations

import json
from typing import Any, Callable

import backtest
import data_loader
import prediction
import survival

_YEARS = {
    "type": "integer",
    "minimum": prediction.MIN_HORIZON,
    "maximum": prediction.MAX_HORIZON,
    "description": "Prediction horizon in years (typical: 1, 3, 5 or 10).",
}
_AS_OF = {
    "type": "integer",
    "minimum": 2000,
    "maximum": data_loader.CURRENT_NBI_YEAR,
    "description": "Use only data up to this NBI year (2025 = today; earlier years replay history).",
}
_BRIDGE_ID = {
    "type": "string",
    "description": "NBI structure number (e.g. A130250FJMUNNBI) or report form BR. DEPT. NO. + BIN (e.g. 'A-13-025 0FJ').",
}


def _spec(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required or []},
        },
    }


TOOL_SPECS: list[dict] = [
    _spec(
        "get_bridges",
        "List bridges from the 2025 inventory (compact rows, up to `limit`), optionally filtered by town, FHWA condition (Good/Fair/Poor) or cluster (Greater Boston/Western MA).",
        {
            "town": {"type": "string"},
            "condition": {"type": "string", "enum": ["Good", "Fair", "Poor"]},
            "cluster": {"type": "string", "enum": ["Greater Boston", "Western MA"]},
            "limit": {"type": "integer", "minimum": 1, "maximum": 200},
        },
    ),
    _spec(
        "get_bridge",
        "Full current record for one bridge: ratings by component, age, ADT, deck area, detour, location, structure type.",
        {"bridge_id": _BRIDGE_ID},
        ["bridge_id"],
    ),
    _spec(
        "get_bridge_history",
        "Condition rating history of one bridge since 1997: the years in which any rating changed.",
        {"bridge_id": _BRIDGE_ID, "as_of_year": _AS_OF},
        ["bridge_id"],
    ),
    _spec(
        "predict_risk",
        "Probability that one bridge enters Poor condition (lowest component rating <= 4) at least once within the horizon, with 90% interval, drivers and evidence.",
        {"bridge_id": _BRIDGE_ID, "years": _YEARS, "as_of_year": _AS_OF},
        ["bridge_id"],
    ),
    _spec(
        "predict_all_bridges",
        "Portfolio-level predictions: bridges ranked by probability of entering Poor within the horizon (compact rows, "
        "top_n of them). Default pool: Fair bridges (preventive-maintenance candidates); 'All' = every bridge with a "
        "prediction. Poor bridges have no Fair-to-Poor risk.",
        {
            "years": _YEARS,
            "as_of_year": _AS_OF,
            "top_n": {"type": "integer", "minimum": 1, "maximum": 200},
            "condition": {"type": "string", "enum": ["Fair", "Good", "All"]},
        },
    ),
    _spec(
        "run_backtest",
        "Historical time machine: train only on data up to cutoff_year, predict which Fair bridges enter Poor by end_year, and compare with actual outcomes, with oldest-first / worst-rating-first baselines and with a logistic-regression comparison model.",
        {
            "cutoff_year": {"type": "integer", "minimum": 2003, "maximum": 2024},
            "end_year": {"type": "integer", "minimum": 2004, "maximum": data_loader.CURRENT_NBI_YEAR},
            "top_k": {"type": "integer", "minimum": 1, "maximum": 100},
        },
    ),
    _spec(
        "run_backtest_windows",
        "Shorter 5-year backtests (2010-2015, 2015-2020, 2020-2025), each retrained on data up to its own cutoff.",
        {"top_k": {"type": "integer", "minimum": 1, "maximum": 100}},
    ),
    _spec(
        "time_to_poor",
        "Survival analysis of the bridges that were Fair in origin_year, followed to 2025: the Kaplan-Meier share "
        "that reached Poor within 1, 3, 5 and 10 years (all, starting rating 5, starting rating 6), a log-rank test "
        "of 5 against 6, and observed against expected first-Poor events for the model trained only on data up to "
        "origin_year.",
        {
            "origin_year": {
                "type": "integer",
                "minimum": 2003,
                "maximum": data_loader.CURRENT_NBI_YEAR - 1,
                "description": "Year in which the bridges were Fair (default 2015).",
            }
        },
    ),
]

def _predict_all_compact(years: int = 5, as_of_year: int = data_loader.CURRENT_NBI_YEAR, top_n: int = 15, condition: str = "Fair") -> dict:
    return prediction.predict_top_risks(years=years, as_of_year=as_of_year, top_n=top_n, condition=None if condition == "All" else condition)


FUNCTIONS: dict[str, Callable[..., Any]] = {
    # Tool names follow the plan's agent-tool table; the full contract functions stay in Python.
    "get_bridges": data_loader.find_bridges,
    "predict_all_bridges": _predict_all_compact,
    # Older names kept as aliases for any caller already using them.
    "find_bridges": data_loader.find_bridges,
    "get_bridge": lambda bridge_id: data_loader.get_bridge(bridge_id)
    or {"bridge_id": bridge_id, "error": "Unknown or ambiguous bridge id"},
    "get_bridge_history": data_loader.get_bridge_history_compact,
    "predict_risk": prediction.predict_risk,
    "predict_top_risks": prediction.predict_top_risks,
    "run_backtest": backtest.run_backtest_summary,
    "run_backtest_windows": lambda top_k=20: backtest.run_backtest_windows(top_k=top_k),
    "time_to_poor": lambda origin_year=2015: survival.survival_summary(origin_year=origin_year),
}


def responses_tool_specs() -> list[dict]:
    """The same tools in the flat shape of xAI's Responses API (and OpenAI's):
    ``{"type": "function", "name", "description", "parameters"}``. ``TOOL_SPECS`` is the
    nested Chat Completions shape used by Groq and by xAI's chat completions endpoint."""
    return [{"type": "function", **t["function"]} for t in TOOL_SPECS]


def xai_sdk_tools() -> list:
    """The same tools for the native ``xai_sdk`` client (``xai_sdk.chat.tool``); needs ``pip install xai-sdk``."""
    from xai_sdk.chat import tool  # imported lazily: optional dependency

    return [tool(name=t["function"]["name"], description=t["function"]["description"], parameters=t["function"]["parameters"]) for t in TOOL_SPECS]


def call_tool(name: str, arguments: dict | str | None = None) -> Any:
    """Run a tool by name with the model's arguments (dict or JSON string).

    Errors come back as ``{"error": ...}`` so the agent can explain them
    instead of crashing the loop.
    """
    if name not in FUNCTIONS:
        return {"error": f"Unknown tool {name}"}
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError as exc:
            return {"error": f"Arguments are not valid JSON: {exc}"}
    arguments = {k: v for k, v in (arguments or {}).items() if v is not None}
    try:
        return FUNCTIONS[name](**arguments)
    except (TypeError, ValueError) as exc:
        return {"error": str(exc)}
