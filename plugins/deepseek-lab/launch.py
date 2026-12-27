"""Run the Web profile with an ephemeral, checkout-local client bundle."""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 3080


def _launcher(dsh):
    path = Path(dsh).expanduser()
    resolved = path if path.is_file() and path.suffix.lower() in (".js", ".mjs") else shutil.which(str(dsh))
    if not resolved:
        raise SystemExit("未找到 dsh，请安装 Harness CLI 或用 --dsh 指定入口。")
    target = Path(resolved).resolve()
    if target.suffix.lower() in (".cmd", ".bat"):
        # npm's Windows shim can be global or in node_modules/.bin. Avoid cmd.exe.
        roots = (target.parent / "node_modules", target.parent.parent)
        target = next((p / "@deepseek-ai/dsh/lib/bin.js" for p in roots
                       if (p / "@deepseek-ai/dsh/lib/bin.js").is_file()), None)
        if target is None:
            raise SystemExit("找不到 npm 入口，请用 --dsh 指定 dsh.exe 或 @deepseek-ai/dsh/lib/bin.js。")
    if target.suffix.lower() in (".js", ".mjs"):
        node = shutil.which("node")
        if not node:
            raise SystemExit("运行 DSH JavaScript 入口需要 Node.js。")
        return [node, str(target)]
    return [str(target)]


def run(dsh="dsh", no_open=False):
    """Launch one local Harness Web process. The caller owns the ML Bench server."""
    command = _launcher(dsh)
    try:
        with socket.socket() as probe:
            probe.bind((HOST, PORT))
    except OSError as exc:
        raise SystemExit(f"Harness 需要本机 {PORT} 端口，请先关闭占用该端口的服务。") from exc
    with tempfile.TemporaryDirectory(prefix="mlbench-dsh-") as directory:
        # Absolute module paths are resolved by DSH relative to their own manifest.
        # JSON quoting makes paths with spaces, backslashes and Unicode safe in YAML.
        entry = json.dumps(str(HERE / "index.js"), ensure_ascii=False)
        patch = Path(directory) / "lab.yml"
        patch.write_text("- insert:\n    - id: ml-bench-lab\n      name: " + entry + "\n", encoding="utf-8")
        command.extend(["web", "--patch", str(patch), "--host", HOST, "--port", str(PORT)])
        if no_open:
            command.append("--no-open")
        print("请使用 Harness 提供的本机入口，在左侧菜单打开 ML Bench。", flush=True)
        # The Python server alone uses the experiment provider's credential.
        environment = dict(os.environ)
        environment.pop("ML_BENCH_API_KEY", None)
        with subprocess.Popen(command, env=environment) as child:
            try:
                return child.wait()
            except KeyboardInterrupt:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                return 130
