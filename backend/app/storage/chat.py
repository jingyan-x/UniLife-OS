import json
from uuid import uuid4

from ..models.chat import Memory


def create_tables(db):
    db.execute("CREATE TABLE IF NOT EXISTS chat_sessions (id TEXT PRIMARY KEY, title TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS chat_turns (
        request_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, user_text TEXT NOT NULL,
        assistant_text TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'running', result TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS session_turns ON chat_turns(session_id)")
    db.execute("""CREATE TABLE IF NOT EXISTS chat_memories (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL, request_id TEXT NOT NULL,
        candidate TEXT NOT NULL, status TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS session_memories ON chat_memories(session_id)")


def begin_turn(db, session_id, request_id, text):
    changed = db.execute(
        "UPDATE chat_sessions SET title=CASE WHEN title='' THEN ? ELSE title END WHERE id=?",
        (text[:36], str(session_id)),
    )
    if not changed.rowcount:
        raise KeyError("session")
    db.execute(
        "INSERT INTO chat_turns(request_id,session_id,user_text) VALUES(?,?,?)",
        (str(request_id), str(session_id), text),
    )


def memory_row(row):
    key, session, request, body, status = row
    return Memory(id=key, session_id=session, request_id=request, status=status, **json.loads(body))


class ChatStore:
    def __init__(self, store):
        self.store = store

    def create(self):
        key = str(uuid4())
        with self.store.transaction() as db:
            db.execute("INSERT INTO chat_sessions VALUES(?, '')", (key,))
        return {"id": key, "title": ""}

    def sessions(self):
        with self.store.transaction() as db:
            rows = db.execute("SELECT id,title FROM chat_sessions ORDER BY rowid DESC")
            return [{"id": key, "title": title} for key, title in rows]

    def history(self, session, *, recent=False):
        with self.store.transaction() as db:
            row = db.execute("SELECT title FROM chat_sessions WHERE id=?", (str(session),)).fetchone()
            if not row:
                raise KeyError("session")
            sql = "SELECT request_id,user_text,assistant_text,status,result FROM chat_turns WHERE session_id=?"
            sql += (
                " AND status='completed' ORDER BY rowid DESC LIMIT 16" if recent else " ORDER BY rowid"
            )
            turns = [
                dict(
                    request_id=a,
                    user_text=b,
                    assistant_text=c,
                    status=d,
                    result=json.loads(r) if r else None,
                )
                for a, b, c, d, r in db.execute(sql, (str(session),))
            ]
            if recent:
                return turns[::-1]
            memories = [
                memory_row(r)
                for r in db.execute(
                    "SELECT * FROM chat_memories WHERE session_id=? ORDER BY rowid", (str(session),)
                )
            ]
            return {"id": str(session), "title": row[0], "turns": turns, "memories": memories}

    def finish(self, request, text, status, result):
        with self.store.transaction() as db:
            db.execute(
                "UPDATE chat_turns SET assistant_text=?, status=?, result=? WHERE request_id=?",
                (text, status, result.model_dump_json() if result else None, str(request)),
            )

    def suggest(self, session, request, candidate):
        with self.store.transaction() as db:
            body = candidate.model_dump_json()
            if db.execute(
                """SELECT 1 FROM chat_memories WHERE candidate=?
                         AND (status='saved' OR (session_id=? AND status='pending'))""",
                (body, str(session)),
            ).fetchone():
                return None
            row = (str(uuid4()), str(session), str(request), body, "pending")
            db.execute("INSERT INTO chat_memories VALUES(?,?,?,?,?)", row)
            return memory_row(row)

    def decide(self, key, decision, expected=None):
        from .local import Conflict

        new = {"remember": "saved", "ignore": "ignored", "undo": "undone"}[decision]
        with self.store.transaction() as db:
            if expected is not None:
                rev = db.execute("SELECT value FROM meta WHERE key='revision'").fetchone()
                if (rev[0] if rev else 0) != expected:
                    raise Conflict("记忆预览已过期。")
            row = db.execute("SELECT * FROM chat_memories WHERE id=?", (str(key),)).fetchone()
            if not row:
                raise KeyError("memory")
            item = memory_row(row)
            if item.status == new:
                return item
            if item.status != ("saved" if decision == "undo" else "pending"):
                raise Conflict("该记忆卡的状态已变化")
            db.execute("UPDATE chat_memories SET status=? WHERE id=?", (new, str(key)))
            item.status = new
            if decision == "remember":
                self.store._put(db, "memory", key, item.model_dump(mode="json"))
            elif decision == "undo":
                db.execute("DELETE FROM records WHERE kind='memory' AND id=?", (str(key),))
            if decision != "ignore":
                db.execute("""INSERT INTO meta VALUES('revision',1)
                    ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1""")
            return item
