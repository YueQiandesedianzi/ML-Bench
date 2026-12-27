"""Privacy, reproducibility and compatibility checks for V5 table archives."""
from __future__ import annotations

from base64 import b64decode
from copy import deepcopy
import json
from tempfile import TemporaryDirectory
import unittest

from workbench import lab_tables as tables
from workbench.lab import Lab


def replay(profile="60-5", scope="oof"):
    rows = [dict(id=1, parent=0, m="ridge", p="base"), dict(id=2, parent=1, m="svr", p="base")]
    return dict(canvas="regression", source="demo", model="svr", variant=scope, tab="map",
                plan=dict(profile=profile, rounds=rows, baseId=1, selectedId=2, draft=None,
                          step=2, slot="m", metric="rmse", diffOnly=True))


def quick():
    return dict(canvas="quick", source="import", model="localmlp", variant="oof", tab="try",
                plan=dict(profile="60-5", digest="a"*64, chosen=[0, 1], group=2, target=3,
                          cv="5", types=["number", "number", "id", "number"],
                          focus=3, x=0, y=1, method="pearson"))


def scores():
    return dict(samples=30, groups=10, rmse=1.2, mae=.97, r2=.81)


class LabTableTests(unittest.TestCase):
    def test_replay_uses_bundled_scores_in_both_scopes_across_all_splits(self):
        signatures = set()
        for profile in tables.PROFILES:
            for scope in ("oof", "dev"):
                with self.subTest(profile=profile, scope=scope):
                    snap = replay(profile, scope)
                    title, result = tables.evaluate(snap, {})
                    self.assertIn("预计算", title)
                    fixture = tables._fixture(profile)
                    row = result["summary"][0]
                    self.assertEqual(row["rmse"], fixture["scores"]["svr-base"][scope]["rmse"])
                    self.assertEqual(result["meta"]["samples"], len(fixture[scope]["ids"]))
                    self.assertIn("MPa", b64decode(result["files"]["metrics.csv"]).decode())
                    self.assertNotIn("pred", row)
                    signatures.add(result["meta"]["compareKey"])
        self.assertEqual(len(signatures), 24)
        with self.assertRaises(ValueError):
            tables.evaluate(replay(), scores())

    def test_invalid_regression_references_and_unrun_drafts(self):
        snap = replay()
        for patch in (dict(profile="../60-5"), dict(rounds=[]), dict(baseId=True),
                      dict(selectedId=27), dict(step=4), dict(workbook="anything")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                tables.snapshot(dict(snap, plan=snap["plan"] | patch))
        for invalid in (dict(id="2"), dict(parent=2), dict(p="unknown"), dict(m="rf"), dict(note="text")):
            item = deepcopy(snap)
            item["plan"]["rounds"][1].update(invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                tables.snapshot(item)
        snap["plan"].update(draft=dict(m="svr", p="base", parent=1), selectedId=0)
        self.assertEqual(tables.snapshot(snap), snap)
        with self.assertRaises(ValueError):
            tables.evaluate(snap, {})

    def test_import_keeps_aggregate_only(self):
        snap = quick()
        _, result = tables.evaluate(snap, scores())
        self.assertEqual(set(result), {"summary", "meta", "files"})
        self.assertEqual(result["meta"]["modelLabel"], "表格 MLP")
        self.assertEqual(result["meta"]["unit"], "")
        self.assertNotIn("a"*64, json.dumps(result))
        for k in ("file", "rows", "headers", "path", "pred", "demoPred", "pool", "files"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                tables.evaluate(snap, scores() | {k: ["local-only"]})
            with self.subTest(k=k), self.assertRaises(ValueError):
                tables.snapshot(dict(snap, plan=snap["plan"] | {k: ["local-only"]}))

    def test_invalid_columns_metrics_and_cv(self):
        snap = quick()
        for patch in (dict(digest="not-a-digest"), dict(cv="20"), dict(chosen=[1, 1]),
                      dict(chosen=[0, 2]), dict(chosen=[-1]), dict(chosen=[False]),
                      dict(chosen=[3]), dict(chosen=[]), dict(target=2), dict(group=3),
                      dict(types=["number", "number", "id", "name"]), dict(focus=90)):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                tables.evaluate(dict(snap, plan=snap["plan"] | patch), scores())
        for invalid in (dict(samples=2001), dict(groups=0), dict(groups=4), dict(groups=31),
                        dict(mae=12), dict(rmse=float("inf")), dict(mae=True), dict(r2=1.1)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                tables.evaluate(snap, scores() | invalid)

    def test_validation_comparison_requires_matching_data_target_and_folds(self):
        def key(model="ridge", **settings):
            snap = quick()
            snap["model"] = model
            snap["plan"].update(settings)
            return tables.evaluate(snap, scores())[1]["meta"]["compareKey"]
        self.assertEqual(key(), key(model="localmlp", chosen=[0]))
        self.assertEqual(key(), key(focus=0, method="spearman"))
        self.assertNotEqual(key(), key(target=1, chosen=[0]))
        self.assertNotEqual(key(), key(digest="b"*64))
        self.assertNotEqual(key(), key(cv="loo"))
        self.assertNotEqual(key(), key(types=["number", "number", "category", "number"]))

    def test_synthetic_predictions_require_a_known_fixture(self):
        snap = quick()
        snap.update(source="demo")
        snap["plan"].update(target=8, group=1, chosen=[3], types=["id", "id"] + ["number"]*5 + ["category", "number"])
        fixture = tables._fixture("60-5")
        pred = [float(r[8]) for r in tables._synthetic_rows() if r[0] in fixture["oof"]["ids"]]
        output = dict(rmse=0, mae=0, r2=1, samples=108, groups=36, demoPred=pred)
        with self.assertRaises(ValueError):
            tables.evaluate(snap, output)
        snap["plan"]["digest"] = fixture["dataset"]
        self.assertEqual(len(tables.evaluate(snap, output)[1]["demoPred"]), 108)
        with self.assertRaises(ValueError):
            tables.evaluate(snap, dict(output, r2=.95))
        with self.assertRaises(ValueError):
            tables.evaluate(snap, dict(output, demoPred=list(reversed(pred))))
        with self.assertRaises(ValueError):
            tables.evaluate(snap, dict(output, demoPred=["x"]*108))

    def test_delete_table_child_keeps_replay_ancestor(self):
        with TemporaryDirectory() as directory:
            app = Lab(directory)
            base = app.dispatch(dict(op="record", id="root", snapshot=replay(), output={}))
            child = app.dispatch(dict(op="record", id=base["id"], snapshot=quick(), output=scores()))
            self.assertEqual(app.dispatch(dict(op="open", id=child["id"]))["result"], child["result"])
            with self.assertRaises(ValueError):
                app.dispatch(dict(op="preview", id=base["id"]))
            scope = app.dispatch(dict(op="preview", id=child["id"]))
            self.assertEqual((scope["runs"], scope["files"]), (1, 1))
            app.dispatch(dict(op="delete", id=child["id"], token=scope["token"]))
            self.assertEqual(app.dispatch(dict(op="open", id=base["id"]))["result"], base["result"])


if __name__ == "__main__":
    unittest.main()
