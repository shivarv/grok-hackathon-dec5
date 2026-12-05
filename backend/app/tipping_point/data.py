"""Data-access layer for the bridges track (read-only CSVs from the Grokathon repo).

All file access lives here so the rest of the code (financial engine,
optimizer, API) never touches pandas I/O directly. Bridge IDs are always
kept as strings to preserve leading zeros.
"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app.core.config import get_settings

BRIDGES_FILE = "DERIVED_bridges.csv"
UNIT_COSTS_FILE = "DERIVED_unit_costs.csv"
ELEMENTS_FILE = "DERIVED_elements.csv"
HISTORY_FILE = "DERIVED_rating_history.csv"

# AASHTO National Bridge Elements
DECK_ELEMENTS = {"12", "13", "15", "16", "38", "60", "65"}  # concrete decks / slabs / top flanges
JOINT_ELEMENTS = {"300", "301", "302", "303", "304", "305", "306"}

RATING_COLS = ["DECK_COND_058", "SUPERSTRUCTURE_COND_059", "SUBSTRUCTURE_COND_060", "CULVERT_COND_062"]


def _to_float(value) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def condition_from_ratings(row: pd.Series) -> str | None:
    """FHWA good/fair/poor from the lowest of items 58-62 (G >= 7, F 5-6, P <= 4)."""
    ratings = [r for r in (_to_float(row.get(c)) for c in RATING_COLS) if r is not None]
    if not ratings:
        return None
    low = min(ratings)
    return "G" if low >= 7 else "F" if low >= 5 else "P"


def _nbi_coord(value, negative: bool) -> float | None:
    """NBI items 16/17 are DDMMSSss strings, e.g. 42232420 -> 42 deg 23' 24.20"."""
    if not isinstance(value, str) or not value.strip().isdigit():
        return None
    v = value.strip().zfill(9 if negative else 8)
    deg_len = 3 if negative else 2
    deg = int(v[:deg_len])
    minutes = int(v[deg_len : deg_len + 2])
    seconds = int(v[deg_len + 2 :]) / 100
    dec = deg + minutes / 60 + seconds / 3600
    return -dec if negative else dec


class BridgeDataDAO:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir

    def _read(self, name: str) -> pd.DataFrame:
        return pd.read_csv(self.data_dir / name, dtype=str, keep_default_na=False, na_values=[""])

    @lru_cache(maxsize=1)
    def bridges(self) -> pd.DataFrame:
        df = self._read(BRIDGES_FILE)
        df["LAT"] = df["LAT_016"].map(lambda v: _nbi_coord(v, negative=False))
        df["LON"] = df["LONG_017"].map(lambda v: _nbi_coord(v, negative=True))
        return df.set_index("STRUCTURE_NUMBER_008", drop=False)

    @lru_cache(maxsize=1)
    def unit_costs(self) -> pd.DataFrame:
        df = self._read(UNIT_COSTS_FILE)
        for col in ("quantity", "office_estimate_unit", "low_bid_unit", "avg_other_bids_unit"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df["unit"] = df["unit"].str.strip().str.upper()
        return df

    @lru_cache(maxsize=1)
    def elements(self) -> pd.DataFrame:
        df = self._read(ELEMENTS_FILE)
        for col in ("TOTAL_QTY", "CS1_GOOD", "CS2_FAIR", "CS3_POOR", "CS4_SEVERE"):
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
        return df

    @lru_cache(maxsize=1)
    def history(self) -> pd.DataFrame:
        df = self._read(HISTORY_FILE)
        df["NBI_YEAR"] = df["NBI_YEAR"].astype(int)
        # Older years have no BRIDGE_CONDITION; derive it the FHWA way.
        derived = df.apply(condition_from_ratings, axis=1)
        df["CONDITION"] = df["BRIDGE_CONDITION"].fillna(derived)
        return df

    # ---- queries -------------------------------------------------------
    def get_bridge(self, bridge_id: str) -> pd.Series | None:
        df = self.bridges()
        return df.loc[bridge_id] if bridge_id in df.index else None

    def bridge_ids(self) -> list[str]:
        return list(self.bridges().index)

    def elements_for(self, bridge_id: str) -> pd.DataFrame:
        df = self.elements()
        return df[df["STRUCTURE_NUMBER_008"] == bridge_id]

    def history_for(self, bridge_id: str) -> pd.DataFrame:
        df = self.history()
        return df[df["CURRENT_STRUCTURE_NUMBER_008"] == bridge_id].sort_values("NBI_YEAR")


@lru_cache(maxsize=1)
def get_bridge_dao() -> BridgeDataDAO:
    return BridgeDataDAO(Path(get_settings().bridge_data_dir))
