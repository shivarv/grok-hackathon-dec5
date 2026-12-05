"""Tests for app.agent.tools: schemas, validation, dispatch, dataset tools and portfolio orchestration.

Analytics come from the team modules: the PREDICTION_MODULE setting (labeled
mock by default), app.tipping_point.portfolio and app.tipping_point.optimizer.
* a module that cannot be imported must give "unavailable" (tested by pointing
  the dispatcher at a module path that does not exist),
* orchestration is tested with explicitly injected MOCK functions, which must
  be labeled mock in every result, and
* plan_portfolio must return exactly what the dashboard's optimizer returns.
"""

import json
import sys
import types

import pytest

from app.agent import tools
from app.agent.evidence import DEFAULT_DATA_DIR
from app.agent.tools import INJECTABLE, INTERNAL_TOOL_NAMES, LLM_TOOL_NAMES, ToolDispatcher, get_grok_tools

MISSING_MODULE = "app.analytics.does_not_exist"

pytestmark = pytest.mark.skipif(
    not (DEFAULT_DATA_DIR / "DERIVED_bridges.csv").exists(), reason="bridges dataset not in backend/data/bridges"
)

ENVELOPE_KEYS = {"ok", "data", "error", "source", "data_labels", "is_mock", "warnings"}
SOURCES = {"official_dataset", "analytics_module", "mock", "unavailable"}


@pytest.fixture(scope="module")
def dispatcher():
    return ToolDispatcher()  # production configuration: no mocks


def _check_envelope(result):
    assert set(result) == ENVELOPE_KEYS
    assert result["source"] in SOURCES
    assert set(result["data_labels"]) <= {"PUBLIC", "DERIVED", "SIMULATED"}
    assert isinstance(result["warnings"], list)
    json.dumps(result)  # JSON-serializable
    if not result["ok"]:
        assert result["data"] is None and set(result["error"]) == {"code", "message"}
    return result


# ---- schemas ---------------------------------------------------------------


def test_grok_schemas_are_openai_compatible():
    schemas = get_grok_tools()
    assert [s["function"]["name"] for s in schemas] == list(LLM_TOOL_NAMES)
    for s in schemas:
        assert s["type"] == "function"
        fn = s["function"]
        assert set(fn) == {"name", "description", "parameters"}
        assert fn["parameters"]["type"] == "object"
        assert fn["parameters"]["additionalProperties"] is False
        assert set(fn["parameters"]["required"]) <= set(fn["parameters"]["properties"])
    json.dumps(schemas)


def test_internal_tools_absent_from_grok_schemas():
    names = {s["function"]["name"] for s in get_grok_tools()}
    assert names.isdisjoint(INTERNAL_TOOL_NAMES)
    text = json.dumps(get_grok_tools())
    for internal in ("estimate_cost", "optimize_budget", "predict_all_bridges", "get_bridges"):
        assert f'"{internal}"' not in text
    # The model is never asked for a probability or a cost.
    for s in get_grok_tools():
        props = s["function"]["parameters"]["properties"]
        assert not {"risk_probability", "probability", "cost", "candidates", "preventive_cost"} & set(props)


def test_schema_copies_cannot_alter_registry():
    get_grok_tools()[0]["function"]["parameters"]["properties"]["limit"]["maximum"] = 10_000
    assert tools.TOOL_SCHEMAS["search_bridges"]["parameters"]["properties"]["limit"]["maximum"] == 25


# ---- real bridge lookup ----------------------------------------------------------


def test_search_bridges_by_id(dispatcher):
    r = _check_envelope(dispatcher.dispatch("search_bridges", {"bridge_id": "b160524fedotnbi"}))
    assert r["ok"] and r["source"] == "official_dataset" and r["data_labels"] == ["DERIVED"] and not r["is_mock"]
    (bridge,) = r["data"]["bridges"]
    assert bridge["bridge_id"] == "B160524FEDOTNBI"
    assert bridge["town"] == "Boston" and bridge["district"] == "06"
    assert bridge["condition"] in ("Good", "Fair", "Poor")
    assert set(bridge["ratings"]) == {"deck", "superstructure", "substructure", "culvert"}
    assert len(bridge) <= 14  # compact, not 125 columns


