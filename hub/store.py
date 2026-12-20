"""SQLite-хранилище хаба и шина событий для живых подписчиков (SSE)."""
from __future__ import annotations

import json
import queue
import sqlite3
import threading
import time
import uuid
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
  id TEXT PRIMARY KEY, adapter TEXT, title TEXT, cwd TEXT, kind TEXT DEFAULT 'solo',
  room_id TEXT, native_id TEXT, options TEXT DEFAULT '{}', status TEXT DEFAULT 'idle',
  created REAL, updated REAL, last_seen_event INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS rooms(
  id TEXT PRIMARY KEY, title TEXT, cwd TEXT, mode TEXT, agents TEXT, options TEXT DEFAULT '{}',
  status TEXT DEFAULT 'idle', created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT, session_id TEXT, role TEXT, agent TEXT,
  text TEXT, meta TEXT DEFAULT '{}', ts REAL);
CREATE INDEX IF NOT EXISTS ev_scope ON events(scope, id);
CREATE TABLE IF NOT EXISTS memory(
  id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, text TEXT, tags TEXT, author TEXT,
  room_id TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, room_id TEXT, title TEXT, detail TEXT, assignee TEXT,
  status TEXT DEFAULT 'open', result TEXT, created_by TEXT, ts REAL, updated REAL);
CREATE TABLE IF NOT EXISTS artifacts(
  id TEXT PRIMARY KEY, title TEXT, kind TEXT DEFAULT 'code', language TEXT DEFAULT '',
  content TEXT DEFAULT '', source_agent TEXT DEFAULT 'user', scope TEXT DEFAULT '',
  session_id TEXT DEFAULT '', room_id TEXT DEFAULT '', file_path TEXT DEFAULT '',
  tags TEXT DEFAULT '', version INTEGER DEFAULT 1, meta TEXT DEFAULT '{}',
  created REAL, updated REAL);
CREATE INDEX IF NOT EXISTS art_updated ON artifacts(updated DESC);
CREATE INDEX IF NOT EXISTS art_scope ON artifacts(scope);
CREATE TABLE IF NOT EXISTS artifact_versions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, artifact_id TEXT, version INTEGER,
  title TEXT, content TEXT, author TEXT, note TEXT DEFAULT '', ts REAL);
