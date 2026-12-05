"""Tests for prediction.py (run: python -m unittest discover -s tests -v, or pytest)."""

import json
import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import data_loader as dl  # noqa: E402
import prediction as pr  # noqa: E402


class TestTransitionMatrices(unittest.TestCase):
    def test_rows_sum_to_one_and_poor_absorbs(self):
        for year in (2010, 2015, 2025):
            for config in (pr.DEFAULT_CONFIG, pr.RATING_ONLY_CONFIG):
                model = pr.fit_model(year, config)
                matrices = [model.matrix_parent, *model.matrix_unit.values(), *model.matrix_band.values()]
                for m in matrices:
                    np.testing.assert_allclose(m.sum(axis=1), 1.0, atol=1e-9)
                    self.assertTrue((m >= 0).all())
                    self.assertEqual(m[pr.POOR, pr.POOR], 1.0)
                for stack in model.samples_unit.values():
                    np.testing.assert_allclose(stack.sum(axis=2), 1.0, atol=1e-9)

    def test_training_uses_only_annual_pairs_before_cutoff(self):
        trans = pr.collect_transitions(2015, pr.DEFAULT_CONFIG)
        self.assertLessEqual(int(trans["year"].max()) + 1, 2015)
        self.assertGreaterEqual(int(trans["year"].min()), pr.DEFAULT_CONFIG.train_start_year)
        self.assertTrue((trans["from_rating"] >= 5).all())

    def test_matrix_json(self):
        out = pr.transition_matrix(2025, "overall")
        json.dumps(out, allow_nan=False)
        self.assertEqual(len(out["matrix"]), len(pr.STATE_LABELS))


class TestPredictions(unittest.TestCase):
    def test_probabilities_bounded(self):
        for years in (1, 3, 5, 10):
            for rec in pr.predict_all_bridges(years=years):
                p = rec["risk_probability"]
                if rec["already_poor"]:  # Fair-to-Poor risk does not apply: None by design
                    self.assertIsNone(p)
                    continue
                self.assertIsNotNone(p)
                self.assertGreaterEqual(p, 0.0)
                self.assertLessEqual(p, 1.0)
                lo, hi = rec["risk_interval_90"]
                self.assertTrue(0.0 <= lo <= hi <= 1.0)

    def test_first_passage_non_decreasing_in_horizon(self):
        by_h = {h: {r["bridge_id"]: r["risk_probability"] for r in pr.predict_all_bridges(years=h) if not r["already_poor"]} for h in range(1, 11)}
        for bid in by_h[1]:
            series = [by_h[h][bid] for h in range(1, 11)]
            self.assertTrue(all(b >= a - 1e-12 for a, b in zip(series, series[1:])), bid)
        for rec in pr.predict_all_bridges(years=10):
            if rec["already_poor"]:
                continue
            curve = [c["probability"] for c in rec["risk_curve"]]
            self.assertTrue(all(b >= a - 1e-12 for a, b in zip(curve, curve[1:])))

    def test_poor_bridges_flagged(self):
        recs = pr.predict_all_bridges(years=5)
        poor = [r for r in recs if r["current_condition"] == "Poor"]
        self.assertEqual(len(poor), 39)
        for r in poor:
            self.assertIsNone(r["risk_probability"])  # Fair-to-Poor risk does not apply
            self.assertTrue(r["already_poor"])
            self.assertFalse(r["eligible_for_preventive"])
        fair = [r for r in recs if r["eligible_for_preventive"]]
        self.assertEqual(len(fair), 111)

    def test_contract_fields_and_json(self):
        rec = pr.predict_risk("B160174WUDOTNBI", years=5)
        for key in [
            "bridge_id", "as_of_year", "current_rating", "current_condition", "horizon_years", "risk_probability",
            "historical_rating_change", "risk_factors", "model", "training_observations", "warnings", "source_records",
        ]:
            self.assertIn(key, rec)
        json.dumps(rec, allow_nan=False)
        json.dumps(pr.predict_all_bridges(years=5, as_of_year=2015), allow_nan=False)

    def test_unknown_and_invalid_inputs(self):
        rec = pr.predict_risk("NOT-A-BRIDGE")
        self.assertIn("error", rec)
        self.assertIsNone(rec["risk_probability"])
        with self.assertRaises(ValueError):
            pr.predict_risk("B160174WUDOTNBI", years=0)
        with self.assertRaises(ValueError):
            pr.predict_all_bridges(years=31)

    def test_bridge_without_record_at_as_of_year(self):
        # W37015C4RDOTNBI first appears in 2025 (built 2024).
        rec = pr.predict_risk("W37015C4RDOTNBI", years=5, as_of_year=2015)
        self.assertIsNone(rec["risk_probability"])
        self.assertTrue(rec["warnings"])


class TestCalibration(unittest.TestCase):
    def test_windows_end_by_as_of_year(self):
        for year in (2015, 2025):
            cal = pr.calibration(year)
            self.assertIsNotNone(cal["hazard_scale"])
            self.assertGreater(cal["hazard_scale"], 0)
            for w in cal["windows"]:
                self.assertLessEqual(w["end_year"], year)
                self.assertGreaterEqual(w["cutoff_year"], pr.CALIBRATION_MIN_CUTOFF)

    def test_calibration_keeps_ranking(self):
        recs = [r for r in pr.predict_all_bridges(years=5) if r["eligible_for_preventive"]]
        raw_order = sorted(recs, key=lambda r: (-r["risk_probability_raw"], r["bridge_id"]))
        cal_order = sorted(recs, key=lambda r: (-r["risk_probability"], r["bridge_id"]))
        self.assertEqual([r["bridge_id"] for r in raw_order], [r["bridge_id"] for r in cal_order])
        lam = recs[0]["calibration"]["hazard_scale"]
        for r in recs:
            self.assertAlmostEqual(r["risk_probability"], 1 - (1 - r["risk_probability_raw"]) ** lam, places=12)


class TestNoLeakage(unittest.TestCase):
    """Rewriting every post-2015 record must not change predictions made as of 2015."""

    def test_future_records_do_not_change_past_predictions(self):
        baseline = {r["bridge_id"]: r for r in pr.predict_all_bridges(years=10, as_of_year=2015)}
        original = dl.load_history()
        tampered = original.copy()
        future = tampered["year"] > 2015
        for col in ["deck", "superstructure", "substructure", "overall_rating"]:
            tampered.loc[future, col] = 0
        tampered.loc[future, "condition"] = "Poor"
        tampered.loc[future, "rated"] = True
        pr.clear_caches()
        try:
            with mock.patch.object(dl, "load_history", return_value=tampered):
                again = {r["bridge_id"]: r for r in pr.predict_all_bridges(years=10, as_of_year=2015)}
        finally:
            pr.clear_caches()
        self.assertEqual(set(baseline), set(again))
        for bid, rec in baseline.items():
            self.assertEqual(rec["risk_probability"], again[bid]["risk_probability"], bid)
            self.assertEqual(rec["current_rating"], again[bid]["current_rating"], bid)


if __name__ == "__main__":
    unittest.main()
