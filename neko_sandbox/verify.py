"""Full local Studio-HTTP-SQLite-MCP acceptance. No network beyond loopback."""

import json
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4

from .sample import tuft
from .server import start
from .stdio import call


def check(condition, desc):
    if not condition:
        raise AssertionError(desc)
    print("PASS", desc)


def test(root):
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for run in [1, 2]:
        http, m, lock = start(root, 0)
        url = m.server_url
        th = threading.Thread(target=http.serve_forever, daemon=True)
        th.start()

        def api(path, obj=None, origin=None, *, url=url):
            headers = {"Origin": origin or url, "Content-Type": "application/json"}
            data = (
                None if obj is None else (obj if type(obj) == bytes else json.dumps(obj).encode())
            )
            with direct.open(
                urllib.request.Request(url + path, data=data, headers=headers), timeout=6
            ) as r:
                return (
                    json.load(r)
                    if r.headers["Content-Type"].startswith("application/json")
                    else r.read()
                )

        def deny(path, data, origin=None):
            try:
                api(path, data, origin)
            except urllib.error.HTTPError as exc:
                return exc.code == 409
            return False

        def action(op, **kw):
            return api("/local/action", dict(op=op, **kw))

        def tool(name, **kw):
            raw = call(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": kw},
                },
            )
            if raw.get("error"):
                raise ValueError(raw["error"])
            return json.loads(raw["result"]["content"][0]["text"])

        try:
            if run == 1:
                check(
                    b"memory.js" in api("/") and len(api("/memory.js")) > 5000, "real Studio shell"
                )
                for route in (
                    "/api/modeling/generate",
                    "/api/credentials",
                    "/api/agents/ping",
                    "/api/blender/render",
                    "/mcp",
                ):
                    check(deny(route, {}), "blocked " + route)
                check(
                    deny("/local/action", {"op": "backup"}, "http://localhost:3333"), "origin check"
                )
                check(deny("/local/import", b"not a model"), "invalid upload rejected")
                check(api("/api/stage/glb/s1") == tuft(0.38), "Studio GLB round trip")
                check((root / ".gitignore").read_text().strip() == "*", "private workspace ignored")
                check(
                    b"v0.41" in api("/") and b"nm-brief" in api("/memory.css"),
                    "version and panel CSS",
                )
                listing = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
                raw = subprocess.run(
                    [sys.executable, "-B", "-m", "neko_sandbox.stdio", "--data", str(root)],
                    input=json.dumps(listing) + "\n",
                    text=True,
                    capture_output=True,
                    check=True,
                    timeout=10,
                )
                names = [t["name"] for t in json.loads(raw.stdout)["result"]["tools"]]
                check(
                    len(names) == 7 and "neko_context" in names, "stdio discovery / limited tools"
                )
                a = tool("neko_context")
                proposed = {
                    "layer": "craft",
                    "scope": "style",
                    "feature": "分叉起点",
                    "body": "70%",
                    "version": a["version"],
                }
                inbox = tool("neko_propose", **proposed)
                check(not tool("neko_recall", layer="craft"), "pending proposal is inert")
                event = uuid4().hex
                s = action("write", **proposed, proposal=inbox["pending"], event=event)
                check(len(s["active"]) == 1 and not s["inbox"], "confirmed suggestion")
                require_row = s["active"][0]["seq"]
                check(
                    deny("/local/action", dict(op="write", event="stale", **proposed)),
                    "stale write rejected",
                )
                api("/api/tickets", {"note": "fork too early", "part": "fringe"})
                check(
                    deny(
                        "/local/action",
                        {"op": "context", "version": a["version"], "part": "new", "style": "test"},
                    ),
                    "stale Studio context",
                )
                s = api("/local/view")
                ticket = s["source"]["tickets"][0]["id"]
                for layer in ["rework", "taste", "desk"]:
                    s = action(
                        "write",
                        layer=layer,
                        scope="unit",
                        feature=layer,
                        body="sample " + layer,
                        ticket=ticket if layer == "rework" else "",
                        event=layer,
                        version=s["version"],
                    )
                check(len(s["active"]) == 4, "four layers")
                check(
                    tool("neko_recall", layer="craft", text="70")[0]["body"] == "70%",
                    "short text recall",
                )
                check(
                    tool("neko_recall", layer="desk", text="sample desk")[0]["feature"] == "desk",
                    "long text recall",
                )
                history = action("history", seq=s["active"][1]["seq"], version=s["version"])
                check(
                    history[0]["proof"]["ticket"]["note"] == "fork too early",
                    "native ticket evidence",
                )
                s = action(
                    "pin",
                    version=s["version"],
                    goal="look",
                    cursor="side",
                    next="review",
                    run=s["run"],
                    tip=s["tip"],
                )
                dispatch = api(
                    "/api/dispatch",
                    {"stage_id": "s1", "agent_id": "mcp_bridge", "instruction": "review"},
                )
                check(
                    len(dispatch["payload"]["neko_memory"]["records"]) == 4,
                    "native Studio dispatch",
                )
                check(tool("studio_pull_dispatch")["count"] == 1, "native MCP queue")
                s = action(
                    "revoke",
                    version=s["version"],
                    layer="taste",
                    feature="taste",
                    scope="unit",
                    body="withdraw",
                    expected=s["active"][2]["seq"],
                    event="removed",
                )
                check(tool("studio_pull_dispatch")["count"] == 0, "stale pack retired")
                check(
                    len(tool("neko_task_pack")["payload"]["neko_memory"]["records"]) == 3,
                    "revoke one layer",
                )
                s = action("study", seq=require_row, version=s["version"])
                check(
                    s["source"]["stage"] == "s4"
                    and api("/api/stage/glb/s4") == tuft(0.70)
                    and len(s["active"]) == 1,
                    "style transfer to a new GLB stage",
                )
                s = api("/local/import", tuft(0.50))
                check(
                    api("/api/stage/glb/s5") == tuft(0.50) and not s["active"],
                    "import different part",
                )
                api("/api/stage/select", {"stage_id": "s1"})
                action("hold", value=True)
                check(deny("/api/dispatch", {"stage_id": "s1"}), "pause dispatch")
                backup = action("backup")["backup"]
                check((root / "backups" / backup / "STUDIO_COMPLETE").exists(), "local snapshot")
            else:
                s = api("/local/view")
                check(
                    s["stopped"] and s["resume"]["state"]["cursor"] == "side",
                    "restart preserves stop and progress",
                )
                check(
                    len(s["active"]) == 3 and "memory_changed" in s["resume"]["holds"],
                    "recheck after restart",
                )
                action("hold", value=False)
                s = action("fork", cp=s["tip"], version=s["version"])
                check(
                    len(s["branches"]) == 2 and len(s["active"]) == 3,
                    "fork keeps latest withdrawal",
                )
                check(api("/api/stage/glb/s4") == tuft(0.70), "generated GLB persists")
                old = s["heads"][0]
                require_rev = old["seq"]
                check(
                    old["kind"] == "revoke" and old["layer"] == "taste",
                    "revocation remains visible for audit",
                )
                hist = action("history", seq=require_rev, version=s["version"])
                s = action(
                    "write",
                    feature="taste",
                    layer="taste",
                    scope="unit",
                    expected=require_rev,
                    body=hist[1]["body"],
                    restored=hist[1]["seq"],
                    event="restore",
                    version=s["version"],
                )
                check(
                    len(s["active"]) == 4 and s["heads"][0]["seq"] > require_rev,
                    "restore creates a new version",
                )
        finally:
            http.shutdown()
            http.server_close()
            th.join(3)
            m.bridge.close()
            lock.close()
    print("Studio memory acceptance complete")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        test(Path(folder))
