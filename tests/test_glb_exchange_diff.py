from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline.config import DEFAULT_BLENDER_EXE

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKER = REPO_ROOT / "blender_scripts" / "glb_exchange_diff.py"

BUILD_EXCHANGE_FIXTURE = r"""
import sys
from pathlib import Path
import bpy

argv = sys.argv[sys.argv.index("--") + 1 :]
blend_out = Path(argv[0])
glb_clean = Path(argv[1])
glb_shifted = Path(argv[2])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=0.4, location=(0.0, 0.0, 0.2))
obj = bpy.context.active_object
obj.name = "ExchangeCube"

bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
bpy.ops.export_scene.gltf(filepath=str(glb_clean), export_format="GLB")

# Introduce a 5 mm vertex drift on one vertex before exporting the shifted GLB
obj.data.vertices[0].co.x += 0.005
obj.data.update()
bpy.ops.export_scene.gltf(filepath=str(glb_shifted), export_format="GLB")
"""


class GlbExchangeDiffTests(unittest.TestCase):
    def test_detects_clean_and_shifted_glb_export_drift(self) -> None:
        blender_exe = Path(DEFAULT_BLENDER_EXE)
        if not blender_exe.is_file():
            self.skipTest("Blender executable not available for headless integration test")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            fixture_py = root / "make_exchange.py"
            fixture_py.write_text(BUILD_EXCHANGE_FIXTURE, encoding="utf-8")
            blend_path = root / "src.blend"
            glb_clean = root / "clean.glb"
            glb_shifted = root / "shifted.glb"

            subprocess.run(
                [
                    str(blender_exe), "-b", "--python-exit-code", "1",
                    "--python", str(fixture_py), "--",
                    str(blend_path), str(glb_clean), str(glb_shifted),
                ],
                check=True,
                capture_output=True,
                text=True,
            )

            clean_json = root / "clean_report.json"
            p1 = subprocess.run(
                [
                    str(blender_exe), "-b", "--python-exit-code", "1",
                    "--python", str(WORKER), "--",
                    "--blend", str(blend_path),
                    "--glb", str(glb_clean),
                    "--max-rest-mm", "0.5",
                    "--max-pose-mm", "0.5",
                    "--out-json", str(clean_json),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(p1.returncode, 0, f"STDOUT:\n{p1.stdout}\nSTDERR:\n{p1.stderr}")
            rep_clean = json.loads(clean_json.read_text(encoding="utf-8"))
            self.assertTrue(rep_clean["passed"])
            self.assertLess(rep_clean["worst_rest_mm"], 0.1)

            shifted_json = root / "shifted_report.json"
            p2 = subprocess.run(
                [
                    str(blender_exe), "-b", "--python-exit-code", "1",
                    "--python", str(WORKER), "--",
                    "--blend", str(blend_path),
                    "--glb", str(glb_shifted),
                    "--max-rest-mm", "1.0",
                    "--max-pose-mm", "1.0",
                    "--out-json", str(shifted_json),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(p2.returncode, 0, f"STDOUT:\n{p2.stdout}\nSTDERR:\n{p2.stderr}")
            rep_shifted = json.loads(shifted_json.read_text(encoding="utf-8"))
            self.assertFalse(rep_shifted["passed"])
            self.assertGreaterEqual(rep_shifted["worst_rest_mm"], 4.5)


if __name__ == "__main__":
    unittest.main()