def test_search_bridges_filters_and_limit(dispatcher):
    r = _check_envelope(dispatcher.dispatch("search_bridges", {"town": "Boston", "condition": "poor", "min_adt": 1000}))
    assert r["ok"]
    bridges = r["data"]["bridges"]
    assert 0 < len(bridges) <= 10 and r["data"]["returned"] == len(bridges)
    assert all(b["town"] == "Boston" and b["condition"] == "Poor" and b["adt"] >= 1000 for b in bridges)
    lows = [b["lowest_rating"] for b in bridges]
    assert lows == sorted(lows)  # worst first

    western = dispatcher.dispatch("search_bridges", {"district": 1, "limit": 25})
    assert western["data"]["total_matches"] == 60 and western["data"]["returned"] == 25
    assert all(b["district"] == "01" for b in western["data"]["bridges"])
    assert any("Showing 25 of 60" in w for w in western["warnings"])

    assert dispatcher.dispatch("search_bridges", {})["data"]["total_matches"] == 200


def test_get_bridges_contract_keeps_ids_as_strings():
    rows = tools.get_bridges()
    assert len(rows) == 200
    assert all(isinstance(r["STRUCTURE_NUMBER_008"], str) and len(r["STRUCTURE_NUMBER_008"]) == 15 for r in rows)
    first = next(r for r in rows if r["STRUCTURE_NUMBER_008"] == "B160174WYDOTNBI")
    assert first["LONG_017"] == "071023027"  # leading zero kept


# ---- historical data ---------------------------------------------------------------


def test_get_bridge_history(dispatcher):
    r = _check_envelope(dispatcher.dispatch("get_bridge_history", {"bridge_id": "B160524FEDOTNBI"}))
    assert r["ok"] and r["data_labels"] == ["DERIVED"]
    history = r["data"]["history"]
    assert history and all(set(h) == {"year", "deck", "superstructure", "substructure", "culvert", "lowest_rating"} for h in history)
    years = [h["year"] for h in history]
    assert years == sorted(years) and years[-1] == 2025
    assert history[-1]["deck"] == 4  # matches DERIVED_bridges.csv for 2025


def test_history_joins_on_current_structure_number():
    # Rows from before 2010 use older numbers (e.g. MHD instead of DOT); the join must still find them.
    raw = tools.get_bridge_history("B160524FEDOTNBI")
    assert {r["CURRENT_STRUCTURE_NUMBER_008"] for r in raw} == {"B160524FEDOTNBI"}
    assert any(r["STRUCTURE_NUMBER_008"] != "B160524FEDOTNBI" for r in raw)
    assert all(int(r["NBI_YEAR"]) <= 2000 for r in tools.get_bridge_history("B160524FEDOTNBI", as_of_year=2000))


def test_history_as_of_year_and_computed_lowest(dispatcher):
    r = dispatcher.dispatch("get_bridge_history", {"bridge_id": "B160524FEDOTNBI", "as_of_year": 2000})
    assert r["ok"] and all(h["year"] <= 2000 for h in r["data"]["history"])
    h = r["data"]["history"][0]
    numeric = [h[k] for k in ("deck", "superstructure", "substructure", "culvert") if isinstance(h[k], int)]
    assert h["lowest_rating"] == min(numeric)
    assert any("computed" in w for w in r["warnings"])


# ---- evidence ----------------------------------------------------------------------


