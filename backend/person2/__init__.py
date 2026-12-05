"""Person 2 prediction engine (data_loader, prediction, backtest, survival, agent tool specs).

The modules import each other by plain name (``import data_loader``), as in the
feature/prediction branch, so this package puts its own folder on sys.path.
Load it with PREDICTION_MODULE=person2.prediction_engine. Data comes from
$BRIDGE_DATA_DIR or backend/data/bridges.
"""
import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
