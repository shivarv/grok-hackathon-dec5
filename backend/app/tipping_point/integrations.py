"""Loads teammates' modules (or the labeled mocks) by module path.

PREDICTION_MODULE -> Person 2: get_bridges, get_bridge_history, predict_risk,
                      predict_all_bridges, run_backtest
AGENT_MODULE      -> Person 1: run_agent(user_message, conversation_history=None)
"""
from __future__ import annotations

import importlib
from functools import lru_cache
from types import ModuleType

from app.core.config import get_settings

PROBABILITY_KEYS = ("risk_probability", "probability", "p_poor", "predicted_probability")


@lru_cache(maxsize=1)
def prediction() -> ModuleType:
    return importlib.import_module(get_settings().prediction_module)


@lru_cache(maxsize=1)
def agent() -> ModuleType:
    return importlib.import_module(get_settings().agent_module)


def is_mock(module: ModuleType) -> bool:
    return bool(getattr(module, "IS_MOCK", False))


def module_name(module: ModuleType) -> str:
    return getattr(module, "MODEL_NAME", None) or getattr(module, "AGENT_NAME", None) or module.__name__


def probability_of(result: dict) -> float | None:
    """Read the probability from a predict_risk() dict, tolerating key-name differences."""
    for key in PROBABILITY_KEYS:
        if key in result:
            v = result[key]
            return None if v is None else float(v)
    return None