def test_retrieve_evidence_tool(dispatcher):
    r = _check_envelope(dispatcher.dispatch("retrieve_evidence", {"bridge_id": "B160524FEDOTNBI", "query": "joint seal"}))
    assert r["ok"] and r["source"] == "official_dataset" and not r["is_mock"]
    assert r["data_labels"] == ["SIMULATED"]
    ev = r["data"]["evidence"]
    assert 0 < len(ev) <= 5 and all(e["matched_query"] for e in ev)

    public = dispatcher.dispatch("retrieve_evidence", {"bridge_id": "A130250FJMUNNBI"})
    assert public["data_labels"] == ["PUBLIC"]

    none = _check_envelope(dispatcher.dispatch("retrieve_evidence", {"bridge_id": "B160174WYDOTNBI"}))
    assert none["ok"] and none["data"]["evidence"] == [] and any("No inspection reports" in w for w in none["warnings"])


# ---- invalid arguments / unknown tools -------------------------------------------------


@pytest.mark.parametrize(
    "tool, args, fragment",
    [
        ("get_bridge_history", {}, "Missing required argument 'bridge_id'"),
        ("get_bridge_history", {"bridge_id": "NOT_A_BRIDGE"}, "Unknown bridge_id"),
        ("get_bridge_history", {"bridge_id": "B160524FEDOTNBI", "as_of_year": 1850}, "at least 1992"),
        ("search_bridges", {"limit": 26}, "at most 25"),
        ("search_bridges", {"condition": "Terrible"}, "must be one of"),
        ("search_bridges", {"district": 9}, "district 1-6"),
        ("search_bridges", {"colour": "red"}, "Unknown argument"),
        ("search_bridges", "{not json", "not valid JSON"),
        ("search_bridges", ["town", "Boston"], "JSON object"),
        ("predict_risk", {"bridge_id": "B160524FEDOTNBI", "years": 0}, "at least 1"),
        ("predict_risk", {"bridge_id": "B160524FEDOTNBI", "years": "five"}, "must be integer"),
        ("plan_portfolio", {}, "Missing required argument 'budget'"),
        ("plan_portfolio", {"budget": -5}, "greater than 0"),
        ("plan_portfolio", {"budget": 0}, "greater than 0"),
        ("plan_portfolio", {"budget": 1e13}, "at most"),
        ("plan_portfolio", {"budget": True}, "must be number"),
        ("plan_portfolio", {"budget": 1e6, "effectiveness": 1.5}, "at most 1"),
        ("plan_portfolio", {"budget": 1e6, "years": 50}, "at most 20"),
        ("plan_portfolio", {"budget": 1e6, "risk_probability": 0.9}, "Unknown argument"),
        ("get_backtest_summary", {"cutoff_year": 2020, "end_year": 2015}, "earlier than"),
        ("retrieve_evidence", {"bridge_id": "B160524FEDOTNBI", "max_results": 50}, "at most 10"),
    ],
)
def test_invalid_arguments(dispatcher, tool, args, fragment):
    r = _check_envelope(dispatcher.dispatch(tool, args))
    assert not r["ok"] and r["error"]["code"] == "invalid_arguments"
    assert fragment in r["error"]["message"], r["error"]["message"]


def test_json_string_arguments_and_float_years(dispatcher):
    r = dispatcher.dispatch("get_bridge_history", '{"bridge_id": "B160524FEDOTNBI", "as_of_year": 2000.0}')
    assert r["ok"] and r["data"]["as_of_year"] == 2000


@pytest.mark.parametrize("name", ["delete_bridge", "", None, 42, "SEARCH_BRIDGES"])
def test_unknown_tools(dispatcher, name):
    r = _check_envelope(dispatcher.dispatch(name, {}))
    assert not r["ok"] and r["error"]["code"] == "unknown_tool"


