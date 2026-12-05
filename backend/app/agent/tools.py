"""Tool registry and dispatcher for the bridge agent.

Used by Grok's native tool calling (``get_grok_tools()`` gives the
OpenAI-compatible schemas) and by the rule-based agent in ``app.agent.agent``
(both call ``dispatch(name, arguments)``).

Tools the model may call (LLM-facing):
    search_bridges, get_bridge_history, predict_risk, get_backtest_summary,
    plan_portfolio, retrieve_evidence

Internal-only functions (never in the schemas, rejected by the dispatcher):
    estimate_cost, optimize_budget, predict_all_bridges
They take or return risk probabilities and dollar figures, which the model must
never supply. ``plan_portfolio`` runs them inside Python through the dashboard's
own pipeline: ``app.tipping_point.portfolio.candidates()`` (prediction module ->
``app.tipping_point.financial.estimate_cost``, mandatory-review flags) and then
``app.tipping_point.optimizer.optimize_budget``. That is exactly what
``POST /tp/optimize`` runs, so the agent's numbers equal the dashboard's.

Every call returns the same envelope::

    {"ok": bool, "data": ..., "error": {"code", "message"} | None,
     "source": "official_dataset" | "analytics_module" | "mock" | "unavailable",
     "data_labels": ["PUBLIC" | "DERIVED" | "SIMULATED", ...],
     "is_mock": bool, "warnings": [str, ...]}

Analytics functions are imported lazily from teammates' modules
(``ANALYTICS_MODULES``). The prediction module is the one named by the
``PREDICTION_MODULE`` setting, loaded through ``integrations.prediction()`` like
the dashboard does; its default is the labeled mock, so results are labeled
mock until ``PREDICTION_MODULE=prediction_engine`` is set. A module that cannot
be imported gives an ``unavailable`` envelope: nothing is estimated or made up
in its place. Mock
functions can only be supplied explicitly through
``ToolDispatcher(mock_dependencies=...)``, and every result they produce is
labeled ``source="mock"`` and ``is_mock=True``. A real module that sets
``IS_MOCK = True`` is labeled the same way.

Bridge lookup and rating history are read here, straight from the official
CSV files in the ``BRIDGE_DATA_DIR`` setting (``bridge_data_dir``) with the csv
module, so every value stays a string until it is converted on purpose and IDs
keep any leading zeros.
"""

from __future__ import annotations

import copy
import csv
import importlib
import json
import math
import threading
from pathlib import Path
from typing import Any, Callable

from app.agent.evidence import configured_data_dir
from app.agent.evidence import retrieve_evidence as _real_retrieve_evidence

# ---- constants -------------------------------------------------------------

# Stands for "the module named by the PREDICTION_MODULE setting", loaded through
# app.tipping_point.integrations.prediction() so the agent and the dashboard use
# the same prediction module.
PREDICTION_FROM_SETTINGS = "<PREDICTION_MODULE setting>"

# The single place teammates' module paths are defined. Override per dispatcher
# with ToolDispatcher(analytics_modules={"prediction": "..."}).
# The financial engine (app.tipping_point.financial) is reached through
# portfolio.candidates(), which prices every bridge with its estimate_cost().
ANALYTICS_MODULES: dict[str, str] = {
    "prediction": PREDICTION_FROM_SETTINGS,
    "portfolio": "app.tipping_point.portfolio",
    "optimizer": "app.tipping_point.optimizer",
}
# Which module (key of ANALYTICS_MODULES) each function is imported from.
ANALYTICS_FUNCTIONS: dict[str, str] = {
    "predict_risk": "prediction",
    "run_backtest": "prediction",
    "candidates": "portfolio",  # prediction -> financial -> mandatory flags, as the dashboard builds them
    "optimize_budget": "optimizer",
}
INJECTABLE = frozenset(ANALYTICS_FUNCTIONS) | {"retrieve_evidence"}

LLM_TOOL_NAMES = (
    "search_bridges",
    "get_bridge_history",
    "predict_risk",
    "get_backtest_summary",
    "plan_portfolio",
    "retrieve_evidence",
)
INTERNAL_TOOL_NAMES = frozenset({"estimate_cost", "optimize_budget", "predict_all_bridges"})

# Key names a prediction may use for its probability (same list as the dashboard's integrations.py).
PROBABILITY_KEYS = ("risk_probability", "probability", "p_poor", "predicted_probability")

