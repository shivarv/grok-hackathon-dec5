"""Data loading and preprocessing for Tipping Point AI (Person 2 module).

Reads the hackathon bridge files (Enlaye/Grokathon ``data/bridges``) and turns
them into clean, JSON-serializable records for the prediction engine, the
financial engine and the Grok agent.

Facts this module relies on (verified against the files, not assumed):

* ``DERIVED_bridges.csv``: 200 bridges, 125 columns, one row per bridge,
  NBI 2025. ``STRUCTURE_NUMBER_008`` is the join key (15 characters).
* ``DERIVED_rating_history.csv``: 4,814 rows, 144 columns, NBI years
  1992-2025 (1992-1996 cover only 8 bridges; 1997 onward is the usable
  history). Rows are joined to the inventory through
  ``CURRENT_STRUCTURE_NUMBER_008``; the row's own ``STRUCTURE_NUMBER_008``
  is the number used in that year (older numbering differs). There are no
  duplicate (bridge, year) rows, but 70 rows (19 bridges, 1997-2018) have
  every condition field blank: those are treated as missing observations.
* Overall condition follows the FHWA rule: the lowest of Items 58 (deck),
  59 (superstructure), 60 (substructure) and 62 (culvert); Item 61
  (channel) is NOT part of it. Good >= 7, Fair 5-6, Poor <= 4. This rule
  reproduces the supplied ``LOWEST_RATING`` / ``BRIDGE_CONDITION`` on all
  200 inventory rows and all 1,374 history rows that carry them.
* ``N`` means "not applicable" and is never converted to zero.
* All files are also in ``bridges.sqlite`` (identical text tables); the CSVs
  are read by default and the SQLite file is used only if a CSV is missing.

Every value returned by the public functions is a plain Python type
(``int``, ``float``, ``str``, ``bool``, ``None``, ``list``, ``dict``).
"""

from __future__ import annotations

import copy
import math
import os
import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

INVENTORY_FILE = "DERIVED_bridges.csv"
HISTORY_FILE = "DERIVED_rating_history.csv"
ELEMENTS_FILE = "DERIVED_elements.csv"
SQLITE_FILE = "bridges.sqlite"

#: Latest NBI year in the data; "current" means as of this inventory year.
CURRENT_NBI_YEAR = 2025
#: First NBI year with broad coverage (1992-1996 link only 8 bridges).
RELIABLE_HISTORY_START_YEAR = 1997
#: Look-back window (years) for trend features; 1997 + 3 = 2000 is the first year with a full window.
FEATURE_LOOKBACK_YEARS = 3

#: Components used for the FHWA overall condition (Items 58, 59, 60, 62).
COMPONENT_COLUMNS: dict[str, str] = {
    "deck": "DECK_COND_058",
    "superstructure": "SUPERSTRUCTURE_COND_059",
    "substructure": "SUBSTRUCTURE_COND_060",
    "culvert": "CULVERT_COND_062",
}
#: Item 61 is reported for context only; FHWA excludes it from overall condition.
CHANNEL_COLUMN = "CHANNEL_COND_061"

GOOD_MIN_RATING = 7
FAIR_MIN_RATING = 5
POOR_MAX_RATING = 4

SQ_FT_PER_SQ_M = 10.763910416709722
SQ_YD_PER_SQ_M = 1.1959900463010802

# FHWA Recording and Coding Guide (1995), Item 43A - kind of material/design.
STRUCTURE_KIND_LABELS = {
    "1": "Concrete",
    "2": "Concrete continuous",
    "3": "Steel",
    "4": "Steel continuous",
    "5": "Prestressed concrete",
    "6": "Prestressed concrete continuous",
    "7": "Wood or timber",
    "8": "Masonry",
    "9": "Aluminum, wrought iron, or cast iron",
    "0": "Other",
}

# FHWA Coding Guide Item 43B - type of design/construction.
STRUCTURE_TYPE_LABELS = {
    "01": "Slab",
    "02": "Stringer/multi-beam or girder",
    "03": "Girder and floorbeam system",
    "04": "Tee beam",
    "05": "Box beam or girders - multiple",
    "06": "Box beam or girders - single or spread",
    "07": "Frame (except frame culverts)",
    "08": "Orthotropic",
    "09": "Truss - deck",
    "10": "Truss - thru",
    "11": "Arch - deck",
    "12": "Arch - thru",
    "13": "Suspension",
    "14": "Stayed girder",
    "15": "Movable - lift",
    "16": "Movable - bascule",
    "17": "Movable - swing",
    "18": "Tunnel",
    "19": "Culvert (includes frame culverts)",
    "20": "Mixed types",
    "21": "Segmental box girder",
    "22": "Channel beam",
    "00": "Other",
}

# FHWA Coding Guide / DATA_DICTIONARY.md, Item 41.
OPEN_CLOSED_POSTED_LABELS = {
    "A": "Open, no restriction",
    "B": "Open, posting recommended but not legally implemented",
    "D": "Open, would be posted or closed except for temporary shoring",
    "E": "Open, temporary structure in place",
    "G": "New structure not yet open to traffic",
    "K": "Bridge closed to all traffic",
    "P": "Posted for load",
    "R": "Posted for other load-capacity restriction",
}