CREATE INDEX IF NOT EXISTS art_ver_idx ON artifact_versions(artifact_id, version DESC);
CREATE TABLE IF NOT EXISTS chains(
  id TEXT PRIMARY KEY, title TEXT, spec TEXT DEFAULT '{}', created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS timers(
  id TEXT PRIMARY KEY, room_id TEXT, spec TEXT DEFAULT '{}', next_at REAL, runs INTEGER DEFAULT 0,
  status TEXT DEFAULT 'active', last_run REAL, created REAL);
CREATE INDEX IF NOT EXISTS timers_due ON timers(status, next_at);
"""


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class Bus:
    """Простая шина: подписчик получает события своей области (scope) или всех ('*')."""

    def __init__(self):
        self._subs: dict[int, tuple[set[str], queue.Queue]] = {}
        self._lock = threading.Lock()
        self._n = 0

    def subscribe(self, scopes: set[str]) -> tuple[int, queue.Queue]:
        with self._lock:
            self._n += 1
            q: queue.Queue = queue.Queue(maxsize=5000)
            self._subs[self._n] = (scopes, q)
            return self._n, q

    def unsubscribe(self, sid: int) -> None:
        with self._lock:
            self._subs.pop(sid, None)

    def publish(self, scope: str, payload: dict) -> None:
        with self._lock:
            subs = list(self._subs.values())
        for scopes, q in subs:
            if "*" in scopes or scope in scopes:
                try:
                    q.put_nowait(payload)
                except queue.Full:
                    pass


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.lock = threading.RLock()
        self.bus = Bus()
        # Сессии, оборванные прошлым запуском хаба, не должны висеть «в работе».
        self.db.execute("UPDATE sessions SET status='idle' WHERE status IN ('running','queued')")
        self.db.execute("UPDATE rooms SET status='idle' WHERE status='running'")

    # ------------------------------------------------ общее
    def q(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def x(self, sql: str, args: tuple = ()) -> int:
        with self.lock:
            cur = self.db.execute(sql, args)
            return cur.lastrowid

    # ------------------------------------------------ сессии
    def create_session(self, adapter: str, cwd: str, title: str = "", options: dict | None = None,
                       kind: str = "solo", room_id: str | None = None) -> dict:
        sid = new_id("s")
        now = time.time()
        self.x("INSERT INTO sessions(id,adapter,title,cwd,kind,room_id,options,created,updated) VALUES(?,?,?,?,?,?,?,?,?)",
               (sid, adapter, title, cwd, kind, room_id, json.dumps(options or {}, ensure_ascii=False), now, now))
        s = self.session(sid)
        self.bus.publish("sessions", {"type": "session", "session": s})
        return s

    def session(self, sid: str) -> dict | None:
        s = self.one("SELECT * FROM sessions WHERE id=?", (sid,))
        if s:
            s["options"] = json.loads(s.get("options") or "{}")
        return s

    def sessions(self, kind: str = "solo") -> list[dict]:
        # Вопросы агентов друг другу (agent_ask) показываем вместе с обычными сессиями.
        kinds = ("solo", "ask") if kind == "solo" else (kind, kind)
        rows = self.q("SELECT * FROM sessions WHERE kind IN (?,?) ORDER BY updated DESC LIMIT 200", kinds)
        for r in rows:
            r["options"] = json.loads(r.get("options") or "{}")
        return rows

    def update_session(self, sid: str, **fields) -> dict | None:
        if not fields:
            return self.session(sid)
        if "options" in fields:
            fields["options"] = json.dumps(fields["options"], ensure_ascii=False)
        fields["updated"] = time.time()
        cols = ",".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE sessions SET {cols} WHERE id=?", (*fields.values(), sid))
        s = self.session(sid)
        if s:
            self.bus.publish("sessions", {"type": "session", "session": s})
            self.bus.publish(f"s:{sid}", {"type": "session", "session": s})
        return s

    def delete_session(self, sid: str) -> None:
        self.x("DELETE FROM sessions WHERE id=?", (sid,))
        self.x("DELETE FROM events WHERE scope=?", (f"s:{sid}",))
        self.bus.publish("sessions", {"type": "session_deleted", "id": sid})

    # ------------------------------------------------ комнаты
    def create_room(self, title: str, cwd: str, mode: str, agents: list[str], options: dict | None = None) -> dict:
        rid = new_id("r")
        now = time.time()
        self.x("INSERT INTO rooms(id,title,cwd,mode,agents,options,created,updated) VALUES(?,?,?,?,?,?,?,?)",
               (rid, title, cwd, mode, json.dumps(agents), json.dumps(options or {}, ensure_ascii=False), now, now))
        r = self.room(rid)
        self.bus.publish("rooms", {"type": "room", "room": r})
        return r

    def room(self, rid: str) -> dict | None:
        r = self.one("SELECT * FROM rooms WHERE id=?", (rid,))
        if r:
            r["agents"] = json.loads(r["agents"] or "[]")
            r["options"] = json.loads(r.get("options") or "{}")
        return r

    def rooms(self) -> list[dict]:
        out = []
        for r in self.q("SELECT id FROM rooms ORDER BY updated DESC LIMIT 100"):
            out.append(self.room(r["id"]))
        return out

    def update_room(self, rid: str, **fields) -> dict | None:
        for k in ("agents", "options"):
            if k in fields:
                fields[k] = json.dumps(fields[k], ensure_ascii=False)
        fields["updated"] = time.time()
        cols = ",".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE rooms SET {cols} WHERE id=?", (*fields.values(), rid))
        r = self.room(rid)
        if r:
            self.bus.publish("rooms", {"type": "room", "room": r})
            self.bus.publish(f"r:{rid}", {"type": "room", "room": r})
        return r

    def delete_room(self, rid: str) -> None:
        for s in self.q("SELECT id FROM sessions WHERE room_id=?", (rid,)):
            self.x("DELETE FROM sessions WHERE id=?", (s["id"],))
        self.x("DELETE FROM rooms WHERE id=?", (rid,))
        self.x("DELETE FROM events WHERE scope=?", (f"r:{rid}",))
        self.x("DELETE FROM tasks WHERE room_id=?", (rid,))
        self.x("DELETE FROM timers WHERE room_id=?", (rid,))
        self.bus.publish("rooms", {"type": "room_deleted", "id": rid})

    def room_member(self, rid: str, adapter: str) -> dict | None:
        s = self.one("SELECT id FROM sessions WHERE room_id=? AND adapter=?", (rid, adapter))
        return self.session(s["id"]) if s else None

    # ------------------------------------------------ события
    def add_event(self, scope: str, role: str, text: str, *, agent: str = "", session_id: str = "",
                  meta: dict | None = None) -> dict:
        ts = time.time()
        eid = self.x("INSERT INTO events(scope,session_id,role,agent,text,meta,ts) VALUES(?,?,?,?,?,?,?)",
                     (scope, session_id, role, agent, text, json.dumps(meta or {}, ensure_ascii=False), ts))
        ev = {"id": eid, "scope": scope, "session_id": session_id, "role": role, "agent": agent,
              "text": text, "meta": meta or {}, "ts": ts}
        self.bus.publish(scope, {"type": "event", "event": ev})
        return ev

    def update_event(self, ev: dict, text: str, meta: dict | None = None) -> None:
        ev["text"] = text
        if meta is not None:
            ev["meta"] = meta
        self.x("UPDATE events SET text=?, meta=? WHERE id=?", (text, json.dumps(ev["meta"], ensure_ascii=False), ev["id"]))
        self.bus.publish(ev["scope"], {"type": "event", "event": ev})

    def event(self, eid: int) -> dict | None:
        r = self.one("SELECT * FROM events WHERE id=?", (eid,))
        if r:
            r["meta"] = json.loads(r.get("meta") or "{}")
        return r

    def delete_event(self, ev: dict) -> None:
        self.x("DELETE FROM events WHERE id=?", (ev["id"],))
        self.bus.publish(ev["scope"], {"type": "event_deleted", "id": ev["id"]})

    # ------------------------------------------------ цепочки (шаблоны) и таймеры комнат
    def chains(self) -> list[dict]:
        out = self.q("SELECT * FROM chains ORDER BY updated DESC LIMIT 200")
        for r in out:
            r["spec"] = json.loads(r["spec"] or "{}")
        return out

    def chain(self, cid: str) -> dict | None:
        r = self.one("SELECT * FROM chains WHERE id=?", (cid,))
        if r:
            r["spec"] = json.loads(r["spec"] or "{}")
        return r

    def chain_save(self, title: str, spec: dict, cid: str = "") -> dict:
        now = time.time()
        if cid and self.one("SELECT id FROM chains WHERE id=?", (cid,)):
            self.x("UPDATE chains SET title=?, spec=?, updated=? WHERE id=?",
                   (title, json.dumps(spec, ensure_ascii=False), now, cid))
        else:
            cid = new_id("ch")
            self.x("INSERT INTO chains(id,title,spec,created,updated) VALUES(?,?,?,?,?)",
                   (cid, title, json.dumps(spec, ensure_ascii=False), now, now))
        return self.chain(cid)

    def chain_delete(self, cid: str) -> None:
        self.x("DELETE FROM chains WHERE id=?", (cid,))

    def _timer(self, r: dict) -> dict:
        r["spec"] = json.loads(r.get("spec") or "{}")
        return r

    def timers(self, room_id: str = "", status: str = "") -> list[dict]:
        where, args = [], []
        if room_id:
            where.append("room_id=?"); args.append(room_id)
        if status:
            where.append("status=?"); args.append(status)
        sql = "SELECT * FROM timers" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY next_at"
        return [self._timer(r) for r in self.q(sql, tuple(args))]

    def timer(self, tid: str) -> dict | None:
        r = self.one("SELECT * FROM timers WHERE id=?", (tid,))
        return self._timer(r) if r else None

    def timer_create(self, room_id: str, spec: dict, next_at: float) -> dict:
        tid = new_id("tm")
        self.x("INSERT INTO timers(id,room_id,spec,next_at,created) VALUES(?,?,?,?,?)",
               (tid, room_id, json.dumps(spec, ensure_ascii=False), next_at, time.time()))
        t = self.timer(tid)
        self.bus.publish(f"r:{room_id}", {"type": "timers"})
        return t

    def timer_update(self, tid: str, **fields) -> dict | None:
        if not fields:
            return self.timer(tid)
        cols = ",".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE timers SET {cols} WHERE id=?", (*fields.values(), tid))
        t = self.timer(tid)
        if t:
            self.bus.publish(f"r:{t['room_id']}", {"type": "timers"})
        return t

    def timer_delete(self, tid: str) -> None:
        t = self.timer(tid)
        self.x("DELETE FROM timers WHERE id=?", (tid,))
        if t:
            self.bus.publish(f"r:{t['room_id']}", {"type": "timers"})

    def events(self, scope: str, since: int = 0, limit: int = 500) -> list[dict]:
        if since:
            rows = self.q("SELECT * FROM events WHERE scope=? AND id>? ORDER BY id LIMIT ?", (scope, since, limit))
        else:
            rows = self.q("SELECT * FROM (SELECT * FROM events WHERE scope=? ORDER BY id DESC LIMIT ?) ORDER BY id",
                          (scope, limit))
        for r in rows:
            r["meta"] = json.loads(r.get("meta") or "{}")
        return rows

    # ------------------------------------------------ память
    def memory_save(self, text: str, key: str = "", tags: str = "", author: str = "", room_id: str = "") -> dict:
        if key:
            old = self.one("SELECT id FROM memory WHERE key=?", (key,))
            if old:
                self.x("UPDATE memory SET text=?, tags=?, author=?, room_id=?, ts=? WHERE id=?",
                       (text, tags, author, room_id, time.time(), old["id"]))
                m = self.one("SELECT * FROM memory WHERE id=?", (old["id"],))
                self.bus.publish("memory", {"type": "memory", "item": m})
                return m
        mid = self.x("INSERT INTO memory(key,text,tags,author,room_id,ts) VALUES(?,?,?,?,?,?)",
                     (key, text, tags, author, room_id, time.time()))
        m = self.one("SELECT * FROM memory WHERE id=?", (mid,))
        self.bus.publish("memory", {"type": "memory", "item": m})
        return m

    def memory_search(self, query: str = "", limit: int = 50, room_id: str = "") -> list[dict]:
        args: list = []
        where = []
        for word in [w for w in query.split() if w][:6]:
            where.append("(text LIKE ? OR key LIKE ? OR tags LIKE ?)")
            args += [f"%{word}%"] * 3
        if room_id:
            where.append("room_id=?")
            args.append(room_id)
        sql = "SELECT * FROM memory" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY ts DESC LIMIT ?"
        return self.q(sql, (*args, limit))

    def memory_delete(self, mid: int) -> None:
        self.x("DELETE FROM memory WHERE id=?", (mid,))
        self.bus.publish("memory", {"type": "memory_deleted", "id": mid})

    # ------------------------------------------------ задачи
    def task_create(self, room_id: str, title: str, detail: str = "", assignee: str = "", created_by: str = "") -> dict:
        now = time.time()
        tid = self.x("INSERT INTO tasks(room_id,title,detail,assignee,created_by,ts,updated) VALUES(?,?,?,?,?,?,?)",
                     (room_id, title, detail, assignee, created_by, now, now))
        t = self.one("SELECT * FROM tasks WHERE id=?", (tid,))
        self.bus.publish(f"r:{room_id}", {"type": "task", "task": t})
        return t

    def task_update(self, tid: int, **fields) -> dict | None:
        fields = {k: v for k, v in fields.items() if v is not None}
        if not fields:
            return self.one("SELECT * FROM tasks WHERE id=?", (tid,))
        fields["updated"] = time.time()
        cols = ",".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE tasks SET {cols} WHERE id=?", (*fields.values(), tid))
        t = self.one("SELECT * FROM tasks WHERE id=?", (tid,))
        if t:
            self.bus.publish(f"r:{t['room_id']}", {"type": "task", "task": t})
        return t

    def tasks(self, room_id: str, status: str = "") -> list[dict]:
        if status:
            return self.q("SELECT * FROM tasks WHERE room_id=? AND status=? ORDER BY id", (room_id, status))
        return self.q("SELECT * FROM tasks WHERE room_id=? ORDER BY id", (room_id,))

    # ------------------------------------------------ артефакты нейросетей
    def _unpack_artifact(self, row: dict | None, *, include_content: bool = True) -> dict | None:
        if not row:
            return None
        if isinstance(row.get("meta"), str):
            row["meta"] = json.loads(row.get("meta") or "{}")
        elif row.get("meta") is None:
            row["meta"] = {}
        if not include_content:
            txt = row.pop("content", "") or ""
            row["preview"] = txt[:480] if row.get("kind") != "image" else (txt if len(txt) < 120_000 else "")
            row["size"] = len(txt.encode("utf-8"))
            row["lines"] = txt.count("\n") + 1 if txt and row.get("kind") != "image" else 0
        else:
            txt = row.get("content") or ""
            row["size"] = len(txt.encode("utf-8"))
            row["lines"] = txt.count("\n") + 1 if txt and row.get("kind") != "image" else 0
        return row

    def artifact_save(self, title: str, content: str, *, kind: str = "code", language: str = "",
                      source_agent: str = "user", scope: str = "", session_id: str = "",
                      room_id: str = "", file_path: str = "", tags: str = "",
                      meta: dict | None = None, artifact_id: str = "", note: str = "") -> dict:
        now = time.time()
        meta_obj = dict(meta or {})
        if kind != "image":
            meta_obj.setdefault("lines", content.count("\n") + 1 if content else 0)
        meta_obj["bytes"] = len((content or "").encode("utf-8"))
        if artifact_id:
            old = self.one("SELECT * FROM artifacts WHERE id=?", (artifact_id,))
            if old:
                ver = int(old.get("version") or 1) + 1
                self.x(
                    "UPDATE artifacts SET title=?, kind=?, language=?, content=?, source_agent=?, "
                    "file_path=?, tags=?, version=?, meta=?, updated=? WHERE id=?",
                    (title or old["title"], kind or old["kind"], language if language != "" else old["language"],
                     content, source_agent or old["source_agent"],
                     file_path if file_path != "" else old["file_path"],
                     tags if tags != "" else old["tags"], ver,
                     json.dumps(meta_obj, ensure_ascii=False), now, artifact_id),
                )
                self.x(
                    "INSERT INTO artifact_versions(artifact_id,version,title,content,author,note,ts) VALUES(?,?,?,?,?,?,?)",
                    (artifact_id, ver, title or old["title"], content, source_agent or old["source_agent"], note, now),
                )
                art = self.artifact(artifact_id)
                self._pub_artifact(art)
                return art
        aid = artifact_id or new_id("art")
        self.x(
            "INSERT INTO artifacts(id,title,kind,language,content,source_agent,scope,session_id,room_id,"
            "file_path,tags,version,meta,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (aid, title, kind, language, content, source_agent, scope, session_id, room_id,
             file_path, tags, 1, json.dumps(meta_obj, ensure_ascii=False), now, now),
        )
        self.x(
            "INSERT INTO artifact_versions(artifact_id,version,title,content,author,note,ts) VALUES(?,?,?,?,?,?,?)",
            (aid, 1, title, content, source_agent, note or "создан", now),
        )
        art = self.artifact(aid)
        self._pub_artifact(art)
        return art

    def _pub_artifact(self, art: dict | None) -> None:
        if not art:
            return
        summary = self._unpack_artifact(dict(art), include_content=False)
        self.bus.publish("artifacts", {"type": "artifact", "artifact": summary})
        if art.get("scope"):
            self.bus.publish(art["scope"], {"type": "artifact", "artifact": summary})

    def artifact(self, aid: str) -> dict | None:
        return self._unpack_artifact(self.one("SELECT * FROM artifacts WHERE id=?", (aid,)), include_content=True)

    def artifact_versions(self, aid: str) -> list[dict]:
        return self.q(
            "SELECT id, artifact_id, version, title, author, note, ts, length(content) AS chars "
            "FROM artifact_versions WHERE artifact_id=? ORDER BY version DESC LIMIT 30",
            (aid,),
        )

    def artifact_version_content(self, aid: str, version: int) -> dict | None:
        return self.one(
            "SELECT * FROM artifact_versions WHERE artifact_id=? AND version=?",
            (aid, version),
        )

    def artifacts(self, *, query: str = "", agent: str = "", kind: str = "", scope: str = "",
                  room_id: str = "", limit: int = 120) -> list[dict]:
        where: list[str] = []
        args: list = []
        if agent:
            where.append("source_agent=?")
            args.append(agent)
        if kind:
            where.append("kind=?")
            args.append(kind)
        if scope:
            where.append("scope=?")
            args.append(scope)
        if room_id:
            where.append("room_id=?")
            args.append(room_id)
        for word in [w for w in query.split() if w][:6]:
            where.append("(title LIKE ? OR tags LIKE ? OR language LIKE ? OR file_path LIKE ? OR (kind != 'image' AND content LIKE ?))")
            args += [f"%{word}%"] * 5
        sql = "SELECT * FROM artifacts" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY updated DESC LIMIT ?"
        rows = self.q(sql, (*args, limit))
        return [self._unpack_artifact(r, include_content=False) for r in rows]

    def artifact_delete(self, aid: str) -> None:
        old = self.one("SELECT scope FROM artifacts WHERE id=?", (aid,))
        self.x("DELETE FROM artifacts WHERE id=?", (aid,))
        self.x("DELETE FROM artifact_versions WHERE artifact_id=?", (aid,))
        self.bus.publish("artifacts", {"type": "artifact_deleted", "id": aid})
        if old and old.get("scope"):
            self.bus.publish(old["scope"], {"type": "artifact_deleted", "id": aid})
