"""Offline unit tests for multi-vendor AI 3D modeling providers (Hunyuan3D, Tripo3D, Meshy, Rodin, HTTP)."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from PIL import Image

from pipeline.modeling_providers import (
    Hunyuan3DProvider,
    MeshyProvider,
    ModelingRequest,
    Tripo3DProvider,
    _tc3_sign_headers,
    get_modeling_provider,
    probe_modeling_providers,
)
from pipeline.studio_mcp_tools import handle_mcp_rpc
from pipeline.studio_server import StudioStateManager


def _write_dummy_png(path: Path, color: tuple[int, int, int] = (200, 120, 80)) -> Path:
    im = Image.new("RGB", (32, 32), color)
    im.save(path, "PNG")
    return path


class _MockVendorServer:
    """Minimal local HTTP server emulating Hunyuan3D, Tripo3D v3, and Meshy v2 endpoints."""

    def __init__(self) -> None:
        self.requests_seen: list[dict[str, object]] = []
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return

            def _send_json(self, payload: dict[str, object], status: int = 200) -> None:
                blob = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(blob)))
                self.end_headers()
                self.wfile.write(blob)

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw = self.rfile.read(length) if length else b""
                parent.requests_seen.append(
                    {
                        "method": "POST",
                        "path": self.path,
                        "action": self.headers.get("X-TC-Action", ""),
                        "auth": self.headers.get("Authorization", ""),
                        "user_agent": self.headers.get("User-Agent", ""),
                        "content_type": self.headers.get("Content-Type", ""),
                        "body_len": len(raw),
                        "raw": raw,
                    }
                )
                base = f"http://127.0.0.1:{self.server.server_port}"

                # 1. Tencent Hunyuan3D TC3 RPC
                tc_action = self.headers.get("X-TC-Action", "")
                if tc_action == "SubmitHunyuanTo3DProJob":
                    self._send_json({"Response": {"JobId": "hy_pro_9981", "RequestId": "req_1"}})
                    return
                if tc_action == "QueryHunyuanTo3DProJob":
                    self._send_json(
                        {
                            "Response": {
                                "Status": "DONE",
                                "ResultFile3Ds": [{"Type": "GLB", "Url": f"{base}/assets/hy_out.glb"}],
                            }
                        }
                    )
                    return
                if tc_action == "SubmitHunyuanTo3DRapidJob":
                    self._send_json({"Response": {"JobId": "hy_fast_221", "RequestId": "req_2"}})
                    return
                if tc_action == "QueryHunyuanTo3DRapidJob":
                    self._send_json(
                        {
                            "Response": {
                                "Status": "DONE",
                                "ResultFile3Ds": [{"Type": "GLB", "Url": f"{base}/assets/hy_fast.glb"}],
                            }
                        }
                    )
                    return

                # 2. Tripo3D OpenAPI v3
                if self.path.endswith("/files"):
                    idx = sum(1 for r in parent.requests_seen if str(r["path"]).endswith("/files"))
                    self._send_json({"code": 0, "data": {"file_token": f"ft_tok_{idx}"}})
                    return
                if self.path.endswith("/generation/multiview-to-model"):
                    self._send_json({"code": 0, "data": {"task_id": "tripo_mv_77"}})
                    return
                if self.path.endswith("/generation/text-to-model"):
                    self._send_json({"code": 0, "data": {"task_id": "tripo_txt_88"}})
                    return

                # 3. Meshy OpenAPI v2
                meshy_ids = {
                    "/openapi/v2/multi-image-to-3d": "meshy_mv_55",
                    "/openapi/v2/image-to-3d": "meshy_img_44",
                    "/openapi/v2/text-to-3d": "meshy_txt_66",
                }
                if self.path in meshy_ids:
                    body = json.loads(raw.decode("utf-8"))
                    if body.get("should_texture", True) and not body.get("texture_model"):
                        self._send_json({"message": "texture_model is required"}, status=400)
                        return
                    self._send_json(
                        {"id": meshy_ids[self.path], "status": "PENDING", "progress": 0, "output": None},
                        status=202,
                    )
                    return

                self._send_json({"error": "not found"}, status=404)

            def do_GET(self) -> None:
                parent.requests_seen.append(
                    {
                        "method": "GET",
                        "path": self.path,
                        "auth": self.headers.get("Authorization", ""),
                        "user_agent": self.headers.get("User-Agent", ""),
                    }
                )
                base = f"http://127.0.0.1:{self.server.server_port}"
                if self.path.startswith("/assets/") and self.path.endswith(".glb"):
                    blob = b"glTF\x02\x00\x00\x00MOCKGLB"
                    self.send_response(200)
                    self.send_header("Content-Type", "model/gltf-binary")
                    self.send_header("Content-Length", str(len(blob)))
                    self.end_headers()
                    self.wfile.write(blob)
                    return
                if "/tasks/tripo_mv_77" in self.path:
                    self._send_json(
                        {
                            "code": 0,
                            "data": {
                                "task_id": "tripo_mv_77",
                                "status": "success",
                                "progress": 100,
                                "output": {"model_url": f"{base}/assets/tripo_out.glb"},
                            },
                        }
                    )
                    return
                if self.path == "/openapi/v2/tasks/meshy_mv_55":
                    self._send_json(
                        {
                            "id": "meshy_mv_55",
                            "status": "SUCCEEDED",
                            "progress": 100,
                            "task_error": None,
                            "output": {"model_urls": {"glb": f"{base}/assets/meshy_out.glb"}},
                        }
                    )
                    return
                if self.path == "/openapi/v2/tasks/meshy_img_44":
                    self._send_json(
                        {"id": "meshy_img_44", "status": "IN_PROGRESS", "progress": 40, "task_error": None, "output": None}
                    )
                    return
                if self.path == "/openapi/v2/tasks/meshy_txt_66":
                    self._send_json(
                        {
                            "id": "meshy_txt_66",
                            "status": "FAILED",
                            "progress": 0,
                            "task_error": {"message": "generation failed"},
                            "output": None,
                        }
                    )
                    return
                self._send_json({"error": "not found"}, status=404)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base_url = f"http://127.0.0.1:{self.httpd.server_port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class MultiVendorModelingTests(unittest.TestCase):
    def test_probe_lists_all_five_vendors_and_aliases(self) -> None:
        probed = probe_modeling_providers(hyper3d_cmd="hyper3d-missing-for-test")
        ids = [p["id"] for p in probed]
        self.assertEqual(ids, ["hunyuan3d", "tripo3d", "meshy", "rodin_cli", "generic_http"])
        self.assertIsInstance(get_modeling_provider("hunyuan"), Hunyuan3DProvider)
        self.assertIsInstance(get_modeling_provider("tripo"), Tripo3DProvider)
        self.assertIsInstance(get_modeling_provider("meshy3d"), MeshyProvider)

    def test_tc3_signature_header_format(self) -> None:
        headers = _tc3_sign_headers(
            secret_id="AKID_DEMO_ID",
            secret_key="DEMO_SECRET_KEY",
            service="ai3d",
            host="ai3d.tencentcloudapi.com",
            action="SubmitHunyuanTo3DProJob",
            version="2025-05-13",
            region="ap-guangzhou",
            payload_bytes=b'{"Prompt":"cat"}',
            timestamp=1700000000,
        )
        self.assertTrue(headers["Authorization"].startswith("TC3-HMAC-SHA256 Credential=AKID_DEMO_ID/"))
        self.assertIn("/ai3d/tc3_request, SignedHeaders=content-type;host;x-tc-action, Signature=", headers["Authorization"])
        self.assertEqual(headers["X-TC-Action"], "SubmitHunyuanTo3DProJob")
        self.assertEqual(headers["X-TC-Version"], "2025-05-13")

    def test_hunyuan3d_multiview_rapid_and_download(self) -> None:
        srv = _MockVendorServer()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tdir = Path(tmp)
                imgs = [
                    _write_dummy_png(tdir / "front.png", (255, 0, 0)),
                    _write_dummy_png(tdir / "side.png", (0, 255, 0)),
                    _write_dummy_png(tdir / "back.png", (0, 0, 255)),
                ]
                env = {
                    "TENCENTCLOUD_SECRET_ID": "test_sid",
                    "TENCENTCLOUD_SECRET_KEY": "test_skey",
                    "HUNYUAN3D_ENDPOINT": srv.base_url,
                }
                with mock.patch.dict(os.environ, env, clear=False):
                    prov = Hunyuan3DProvider()
                    self.assertTrue(prov.probe()["available"])
                    req = ModelingRequest(provider="hunyuan3d", action="generate", images=imgs)
                    sub = prov.submit(req)
                    self.assertEqual(sub["external_id"], "pro:hy_pro_9981")

                    # Verify MultiViewImages payload was actually sent with TC3 signature
                    sub_req = [r for r in srv.requests_seen if r.get("action") == "SubmitHunyuanTo3DProJob"][0]
                    payload = json.loads(sub_req["raw"].decode("utf-8"))
                    self.assertIn("ImageBase64", payload)
                    self.assertEqual(len(payload["MultiViewImages"]), 2)
                    self.assertTrue(str(sub_req["auth"]).startswith("TC3-HMAC-SHA256"))

                    polled = prov.poll(sub["external_id"], req)
                    self.assertEqual(polled["status"], "completed")
                    dl = prov.download(sub["external_id"], tdir / "out", req)
                    self.assertTrue(Path(dl["primary_asset"]).is_file())
                    self.assertEqual(Path(dl["primary_asset"]).read_bytes()[:4], b"glTF")

                    # Also test Rapid mode
                    req_rapid = ModelingRequest(provider="hunyuan3d", action="rapid", prompt="stylized figurine")
                    sub_r = prov.submit(req_rapid)
                    self.assertEqual(sub_r["external_id"], "rapid:hy_fast_221")
                    self.assertEqual(prov.poll(sub_r["external_id"], req_rapid)["status"], "completed")
        finally:
            srv.close()

    def test_tripo3d_v3_multipart_multiview_and_download(self) -> None:
        srv = _MockVendorServer()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tdir = Path(tmp)
                imgs = [
                    _write_dummy_png(tdir / "front.png"),
                    _write_dummy_png(tdir / "side.png"),
                    _write_dummy_png(tdir / "back.png"),
                ]
                env = {
                    "TRIPO3D_API_KEY": "tripo_demo_token",
                    "TRIPO3D_API_BASE": srv.base_url,
                }
                with mock.patch.dict(os.environ, env, clear=False):
                    prov = Tripo3DProvider()
                    self.assertTrue(prov.probe()["available"])
                    req = ModelingRequest(provider="tripo3d", action="generate", images=imgs)
                    sub = prov.submit(req)
                    self.assertEqual(sub["external_id"], "tripo_mv_77")

                    uploads = [r for r in srv.requests_seen if str(r["path"]).endswith("/files")]
                    self.assertEqual(len(uploads), 3)
                    self.assertTrue(str(uploads[0]["content_type"]).startswith("multipart/form-data; boundary="))

                    mv_req = [r for r in srv.requests_seen if str(r["path"]).endswith("/generation/multiview-to-model")][0]
                    mv_payload = json.loads(mv_req["raw"].decode("utf-8"))
                    self.assertEqual(len(mv_payload["inputs"]), 3)

                    dl = prov.download(sub["external_id"], tdir / "out", req)
                    self.assertTrue(Path(dl["primary_asset"]).is_file())

                    # Text-only fallback
                    txt_sub = prov.submit(ModelingRequest(provider="tripo3d", prompt="cyberpunk lantern"))
                    self.assertEqual(txt_sub["external_id"], "tripo_txt_88")
        finally:
            srv.close()

    def test_meshy_v2_multi_image_poll_and_download(self) -> None:
        srv = _MockVendorServer()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tdir = Path(tmp)
                imgs = [
                    _write_dummy_png(tdir / "front.png"),
                    _write_dummy_png(tdir / "back.png"),
                ]
                env = {
                    "MESHY_API_KEY": "meshy_demo_token",
                    "MESHY_API_BASE": srv.base_url,
                }
                with mock.patch.dict(os.environ, env, clear=False):
                    prov = MeshyProvider()
                    self.assertTrue(prov.probe()["available"])
                    req = ModelingRequest(provider="meshy", action="generate", images=imgs)
                    sub = prov.submit(req)
                    self.assertEqual(sub["external_id"], "multi-image-to-3d:meshy_mv_55")

                    dl = prov.download(sub["external_id"], tdir / "out", req)
                    self.assertTrue(Path(dl["primary_asset"]).is_file())
                    self.assertEqual(Path(dl["primary_asset"]).read_bytes()[:4], b"glTF")

                    # Text-only fallback
                    txt_sub = prov.submit(ModelingRequest(provider="meshy", prompt="wooden shield"))
                    self.assertEqual(txt_sub["external_id"], "text-to-3d:meshy_txt_66")
                    self.assertEqual(prov.poll(txt_sub["external_id"], req)["status"], "failed")

                    img_sub = prov.submit(ModelingRequest(provider="meshy", images=imgs[:1]))
                    self.assertEqual(img_sub["external_id"], "image-to-3d:meshy_img_44")
                    running = prov.poll(img_sub["external_id"], req)
                    self.assertEqual((running["status"], running["percent"]), ("running", 40))

                    # Every Meshy API request names the app in its User-Agent.
                    api_calls = [r for r in srv.requests_seen if str(r["path"]).startswith("/openapi/")]
                    self.assertEqual({r["method"] for r in api_calls}, {"GET", "POST"})
                    self.assertEqual({r["user_agent"] for r in api_calls}, {"hello-3dneko"})

                    # Every route asks for a textured PBR model in one request.
                    posts = [r for r in srv.requests_seen if r["method"] == "POST"]
                    self.assertEqual(len(posts), 3)
                    for post in posts:
                        payload = json.loads(post["raw"].decode("utf-8"))
                        self.assertTrue(payload["should_texture"])
                        self.assertEqual(payload["texture_model"], "meshy-7")
                        self.assertTrue(payload["enable_pbr"])
                        self.assertNotIn("mode", payload)
        finally:
            srv.close()

    def test_mcp_start_3d_generation_accepts_hunyuan_tripo_meshy_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = StudioStateManager(Path(tmp), blender_exe="blender-not-installed")
            for idx, prov_id in enumerate(("hunyuan3d", "tripo3d", "meshy"), 1):
                res = handle_mcp_rpc(
                    mgr,
                    {
                        "jsonrpc": "2.0",
                        "id": idx,
                        "method": "tools/call",
                        "params": {
                            "name": "studio_start_3d_generation",
                            "arguments": {
                                "provider": prov_id,
                                "action": "generate",
                                "prompt": "stylized cat figurine",
                                "dry_run": True,
                            },
                        },
                    },
                )
                assert res is not None
                body = json.loads(res["result"]["content"][0]["text"])
                self.assertEqual(body["status"], "dry_run")
                self.assertEqual(body["provider"], prov_id)

    def test_workspace_credential_vault_masks_secrets_persists_and_clears(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            tracked_keys = (
                "TENCENTCLOUD_SECRET_ID",
                "TENCENTCLOUD_SECRET_KEY",
                "HUNYUAN3D_REGION",
                "TRIPO3D_API_KEY",
            )
            saved_env = {k: os.environ.get(k) for k in tracked_keys}
            try:
                for k in tracked_keys:
                    os.environ.pop(k, None)
                mgr = StudioStateManager(ws, blender_exe="blender-not-installed")
                self.assertFalse(
                    next(p for p in mgr.list_modeling_providers() if p["id"] == "hunyuan3d")["available"]
                )

                res = mgr.save_provider_credentials(
                    provider="hunyuan3d",
                    values={
                        "TENCENTCLOUD_SECRET_ID": "AKID_TEST_9876",
                        "TENCENTCLOUD_SECRET_KEY": "SUPER_SECRET_4321",
                        "HUNYUAN3D_REGION": "ap-shanghai",
                    },
                )
                # Plaintext secret must NEVER appear in API return or snapshot_state
                dumped = json.dumps(res)
                self.assertNotIn("SUPER_SECRET_4321", dumped)
                self.assertNotIn("AKID_TEST_9876", dumped)
                self.assertEqual(res["credentials"]["hunyuan3d"]["TENCENTCLOUD_SECRET_KEY"]["masked"], "••••4321")
                self.assertEqual(res["credentials"]["hunyuan3d"]["HUNYUAN3D_REGION"]["value"], "ap-shanghai")
                self.assertTrue(
                    next(p for p in res["providers"] if p["id"] == "hunyuan3d")["available"]
                )

                # Updating region with blank secret must keep existing secret intact
                mgr.save_provider_credentials(
                    provider="hunyuan3d",
                    values={"TENCENTCLOUD_SECRET_KEY": "", "HUNYUAN3D_REGION": "ap-beijing"},
                )
                self.assertEqual(os.environ.get("TENCENTCLOUD_SECRET_KEY"), "SUPER_SECRET_4321")
                self.assertEqual(os.environ.get("HUNYUAN3D_REGION"), "ap-beijing")

                # Never stored inside studio_state.json
                if (ws / "studio_state.json").is_file():
                    self.assertNotIn("SUPER_SECRET_4321", (ws / "studio_state.json").read_text(encoding="utf-8"))

                # Clear wipes secrets & returns provider to unavailable
                cleared = mgr.save_provider_credentials(provider="hunyuan3d", clear=True)
                self.assertTrue(cleared["cleared"])
                self.assertFalse(
                    next(p for p in cleared["providers"] if p["id"] == "hunyuan3d")["available"]
                )
                self.assertNotIn("TENCENTCLOUD_SECRET_KEY", os.environ)
            finally:
                for k, v in saved_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
