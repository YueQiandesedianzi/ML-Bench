"""End-to-end loopback tests. All model traffic is mocked, all data synthetic."""
from contextlib import closing
from http.client import HTTPConnection
import json
import re
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase, mock

from workbench import lab, lab_chat, tg_http, tg_study


class LabHttpTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.app = lab.Lab(directory.name)
        self.start()
        self.plan = dict(tg_study.default_plan(), models=["ridge"], groups=["M2"], k=[3],
                         split_seeds=[7], model_seeds=[19], folds=3, interaction=False)
        self.snapshot = dict(source="demo", plan=self.plan, model="ridge", variant="M2", tab="build")

    def start(self, harness=False):
        self.http = lab.make_server(self.app, port=0, harness=harness)
        thread = Thread(target=self.http.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.origin = f"http://{lab.HOST}:{self.http.server_port}"
        doc, headers = self.request("GET", "/lab")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn(b"__LAB_NONCE__", doc)
        nonce = re.search(rb'<meta name="ml-bench" content="([a-f0-9]{64})">', doc).group(1).decode()
        self.headers = {"Content-Type": "application/json", "Origin": self.origin, "X-ML-Bench": nonce}

    def request(self, method, path, status=200, body=None, headers=None):
        with closing(HTTPConnection(lab.HOST, self.http.server_port, timeout=60)) as conn:
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, status, data[:160])
            self.assertNotIn("Access-Control-Allow-Origin", response.headers)
            return data, response.headers

    def post(self, op, node="root", status=200, **fields):
        body = json.dumps(dict(op=op, id=node, **fields)).encode()
        data, headers = self.request("POST", "/api/lab", status, body, self.headers)
        self.assertEqual(headers["Cache-Control"], "no-store")
        return json.loads(data)

    def test_origin_nonce_route_and_body_boundaries(self):
        logo, headers = self.request("GET", "/bench-mark.svg")
        self.assertEqual(headers["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", logo)
        self.request("GET", "/other.svg", 404)
        _, headers = self.request("GET", "/bench-v5")
        self.assertNotIn(lab.DSH, headers["Content-Security-Policy"])
        self.request("GET", "/lab", 403, headers={"Host": "foreign.invalid"})
        self.request("GET", "/api/lab", 404)
        self.request("GET", "/lab.sqlite3", 404)
        self.request("POST", "/api/tg/run", 404, b"{}", self.headers)
        with mock.patch.object(self.app, "dispatch") as dispatch:
            for extra in ({"Host": "foreign.invalid"}, {"Origin": lab.DSH},
                          {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}, {"X-ML-Bench": "old"}):
                with self.subTest(extra=extra):
                    self.request("POST", "/api/lab", 403, b"{}", self.headers | extra)
            for missing in ("Origin", "X-ML-Bench"):
                self.request("POST", "/api/lab", 403, b"{}", {k: v for k, v in self.headers.items() if k != missing})
            self.request("POST", "/api/lab", 415, b"{}", self.headers | {"Content-Type": "text/plain"})
            self.request("POST", "/api/lab", 413, b"", self.headers)
            self.request("POST", "/api/lab", 400, b"{", self.headers)
            dispatch.assert_not_called()
        self.assertFalse(self.post("tree")["remote"])

    def test_harness_embeds_same_tree_without_api_access_or_reusing_nonce(self):
        note = self.post("note", snapshot=self.snapshot, question="桌面草稿")["id"]
        previous = self.headers["X-ML-Bench"]
        self.start(harness=True)
        for route in ("/lab", "/bench-v5"):
            _, headers = self.request("GET", route)
            self.assertIn(f"frame-ancestors 'self' {lab.DSH}", headers["Content-Security-Policy"])
        self.request("POST", "/api/lab", 403, b"{}", self.headers | {"Origin": lab.DSH})
        self.request("POST", "/api/lab", 403, b"{}", self.headers | {"X-ML-Bench": previous})
        self.assertEqual(self.post("tree")["nodes"][-1]["id"], note)

    def test_snapshot_and_workbook_validation_precede_writes(self):
        snap = self.snapshot
        for bad in (None, {}, dict(snap, source="external"), dict(snap, tab="arbitrary"),
                    dict(snap, model="gbr"), dict(snap, variant="K4"), dict(snap, files={}),
                    dict(snap, workbook="anything"), dict(snap, plan=dict(self.plan, k=[3, 3])),
                    dict(snap, plan=dict(self.plan, folds=True)), dict(snap, plan=dict(self.plan, secret=1))):
            with self.subTest(snapshot=bad):
                self.post("branch", status=422, snapshot=bad, title="测试")
        valid = {"source": "demo", "plan": self.plan}
        with mock.patch.object(tg_http, "evaluate") as evaluate:
            for bad in (None, dict(valid, workbook=""), dict(valid, source="paper"),
                        dict(valid, plan=dict(self.plan, split_seeds=[])), dict(valid, path="table.xlsx"),
                        dict(valid, result={"summary": []}), dict(valid, source="paper", workbook="%%%")):
                self.post("run", status=422, payload=bad)
            with tg_http.RUNNING:
                self.post("run", status=422, payload=valid)
            evaluate.assert_not_called()
        self.post("run", status=422, payload=dict(valid, source="paper", workbook="ZGVtbw=="))
        self.assertFalse(tg_http.RUNNING.locked())
        self.assertEqual(len(self.post("tree")["nodes"]), 1)

    def test_browser_record_boundary_and_summary_scope(self):
        plan = dict(profile="60-5", digest="a"*64, cv="3", group=-1, target=2, chosen=[0, 1],
                    types=["number"]*3, x=0, y=1, focus=1, method="pearson")
        snap = dict(canvas="quick", source="import", model="ridge", variant="oof", tab="try", plan=plan)
        output = dict(rmse=1.25, mae=1.0, r2=0.5, samples=9, groups=9)
        body = dict(op="record", id="root", snapshot=snap, output=output)
        payload = json.dumps(body).encode()
        endpoint = "/api/lab/record"
        self.request("POST", endpoint, 403, payload, {**self.headers, "Origin": lab.DSH})
        self.request("POST", "/api/lab", 422, payload, self.headers)
        for change in (dict(op="chat"), dict(snapshot=self.snapshot),
                       dict(output=dict(output, pred=[1])), dict(output=dict(output, rmse=float("nan")))):
            self.request("POST", endpoint, 422, json.dumps(body | change).encode(), self.headers)
        self.assertEqual(len(self.post("tree")["nodes"]), 1)
        saved = json.loads(self.request("POST", endpoint, 200, payload, self.headers)[0])
        run = saved["id"]
        switched = dict(snap, tab="fields", plan=dict(plan, focus=0))
        brief = self.post("brief", run, snapshot=switched)["brief"]
        self.assertIn("1.2500", brief)
        self.assertNotIn(plan["digest"], brief)
        for other in (self.snapshot, dict(snap, model="knn"), dict(snap, plan=dict(plan, chosen=[1])),
                      dict(snap, plan=dict(plan, digest="b"*64))):
            self.assertNotIn("RMSE", self.post("brief", run, snapshot=other)["brief"])
        self.app.complete = mock.Mock(return_value="收到")
        self.post("chat", run, snapshot=switched, attach=True, brief=brief, confirm=True, question="这组指标如何？")
        messages = self.app.complete.call_args.args[0]
        self.assertIn(brief, messages[-1]["content"])
        self.assertNotIn(plan["digest"], str(messages))

    def test_remote_confirmation_scope_and_rechecked_brief(self):
        complete = self.app.complete = mock.Mock(return_value="收到")
        self.app.provider = "mock"
        self.assertTrue(self.post("tree")["remote"])
        snap = self.snapshot
        chat = dict(snapshot=snap, question="共同问题")
        self.post("chat", status=422, **chat)
        self.post("chat", status=422, confirm=1, **chat)
        self.post("chat", status=422, confirm=True, attach=True, brief="伪造指标", **chat)
        complete.assert_not_called()
        parent = self.post("chat", confirm=True, **chat)["id"]
        branch = self.post("branch", parent, snapshot=snap, title="另建方案")["id"]
        self.post("chat", branch, confirm=True, snapshot=snap, question="平行实验")
        note = self.post("note", parent, snapshot=snap, question="仅限本地")["id"]
        brief = self.post("brief", note, snapshot=snap)["brief"]
        changed = dict(snap, plan=dict(self.plan, folds=4))
        self.post("chat", note, 422, snapshot=changed, attach=True, confirm=True, brief=brief, question="变更")
        self.post("chat", note, snapshot=snap, attach=True, confirm=True, brief=brief, question="下一步")
        self.assertEqual(complete.call_count, 3)
        prompts = complete.call_args.args[0]
        self.assertEqual(prompts[0]["role"], "system")
        self.assertEqual(prompts[1:], [
            {"role": "user", "content": "共同问题"}, {"role": "assistant", "content": "收到"},
            {"role": "user", "content": brief + "\n下一步"},
        ])

    def test_history_limit_preserves_recent_turn_pairs_only(self):
        parent = "root"
        for i in range(lab_chat.MAX_TURNS + 2):
            parent = self.app.store.add(parent, "chat", str(i), question=f"Q{i}", answer=f"A{i}",
                                        snapshot=self.snapshot)
        complete = self.app.complete = mock.Mock(return_value="收到")
        self.post("chat", parent, confirm=True, snapshot=self.snapshot, question="下一个问题")
        prompts = complete.call_args.args[0]
        self.assertEqual(len(prompts), 2 * lab_chat.MAX_TURNS + 2)
        self.assertEqual([p["content"] for p in prompts[1:3]], ["Q2", "A2"])
        self.assertEqual(prompts[-1]["content"], "下一个问题")

    def test_stale_tip_never_contacts_remote_model(self):
        note = self.post("note", snapshot=self.snapshot, question="第一条笔记")["id"]
        chat = self.post("chat", note, snapshot=self.snapshot, question="第二轮")["id"]
        complete = self.app.complete = mock.Mock(return_value="收到")
        payload = dict(confirm=True, question="下一轮", snapshot=self.snapshot)
        for stale in ("root", note):
            self.assertIn("刷新分支列表", self.post("chat", stale, 422, **payload)["error"])
        complete.assert_not_called()
        self.post("chat", chat, **payload)
        complete.assert_called_once()

    def test_remote_adapter_does_not_store_or_echo_credentials(self):
        marker = "sensitive-fixture"
        self.app.complete = lab_chat.deepseek(marker, "local-test")
        payload = dict(confirm=True, question="如何分组？", snapshot=self.snapshot)
        with mock.patch.object(lab_chat.http.client, "HTTPSConnection") as https:
            connection = https.return_value
            response = connection.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"choices":[{"message":{"content":"ok"}}]}'
            tip = self.post("chat", **payload)["id"]
            self.assertEqual(https.call_args.args[0], "api.deepseek.com")
            method, path, data, headers = connection.request.call_args.args
            self.assertEqual((method, path), ("POST", "/chat/completions"))
            self.assertEqual(headers["Authorization"], "Bearer " + marker)
            self.assertEqual(json.loads(data)["messages"][-1]["content"], payload["question"])
            self.assertNotIn(marker.encode(), data)
            response.status = 429
            self.assertNotIn(marker, self.post("chat", tip, 422, **payload)["error"])
            response.status = 200
            for fault in (OSError(marker), ValueError(marker)):
                connection.request.side_effect = fault
                self.assertNotIn(marker, self.post("chat", tip, 422, **payload)["error"])
            connection.request.side_effect = RuntimeError(marker)
            self.assertNotIn(marker, self.post("chat", tip, 500, **payload)["error"])
            self.assertEqual(https.call_count, 5)
            self.assertEqual(connection.close.call_count, https.call_count)
        state = self.post("tree")
        self.assertEqual(len(state["nodes"]), 2)
        self.assertEqual(state["nodes"][-1]["answer"], "ok")
        self.assertNotIn(marker, json.dumps(state))

    def test_run_selected_metrics_restore_and_confirmed_delete(self):
        branch = self.post("branch", title="实验 A", snapshot=self.snapshot)["id"]
        parallel = self.post("branch", title="实验 B", snapshot=self.snapshot)["id"]
        output = self.post("run", branch, payload=dict(source="demo", plan=self.plan))
        result = output["result"]
        self.assertEqual(result["meta"]["fits"], 6)
        self.assertEqual(len(result["files"]), 4)
        run = output["id"]
        snap = dict(self.snapshot, variant="K3", tab="pairs")
        target = next(r for r in result["summary"] if r["variant"] == "K3")
        with mock.patch.object(tg_http, "evaluate", side_effect=AssertionError), \
                mock.patch.object(lab_chat.http.client, "HTTPSConnection", side_effect=AssertionError):
            brief = self.post("brief", run, snapshot=snap)["brief"]
            self.assertIn(f"RMSE {target['rmse']:.2f} K", brief)
            self.assertNotIn("RMSE", self.post("brief", parallel, snapshot=snap)["brief"])
            self.assertNotIn("RMSE", self.post("brief", run, snapshot=dict(snap, source="paper"))["brief"])
            chat = self.post("chat", run, snapshot=snap, question="请解读指标")["id"]
            self.assertEqual(self.post("open", chat), {"snapshot": snap, "result": result})
            tree = self.post("tree")["nodes"]
            self.assertNotIn("files", json.dumps(tree))
            self.assertIn(f"{target['rmse']:.2f}", tree[-1]["answer"])
            edited = dict(snap, plan=dict(self.plan, split_seeds=[9]))
            draft = self.post("branch", chat, title="另一个种子", snapshot=edited)["id"]
            self.assertIsNone(self.post("open", draft)["result"])
            for target in (branch, run, chat):
                self.post("preview", target, 422)
                self.post("delete", target, 422, token="invalid")
            self.post("delete", draft, token=self.post("preview", draft)["token"])
            preview = self.post("preview", run)
            self.assertEqual((preview["count"], preview["files"], preview["runs"],
                              preview["chats"], preview["notes"]), (3, 4, 1, 1, 0))
            self.post("rename", branch, title="修改名称")
            self.post("delete", run, 422, token=preview["token"])
            self.assertEqual(self.post("open", run)["result"], result)
            self.post("delete", run, token=self.post("preview", run)["token"])
            self.post("open", chat, 422)
            self.assertEqual([r["id"] for r in self.post("tree")["nodes"]], ["root", parallel])
