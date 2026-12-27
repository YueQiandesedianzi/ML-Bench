"""Local Tg HTTP and standalone package share one computation and data boundary."""
import base64
from http.client import HTTPConnection
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from workbench import tg_http, tg_study


class TgHttpTests(TestCase):
    @classmethod
    def setUpClass(cls):
        server = tg_http.ThreadingHTTPServer(("127.0.0.1", 0), tg_http.Handler)
        cls.port = server.server_port
        cls.local = {"Origin": f"http://127.0.0.1:{cls.port}", "Content-Type": "application/json"}
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 2)
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.plan = dict(tg_study.default_plan(), split_seeds=[11], model_seeds=[7, 19],
                        models=["ridge", "gbr"], folds=3, groups=["M2"], k=[3, 19], drop=[0])
        cls.demo = {"source": "demo", "plan": cls.plan}

    def request(self, action, obj=None, *, headers=None, status=200):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            body = json.dumps(obj).encode() if obj is not None else None
            conn.request("GET" if body is None else "POST", "/api/tg/" + action,
                         body, self.local if headers is None else headers)
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, status, data[:180])
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            if status == 200 and action == "export":
                self.assertEqual(response.headers.get_content_type(), "application/zip")
                return data
            return json.loads(data)
        finally:
            conn.close()

    def test_config_and_input_boundary(self):
        info = self.request("config", headers={})
        self.assertTrue(info["enabled"])
        self.assertEqual(info["sha256"], tg_study.EXPECTED)
        self.assertEqual(tg_study.estimate(info["default"]), 1925)
        self.assertEqual(info["columns"], tg_study.COLUMNS)
        self.assertEqual(info["maxFits"], tg_study.MAX_FITS)
        with patch.object(tg_http, "evaluate") as evaluate:
            for action in ("run", "export"):
                for headers in ({}, dict(self.local, Origin="https://other.example"),
                                dict(self.local, Host="other.example"),
                                {**self.local, "Sec-Fetch-Site": "cross-site"}):
                    self.request(action, self.demo, headers=headers, status=403)
                self.request(action, dict(self.demo, path="example.xlsx"), status=422)
                self.request(action, dict(self.demo, workbook=""), status=422)
                self.request(action, dict(self.demo, plan=dict(self.plan, extra=1)), status=422)
                self.request(action, self.demo, headers={**self.local, "Content-Type": "text/plain"},
                             status=415)
            self.request("run", dict(self.demo, source="paper"), status=422)
            self.request("export", dict(self.demo, source="paper", workbook=""), status=422)
            evaluate.assert_not_called()

    def test_invalid_paper_data_never_runs_demo(self):
        paper = dict(self.demo, source="paper")
        for workbook in ("not base64!", base64.b64encode(b"private sample").decode()):
            error = self.request("run", dict(paper, workbook=workbook), status=422)
            self.assertNotIn("private sample", error["error"])
            self.assertNotIn(workbook, error["error"])
        self.assertFalse(tg_http.RUNNING.locked())
        with tg_http.RUNNING:
            self.request("run", self.demo, status=409)

    def export(self, obj, directory):
        with ZipFile(BytesIO(self.request("export", obj))) as archive:
            # An allowlist protects against accidentally bundling workbooks, run
            # directories, cached predictions, fitted models or local secrets.
            self.assertCountEqual(archive.namelist(), [
                "run.py", "tg_study.py", "tg_report.py", "requirements.txt",
                "README.md", "plan.json", "source.txt",
            ])
            self.assertEqual(json.loads(archive.read("plan.json")), obj["plan"])
            self.assertEqual(archive.read("source.txt").decode().strip(), obj["source"])
            archive.extractall(directory)

    @staticmethod
    def cli(directory, *args):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        env.pop("PYTHONPATH", None)
        return subprocess.run([sys.executable, "-B", "run.py", *args], cwd=directory,
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=90)

    def test_exported_paper_requires_input(self):
        with TemporaryDirectory() as target:
            self.export(dict(self.demo, source="paper"), target)
            outcome = self.cli(target, "--check")
            self.assertNotEqual(outcome.returncode, 0)
            self.assertIn("--input", outcome.stderr)
            self.assertFalse((Path(target) / "runs").exists())

    def test_portable_cli_matches_http_and_keeps_oof_private(self):
        result = self.request("run", self.demo)
        self.assertEqual(result["meta"]["source"], "synthetic")
        self.assertEqual(result["meta"]["fits"], tg_study.estimate(self.plan))
        self.assertEqual(set(result), {"meta", "summary", "paired", "scores", "selections", "files"})
        self.assertEqual(set(result["files"]), {"summary.csv", "paired.csv", "report.html", "ablation.svg"})
        payload = json.dumps(result)
        for field in ("fold_for_row", "oof", "filtered_index", "prediction", "workbook", "Tg"):
            self.assertNotIn(json.dumps(field) + ":", payload)
        with TemporaryDirectory() as directory:
            self.export(self.demo, directory)
            outcome = self.cli(directory)
            self.assertEqual(outcome.returncode, 0, outcome.stderr)
            output, = (Path(directory) / "runs").iterdir()
            self.assertFalse((output / "oof.csv").exists())
            for filename, encoded in result["files"].items():
                data = base64.b64decode(encoded, validate=True)
                self.assertEqual((output / filename).read_bytes(), data, filename)
                self.assertNotIn(b"fold_for_row", data)
            for key in ("scores", "meta"):
                self.assertEqual(json.loads((output / (key + ".json")).read_bytes()), result[key])
            splits = json.loads((output / "folds.json").read_bytes())
            self.assertEqual([s["selections"] for s in splits], result["selections"])