FIRST_NBI_YEAR, LATEST_NBI_YEAR = 1992, 2025
MAX_BUDGET = 10_000_000_000  # $10B: well above any district budget; guards against typos
MAX_HORIZON_YEARS = 20
CONDITIONS = {"Good": "G", "Fair": "F", "Poor": "P"}
CONDITION_NAMES = {v: k for k, v in CONDITIONS.items()}
LABEL_ORDER = ("PUBLIC", "DERIVED", "SIMULATED")
LIST_LIMIT = 10  # list items kept in a compacted analytics result
SELECTED_LIMIT = 25  # funded bridges listed by plan_portfolio

RATING_FIELDS = {
    "deck": "DECK_COND_058",
    "superstructure": "SUPERSTRUCTURE_COND_059",
    "substructure": "SUBSTRUCTURE_COND_060",
    "culvert": "CULVERT_COND_062",
}

# ---- OpenAI-compatible schemas (LLM-facing tools only) ----------------------

_BRIDGE_ID = {
    "type": "string",
    "minLength": 1,
    "maxLength": 20,
    "description": "NBI structure number (STRUCTURE_NUMBER_008), e.g. 'B160524FEDOTNBI'. Use search_bridges to find it.",
}
_YEARS = {
    "type": "integer",
    "minimum": 1,
    "maximum": MAX_HORIZON_YEARS,
    "default": 5,
    "description": "Planning horizon in years.",
}

TOOL_SCHEMAS: dict[str, dict] = {
    "search_bridges": {
        "description": (
            "Find bridges among the 200 hackathon bridges (2025 NBI). Returns compact facts and current "
            "condition ratings, worst lowest rating first. Pass bridge_id to look up one bridge."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "bridge_id": _BRIDGE_ID,
                "town": {"type": "string", "maxLength": 50, "description": "Town name, e.g. 'Boston', 'Ashfield'."},
                "district": {
                    "type": ["string", "integer"],
                    "description": "MassDOT highway district 1-6 (data covers 1 = Western MA, 4 and 6 = Greater Boston).",
                },
                "condition": {"type": "string", "enum": ["Good", "Fair", "Poor"], "description": "FHWA overall condition."},
                "min_adt": {"type": "integer", "minimum": 0, "maximum": 1_000_000, "description": "Minimum average daily traffic."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 25, "default": 10},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    "get_bridge_history": {
        "description": "Year-by-year NBI condition ratings (deck, superstructure, substructure, culvert, lowest) for one bridge, 1992-2025.",
        "parameters": {
            "type": "object",
            "properties": {
                "bridge_id": _BRIDGE_ID,
                "as_of_year": {
                    "type": "integer",
                    "minimum": FIRST_NBI_YEAR,
                    "maximum": LATEST_NBI_YEAR,
                    "description": "Only return years up to and including this one.",
                },
            },
            "required": ["bridge_id"],
            "additionalProperties": False,
        },
    },
    "predict_risk": {
        "description": "Model probability that one bridge reaches Poor condition within the horizon, from the prediction module.",
        "parameters": {
            "type": "object",
            "properties": {
                "bridge_id": _BRIDGE_ID,
                "years": _YEARS,
                "as_of_year": {
                    "type": "integer",
                    "minimum": FIRST_NBI_YEAR,
                    "maximum": LATEST_NBI_YEAR,
                    "default": LATEST_NBI_YEAR,
                    "description": "Use only data up to this year.",
                },
            },
            "required": ["bridge_id"],
            "additionalProperties": False,
        },
    },
    "get_backtest_summary": {
        "description": "Historical back-test of the risk model: summary metrics only (precision, recall, Brier score, baselines).",
        "parameters": {
            "type": "object",
            "properties": {
                "cutoff_year": {"type": "integer", "minimum": FIRST_NBI_YEAR, "maximum": LATEST_NBI_YEAR - 1, "default": 2015},
                "end_year": {"type": "integer", "minimum": FIRST_NBI_YEAR + 1, "maximum": LATEST_NBI_YEAR, "default": 2025},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 200, "default": 20},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    "plan_portfolio": {
        "description": (
            "Recommend which bridges to fund for preventive maintenance within a budget. Risk probabilities "
            "and costs are computed internally from the prediction and financial modules; do not supply or "
            "estimate them. Poor or scour-critical bridges are listed for engineering review, not ranked."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "budget": {
                    "type": "number",
                    "exclusiveMinimum": 0,
                    "maximum": MAX_BUDGET,
                    "description": "Available preventive-maintenance budget in US dollars.",
                },
                "years": _YEARS,
                "effectiveness": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "default": 0.5,
                    "description": "Assumed share of the deterioration risk that preventive work avoids (0-1).",
                },
            },
            "required": ["budget"],
            "additionalProperties": False,
        },
    },
    "retrieve_evidence": {
        "description": (
            "Search one bridge's inspection reports and return cited page snippets "
            "(filename, 1-based page, PUBLIC or SIMULATED). Omit query for the latest condition summary."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "bridge_id": _BRIDGE_ID,
                "query": {"type": "string", "maxLength": 200, "description": "Keywords, e.g. 'spalling deck joints'."},
                "max_results": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5},
            },
            "required": ["bridge_id"],
            "additionalProperties": False,
        },
    },
}


