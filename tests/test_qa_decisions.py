"""Kiểm tra quyết định QA và việc áp dụng thực tế trước khi tính KPI."""

from pathlib import Path
import math
import tempfile
import unittest

import pandas as pd

from src import kpi, qa


class QADecisionTests(unittest.TestCase):
    def test_id_mask_counts_blank_and_duplicate_rows_once(self):
        ids = pd.Series(["9007199254740993", "9007199254740994", "", None, None, "  "])
        result = qa.check_id_uniqueness(ids, "2026-06-23", "listings.csv.gz")
        self.assertEqual(result.n_violations, 4)
        self.assertEqual(result.decision, qa.EXCLUDE_FROM_KPI)
        kept = qa.filter_for_kpi(pd.DataFrame({"id": ids}), [result])
        self.assertEqual(kept["id"].tolist(), ids.iloc[:2].tolist())

    def test_price_filter_uses_original_percentile_and_preserves_input(self):
        frame = pd.DataFrame({"price": ["€100"] * 100 + ["100000", "bad", "inf", "-1"]})
        before = frame.copy(deep=True)
        result = qa.check_price_range(frame["price"], "2026-06-23", "listings.csv.gz", factor=1)
        marked = qa.mark_for_kpi(frame, [result], price_factor=1)
        self.assertEqual(result.n_violations, 4)
        self.assertEqual(marked["decision"].eq(qa.EXCLUDE_FROM_KPI).sum(), 4)
        pd.testing.assert_frame_equal(frame, before)
        self.assertEqual(len(qa.filter_for_kpi(frame, [result], price_factor=1)), 100)
        keep_result = qa.resolve_decision(result, {"price_range": qa.KEEP})
        pd.testing.assert_frame_equal(qa.filter_for_kpi(frame, [keep_result]), frame)

    def test_duplicate_review_count_is_union_of_different_violations(self):
        frame = pd.DataFrame({
            "id": ["10", "10", "11", "12", "13"],
            "listing_id": ["1"] * 5,
            "reviewer_id": ["20"] * 5,
            "date": ["2026-06-01"] * 5,
            "comments": ["A", "B", "C", "C", "C"],
        })
        result = qa.check_duplicate_reviews(frame, "2026-06-23", "reviews.csv.gz")
        self.assertEqual(result.n_violations, 3)
        self.assertEqual(qa.filter_for_kpi(frame, [result])["id"].tolist(), ["10", "11"])

    def test_calendar_keeps_first_pair_including_duplicates_across_chunks(self):
        frame = pd.DataFrame({
            "listing_id": ["1", "2", "1"],
            "date": ["2026-06-23"] * 3,
            "available": ["f", "t", "t"],
        })
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "calendar.csv.gz"
            frame.to_csv(path, index=False)
            result = qa.check_calendar_unique_listing_date(path, "2026-06-23", path.name, chunk_size=2)
        self.assertEqual(result.n_violations, 1)
        self.assertEqual(qa.filter_for_kpi(frame, [result])["available"].tolist(), ["f", "t"])

    def test_row_count_warning_keeps_data_unless_policy_excludes_table(self):
        result = qa.check_row_count(1, "2026-06-23", "listings.csv.gz", prev_n_rows=10)
        self.assertFalse(result.passed)
        self.assertEqual(result.decision, qa.KEEP)
        frame = pd.DataFrame({"id": ["1"]})
        pd.testing.assert_frame_equal(qa.filter_for_kpi(frame, [result]), frame)
        excluded = qa.resolve_decision(result, {"row_count": qa.EXCLUDE_FROM_KPI})
        self.assertTrue(qa.filter_for_kpi(frame, [excluded]).empty)

    def test_excluded_unreadable_table_does_not_get_read_again(self):
        result = qa.QAResult("file_readable", "listings.csv.gz", "2026-06-23", False, 1)
        frame = qa.load_for_kpi(Path("/missing/listings.csv.gz"), [result], ["id", "price"])
        self.assertTrue(frame.empty)
        self.assertEqual(frame.columns.tolist(), ["id", "price"])

    def test_unknown_decision_and_old_report_are_rejected(self):
        with self.assertRaises(ValueError):
            qa.QAResult("price_range", "listings.csv.gz", "2026-06-23", False, 1, decision="delete")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "qa.csv"
            pd.DataFrame({"city": ["lisbon"]}).to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "chạy lại"):
                qa.load_kpi_decisions(path, "lisbon", "2026-06-23", "listings.csv.gz")


