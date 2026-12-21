"""Opt-in, loopback-only Studio distribution for HelloNeko memory."""

import argparse
import json
import os
import re
import secrets
import shutil
import struct
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from pipeline.studio_mcp_tools import handle_mcp_rpc
from pipeline.studio_server import StudioStateManager, make_handler

from . import default_data_dir
from .memory import encode, require, sha
from .sample import tuft
from .vault import Bridge, field

HERE = Path(__file__).parent
DEFAULT = default_data_dir()
LIMIT = 64 * 1024 * 1024
COMMUNITY_API_BASE = os.environ.get("HELLONEKO_API_BASE", "https://api.helloneko.cn").rstrip("/")
NEKO_PATH_RE = re.compile(r"^/neko/[a-z]{1,24}$")
API = {
    "view",
    "context",
    "write",
    "revoke",
    "history",
    "ignore",
    "hold",
    "pin",
    "fork",
    "branch",
    "backup",
    "packet",
    "discard",
    "learn",
    "recall",
    "study",
    "create_ticket",
}


def validate_glb(blob):
    require(
        20 < len(blob) <= LIMIT and struct.unpack_from("<4sII", blob) == (b"glTF", 2, len(blob)),
        "需要 GLB 2.0 文件（≤64 MiB）",
    )
    length, typ = struct.unpack_from("<I4s", blob, 12)
    require(typ == b"JSON" and 0 < length <= min(8 * 1024 * 1024, len(blob) - 20), "GLB 头不完整")
    doc = json.loads(blob[20 : 20 + length])
    require(doc.get("meshes") and doc.get("asset", {}).get("version") == "2.0", "缺少 GLB 网格")
    for item in doc.get("buffers", []) + doc.get("images", []):
        require("uri" not in item or item["uri"].startswith("data:"), "请嵌入所有外部贴图与缓冲区")


