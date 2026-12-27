"""Loopback adapter for the Tg experiment. No server-side file paths or saved requests."""
from __future__ import annotations

import argparse
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.metadata
import json
from pathlib import Path
import threading

from . import tg_bundle, tg_report, tg_study

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
MAX_BODY = 80 * 1024  # Original 31,551-byte XLSX as base64, plus bounded JSON.
RUNNING = threading.Lock()
RESOURCES = {
    "/tg": ("tg.html", "text/html; charset=utf-8"),
    "/tg.js": ("tg.js", "text/javascript; charset=utf-8"),
    "/tg.css": ("tg.css", "text/css; charset=utf-8"),
}
ACTIONS = ("/api/tg/run", "/api/tg/export")


def config():
    packages = ("numpy", "scipy", "scikit-learn", "threadpoolctl", "joblib", "openpyxl")
    versions = {}
    for package in packages:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return dict(enabled=True, default=tg_study.default_plan(), columns=tg_study.COLUMNS,
                maxFits=tg_study.MAX_FITS, versions=versions, sha256=tg_study.EXPECTED)


def evaluate(plan, workbook):
    result = tg_study.run(plan, workbook)
    tg_study.verify(result, workbook)
    summary, paired = tg_report.tables(result)
    assets = tg_report.files(result)
    return dict(meta=result["meta"], summary=summary, paired=paired, scores=result["scores"],
                # Do not send row IDs, test values or predictions to the browser.
                selections=[s["selections"] for s in result["folds"]],
                files={k: base64.b64encode(v).decode("ascii") for k, v in assets.items()})


def _reply(req, status, value, mime="application/json; charset=utf-8"):
    data = value if isinstance(value, bytes) else tg_bundle.encode(value)
    req.close_connection = True
    req.send_response(status)
    for name, content in {
        "Content-Type": mime, "Content-Length": str(len(data)), "Cache-Control": "no-store",
        "Connection": "close", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                                   "base-uri 'none'; img-src 'self' blob:",
    }.items():
        req.send_header(name, content)
    req.end_headers()
    req.wfile.write(data)


def serve(req):
    """Route exactly the study endpoints in either standalone or opt-in V5 mode."""
    def error(status, text):
        _reply(req, status, {"error": text})

    post = req.command == "POST"
    hosts = req.headers.get_all("Host", [])
    origins = req.headers.get_all("Origin", [])
    port = req.server.server_port
    if (len(hosts) != 1 or hosts[0] not in (f"localhost:{port}", f"127.0.0.1:{port}")
            or (post or origins) and origins != ["http://" + hosts[0]]
            or req.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin")):
        return error(403, "仅接受本机同源请求。")
    if req.command == "GET":
        if req.path == "/api/tg/config":
            return _reply(req, 200, config())
        if req.path in RESOURCES:
            name, mime = RESOURCES[req.path]
            return _reply(req, 200, (FRONTEND / name).read_bytes(), mime)
    if not post or req.path not in ACTIONS:
        return error(404, "找不到该入口。")
    if req.headers.get_content_type() != "application/json" or req.headers.get_all("Transfer-Encoding"):
        return error(415, "请发送 JSON。")
    lengths = req.headers.get_all("Content-Length", [])
    try:
        size = int(lengths[0]) if len(lengths) == 1 else 0
        if not 0 < size <= MAX_BODY:
            return error(413, "请求过大或缺少长度。")
        req.connection.settimeout(15)
        obj = json.loads(req.rfile.read(size))
        if type(obj) is not dict or obj.get("source") not in ("paper", "demo"):
            raise ValueError("请选择数据来源。")
        export = req.path == "/api/tg/export"
        paper = obj["source"] == "paper"
        if set(obj) != ({"plan", "source", "workbook"} if paper and not export else {"plan", "source"}):
            raise ValueError("缺少原始工作簿或包含多余的字段。")
        plan = tg_study.validate(obj["plan"])
        if export:
            return _reply(req, 200, tg_bundle.package(plan, obj["source"]), "application/zip")
        workbook = base64.b64decode(obj["workbook"], validate=True) if paper else None
        if not RUNNING.acquire(blocking=False):
            return error(409, "本机已有一轮实验正在运行，请稍后再试。")
        try:
            result = evaluate(plan, workbook)
        finally:
            RUNNING.release()
        return _reply(req, 200, result)
    except (json.JSONDecodeError, UnicodeError, TypeError, RecursionError):
        return error(400, "请求格式无效。")
    except ValueError as exc:
        return error(422, str(exc))
    except (ImportError, importlib.metadata.PackageNotFoundError):
        return error(503, "请先安装 Tg 实验依赖，或导出代码包后运行。")
    except TimeoutError:
        return error(408, "读取请求超时。")
    except ConnectionError:
        return
    except Exception:
        # A backend error must not expose local paths or workbook contents.
        return error(500, "本机计算失败。请核对依赖版本或下载代码包在终端检查。")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.path = "/tg"
        serve(self)

    do_POST = serve


def main():
    parser = argparse.ArgumentParser(description="ML Bench · Tg 消融实验")
    parser.add_argument("--port", type=int, default=8771)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"ML Bench · 在浏览器打开 http://127.0.0.1:{server.server_port}/tg", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