@pytest.mark.parametrize("name", sorted(INTERNAL_TOOL_NAMES))
def test_internal_tools_rejected_even_when_named(name):
    # Even with working (mock) functions injected, the model cannot reach them by name.
    # (estimate_cost and predict_all_bridges are not injectable any more: portfolio.candidates() calls them.)
    injected = {name: lambda *a, **k: {"is_mock": True}} if name in INJECTABLE else {}
    d = ToolDispatcher(mock_dependencies=injected)
    args = {"bridge_id": "B160524FEDOTNBI", "risk_probability": 0.9, "candidates": [], "budget": 1}
    r = _check_envelope(d.dispatch(name, args))
    assert not r["ok"] and r["error"]["code"] == "internal_tool"
    assert tools.dispatch(name, args)["error"]["code"] == "internal_tool"


# ---- missing analytics modules ---------------------------------------------------------


@pytest.mark.parametrize(
    "tool, args",
    [
        ("predict_risk", {"bridge_id": "B160524FEDOTNBI"}),
        ("get_backtest_summary", {}),
        ("plan_portfolio", {"budget": 5_000_000}),
    ],
)
def test_missing_analytics_modules_are_unavailable(tool, args):
    d = ToolDispatcher(analytics_modules={key: MISSING_MODULE for key in tools.ANALYTICS_MODULES})
    r = _check_envelope(d.dispatch(tool, args))
    assert not r["ok"] and r["source"] == "unavailable" and r["error"]["code"] == "unavailable"
    assert r["data"] is None  # nothing fabricated
    assert "does not exist yet" in r["error"]["message"]


def test_analytics_point_at_team_modules():
    assert tools.ANALYTICS_MODULES["prediction"] == tools.PREDICTION_FROM_SETTINGS
    assert tools.ANALYTICS_MODULES["portfolio"] == "app.tipping_point.portfolio"
    assert tools.ANALYTICS_MODULES["optimizer"] == "app.tipping_point.optimizer"


def test_prediction_comes_from_the_dashboard_setting(dispatcher):
    from app.tipping_point import integrations

    model = integrations.prediction()
    r = _check_envelope(dispatcher.dispatch("predict_risk", {"bridge_id": "A130250FJMUNNBI"}))
    assert r["ok"]
    assert r["is_mock"] == integrations.is_mock(model)
    assert r["source"] == ("mock" if integrations.is_mock(model) else "analytics_module")
    expected = integrations.probability_of(model.predict_risk("A130250FJMUNNBI", years=5, as_of_year=2025))
    assert r["data"]["risk_probability"] == expected


def test_plan_portfolio_matches_dashboard_optimizer(dispatcher):
    # Same pipeline as POST /tp/optimize: portfolio.candidates() -> optimize_budget().
    from app.tipping_point import integrations, portfolio
    from app.tipping_point.optimizer import optimize_budget

    r = _check_envelope(dispatcher.dispatch("plan_portfolio", {"budget": 2_000_000}))
    assert r["ok"]
    expected = optimize_budget(list(portfolio.candidates(5, 0.5)), 2_000_000.0)
    data = r["data"]
    assert [b["bridge_id"] for b in data["selected_bridges"]] == [b["bridge_id"] for b in expected["selected_bridges"]]
    assert data["allocated_budget"] == expected["allocated_budget"]
    assert data["total_expected_net_benefit"] == expected["total_expected_net_benefit"]
    assert data["mandatory_bridges_count"] == len(expected["mandatory_bridges"])
    assert r["is_mock"] == integrations.is_mock(integrations.prediction())


def test_module_without_function_is_unavailable(monkeypatch):
    fake = types.ModuleType("fake_prediction_without_function")
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    d = ToolDispatcher(analytics_modules={"prediction": fake.__name__})
    r = d.dispatch("predict_risk", {"bridge_id": "B160524FEDOTNBI"})
    assert r["error"]["code"] == "unavailable" and "does not define" in r["error"]["message"]


def test_real_module_flagged_is_mock_is_labeled(monkeypatch):
    fake = types.ModuleType("fake_mock_prediction")
    fake.IS_MOCK = True
    fake.predict_risk = lambda bridge_id, years=5, as_of_year=2025: {"bridge_id": bridge_id, "risk_probability": 0.2}
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    r = ToolDispatcher(analytics_modules={"prediction": fake.__name__}).dispatch("predict_risk", {"bridge_id": "B160524FEDOTNBI"})
    assert r["ok"] and r["is_mock"] and r["source"] == "mock"