def get_grok_tools() -> list[dict]:
    """OpenAI-compatible ``tools`` list for Grok. Internal functions are never included."""
    return [
        {"type": "function", "function": {"name": name, **copy.deepcopy(TOOL_SCHEMAS[name])}}
        for name in LLM_TOOL_NAMES
    ]


# ---- official dataset (CSV, strings only) ------------------------------------


class BridgeDataset:
    """The 200 bridges and their rating history, read lazily from the official CSVs."""

    def __init__(self, data_dir: Path | str | None = None):
        self.data_dir = Path(data_dir) if data_dir is not None else configured_data_dir()
        self._lock = threading.Lock()
        self._bridges: dict[str, dict[str, str]] | None = None
        self._history: dict[str, list[dict[str, str]]] | None = None

    def _read(self, name: str) -> list[dict[str, str]]:
        with (self.data_dir / name).open(newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))  # every value is a str

    def bridges(self) -> dict[str, dict[str, str]]:
        with self._lock:
            if self._bridges is None:
                self._bridges = {r["STRUCTURE_NUMBER_008"].strip(): r for r in self._read("DERIVED_bridges.csv")}
            return self._bridges

    def history(self, bridge_id: str) -> list[dict[str, str]]:
        with self._lock:
            if self._history is None:
                by_bridge: dict[str, list[dict[str, str]]] = {}
                # Join on CURRENT_STRUCTURE_NUMBER_008: STRUCTURE_NUMBER_008 holds the number used that year.
                for r in self._read("DERIVED_rating_history.csv"):
                    by_bridge.setdefault(r["CURRENT_STRUCTURE_NUMBER_008"].strip(), []).append(r)
                for rows in by_bridge.values():
                    rows.sort(key=lambda r: int(r["NBI_YEAR"]))
                self._history = by_bridge
        return self._history.get(bridge_id, [])


_default_dataset: BridgeDataset | None = None
_default_lock = threading.RLock()  # re-entrant: get_dispatcher() builds the dataset while holding it


def _dataset() -> BridgeDataset:
    global _default_dataset
    with _default_lock:
        if _default_dataset is None:
            _default_dataset = BridgeDataset()
        return _default_dataset


def get_bridges() -> list[dict]:
    """Agreed contract: all 200 bridges as full rows from DERIVED_bridges.csv (values are strings)."""
    return [dict(r) for r in _dataset().bridges().values()]


def get_bridge_history(bridge_id: str, as_of_year: int | None = None) -> list[dict]:
    """Agreed contract: full yearly rows from DERIVED_rating_history.csv for one bridge, oldest first."""
    rows = _dataset().history(str(bridge_id).strip())
    if as_of_year is not None:
        rows = [r for r in rows if int(r["NBI_YEAR"]) <= int(as_of_year)]
    return [dict(r) for r in rows]


# ---- small helpers -------------------------------------------------------------


def _rating(value: str) -> int | str | None:
    value = (value or "").strip()
    if value.isdigit():
        return int(value)
    return "N" if value == "N" else None


def _lowest(row: dict[str, str]) -> tuple[int | None, bool]:
    """(lowest rating, computed?). Blank LOWEST_RATING (before 2019) is min of items 58, 59, 60, 62,
    the rule that reproduces every filled LOWEST_RATING value in the file."""
    given = (row.get("LOWEST_RATING") or "").strip()
    if given.isdigit():
        return int(given), False
    values = [int(row[c]) for c in RATING_FIELDS.values() if (row.get(c) or "").strip().isdigit()]
    return (min(values) if values else None), True


def _int_or_none(value: str) -> int | None:
    value = (value or "").strip()
    return int(value) if value.lstrip("-").isdigit() else None


def _text(value: str) -> str:
    return " ".join((value or "").split())


