"""Network archive contracts. Use the real browser worker with synthetic series."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from workbench.lab import Lab
from workbench import lab_network as network


def pipeline():
    recipe = dict(schema="MLBench.Pipeline/1", name="两阶段", seed=42, links=["a"],
                  blocks=[dict(id="a", kind="conv", width=4), dict(id="relu", kind="relu", width=0),
                          dict(id="b", kind="gru", width=4), dict(id="out", kind="head", width=1)],
                  stages=[dict(name="预训练", source="pre", train=["a", "b", "out"], epochs=2, lr=.003),
                          dict(name="迁移", source="target", train=["out"], epochs=1, lr=.001)])
    return dict(canvas="network", source="demo", tab="results", model="pipeline", variant="stage-2",
                plan=dict(recipe=recipe, start=None))


def worker(snap, initial=None):
    path = Path(__file__).resolve().parents[1] / "frontend"
    script = """
      const fs=require('node:fs'), self={postMessage:out=>process.stdout.write(JSON.stringify(out))};
      eval(fs.readFileSync('bench-v5-worker.js','utf8'));
      self.onmessage({data:JSON.parse(fs.readFileSync(0,'utf8'))});
    """
    out = subprocess.check_output(["node", "-e", script], cwd=path, timeout=15,
                                  input=json.dumps(dict(snap["plan"]["recipe"], checkpoint=initial)).encode())
    results = json.loads(out)["data"]["stages"]
    return dict(initial=initial, stages=[{k:r[k] for k in ("before", "train", "val", "pred", "checkpoint")}
                                         for r in results])


class NetworkValidation(TestCase):
    def test_design_and_example_are_not_training(self):
        config = dict(schema="MLBench.Network/1", model="transformer", task="forecast", input_dim=1,
                      outputs=1, length=24, width=16, depth=1, heads=2, dropout=0, epochs=24,
                      batch_size=32, lr=.003, seed=42)
        plan = dict(config=config, chart="epoch", series=0, theme="ocean", advanced=False)
        for tab in ("setup", "logs"):
            snap = dict(canvas="architecture", source="demo", model=config["model"],
                        variant=tab, tab=tab, plan=plan)
            self.assertEqual(network.snapshot(snap), snap)
            with self.assertRaises(ValueError):
                network.evaluate(snap, {})
        for override in (dict(heads=0), dict(seed=True), dict(task="invalid"), dict(code="text")):
            with self.subTest(override=override), self.assertRaises(ValueError):
                network.snapshot(dict(snap, plan=dict(plan, config=dict(config, **override))))

    def test_external_operator_can_be_saved_only_as_a_design(self):
        snap = pipeline()
        op = snap["plan"]["recipe"]["blocks"][0]
        op.update(kind="custom", op="operator", name="自定义层")
        network.snapshot(snap)
        with self.assertRaisesRegex(ValueError, "外部算子"):
            network.evaluate(snap, {})
        for key in ("../file", "constructor", "__proto__", "a.b"):
            op.update(op=key)
            with self.subTest(key=key), self.assertRaises(ValueError):
                network.snapshot(snap)

    def test_no_raw_state_in_chat_plan(self):
        snap = pipeline()
        for extra in (dict(checkpoint={}), dict(start={"name": "权重", "checkpoint": {}}),
                      dict(start={"name": "权重", "fingerprint": "bad"})):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                network.snapshot(dict(snap, plan=dict(snap["plan"], **extra)))


@skipUnless(shutil.which("node"), "requires Node.js for the original V5 worker")
class NetworkArchive(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = pipeline()
        cls.out = worker(cls.snap)

    def test_metrics_and_temporal_split(self):
        title, result = network.evaluate(self.snap, self.out)
        self.assertEqual(title, "两阶段")
        self.assertAlmostEqual(result["summary"][0]["rmse"], self.out["stages"][-1]["val"][-1])
        self.assertEqual(result["meta"]["trainable"], 5)
        self.assertEqual(result["meta"]["nTrain"], 32)
        self.assertEqual(len(result["files"]), 2)
        first = deepcopy(self.snap)
        first["variant"] = "stage-1"
        first["plan"]["recipe"]["stages"].pop()
        _, source = network.evaluate(first, worker(first))
        self.assertNotEqual(source["meta"]["compareKey"], result["meta"]["compareKey"])

    def test_resume_exactly_and_delete_without_touching_parent(self):
        with TemporaryDirectory() as directory:
            app = Lab(directory)
            first = app.dispatch(dict(op="record", id="root", snapshot=self.snap, output=self.out))
            record = first["result"]
            key = record["stages"][0]["fingerprint"]
            checkpoint = json.loads(base64.b64decode(record["files"][key + ".json"]))
            self.assertEqual(checkpoint, self.out["stages"][0]["checkpoint"])
            child = deepcopy(self.snap)
            child.update(variant="stage-1", tab="flow")
            child["plan"]["start"] = dict(name="预训练", fingerprint=key)
            child["plan"]["recipe"]["stages"].pop(0)
            draft = app.dispatch(dict(op="branch", id=first["id"], snapshot=child, title="续训"))["id"]
            opened = app.dispatch(dict(op="open", id=draft))
            self.assertIsNone(opened["result"])
            self.assertEqual(opened["ancestor"]["files"], record["files"])
            child["tab"] = "results"
            output = worker(child, checkpoint)
            self.assertEqual(output["stages"][0]["checkpoint"], self.out["stages"][-1]["checkpoint"])
            wrong = deepcopy(output)
            wrong["initial"]["a"][0] += .1
            with self.assertRaisesRegex(ValueError, "起始权重"):
                app.dispatch(dict(op="record", id=draft, snapshot=child, output=wrong))
            saved = app.dispatch(dict(op="record", id=draft, snapshot=child, output=output))
            self.assertTrue(saved["result"]["meta"]["warm"])
            self.assertNotIn("checkpoint", json.dumps(app.dispatch({"op":"tree"})))
            preview = app.dispatch(dict(op="preview", id=saved["id"]))
            self.assertEqual(preview["files"], 2)
            app.dispatch(dict(op="delete", id=saved["id"], token=preview["token"]))
            self.assertEqual(app.dispatch(dict(op="open", id=first["id"]))["result"], record)

    def test_damaged_or_incomplete_results_rejected(self):
        for field, value in [("pred", [0]*24), ("val", [1, 2]), ("train", [float("nan")]),
                             ("checkpoint", {}), ("path", "model.json")]:
            modified = deepcopy(self.out)
            modified["stages"][-1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                network.evaluate(self.snap, modified)
        changed = deepcopy(self.out)
        changed["stages"][1]["checkpoint"]["a"][0] += .2
        with self.assertRaisesRegex(ValueError, "冻结"):
            network.evaluate(self.snap, changed)