def test_analytics_exception_is_contained():
    def broken(*a, **k):
        raise RuntimeError("model file missing")

    r = _check_envelope(ToolDispatcher(mock_dependencies={"predict_risk": broken}).dispatch("predict_risk", {"bridge_id": "B160524FEDOTNBI"}))
    assert not r["ok"] and r["error"]["code"] == "tool_failed" and "model file missing" in r["error"]["message"]


def test_invalid_probability_from_module_is_rejected():
    d = ToolDispatcher(mock_dependencies={"predict_risk": lambda b, years, as_of_year: {"risk_probability": 1.7}})
    r = d.dispatch("predict_risk", {"bridge_id": "B160524FEDOTNBI"})
    assert not r["ok"] and r["error"]["code"] == "tool_failed" and "outside 0-1" in r["error"]["message"]


def test_bad_mock_configuration_is_refused():
    with pytest.raises(ValueError):
        ToolDispatcher(mock_dependencies={"get_bridges": lambda: []})
    with pytest.raises(ValueError):
        ToolDispatcher(mock_dependencies={"predict_risk": "not callable"})


# ---- injected test fixtures (MOCK) --------------------------------------------------------


class MockAnalytics:
    """MOCK prediction, portfolio-candidate and optimizer functions for orchestration tests only.

    Values are arbitrary test fixtures, not estimates of anything real.
    """

    def __init__(self):
        self.calls = {"candidates": [], "optimize_budget": []}

    def predict_risk(self, bridge_id, years=5, as_of_year=2025):
        return {"bridge_id": bridge_id, "risk_probability": 0.25, "horizon_years": years, "as_of_year": as_of_year,
                "risk_factors": {"age": 60}, "warnings": ["MOCK prediction"]}

    def candidates(self, years=5, effectiveness=0.5):
        self.calls["candidates"].append((years, effectiveness))
        return (
            {"bridge_id": "B160524FEDOTNBI", "risk_probability": None, "preventive_cost": None,
             "expected_net_benefit": None, "town": "Boston", "condition": "P", "mandatory": True,
             "mandatory_reason": "Poor condition: route to engineering review, not preventive optimization"},
            {"bridge_id": "A130250FJMUNNBI", "risk_probability": 0.30, "preventive_cost": 100_000.0,
             "expected_net_benefit": 50_000.0, "town": "Ashfield", "condition": "F", "mandatory": False,
             "mandatory_reason": None},
            {"bridge_id": "B160174WYDOTNBI", "risk_probability": 0.10, "preventive_cost": 100_000.0,
             "expected_net_benefit": 10_000.0, "town": "Boston", "condition": "F", "mandatory": False,
             "mandatory_reason": None},
        )

    def optimize_budget(self, candidates, budget):
        self.calls["optimize_budget"].append((candidates, budget))
        eligible = sorted(
            (c for c in candidates if not c["mandatory"] and (c.get("expected_net_benefit") or 0) > 0),
            key=lambda c: -c["expected_net_benefit"],
        )
        selected, spent = [], 0.0
        for c in eligible:
            if spent + c["preventive_cost"] <= budget:
                selected.append(c)
                spent += c["preventive_cost"]
        return {
            "budget": budget,
            "allocated_budget": spent,
            "selected_bridges": [{**c, "nested": {"dropped": True}} for c in selected],
            "mandatory_bridges": [c for c in candidates if c["mandatory"]] * 12,  # 12 copies: exercises the list limit
            "optimization_method": "MOCK greedy",
        }

    def deps(self):
        return {name: getattr(self, name) for name in ("predict_risk", "candidates", "optimize_budget")}


