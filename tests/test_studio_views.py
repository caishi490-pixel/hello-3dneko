import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

from pipeline.studio_http import _preview_zip
from pipeline.studio_server import StudioStateManager, create_studio_server


class StudioViewsTests(unittest.TestCase):
    def test_legacy_and_new_download(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp).resolve()
            for count in (3, 10):
                views = {f"angle{i}": f"preview_angle{i}.png" for i in range(count)}
                (p/"preview_report.json").write_text(json.dumps({"renders": views}), encoding="utf8")
                for name in views.values():
                    (p/name).write_bytes(name.encode())
                with zipfile.ZipFile(io.BytesIO(_preview_zip(p))) as z:
                    self.assertEqual(set(z.namelist()), set(views.values()) | {"preview_report.json"})
                (p/views["angle0"]).unlink()
                with self.assertRaises(ValueError):
                    _preview_zip(p)

    def test_restore_legacy_preview(self):
        with TemporaryDirectory() as tmp:
            mgr = StudioStateManager(Path(tmp))
            mgr.apply_workflow_preset("gaussian_van")
            stage = mgr.stages["g1_capture"]
            stage["latest_render"] = {"summary": {"face_count": 676}}
            stage["metrics"] = [{"label": x} for x in ("无头实测面数","四边面率","非流形边","Cycles 耗时")]
            mgr.apply_workflow_preset("agent_scratch")
            mgr.stages["m6_heatmap"]["metrics"][0]["val"] = "1.23"
            mgr._save_persisted()
            mgr = StudioStateManager(Path(tmp))
            self.assertEqual(mgr.stages["m6_heatmap"]["metrics"][0]["val"], "1.23")
            mgr.apply_workflow_preset("gaussian_van")
            self.assertEqual(mgr.stages["g1_capture"]["metrics"][0]["label"], "Source Frames")
            self.assertEqual(mgr.stages["g1_capture"]["latest_render"]["summary"]["face_count"], 676)

    def test_only_one_listener(self):
        with TemporaryDirectory() as tmp:
            server, _ = create_studio_server(port=0, workspace_dir=Path(tmp))
            with server, self.assertRaises(OSError):
                duplicate, _ = create_studio_server(port=server.server_port, workspace_dir=Path(tmp))
                duplicate.server_close()

    def test_stage_model_download_endpoint(self):
        import threading
        import urllib.error
        import urllib.request

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            server, mgr = create_studio_server(port=0, workspace_dir=root)
            port = server.server_port
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()
            try:
                base = f"http://127.0.0.1:{port}"
                # Empty stage returns 404
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"{base}/api/stage/asset/s1", timeout=5)
                with ctx.exception:
                    self.assertEqual(ctx.exception.code, 404)

                # Non-model extension is rejected with 404
                secret = root / "notes.txt"
                secret.write_text("not a model", encoding="utf-8")
                mgr.stages["s1"]["asset_path"] = str(secret)
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"{base}/api/stage/asset/s1", timeout=5)
                with ctx.exception:
                    self.assertEqual(ctx.exception.code, 404)

                # Valid .glb downloads cleanly with attachment Content-Disposition
                glb = root / "wondersun_milk.glb"
                glb.write_bytes(b"glTF\x02\x00\x00\x00test-glb-payload")
                mgr.stages["s1"]["asset_path"] = str(glb)
                with urllib.request.urlopen(f"{base}/api/stage/asset/s1", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(resp.read(), b"glTF\x02\x00\x00\x00test-glb-payload")
                    self.assertIn("attachment;", resp.headers.get("Content-Disposition", ""))
                    self.assertIn("wondersun_milk.glb", resp.headers.get("Content-Disposition", ""))
            finally:
                server.shutdown()
                server.server_close()

    def test_stage_pin_bubble_ticket_linkage_and_zoom_controls(self):
        root = Path(__file__).resolve().parent.parent
        html = (root / "frontend/views/viewport.html").read_text(encoding="utf-8")
        vp_js = (root / "frontend/js/modules/viewport.js").read_text(encoding="utf-8")
        rail_js = (root / "frontend/js/modules/right_rail.js").read_text(encoding="utf-8")
        css = (root / "frontend/css/acetate_studio.css").read_text(encoding="utf-8")

        self.assertIn('id="live-zoom-pill"', html)
        self.assertIn('id="ta-zoom-pill"', html)
        self.assertIn("pin-bubble", vp_js)
        self.assertIn("data-pinclose", vp_js)
        self.assertIn("bindStageZoom", vp_js)
        self.assertIn("data-tid", rail_js)
        self.assertIn('.pin-bubble', css)
        self.assertIn('[data-theme="light"] #studio-view .pin-bubble', css)
        self.assertIn('.stage-zoom-pill', css)