class QAKPIIntegrationTests(unittest.TestCase):
    def test_excluded_snapshot_does_not_become_a_false_listing_decline(self):
        growth = kpi.kpi_listing_growth({
            "2025-09-21": pd.DataFrame({"id": ["1", "2"]}),
            "2025-12-25": pd.DataFrame(columns=["id"]),
            "2026-03-26": pd.DataFrame({"id": ["1", "2", "3"]}),
            "2026-06-23": pd.DataFrame({"id": ["1", "2", "3", "4"]}),
        })
        self.assertTrue(math.isnan(growth["2025-12-25"]))
        self.assertTrue(math.isnan(growth["2026-03-26"]))
        self.assertAlmostEqual(growth["2026-06-23"], 1 / 3)

    def test_qa_report_decisions_control_kpi_and_leave_raw_files_intact(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            snapshot = "2026-06-23"
            raw = root / "raw" / "lisbon" / snapshot
            raw.mkdir(parents=True)
            listings = pd.DataFrame({
                "id": ["1", "1", "2", "3", "4"], "price": [100, 100, -2, 200, 100000],
                "room_type": ["Private room", "Private room", "Entire home/apt", "Private room", "Private room"],
                "minimum_nights": [1] * 5, "neighbourhood_cleansed": ["Area"] * 5,
            })
            listings.to_csv(raw / "listings.csv.gz", index=False)
            dates = pd.date_range(snapshot, periods=90).strftime("%Y-%m-%d")
            calendar = pd.DataFrame({"listing_id": ["1"] * 90, "date": dates, "available": ["f"] * 90})
            calendar.to_csv(raw / "calendar.csv.gz", index=False)
            pd.DataFrame({
                "id": ["10", "10", "11"], "listing_id": ["1"] * 3,
                "reviewer_id": ["20"] * 3, "date": ["2026-06-01"] * 3,
                "comments": ["A", "B", "C"],
            }).to_csv(raw / "reviews.csv.gz", index=False)
            originals = {path: path.read_bytes() for path in raw.iterdir()}
            config = {
                "paths": {"raw_dir": str(root / "raw"), "reports_dir": str(root / "reports"),
                          "processed_dir": str(root / "processed")},
                "city": {"main": {"name": "lisbon", "snapshots": [snapshot]}},
                "download": {"tables": ["listings.csv.gz", "calendar.csv.gz", "reviews.csv.gz"]},
                "qa": {"price_factor": 0.5},
            }
            qa.run(config)
            report_path = root / "reports" / "qa_report.csv"
            report = pd.read_csv(report_path)
            self.assertIn("decision", report.columns)
            price_result = report["rule"].eq("price_range")
            self.assertEqual(report.loc[price_result, "decision"].item(), qa.EXCLUDE_FROM_KPI)
            kpi.run(config)
            output_path = root / "processed" / "kpi_lisbon.csv"
            output = pd.read_csv(output_path)
            self.assertEqual(output.loc[output["kpi"].eq("avg_price"), "value"].item(), 150)
            self.assertEqual(output.loc[output["kpi"].eq("listing_count"), "value"].item(), 4)
            self.assertEqual(output.loc[output["group"].eq("Entire home/apt"), "value"].item(), 0.25)
            audit = pd.read_csv(root / "reports" / "qa_kpi_comparison.csv").set_index("kpi")
            self.assertEqual(audit.loc["avg_price", ["before", "after"]].tolist(), [25100, 150])
            self.assertEqual(audit.loc["avg_price", ["n_before", "n_after"]].tolist(), [4, 2])
            self.assertEqual(output.loc[output["kpi"].eq("review_activity"), "value"].item(), 2)
            self.assertEqual(output.loc[output["kpi"].eq("occupancy_rate"), "value"].item(), 1)
            # Chỉnh quyết định trong báo cáo được áp dụng ngay ở lần tính KPI sau.
            report.loc[report["table"].eq("reviews.csv.gz"), "decision"] = qa.KEEP
            report.to_csv(report_path, index=False)
            kpi.run(config)
            output = pd.read_csv(output_path)
            self.assertEqual(output.loc[output["kpi"].eq("review_activity"), "value"].item(), 3)
            for path, content in originals.items():
                self.assertEqual(path.read_bytes(), content)


if __name__ == "__main__":
    unittest.main()
