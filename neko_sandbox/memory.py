"""Executable design lab. Python 3.10+, trusted local caller, a separate root per vault."""

import hashlib
import json
import os
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

LAYERS = ("craft", "rework", "taste", "desk")
SCOPES = ("unit", "character", "project", "style", "profile")


def require(value, why):
    if not value:
        raise ValueError(why)


def encode(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode("utf8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Vault:
    """All calls on the creating thread. Use Writer for concurrent submissions."""

    def __init__(self, directory):
        self.root = Path(directory)
        self.objects = self.root / "objects"
        self.objects.mkdir(parents=True, exist_ok=True)
        db = self.db = sqlite3.connect(self.root / "vault.sqlite", timeout=3, isolation_level=None)
        db.row_factory = sqlite3.Row
        require(db.execute("PRAGMA user_version").fetchone()[0] in (0, 1), "unknown schema")
        require(db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete", "journal")
        db.execute("PRAGMA synchronous=EXTRA")
        db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))
        # Optional derived index. The base tables remain usable without FTS5.
        try:
            db.execute("CREATE VIRTUAL TABLE temp.search USING fts5(body, tokenize='trigram')")
            self.fts = True
        except sqlite3.OperationalError:
            self.fts = False
        self.cache = {}
        self.seen = -1

    def close(self):
        self.db.close()

    @contextmanager
    def tx(self, write=True):
        self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            self.seen = -1
            self.cache.clear()
            raise

    def scalar(self, sql, args=()):
        row = self.db.execute(sql, args).fetchone()
        return row[0] if row else None

    def store(self, obj):
        data = encode(obj)
        digest = sha(data)
        dest = self.objects / digest
        # Only identical content can repair a corrupt object at this digest.
        if dest.is_file() and dest.read_bytes() == data:
            return digest
        with tempfile.NamedTemporaryFile(dir=self.objects, delete=False) as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, dest)
        return digest

    def fetch(self, digest):
        require(len(digest) == 64 and all(c in "0123456789abcdef" for c in digest), "digest")
        data = (self.objects / digest).read_bytes()
        require(sha(data) == digest, "damaged evidence")
        return json.loads(data)

    def change(
        self,
        event,
        layer,
        subject,
        feature,
        scope,
        target,
        body,
        evidence,
        *,
        expected=None,
        revoke=False,
    ):
        fields = (layer, subject, feature, scope, target)
        require(all(isinstance(s, str) and s.strip() for s in (*fields, body, event)), "fields")
        require(layer in LAYERS and scope in SCOPES, "scope or layer")
        require(not revoke or expected is not None, "no revision to revoke")
        digest = self.store(evidence)
        kind = "revoke" if revoke else "put"
        fp = sha(encode([fields, body, digest, expected, kind]))
        with self.tx():
            old = self.db.execute(
                "SELECT seq,fingerprint FROM revision WHERE event=?", (event,)
            ).fetchone()
            if old:
                require(old["fingerprint"] == fp, "event collision")
                return old["seq"]
            cur = self.scalar(
                """SELECT seq FROM head WHERE layer=? AND subject=? AND
                              feature=? AND scope=? AND target=?""",
                fields,
            )
            require(cur == expected, "stale revision")
            rev = self.db.execute(
                """INSERT INTO revision
                (event,fingerprint,layer,subject,feature,scope,target,prev,kind,body,evidence)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (event, fp, *fields, cur, kind, body, digest),
            ).lastrowid
            self.db.execute(
                """INSERT INTO head VALUES(?,?,?,?,?,?)
                ON CONFLICT(layer,subject,feature,scope,target) DO UPDATE SET seq=excluded.seq""",
                (*fields, rev),
            )
            return rev

    def _refresh(self):
        watermark = self.scalar("SELECT coalesce(max(seq),0) FROM revision")
        if self.seen == watermark:
            return
        self.cache.clear()
        if self.fts:
            if self.seen < 0:
                self.db.execute("DELETE FROM temp.search")
            else:
                self.db.execute(
                    """DELETE FROM temp.search WHERE rowid IN
                    (SELECT prev FROM revision WHERE seq>? AND prev IS NOT NULL)""",
                    (self.seen,),
                )
            self.db.execute(
                """INSERT INTO temp.search(rowid,body)
                SELECT r.seq,r.body FROM revision r JOIN head h USING(seq)
                WHERE r.seq>? AND r.kind='put'""",
                (self.seen,),
            )
        self.seen = watermark

    def _recall(self, layer, subject, context, text="", blocked=(), limit=8):
        require(layer in LAYERS and set(context) <= set(SCOPES) and context, "invalid recall")
        require(1 <= limit <= 32 and len(text) <= 128 and "\x00" not in text, "bounds")
        self._refresh()
        key = encode([layer, subject, context, text, sorted(blocked), limit])
        if key in self.cache:
            return json.loads(self.cache[key])
        terms, vals = [], []
        for scope in SCOPES:
            if context.get(scope):
                terms.append("(h.scope=? AND h.target=?)")
                vals += [scope, context[scope]]
        require(terms, "empty targets")
        # Resolve precedence before applying text filters. No fallback to a contradicted value.
        sql = (
            """WITH eligible AS (
          SELECT r.seq,r.feature,r.scope,r.target,r.body,r.evidence,r.kind,r.layer,r.subject,
          row_number() OVER(PARTITION BY r.feature ORDER BY CASE h.scope
            WHEN 'unit' THEN 1 WHEN 'character' THEN 2 WHEN 'project' THEN 3
            WHEN 'style' THEN 4 ELSE 5 END) AS pos
          FROM head h JOIN revision r USING(seq)
          WHERE h.layer=? AND h.subject=? AND ("""
            + " OR ".join(terms)
            + """)
        ) SELECT * FROM eligible WHERE pos=1 AND kind='put'"""
        )
        args = [layer, subject, *vals]
        if text:
            if self.fts and len(text) >= 3:
                sql += " AND seq IN (SELECT rowid FROM temp.search WHERE search MATCH ?)"
                args.append('"' + text.replace('"', '""') + '"')
            else:
                sql += " AND instr(lower(body),lower(?))>0"
                args.append(text)
        rows = []
        for row in self.db.execute(sql + " ORDER BY seq DESC", args):
            if row["feature"] not in blocked:
                rows.append(dict(row))
            if len(rows) >= limit:
                break
        if len(self.cache) >= 128:
            self.cache.pop(next(iter(self.cache)))
        self.cache[key] = encode(rows)
        return rows

    def recall(self, *args, **kwargs):
        with self.tx(False):
            return self._recall(*args, **kwargs)

    def history(self, seq):
        # Explicit audit view, never used as the default prompt.
        return [
            dict(r)
            for r in self.db.execute(
                """WITH RECURSIVE chain AS (
            SELECT * FROM revision WHERE seq=? UNION ALL
            SELECT r.* FROM revision r JOIN chain c ON r.seq=c.prev)
            SELECT seq,prev,kind,body,recorded,evidence FROM chain ORDER BY seq DESC""",
                (seq,),
            )
        ]

    def _collect(self, queries, excluded=()):
        # Apply branch exclusions after each layer's limit, just like the task pack.
        return [r for q in queries for r in self._recall(**q) if r["seq"] not in excluded]

    def checkpoint(self, run, parent, state, queries, excluded=()):
        """Persist a cursor and selectors, not a copy of recalled preference text."""
        require(set(state) == {"goal", "cursor", "artifact", "next"}, "state fields")
        require(all(isinstance(x, str) and x for x in state.values()), "state")
        require(0 < len(queries) <= 8, "query count")
        digest = self.store({"state": state, "queries": queries})
        with self.tx():
            tip = self.scalar("SELECT tip FROM branch WHERE run=?", (run,))
            require(tip == parent, "stale branch")
            ids = {r["seq"] for r in self._collect(queries, excluded)}
            cp = self.db.execute(
                "INSERT INTO snapshot(run,parent,watermark,state_hash) VALUES(?,?,?,?)",
                (run, parent, self.seen, digest),
            ).lastrowid
            self.db.executemany("INSERT INTO pin VALUES(?,?)", [(cp, x) for x in ids])
            self.db.execute(
                "INSERT INTO branch VALUES(?,?) ON CONFLICT(run) DO UPDATE SET tip=excluded.tip",
                (run, cp),
            )
            return cp

    def fork(self, new_run, checkpoint):
        with self.tx():
            self.db.execute("INSERT INTO branch VALUES(?,?)", (new_run, checkpoint))

    def stop(self, stopped=True):
        with self.tx():
            self.db.execute("UPDATE hold SET stopped=? WHERE id=1", (int(stopped),))

    def effect(self, action, payload, status):
        """Record intent / reconcile only. No external action is ever dispatched here."""
        digest = sha(encode(payload))
        with self.tx():
            row = self.db.execute(
                "SELECT digest,status FROM effect WHERE action=?", (action,)
            ).fetchone()
            if row:
                require(row[0] == digest, "action collision")
                if row[1] == status:
                    return False
                require(
                    row[1] in ("pending", "unknown") and status in ("unknown", "done", "cancelled"),
                    "no replay",
                )
                self.db.execute("UPDATE effect SET status=? WHERE action=?", (status, action))
            else:
                require(
                    status == "pending" and not self.scalar("SELECT stopped FROM hold"), "blocked"
                )
                self.db.execute("INSERT INTO effect VALUES(?,?,?)", (action, digest, status))
            return True

    def resume(self, run, queries=None, excluded=()):
        with self.tx(False):
            tip = self.scalar("SELECT tip FROM branch WHERE run=?", (run,))
            require(tip, "unknown branch")
            cp = tip
            while cp:
                snap = self.db.execute(
                    "SELECT * FROM snapshot WHERE checkpoint=?", (cp,)
                ).fetchone()
                try:
                    obj = self.fetch(snap["state_hash"])
                    break
                except (OSError, ValueError):
                    cp = snap["parent"]
            holds = []
            if self.scalar("SELECT stopped FROM hold"):
                holds.append("user_stop")
            if self.scalar("SELECT count(*) FROM effect WHERE status IN ('pending','unknown')"):
                holds.append("reconcile_effects")
            if not cp:
                # Keep the real tip for optimistic writes and leave the history intact.
                return {
                    "checkpoint": None,
                    "tip": tip,
                    "state": {},
                    "active": [],
                    "retired": [],
                    "new": [],
                    "holds": holds + ["no_intact_checkpoint"],
                    "mode": "review",
                    "auto_execute": False,
                }
            old = {r[0] for r in self.db.execute("SELECT seq FROM pin WHERE checkpoint=?", (cp,))}
            active = self._collect(obj["queries"] if queries is None else queries, excluded)
            now = {r["seq"] for r in active}
            if cp != tip:
                holds.append("damaged_tip")
            if queries is not None and queries != obj["queries"]:
                holds.append("context_changed")
            if now != old:
                holds.append("memory_changed")
            return {
                "checkpoint": cp,
                "tip": tip,
                "state": obj["state"],
                "active": active,
                "retired": sorted(old - now),
                "new": sorted(now - old),
                "holds": holds,
                "mode": "review" if holds else "preview",
                "auto_execute": False,
            }

    def backup(self, dst):
        """Single writer must be quiescent. Copy exactly the objects named in the DB snapshot."""
        dest = Path(dst)
        dest.mkdir(parents=True, exist_ok=False)
        (dest / "objects").mkdir()
        db = sqlite3.connect(dest / "vault.sqlite")
        try:
            self.db.backup(db)
            require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "db")
            require(not db.execute("PRAGMA foreign_key_check").fetchall(), "foreign keys")
            for (digest,) in db.execute(
                "SELECT evidence FROM revision UNION SELECT state_hash FROM snapshot"
            ):
                self.fetch(digest)
                data = (self.objects / digest).read_bytes()
                require(sha(data) == digest, "corrupt object")
                (dest / "objects" / digest).write_bytes(data)
        finally:
            db.close()
        (dest / "COMPLETE").write_text("ok", encoding="ascii")


class Writer:
    """One in-process serial owner. A production deployment also needs a service instance lock."""

    def __init__(self, path):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.v = self.pool.submit(Vault, path).result()

    def submit(self, method, *args, **kwargs):
        require(
            method
            in {"change", "recall", "checkpoint", "fork", "resume", "effect", "stop", "backup"},
            "operation",
        )
        return self.pool.submit(getattr(self.v, method), *args, **kwargs)

    def close(self):
        self.pool.submit(self.v.close).result()
        self.pool.shutdown()


def habit_suggestion(events):
    """Example only. Caller supplies one opt-in, bounded context, in ascending time order."""
    by_task = {}
    for e in events:
        if e["action"] == "never_suggest":
            return None
        if e.get("manual") is True and e["action"] in ("side_first", "front_first"):
            by_task[e["task"]] = e
    sample = list(by_task.values())[-12:]
    if len(sample) < 5:
        return None
    for choice in ("side_first", "front_first"):
        hits = [r for r in sample if r["action"] == choice]
        if len(hits) / len(sample) >= 0.8 and len({r["day"] for r in hits}) >= 2:
            return {
                "candidate": choice,
                "support": len(hits),
                "total": len(sample),
                "evidence_tasks": [r["task"] for r in sample],
                "status": "ask_only",
            }
    return None
