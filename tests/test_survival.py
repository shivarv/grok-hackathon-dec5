"""Tests for survival.py (run: python -m unittest discover -s tests -v)."""

import json
import math
import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import backtest as bt  # noqa: E402
import data_loader as dl  # noqa: E402
import prediction as pr  # noqa: E402
import survival as sv  # noqa: E402

try:
    from scipy import stats
except ImportError:  # pragma: no cover
    stats = None

# Freireich et al. (1963) leukaemia remission times in weeks, as tabulated by Gehan (1965).
MP_EVENTS = [6, 6, 6, 7, 10, 13, 16, 22, 23]
MP_CENSORED = [6, 9, 10, 11, 17, 19, 20, 25, 32, 32, 34, 35]
PLACEBO = [1, 1, 2, 2, 3, 4, 4, 5, 5, 8, 8, 8, 8, 11, 11, 12, 12, 15, 17, 22, 23]
Z = 1.959963984540054


def _six_mp():
    return MP_EVENTS + MP_CENSORED, [True] * len(MP_EVENTS) + [False] * len(MP_CENSORED)


def _clear_all():
    for clear in (pr.clear_caches, bt.clear_caches, sv.clear_caches):
        clear()


class TestEstimators(unittest.TestCase):
    def test_kaplan_meier_textbook_example(self):
        d, e = _six_mp()
        rows = {r["years"]: r for r in sv.kaplan_meier(d, e)}
        self.assertEqual(sorted(rows), list(range(1, 36)))
        s, greenwood = 1.0, 0.0
        # (week, at risk, events) at each event time of the 6-MP group.
        for week, at_risk, events in [(6, 21, 3), (7, 17, 1), (10, 15, 1), (13, 12, 1), (16, 11, 1), (22, 7, 1), (23, 6, 1)]:
            s *= (at_risk - events) / at_risk
            greenwood += events / (at_risk * (at_risk - events))
            se = math.sqrt(greenwood) / abs(math.log(s))
            row = rows[week]
            self.assertEqual((row["at_risk"], row["events"]), (at_risk, events))
            self.assertAlmostEqual(row["survival"], s, places=12)
            self.assertAlmostEqual(row["survival_ci_95"][0], s ** math.exp(Z * se), places=12)
            self.assertAlmostEqual(row["survival_ci_95"][1], s ** math.exp(-Z * se), places=12)
            self.assertAlmostEqual(row["cumulative_incidence"], 1 - s, places=12)
        self.assertAlmostEqual(rows[23]["survival"], 0.4482, places=4)  # published value
        self.assertEqual(rows[5]["survival"], 1.0)
        self.assertIsNone(rows[5]["survival_ci_95"])  # no interval before the first event
        self.assertIsNone(rows[5]["cumulative_incidence_ci_95"])
        self.assertEqual(rows[6]["censored"], 1)

    @unittest.skipIf(stats is None or not hasattr(stats, "ecdf"), "SciPy >= 1.11 not installed")
    def test_kaplan_meier_matches_scipy(self):
        d, e = _six_mp()
        rows = sv.kaplan_meier(d, e)
        ref = stats.ecdf(stats.CensoredData(uncensored=MP_EVENTS, right=MP_CENSORED))
        ci = ref.sf.confidence_interval(0.95, method="log-log")
        t = np.array([r["years"] for r in rows], dtype=float)
        np.testing.assert_allclose([r["survival"] for r in rows], ref.sf.evaluate(t), atol=1e-12)
        # From the first to the last event; before the first event neither gives an interval.
        seen = [r for r in rows if 6 <= r["years"] <= 23]
        ts = np.array([r["years"] for r in seen], dtype=float)
        np.testing.assert_allclose([r["survival_ci_95"][0] for r in seen], ci.low.evaluate(ts), atol=1e-10)
        np.testing.assert_allclose([r["survival_ci_95"][1] for r in seen], ci.high.evaluate(ts), atol=1e-10)
        self.assertTrue(all(r["survival_ci_95"] is None for r in rows if r["years"] < 6))

    def test_logrank_textbook_example(self):
        d, e = _six_mp()
        out = sv.logrank_test(d + PLACEBO, e + [True] * len(PLACEBO), ["6-MP"] * len(d) + ["placebo"] * len(PLACEBO))
        self.assertAlmostEqual(out["chi_square"], 16.79, places=2)  # published value
        self.assertEqual(out["observed"], {"6-MP": 9, "placebo": 21})
        self.assertAlmostEqual(sum(out["expected"].values()), 30.0, places=10)
        if stats is not None and hasattr(stats, "logrank"):
            ref = stats.logrank(stats.CensoredData(uncensored=MP_EVENTS, right=MP_CENSORED), stats.CensoredData(uncensored=PLACEBO))
            self.assertAlmostEqual(out["chi_square"], ref.statistic**2, places=10)
            self.assertAlmostEqual(out["p_value"], ref.pvalue, places=12)

    def test_logrank_without_variance_is_undefined(self):
        # Every bridge at risk has its event in the same year: no information to compare the groups.
        out = sv.logrank_test([1, 1, 1, 1], [True] * 4, ["a", "a", "b", "b"])
        self.assertIsNone(out["chi_square"])
        self.assertIsNone(out["p_value"])

    @unittest.skipIf(stats is None, "SciPy not installed")
    def test_byar_interval_close_to_exact_poisson(self):
        for observed, expected in ((5, 4.0), (21, 22.6), (60, 50.0)):
            lo, hi = sv._byar_interval(observed, expected)
            self.assertAlmostEqual(lo / (stats.chi2.ppf(0.025, 2 * observed) / 2 / expected), 1.0, delta=0.01)
            self.assertAlmostEqual(hi / (stats.chi2.ppf(0.975, 2 * observed + 2) / 2 / expected), 1.0, delta=0.01)

    def test_hazards_from_cumulative(self):
        h = sv.hazards_from_cumulative([[0.1, 0.19, 0.271], [0.0, 0.5, 0.75]])
        np.testing.assert_allclose(h, [[0.1, 0.1, 0.1], [0.0, 0.5, 0.5]], atol=1e-12)

    def test_observed_vs_expected_detects_miscalibration(self):
        rng = np.random.default_rng(11)
        n, years = 20_000, 10
        hazard = rng.uniform(0.01, 0.15, n)
        k = np.arange(1, years + 1)[None, :]
        hit = rng.random((n, years)) < hazard[:, None]
        first = np.where(hit.any(axis=1), hit.argmax(axis=1) + 1, years + 1)
        censor = rng.integers(1, years + 1, n)
        events = first <= censor
        durations = np.where(events, first, censor)
        right = sv.observed_vs_expected(1 - (1 - hazard[:, None]) ** k, durations, events)
        self.assertAlmostEqual(right["observed_to_expected"], 1.0, delta=0.03)
        self.assertLess(abs(right["z"]), 3.0)
        self.assertEqual(sum(r["observed"] for r in right["by_year"]), right["observed_events"])
        self.assertAlmostEqual(sum(r["expected"] for r in right["by_year"]), right["expected_events"], places=6)
        lo, hi = right["observed_to_expected_ci_95"]
        self.assertTrue(lo < right["observed_to_expected"] < hi)
        doubled = sv.observed_vs_expected(1 - (1 - 2 * hazard[:, None]) ** k, durations, events)
        self.assertLess(doubled["observed_to_expected"], 0.6)
        self.assertLess(doubled["p_value"], 1e-6)