COMPONENT_LABELS = {
    "deck": "Deck (Item 58)",
    "superstructure": "Superstructure (Item 59)",
    "substructure": "Substructure (Item 60)",
    "culvert": "Culvert (Item 62)",
}

_DIGIT_RE = re.compile(r"^\d$")
_BDEPT_RE = re.compile(r"^([A-Z])-?(\d{2})-?(\d{3})\s*(?:[-/ ]?\s*([0-9A-Z]{3}))?$")


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def to_jsonable(obj: Any) -> Any:
    """Recursively convert NumPy/pandas values to native JSON-safe Python types.

    NaN, NaT, +/-inf and pandas NA become ``None``.
    """
    if obj is None:
        return None
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [to_jsonable(v) for v in obj.tolist()]
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        value = float(obj)
        return None if (math.isnan(value) or math.isinf(value)) else value
    if isinstance(obj, str):
        return obj
    if obj is pd.NA or obj is pd.NaT:
        return None
    try:
        if pd.isna(obj):
            return None
    except (TypeError, ValueError):
        pass
    return obj


def parse_rating(value: Any) -> int | None:
    """Parse one NBI condition rating code.

    Returns an int 0-9, or ``None`` for ``N`` (not applicable), blanks and
    anything that is not a single digit. ``N`` is never turned into zero.
    """
    if value is None:
        return None
    text = str(value).strip()
    if _DIGIT_RE.match(text):
        return int(text)
    return None


def condition_from_rating(rating: int | None) -> str | None:
    """FHWA Good/Fair/Poor class from an overall (lowest component) rating."""
    if rating is None:
        return None
    if rating >= GOOD_MIN_RATING:
        return "Good"
    if rating >= FAIR_MIN_RATING:
        return "Fair"
    return "Poor"


