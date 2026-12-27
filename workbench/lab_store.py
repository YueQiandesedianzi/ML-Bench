"""One local experiment tree per directory. No imported file paths are managed here."""
from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import uuid4
import zlib


_COLUMNS = """n.id, n.parent, n.kind, n.title, n.created, n.question, n.answer,
              n.provider, n.snapshot, n.report, n.file_count AS fileCount"""
# A run owns its draft only when every step back to that draft is exclusive.
# Stop at earlier runs, forks, and the first branch. A single query also gives
# preview a consistent snapshot while another browser is appending a turn.
_DELETE_SCOPE = """
    WITH RECURSIVE exclusive(id, parent, kind) AS (
        SELECT id, parent, kind FROM nodes WHERE id = :target AND kind = 'run'
        UNION ALL
        SELECT n.id, n.parent, n.kind FROM nodes n JOIN exclusive e ON n.id = e.parent
        WHERE e.kind != 'branch' AND n.kind IN ('chat', 'note', 'branch')
          AND NOT EXISTS (SELECT 1 FROM nodes sibling WHERE sibling.parent = n.id AND sibling.id != e.id)
    ), affected(id) AS (
        SELECT COALESCE((SELECT id FROM exclusive WHERE kind = 'branch'), :target)
        UNION ALL
        SELECT n.id FROM nodes n JOIN affected a ON n.parent = a.id
    )
    SELECT n.id, n.parent, n.kind, n.title, n.file_count FROM nodes n
    JOIN affected a ON n.id = a.id ORDER BY n.seq
"""


def _json(value):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (TypeError, RecursionError, ValueError) as exc:
        raise ValueError("节点内容无法保存为 JSON。") from exc


