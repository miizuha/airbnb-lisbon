"""Kiểm tra phục hồi ID và ý nghĩa mixed/abstain trong đánh giá."""

import csv
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from scripts.repair_hand_label_ids import recover_ids
from src.baseline import airbnb_lexicon, classify_review
from src.evaluate import compute_metrics, run
from src.llm import PROMPT_VERSION, ReviewAnalysis


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class IdRecoveryTests(unittest.TestCase):
    def test_recovers_exact_id_without_changing_annotation(self):
        with tempfile.TemporaryDirectory() as folder:
            hand, reviews = Path(folder) / "hand.csv", Path(folder) / "reviews.csv"
            comment = 'Nice host, but noisy.\r\n"Would return."'
            write_csv(hand, ["review_id", "label", "comments"], [
                {"review_id": "4.01E+17", "label": "mixed", "comments": comment},
            ])
            write_csv(reviews, ["review_id", "comments"], [
                {"review_id": "401123456789012345", "comments": comment},
            ])
            _, rows, changes = recover_ids(hand, reviews)
            self.assertEqual(rows, [{"review_id": "401123456789012345", "label": "mixed", "comments": comment}])
            self.assertEqual(changes[0]["old_review_id"], "4.01E+17")
            write_csv(hand, ["review_id", "label", "comments"], rows)
            self.assertEqual(recover_ids(hand, reviews)[2], [])

    def test_ambiguous_text_does_not_guess_or_write(self):
        with tempfile.TemporaryDirectory() as folder:
            hand, reviews = Path(folder) / "hand.csv", Path(folder) / "reviews.csv"
            write_csv(hand, ["review_id", "label", "comments"], [
                {"review_id": "4.01E+17", "label": "pos", "comments": "Nice"},
            ])
            write_csv(reviews, ["review_id", "comments"], [
                {"review_id": "401123456789012345", "comments": "Nice"},
                {"review_id": "401123456789012346", "comments": "Nice"},
            ])
            before = hand.read_bytes()
            with self.assertRaises(ValueError):
                recover_ids(hand, reviews)
            self.assertEqual(hand.read_bytes(), before)


class SentimentTests(unittest.TestCase):
    def test_mixed_requires_positive_and_negative_evidence(self):
        cases = {
            "The apartment was wonderful and spotless.": "pos",
            "The room was filthy and horrible.": "neg",
            "The host was wonderful but the room was filthy.": "mixed",
            "It was not bad.": "pos",
            "The room was not clean.": "neg",
            "The apartment is on the second floor.": "pos",
            "": "pos",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(classify_review(text, airbnb_lexicon), expected)

    def test_abstention_counts_as_wrong_and_a_false_negative(self):
        metrics = compute_metrics(["pos", "mixed", "neg"], ["pos", None, "neg"])
        for metric in metrics.values():
            self.assertAlmostEqual(metric, 2 / 3)
        self.assertAlmostEqual(compute_metrics(["mixed", "mixed"], ["mixed", None])["f1"], 2 / 9)

    def test_neutral_is_rejected_instead_of_renamed(self):
        with self.assertRaises(ValueError):
            compute_metrics(["mixed"], ["neutral"])

    def test_llm_schema_uses_the_same_labels(self):
        self.assertEqual(ReviewAnalysis.model_json_schema()["$defs"]["Sentiment"]["enum"], ["pos", "mixed", "neg"])


class EvaluationTests(unittest.TestCase):
    def test_reports_coverage_keeps_abstentions_and_ignores_stale_llm(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            hand = root / "hand.csv"
            pd.DataFrame({"review_id": ["1", "2", "3", "4"], "label": ["pos", "mixed", "neg", "pos"]}).to_csv(hand, index=False)
            baseline = root / "baseline.parquet"
            pd.DataFrame({"review_id": ["1", "2", "3"], "predicted_label": ["pos", None, "neg"]}).to_parquet(baseline)
            llm = root / "llm.parquet"
            pd.DataFrame({
                "review_id": ["1", "2", "3"], "sentiment": ["pos", "mixed", "neg"],
                "model": ["current", "old", "current"],
                "prompt_version": [PROMPT_VERSION, PROMPT_VERSION, "old-prompt"],
            }).to_parquet(llm)
            config = {
                "evaluate": {"hand_labels_file": str(hand), "baseline_results_file": str(baseline)},
                "paths": {"reports_dir": str(root)},
                "llm": {"cache_file": str(llm), "model": "current"},
            }
            result = run(config)
            report = pd.read_csv(result["report_file"]).set_index("method")
            self.assertEqual(report.loc["baseline", "n_evaluated"], 3)
            self.assertEqual(report.loc["baseline", "n_abstained"], 1)
            self.assertEqual(report.loc["baseline", "coverage"], 0.5)
            self.assertAlmostEqual(report.loc["baseline", "accuracy"], 2 / 3)
            self.assertEqual(report.loc["llm", "n_evaluated"], 1)
            self.assertEqual(report.loc["llm", "coverage"], 0.25)

    def test_scientific_notation_id_fails_instead_of_reducing_sample(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            hand = root / "hand.csv"
            pd.DataFrame({"review_id": ["4.01E+17"], "label": ["pos"]}).to_csv(hand, index=False)
            config = {
                "evaluate": {"hand_labels_file": str(hand)},
                "paths": {"reports_dir": str(root), "processed_dir": str(root)},
                "llm": {"cache_file": str(root / "missing.parquet")},
            }
            with self.assertRaisesRegex(ValueError, "review_id"):
                run(config)


if __name__ == "__main__":
    unittest.main()
