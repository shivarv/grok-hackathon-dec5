"""Tests for data_loader.py (run: python -m unittest discover -s tests -v, or pytest)."""

import json
import os
import sys
import unittest
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import data_loader as dl  # noqa: E402


class TestParsing(unittest.TestCase):
    def test_not_applicable_is_never_zero(self):
        self.assertIsNone(dl.parse_rating("N"))
        self.assertIsNone(dl.parse_rating(""))
        self.assertIsNone(dl.parse_rating(None))
        self.assertIsNone(dl.parse_rating("12"))
        self.assertEqual(dl.parse_rating("0"), 0)
        self.assertEqual(dl.parse_rating(" 7 "), 7)

    def test_condition_classes(self):
        self.assertEqual(dl.condition_from_rating(7), "Good")
        self.assertEqual(dl.condition_from_rating(6), "Fair")
        self.assertEqual(dl.condition_from_rating(5), "Fair")
        self.assertEqual(dl.condition_from_rating(4), "Poor")
        self.assertEqual(dl.condition_from_rating(0), "Poor")
        self.assertIsNone(dl.condition_from_rating(None))

    def test_nbi_coordinates(self):
        # Coding-guide format DDMMSSss / DDDMMSSss.
        self.assertAlmostEqual(dl.nbi_latitude_to_decimal("42232420"), 42 + 23 / 60 + 24.20 / 3600, places=5)
        self.assertAlmostEqual(dl.nbi_longitude_to_decimal("071023027"), -(71 + 2 / 60 + 30.27 / 3600), places=5)
        self.assertIsNone(dl.nbi_latitude_to_decimal("0"))

    def test_inspection_date_restores_leading_zero(self):
        self.assertEqual(dl.parse_inspection_date("622", 2025), "2022-06")
        self.assertEqual(dl.parse_inspection_date("191", 1997), "1991-01")
        self.assertEqual(dl.parse_inspection_date("1123", 2025), "2023-11")
        self.assertIsNone(dl.parse_inspection_date("", 2025))


class TestInventory(unittest.TestCase):
    def test_ids_are_strings_with_original_format(self):
        bridges = dl.get_bridges()
        self.assertEqual(len(bridges), 200)
        ids = [b["bridge_id"] for b in bridges]
        self.assertEqual(len(set(ids)), 200)
        for bid in ids:
            self.assertIsInstance(bid, str)
            self.assertEqual(len(bid), 15)
            self.assertEqual(bid, bid.strip())

    def test_historical_ids_keep_leading_zeros(self):
        raw = dl.load_history_raw()
        self.assertTrue(raw["STRUCTURE_NUMBER_008"].str.startswith("0").any())
        self.assertIn("001111002101", set(raw["STRUCTURE_NUMBER_008"]))

    def test_condition_counts_and_rule_match_supplied(self):
        summary = dl.data_summary()
        self.assertEqual(summary["condition_counts"], {"Fair": 111, "Good": 50, "Poor": 39})
        self.assertEqual(summary["computed_condition_matches_supplied"], 200)
        self.assertEqual(
            summary["history_lowest_rating_matches_rule"], summary["history_rows_with_supplied_lowest_rating"]
        )

    def test_channel_is_not_part_of_overall_condition(self):
        inv = dl.load_inventory()
        # Bridges whose channel (Item 61) is below every other component: the
        # supplied LOWEST_RATING ignores the channel, and so must we.
        rows = inv[inv["channel"].notna() & (inv["channel"] < inv["overall_rating"])]
        self.assertGreater(len(rows), 0)
        self.assertTrue((rows["overall_rating"].astype(int) == rows["supplied_lowest_rating"]).all())

    def test_bridge_record_fields_and_units(self):
        rec = dl.get_bridge("B160174WYDOTNBI")
        for key in ["bridge_id", "town", "current_rating", "condition", "year_built", "age", "adt", "deck_area", "detour_km", "latitude", "longitude"]:
            self.assertIn(key, rec)
        self.assertEqual(rec["age"], dl.CURRENT_NBI_YEAR - rec["year_built"])
        self.assertAlmostEqual(rec["deck_area_sq_ft"], rec["deck_area_m2"] * dl.SQ_FT_PER_SQ_M, delta=0.1)
        for b in dl.get_bridges():
            self.assertTrue(41.0 < b["latitude"] < 43.0)
            self.assertTrue(-73.6 < b["longitude"] < -69.8)

    def test_json_serializable(self):
        json.dumps(dl.get_bridges(), allow_nan=False)
        json.dumps(dl.data_summary(), allow_nan=False)

    def test_resolve_report_style_ids(self):
        self.assertEqual(dl.resolve_bridge_id("A-13-025")[0], "A130250FJMUNNBI")
        self.assertEqual(dl.resolve_bridge_id("A-13-025 0FJ")[0], "A130250FJMUNNBI")
        self.assertEqual(dl.resolve_bridge_id("a130250fjmunnbi")[0], "A130250FJMUNNBI")
        self.assertIsNone(dl.resolve_bridge_id("NOT-A-BRIDGE")[0])