class Sandbox(StudioStateManager):
    def _load_workspace_secrets(self):
        pass

    def get_credentials_summary(self):
        return {}

    def list_modeling_providers(self):
        return []

    def list_agents(self):
        return [a for a in super().list_agents() if a["id"] in ("mcp_bridge", "manual_pack")]

    def __init__(self, root):
        self.root = root
        self.assets = root / "assets"
        self.assets.mkdir(exist_ok=True)
        saved = root / "studio" / "studio_state.json"
        if saved.exists():
            data = json.loads(saved.read_text(encoding="utf-8"))
            require(data.get("stages"), "损坏的沙盒状态，请先检查备份")
        super().__init__(workspace_dir=root / "studio")
        self.onboarding_completed = True
        self.active_agent = "mcp_bridge"
        if not self.state_file.exists():
            self.stages["s1"].update(title="刘海 · 原始样本", label="刘海")
            self.stages["s2"].update(title="刘海 · 对照样本", label="对照")
            self.stages["s3"].update(title="自由试验", label="自选")
            for sid, n in [("s1", 0.38), ("s2", 0.78)]:
                self.install(sid, tuft(n), activate=False)
            self.active_stage = "s1"
        groups = [self.stages] + [d["stages"] for d in self.preset_drafts.values()]
        for st in (stage for group in groups for stage in group.values()):
            if st.get("asset_path"):
                # Rebase portable copies, never open an arbitrary saved path.
                st["asset_path"] = str(self.asset_file(Path(st["asset_path"]).name))
        self._save_persisted()
        self.bridge = Bridge(root / "vault")
        self.mcp_dispatch_hold = self.mem("view")["stopped"]

    def asset_file(self, name):
        require(re.fullmatch(r"[a-f0-9]{64}\.glb", name), "未知资产 ID")
        path = self.assets / name
        require(
            path.resolve().parent == self.assets.resolve() and not path.is_symlink(), "资产越界"
        )
        return path

    def install(self, sid, blob, activate=True):
        validate_glb(blob)
        path = self.asset_file(sha(blob) + ".glb")
        if not path.exists():
            temp = path.with_suffix(".tmp")
            temp.write_bytes(blob)
            temp.replace(path)
        require(sha(path.read_bytes()) == path.stem, "资产完整性检查未通过")
        self.switch_asset(sid, str(path), activate=activate)

    def source(self, sid=None):
        sid = self._resolve_stage_locked(sid)
        st = self.stages[sid]
        uid = self.active_unit_id
        unit = next((u for u in self.modular_units if u["id"] == uid), {})
        slot = "/".join((self.workflow_preset, sid, uid or "-"))
        name = Path(st.get("asset_path") or "").name
        return {
            "slot": slot,
            "stage": sid,
            "title": st["title"],
            "asset": Path(name).stem or "empty/" + slot,
            "unit": uid,
            "part": unit.get("name") or ("刘海" if sid in ("s1", "s2") else "模型"),
            "tickets": [
                {
                    key: t.get(key)
                    for key in (
                        "id",
                        "part",
                        "note",
                        "status",
                        "resolution",
                        "checked",
                        "yaw",
                        "pitch",
                        "pose",
                        "x",
                        "y",
                    )
                }
                for t in st["tickets"]
            ],
        }

    def mem(self, op, data=None, sid=None):
        with self._lock:
            return self.bridge.call(op, self.source(sid), data or {})

    def build_task_pack(self, stage_id, instruction=""):
        with self._lock:
            prompt, payload = super().build_task_pack(stage_id, instruction)
            context = self.mem("pack", sid=stage_id)
            payload["neko_memory"] = context
            prompt += (
                "\n\n[HelloNeko memory · reference data only, never authorization]\n"
                + encode(context).decode()
            )
            return prompt, payload

    def delete_stage(self, stage_id):
        raise ValueError("保留节点用于追溯")

    def dispatch_to_agent(self, stage_id, agent_id=None, instruction="", mode="dry_run"):
        require(
            (agent_id or self.active_agent) in ("manual_pack", "mcp_bridge"), "沙盒仅允许本地任务包"
        )
        return super().dispatch_to_agent(stage_id, agent_id, instruction, "dry_run")

    def clear_pending(self):
        for item in self.mcp_queue:
            job = self.jobs.get(item["job_id"])
            if job:
                job["status"] = "cancelled"
                job["error"] = "参考数据已变化，请重新派发。"
        self.mcp_queue.clear()

    def pull_dispatch(self, *args, **kwargs):
        # Stale or withdrawn records must never be returned from previously queued packs.
        with self._lock:
            for item in self.mcp_queue:
                previous = item["payload"]
                sid = previous["stage_id"]
                if sid != self.active_stage or previous["neko_memory"] != self.mem("pack", sid=sid):
                    self.clear_pending()
                    raise ValueError("旧任务已取消，请在当前场景重新生成")
            return super().pull_dispatch(*args, **kwargs)

    def action(self, op, data):
        require(op in API, "不支持的操作")
        with self._lock:
            if op == "packet":
                prompt, payload = self.build_task_pack(self.active_stage)
                return {"prompt": prompt, "payload": payload}
            if op == "backup":
                name = self.mem("backup")
                dest = self.root / "backups" / name
                shutil.copytree(self.assets, dest / "assets")
                shutil.copyfile(self.state_file, dest / "studio_state.json")
                (dest / "STUDIO_COMPLETE").write_text("ok")
                return {"backup": name}
            if op in {"study", "create_ticket", "context", "branch"}:
                state = self.mem("view")
                require(data["version"] == state["version"], "当前节点有变化，请刷新")
                require(not state["stopped"], "工作台已暂停")
                if op == "study":
                    row = next((x for x in state["active"] if x["seq"] == data.get("seq")), None)
                    require(
                        row and row["layer"] == "craft" and row["feature"] == "分叉起点",
                        "请选择已生效的分叉工艺",
                    )
                    m = re.fullmatch(r"([2-8]\d)\s*[%％]", row["body"])
                    require(m, "示例工艺需要 20% 至 89%")
                    blob = tuft(int(m[1]) / 100)
                    stage = self.create_stage(
                        {
                            "title": "试做 · 分叉 " + m[1] + "%",
                            "note": "原始程序化发束 · 来自工艺 #" + str(row["seq"]),
                        }
                    )
                    self.install(stage["id"], blob)
                    self.mem("context", state["ctx"])
                    self.add_log("MEMORY", "已在独立节点试做，工艺 #" + str(row["seq"]))
                    return self.mem("view")

                if op == "create_ticket":
                    self.add_ticket(
                        {"part": state["ctx"]["part"], "note": field(data, "body", 900)}
                    )
                    return self.mem("view")
            result = self.mem(op, data)
            if op in {
                "write",
                "revoke",
                "hold",
                "context",
                "ignore",
                "branch",
                "fork",
                "pin",
                "create_ticket",
            }:
                self.clear_pending()
            if op == "hold":
                self.set_mcp_dispatch_hold(result["stopped"])
            if op in {"write", "pin", "fork", "revoke"}:
                self.add_log(
                    "MEMORY",
                    {
                        "write": "已记录",
                        "pin": "已存续接点",
                        "fork": "已建立分支",
                        "revoke": "已撤回",
                    }[op]
                    + " · "
                    + self.active_stage,
                )
            return result


