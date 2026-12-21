"""A fixed-operation IPC boundary. Only the child opens SQLite. No network or code tools."""

import json
import multiprocessing as mp
import sqlite3
import threading
from datetime import date
from uuid import uuid4

from .memory import LAYERS, SCOPES, Vault, encode, habit_suggestion, require, sha


def field(data, name, limit=100, default=""):
    value = data.get(name, default)
    require(isinstance(value, str) and 0 < len(value.strip()) <= limit and "\0" not in value, name)
    return value.strip()


class Library(Vault):
    def __init__(self, root):
        super().__init__(root)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS inbox(id TEXT PRIMARY KEY, ctx TEXT, data TEXT);
        CREATE TABLE IF NOT EXISTS settings(id TEXT PRIMARY KEY, data TEXT);
        CREATE TABLE IF NOT EXISTS habits(task TEXT PRIMARY KEY, day TEXT, action TEXT);
        """)

    def setting(self, key, default=None):
        value = self.scalar("SELECT data FROM settings WHERE id=?", (key,))
        return json.loads(value) if value is not None else default

    def configure(self, key, value):
        self.db.execute(
            "INSERT OR REPLACE INTO settings VALUES(?,?)", (key, encode(value).decode())
        )

    def execute(self, op, source, data):
        if op == "backup":
            name = uuid4().hex
            self.backup(self.root.parent / "backups" / name)
            return name
        if op == "hold":
            require(type(data["value"]) is bool, "hold")
            self.stop(data["value"])
        stopped = bool(self.scalar("SELECT stopped FROM hold"))
        slot = source["slot"]
        ctx = self.setting("ctx/" + slot, {"part": source["part"], "style": "默认风格"})
        ctx["part"] = source["part"] if source.get("unit") else ctx["part"]
        if op == "context":
            ctx = {
                "part": source["part"] if source.get("unit") else field(data, "part", 48),
                "style": field(data, "style", 48),
            }
            self.configure("ctx/" + slot, ctx)
        subject = ctx["part"]
        asset = source["asset"]
        unit = sha(encode([slot, asset, subject]))
        targets = {
            "unit": unit,
            "character": asset,
            "project": "workspace",
            "style": ctx["style"],
            "profile": "local",
        }
        version = sha(encode([source, ctx]))
        run = self.setting("branch/" + unit, unit)
        tip = self.scalar("SELECT tip FROM branch WHERE run=?", (run,))

        def query(layer):
            return {"layer": layer, "subject": subject, "context": targets, "limit": 32}

        if op in (
            "write",
            "revoke",
            "propose",
            "discard",
            "pin",
            "fork",
            "ignore",
            "history",
            "learn",
        ):
            require(data.get("version") == version, "场景或工单已更新，请刷新")
        if op in ("pin", "fork", "write", "propose", "learn"):
            require(not stopped, "工作台已暂停")
        if op in ("propose", "write", "revoke"):
            layer = field(data, "layer")
            scope = field(data, "scope")
            require(layer in LAYERS and scope in SCOPES, "invalid layer / scope")
            feature = field(data, "feature", 64)
            body = field(data, "body", 1000)
            ticket = data.get("ticket")
            evidence = {"studio": {k: v for k, v in source.items() if k != "tickets"}, "ctx": ctx}
            if ticket:
                tk = next((t for t in source["tickets"] if t["id"] == ticket), None)
                require(tk, "工单已失效")
                evidence["ticket"] = tk
            if op == "propose":
                ident = uuid4().hex
                require(self.scalar("SELECT count(*) FROM inbox") < 200, "inbox full")
                item = {
                    "id": ident,
                    "layer": layer,
                    "scope": scope,
                    "feature": feature,
                    "body": body,
                    "ticket": ticket,
                    "version": version,
                    "context": ctx,
                    "target": targets[scope],
                }
                self.db.execute(
                    "INSERT INTO inbox VALUES(?,?,?)", (ident, unit, encode(item).decode())
                )
                return {"pending": ident}
            if data.get("proposal"):
                row = self.scalar(
                    "SELECT data FROM inbox WHERE id=? AND ctx=?", (data["proposal"], unit)
                )
                require(row, "提案已失效")
                proposal = json.loads(row)
                # The review request can carry a fresh version after a style switch.
                require(
                    proposal.get("version") == version,
                    "提案上下文已改变，请返回原场景或重新提案",
                )
                require(
                    proposal["scope"] == scope and proposal.get("target") == targets[scope],
                    "请在提案原范围内采纳",
                )
                evidence["proposal"] = proposal
            if data.get("restored"):
                restored = data["restored"]
                require(
                    any(
                        h["seq"] == restored and h["kind"] == "put"
                        for h in self.history(data.get("expected"))
                    ),
                    "请在原主题与范围内恢复",
                )
                evidence["restored"] = restored
            if data.get("expected") is None and not any(
                row["feature"] == feature for row in self.recall(**query(layer))
            ):
                require(
                    len(self.recall(**query(layer))) < 32, "已达每层 32 条，请收窄范围或撤回旧条目"
                )
            self.change(
                field(data, "event"),
                layer,
                subject,
                feature,
                scope,
                targets[scope],
                body,
                evidence,
                expected=data.get("expected"),
                revoke=op == "revoke",
            )
            if data.get("proposal"):
                self.db.execute("DELETE FROM inbox WHERE id=? AND ctx=?", (data["proposal"], unit))
        if op == "discard":
            self.db.execute("DELETE FROM inbox WHERE id=? AND ctx=?", (field(data, "id"), unit))
        if op == "history":
            r = self.db.execute(
                "SELECT * FROM revision WHERE seq=?", (int(data["seq"]),)
            ).fetchone()
            require(
                r and r["subject"] == subject and targets.get(r["scope"]) == r["target"],
                "范围不匹配",
            )
            rows = self.history(r["seq"])
            for row in rows:
                try:
                    e = self.fetch(row["evidence"])
                    row["proof"] = {k: e.get(k) for k in ("ticket", "restored", "ctx", "proposal")}
                    row["proof"]["asset"] = e["studio"]["asset"]
                except (OSError, ValueError, KeyError):
                    row["proof"] = {"missing": True}
            return rows
        if op == "recall":
            layer = field(data, "layer")
            return self.recall(**query(layer), text=data.get("text", ""))
        if op == "fork":
            cp = int(data["cp"])
            require(
                self.scalar(
                    "SELECT 1 FROM snapshot WHERE checkpoint=? AND run LIKE ?", (cp, unit + "%")
                ),
                "检查点不属于当前对象",
            )
            run = unit + "." + uuid4().hex[:10]
            self.fork(run, cp)
            self.configure("branch/" + unit, run)
            tip = cp
        if op == "pin":
            require(data.get("tip") == tip and data.get("run") == run, "分支已变化")
            state = {
                "goal": field(data, "goal", 500),
                "cursor": field(data, "cursor", 240),
                "artifact": asset,
                "next": field(data, "next", 240),
            }
            tip = self.checkpoint(
                run, tip, state, [query(layer) for layer in LAYERS],
                self.setting("excluded/" + run, []),
            )
        if op == "branch":
            run = field(data, "run")
            tip = self.scalar("SELECT tip FROM branch WHERE run=?", (run,))
            require(run.startswith(unit) and tip, "未知分支")
            self.configure("branch/" + unit, run)
        if op == "learn":
            if "enabled" in data:
                self.configure("learn", data["enabled"] is True)
            if data.get("action") and self.setting("learn", False):
                require(data["action"] in ("side_first", "front_first"), "view")
                self.db.execute(
                    "INSERT OR REPLACE INTO habits VALUES(?,?,?)",
                    (
                        sha(encode([subject, ctx["style"]])) + "/" + unit,
                        date.today().isoformat(),
                        data["action"],
                    ),
                )
        if op == "ignore":
            self.configure("excluded/" + run, [int(x) for x in data["seqs"]][:128])
        exclude = self.setting("excluded/" + run, [])
        active = [r for layer in LAYERS for r in self.recall(**query(layer))]
        live = [
            {k: r[k] for k in ("seq", "layer", "feature", "body", "scope")}
            for r in active
            if r["seq"] not in exclude
        ]
        if op == "pack":
            require(not stopped, "工作台已暂停")
            return {
                "version": version,
                "context": ctx,
                "records": live,
                "run": run,
                "checkpoint": tip,
            }
        heads = []
        for scope, target in targets.items():
            heads.extend(
                dict(r)
                for r in self.db.execute(
                    """SELECT r.seq,r.layer,r.feature,r.body,r.kind,r.scope
                FROM head h JOIN revision r USING(seq) WHERE h.subject=? AND h.scope=? AND h.target=?
                ORDER BY r.seq DESC""",
                    (subject, scope, target),
                )
            )
        heads.sort(key=lambda r: -r["seq"])
        inbox = [
            json.loads(r[0]) for r in self.db.execute("SELECT data FROM inbox WHERE ctx=?", (unit,))
        ]
        points = [
            dict(r)
            for r in self.db.execute(
                """SELECT checkpoint,run,parent,recorded FROM snapshot
            WHERE run LIKE ? ORDER BY checkpoint DESC LIMIT 100""",
                (unit + "%",),
            )
        ]
        branches = [
            dict(r)
            for r in self.db.execute(
                "SELECT * FROM branch WHERE run LIKE ? ORDER BY tip DESC", (unit + "%",)
            )
        ]
        learning = self.setting("learn", False)
        events = (
            [
                dict(r, manual=True)
                for r in self.db.execute(
                    "SELECT * FROM habits WHERE task LIKE ? ORDER BY rowid",
                    (sha(encode([subject, ctx["style"]])) + "/%",),
                )
            ]
            if learning
            else []
        )
        resume = self.resume(run, [query(layer) for layer in LAYERS], exclude) if tip else None
        if resume:
            resume.pop("active")
        return {
            "version": version,
            "source": source,
            "ctx": ctx,
            "heads": heads,
            "active": live,
            "excluded": exclude,
            "stopped": stopped,
            "run": run,
            "tip": tip,
            "resume": resume,
            "points": points,
            "branches": branches,
            "inbox": inbox,
            "learning": learning,
            "suggestion": habit_suggestion(events),
        }


def worker(root, pipe):
    lib = Library(root)
    pipe.send(("ready", None))
    try:
        while True:
            op, source, data = pipe.recv()
            if op == "close":
                break
            try:
                result = lib.execute(op, source, data)
                pipe.send(("ok", result))
            except (
                ValueError,
                KeyError,
                TypeError,
                OSError,
                RuntimeError,
                sqlite3.Error,
                OverflowError,
                AttributeError,
            ) as exc:
                pipe.send(
                    (
                        "error",
                        str(exc)[:250]
                        if isinstance(exc, (ValueError, KeyError))
                        else type(exc).__name__,
                    )
                )
    except (EOFError, BrokenPipeError):
        pass
    finally:
        lib.close()


class Bridge:
    def __init__(self, root):
        self.lock = threading.Lock()
        self.pipe, child = mp.Pipe()
        self.proc = mp.Process(target=worker, args=(root, child), daemon=True)
        self.proc.start()
        child.close()
        if not self.pipe.poll(15) or self.pipe.recv()[0] != "ready":
            raise RuntimeError("SQLite worker failed to start")

    def call(self, op, src, data):
        with self.lock:
            if not self.proc.is_alive():
                raise RuntimeError("记忆进程已关闭，请重启沙盒")
            self.pipe.send((op, src, data))
            if not self.pipe.poll(30):
                self.proc.terminate()
                raise RuntimeError("记忆进程超时，请重开后核对状态")
            status, res = self.pipe.recv()
            if status != "ok":
                raise ValueError(res)
            return res

    def close(self):
        with self.lock:
            if self.proc.is_alive():
                self.pipe.send(("close", {}, {}))
                self.proc.join(5)
            self.pipe.close()
