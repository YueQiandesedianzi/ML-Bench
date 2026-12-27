"""Branch isolation, persistence and deletion using only synthetic inputs."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase, mock

from workbench.lab_store import LabStore


def report():
    return dict(meta=dict(source="synthetic", fits=6),
                summary=[dict(model="ridge", variant="M2", rmse=1.5)],
                paired=[dict(split_seed=0)], scores=[], selections=[],
                files={"summary.csv": "YSxiCg==", "report.html": "SGk="})


class LabStoreTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = LabStore(self.root / "实验甲")

    def test_reopen_snapshot_and_parallel_paths(self):
        s = self.store
        self.assertEqual(s.get("root")["title"], "初始方案")
        self.assertIsNone(s.get("root")["parent"])
        config = dict(plan=dict(folds=3, split_seeds=[0, 1]))
        result = report()
        base = s.add("root", "run", "基准", snapshot=config, result=result)
        a = s.add(base, "chat", "为什么", question="模型为什么不同？", answer="只改变一个参数。", provider="local")
        b = s.add(base, "branch", "平行")
        note = s.add(a, "note", "下一步")
        result["files"].clear()
        config["plan"]["folds"] = 8
        s = LabStore(s.database.parent)
        s.rename(note, "试试其他特征")
        self.assertEqual(s.get(note)["title"], "试试其他特征")
        self.assertEqual(s.get(a)["provider"], "local")
        self.assertFalse(s.get(b)["hasResult"])
        self.assertIsNone(s.get(b)["result"])
        self.assertEqual(s.get(base)["result"], report())
        self.assertEqual(s.get(base)["snapshot"]["plan"]["folds"], 3)
        with mock.patch("workbench.lab_store.zlib.decompress", side_effect=AssertionError):
            tree = s.tree()
            self.assertEqual([n["id"] for n in tree], ["root", base, a, b, note])
            self.assertEqual(s.path(b), [tree[0], tree[1], tree[3]])
            self.assertEqual(s.path(note), [tree[0], tree[1], tree[2], tree[4]])
            self.assertTrue(tree[1]["hasResult"])
            self.assertEqual(tree[1]["summary"], report()["summary"])
            self.assertEqual(tree[1]["meta"], report()["meta"])
            self.assertEqual(tree[1]["fileCount"], 2)
            self.assertNotIn("result", tree[1])
            self.assertIsNotNone(datetime.fromisoformat(tree[1]["created"]).tzinfo)

    def test_only_an_exclusive_draft_its_run_and_tail_are_removed(self):
        s = self.store
        original = self.root / "original.csv"
        original.write_bytes(b"synthetic source")
        download = self.root / "summary.csv"
        download.write_bytes(b"downloaded copy")
        root_run = s.add("root", "run", "基准", result=report())
        branch = s.add(root_run, "branch", "消融")
        choice = s.add(branch, "chat", "消融", question="如何删列？", answer="单独比较。")
        config = s.add(choice, "note", "预设")
        run = s.add(config, "run", "少一列", result=report())
        note = s.add(run, "note", "复核")
        tail = s.add(note, "chat", "如何理解结果？")
        parallel = s.add(root_run, "run", "全量", result=report())
        other = LabStore(self.root / "实验乙")
        other_id = other.add("root", "run", "全量", result=report())
        before = [s.get(i) for i in ("root", root_run, parallel)]
        plan = s.preview(run)
        self.assertEqual((plan["count"], plan["files"], plan["chats"], plan["notes"], plan["runs"]),
                         (6, 2, 2, 2, 1))
        s.delete(run, plan["token"])
        self.assertEqual([s.get(n["id"]) for n in s.tree()], before)
        self.assertEqual(other.get(other_id)["result"], report())
        for node_id in (branch, choice, config, run, note, tail):
            for action in (s.get, s.path, s.preview, s.assert_tip):
                with self.assertRaises(ValueError):
                    action(node_id)
        with closing(sqlite3.connect(s.database)) as db:
            self.assertCountEqual([r[0] for r in db.execute("SELECT owner FROM results")], [root_run, parallel])
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(original.read_bytes(), b"synthetic source")
        self.assertEqual(download.read_bytes(), b"downloaded copy")

    def test_shared_prefix_stays_and_changed_scope_needs_confirmation(self):
        s = self.store
        branch = s.add("root", "branch", "准备")
        shared = s.add(branch, "chat", "共享的思路")
        plan = s.add(shared, "note", "参数")
        run = s.add(plan, "run", "方案 A", result=report())
        tail = s.add(run, "chat", "解释")
        original = s.preview(run)
        self.assertEqual(original["count"], 5)
        sibling = s.add(shared, "run", "方案 B", result=report())
        with self.assertRaises(ValueError):
            s.delete(run, original["token"])
        current = s.preview(run)
        self.assertEqual((current["count"], current["chats"], current["notes"]), (2, 1, 0))
        s.delete(run, current["token"])
        self.assertEqual([n["id"] for n in s.tree()], ["root", branch, shared, plan, sibling])
        self.assertEqual(s.get(sibling)["result"], report())
        with self.assertRaises(ValueError):
            s.get(tail)

    def test_nested_runs_branches_and_individual_chat_are_not_deletion_targets(self):
        s = self.store
        branch = s.add("root", "branch", "A")
        parent = s.add(branch, "run", "第一轮", result=report())
        chat = s.add(parent, "chat", "解释")
        note = s.add(chat, "note", "备注")
        old = s.preview(parent)
        child = s.add(note, "run", "第二轮", result=report())
        for target in (branch, parent, chat, note):
            with self.assertRaises(ValueError):
                s.preview(target)
            with self.assertRaises(ValueError):
                s.delete(target, old["token"])
        self.assertEqual(s.preview(child)["count"], 1)
        s.delete(child, s.preview(child)["token"])
        sub = s.add(note, "branch", "子方案")
        with self.assertRaises(ValueError):
            s.preview(parent)
        self.assertEqual(s.preview(sub)["runs"], 0)
        self.assertEqual(s.get(parent)["result"], report())

    def test_unrelated_writes_preserve_confirmation_but_rename_invalidates_it(self):
        s = self.store
        a = s.add("root", "branch", "A")
        b = s.add("root", "branch", "B")
        turn = s.add(a, "chat", "一次对话")
        first = s.preview(a)
        self.assertEqual((first["count"], first["chats"], first["runs"], first["files"]), (2, 1, 0, 0))
        with self.assertRaises(ValueError):
            s.delete(b, first["token"])
        s.rename(turn, "新名称")
        with self.assertRaises(ValueError):
            s.delete(a, first["token"])
        token = s.preview(a)["token"]
        other_window = LabStore(s.database.parent)
        other_window.add(b, "note", "无关改动")
        s.delete(a, token)
        self.assertEqual(len(s.tree()), 3)

    def test_losing_sibling_cannot_silently_expand_deletion_scope(self):
        s = self.store
        branch = s.add("root", "branch", "准备")
        run = s.add(branch, "run", "方案")
        sibling = s.add(branch, "branch", "并行尝试")
        plan = s.preview(run)
        self.assertEqual(plan["count"], 1)
        s.delete(sibling, s.preview(sibling)["token"])
        with self.assertRaises(ValueError):
            s.delete(run, plan["token"])
        self.assertEqual(s.preview(run)["count"], 2)
        self.assertEqual(s.get(branch)["title"], "准备")

    def test_simultaneous_chat_and_note_on_same_tip_cannot_hide_a_turn(self):
        s = self.store
        parent = s.add("root", "run", "A")
        barrier = Barrier(2)

        def append(kind):
            barrier.wait(timeout=10)
            try:
                return s.add(parent, kind, "新记录")
            except ValueError as exc:
                self.assertIn("刷新分支列表", str(exc))
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            ids = list(pool.map(append, ("chat", "note")))
        self.assertEqual(ids.count(None), 1)
        self.assertEqual(len(s.tree()), 3)
        for kind in ("chat", "note"):
            with self.assertRaises(ValueError):
                s.add(parent, kind, "旧窗口")
        for kind in ("run", "branch", "branch", "run"):
            s.add(parent, kind, "平行方案")
        self.assertEqual(len(s.tree()), 7)

    def test_rollback_restores_tail_and_files(self):
        s = self.store
        a = s.add("root", "branch", "A")
        run = s.add(a, "run", "B", result=report())
        s.add(run, "note", "尾注")
        previous = s.tree()
        with closing(sqlite3.connect(s.database)) as db:
            db.execute("""CREATE TRIGGER stop_deletion AFTER DELETE ON results
                          BEGIN SELECT RAISE(ABORT, 'forced failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            s.delete(run, s.preview(run)["token"])
        self.assertEqual(s.tree(), previous)
        self.assertEqual(s.get(run)["result"], report())

    def test_delete_racing_with_a_run_cannot_silently_lose_new_results(self):
        s = self.store
        parent = s.add("root", "branch", "A")
        token = s.preview(parent)["token"]
        barrier = Barrier(2)

        def write(action, *args, **kwargs):
            barrier.wait(timeout=10)
            try:
                return True, action(*args, **kwargs)
            except ValueError:
                return False, None

        with ThreadPoolExecutor(max_workers=2) as pool:
            append = pool.submit(write, s.add, parent, "run", "新结果", result=report())
            remove = pool.submit(write, s.delete, parent, token)
        added, run = append.result()
        self.assertNotEqual(added, remove.result()[0])
        if added:
            self.assertEqual(s.get(run)["result"], report())
            self.assertEqual(s.preview(run)["count"], 2)
        else:
            self.assertEqual([n["id"] for n in s.tree()], ["root"])

    def test_bad_requests_leave_root_alone(self):
        s = self.store
        for args, kwargs in [
            (("unknown", "branch", "A"), {}), (("root", "root", "A"), {}),
            (("root", "branch", " "), {}), (("root", "note", "A"), dict(question={})),
            (("root", "run", "A"), dict(snapshot={"workbook": "no"})),
            (("root", "run", "A"), dict(result={"oof": []})),
            (("root", "run", "A"), dict(result={"files": ["path"]})),
            (("root", "run", "A"), dict(result={"summary": [float("nan")]})),
        ]:
            with self.subTest(args=args, kwargs=kwargs), self.assertRaises(ValueError):
                s.add(*args, **kwargs)
        for action, args in [(s.preview, ("root",)), (s.delete, ("root", "")),
                             (s.rename, ("unknown", "A")), (s.get, ("' OR 1=1",))]:
            with self.assertRaises(ValueError):
                action(*args)
        self.assertEqual(len(s.tree()), 1)
