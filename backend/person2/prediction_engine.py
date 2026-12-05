"""Person 2 integration module: the five contract functions in one place.

The team backend loads Person 2 through one module path
(``PREDICTION_MODULE`` in ``backend/app/core/config.py`` on ``ui-layer``),
so this module re-exports the plan's five functions unchanged:

    get_bridges() -> list[dict]
    get_bridge_history(bridge_id, as_of_year=None) -> list[dict]
    predict_risk(bridge_id, years=5, as_of_year=2025) -> dict
    predict_all_bridges(years=5, as_of_year=2025) -> list[dict]
    run_backtest(cutoff_year=2015, end_year=2025, top_k=20) -> dict

Set ``PREDICTION_MODULE=prediction_engine`` with this folder on ``PYTHONPATH``.
"""

from backtest import run_backtest
from data_loader import get_bridge_history, get_bridges
from prediction import DEFAULT_CONFIG, predict_all_bridges, predict_risk

IS_MOCK = False
MODEL_NAME = DEFAULT_CONFIG.name

__all__ = ["get_bridges", "get_bridge_history", "predict_risk", "predict_all_bridges", "run_backtest", "IS_MOCK", "MODEL_NAME"]