def _compact_bridge(row: dict[str, str]) -> dict:
    lowest, _ = _lowest(row)
    rebuilt = _int_or_none(row.get("YEAR_RECONSTRUCTED_106", ""))
    return {
        "bridge_id": row["STRUCTURE_NUMBER_008"],
        "town": row.get("TOWN"),
        "district": row.get("HIGHWAY_DISTRICT_002"),
        "cluster": row.get("CLUSTER"),
        "facility_carried": _text(row.get("FACILITY_CARRIED_007", "")),
        "feature_crossed": _text(row.get("FEATURES_DESC_006A", "")),
        "year_built": _int_or_none(row.get("YEAR_BUILT_027", "")),
        "year_reconstructed": rebuilt or None,
        "adt": _int_or_none(row.get("ADT_029", "")),
        "condition": CONDITION_NAMES.get(row.get("BRIDGE_CONDITION", ""), None),
        "ratings": {k: _rating(row.get(c, "")) for k, c in RATING_FIELDS.items()},
        "lowest_rating": lowest,
        "scour_critical_113": row.get("SCOUR_CRITICAL_113"),
    }


def _labels(*groups) -> list[str]:
    found = {label for group in groups for label in (group or ()) if label in LABEL_ORDER}
    return [label for label in LABEL_ORDER if label in found]


def _envelope(ok, data=None, *, error=None, source, labels=(), is_mock=False, warnings=()) -> dict:
    return {
        "ok": bool(ok),
        "data": data,
        "error": error,
        "source": source,
        "data_labels": _labels(labels),
        "is_mock": bool(is_mock),
        "warnings": [str(w) for w in warnings],
    }


def _error(code: str, message: str, *, source: str = "official_dataset", warnings=()) -> dict:
    return _envelope(False, error={"code": code, "message": message}, source=source, warnings=warnings)


def _jsonable(value: Any) -> Any:
    """Plain JSON types only (numpy scalars become Python numbers, NaN/inf become None)."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    if hasattr(value, "item"):  # numpy scalar
        return _jsonable(value.item())
    return str(value)


def _is_scalar(v: Any) -> bool:
    return v is None or isinstance(v, (bool, int, float, str))


def _compact(value: Any, depth: int = 2, list_limit: int = LIST_LIMIT) -> Any:
    """Shrink an analytics result: nested dicts up to ``depth``, lists cut to ``list_limit``."""
    if _is_scalar(value):
        return value
    if isinstance(value, dict):
        if depth <= 0:
            return {k: v for k, v in value.items() if _is_scalar(v)}
        return {k: _compact(v, depth - 1, list_limit) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_compact(v, depth - 1, list_limit) for v in list(value)[:list_limit]]
    return value


def _probability(result: dict) -> tuple[bool, float | None]:
    """(key present?, probability) from a prediction dict."""
    for key in PROBABILITY_KEYS:
        if key in result:
            v = result[key]
            if v is None:
                return True, None
            if isinstance(v, bool) or not isinstance(v, (int, float)) and not hasattr(v, "item"):
                raise ValueError(f"{key} is not a number: {v!r}")
            p = float(v)
            if not (math.isfinite(p) and 0.0 <= p <= 1.0):
                raise ValueError(f"{key}={p} is outside 0-1")
            return True, p
    return False, None


# ---- argument validation -----------------------------------------------------


class ArgumentError(ValueError):
    pass


def _check_type(name: str, value: Any, spec: dict) -> Any:
    types = spec.get("type")
    types = types if isinstance(types, list) else [types]
    if "integer" in types and isinstance(value, float) and value.is_integer():
        value = int(value)  # 5.0 from a JSON number is fine
    ok = False
    for t in types:
        if t == "string" and isinstance(value, str):
            ok = True
        elif t == "integer" and isinstance(value, int) and not isinstance(value, bool):
            ok = True
        elif t == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
            ok = math.isfinite(value)
    if not ok:
        raise ArgumentError(f"'{name}' must be {' or '.join(types)}, got {type(value).__name__} {value!r}.")

    if isinstance(value, str):
        value = value.strip()
        if "enum" in spec:
            match = [e for e in spec["enum"] if e.lower() == value.lower()]
            if not match:
                raise ArgumentError(f"'{name}' must be one of {spec['enum']}, got {value!r}.")
            value = match[0]
        if len(value) < spec.get("minLength", 0):
            raise ArgumentError(f"'{name}' must not be empty.")
        if len(value) > spec.get("maxLength", 10_000):
            raise ArgumentError(f"'{name}' is longer than {spec['maxLength']} characters.")
    else:
        if "minimum" in spec and value < spec["minimum"]:
            raise ArgumentError(f"'{name}' must be at least {spec['minimum']}, got {value}.")
        if "exclusiveMinimum" in spec and value <= spec["exclusiveMinimum"]:
            raise ArgumentError(f"'{name}' must be greater than {spec['exclusiveMinimum']}, got {value}.")
        if "maximum" in spec and value > spec["maximum"]:
            raise ArgumentError(f"'{name}' must be at most {spec['maximum']}, got {value}.")
    return value


def validate_arguments(tool: str, arguments: Any) -> dict:
    """Check arguments against the tool's schema; return them cleaned and with defaults filled in."""
    if arguments is None:
        arguments = {}
    if isinstance(arguments, str):  # Grok sends arguments as a JSON string
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError as exc:
            raise ArgumentError(f"Arguments are not valid JSON: {exc.msg}.") from None
    if not isinstance(arguments, dict):
        raise ArgumentError("Arguments must be a JSON object.")

    schema = TOOL_SCHEMAS[tool]["parameters"]
    props = schema["properties"]
    unknown = sorted(set(arguments) - set(props))
    if unknown:
        raise ArgumentError(f"Unknown argument(s) for {tool}: {', '.join(unknown)}. Allowed: {', '.join(props)}.")

    clean: dict[str, Any] = {}
    for name, spec in props.items():
        value = arguments.get(name)
        if value is None:  # models often send null for "not given"
            if name in schema.get("required", []):
                raise ArgumentError(f"Missing required argument '{name}'.")
            if "default" in spec:
                clean[name] = spec["default"]
            continue
        clean[name] = _check_type(name, value, spec)
    return clean


