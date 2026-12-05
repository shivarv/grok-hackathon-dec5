"""Tests for backtest.py (run: python -m unittest discover -s tests -v, or pytest)."""

import json
import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import backtest as bt  # noqa: E402
import data_loader as dl  # noqa: E402

try:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, roc_auc_score
except ImportError:  # pragma: no cover
    average_precision_score = roc_auc_score = LogisticRegression = None


class TestMetrics(unittest.TestCase):
    @unittest.skipIf(average_precision_score is None, "scikit-learn not installed")
    def test_metrics_match_sklearn_with_ties(self):
        rng = np.random.default_rng(0)
        for _ in range(25):
            y = rng.integers(0, 2, 60).tolist()
            if sum(y) in (0, len(y)):
                continue
            s = rng.integers(0, 6, 60).astype(float).tolist()  # many ties
            self.assertAlmostEqual(bt.average_precision(y, s), average_precision_score(y, s), places=10)
            self.assertAlmostEqual(bt.roc_auc(y, s), roc_auc_score(y, s), places=10)

    def test_precision_recall_at_k(self):
        labels = {"a": 1, "b": 0, "c": 1, "d": 0}
        out = bt.precision_recall_at_k(["a", "b", "c", "d"], labels, 2)
        self.assertEqual(out["hits_at_k"], 1)
        self.assertEqual(out["precision_at_k"], 0.5)
        self.assertEqual(out["recall_at_k"], 0.5)

    def test_tie_adjusted_hits(self):
        scores = {"a": 2.0, "b": 1.0, "c": 1.0, "d": 1.0, "e": 0.0}
        labels = {"a": 0, "b": 1, "c": 0, "d": 0, "e": 1}
        # Top 2 = a plus one of {b, c, d}: expected hits 1/3.
        self.assertAlmostEqual(bt.tie_adjusted_hits_at_k(scores, labels, 2), 1 / 3)

    def test_brier(self):
        self.assertAlmostEqual(bt.brier_score([1, 0], [1.0, 0.0]), 0.0)
        self.assertAlmostEqual(bt.brier_score([1, 0], [0.5, 0.5]), 0.25)


class TestBacktest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = bt.run_backtest(2015, 2025, 20)

    def test_contract_keys_and_json(self):
        for key in [
            "cutoff_year", "end_year", "evaluated_bridges", "excluded_bridges", "actual_deterioration_events",
            "top_k", "model_metrics", "baselines", "bridge_results", "warnings",
        ]:
            self.assertIn(key, self.res)
        for key in ["precision_at_k", "recall_at_k", "average_precision", "roc_auc"]:
            self.assertIn(key, self.res["model_metrics"])
        for name in ["oldest_first", "worst_rating_first", "logistic_regression"]:
            self.assertIn("precision_at_k", self.res["baselines"][name])
            self.assertIn("recall_at_k", self.res["baselines"][name])
        self.assertIn("brier_score", self.res["baselines"]["logistic_regression"])
        self.assertTrue(self.res["logistic_regression"]["available"])
        json.dumps(self.res, allow_nan=False)

    def test_cohort_accounting(self):
        c = self.res["cohort_counts"]
        self.assertEqual(c["evaluated"] + c["excluded_insufficient_followup"], c["fair_in_cutoff_year"])
        self.assertEqual(self.res["evaluated_bridges"], len(self.res["bridge_results"]))
        self.assertEqual(self.res["excluded_bridges"], len(self.res["excluded"]))

    def test_metrics_recomputed_from_actual_outcomes(self):
        rows = self.res["bridge_results"]
        k = self.res["top_k"]
        events = sum(r["actual_outcome"] for r in rows)
        self.assertEqual(events, self.res["actual_deterioration_events"])
        hits = sum(r["actual_outcome"] for r in rows if r["selected_by_model"])
        self.assertEqual(hits, self.res["model_metrics"]["hits_at_k"])
        self.assertAlmostEqual(self.res["model_metrics"]["precision_at_k"], hits / k)
        self.assertAlmostEqual(self.res["model_metrics"]["recall_at_k"], hits / events)
        y = [r["actual_outcome"] for r in rows]
        p = [r["predicted_probability"] for r in rows]
        self.assertAlmostEqual(self.res["model_metrics"]["brier_score"], float(np.mean((np.array(p) - np.array(y)) ** 2)))

    def test_outcomes_match_history(self):
        for r in self.res["bridge_results"]:
            self.assertIn(r["rating_at_cutoff"], (5, 6))
            hist = dl.history_for(r["bridge_id"])
            follow = hist[(hist["year"] > 2015) & (hist["year"] <= 2025) & hist["rated"]]
            went_poor = bool((follow["overall_rating"] <= 4).any())
            self.assertEqual(bool(r["actual_outcome"]), went_poor, r["bridge_id"])
            if went_poor:
                self.assertTrue(2015 < r["first_poor_year"] <= 2025)
            before = [s for s in r["historical_condition_series"] if s["phase"] == "before_cutoff"]
            self.assertTrue(all(s["year"] <= 2015 for s in before))

    def test_follow_up_rule_matches_history(self):
        """Labels re-derived from the raw history: 1 = Poor in (cutoff, end]; 0 needs follow-up; else excluded."""
        min_last = lambda end: end - (bt.DEFAULT_MAX_GAP - 1)  # noqa: E731
        for cutoff, end in ((2010, 2015), (2015, 2025)):
            cohort = bt.build_cohort(cutoff, end)
            for bid, out in cohort["evaluated"] + cohort["excluded"]:
                hist = dl.history_for(bid)
                follow = hist[(hist["year"] > cutoff) & (hist["year"] <= end) & hist["rated"]]
                years = [cutoff] + follow["year"].astype(int).tolist()
                poor = bool((follow["overall_rating"] <= dl.POOR_MAX_RATING).any())
                sufficient = len(follow) > 0 and years[-1] >= min_last(end) and np.diff(years).max() <= bt.DEFAULT_MAX_GAP
                expected = 1 if poor else (0 if sufficient else None)
                self.assertEqual(out["label"], expected, (cutoff, end, bid))
        self.assertIn(f"{min_last(2025)} or later", self.res["rules"]["negative"])

    def test_probabilities_bounded(self):
        for r in self.res["bridge_results"]:
            self.assertTrue(0.0 <= r["predicted_probability"] <= 1.0)
            self.assertTrue(0.0 <= r["logistic_regression_probability"] <= 1.0)

    def test_windows(self):
        w = bt.run_backtest_windows(((2010, 2015),), top_k=10)
        self.assertEqual(len(w["windows"]), 1)
        self.assertIsNotNone(w["windows"][0]["logistic_regression_average_precision"])
        json.dumps(w, allow_nan=False)