class V5StudyRouteTests(TestCase):
    def test_opt_in_v5_links_and_default_read_only_mode(self):
        from frontend import server
        self.assertIsNone(server.TG_STUDY)
        with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()

            def request(path, post=False):
                conn = HTTPConnection("127.0.0.1", http.server_port, timeout=10)
                try:
                    headers = {"Origin": f"http://127.0.0.1:{http.server_port}", "Content-Type": "application/json"}
                    data = json.dumps({"plan": tg_study.default_plan(), "source": "demo"})
                    conn.request("POST" if post else "GET", path, data if post else None, headers)
                    response = conn.getresponse()
                    return response.status, response.read()
                finally:
                    conn.close()

            try:
                shell = request("/bench-v5")[1]
                for asset in ("tg-plan.js", "tg-canvas.js", "tg-canvas.css"):
                    self.assertIn(asset.encode(), shell)
                    self.assertEqual(request("/" + asset)[0], 200)
                self.assertLess(shell.index(b"tg-plan.js"), shell.index(b"tg-canvas.js"))
                self.assertLess(shell.index(b"tg-canvas.js"), shell.index(b"bench-v5.js"))
                entry = request("/bench-v5.js")[1]
                self.assertIn(b'data-a="tgOpen"', entry)
                self.assertNotIn(b'href="/tg"', entry)
                self.assertIn(b'href="/tg"', request("/tg-canvas.js")[1])
                self.assertFalse(json.loads(request("/api/tg/config")[1])["enabled"])
                self.assertEqual(request("/api/tg/run", True)[0], 405)
                self.assertEqual(request("/api/tg/export", True)[0], 405)
                with patch.object(server, "TG_STUDY", tg_http):
                    for path in ("/tg", "/tg.css", "/tg.js"):
                        self.assertEqual(request(path)[0], 200)
                    self.assertTrue(json.loads(request("/api/tg/config")[1])["enabled"])
                    self.assertEqual(request("/api/tg/export", True)[0], 200)
                    self.assertEqual(request("/api/tg/export?extra", True)[0], 405)
                    self.assertEqual(request("/api/run", True)[0], 405)
            finally:
                http.shutdown()
                thread.join(timeout=2)

    def test_packaged_dependencies_match_repo(self):
        p = Path(__file__).resolve().parents[1] / "requirements-tg.txt"
        self.assertEqual(p.read_text(encoding="utf-8"), tg_http.tg_bundle.REQUIRES)
