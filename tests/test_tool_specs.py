"""Tests for prediction_tool_specs.py and the compact helpers (run: python -m unittest discover -s tests -v)."""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import data_loader as dl  # noqa: E402
import prediction as pr  # noqa: E402
import prediction_tool_specs as specs  # noqa: E402

TYPICAL_ARGS = {
    "get_bridges": {"condition": "Fair", "limit": 5},
    "get_bridge": {"bridge_id": "B-16-017 4WU"},
    "get_bridge_history": {"bridge_id": "B160174WUDOTNBI", "as_of_year": 2015},
    "predict_risk": {"bridge_id": "B160174WUDOTNBI", "years": 5},
    "predict_all_bridges": {"years": 10, "top_n": 5, "condition": "All"},
    "run_backtest": {},
    "run_backtest_windows": {"top_k": 10},
    "time_to_poor": {"origin_year": 2015},
}


class TestToolSpecs(unittest.TestCase):
    def test_every_spec_has_a_function(self):
        names = [t["function"]["name"] for t in specs.TOOL_SPECS]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(set(names) <= set(specs.FUNCTIONS))
        self.assertEqual(set(names), set(TYPICAL_ARGS))
        for required in ("get_bridges", "get_bridge_history", "predict_risk", "predict_all_bridges", "run_backtest"):
            self.assertIn(required, names)  # the plan's five agent tools
        flat = specs.responses_tool_specs()
        self.assertEqual([t["name"] for t in flat], names)
        self.assertTrue(all(t["type"] == "function" and t["parameters"]["type"] == "object" for t in flat))
        for tool in specs.TOOL_SPECS:
            self.assertEqual(tool["type"], "function")
            params = tool["function"]["parameters"]
            self.assertEqual(params["type"], "object")
            for key in params["required"]:
                self.assertIn(key, params["properties"])
        json.dumps(specs.TOOL_SPECS, allow_nan=False)

    def test_tools_return_small_json_without_errors(self):
        for name, args in TYPICAL_ARGS.items():
            with self.subTest(tool=name):
                out = specs.call_tool(name, json.dumps(args))  # models send arguments as a JSON string
                self.assertNotIn("error", out)
                text = json.dumps(out, allow_nan=False)
                self.assertLess(len(text), 20_000)

    def test_bad_calls_return_error_dicts(self):
        self.assertIn("error", specs.call_tool("no_such_tool", {}))
        self.assertIn("error", specs.call_tool("predict_risk", "{not json"))
        self.assertIn("error", specs.call_tool("predict_risk", {"bridge_id": "B160174WUDOTNBI", "years": 99}))
        self.assertIn("error", specs.call_tool("predict_risk", {"wrong_argument": 1}))
        self.assertIn("error", specs.call_tool("predict_risk", {"bridge_id": "NOT-A-BRIDGE"}))
        self.assertIn("error", specs.call_tool("get_bridge", {"bridge_id": "NOT-A-BRIDGE"}))
        self.assertIn("error", specs.call_tool("time_to_poor", {"origin_year": 2025}))  # no follow-up after 2025


class TestHelperOutputs(unittest.TestCase):
    def test_helper_functions_are_json_serializable(self):
        with_elements = dl.load_elements_raw()["STRUCTURE_NUMBER_008"].str.strip().iloc[0]
        elements = dl.get_elements(with_elements)
        self.assertTrue(elements)
        for obj in (
            elements,
            dl.find_bridges(),
            dl.get_bridge_history_compact("B160174WUDOTNBI"),
            pr.model_card(),
            pr.transition_matrix(2025, "deck"),
            pr.predict_top_risks(condition=None, top_n=200),
        ):
            json.dumps(obj, allow_nan=False)

    def test_ambiguous_report_form_returns_candidates(self):
        out = pr.predict_risk("B-16-060")
        self.assertIn("error", out)
        self.assertIsNone(out["risk_probability"])
        self.assertGreaterEqual(len(out["candidates"]), 2)
        self.assertGreaterEqual(len(dl.get_bridge_history_compact("B-16-060")["candidates"]), 2)
        self.assertIsNone(dl.get_bridge("B-16-060"))
        self.assertEqual(dl.get_bridge_history("B-16-060"), [])


if __name__ == "__main__":
    unittest.main()
