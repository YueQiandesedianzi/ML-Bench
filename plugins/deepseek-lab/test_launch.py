"""Check the CLI hand-off with a stub process, including Windows npm shims."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

import launch


class LaunchTests(unittest.TestCase):
    def test_temporary_overlay_and_key_isolation(self):
        def start(command, env):
            self.assertEqual(command[:3], ["dsh", "web", "--patch"])
            self.assertEqual(command[4:], ["--host", "127.0.0.1", "--port", "3080", "--no-open"])
            self.assertNotIn("ML_BENCH_API_KEY", env)
            self.assertEqual(env["DSH_HOME"], "isolated")
            self.overlay = Path(command[3])
            entry = self.overlay.read_text(encoding="utf-8").split("name: ", 1)[1]
            self.assertEqual(Path(json.loads(entry)), launch.HERE / "index.js")
            process = MagicMock()
            process.__enter__.return_value.wait.return_value = 0
            return process

        with patch.object(launch, "_launcher", return_value=["dsh"]), \
             patch.object(launch.socket, "socket"), \
             patch.object(launch.subprocess, "Popen", side_effect=start), \
             patch.dict(os.environ, ML_BENCH_API_KEY="example", DSH_HOME="isolated"):
            self.assertEqual(launch.run(no_open=True), 0)
            self.assertFalse(self.overlay.exists())
            self.assertEqual(os.environ["ML_BENCH_API_KEY"], "example")

    def test_windows_shim_resolves_to_node_arguments(self):
        with TemporaryDirectory(prefix="ML Bench ") as folder:
            modules = Path(folder) / "node_modules"
            script = modules / "@deepseek-ai/dsh/lib/bin.js"
            script.parent.mkdir(parents=True)
            script.touch()
            for shim in (Path(folder) / "dsh.cmd", modules / ".bin/dsh.cmd"):
                with patch.object(launch.shutil, "which", side_effect=[str(shim), "node"]):
                    self.assertEqual(launch._launcher("dsh"), ["node", str(script.resolve())])


if __name__ == "__main__":
    unittest.main()