def _to_int(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return int(round(number))


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text or None


def nbi_latitude_to_decimal(code: Any) -> float | None:
    """Item 16 (XX deg XX min XX.XX sec, 8 digits) to decimal degrees."""
    text = "" if code is None else str(code).strip()
    if not text.isdigit() or int(text) == 0:
        return None
    text = text.zfill(8)
    degrees, minutes, seconds = int(text[0:2]), int(text[2:4]), int(text[4:8]) / 100.0
    if minutes >= 60 or seconds >= 60:
        return None
    value = degrees + minutes / 60.0 + seconds / 3600.0
    return round(value, 6) if 17.0 <= value <= 72.0 else None


def nbi_longitude_to_decimal(code: Any) -> float | None:
    """Item 17 (XXX deg XX min XX.XX sec, 9 digits) to signed decimal degrees.

    NBI longitudes are west of Greenwich, so the result is negative.
    """
    text = "" if code is None else str(code).strip()
    if not text.isdigit() or int(text) == 0:
        return None
    text = text.zfill(9)
    degrees, minutes, seconds = int(text[0:3]), int(text[3:5]), int(text[5:9]) / 100.0
    if minutes >= 60 or seconds >= 60:
        return None
    value = degrees + minutes / 60.0 + seconds / 3600.0
    return round(-value, 6) if 60.0 <= value <= 180.0 else None


def parse_inspection_date(code: Any, nbi_year: int | None = None) -> str | None:
    """Item 90 (MMYY) to ``"YYYY-MM"``.

    The CSVs drop leading zeros (``"622"`` is June 2022), so the code is
    zero-padded first. The century is chosen so the date is not after the
    NBI submission year when that year is known.
    """
    text = "" if code is None else str(code).strip()
    if not text.isdigit() or len(text) > 4:
        return None
    text = text.zfill(4)
    month, yy = int(text[:2]), int(text[2:])
    if not 1 <= month <= 12:
        return None
    candidates = [1900 + yy, 2000 + yy]
    if nbi_year is not None:
        not_after = [y for y in candidates if y <= nbi_year]
        year = max(not_after) if not_after else min(candidates, key=lambda y: abs(y - nbi_year))
    else:
        year = 2000 + yy if yy <= CURRENT_NBI_YEAR % 100 + 1 else 1900 + yy
    return f"{year:04d}-{month:02d}"


def bdept_and_bin(structure_number: str) -> tuple[str | None, str | None]:
    """BR. DEPT. NO. (``A-13-025``) and BIN (``0FJ``) from a structure number.

    Per the bridges README: characters 1-6 are the BR. DEPT. NO. and
    characters 7-9 the BIN.
    """
    sn = (structure_number or "").strip().upper()
    if len(sn) < 9 or not sn[0].isalpha():
        return None, None
    core = sn[:6]
    return f"{core[0]}-{core[1:3]}-{core[3:6]}", sn[6:9]


# ---------------------------------------------------------------------------
# File access
# ---------------------------------------------------------------------------


def _candidate_data_dirs() -> list[Path]:
    candidates: list[Path] = []
    for env in ("TIPPING_POINT_DATA_DIR", "BRIDGES_DATA_DIR", "BRIDGE_DATA_DIR"):
        value = os.environ.get(env)
        if value:
            candidates.append(Path(value))
    here = Path(__file__).resolve().parent
    for parent in [here, *here.parents]:
        candidates.append(parent / "data" / "bridges")
    return candidates


@lru_cache(maxsize=1)
def get_data_dir() -> Path:
    """Folder that holds the bridge files.

    Order: ``$TIPPING_POINT_DATA_DIR``, ``$BRIDGES_DATA_DIR``, ``$BRIDGE_DATA_DIR`` (the team backend's name), then the first
    ``data/bridges`` folder found walking up from this file.
    """
    for candidate in _candidate_data_dirs():
        if (candidate / INVENTORY_FILE).is_file() or (candidate / SQLITE_FILE).is_file():
            return candidate
    searched = ", ".join(str(c) for c in _candidate_data_dirs())
    raise FileNotFoundError(
        f"Bridge data not found. Put the Grokathon data/bridges folder next to the code "
        f"or set TIPPING_POINT_DATA_DIR. Searched: {searched}"
    )


def _read_table(file_name: str) -> pd.DataFrame:
    """Read a CSV as text (keeps leading zeros); fall back to bridges.sqlite."""
    data_dir = get_data_dir()
    csv_path = data_dir / file_name
    if csv_path.is_file():
        return pd.read_csv(csv_path, dtype=str, keep_default_na=False, na_filter=False)
    sqlite_path = data_dir / SQLITE_FILE
    if sqlite_path.is_file():
        table = Path(file_name).stem.lower()
        with sqlite3.connect(f"file:{sqlite_path.as_posix()}?mode=ro", uri=True) as con:
            frame = pd.read_sql(f'SELECT * FROM "{table}"', con)
        return frame.astype(str).replace({"None": "", "nan": ""})
    raise FileNotFoundError(f"{file_name} not found in {data_dir}")


@lru_cache(maxsize=1)
def load_inventory_raw() -> pd.DataFrame:
    """``DERIVED_bridges.csv`` exactly as published (all text)."""
    frame = _read_table(INVENTORY_FILE)
    frame["STRUCTURE_NUMBER_008"] = frame["STRUCTURE_NUMBER_008"].str.strip()
    if frame["STRUCTURE_NUMBER_008"].duplicated().any():
        dupes = frame.loc[frame["STRUCTURE_NUMBER_008"].duplicated(), "STRUCTURE_NUMBER_008"].tolist()
        raise ValueError(f"Duplicate STRUCTURE_NUMBER_008 in inventory: {dupes[:5]}")
    return frame


@lru_cache(maxsize=1)
def load_history_raw() -> pd.DataFrame:
    """``DERIVED_rating_history.csv`` exactly as published (all text)."""
    frame = _read_table(HISTORY_FILE)
    frame["CURRENT_STRUCTURE_NUMBER_008"] = frame["CURRENT_STRUCTURE_NUMBER_008"].str.strip()
    frame["STRUCTURE_NUMBER_008"] = frame["STRUCTURE_NUMBER_008"].str.strip()
    return frame


@lru_cache(maxsize=1)
def load_elements_raw() -> pd.DataFrame:
    """``DERIVED_elements.csv`` (2025 element condition states, 104 bridges)."""
    return _read_table(ELEMENTS_FILE)


# ---------------------------------------------------------------------------
# Clean tables
# ---------------------------------------------------------------------------


def _ratings_frame(raw: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=raw.index)
    for name, column in COMPONENT_COLUMNS.items():
        out[name] = raw[column].map(parse_rating).astype("Int64")
    out["channel"] = raw[CHANNEL_COLUMN].map(parse_rating).astype("Int64")
    out["overall_rating"] = out[list(COMPONENT_COLUMNS)].min(axis=1, skipna=True).astype("Int64")
    out["condition"] = out["overall_rating"].map(
        lambda r: None if pd.isna(r) else condition_from_rating(int(r))
    )
    blank = raw[[*COMPONENT_COLUMNS.values(), CHANNEL_COLUMN]].apply(lambda s: s.str.strip() == "")
    out["ratings_missing"] = blank.all(axis=1)
    return out


def _lowest_components(row: pd.Series) -> list[str]:
    rating = row["overall_rating"]
    if pd.isna(rating):
        return []
    return [name for name in COMPONENT_COLUMNS if not pd.isna(row[name]) and int(row[name]) == int(rating)]


@lru_cache(maxsize=1)
def load_inventory() -> pd.DataFrame:
    """Clean inventory table indexed by ``bridge_id`` (the 2025 record)."""
    raw = load_inventory_raw()
    ratings = _ratings_frame(raw)
    inv = pd.DataFrame({"bridge_id": raw["STRUCTURE_NUMBER_008"]})
    inv = pd.concat([inv, ratings], axis=1)
    inv["lowest_components"] = ratings.apply(_lowest_components, axis=1)
    inv["supplied_condition_code"] = raw["BRIDGE_CONDITION"].str.strip().replace("", None)
    inv["supplied_lowest_rating"] = raw["LOWEST_RATING"].map(_to_int)
    inv["town"] = raw["TOWN"].map(_clean_text)
    inv["cluster"] = raw["CLUSTER"].map(_clean_text)
    inv["highway_district"] = raw["HIGHWAY_DISTRICT_002"].map(_clean_text)
    inv["facility_carried"] = raw["FACILITY_CARRIED_007"].map(_clean_text)
    inv["feature_crossed"] = raw["FEATURES_DESC_006A"].map(_clean_text)
    inv["location"] = raw["LOCATION_009"].map(_clean_text)
    inv["owner_code"] = raw["OWNER_022"].map(_clean_text)
    inv["maintenance_code"] = raw["MAINTENANCE_021"].map(_clean_text)
    inv["year_built"] = raw["YEAR_BUILT_027"].map(_to_int)
    inv["year_reconstructed"] = raw["YEAR_RECONSTRUCTED_106"].map(_to_int).map(
        lambda y: None if y in (None, 0) else y
    )
    inv["adt"] = raw["ADT_029"].map(_to_int)
    inv["adt_year"] = raw["YEAR_ADT_030"].map(_to_int).map(lambda y: None if y in (None, 0) else y)
    inv["percent_trucks"] = raw["PERCENT_ADT_TRUCK_109"].map(_to_float)
    inv["detour_km"] = raw["DETOUR_KILOS_019"].map(_to_int)
    inv["deck_area_m2"] = raw["DECK_AREA"].map(_to_float)
    inv["structure_length_m"] = raw["STRUCTURE_LEN_MT_049"].map(_to_float)
    inv["deck_width_m"] = raw["DECK_WIDTH_MT_052"].map(_to_float)
    inv["structure_kind_code"] = raw["STRUCTURE_KIND_043A"].str.strip()
    inv["structure_type_code"] = raw["STRUCTURE_TYPE_043B"].str.strip()
    inv["open_closed_posted"] = raw["OPEN_CLOSED_POSTED_041"].str.strip()
    inv["scour_critical"] = raw["SCOUR_CRITICAL_113"].str.strip()
    inv["inspection_frequency_months"] = raw["INSPECT_FREQ_MONTHS_091"].map(_to_int)
    inv["inspection_date"] = raw["DATE_OF_INSPECT_090"].map(lambda c: parse_inspection_date(c, CURRENT_NBI_YEAR))
    inv["latitude"] = raw["LAT_016"].map(nbi_latitude_to_decimal)
    inv["longitude"] = raw["LONG_017"].map(nbi_longitude_to_decimal)
    inv["work_proposed_code"] = raw["WORK_PROPOSED_075A"].str.strip().replace("", None)
    return inv.set_index("bridge_id", drop=False)


@lru_cache(maxsize=1)
def load_history() -> pd.DataFrame:
    """Clean, chronologically sorted rating history (one row per bridge-year).

    Derived columns use only the bridge's own earlier rows, so filtering the
    table by year never leaks later information into earlier rows.
    """
    raw = load_history_raw()
    ratings = _ratings_frame(raw)
    hist = pd.DataFrame(
        {
            "bridge_id": raw["CURRENT_STRUCTURE_NUMBER_008"],
            "year": raw["NBI_YEAR"].map(_to_int),
            "historical_structure_number": raw["STRUCTURE_NUMBER_008"],
            "link_method": raw["LINK_METHOD"].map(_clean_text),
        }
    )
    hist = pd.concat([hist, ratings], axis=1)
    hist["year_built"] = raw["YEAR_BUILT_027"].map(_to_int).map(lambda y: None if y in (None, 0) else y)
    hist["year_reconstructed"] = raw["YEAR_RECONSTRUCTED_106"].map(_to_int).map(
        lambda y: None if y in (None, 0) else y
    )
    hist["adt"] = raw["ADT_029"].map(_to_int)
    hist["adt_year"] = raw["YEAR_ADT_030"].map(_to_int).map(lambda y: None if y in (None, 0) else y)
    hist["structure_kind_code"] = raw["STRUCTURE_KIND_043A"].str.strip()
    hist["open_closed_posted"] = raw["OPEN_CLOSED_POSTED_041"].str.strip()
    hist["inspection_frequency_months"] = raw["INSPECT_FREQ_MONTHS_091"].map(_to_int)
    hist["inspection_date"] = [
        parse_inspection_date(code, year) for code, year in zip(raw["DATE_OF_INSPECT_090"], hist["year"])
    ]

    # Duplicates: none exist in the published file, but keep the last row per
    # (bridge, year) defensively so the table stays one row per bridge-year.
    hist = hist.dropna(subset=["year"]).copy()
    hist["year"] = hist["year"].astype(int)
    hist = hist.drop_duplicates(subset=["bridge_id", "year"], keep="last")
    hist = hist.sort_values(["bridge_id", "year"]).reset_index(drop=True)

    # Age at the observation year, from that year's own record (no leakage).
    def _age(year: int, built: Any) -> int | None:
        if built is None or pd.isna(built) or built > year:
            return None
        return int(year - built)

    hist["age"] = [_age(y, b) for y, b in zip(hist["year"], hist["year_built"])]
    hist["years_since_reconstruction"] = [
        None if (r is None or pd.isna(r) or r > y) else int(y - r)
        for y, r in zip(hist["year"], hist["year_reconstructed"])
    ]

    rated = hist["overall_rating"].notna()
    hist["rated"] = rated

    # Inspection carried forward: same Item 90 date as the previous NBI year.
    prev_year = hist.groupby("bridge_id")["year"].shift()
    prev_insp = hist.groupby("bridge_id")["inspection_date"].shift()
    hist["years_since_previous_record"] = (hist["year"] - prev_year).astype("Int64")
    hist["inspection_carried_forward"] = [
        bool(cur is not None and prev is not None and not pd.isna(prev) and cur == prev and gap == 1)
        for cur, prev, gap in zip(hist["inspection_date"], prev_insp, hist["years_since_previous_record"].fillna(0))
    ]

    # Per-bridge sequential features over rated rows only.
    rating_change: list[Any] = [None] * len(hist)
    years_since_prev_rated: list[Any] = [None] * len(hist)
    years_in_rating: list[Any] = [None] * len(hist)
    years_since_improvement: list[Any] = [None] * len(hist)
    decreases_so_far: list[Any] = [None] * len(hist)
    for _, idx in hist.groupby("bridge_id").indices.items():
        last_rating = None
        last_year = None
        last_improvement_year = None
        rating_since_year = None
        n_decreases = 0
        for i in idx:
            year = int(hist.at[i, "year"])
            rating = hist.at[i, "overall_rating"]
            if pd.isna(rating):
                if last_improvement_year is not None:
                    years_since_improvement[i] = year - last_improvement_year
                continue
            rating = int(rating)
            if last_rating is not None:
                change = rating - last_rating
                rating_change[i] = change
                years_since_prev_rated[i] = year - last_year
                if change > 0:
                    last_improvement_year = year
                if change < 0:
                    n_decreases += 1
                if change != 0:
                    rating_since_year = year
            else:
                rating_since_year = year
            years_in_rating[i] = year - rating_since_year
            if last_improvement_year is not None:
                years_since_improvement[i] = year - last_improvement_year
            decreases_so_far[i] = n_decreases
            last_rating, last_year = rating, year
    hist["rating_change"] = pd.array(rating_change, dtype="Int64")
    hist["years_since_previous_rating"] = pd.array(years_since_prev_rated, dtype="Int64")
    hist["years_at_current_rating"] = pd.array(years_in_rating, dtype="Int64")
    hist["years_since_last_improvement"] = pd.array(years_since_improvement, dtype="Int64")
    hist["rating_decreases_to_date"] = pd.array(decreases_so_far, dtype="Int64")
    return hist


# ---------------------------------------------------------------------------
# Lookups used by the prediction and backtest modules
# ---------------------------------------------------------------------------


def known_bridge_ids() -> list[str]:
    return load_inventory().index.tolist()


def resolve_bridge_id(text: Any) -> tuple[str | None, list[str]]:
    """Map user text to a ``STRUCTURE_NUMBER_008``.

    Accepts the full structure number (``A130250FJMUNNBI``) or the report
    form BR. DEPT. NO. with optional BIN (``A-13-025``, ``A-13-025 0FJ``).
    Returns ``(bridge_id, candidates)``; ``bridge_id`` is ``None`` when the
    text matches no bridge or more than one (then ``candidates`` lists them).
    """
    if text is None:
        return None, []
    query = str(text).strip().upper()
    inv = load_inventory()
    if query in inv.index:
        return query, [query]
    match = _BDEPT_RE.match(query)
    if not match:
        return None, []
    letter, town_no, seq, bin_code = match.groups()
    prefix = f"{letter}{town_no}{seq}"
    candidates = [bid for bid in inv.index if bid.startswith(prefix)]
    if bin_code:
        candidates = [bid for bid in candidates if bid[6:9] == bin_code]
    if len(candidates) == 1:
        return candidates[0], candidates
    return None, candidates


def history_for(bridge_id: str, as_of_year: int | None = None) -> pd.DataFrame:
    """Clean history rows for one bridge, optionally only years <= as_of_year."""
    hist = load_history()
    rows = hist[hist["bridge_id"] == bridge_id]
    if as_of_year is not None:
        rows = rows[rows["year"] <= int(as_of_year)]
    return rows


def latest_rated_row(bridge_id: str, as_of_year: int) -> pd.Series | None:
    """Most recent rated history row in or before ``as_of_year``."""
    rows = history_for(bridge_id, as_of_year)
    rows = rows[rows["rated"]]
    if rows.empty:
        return None
    return rows.iloc[-1]


FEATURE_COLUMNS = [
    "year",
    "lowest_rating",
    "condition",
    "components_at_lowest",
    "lowest_rating_change",
    "rating_drops_recent",
    "rating_improvements_recent",
    "years_at_current_rating",
    "age",
    "years_since_reconstruction",
    "reconstructed",
    "adt",
    "structure_kind_code",
    "steel",
]


def feature_table(as_of_year: int, lookback: int = FEATURE_LOOKBACK_YEARS) -> pd.DataFrame:
    """Predictive features for every bridge with a rated record in ``as_of_year``.

    Built only from each bridge's records in ``as_of_year`` and earlier, so a
    table for a past year never sees later inspections. One row per bridge,
    indexed by ``bridge_id``:

    * ``lowest_rating`` / ``condition``: FHWA overall rating and class that year.
    * ``components_at_lowest``: how many of Items 58/59/60/62 share the lowest rating.
    * ``lowest_rating_change``: lowest rating now minus the lowest rating at the
      latest rated record at least ``lookback`` years earlier (negative = decline;
      NaN when no such record exists).
    * ``rating_drops_recent`` / ``rating_improvements_recent``: decreases and
      increases of the lowest rating recorded in the last ``lookback`` years.
    * ``years_at_current_rating``: as in the history table (it grows with the
      length of the record, so compare it only within one year).
    * ``age``, ``years_since_reconstruction``, ``reconstructed``, ``adt`` and
      ``structure_kind_code`` (Item 43A; ``steel`` = 3 or 4): from that year's record.
    """
    year = int(as_of_year)
    hist = load_history()
    past = hist[(hist["year"] <= year) & hist["rated"]]
    now = past[past["year"] == year].set_index("bridge_id")
    if now.empty:
        return pd.DataFrame(columns=FEATURE_COLUMNS, index=pd.Index([], name="bridge_id"))

    lowest = now["overall_rating"].astype(int)
    components = now[list(COMPONENT_COLUMNS)].astype("float").to_numpy()
    at_lowest = (components == lowest.to_numpy(dtype=float)[:, None]).sum(axis=1)

    # ``past`` keeps load_history's (bridge, year) order, so last() is the latest record.
    earlier = past[past["year"] <= year - lookback].groupby("bridge_id")["overall_rating"].last()
    change = lowest.astype(float) - earlier.reindex(now.index).astype(float)

    recent = past[past["year"] > year - lookback]
    step = recent["rating_change"].astype("float")
    drops = (step < 0).groupby(recent["bridge_id"]).sum().reindex(now.index, fill_value=0)
    ups = (step > 0).groupby(recent["bridge_id"]).sum().reindex(now.index, fill_value=0)

    frame = pd.DataFrame(
        {
            "year": year,
            "lowest_rating": lowest,
            "condition": now["condition"],
            "components_at_lowest": at_lowest.astype(int),
            "lowest_rating_change": change,
            "rating_drops_recent": drops.astype(int),
            "rating_improvements_recent": ups.astype(int),
            "years_at_current_rating": now["years_at_current_rating"].astype("float"),
            "age": now["age"].astype("float"),
            "years_since_reconstruction": now["years_since_reconstruction"].astype("float"),
            "reconstructed": now["years_since_reconstruction"].notna(),
            "adt": now["adt"].astype("float"),
            "structure_kind_code": now["structure_kind_code"],
            "steel": now["structure_kind_code"].isin(["3", "4"]),
        },
        index=now.index,
    )
    return frame[FEATURE_COLUMNS]


# ---------------------------------------------------------------------------
# Public API (integration contract)
# ---------------------------------------------------------------------------


def _opt_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return int(value)


def _opt_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return float(value)


def _bridge_record(row: pd.Series) -> dict[str, Any]:
    bdept, bin_code = bdept_and_bin(row["bridge_id"])
    year_built = _opt_int(row["year_built"])
    age = None if year_built is None else CURRENT_NBI_YEAR - year_built
    area = _opt_float(row["deck_area_m2"])
    record = {
        "bridge_id": row["bridge_id"],
        "bdept_no": bdept,
        "bin": bin_code,
        "town": row["town"],
        "cluster": row["cluster"],
        "current_rating": None if pd.isna(row["overall_rating"]) else int(row["overall_rating"]),
        "condition": row["condition"],
        "lowest_components": list(row["lowest_components"]),
        "component_ratings": {
            name: (None if pd.isna(row[name]) else int(row[name])) for name in COMPONENT_COLUMNS
        },
        "channel_rating": None if pd.isna(row["channel"]) else int(row["channel"]),
        "year_built": year_built,
        "year_reconstructed": _opt_int(row["year_reconstructed"]),
        "age": age,
        "adt": _opt_int(row["adt"]),
        "adt_year": _opt_int(row["adt_year"]),
        "percent_trucks": _opt_float(row["percent_trucks"]),
        "deck_area": area,
        "deck_area_m2": area,
        "deck_area_sq_ft": None if area is None else round(area * SQ_FT_PER_SQ_M, 1),
        "deck_area_sq_yd": None if area is None else round(area * SQ_YD_PER_SQ_M, 1),
        "detour_km": _opt_int(row["detour_km"]),
        "latitude": _opt_float(row["latitude"]),
        "longitude": _opt_float(row["longitude"]),
        "facility_carried": row["facility_carried"],
        "feature_crossed": row["feature_crossed"],
        "location": row["location"],
        "owner_code": row["owner_code"],
        "structure_kind": STRUCTURE_KIND_LABELS.get(row["structure_kind_code"]),
        "structure_type": STRUCTURE_TYPE_LABELS.get(row["structure_type_code"]),
        "open_closed_posted": row["open_closed_posted"],
        "open_closed_posted_label": OPEN_CLOSED_POSTED_LABELS.get(row["open_closed_posted"]),
        "scour_critical_code": row["scour_critical"],
        "inspection_date": row["inspection_date"],
        "inspection_frequency_months": _opt_int(row["inspection_frequency_months"]),
        "nbi_year": CURRENT_NBI_YEAR,
        "data_label": "DERIVED",
        "source": f"{INVENTORY_FILE} (FHWA NBI 2025, organizer-derived)",
    }
    return to_jsonable(record)


@lru_cache(maxsize=1)
def _bridges_cache() -> tuple[dict[str, Any], ...]:
    inv = load_inventory()
    return tuple(_bridge_record(row) for _, row in inv.iterrows())


def get_bridges() -> list[dict]:
    """All 200 bridges with their current (NBI 2025) characteristics.

    Units: ``deck_area`` is square metres (Item 49 length x Item 52 deck
    width; the published DECK_AREA), also given in sq ft and sq yd;
    ``detour_km`` is kilometres (Item 19; 199 means 199 km or more, 0 means
    a ground-level bypass is available); ``age`` is years as of 2025.
    """
    return copy.deepcopy(list(_bridges_cache()))


def get_bridge(bridge_id: str) -> dict | None:
    """One bridge record (accepts the structure number or ``A-13-025 0FJ`` form)."""
    resolved, _ = resolve_bridge_id(bridge_id)
    if resolved is None:
        return None
    for record in _bridges_cache():
        if record["bridge_id"] == resolved:
            return copy.deepcopy(record)
    return None


def find_bridges(
    town: str | None = None,
    condition: str | None = None,
    cluster: str | None = None,
    limit: int = 25,
) -> dict:
    """Compact, filtered bridge list for an LLM tool call.

    Filters are case-insensitive exact matches (town ``"Boston"``, condition
    ``"Fair"``, cluster ``"Western MA"``). Results are sorted by lowest
    rating, then bridge id.
    """
    rows = list(_bridges_cache())
    if town:
        rows = [r for r in rows if (r["town"] or "").lower() == str(town).strip().lower()]
    if condition:
        rows = [r for r in rows if (r["condition"] or "").lower() == str(condition).strip().lower()]
    if cluster:
        rows = [r for r in rows if (r["cluster"] or "").lower() == str(cluster).strip().lower()]
    rows.sort(key=lambda r: (r["current_rating"] if r["current_rating"] is not None else 99, r["bridge_id"]))
    limit = max(1, int(limit))
    keep = ["bridge_id", "bdept_no", "town", "cluster", "current_rating", "condition", "year_built", "age", "adt", "deck_area_m2", "detour_km", "facility_carried", "feature_crossed"]
    return to_jsonable(
        {
            "matched": len(rows),
            "returned": min(limit, len(rows)),
            "bridges": [{k: r[k] for k in keep} for r in rows[:limit]],
            "source": INVENTORY_FILE,
        }
    )


def _history_record(row: pd.Series) -> dict[str, Any]:
    def opt_int(value: Any) -> int | None:
        return None if value is None or pd.isna(value) else int(value)

    return to_jsonable(
        {
            "bridge_id": row["bridge_id"],
            "year": int(row["year"]),
            "deck": opt_int(row["deck"]),
            "superstructure": opt_int(row["superstructure"]),
            "substructure": opt_int(row["substructure"]),
            "culvert": opt_int(row["culvert"]),
            "channel": opt_int(row["channel"]),
            "overall_rating": opt_int(row["overall_rating"]),
            "condition": row["condition"],
            "rated": bool(row["rated"]),
            "rating_change": opt_int(row["rating_change"]),
            "years_since_previous_rating": opt_int(row["years_since_previous_rating"]),
            "years_at_current_rating": opt_int(row["years_at_current_rating"]),
            "years_since_last_improvement": opt_int(row["years_since_last_improvement"]),
            "rating_decreases_to_date": opt_int(row["rating_decreases_to_date"]),
            "age": opt_int(row["age"]),
            "year_built": opt_int(row["year_built"]),
            "year_reconstructed": opt_int(row["year_reconstructed"]),
            "years_since_reconstruction": opt_int(row["years_since_reconstruction"]),
            "adt": opt_int(row["adt"]),
            "adt_year": opt_int(row["adt_year"]),
            "inspection_date": row["inspection_date"],
            "inspection_carried_forward": bool(row["inspection_carried_forward"]),
            "inspection_frequency_months": opt_int(row["inspection_frequency_months"]),
            "open_closed_posted": row["open_closed_posted"] or None,
            "historical_structure_number": row["historical_structure_number"],
            "link_method": row["link_method"],
            "source": HISTORY_FILE,
        }
    )


def get_bridge_history(bridge_id: str, as_of_year: int | None = None) -> list[dict]:
    """Chronological condition history for one bridge.

    ``as_of_year`` keeps only NBI years <= that year (used for backtests).
    Each record has the component ratings (``None`` = not applicable or not
    recorded), the FHWA overall rating/condition, the change since the
    previous rated year, years at the current rating, years since the last
    observed improvement, age, ADT as recorded that year, and whether the
    Item 90 inspection date was simply carried forward from the year before
    (an unchanged rating in such a year is not a new inspection).
    Rows with every rating blank are returned with ``rated: false``.
    Returns ``[]`` for an unknown bridge.
    """
    resolved, _ = resolve_bridge_id(bridge_id)
    if resolved is None:
        return []
    rows = history_for(resolved, as_of_year)
    return [_history_record(row) for _, row in rows.iterrows()]


def get_bridge_history_compact(bridge_id: str, as_of_year: int | None = None) -> dict:
    """Small history for an LLM tool call: only the years where a rating changed.

    The full yearly table is ``get_bridge_history``; this keeps the first and
    last rated year plus every year in which any component or the lowest
    rating changed (a few hundred bytes instead of ~20 KB).
    """
    resolved, candidates = resolve_bridge_id(bridge_id)
    if resolved is None:
        return {"bridge_id": bridge_id, "error": "Unknown or ambiguous bridge id", "candidates": candidates}
    rows = history_for(resolved, as_of_year)
    rated = rows[rows["rated"]]
    keep, previous = [], None
    for i, (_, r) in enumerate(rated.iterrows()):
        current = tuple(None if pd.isna(r[c]) else int(r[c]) for c in [*COMPONENT_COLUMNS, "overall_rating"])
        if i == 0 or i == len(rated) - 1 or current != previous:
            keep.append(
                {
                    "year": int(r["year"]),
                    "lowest": current[-1],
                    "condition": r["condition"],
                    **{c: v for c, v in zip(COMPONENT_COLUMNS, current[:-1]) if v is not None},
                }
            )
        previous = current
    return to_jsonable(
        {
            "bridge_id": resolved,
            "years_covered": [int(rated["year"].min()), int(rated["year"].max())] if len(rated) else None,
            "rated_years": int(len(rated)),
            "unrated_years": int((~rows["rated"]).sum()),
            "change_points": keep,
            "source": HISTORY_FILE,
            "note": "Only years where a rating changed (plus first and last). Ratings are carried forward between inspections.",
        }
    )


def get_elements(bridge_id: str) -> list[dict]:
    """2025 element-level condition quantities (CS1-CS4) for one bridge.

    Only 104 bridges have element data, and it is a 2025 snapshot: never use
    it as a feature for historical (pre-2025) predictions.
    """
    resolved, _ = resolve_bridge_id(bridge_id)
    if resolved is None:
        return []
    el = load_elements_raw()
    rows = el[el["STRUCTURE_NUMBER_008"].str.strip() == resolved]
    out = []
    for _, r in rows.iterrows():
        total = _to_float(r["TOTAL_QTY"])
        cs = {k: _to_float(r[c]) for k, c in [("cs1_good", "CS1_GOOD"), ("cs2_fair", "CS2_FAIR"), ("cs3_poor", "CS3_POOR"), ("cs4_severe", "CS4_SEVERE")]}
        poor_share = None
        if total and total > 0 and cs["cs3_poor"] is not None and cs["cs4_severe"] is not None:
            poor_share = round((cs["cs3_poor"] + cs["cs4_severe"]) / total, 4)
        out.append(
            to_jsonable(
                {
                    "bridge_id": resolved,
                    "element_no": _to_int(r["ELEMENT_NO"]),
                    "element_name": _clean_text(r["ELEMENT_NAME"]),
                    "parent_element_no": _to_int(r["PARENT_ELEMENT_NO"]),
                    "total_qty": total,
                    **cs,
                    "share_cs3_or_cs4": poor_share,
                    "year": CURRENT_NBI_YEAR,
                    "source": ELEMENTS_FILE,
                }
            )
        )
    return out


def data_summary() -> dict:
    """Counts and consistency checks for the loaded data (for README/demo)."""
    inv = load_inventory()
    hist = load_history()
    computed = inv["condition"].map({"Good": "G", "Fair": "F", "Poor": "P"})
    supplied = inv["supplied_condition_code"]
    hist_raw = load_history_raw()
    supplied_hist = hist_raw["LOWEST_RATING"].map(_to_int)
    raw_ratings = _ratings_frame(hist_raw)["overall_rating"]
    has_supplied = supplied_hist.notna()
    years = hist["year"]
    return to_jsonable(
        {
            "data_dir": str(get_data_dir()),
            "bridges": int(len(inv)),
            "condition_counts": inv["condition"].value_counts().to_dict(),
            "cluster_counts": inv["cluster"].value_counts().to_dict(),
            "computed_condition_matches_supplied": int((computed == supplied).sum()),
            "history_rows": int(len(hist)),
            "history_rows_unrated": int((~hist["rated"]).sum()),
            "history_years": [int(years.min()), int(years.max())],
            "history_rows_with_supplied_lowest_rating": int(has_supplied.sum()),
            "history_lowest_rating_matches_rule": int(
                (raw_ratings[has_supplied].astype(float) == supplied_hist[has_supplied].astype(float)).sum()
            ),
            "bridges_per_year": hist.groupby("year")["bridge_id"].nunique().to_dict(),
            "inspection_carried_forward_share": round(
                float(hist.loc[hist["years_since_previous_record"] == 1, "inspection_carried_forward"].mean()), 4
            ),
        }
    )


def clear_caches() -> None:
    """Drop all cached tables (call after replacing the data files)."""
    for fn in (
        get_data_dir,
        load_inventory_raw,
        load_history_raw,
        load_elements_raw,
        load_inventory,
        load_history,
        _bridges_cache,
    ):
        fn.cache_clear()
