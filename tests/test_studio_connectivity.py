"""Real connectivity verification tests for BYOK 3D providers and external MCP hosts."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from pipeline.studio_agents import discover_local_mcp_servers, probe_http_mcp_endpoint
from pipeline.studio_server import create_studio_server


def _start_mock_server(handler_cls: type[BaseHTTPRequestHandler]) -> tuple[ThreadingHTTPServer, str]:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def _json_req(url: str, method: str = "GET", body: dict | None = None, headers: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


class StudioConnectivityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self._tmp.name) / "ws"
        self.server, self.manager = create_studio_server(host="127.0.0.1", port=0, workspace_dir=self.ws)
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()

    def test_byok_tripo_and_meshy_verify_real_auth_and_reject_bad_keys(self) -> None:
        class MockVendorHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def do_GET(self):  # noqa: N802
                auth = self.headers.get("Authorization", "")
                if self.path == "/v3/user/balance":
                    if auth == "Bearer tsk_valid_key":
                        payload = {"code": 0, "data": {"balance": 120}}
                        self.send_response(HTTPStatus.OK)
                    else:
                        payload = {"code": 401, "message": "Invalid API key"}
                        self.send_response(HTTPStatus.UNAUTHORIZED)
                    raw = json.dumps(payload).encode("utf-8")
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return

                if self.path.startswith("/openapi/v2/tasks?"):
                    if auth == "Bearer msy_valid_key":
                        payload = []
                        self.send_response(HTTPStatus.OK)
                    else:
                        payload = {"message": "Unauthorized"}
                        self.send_response(HTTPStatus.UNAUTHORIZED)
                    raw = json.dumps(payload).encode("utf-8")
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return

                self.send_response(HTTPStatus.NOT_FOUND)
                self.end_headers()

        mock_srv, mock_url = _start_mock_server(MockVendorHandler)
        try:
            # 1. Tripo invalid key -> auth_error (never green!)
            with patch.dict(
                os.environ,
                {"TRIPO3D_API_KEY": "tsk_bad_key", "TRIPO3D_API_BASE": f"{mock_url}/v3"},
                clear=False,
            ):
                res_bad = _json_req(f"{self.base_url}/api/modeling/verify", "POST", {"provider": "tripo3d"})
                self.assertFalse(res_bad["ok"])
                self.assertFalse(res_bad["verified"])
                self.assertEqual(res_bad["status"], "auth_error")

            # 2. Tripo valid key -> ok + verified
            with patch.dict(
                os.environ,
                {"TRIPO3D_API_KEY": "tsk_valid_key", "TRIPO3D_API_BASE": f"{mock_url}/v3"},
                clear=False,
            ):
                res_ok = _json_req(f"{self.base_url}/api/modeling/verify", "POST", {"provider": "tripo3d"})
                self.assertTrue(res_ok["ok"])
                self.assertTrue(res_ok["verified"])
                self.assertEqual(res_ok["status"], "ok")
                self.assertIn("120", res_ok["message"])

            # 3. Meshy invalid key -> auth_error; valid key -> ok
            with patch.dict(
                os.environ,
                {"MESHY_API_KEY": "msy_wrong", "MESHY_API_BASE": mock_url},
                clear=False,
            ):
                m_bad = _json_req(f"{self.base_url}/api/modeling/verify", "POST", {"provider": "meshy"})
                self.assertFalse(m_bad["ok"])
                self.assertEqual(m_bad["status"], "auth_error")

            with patch.dict(
                os.environ,
                {"MESHY_API_KEY": "msy_valid_key", "MESHY_API_BASE": mock_url},
                clear=False,
            ):
                m_ok = _json_req(f"{self.base_url}/api/modeling/verify", "POST", {"provider": "meshy"})
                self.assertTrue(m_ok["ok"])
                self.assertTrue(m_ok["verified"])
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()

    def test_byok_hunyuan3d_tc3_readonly_auth_check(self) -> None:
        seen_actions: list[str] = []

        class MockTc3Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def do_POST(self):  # noqa: N802
                seen_actions.append(self.headers.get("X-TC-Action", ""))
                auth = self.headers.get("Authorization", "")
                if "Credential=AKID_GOOD/" in auth:
                    body = {"Response": {"Error": {"Code": "ResourceNotFound", "Message": "Job not found"}}}
                else:
                    body = {"Response": {"Error": {"Code": "AuthFailure.SignatureFailure", "Message": "Bad sig"}}}
                raw = json.dumps(body).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        mock_srv, mock_url = _start_mock_server(MockTc3Handler)
        try:
            with patch.dict(
                os.environ,
                {
                    "TENCENTCLOUD_SECRET_ID": "AKID_BAD",
                    "TENCENTCLOUD_SECRET_KEY": "SECRET_BAD",
                    "HUNYUAN3D_ENDPOINT": mock_url,
                },
                clear=False,
            ):
                bad = _json_req(f"{self.base_url}/api/modeling/verify", "POST", {"provider": "hunyuan3d"})
                self.assertFalse(bad["ok"])
                self.assertEqual(bad["status"], "auth_error")

            with patch.dict(
                os.environ,
                {
                    "TENCENTCLOUD_SECRET_ID": "AKID_GOOD",
                    "TENCENTCLOUD_SECRET_KEY": "SECRET_GOOD",
                    "HUNYUAN3D_ENDPOINT": mock_url,
                },
                clear=False,
            ):
                good = _json_req(f"{self.base_url}/api/modeling/verify", "POST", {"provider": "hunyuan3d"})
                self.assertTrue(good["ok"])
                self.assertTrue(good["verified"])
                self.assertEqual(good["status"], "ok")

            self.assertTrue(all(a == "QueryHunyuanTo3DProJob" for a in seen_actions))
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()

    def test_byok_generic_http_never_posts_submit_and_detects_401(self) -> None:
        methods_seen: list[str] = []

        class MockGenericHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def do_HEAD(self):  # noqa: N802
                methods_seen.append("HEAD")
                if self.headers.get("Authorization") == "Bearer ok-tok":
                    self.send_response(HTTPStatus.OK)
                else:
                    self.send_response(HTTPStatus.UNAUTHORIZED)
                self.end_headers()

            def do_POST(self):  # noqa: N802
                methods_seen.append("POST")
                self.send_response(HTTPStatus.INTERNAL_SERVER_ERROR)
                self.end_headers()

        mock_srv, mock_url = _start_mock_server(MockGenericHandler)
        try:
            with patch.dict(
                os.environ,
                {"HELLO_3DNEKO_3D_SUBMIT_URL": f"{mock_url}/generate", "HELLO_3DNEKO_3D_API_KEY": "wrong"},
                clear=False,
            ):
                r_bad = _json_req(f"{self.base_url}/api/modeling/verify", "POST", {"provider": "generic_http"})
                self.assertFalse(r_bad["ok"])
                self.assertEqual(r_bad["status"], "auth_error")

            with patch.dict(
                os.environ,
                {"HELLO_3DNEKO_3D_SUBMIT_URL": f"{mock_url}/generate", "HELLO_3DNEKO_3D_API_KEY": "ok-tok"},
                clear=False,
            ):
                r_ok = _json_req(f"{self.base_url}/api/modeling/verify", "POST", {"provider": "generic_http"})
                self.assertTrue(r_ok["ok"])
                self.assertTrue(r_ok["verified"])

            self.assertNotIn("POST", methods_seen)
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()

    def test_mcp_verify_rejects_unconfigured_and_tracks_real_external_host_heartbeat(self) -> None:
        fake_home = Path(self._tmp.name) / "home"
        (fake_home / ".codex").mkdir(parents=True)
        # Register a real stdio server using sys.executable so command_available is True
        exe_escaped = sys.executable.replace("\\", "\\\\")
        (fake_home / ".codex" / "config.toml").write_text(
            f'[mcp_servers.hyper3d]\ncommand = "{exe_escaped}"\n',
            encoding="utf-8",
        )
        (fake_home / ".claude").mkdir(parents=True)
        (fake_home / ".claude" / "settings.json").write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "secret_http_srv": {
                            "url": "http://127.0.0.1:9/mcp?api_key=TOP_SECRET_VALUE",
                            "headers": {"Authorization": "Bearer NEVER_EXPOSED"},
                        }
                    }
                }
            ),
            encoding="utf-8",
        )

        # Ensure discovery strips query tokens and never leaks headers/secrets
        discovered = discover_local_mcp_servers(home_dir=fake_home)
        raw_dump = json.dumps(discovered)
        self.assertNotIn("TOP_SECRET_VALUE", raw_dump)
        self.assertNotIn("NEVER_EXPOSED", raw_dump)

        # 1. Arbitrary bogus server name -> err (never fake green!)
        bad_res = self.manager.verify_mcp_connection(server_name="bogus_server_999", home_dir=fake_home)
        self.assertFalse(bad_res["ok"])
        self.assertEqual(bad_res["status"], "err")
        self.assertEqual(bad_res["target"]["status"], "not_configured")
        # Self-probe must NOT fake an external host connection!
        self.assertTrue(bad_res["studio_port_ok"])
        self.assertFalse(bad_res["external_host_connected"])

        # 2. Configured stdio server before external host connects -> warn (waiting for host)
        warn_res = self.manager.verify_mcp_connection(server_name="hyper3d", home_dir=fake_home)
        self.assertFalse(warn_res["ok"])
        self.assertEqual(warn_res["status"], "warn")
        self.assertEqual(warn_res["target"]["status"], "configured_stdio")
        self.assertFalse(warn_res["external_host_connected"])

        # 3. Real external host connects to Studio's HTTP /mcp port -> status turns live green!
        _json_req(
            f"{self.base_url}/mcp",
            "POST",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "clientInfo": {"name": "AntigravityHost", "version": "1.2"},
                },
            },
        )
        status_poll = _json_req(f"{self.base_url}/api/mcp/status")
        self.assertTrue(status_poll["mcp_host"]["connected"])
        self.assertEqual(status_poll["mcp_host"]["client_name"], "AntigravityHost")

        ok_res = self.manager.verify_mcp_connection(server_name="hyper3d", home_dir=fake_home)
        self.assertTrue(ok_res["ok"])
        self.assertEqual(ok_res["status"], "ok")
        self.assertTrue(ok_res["external_host_connected"])

    def test_mcp_direct_http_endpoint_probe(self) -> None:
        class MockExternalMcpHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length", "0") or "0")
                req = json.loads(self.rfile.read(length).decode("utf-8"))
                method = req.get("method")
                if method == "initialize":
                    resp = {
                        "jsonrpc": "2.0",
                        "id": req.get("id"),
                        "result": {"protocolVersion": "2024-11-05", "serverInfo": {"name": "mock-3d-mcp", "version": "2.0"}},
                    }
                elif method == "tools/list":
                    resp = {
                        "jsonrpc": "2.0",
                        "id": req.get("id"),
                        "result": {"tools": [{"name": "generate_3d"}, {"name": "poll_3d"}]},
                    }
                else:
                    resp = {"jsonrpc": "2.0", "id": req.get("id"), "error": {"code": -32601, "message": "unknown"}}
                raw = json.dumps(resp).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        ext_srv, ext_url = _start_mock_server(MockExternalMcpHandler)
        try:
            direct = probe_http_mcp_endpoint(f"{ext_url}/mcp")
            self.assertTrue(direct["ok"])
            self.assertEqual(direct["tool_count"], 2)
            self.assertEqual(direct["server_name"], "mock-3d-mcp")

            via_api = _json_req(
                f"{self.base_url}/api/mcp/verify",
                "POST",
                {"server_name": "custom", "server_url": f"{ext_url}/mcp"},
            )
            self.assertTrue(via_api["ok"])
            self.assertEqual(via_api["status"], "ok")
            self.assertTrue(via_api["target"]["verified"])
            self.assertEqual(via_api["target"]["tool_count"], 2)
        finally:
            ext_srv.shutdown()
            ext_srv.server_close()


if __name__ == "__main__":
    unittest.main()