# ---- dispatcher ----------------------------------------------------------------


class _Dependency:
    def __init__(self, func: Callable, *, is_mock: bool, origin: str):
        self.func = func
        self.is_mock = is_mock
        self.origin = origin

    @property
    def source(self) -> str:
        return "mock" if self.is_mock else "analytics_module"


class _Unavailable(Exception):
    pass


class ToolDispatcher:
    """Validates and runs LLM-facing tools.

    ``mock_dependencies`` is the only way to supply stand-in functions (tests,
    demos). Each one is labeled mock in every result it touches.
    ``analytics_modules`` changes where real functions are imported from.
    """

    def __init__(
        self,
        *,
        data_dir: Path | str | None = None,
        mock_dependencies: dict[str, Callable] | None = None,
        analytics_modules: dict[str, str] | None = None,
    ):
        mocks = dict(mock_dependencies or {})
        bad = sorted(set(mocks) - INJECTABLE)
        if bad:
            raise ValueError(f"Cannot mock {bad}; injectable: {sorted(INJECTABLE)}.")
        not_callable = sorted(k for k, f in mocks.items() if not callable(f))
        if not_callable:
            raise ValueError(f"Mock dependencies must be callable: {not_callable}.")
        unknown_modules = sorted(set(analytics_modules or {}) - set(ANALYTICS_MODULES))
        if unknown_modules:
            raise ValueError(f"Unknown analytics module key(s) {unknown_modules}; expected {sorted(ANALYTICS_MODULES)}.")
        self._mocks = mocks
        self._modules = {**ANALYTICS_MODULES, **(analytics_modules or {})}
        # None: the BRIDGE_DATA_DIR setting, through the shared (cached) dataset.
        self.dataset = BridgeDataset(data_dir) if data_dir is not None else _dataset()
        self._handlers: dict[str, Callable[[dict], dict]] = {
            "search_bridges": self._search_bridges,
            "get_bridge_history": self._get_bridge_history,
            "predict_risk": self._predict_risk,
            "get_backtest_summary": self._get_backtest_summary,
            "plan_portfolio": self._plan_portfolio,
            "retrieve_evidence": self._retrieve_evidence,
        }

    # -- public --

    def dispatch(self, name: Any, arguments: Any = None) -> dict:
        """Run one tool call. Never raises; problems come back as ok=False envelopes."""
        if not isinstance(name, str) or not name.strip():
            return _error("unknown_tool", "Tool name must be a non-empty string.", source="unavailable")
        name = name.strip()
        if name in INTERNAL_TOOL_NAMES:
            return _error(
                "internal_tool",
                f"'{name}' is internal and cannot be called by the assistant. "
                "Use plan_portfolio; risk probabilities and costs are computed in Python.",
                source="unavailable",
            )
        if name not in self._handlers:
            return _error(
                "unknown_tool", f"Unknown tool '{name}'. Available: {', '.join(LLM_TOOL_NAMES)}.", source="unavailable"
            )
        try:
            args = validate_arguments(name, arguments)
            if "bridge_id" in args:
                args["bridge_id"] = self._valid_bridge_id(args["bridge_id"])
            result = self._handlers[name](args)
        except ArgumentError as exc:
            return _error("invalid_arguments", str(exc), source="unavailable")
        except _Unavailable as exc:
            return _error(
                "unavailable",
                str(exc),
                source="unavailable",
                warnings=["No result was computed. Do not estimate or invent a value in its place."],
            )
        except Exception as exc:  # a bug here or in a teammate's module must not crash the agent
            return _error("tool_failed", f"{name} failed: {type(exc).__name__}: {exc}", source="unavailable")
        result["data"] = _jsonable(result["data"])
        return result

    # -- shared --

    def _valid_bridge_id(self, raw: str) -> str:
        bid = raw.strip().upper()
        if bid not in self.dataset.bridges():
            raise ArgumentError(
                f"Unknown bridge_id {raw!r}: not one of the {len(self.dataset.bridges())} bridges. "
                "Use search_bridges to find a valid STRUCTURE_NUMBER_008."
            )
        return bid

    def _resolve(self, name: str) -> _Dependency:
        if name in self._mocks:
            return _Dependency(self._mocks[name], is_mock=True, origin="injected mock")
        if name == "retrieve_evidence":
            return _Dependency(_real_retrieve_evidence, is_mock=False, origin="app.agent.evidence")
        path = self._modules[ANALYTICS_FUNCTIONS[name]]
        try:
            if path == PREDICTION_FROM_SETTINGS:
                from app.tipping_point import integrations

                module = integrations.prediction()
                path = module.__name__
            else:
                module = importlib.import_module(path)
        except ModuleNotFoundError as exc:
            if exc.name and (path == exc.name or path.startswith(exc.name + ".")):
                raise _Unavailable(f"{name} is unavailable: module {path} does not exist yet.") from None
            raise _Unavailable(f"{name} is unavailable: {path} needs missing package {exc.name!r}.") from None
        except Exception as exc:
            raise _Unavailable(f"{name} is unavailable: importing {path} failed ({type(exc).__name__}: {exc}).") from None
        func = getattr(module, name, None)
        if not callable(func):
            raise _Unavailable(f"{name} is unavailable: {path} does not define it.")
        return _Dependency(func, is_mock=bool(getattr(module, "IS_MOCK", False)), origin=path)

    @staticmethod
    def _result_is_mock(result: Any) -> bool:
        return isinstance(result, dict) and result.get("is_mock") is True

    # -- official dataset tools --

    def _search_bridges(self, args: dict) -> dict:
        bridges = self.dataset.bridges()
        warnings: list[str] = []
        if "bridge_id" in args:
            rows = [bridges[args["bridge_id"]]]
        else:
            rows = list(bridges.values())
            if "town" in args:
                town = args["town"].lower()
                rows = [r for r in rows if r.get("TOWN", "").lower() == town]
                if not rows:
                    towns = sorted({r.get("TOWN", "") for r in bridges.values()})
                    warnings.append(f"No bridges in town {args['town']!r}. Towns in the data: {', '.join(towns)}.")
            if "district" in args:
                district = str(args["district"]).strip()
                if not district.isdigit() or not 1 <= int(district) <= 6:
                    raise ArgumentError(f"'district' must be a MassDOT district 1-6, got {args['district']!r}.")
                district = f"{int(district):02d}"
                rows = [r for r in rows if r.get("HIGHWAY_DISTRICT_002") == district]
            if "condition" in args:
                rows = [r for r in rows if r.get("BRIDGE_CONDITION") == CONDITIONS[args["condition"]]]
            if "min_adt" in args:
                rows = [r for r in rows if (_int_or_none(r.get("ADT_029", "")) or 0) >= args["min_adt"]]

        compact = [_compact_bridge(r) for r in rows]
        compact.sort(key=lambda b: (b["lowest_rating"] if b["lowest_rating"] is not None else 99, -(b["adt"] or 0), b["bridge_id"]))
        limit = args["limit"]
        if len(compact) > limit:
            warnings.append(f"Showing {limit} of {len(compact)} matching bridges; narrow the filters or raise limit (max 25).")
        data = {"total_matches": len(compact), "returned": min(limit, len(compact)), "bridges": compact[:limit]}
        return _envelope(True, data, source="official_dataset", labels=["DERIVED"], warnings=warnings)

    def _get_bridge_history(self, args: dict) -> dict:
        rows = self.dataset.history(args["bridge_id"])
        as_of = args.get("as_of_year")
        if as_of is not None:
            rows = [r for r in rows if int(r["NBI_YEAR"]) <= as_of]
        history, computed = [], 0
        for r in rows:
            lowest, was_computed = _lowest(r)
            computed += was_computed and lowest is not None
            history.append(
                {"year": int(r["NBI_YEAR"]), **{k: _rating(r.get(c, "")) for k, c in RATING_FIELDS.items()}, "lowest_rating": lowest}
            )
        warnings = []
        if computed:
            warnings.append(
                f"lowest_rating for {computed} year(s) before 2019 is computed as the minimum of deck, "
                "superstructure, substructure and culvert (the dataset leaves it blank)."
            )
        missing = [h["year"] for h in history if all(h[k] is None for k in RATING_FIELDS)]
        if missing:
            warnings.append(f"No ratings recorded for year(s): {', '.join(map(str, missing))}.")
        if not history:
            warnings.append("No rating history for this bridge in the selected years.")
        data = {"bridge_id": args["bridge_id"], "as_of_year": as_of, "years": len(history), "history": history}
        return _envelope(True, data, source="official_dataset", labels=["DERIVED"], warnings=warnings)

    def _retrieve_evidence(self, args: dict) -> dict:
        dep = self._resolve("retrieve_evidence")
        result = dep.func(args["bridge_id"], query=args.get("query"), max_results=args["max_results"])
        evidence = result.get("evidence", [])
        labels = {e.get("source_type") for e in evidence}
        data = {"bridge_id": result.get("bridge_id", args["bridge_id"]), "evidence": evidence}
        return _envelope(
            True,
            data,
            source="mock" if dep.is_mock else "official_dataset",
            labels=labels,
            is_mock=dep.is_mock,
            warnings=result.get("warnings", []),
        )

    # -- analytics tools --

    def _predict_risk(self, args: dict) -> dict:
        dep = self._resolve("predict_risk")
        result = dep.func(args["bridge_id"], years=args["years"], as_of_year=args["as_of_year"])
        if not isinstance(result, dict):
            raise TypeError(f"predict_risk returned {type(result).__name__}, expected dict")
        _probability(result)  # rejects a malformed probability rather than passing it on
        is_mock = dep.is_mock or self._result_is_mock(result)
        warnings = list(result.get("warnings") or [])
        data = _compact({k: v for k, v in result.items() if k != "warnings"})
        return _envelope(
            True,
            data,
            source="mock" if is_mock else "analytics_module",
            labels=["DERIVED", *(result.get("data_labels") or [])],
            is_mock=is_mock,
            warnings=warnings,
        )

    def _get_backtest_summary(self, args: dict) -> dict:
        if args["cutoff_year"] >= args["end_year"]:
            raise ArgumentError("'cutoff_year' must be earlier than 'end_year'.")
        dep = self._resolve("run_backtest")
        result = dep.func(cutoff_year=args["cutoff_year"], end_year=args["end_year"], top_k=args["top_k"])
        if not isinstance(result, dict):
            raise TypeError(f"run_backtest returned {type(result).__name__}, expected dict")
        # Summary metrics only: scalars and small tables of scalars; per-bridge lists are dropped.
        # A table that also holds lists (e.g. model_metrics with its calibration bins) keeps its scalar parts.
        def _scalar_table(v: Any) -> bool:
            return _is_scalar(v) or (isinstance(v, dict) and all(_is_scalar(x) for x in v.values()))

        summary, dropped = {}, []
        for key, value in result.items():
            if key in ("warnings", "data_labels"):
                continue
            if _is_scalar(value):
                summary[key] = value
            elif isinstance(value, dict):
                kept = {k: v for k, v in value.items() if _scalar_table(v)}
                if kept:
                    summary[key] = kept
                if len(kept) < len(value):
                    dropped.append(key if not kept else f"{key} (lists inside it)")
            elif isinstance(value, (list, tuple)) and all(isinstance(v, str) for v in value):
                summary[key] = list(value)[:LIST_LIMIT]
            else:
                dropped.append(key)
        is_mock = dep.is_mock or self._result_is_mock(result)
        warnings = list(result.get("warnings") or [])
        if dropped:
            warnings.append(f"Per-bridge detail omitted from the summary: {', '.join(dropped)}.")
        return _envelope(
            True,
            summary,
            source="mock" if is_mock else "analytics_module",
            labels=["DERIVED", *(result.get("data_labels") or [])],
            is_mock=is_mock,
            warnings=warnings,
        )

    def _plan_portfolio(self, args: dict) -> dict:
        """The dashboard's pipeline, unchanged: portfolio.candidates() then optimize_budget().

        Identical to POST /tp/optimize for the same budget, years and effectiveness.
        """
        budget, years, effectiveness = float(args["budget"]), args["years"], float(args["effectiveness"])
        # Resolve both first: no partial plan if either module is missing.
        missing, deps = [], {}
        for name in ("candidates", "optimize_budget"):
            try:
                deps[name] = self._resolve(name)
            except _Unavailable as exc:
                missing.append(str(exc))
        if missing:
            raise _Unavailable("plan_portfolio needs the portfolio and optimizer modules. " + " ".join(missing))

        # Risk probabilities, costs and mandatory flags all come from portfolio.candidates().
        candidates = deps["candidates"].func(years, effectiveness)
        if not isinstance(candidates, (list, tuple)):
            raise TypeError(f"candidates returned {type(candidates).__name__}, expected list")
        candidates = list(candidates)
        prediction_mock = self._prediction_is_mock() if not deps["candidates"].is_mock else True
        result_mock = any(self._result_is_mock(c) for c in candidates)

        plan = deps["optimize_budget"].func(candidates, budget)
        if not isinstance(plan, dict):
            raise TypeError(f"optimize_budget returned {type(plan).__name__}, expected dict")
        result_mock |= self._result_is_mock(plan)

        warnings: list[str] = [str(w) for w in plan.get("warnings") or []]
        labels: list[str] = ["DERIVED", *(plan.get("data_labels") or [])]
        data: dict[str, Any] = {
            "budget": budget,
            "horizon_years": years,
            "assumed_effectiveness": effectiveness,
            "as_of_year": LATEST_NBI_YEAR,
            "risk_model": self._prediction_name(),
            "pipeline": {
                "bridges": len(candidates),
                "with_risk_probability": sum(1 for c in candidates if c.get("risk_probability") is not None),
                "costed": sum(1 for c in candidates if c.get("preventive_cost") is not None),
                "mandatory_review": sum(1 for c in candidates if c.get("mandatory")),
            },
        }
        for key, value in plan.items():
            if key in ("warnings", "data_labels"):
                continue
            if isinstance(value, (list, tuple)) and value and all(isinstance(v, dict) for v in value):
                limit = SELECTED_LIMIT if key.startswith("selected") else LIST_LIMIT
                data[f"{key}_count"] = len(value)
                data[key] = [{k: v for k, v in item.items() if _is_scalar(v)} for item in list(value)[:limit]]
                if len(value) > limit:
                    warnings.append(f"{key}: showing {limit} of {len(value)}.")
            else:
                data[key] = _compact(value, depth=1)

        is_mock = result_mock or prediction_mock or any(d.is_mock for d in deps.values())
        if prediction_mock and not deps["candidates"].is_mock:
            warnings.append("Risk probabilities come from a MOCK prediction module (PREDICTION_MODULE is not the real model).")
        return _envelope(
            True,
            data,
            source="mock" if is_mock else "analytics_module",
            labels=labels,
            is_mock=is_mock,
            warnings=warnings,
        )

    def _prediction_is_mock(self) -> bool:
        # portfolio.candidates() always uses the PREDICTION_MODULE setting (as the dashboard does).
        from app.tipping_point import integrations

        try:
            return integrations.is_mock(integrations.prediction())
        except Exception:
            return True  # unknown provenance is never presented as real

    def _prediction_name(self) -> str | None:
        from app.tipping_point import integrations

        try:
            return integrations.module_name(integrations.prediction())
        except Exception:
            return None


_default_dispatcher: ToolDispatcher | None = None


def get_dispatcher() -> ToolDispatcher:
    """The production dispatcher: real modules only, no mocks."""
    global _default_dispatcher
    with _default_lock:
        if _default_dispatcher is None:
            _default_dispatcher = ToolDispatcher()
        return _default_dispatcher


def dispatch(name: str, arguments: Any = None) -> dict:
    """Run an LLM-facing tool through the production dispatcher."""
    return get_dispatcher().dispatch(name, arguments)