class TestLogisticComparison(unittest.TestCase):
    @unittest.skipIf(LogisticRegression is None, "scikit-learn not installed")
    def test_fit_matches_sklearn(self):
        rng = np.random.default_rng(7)
        X = rng.normal(size=(500, 6))
        logits = X @ np.array([1.2, -0.7, 0.0, 0.5, 0.3, -1.0]) - 1.5
        y = (rng.random(500) < 1 / (1 + np.exp(-logits))).astype(float)
        for l2 in (0.1, 1.0, 10.0):
            coef, intercept, _ = bt.fit_l2_logistic(X, y, l2=l2)
            ref = LogisticRegression(C=1 / l2, tol=1e-12, max_iter=10_000).fit(X, y)
            np.testing.assert_allclose(coef, ref.coef_[0], atol=1e-6)
            self.assertAlmostEqual(intercept, float(ref.intercept_[0]), places=6)

    def test_trained_only_on_windows_complete_by_cutoff(self):
        for cutoff, end in ((2010, 2015), (2015, 2025), (2020, 2025)):
            horizon = end - cutoff
            info = bt._logistic_model(cutoff, horizon)
            self.assertTrue(info["available"], info.get("reason"))
            self.assertLessEqual(max(info["training_origins"]) + horizon, cutoff)
            self.assertGreaterEqual(min(info["training_origins"]), bt.LOGISTIC_FIRST_ORIGIN)
            self.assertEqual(list(info["coefficients_standardized"]), list(bt.LOGISTIC_FEATURES))
        self.assertFalse(bt._logistic_model(2008, 10)["available"])  # no 10-year window ends by 2008

    def test_future_records_do_not_change_logistic_predictions(self):
        feats = dl.feature_table(2015)
        ids = sorted(feats.index[feats["condition"] == "Fair"])
        before = bt.logistic_predictions(ids, 2015, 10)
        tampered = dl.load_history().copy()
        future = tampered["year"] > 2015
        for col in ["deck", "superstructure", "substructure", "overall_rating"]:
            tampered.loc[future, col] = 0
        tampered.loc[future, "condition"] = "Poor"
        tampered.loc[future, "rated"] = True
        bt.clear_caches()
        try:
            with mock.patch.object(dl, "load_history", return_value=tampered):
                after = bt.logistic_predictions(ids, 2015, 10)
        finally:
            bt.clear_caches()
        self.assertEqual(before, after)
        self.assertTrue(all(0.0 < p < 1.0 for p in before.values()))


if __name__ == "__main__":
    unittest.main()