class TestTimeToPoor(unittest.TestCase):
    def test_durations_match_history(self):
        """Event and duration re-derived from the raw history for every bridge."""
        for origin in (2010, 2015):
            rows = sv.time_to_poor(origin)
            self.assertGreater(len(rows), 50)
            for r in rows:
                hist = dl.history_for(r["bridge_id"])
                now = hist[(hist["year"] == origin) & hist["rated"]]
                self.assertEqual(now["condition"].iloc[0], "Fair")
                self.assertEqual(int(now["overall_rating"].iloc[0]), r["rating_at_origin"])
                follow = hist[(hist["year"] > origin) & (hist["year"] <= dl.CURRENT_NBI_YEAR) & hist["rated"]]
                stop, event, prev = origin, False, origin
                for year, rating in zip(follow["year"].astype(int), follow["overall_rating"].astype(int)):
                    if year - prev > bt.DEFAULT_MAX_GAP:
                        break
                    stop, prev = year, year
                    if rating <= dl.POOR_MAX_RATING:
                        event = True
                        break
                self.assertEqual(r["event"], event, r["bridge_id"])
                self.assertEqual(r["duration_years"], stop - origin, r["bridge_id"])
                self.assertEqual(r["first_poor_year"], stop if event else None, r["bridge_id"])

    def test_cohort_and_events_agree_with_backtest(self):
        for origin, end in ((2010, 2015), (2015, 2025)):
            rows = {r["bridge_id"]: r for r in sv.time_to_poor(origin, end)}
            cohort = bt.build_cohort(origin, end)
            self.assertEqual(set(rows), {b for b, _ in cohort["evaluated"] + cohort["excluded"]})
            for bid, out in cohort["evaluated"]:
                if out["label"] == 1:
                    self.assertTrue(rows[bid]["event"] or rows[bid]["poor_record_after_gap"], bid)
                    if rows[bid]["event"]:
                        self.assertEqual(rows[bid]["first_poor_year"], out["first_poor_year"], bid)
                else:
                    self.assertFalse(rows[bid]["event"], bid)

    def test_kaplan_meier_equals_backtest_rate_without_censoring(self):
        res = sv.survival_analysis(2005, 2015)
        g = res["groups"]["all"]
        self.assertEqual(g["censored_before_end"], 0)
        cohort = bt.build_cohort(2005, 2015)
        labels = [out["label"] for _, out in cohort["evaluated"]]
        self.assertEqual((g["bridges"], g["events"]), (len(labels), sum(labels)))
        self.assertAlmostEqual(g["curve"][-1]["cumulative_incidence"], sum(labels) / len(labels), places=12)


class TestSurvivalAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = sv.survival_analysis(2015, 2025)

    def test_structure_bounds_and_json(self):
        json.dumps(self.res, allow_nan=False)
        self.assertEqual(self.res["max_follow_up_years"], 10)
        self.assertEqual(self.res["plan_horizons"], [1, 3, 5, 10])
        groups = self.res["groups"]
        self.assertEqual(groups["rating_5"]["bridges"] + groups["rating_6"]["bridges"], groups["all"]["bridges"])
        for g in groups.values():
            self.assertEqual([r["years"] for r in g["curve"]], list(range(1, 11)))
            prev_s, prev_model = 1.0, {m: 0.0 for m in sv.MODELS}
            for r in g["curve"]:
                if r["survival_ci_95"] is None:
                    self.assertEqual(r["survival"], 1.0)  # only before the first event
                    self.assertIsNone(r["cumulative_incidence_ci_95"])
                else:
                    lo, hi = r["survival_ci_95"]
                    self.assertTrue(0.0 <= lo <= r["survival"] <= hi <= 1.0)
                    self.assertAlmostEqual(r["cumulative_incidence_ci_95"][0], 1.0 - hi, places=12)
                self.assertLessEqual(r["survival"], prev_s)
                prev_s = r["survival"]
                for m, v in r["predicted_cumulative_risk"].items():
                    self.assertTrue(prev_model[m] - 1e-12 <= v <= 1.0)
                    prev_model[m] = v
            for chk in g["model_check"].values():
                self.assertEqual(chk["observed_events"], g["events"])
                self.assertEqual(chk["by_year"][-1]["observed_cumulative"], g["events"])
                self.assertEqual(chk["by_year"][0]["at_risk"], g["bridges"])
        self.assertIsNotNone(self.res["logrank_rating_5_vs_6"]["p_value"])

    def test_model_curve_is_the_served_prediction(self):
        for row in self.res["bridges"][:5]:
            served = pr.predict_risk(row["bridge_id"], years=10, as_of_year=2015)
            self.assertAlmostEqual(row["predicted_risk_by_end"], served["risk_probability"], places=12)

    def test_summary_is_small(self):
        out = sv.survival_summary(2015)
        self.assertLess(len(json.dumps(out, allow_nan=False)), 6000)
        self.assertEqual([r["years"] for r in out["share_entered_poor"]], [1, 3, 5, 10])
        self.assertEqual(set(out["model_check"]), set(sv.MODELS))

    def test_invalid_years(self):
        for origin, end in ((2015, 2015), (1990, 2025), (2015, 2030)):
            with self.assertRaises(ValueError):
                sv.survival_analysis(origin, end)


class TestNoLeakage(unittest.TestCase):
    def test_future_records_do_not_change_model_predictions(self):
        before = sv.survival_analysis(2015, 2025)
        tampered = dl.load_history().copy()
        future = tampered["year"] > 2015
        for col in ["deck", "superstructure", "substructure", "overall_rating"]:
            tampered.loc[future, col] = 0
        tampered.loc[future, "condition"] = "Poor"
        tampered.loc[future, "rated"] = True
        _clear_all()
        try:
            with mock.patch.object(dl, "load_history", return_value=tampered):
                after = sv.survival_analysis(2015, 2025)
        finally:
            _clear_all()
        old = {b["bridge_id"]: b["predicted_risk_by_end"] for b in before["bridges"] if b["predicted_risk_by_end"] is not None}
        new = {b["bridge_id"]: b["predicted_risk_by_end"] for b in after["bridges"] if b["predicted_risk_by_end"] is not None}
        shared = set(old) & set(new)
        self.assertGreaterEqual(len(shared), 100)
        for bid in shared:
            self.assertEqual(old[bid], new[bid], bid)
        self.assertEqual(before["models"], after["models"])
        # The tampering itself took effect: every followed bridge now enters Poor in its first follow-up year.
        self.assertEqual(after["groups"]["all"]["events"], after["groups"]["all"]["bridges"])


if __name__ == "__main__":
    unittest.main()