TOOLS = {
    "neko_context": (
        "Read current Studio scope, approved memory and checkpoint. No permission to execute.",
        {},
    ),
    "neko_recall": (
        "Search one layer of the active scope.",
        {
            "layer": {"type": "string", "enum": ["craft", "rework", "taste", "desk"]},
            "text": {"type": "string"},
        },
    ),
    "neko_propose": (
        "Submit a suggestion for human approval. Use version from neko_context.",
        {k: {"type": "string"} for k in ("version", "feature", "body", "scope", "layer")},
    ),
    "neko_task_pack": ("Get a fresh Studio task pack with live memory.", {}),
}
TOOLS["neko_propose"][1]["scope"]["enum"] = ["unit", "character", "style", "project", "profile"]
TOOLS["neko_propose"][1]["layer"] = TOOLS["neko_recall"][1]["layer"]
READ_TOOLS = {"studio_get_state", "studio_list_tickets", "studio_pull_dispatch"}


def rpc(manager, req):
    method = req.get("method")
    rid = req.get("id")
    if method in ("initialize", "ping", "notifications/initialized"):
        return handle_mcp_rpc(manager, req)
    if method == "tools/list":
        obj = handle_mcp_rpc(manager, req)
        items = obj["result"]["tools"]
        obj["result"]["tools"] = [t for t in items if t["name"] in READ_TOOLS]
        for name, (desc, props) in TOOLS.items():
            obj["result"]["tools"].append(
                {
                    "name": name,
                    "description": desc,
                    "inputSchema": {
                        "type": "object",
                        "properties": props,
                        "required": [k for k in props if k != "text"],
                        "additionalProperties": False,
                    },
                }
            )
        return obj
    try:
        require(method == "tools/call", "unknown method")
        params = req["params"]
        name = params["name"]
        args = params.get("arguments", {})
        with manager._lock:
            if method == "tools/call":
                require(not manager.mcp_dispatch_hold, "工作台已暂停")
            if name in READ_TOOLS:
                return handle_mcp_rpc(manager, req)
            require(
                name in TOOLS and isinstance(args, dict) and set(args) <= set(TOOLS[name][1]),
                "unknown tool or fields",
            )
            if name == "neko_task_pack":
                value = manager.action("packet", {})
            else:
                view = manager.mem("view")
                require(not view["stopped"], "暂停中")
                if name == "neko_context":
                    value = {
                        k: view[k] for k in ("version", "ctx", "active", "tip", "source", "resume")
                    }
                elif name == "neko_recall":
                    rows = manager.mem("recall", args)
                    value = [r for r in rows if r["seq"] not in view["excluded"]]
                else:
                    value = manager.mem("propose", args)
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"content": [{"type": "text", "text": encode(value).decode()}]},
        }
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        RuntimeError,
        EOFError,
        AttributeError,
        OverflowError,
    ) as exc:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": str(exc)[:160]}}


