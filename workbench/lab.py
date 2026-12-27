"""Loopback-only experimental workbench. The old preview server stays stateless."""
from __future__ import annotations

import base64
from http.server import ThreadingHTTPServer
import importlib.metadata
import json
import math
from pathlib import Path
import secrets

from frontend import server as preview
from . import lab_chat, tg_http, tg_study
from .lab_store import LabStore

STATIC = {
    "/bench-v5.css", "/bench-v5.js", "/bench-v5-worker.js",
    "/bench-v5-toy-50.js", "/bench-v5-toy-60.js", "/bench-v5-toy-70.js",
    "/tg-plan.js", "/tg-canvas.css", "/tg-canvas.js",
}
SHELL = {"/lab.js", "/lab.css", "/lab-tree.js", "/lab-compare.js", "/lab-compare.css"}
ADAPTERS = ("lab-network.js", "lab-tables.js", "lab-bridge.js")
SHELL.update("/" + name for name in ADAPTERS)
# Only the browser training endpoint accepts model weights. The smaller limit
# on the original Tg, conversation and deletion routes stays in place.
MAX_RECORD = 5 * 1024 * 1024
HOST = "127.0.0.1"
DSH = "http://127.0.0.1:3080"


def require(condition, reason="请求格式不正确。"):
    if not condition:
        raise ValueError(reason)


def text(value, length=80):
    require(type(value) is str and 0 < len(value.strip()) <= length, f"请输入 1–{length} 个字符。")
    return value.strip()


def adapter(canvas):
    if canvas in ("network", "architecture"):
        from . import lab_network
        return lab_network
    if canvas in ("regression", "quick"):
        from . import lab_tables
        return lab_tables
    raise ValueError("未知的画布类型。")


def snapshot(data):
    require(type(data) is dict)
    if "canvas" in data:
        require(set(data) == {"canvas", "source", "plan", "model", "variant", "tab"})
        require(type(data["plan"]) is dict)
        for key in ("canvas", "source", "model", "variant", "tab"):
            text(data[key])
        return adapter(data["canvas"]).snapshot(data)
    # Absence of a discriminator is the original Tg format. Keep old trees readable.
    require(set(data) == {"source", "plan", "model", "variant", "tab"})
    require(data["source"] in ("demo", "paper") and data["tab"] in ("build", "results", "pairs"))
    plan = tg_study.validate(data["plan"])
    require(data["model"] in plan["models"] and data["variant"] in tg_study._variants(plan),
            "所选模型或方案不在当前计划中，请重新选择。")
    return data


class Lab:
    def __init__(self, directory, *, complete=None, provider="本地规则"):
        self.store = LabStore(Path(directory))
        self.complete = complete
        self.provider = provider

    def dispatch(self, req):
        require(type(req) is dict)
        op = req.get("op")
        db = self.store
        if op == "tree":
            return dict(nodes=db.tree(), provider=self.provider, remote=self.complete is not None,
                        turns=lab_chat.MAX_TURNS)
        node_id = text(req.get("id"))
        if op == "rename":
            db.rename(node_id, text(req.get("title")))
            return {}
        if op == "preview":
            return db.preview(node_id)
        if op == "delete":
            db.delete(node_id, text(req.get("token")))
            return {}
        path = db.path(node_id)
        if op == "open":
            snap = path[-1]["snapshot"]
            run = lab_chat.nearest_run(path, snap) if snap else None
            response = dict(snapshot=snap or None, result=db.get(run["id"])["result"] if run else None)
            if not run and snap.get("canvas") == "network" and snap["plan"].get("start"):
                # Restore a fine-tuning draft only from an ancestor, never
                # from a sibling that happens to share a network topology.
                key = snap["plan"]["start"]["fingerprint"]
                for item in reversed(path):
                    if key in item.get("meta", {}).get("weightKeys", []):
                        response["ancestor"] = db.get(item["id"])["result"]
                        break
            return response
        if op == "run":
            return self.run(node_id, req.get("payload"), path)
        snap = snapshot(req.get("snapshot"))
        if op == "record":
            require(set(req) == {"op", "id", "snapshot", "output"})
            require(snap.get("canvas") in ("network", "regression", "quick"),
                    "请从可运行的画布保存实验。")
            title, result = adapter(snap["canvas"]).evaluate(snap, req["output"])
            return self.archive(path, snap, result, title)
        if op == "branch":
            return dict(id=db.add(node_id, "branch", text(req.get("title")), snapshot=snap))
        run = lab_chat.nearest_run(path, snap)
        if op == "brief":
            return dict(brief=lab_chat.brief(snap, run))
        require(op in ("note", "chat"))
        question = text(req.get("question"), 3000)
        title = " ".join(question.split())[:48]
        if op == "note":
            return dict(id=db.add(node_id, "note", title, question=question, snapshot=snap))
        # Never take a pasted summary as the source of recorded metrics.
        context = lab_chat.brief(snap, run) if req.get("attach") is True else ""
        if self.complete:
            require(req.get("confirm") is True, "请确认发送至所选模型。")
            if context:
                require(context == req.get("brief"), "摘要已变化，请重新预览。")
            db.assert_tip(node_id)
            answer = self.complete(lab_chat.messages(path, question, context))
        else:
            answer = lab_chat.local_reply(question, snap, run)
        prompt = context + "\n" + question if context else question
        return dict(id=db.add(node_id, "chat", title, question=prompt, answer=answer,
                              snapshot=snap, provider=self.provider))

    def archive(self, path, snap, result, title):
        row = lab_chat.selected(result, snap)
        require(row is not None, "找不到所选实验的结果。")
        for key in ("rmse", "mae", "r2"):
            value = row.get(key)
            if key != "rmse" and value is None:
                continue
            require(type(value) in (int, float) and math.isfinite(value)
                    and (key == "r2" or value >= 0), "实验指标无效。")
        for item in reversed(path):
            if item["kind"] in ("run", "branch"):
                if item["kind"] == "branch":
                    title = item["title"]
                break
        ref = self.store.add(path[-1]["id"], "run", title, snapshot=snap, result=result)
        return dict(id=ref, result=result)

    def run(self, parent, data, path=None):
        require(type(data) is dict and data.get("source") in ("demo", "paper"))
        paper = data["source"] == "paper"
        require(set(data) == ({"plan", "source", "workbook"} if paper else {"plan", "source"}))
        plan = tg_study.validate(data["plan"])
        workbook = base64.b64decode(data["workbook"], validate=True) if paper else None
        if not tg_http.RUNNING.acquire(blocking=False):
            raise ValueError("已有一轮实验正在运行，请稍后重试。")
        try:
            result = tg_http.evaluate(plan, workbook)
            model = "gbr" if "gbr" in plan["models"] else plan["models"][0]
            variant = "M1-Test" if "M1-Test" in plan["groups"] and not any(k != 19 for k in plan["k"]) else "M2"
            snap = dict(plan=plan, source=data["source"], model=model, variant=variant, tab="results")
            row = lab_chat.selected(result, snap)
            title = f"{lab_chat.MODEL_NAMES[model]} · {row['n_features']} 列"
            return self.archive(path or self.store.path(parent), snap, result, title)
        finally:
            tg_http.RUNNING.release()


