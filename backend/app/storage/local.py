"""Single-user SQLite records and locally owned files."""

import json
import os
import sqlite3
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid5
from .chat import ChatStore, begin_turn, create_tables


class Conflict(ValueError):
    pass


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.chat = ChatStore(self)

    @contextmanager
    def transaction(self):
        self.root.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.root / "workbench.sqlite3", timeout=10)
        try:
            db.execute(
                "CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, body TEXT, PRIMARY KEY(kind,id))"
            )
            db.execute("CREATE TABLE IF NOT EXISTS runs (request TEXT PRIMARY KEY, digest TEXT, id TEXT)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, run TEXT, revision INTEGER, decision TEXT)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value INTEGER)")
            create_tables(db)
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def claim(self, request: UUID, digest: str, run: UUID, session=None, text=None):
        with self.transaction() as db:
            prior = db.execute("SELECT digest,id FROM runs WHERE request=?", (str(request),)).fetchone()
            if not prior:
                db.execute("INSERT INTO runs VALUES(?,?,?)", (str(request), digest, str(run)))
                if session:
                    begin_turn(db, session, request, text)
            return prior

    def open_ticket(self, key, run_id, revision):
        with self.transaction() as db:
            db.execute("INSERT INTO approvals VALUES(?,?,?,NULL)", (str(key), str(run_id), revision))

    def ticket(self, key, run_id):
        with self.transaction() as db:
            return db.execute(
                "SELECT revision,decision FROM approvals WHERE id=? AND run=?", (str(key), str(run_id))
            ).fetchone()

    def record_decision(self, key, decision):
        with self.transaction() as db:
            db.execute(
                "UPDATE approvals SET decision=? WHERE id=? AND decision IS NULL", (decision, str(key))
            )

    def snapshot(self, *kinds):
        with self.transaction() as db:
            revision = db.execute("SELECT value FROM meta WHERE key='revision'").fetchone()
            groups = {
                kind: [
                    json.loads(row[0])
                    for row in db.execute("SELECT body FROM records WHERE kind=? ORDER BY id", (kind,))
                ]
                for kind in kinds
            }
            return revision[0] if revision else 0, groups

    def get(self, kind, key):
        with self.transaction() as db:
            row = db.execute("SELECT body FROM records WHERE kind=? AND id=?", (kind, str(key))).fetchone()
        if row is None:
            raise KeyError(kind)
        return json.loads(row[0])

    @staticmethod
    def _put(db, kind, key, body):
        db.execute(
            "INSERT OR REPLACE INTO records VALUES(?,?,?)",
            (kind, str(key), json.dumps(body, ensure_ascii=False, allow_nan=False)),
        )

    def save(self, records, *, expected=None, remove=()):
        with self.transaction() as db:
            rev = db.execute("SELECT value FROM meta WHERE key='revision'").fetchone()
            current = rev[0] if rev else 0
            if expected is not None and expected != current:
                raise Conflict("本地资料已有变化，请重新预览。")
            for kind, key in remove:
                db.execute("DELETE FROM records WHERE kind=? AND id=?", (kind, str(key)))
            for kind, key, body in records:
                self._put(db, kind, key, body)
            db.execute("INSERT OR REPLACE INTO meta VALUES('revision',?)", (current + 1,))

    def directory(self, kind):
        path = self.root / kind
        path.mkdir(parents=True, exist_ok=True)
        return path

    def compact(self, value: str, run_id: UUID):
        if len(value) <= 2000:
            return value
        folder = self.directory("outputs") / str(run_id)
        folder.mkdir(exist_ok=True)
        key = uuid5(run_id, sha256(value.encode()).hexdigest())
        path = folder / str(key)
        if not path.exists():
            path.write_text(value, encoding="utf-8")
        return {
            "preview": value[:600],
            "characters": len(value),
            "artifact_id": str(key),
            "path": f"outputs/{run_id}/{key}",
        }

    def save_assets(self, items, expected, *, records=()):
        """SQLite serializes appends; committed tail is the journal recovery point."""
        with self.transaction() as db:
            rev = db.execute("SELECT value FROM meta WHERE key='revision'").fetchone()
            if (rev[0] if rev else 0) != expected:
                raise Conflict("资产库已有变化，请重新预览。")
            for kind,key,body in records:
                self._put(db,kind,key,body)
            path = self.root / "assets.json"
            tail = db.execute("SELECT value FROM meta WHERE key='asset_tail'").fetchone()
            offset = tail[0] if tail else 1
            if tail and (not path.exists() or path.stat().st_size < offset):
                raise ValueError("已提交的资产日志缺失，请恢复本地备份。")
            with path.open("r+b" if path.exists() else "w+b") as stream:
                if not tail:
                    stream.seek(0)
                    stream.write(b"[")
                stream.seek(offset)
                for index, item in enumerate(items):
                    stream.write((b",\n" if tail or index else b"\n") + item.model_dump_json().encode())
                    self._put(db, "asset", item.id, item.model_dump(mode="json"))
                new_tail = stream.tell()
                stream.write(b"]")
                stream.truncate()
                stream.flush()
                os.fsync(stream.fileno())
            db.executemany(
                "INSERT OR REPLACE INTO meta VALUES(?,?)",
                [("asset_tail", new_tail), ("revision", expected + 1)],
            )

    def assets(self):
        """Read the indexed latest values and discard any uncommitted journal suffix."""
        with self.transaction() as db:
            path = self.root / "assets.json"
            tail = db.execute("SELECT value FROM meta WHERE key='asset_tail'").fetchone()
            if tail and (not path.exists() or path.stat().st_size < tail[0]):
                raise ValueError("已提交的资产日志缺失，请恢复本地备份。")
            if path.exists():
                offset = tail[0] if tail else 1
                if path.stat().st_size != offset + 1:
                    with path.open("r+b") as stream:
                        if not tail:
                            stream.write(b"[")
                        stream.seek(offset)
                        stream.write(b"]")
                        stream.truncate()
            return [
                json.loads(row[0])
                for row in db.execute("SELECT body FROM records WHERE kind='asset' ORDER BY id")
            ]
