"""Start ML Bench's experiment tree locally or inside DeepSeek Harness Web."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import runpy
import threading
import webbrowser

from workbench.lab import HOST, Lab, make_server
from workbench.lab_chat import deepseek

ROOT = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description="ML Bench 分支实验工作台")
    p.add_argument("--workspace", type=Path, default=Path.home()/".ml-bench"/"default",
                   help="存放实验树的本机目录，同一目录共享同一棵树")
    p.add_argument("--port", type=int, default=8772)
    p.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    p.add_argument("--harness", action="store_true", help="使用 DeepSeek Harness Web 临时插件")
    p.add_argument("--allow-harness-frame", action="store_true", help="仅供单独启动已安装插件的 Harness 使用")
    p.add_argument("--dsh", default="dsh", help="Harness CLI 可执行文件路径")
    p.add_argument("--ai", choices=["local", "deepseek"], default="local")
    p.add_argument("--model", choices=["deepseek-flash", "deepseek-v4-pro"], default="deepseek-flash")
    args = p.parse_args()
    framed = args.harness or args.allow_harness_frame
    if not 1 <= args.port <= 65535 or (framed and args.port != 8772):
        p.error("请指定有效的端口。插件模式固定使用 8772。")
    key = os.environ.pop("ML_BENCH_API_KEY", "").strip()
    options = {}
    if args.ai == "deepseek":
        if not key:
            p.error("请设置 ML_BENCH_API_KEY 或不传 --ai deepseek 使用本地规则。")
        options = dict(complete=deepseek(key, args.model), provider=args.model)
    lab = Lab(args.workspace.expanduser(), **options)
    with make_server(lab, args.port, framed) as http:
        url = f"http://{HOST}:{http.server_port}/lab"
        print(f"ML Bench · {lab.provider} · {url} （Ctrl+C 退出）", flush=True)
        if args.harness:
            launch = runpy.run_path(str(ROOT/"plugins"/"deepseek-lab"/"launch.py"))["run"]
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                return launch(dsh=args.dsh, no_open=args.no_open)
            finally:
                http.shutdown()
                thread.join()
        if not args.no_open:
            webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except OSError as exc:
        raise SystemExit(f"无法启动，请检查端口和目录权限。{exc}") from None