def test_plan_portfolio_orchestration_with_injected_mocks():
    mock = MockAnalytics()
    d = ToolDispatcher(mock_dependencies=mock.deps())
    r = _check_envelope(d.dispatch("plan_portfolio", {"budget": 150_000, "years": 7, "effectiveness": 0.6}))

    assert r["ok"] and r["is_mock"] and r["source"] == "mock" and "DERIVED" in r["data_labels"]

    # Python built the candidates once, with the tool's horizon and effectiveness.
    assert mock.calls["candidates"] == [(7, 0.6)]
    # The optimizer got exactly those candidates and the budget.
    (candidates, budget), = mock.calls["optimize_budget"]
    assert budget == 150_000.0 and [c["bridge_id"] for c in candidates] == [
        "B160524FEDOTNBI", "A130250FJMUNNBI", "B160174WYDOTNBI"]

    data = r["data"]
    assert data["pipeline"] == {"bridges": 3, "with_risk_probability": 2, "costed": 2, "mandatory_review": 1}
    # Budget 150k fits one 100k project; A13025 (higher benefit) wins; B16052 is Poor -> review.
    assert data["selected_bridges_count"] == 1
    assert data["selected_bridges"][0]["bridge_id"] == "A130250FJMUNNBI"
    assert "nested" not in data["selected_bridges"][0]  # compact: scalars only
    assert data["mandatory_bridges_count"] == 12 and len(data["mandatory_bridges"]) == 10
    assert any("mandatory_bridges: showing 10" in w for w in r["warnings"])


def test_plan_portfolio_is_unavailable_if_any_module_missing():
    mock = MockAnalytics()
    deps = mock.deps()
    del deps["optimize_budget"]  # optimizer module missing
    d = ToolDispatcher(mock_dependencies=deps, analytics_modules={"optimizer": MISSING_MODULE})
    r = d.dispatch("plan_portfolio", {"budget": 1_000_000})
    assert not r["ok"] and r["error"]["code"] == "unavailable" and "optimize_budget" in r["error"]["message"]
    assert mock.calls["candidates"] == []  # nothing ran: no partial plan


def test_predict_risk_and_backtest_with_injected_mocks():
    mock = MockAnalytics()

    def run_backtest(cutoff_year=2015, end_year=2025, top_k=20):
        return {"cutoff_year": cutoff_year, "end_year": end_year, "top_k": top_k, "model_brier_score": 0.11,
                "methods": {"Model": {"precision_at_k": 0.5, "recall_at_k": 0.3}},
                "top_predictions": [{"bridge_id": "X"}] * 20, "limitations": ["MOCK"]}

    d = ToolDispatcher(mock_dependencies={**mock.deps(), "run_backtest": run_backtest})
    p = _check_envelope(d.dispatch("predict_risk", {"bridge_id": "B160524FEDOTNBI", "years": 3}))
    assert p["ok"] and p["is_mock"] and p["data"]["risk_probability"] == 0.25 and p["data"]["horizon_years"] == 3
    assert p["warnings"] == ["MOCK prediction"]

    b = _check_envelope(d.dispatch("get_backtest_summary", {"cutoff_year": 2010, "top_k": 15}))
    assert b["ok"] and b["is_mock"]
    assert b["data"]["model_brier_score"] == 0.11 and b["data"]["methods"]["Model"]["precision_at_k"] == 0.5
    assert "top_predictions" not in b["data"]  # summary only
    assert b["data"]["cutoff_year"] == 2010 and b["data"]["top_k"] == 15


def test_mocked_evidence_is_labeled_mock():
    fake = lambda bridge_id, query=None, max_results=5: {"bridge_id": bridge_id, "evidence": [], "warnings": []}
    r = ToolDispatcher(mock_dependencies={"retrieve_evidence": fake}).dispatch("retrieve_evidence", {"bridge_id": "B160524FEDOTNBI"})
    assert r["ok"] and r["is_mock"] and r["source"] == "mock"


def test_production_dispatcher_has_no_mocks():
    assert tools.get_dispatcher()._mocks == {}