def make_server(lab, port=8772, harness=False):
    nonce = secrets.token_hex(32)
    parents = "'self'" + (" " + DSH if harness else "")
    html = (preview.FRONTEND / "lab.html").read_text("utf-8").replace("__LAB_NONCE__", nonce).encode()
    # Load the integration only in the lab. Static V5 and the legacy server
    # keep their existing standalone entry points without new dependencies.
    scripts = "".join(f'<script src="{name}"></script>' for name in ADAPTERS)
    canvas = (preview.FRONTEND / "bench-v5.html").read_bytes().replace(
        b"</body>", scripts.encode() + b"</body>")
    headers = {"Cache-Control": "no-store"}

    class Handler(preview.Handler):
        def send_header(self, keyword, value):
            if keyword.lower() == "content-security-policy" and self.path in ("/", "/lab", "/bench-v5"):
                value = value.replace("frame-ancestors 'none'", "frame-ancestors " + parents)
                value += "; frame-src 'self'; form-action 'none'"
            super().send_header(keyword, value)

        def valid(self):
            return self.headers.get_all("Host", []) == [f"{HOST}:{self.server.server_port}"]

        def do_GET(self):
            if not self.valid():
                return self._reject(403, {"error": "仅允许本机地址。"})
            if self.path in ("/", "/lab"):
                return self._send(200, html, "text/html; charset=utf-8", headers)
            if self.path == "/bench-v5":
                return self._send(200, canvas, "text/html; charset=utf-8", headers)
            if self.path == "/bench-mark.svg":
                return self._send(200, (preview.FRONTEND / "bench-mark.svg").read_bytes(),
                                  "image/svg+xml", headers)
            if self.path in SHELL:
                mime = "text/css" if self.path.endswith(".css") else "text/javascript"
                return self._send(200, (preview.FRONTEND / self.path[1:]).read_bytes(),
                                  mime + "; charset=utf-8", headers)
            if self.path == "/api/tg/config":
                return tg_http.serve(self)
            if self.path in STATIC:
                return super().do_GET()
            self._reject(404, {"error": "没有这个入口。"})

        def do_POST(self):
            self.close_connection = True
            if not self.valid():
                return tg_http._reply(self, 403, {"error": "仅允许本机地址。"})
            if self.path == "/api/tg/export":
                return tg_http.serve(self)
            recording = self.path == "/api/lab/record"
            if not recording and self.path != "/api/lab":
                return tg_http._reply(self, 404, {"error": "没有这个入口。"})
            if (self.headers.get_all("Origin", []) != ["http://" + self.headers["Host"]]
                    or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin")
                    or self.headers.get_all("X-ML-Bench", []) != [nonce]):
                return tg_http._reply(self, 403, {"error": "请刷新本机工作台后重试。"})
            if self.headers.get_content_type() != "application/json" or self.headers.get_all("Transfer-Encoding"):
                return tg_http._reply(self, 415, {"error": "只接受 JSON。"})
            lengths = self.headers.get_all("Content-Length", [])
            try:
                size = int(lengths[0]) if len(lengths) == 1 else 0
                if not 0 < size <= (MAX_RECORD if recording else tg_http.MAX_BODY):
                    return tg_http._reply(self, 413, {"error": "请求过大或缺少长度。"})
                self.connection.settimeout(20)
                request = json.loads(self.rfile.read(size))
                require(type(request) is dict and (request.get("op") == "record") == recording)
                value = lab.dispatch(request)
                return tg_http._reply(self, 200, value)
            except (UnicodeError, TypeError, RecursionError, json.JSONDecodeError, KeyError,
                    OverflowError, IndexError, AttributeError):
                return tg_http._reply(self, 400, {"error": "请求格式不正确。"})
            except ValueError as exc:
                return tg_http._reply(self, 422, {"error": str(exc)})
            except (ImportError, importlib.metadata.PackageNotFoundError):
                return tg_http._reply(self, 503, {"error": "请安装 requirements-tg.txt 中的依赖。"})
            except ConnectionError:
                return
            except Exception:
                return tg_http._reply(self, 500, {"error": "保存或计算失败，请检查目录权限和依赖版本。"})

    return ThreadingHTTPServer((HOST, port), Handler)