def _required(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("节点标识或名称不能为空。")
    return value


def _now():
    return datetime.now(timezone.utc).isoformat()


def _node(row):
    node = dict(row)
    node["snapshot"] = json.loads(node["snapshot"])
    report = node.pop("report")
    node["hasResult"] = report is not None
    if report is not None:
        node.update(json.loads(report))
    if "payload" in node:
        payload = node.pop("payload")
        node["result"] = None if payload is None else {
            **json.loads(report), **json.loads(zlib.decompress(payload))}
    return node


class LabStore:
    """Short transactions and per-request connections for the threaded HTTP server."""

    def __init__(self, directory: Path):
        directory = Path(directory)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.database = directory / "lab.sqlite3"
        if self.database.is_symlink():
            raise ValueError("工作区数据库不能是符号链接。")
        self.database.touch(mode=0o600, exist_ok=True)
        with self._connection(write=True) as db:
            # Never cascade from parent to child: only confirmed nodes may go.
            db.execute("""CREATE TABLE IF NOT EXISTS nodes (
                seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, parent TEXT REFERENCES nodes(id),
                kind TEXT NOT NULL, title TEXT NOT NULL, created TEXT NOT NULL,
                question TEXT NOT NULL DEFAULT '', answer TEXT NOT NULL DEFAULT '',
                provider TEXT NOT NULL DEFAULT '', snapshot TEXT NOT NULL DEFAULT '{}',
                report TEXT, file_count INTEGER NOT NULL DEFAULT 0)""")
            db.execute("CREATE INDEX IF NOT EXISTS by_parent ON nodes(parent)")
            # Keep large files away from tree/path scans. Each payload belongs
            # to exactly one node, even if two runs produce identical files.
            db.execute("""CREATE TABLE IF NOT EXISTS results (
                owner TEXT PRIMARY KEY REFERENCES nodes(id) ON DELETE CASCADE,
                payload BLOB NOT NULL)""")
            db.execute("""INSERT OR IGNORE INTO nodes (id, kind, title, created)
                          VALUES ('root', 'root', '初始方案', ?)""", (_now(),))

    @contextmanager
    def _connection(self, write=False):
        with closing(sqlite3.connect(self.database, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA secure_delete = ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def tree(self):
        with self._connection() as db:
            return [_node(r) for r in db.execute(f"SELECT {_COLUMNS} FROM nodes n ORDER BY n.seq")]

    def get(self, node_id):
        with self._connection() as db:
            row = db.execute(f"""SELECT {_COLUMNS}, r.payload FROM nodes n
                LEFT JOIN results r ON n.id = r.owner WHERE n.id = ?""", (_required(node_id),)).fetchone()
            if row is None:
                raise ValueError("节点不存在或已删除。")
            return _node(row)

    def path(self, node_id):
        """Read only this lineage, excluding parallel conversations and files."""
        with self._connection() as db:
            rows = db.execute(f"""WITH RECURSIVE lineage(id, parent) AS (
                    SELECT id, parent FROM nodes WHERE id = ?
                    UNION ALL
                    SELECT n.id, n.parent FROM nodes n JOIN lineage child ON n.id = child.parent
                ) SELECT {_COLUMNS} FROM nodes n JOIN lineage p ON n.id = p.id ORDER BY n.seq""",
                              (_required(node_id),))
            path = [_node(r) for r in rows]
            if not path:
                raise ValueError("节点不存在或已删除。")
            return path

    @staticmethod
    def _check_parent(db, parent, *, require_tip):
        row = db.execute("""SELECT EXISTS (
                SELECT 1 FROM nodes c WHERE c.parent = p.id AND c.kind IN ('chat', 'note')
            ) FROM nodes p WHERE p.id = ?""", (_required(parent),)).fetchone()
        if row is None:
            raise ValueError("上级节点已删除，无法继续保存。")
        if require_tip and row[0]:
            raise ValueError("当前节点已有后续对话或笔记，请刷新分支列表后重试。")

    def assert_tip(self, node_id):
        """Preflight before contacting the model. Recheck on save after the network call."""
        with self._connection() as db:
            self._check_parent(db, node_id, require_tip=True)

    def add(self, parent, kind, title, *, question="", answer="", provider="", snapshot=None, result=None):
        if kind not in ("branch", "chat", "run", "note"):
            raise ValueError("不支持的节点类型。")
        if not all(isinstance(s, str) for s in (question, answer, provider)):
            raise ValueError("对话内容必须是文本。")
        snapshot = {} if snapshot is None else snapshot
        if not isinstance(snapshot, dict) or "workbook" in snapshot:
            raise ValueError("节点仅保存画布配置。")
        report, payload, count = None, None, 0
        if result is not None:
            if kind != "run" or not isinstance(result, dict) or {"workbook", "oof", "fold_for_row"} & result.keys():
                raise ValueError("仅实验节点可保存汇总结果。")
            files = result.get("files", {})
            if not isinstance(files, dict) or not all(isinstance(v, str) for v in files.values()):
                raise ValueError("实验文件格式无效。")
            count = len(files)
            report = _json({k: result[k] for k in ("summary", "meta") if k in result})
            body = {k: v for k, v in result.items() if k not in ("summary", "meta")}
            payload = zlib.compress(_json(body).encode("utf-8"))
        node_id = uuid4().hex
        with self._connection(write=True) as db:
            self._check_parent(db, parent, require_tip=kind in ("chat", "note"))
            db.execute("""INSERT INTO nodes
                (id, parent, kind, title, created, question, answer, provider, snapshot, report, file_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                       (node_id, parent, kind, _required(title).strip(), _now(), question, answer,
                        provider, _json(snapshot), report, count))
            if payload is not None:
                db.execute("INSERT INTO results VALUES (?, ?)", (node_id, payload))
        return node_id

    def rename(self, node_id, title):
        with self._connection(write=True) as db:
            if not db.execute("UPDATE nodes SET title = ? WHERE id = ?",
                              (_required(title).strip(), _required(node_id))).rowcount:
                raise ValueError("节点不存在或已删除。")

    @staticmethod
    def _deletion(db, node_id):
        if node_id == "root":
            raise ValueError("不能删除初始节点。")
        rows = [dict(r) for r in db.execute(_DELETE_SCOPE, {"target": _required(node_id)})]
        if not rows:
            raise ValueError("节点不存在或已删除。")
        if rows[0]["kind"] not in ("run", "branch"):
            raise ValueError("只能删除末端实验或尚未运行的分支草稿。")
        for previous, row in zip(rows, rows[1:]):
            if row["kind"] in ("run", "branch") and row["id"] != node_id:
                raise ValueError("还有后续实验或分支，请先处理末端方案。")
            if row["parent"] != previous["id"]:
                raise ValueError("仍有并行对话，不能连带删除。")
        kinds = [r["kind"] for r in rows]
        preview = dict(count=len(rows), files=sum(r["file_count"] for r in rows),
                       runs=kinds.count("run"), chats=kinds.count("chat"), notes=kinds.count("note"),
                       token=sha256(_json(rows).encode("utf-8")).hexdigest())
        return preview, rows

    def preview(self, node_id):
        with self._connection() as db:
            return self._deletion(db, node_id)[0]

    def delete(self, node_id, token):
        # Revalidate inside the same write transaction. A concurrent run is
        # either visible to this check or prevented from adding an orphan.
        with self._connection(write=True) as db:
            preview, rows = self._deletion(db, node_id)
            if preview["token"] != token:
                raise ValueError("分支内容已变化，请重新确认删除范围。")
            # Delete leaves first, never a recursive cascade into unnamed nodes.
            db.executemany("DELETE FROM nodes WHERE id = ?", ((row["id"],) for row in reversed(rows)))
