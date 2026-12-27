import csv
import unittest
import xml.etree.ElementTree as ET
from math import sqrt

from workbench.tg_report import files, tables


def fixture(variants=("M1", "M1-Test", "M1-Process", "M2", "K0", "K3", "M2+cross", "D0"),
            models=("ridge", "rf"), splits=(11, 29)):
    plan = dict(models=list(models), folds=3, split_seeds=list(splits), model_seeds=[7, 19])
    scores = []
    for i, split in enumerate(splits):
        for model in models:
            for seed in ([None] if model == "ridge" else plan["model_seeds"]):
                for key in variants:
                    n = {"M1": 22, "M1-Test": 24, "M1-Process": 31, "M2": 33,
                         "K0": 14, "K3": 17, "D0": 32, "M2+cross": 34}[key]
                    value = 10 + 4 * i + (2 if seed == 19 else 0)
                    if key == "M1-Test":
                        value += -2 if i == 0 else 1
                    scores.append(dict(model=model, variant=key, split=split, seed=seed,
                                       n_features=n, rmse=value, mae=5, r2=0.25, high=None))
    meta = dict(variants=list(variants), source="synthetic", samples=12, groups=6, high_Tg=0,
                fits=len(scores) * plan["folds"], columns=["danger<script>"] + ["CHS"] * 32,
                ignored="private-data-marker")
    return dict(plan=plan, meta=meta, scores=scores, oof=["private-data-marker"])


class TgReportTests(unittest.TestCase):
    def test_pairs_and_split_level_sample_standard_deviation(self):
        result = fixture()
        summary, paired = tables(result)
        lookup = {(r["model"], r["variant"]): r for r in summary}
        self.assertEqual(lookup["ridge", "M2"]["seeds_per_split"], 1)
        self.assertEqual(lookup["rf", "M2"]["seeds_per_split"], 2)
        self.assertEqual(lookup["rf", "M2"]["rmse"], 13)
        self.assertAlmostEqual(lookup["rf", "M2"]["rmse_sd"], sqrt(8))
        row = lookup["rf", "M1-Test"]
        self.assertEqual(row["reference"], "M1")
        self.assertEqual(lookup["ridge", "M1-Process"]["reference"], "M1")
        self.assertEqual(lookup["rf", "D0"]["reference"], "M2")
        self.assertEqual(row["delta_rmse"], -0.5)
        self.assertEqual(row["improved_splits"], 1)
        self.assertAlmostEqual(row["delta_rmse_sd"], sqrt(4.5))
        self.assertEqual([p["delta_rmse"] for p in paired if p["model"] == "rf"
                          and p["variant"] == "M1-Test"], [-2.0, 1.0])
        self.assertEqual(len(paired), 2 * len(summary))
        self.assertIsNone(row["high"])
        self.assertIsNone(row["high_sd"])

    def test_offline_files_only_contain_aggregates(self):
        result = fixture()
        bundle = files(result)
        self.assertEqual(set(bundle), {"summary.csv", "paired.csv", "ablation.svg", "report.html"})
        result["scores"].reverse()
        self.assertEqual(bundle, files(result))
        self.assertTrue(all(b"private-data-marker" not in body for body in bundle.values()))
        html = bundle["report.html"].decode()
        self.assertIn("虚构数据", html)
        self.assertNotIn("<script>", html)
        self.assertIn("去掉 danger&lt;script&gt;", html)
        svg = bundle["ablation.svg"].decode()
        self.assertIn(svg, html)
        root = ET.fromstring(svg)
        self.assertEqual(len(root.findall(".//{*}polyline")), 2)
        self.assertEqual(len(root.findall(".//{*}circle")), 6)
        self.assertTrue({"14", "17", "33"} <= {t.text for t in root.findall(".//{*}text")})
        for key, count in [("summary.csv", 16), ("paired.csv", 32)]:
            rows = list(csv.DictReader(bundle[key].decode("utf-8-sig").splitlines()))
            self.assertEqual(len(rows), count)
            self.assertTrue(all(r["high"] == "" for r in rows))

    def test_no_scan_single_split_and_fallback_reference(self):
        result = fixture(variants=("M2", "M1-Test"), models=("ridge",), splits=(0,))
        result["meta"]["source"] = "jin_encoded_121"
        summary, _ = tables(result)
        self.assertTrue(all(r["reference"] == "M2" and r["rmse_sd"] is None for r in summary))
        svg = files(result)["ablation.svg"].decode()
        self.assertIn("论文补充表", svg)
        self.assertIn("仅一次划分", svg)
        self.assertNotIn("<polyline", svg)
        # With a single variant, both the x domain and error range are degenerate.
        ET.fromstring(files(fixture(("M2",), ("ridge",), (0,)))["ablation.svg"])

    def test_duplicate_score_rejected(self):
        result = fixture()
        result["scores"].append(result["scores"][0])
        with self.assertRaisesRegex(ValueError, "重复"):
            files(result)
