"""Exercise the Tg profile without storing data or fitted results."""
import json
from copy import deepcopy
from unittest import TestCase, mock

from workbench import tg_study as study


def small_plan(**changes):
    plan = study.default_plan()
    plan.update(folds=3, split_seeds=[11], model_seeds=[7, 19], models=["ridge"],
                k=[0, 3, 19], drop=[0, 1, 12, 32])
    plan.update(changes)
    return plan


class PlanTests(TestCase):
    def test_budget_and_aliases(self):
        full = study.default_plan()
        self.assertEqual(study.estimate(full), 1925)
        self.assertEqual(study.estimate(small_plan()), 33)
        plan = small_plan(k=[19], models=["ridge", "rf"], groups=["M2"],
                          interaction=False, drop=[], model_seeds=[0, 2**32 - 1])
        self.assertEqual(study.estimate(plan), 9)
        self.assertEqual(study.estimate(dict(plan, k=[])), 9)
        self.assertNotIn("drop", study.validate(full))

    def test_reject_bad_or_expensive_plans_before_touching_data(self):
        with mock.patch.object(study, "_data", side_effect=AssertionError):
            for changes in (
                {"folds": 11}, {"folds": True}, {"folds": 2.0}, {"schema": "x"},
                {"k": [False]}, {"k": [20]}, {"k": [0, 0]}, {"drop": [0, 0]},
                {"drop": [33]}, {"drop": [-1]}, {"drop": ["CHS"]}, {"drop": [1.0]},
                {"model_seeds": [2**32]}, {"model_seeds": [-1]}, {"split_seeds": [7, 7]},
                {"split_seeds": []}, {"model_seeds": [True]}, {"models": []},
                {"groups": ["M1"]}, {"groups": ["M2", {}]}, {"models": ["gbr", "gbr"]},
                {"interaction": 1}, {"secret": "unknown"}, {"models": ["unknown"]},
                {"models": ["rf"], "model_seeds": list(range(100)), "split_seeds": [1, 2]},
            ):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    study.run(small_plan(**changes))
            for bad in (None, [], {}, 1):
                with self.assertRaises(ValueError):
                    study.validate(bad)
            with self.assertRaises(ValueError):
                study.run(small_plan(), jobs=True)

    def test_foreign_workbook_never_used(self):
        for data in (b"", b"wrong file", "path.xlsx"):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                study.run(small_plan(), data)


class StudyTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = study.run(small_plan())

    def test_roundtrip_and_exclusive_grouping(self):
        result = self.result
        self.assertTrue(study.verify(json.loads(json.dumps(result, allow_nan=False))))
        self.assertEqual((result["meta"]["samples"], result["meta"]["groups"]), (120, 60))
        self.assertEqual(len(result["scores"]), 11)
        self.assertEqual(len(result["oof"]), 11 * 120)
        self.assertTrue(all(r["seed"] is None for r in result["scores"]))
        split = result["folds"][0]
        assignments = split["fold_for_row"]
        self.assertEqual(assignments[::2], assignments[1::2])
        self.assertEqual(set(assignments), {0, 1, 2})
        for item in split["selections"]:
            inputs = item["indices"]
            self.assertEqual(len(inputs["M1"]), 22)
            self.assertEqual(len(inputs["M1-Test"]), 24)
            self.assertEqual(len(inputs["M1-Process"]), 31)
            self.assertEqual(inputs["K0"], list(range(14)))
            self.assertNotIn("K19", inputs)
            self.assertEqual(inputs["M2+cross"], list(range(34)))
            self.assertEqual(inputs["K3"], list(range(14)) +
                             sorted(study.COLUMNS.index(col) for col in item["ranked"][:3]))
            for j in result["plan"]["drop"]:
                self.assertEqual(inputs[f"D{j}"], [i for i in range(33) if i != j])

    def test_perturbing_heldout_labels_does_not_change_ranking_or_predictions(self):
        import numpy as np
        plan = small_plan()
        x, y, *_ = study._data(None)
        mask = np.array(self.result["folds"][0]["fold_for_row"]) == 1
        y[mask] = 1000 * np.arange(mask.sum())
        with mock.patch.object(study, "_data", return_value=(x, y, "synthetic", "perturbed")):
            other = study.run(plan)
        self.assertEqual(other["folds"][0]["selections"][1], self.result["folds"][0]["selections"][1])
        for a, b in zip(self.result["oof"], other["oof"]):
            if a[5] == 1:
                self.assertEqual(a[7], b[7])

    def test_fixed_splits_and_models(self):
        plan = small_plan(groups=["M2"], models=["ridge", "rf", "gbr"], split_seeds=[11, 29],
                          k=[], drop=[], interaction=False)
        run = study.run(plan)
        self.assertTrue(study.verify(run))
        self.assertEqual([s["seed"] for s in run["scores"]], [None, 7, 19, 7, 19] * 2)
        self.assertNotEqual(run["folds"][0]["fold_for_row"], run["folds"][1]["fold_for_row"])
        self.assertEqual(run["folds"][0]["fold_for_row"], self.result["folds"][0]["fold_for_row"])
        self.assertEqual(run["oof"], study.run(plan)["oof"])

    def test_verifier_detects_misalignment_or_changed_values(self):
        for mutate in (
            lambda r: r["oof"].pop(),
            lambda r: r["oof"].append(r["oof"][0]),
            lambda r: r["oof"][0].__setitem__(5, 99),
            lambda r: r["oof"][0].__setitem__(6, 999),
            lambda r: r["oof"][0].__setitem__(7, float("nan")),
            lambda r: r["oof"][0].__setitem__(7, 0),
            lambda r: r["scores"][0].update(rmse=0),
            lambda r: r["scores"][0].update(n_features=0),
            lambda r: r["scores"].pop(),
            lambda r: r["scores"].append(r["scores"][0]),
            lambda r: r["folds"][0]["selections"][0]["ranked"].reverse(),
            lambda r: r["meta"].update(data_sha256="other"),
            lambda r: r["plan"].update(model_seeds=[111]),
        ):
            with self.subTest(line=mutate.__code__.co_firstlineno), self.assertRaises(ValueError):
                result = deepcopy(self.result)
                mutate(result)
                study.verify(result)