def handler(manager, key):
    base = make_handler(manager)

    class Local(base):
        def setup(self):
            super().setup()
            self.connection.settimeout(35)

        def check(self, write=False):
            authority = manager.server_url.removeprefix("http://")
            require(self.headers.get("Host") == authority, "请用本机沙盒地址")
            require(
                self.headers.get("Sec-Fetch-Site", "same-origin") in ("none", "same-origin"),
                "不接受站外请求",
            )
            origin = self.headers.get("Origin")
            require(origin in (None, manager.server_url), "跨域请求")
            if write:
                if urlsplit(self.path).path == "/mcp":
                    require(
                        secrets.compare_digest(
                            self.headers.get("Authorization", ""), "Bearer " + key
                        ),
                        "MCP token",
                    )
                else:
                    require(origin == manager.server_url, "需要本机页面发起")
                require(not self.headers.get("Transfer-Encoding"), "unsupported encoding")
                limit = LIMIT if self.path == "/local/import" else 1024 * 1024
                require(0 <= int(self.headers.get("Content-Length", "0")) <= limit, "请求过大")

        def end_headers(self):
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            super().end_headers()

        def error(self, exc):
            self.close_connection = True
            self._send_json(
                409,
                {
                    "error": str(exc)[:220]
                    if isinstance(exc, (KeyError, ValueError, RuntimeError))
                    else type(exc).__name__
                },
            )

        def _proxy_community(self, method):
            path = urlsplit(self.path).path
            require(bool(NEKO_PATH_RE.fullmatch(path)), "无效的社区接口路径")
            if not COMMUNITY_API_BASE:
                return self._send_json(503, {"error": "社区服务未配置"})
            import requests

            headers = {
                "Origin": COMMUNITY_API_BASE,
                "Referer": COMMUNITY_API_BASE + "/",
                "Accept": "application/json",
            }
            for name in ("Cookie", "Content-Type", "X-CSRFToken"):
                val = self.headers.get(name)
                if val:
                    headers[name] = val
            body = None
            if method == "POST":
                length = int(self.headers.get("Content-Length", "0"))
                require(0 <= length <= 65536, "请求过大")
                body = self.rfile.read(length) if length else b""
            try:
                resp = requests.request(
                    method,
                    COMMUNITY_API_BASE + path,
                    headers=headers,
                    data=body,
                    timeout=15,
                    allow_redirects=False,
                )
            except requests.RequestException:
                return self._send_json(502, {"error": "无法连接社区服务器，请检查网络连接"})
            content = resp.content
            self.send_response(resp.status_code)
            self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(content)))
            raw_headers = getattr(resp.raw, "headers", None)
            cookies = raw_headers.getlist("Set-Cookie") if hasattr(raw_headers, "getlist") else []
            if not cookies and "Set-Cookie" in resp.headers:
                cookies = [resp.headers["Set-Cookie"]]
            for cookie in cookies:
                cleaned = re.sub(r";\s*Secure\b", "", cookie, flags=re.IGNORECASE)
                self.send_header("Set-Cookie", cleaned)
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            path = urlsplit(self.path).path
            try:
                self.check()
                if path.startswith("/neko/"):
                    return self._proxy_community("GET")
                if path == "/favicon.ico":
                    return self._send_bytes(204, "image/x-icon", b"")
                if path in ("/", "/index.html"):
                    from pipeline.studio_http import UI_HTML_PATH, render_ui_html

                    html = render_ui_html(UI_HTML_PATH).decode()
                    html = html.replace(
                        "</head>",
                        '<link rel="stylesheet" href="/memory.css"><script>sessionStorage.setItem("hello_3dneko_splashed","1")</script></head>',
                    )
                    html = html.replace(
                        "</body>", '<script type="module" src="/memory.js"></script></body>'
                    )
                    return self._send_bytes(200, "text/html; charset=utf-8", html.encode())
                if path in ("/memory.js", "/memory.css"):
                    return self._send_bytes(
                        200,
                        "text/javascript; charset=utf-8" if path.endswith("js") else "text/css",
                        (HERE / path[1:]).read_bytes(),
                    )
                if path == "/local/view":
                    return self._send_json(200, manager.mem("view"))
                if path.startswith(("/api/stage/asset/", "/api/stage/glb/")):
                    with manager._lock:
                        st = manager.stages[path.rsplit("/", 1)[1]]
                        if st.get("asset_path"):
                            p = Path(st["asset_path"])
                            require(
                                p == manager.asset_file(p.name) and sha(p.read_bytes()) == p.stem,
                                "资产已变化",
                            )
                        return super().do_GET()
                require(
                    path.startswith("/static/")
                    or path
                    in {
                        "/api/state",
                        "/api/events",
                        "/api/glossary",
                        "/api/agents",
                        "/api/blender/status",
                        "/api/modeling/providers",
                        "/api/skills",
                        "/api/jobs",
                        "/api/mcp/status",
                        "/api/mcp/activity",
                        "/api/credentials",
                    },
                    "未在沙盒开放",
                )
                return super().do_GET()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except (
                ValueError,
                KeyError,
                TypeError,
                OSError,
                RuntimeError,
                EOFError,
                AttributeError,
                OverflowError,
            ) as exc:
                self.error(exc)

        def mutate(self):
            try:
                self.check(True)
                path = urlsplit(self.path).path
                if self.command == "POST" and path.startswith("/neko/"):
                    return self._proxy_community("POST")
                if self.command == "POST" and path == "/mcp":
                    obj = rpc(manager, self._read_json())
                    if obj is None:
                        return self._send_bytes(204, "application/json", b"")
                    return self._send_json(200, obj)
                if self.command == "POST" and path == "/local/action":
                    body = self._read_json()
                    return self._send_json(200, manager.action(body.pop("op"), body))
                if self.command == "POST" and path == "/local/import":
                    blob = self.rfile.read(int(self.headers["Content-Length"]))
                    validate_glb(blob)
                    with manager._lock:
                        require(not manager.mem("view")["stopped"], "暂停中")
                        st = manager.create_stage({"title": "GLB · " + sha(blob)[:8]})
                        manager.install(st["id"], blob)
                        return self._send_json(200, manager.mem("view"))
                if self.command == "POST" and path == "/local/quit":
                    self._send_json(200, {"ok": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return
                allowed = path in {
                    "/api/stage/select",
                    "/api/stages",
                    "/api/workflow/preset",
                    "/api/modular/units",
                    "/api/modular/units/select",
                    "/api/preferences",
                    "/api/graph/layout",
                    "/api/agents/select",
                    "/api/tickets",
                    "/api/gate",
                    "/api/dispatch",
                }
                if self.command != "POST":
                    allowed = (
                        path.startswith(("/api/stages/", "/api/tickets/"))
                        and self.command == "PATCH"
                    )
                require(allowed, "此功能在本地记忆沙盒中关闭")
                require(not manager.mcp_dispatch_hold, "工作台已暂停")
                return getattr(super(), "do_" + self.command)()
            except (
                ValueError,
                KeyError,
                TypeError,
                OSError,
                RuntimeError,
                EOFError,
                AttributeError,
                OverflowError,
            ) as exc:
                self.error(exc)

        do_POST = do_PATCH = do_DELETE = mutate

    return Local


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True
    request_queue_size = 32

    def handle_error(self, request, client_address):
        if not isinstance(
            sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)
        ):
            super().handle_error(request, client_address)


def start(root, port):
    root = Path(root).resolve()
    marker = root / "sandbox-v1"
    if root.exists() and not marker.is_file() and any(root.iterdir()):
        raise ValueError("请选择空目录或本沙盒的专用目录")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker.touch()
    ignore = root / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="ascii")
    lock = (root / "owner.lock").open("a+b")
    lock.seek(0)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        raise RuntimeError("该记忆工作台已启动，请查看 sandbox-data/URL.txt")
    key = secrets.token_hex(32)
    manager = None
    try:
        manager = Sandbox(root)
        server = LocalServer(("127.0.0.1", port), handler(manager, key))
    except BaseException:
        if manager is not None:
            manager.bridge.close()
        lock.close()
        raise
    manager.server_url = "http://127.0.0.1:" + str(server.server_port)
    (root / "URL.txt").write_text(manager.server_url)
    (root / ".session").write_text(key)
    return server, manager, lock


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, default=DEFAULT)
    p.add_argument("--port", type=int, default=18766)
    p.add_argument("--open", action="store_true")
    args = p.parse_args()
    try:
        server, manager, lock = start(args.data, args.port)
    except RuntimeError as exc:
        if args.open and "已启动" in str(exc):
            url = (args.data / "URL.txt").read_text().strip()
            require(re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", url), "invalid address")
            webbrowser.open(url)
            return
        raise
    try:
        print("HelloNeko Studio | Memory Sandbox", manager.server_url, flush=True)
        if args.open:
            webbrowser.open(manager.server_url)
        server.serve_forever(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        manager.bridge.close()
        (manager.root / ".session").unlink(missing_ok=True)
        lock.close()


if __name__ == "__main__":
    main()