class TestHistory(unittest.TestCase):
    def test_every_bridge_has_history_joined_on_current_number(self):
        hist = dl.load_history()
        self.assertEqual(set(hist["bridge_id"]), set(dl.known_bridge_ids()))
        self.assertFalse(hist.duplicated(["bridge_id", "year"]).any())

    def test_missing_ratings_are_unrated_not_zero(self):
        hist = dl.load_history()
        unrated = hist[~hist["rated"]]
        self.assertEqual(len(unrated), 70)
        self.assertTrue(unrated["overall_rating"].isna().all())
        self.assertTrue(unrated["condition"].isna().all())

    def test_history_sorted_and_as_of_filter(self):
        rows = dl.get_bridge_history("B160174WYDOTNBI")
        years = [r["year"] for r in rows]
        self.assertEqual(years, sorted(years))
        upto = dl.get_bridge_history("B160174WYDOTNBI", as_of_year=2015)
        self.assertTrue(all(r["year"] <= 2015 for r in upto))
        # Earlier rows are identical whether or not later years are included.
        self.assertEqual(upto, rows[: len(upto)])
        json.dumps(rows, allow_nan=False)

    def test_unknown_bridge_history_is_empty(self):
        self.assertEqual(dl.get_bridge_history("NOPE"), [])


class TestFeatureTable(unittest.TestCase):
    def test_features_use_only_past_records(self):
        full = dl.feature_table(2010)
        hist = dl.load_history()
        with mock.patch.object(dl, "load_history", return_value=hist[hist["year"] <= 2010]):
            truncated = dl.feature_table(2010)
        pd.testing.assert_frame_equal(full, truncated)

    def test_features_match_history(self):
        feats = dl.feature_table(2015)
        self.assertEqual(int((feats["condition"] == "Fair").sum()), 105)
        lookback = dl.FEATURE_LOOKBACK_YEARS
        for bid, row in feats.iloc[::7].iterrows():
            hist = dl.history_for(bid, 2015)
            rated = hist[hist["rated"]]
            last = rated.iloc[-1]
            lowest = int(last["overall_rating"])
            self.assertEqual(int(last["year"]), 2015)
            self.assertEqual(row["lowest_rating"], lowest)
            comps = [last[c] for c in dl.COMPONENT_COLUMNS if not pd.isna(last[c])]
            self.assertEqual(row["components_at_lowest"], sum(int(c) == lowest for c in comps))
            earlier = rated[rated["year"] <= 2015 - lookback]
            if len(earlier):
                self.assertEqual(row["lowest_rating_change"], lowest - int(earlier.iloc[-1]["overall_rating"]))
            else:
                self.assertTrue(np.isnan(row["lowest_rating_change"]))
            steps = rated.loc[rated["year"] > 2015 - lookback, "rating_change"].dropna().astype(int)
            self.assertEqual(row["rating_drops_recent"], int((steps < 0).sum()))
            self.assertEqual(row["rating_improvements_recent"], int((steps > 0).sum()))
            self.assertEqual(row["age"], float(last["age"]))
            self.assertEqual(bool(row["steel"]), last["structure_kind_code"] in ("3", "4"))

    def test_empty_year(self):
        self.assertTrue(dl.feature_table(1980).empty)


if __name__ == "__main__":
    unittest.main()
