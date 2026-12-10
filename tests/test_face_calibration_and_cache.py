# SPDX-License-Identifier: Apache-2.0
"""Regression tests for stable calibration IDs (Issue #1) and build cache/review validation (Issue #2)."""

from __future__ import annotations
import importlib.util as _iu
import unittest as _ut
if _iu.find_spec('numpy') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')
if _iu.find_spec('cv2') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')


import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw, PngImagePlugin

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pipeline.face_expressions import cli as faceflow  # noqa: E402
from pipeline.face_expressions import landmarks  # noqa: E402


def _make_synthetic_face_rgba(size: int = 256) -> np.ndarray:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Oval pale skin face
    d.ellipse((32, 20, size - 32, size - 20), fill=(238, 212, 204, 255))
    # Two eyes (screen-left = Character R, screen-right = Character L)
    for cx in (int(size * 0.34), int(size * 0.66)):
        cy = int(size * 0.45)
        rx, ry = int(size * 0.11), int(size * 0.045)
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(250, 248, 246, 255))
        d.ellipse((cx - ry, cy - ry, cx + ry, cy + ry), fill=(90, 45, 50, 255))
        d.arc((cx - rx, cy - ry, cx + rx, cy + ry), 190, 350, fill=(38, 28, 32, 255), width=4)
        # Brow above eye
        d.line((cx - rx, cy - ry * 2, cx + rx, cy - ry * 2), fill=(52, 40, 44, 255), width=3)
    # Mouth
    mx, my, mw = size // 2, int(size * 0.72), int(size * 0.10)
    d.line((mx - mw, my, mx + mw, my), fill=(165, 92, 98, 255), width=3)
    return np.array(im, dtype=np.uint8)


def _save_png_with_meta(rgba: np.ndarray, path: Path, meta: dict[str, str]) -> None:
    info = PngImagePlugin.PngInfo()
    for k, v in meta.items():
        info.add_text(k, v)
    Image.fromarray(rgba, mode="RGBA").save(path, format="PNG", pnginfo=info)


def _author_reviewed_landmarks(doc: dict, cal: dict) -> dict:
    authored = json.loads(json.dumps(doc))
    authored["calibration_id"] = cal["id"]
    authored["projection"] = {
        k: cal[k] for k in ("world_to_chart", "chart_to_world", "resolution")
    }
    for side in ("R", "L"):
        eye = authored["eyes"][side]
        u = np.asarray(eye["upper"], dtype=float)
        l = np.asarray(eye["lower"], dtype=float)
        # Temporal -> nasal order: R runs left->right (inc x), L runs right->left (dec x)
        xs = u[:, 0] if side == "R" else u[::-1, 0]
        ys_u = u[:, 1] if side == "R" else u[::-1, 1]
        ys_l = l[:, 1] if side == "R" else l[::-1, 1]
        ys = ys_u + 0.61 * (ys_l - ys_u)
        eye["closed_ink"] = {
            "trace": [[float(x), float(y)] for x, y in zip(xs, ys)],
            "half_width": [[0.0, 0.0], [0.04, 0.035], [0.5, 0.04], [0.96, 0.025], [1.0, 0.0]],
            "lashes": [],
            "length": 1.0,
            "pin_from": 0.52,
            "thickness": 1.0,
            "reviewed": True,
            "trace_note": f"Synthetic regression trace for {side}",
        }
    authored["materials"] = {"FaceMat": {
        "layers": ["BlinkL", "BlinkR", "Mouth", "Round"],
        "albedo_inputs": [{"node": "Synthetic skin", "socket": "Base Color"}],
        "eye_effects": [],
    }}
    for part in [*authored["eyes"].values(), authored["mouth"]]:
        pts = np.asarray(part["upper"] + part["lower"])
        x0, y0 = pts.min(0) - .009
        x1, y1 = pts.max(0) + .009
        def rect(top, bottom):
            return [[x0, top], [x1, top], [x1, bottom], [x0, bottom]]
        part.update(cleanup_polygon=rect(y0, y1), cleanup_feather=.006,
                    skin_regions=[rect(y0-.035, y0-.020), rect(y1+.012, y1+.026)])
    authored["review"] = {
        "accepted": True,
        "front_confirmed": True,
        "method": "regression test",
        "notes": "Synthetic face verified",
    }
    return authored


class CalibrationAndCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.profile = landmarks.read(REPO_ROOT / "templates" / "face_expressions" / "profiles" / "stylized.json")
        self.profile["capture"]["resolution"] = 256
        self.source_asset = self.root / "hero.glb"
        self.source_asset.write_bytes(b"glTF\x02\x00\x00\x00synthetic-source-asset-v1")
        self.face_rgba = _make_synthetic_face_rgba(256)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _make_fake_blender(self, call_log: list[tuple[str, Path]]):
        counter = {"n": 0}

        def _fake_blender(exe, mode, source, job, folder):
            counter["n"] += 1
            call_log.append((mode, folder))
            folder = Path(folder)
            if mode == "prepare":
                frame = job["options"].get("frame")
                span = 0.25 if not frame else 0.25 * float(frame[2])
                cx = 0.0 if not frame else (float(frame[0]) - 0.5) * 0.25
                cy = 0.0 if not frame else (0.5 - float(frame[1])) * 0.25
                mat = np.eye(4)
                mat[0, 0] = 1.0 / span
                mat[1, 1] = -1.0 / span
                mat[2, 2] = 1.0 / span
                mat[:3, 3] = [0.5 - cx / span, 0.5 + cy / span, 0.0]
                img_rgba = self.face_rgba.copy()
                if frame:
                    # Simulate different framing producing slightly shifted pixels
                    img_rgba = np.roll(img_rgba, shift=4, axis=0)
                _save_png_with_meta(
                    img_rgba,
                    folder / "view_00.png",
                    {
                        "Date": f"2026-12-08T15:30:{counter['n']:02d}",
                        "RenderTime": f"00:0{counter['n']}.12",
                        "File": str(folder / "view_00.png"),
                    },
                )
                capture = {
                    "views": [
                        {
                            "world_to_chart": mat.tolist(),
                            "chart_to_world": np.linalg.inv(mat).tolist(),
                            "span": span,
                            "front": [0.0, -1.0, 0.0],
                            "up": [0.0, 0.0, 1.0],
                            "center": [cx, 0.0, cy],
                            "image": "view_00.png",
                        }
                    ],
                    "head": "Head",
                    "objects": ["Head"],
                    "topology": {"Head": "topo_sha_fake"},
                    "method": "mesh semantics",
                    "material_sources": {"FaceMat": "named albedo"},
                    "color_management": {
                        "view_transform": "Standard",
                        "look": "None",
                        "exposure": 0.0,
                        "gamma": 1.0,
                        "dither_intensity": 0.0,
                        "color_mode": "RGBA",
                        "film_transparent": True,
                    },
                    "originals": {
                        "Head": {
                            "basis": "basis_sha_fake",
                            "transform": np.eye(4).tolist(),
                            "uv": {"UVMap": "uv_sha_fake"},
                            "old_shapes": {},
                        }
                    },
                }
                landmarks.write(folder / "capture.json", capture)
                return

            if mode == "baseline":
                prev = folder / "previews"
                prev.mkdir(exist_ok=True)
                Image.fromarray(self.face_rgba[:, :, :3], mode="RGB").save(
                    prev / "source_neutral.png"
                )
                return

            if mode == "install":
                (folder / "expressions.blend").write_bytes(
                    b"BLENDER-v503-synthetic-expression-blend-payload"
                )
                return

            if mode == "verify":
                prev = folder / "previews"
                prev.mkdir(exist_ok=True)
                doc = job["landmarks"]
                base = self.face_rgba[:, :, :3].copy()
                Image.fromarray(base, mode="RGB").save(prev / "neutral.png")

                def _paint_box(arr: np.ndarray, pts: list[list[float]], color: tuple[int, int, int]) -> None:
                    a = np.asarray(pts)
                    lo = np.clip((a.min(0) * len(arr)).astype(int), 0, len(arr) - 1)
                    hi = np.clip((a.max(0) * len(arr)).astype(int) + 1, 1, len(arr))
                    arr[lo[1] : hi[1], lo[0] : hi[0]] = color

                pose_targets = {
                    "half": [("L", (160, 140, 140)), ("R", (160, 140, 140))],
                    "closed": [("L", (220, 195, 190)), ("R", (220, 195, 190))],
                    "wink_L": [("L", (220, 195, 190))],
                    "wink_R": [("R", (220, 195, 190))],
                    "brow_smile": [("mouth", (190, 110, 115))],
                    "A": [("mouth", (105, 45, 55))],
                    "O": [("mouth", (95, 40, 50))],
                    "E": [("mouth", (120, 55, 65))],
                    "half_clay": [("L",(160,140,140))],
                    "closed_clay": [("L",(220,195,190))],
                    "oblique_half": [("L",(160,140,140))],
                    "oblique_half_clay": [("L",(160,140,140))],
                    "oblique_closed": [("L", (220, 195, 190)), ("R", (220, 195, 190))],
                    "oblique_closed_albedo": [("L", (225, 205, 200)), ("R", (225, 205, 200))],
                    "oblique_closed_clay": [("L", (120, 120, 120)), ("R", (120, 120, 120))],
                }
                for key in doc["mouth"].get("poses", {}):
                    pose_targets["oblique_"+key] = pose_targets[key]
                for pose_name, regions in pose_targets.items():
                    frame = base.copy()
                    for reg, col in regions:
                        curves = doc["mouth"] if reg == "mouth" else doc["eyes"][reg]
                        _paint_box(frame, curves["upper"] + curves["lower"], col)
                    Image.fromarray(frame, mode="RGB").save(prev / f"{pose_name}.png")

                landmarks.write(folder / "blink_audit.json", {"status":"PASS","errors":[]})
                landmarks.write(
                    folder / "rig_qa.json",
                    {
                        "metrics": {"BlinkL_max_local_delta": 0.005},
                        "status": "PASS",
                        "errors": [],
                        "preview_chart_center": [0.5, 0.5],
                        "preview_chart_span": 1.0,
                        "oblique_camera": {"resolution": len(base)},
                    },
                )
                return

            raise AssertionError(f"Unexpected mode: {mode}")

        return _fake_blender

    def _prepare_args(self, work: Path, frame=None):
        return SimpleNamespace(
            mode="prepare",
            input=self.source_asset,
            work=work,
            blender="fake_blender",
            head=None,
            include=[],
            only_head=False,
            up=None,
            front=None,
            frame=frame,
            view=None,
            color_node=[],
        )

    def _build_args(self, work: Path, lm_path: Path, visual_review: Path | None = None):
        return SimpleNamespace(
            mode="build",
            input=self.source_asset,
            work=work,
            blender="fake_blender",
            legacy_eyes=False,
            landmarks=lm_path,
            visual_review=visual_review,
        )

    def test_calibration_id_stable_across_png_metadata_and_rejects_framing_change(self) -> None:
        calls: list[tuple[str, Path]] = []
        fake = self._make_fake_blender(calls)
        work_a = self.root / "work_a"
        work_b = self.root / "work_b"
        work_c = self.root / "work_c"

        with mock.patch.object(faceflow, "blender", side_effect=fake):
            faceflow.execute(self._prepare_args(work_a), work_a, self.source_asset, self.profile)
            faceflow.execute(self._prepare_args(work_b), work_b, self.source_asset, self.profile)
            faceflow.execute(
                self._prepare_args(work_c, frame=[0.5, 0.52, 0.75]),
                work_c,
                self.source_asset,
                self.profile,
            )

        prep_a = work_a / landmarks.read(work_a / "manifest.json")["prepared"]
        prep_b = work_b / landmarks.read(work_b / "manifest.json")["prepared"]
        prep_c = work_c / landmarks.read(work_c / "manifest.json")["prepared"]

        cal_a = landmarks.read(prep_a / "calibration.json")
        cal_b = landmarks.read(prep_b / "calibration.json")
        cal_c = landmarks.read(prep_c / "calibration.json")

        # Raw PNG bytes differ because PNG metadata timestamps differ,
        # yet pixel digest and calibration ID MUST stay identical.
        self.assertNotEqual(cal_a["neutral_sha256"], cal_b["neutral_sha256"])
        self.assertEqual(cal_a["neutral_rgba_sha256"], cal_b["neutral_rgba_sha256"])
        self.assertEqual(cal_a["id"], cal_b["id"])

        # Landmarks authored against work_a work directly against work_b!
        doc_a = _author_reviewed_landmarks(landmarks.read(prep_a / "face_landmarks.json"), cal_a)
        im_b = landmarks.verify_calibration(
            cal_b, prep_b / "neutral_face.png", expected_input_sha256=landmarks.digest(self.source_asset)
        )
        _, errs_b = landmarks.validate(doc_a, cal_b, self.profile, im_b)
        self.assertEqual(errs_b, [])

        # Changing framing MUST change calibration ID and reject old landmarks!
        self.assertNotEqual(cal_a["id"], cal_c["id"])
        im_c = landmarks.verify_calibration(cal_c, prep_c / "neutral_face.png")
        _, errs_c = landmarks.validate(doc_a, cal_c, self.profile, im_c)
        self.assertIn("stale calibration/matrix", errs_c)

        # Changing material socket catalog or --color-node overrides MUST invalidate calibration ID.
        cal_mat_changed = json.loads(json.dumps(cal_a))
        cal_mat_changed["material_sockets"] = {"FaceMat": {"NewNode": {"inputs": {"Color": "RGBA"}, "outputs": {}}}}
        self.assertNotEqual(landmarks.calibration_id(cal_mat_changed), cal_a["id"])
        cal_override_changed = json.loads(json.dumps(cal_a))
        cal_override_changed["color_nodes"] = {"FaceMat": "AltAlbedoNode"}
        self.assertNotEqual(landmarks.calibration_id(cal_override_changed), cal_a["id"])

        # File-level transfer integrity is still enforced when neutral_face.png is altered on disk.
        tampered = prep_b / "neutral_face.png"
        tampered_rgba = landmarks.pixels(tampered).copy()
        tampered_rgba[0, 0] = [1, 2, 3, 255]
        _save_png_with_meta(tampered_rgba, tampered, {"Date": "tampered"})
        with self.assertRaises(ValueError):
            landmarks.verify_calibration(cal_b, tampered)

        # Legacy v1 calibration (without neutral_rgba_sha256) remains backward-compatible.
        legacy_cal = {
            k: v
            for k, v in cal_a.items()
            if k not in ("id", "neutral_rgba_sha256", "neutral_size", "color_management")
        }
        legacy_cal["id"] = landmarks.canonical_json_sha256(legacy_cal)
        im_legacy = landmarks.verify_calibration(legacy_cal, prep_a / "neutral_face.png")
        self.assertEqual(im_legacy.shape, (256, 256, 4))

    def test_build_with_character_overrides_and_independent_wide_atlas(self) -> None:
        calls = []
        work = self.root / "work_custom"
        with mock.patch.object(faceflow, "blender", side_effect=self._make_fake_blender(calls)):
            faceflow.execute(self._prepare_args(work), work, self.source_asset, self.profile)
            prep = work / landmarks.read(work / "manifest.json")["prepared"]
            cal = landmarks.read(prep / "calibration.json")
            doc = _author_reviewed_landmarks(landmarks.read(prep / "face_landmarks.json"), cal)
            doc["rig_overrides"] = {"frown_drop_mouth_width": .04, "lip_wide_stretch": .10}
            mouth = doc["mouth"]
            mouth["poses"] = {"E": {"upper":mouth["upper"], "lower":mouth["lower"], "forward": .02}}
            mouth["interior"] = {"teeth":{"visible":False}}
            eye = doc["eyes"]["L"]
            eye["audit_x_range"] = [.36,.66]
            eye["geometry"] = {"depth_regions":eye["skin_regions"],"deform_polygon":eye["cleanup_polygon"]}
            lm_file = work / "character.json"
            landmarks.write(lm_file, doc)
            faceflow.execute(self._build_args(work, lm_file), work, self.source_asset, self.profile)
            state = landmarks.read(work / "manifest.json")
            build = work / state["build"]
            recorded = landmarks.read(build / "deliverables.json")
            self.assertIn("Wide.png", recorded["files"])
            self.assertIn("previews/oblique_E.png", recorded["files"])
            self.assertIn("E", landmarks.read(build/"render_gate.json")["mouth_target_guides"])
            metrics = landmarks.read(build/"paint_gate.json")["metrics"]
            self.assertEqual(metrics["BlinkL"]["motion"]["32"]["source"], "manual_x_range")
            self.assertEqual(metrics["Wide"]["contour_source"], "manual")
            self.assertFalse(metrics["Wide"]["interior"]["teeth"]["visible"])
            calls.clear()
            faceflow.execute(self._build_args(work, lm_file), work, self.source_asset, self.profile)
            self.assertEqual(calls, [])
            (build/"Wide.png").unlink()
            faceflow.execute(self._build_args(work, lm_file), work, self.source_asset, self.profile)
            self.assertEqual([mode for mode, _ in calls], ["baseline","install","verify"])
            self.assertTrue((build/"Wide.png").exists())

    def test_build_cache_verifies_deliverables_rebuilds_missing_blend_and_validates_review(self) -> None:
        calls: list[tuple[str, Path]] = []
        fake = self._make_fake_blender(calls)
        work = self.root / "work_cache"

        with mock.patch.object(faceflow, "blender", side_effect=fake):
            faceflow.execute(self._prepare_args(work), work, self.source_asset, self.profile)
            prep = work / landmarks.read(work / "manifest.json")["prepared"]
            cal = landmarks.read(prep / "calibration.json")
            doc = _author_reviewed_landmarks(landmarks.read(prep / "face_landmarks.json"), cal)
            lm_file = work / "authored_landmarks.json"
            landmarks.write(lm_file, doc)

            # 1. First build runs Blender and writes deliverables.json
            calls.clear()
            faceflow.execute(self._build_args(work, lm_file), work, self.source_asset, self.profile)
            self.assertEqual([m for m, _ in calls], ["baseline", "install", "verify"])
            manifest = landmarks.read(work / "manifest.json")
            build_dir = work / manifest["build"]
            build_id = manifest["build_id"]
            self.assertEqual(manifest["status"], "NEEDS_RENDER_REVIEW")
            self.assertTrue((build_dir / "expressions.blend").is_file())
            self.assertTrue((build_dir / "deliverables.json").is_file())
            ok, issues = faceflow.verify_build_cache(build_dir, build_id, cal["id"])
            self.assertTrue(ok, issues)

            # 2. Second build hits verified cache with 0 Blender calls
            calls.clear()
            faceflow.execute(self._build_args(work, lm_file), work, self.source_asset, self.profile)
            self.assertEqual(calls, [])

            # 3. Handover-style pruned cache (expressions.blend removed) MUST trigger rebuild
            (build_dir / "expressions.blend").unlink()
            ok, issues = faceflow.verify_build_cache(build_dir, build_id, cal["id"])
            self.assertFalse(ok)
            self.assertTrue(any("expressions.blend" in msg for msg in issues), issues)

            calls.clear()
            faceflow.execute(self._build_args(work, lm_file), work, self.source_asset, self.profile)
            self.assertEqual([m for m, _ in calls], ["baseline", "install", "verify"])
            self.assertTrue((build_dir / "expressions.blend").is_file())

            # 4. Missing deliverables.json or corrupted atlas MUST also trigger rebuild
            (build_dir / "BlinkR.png").write_bytes(b"corrupted")
            ok, issues = faceflow.verify_build_cache(build_dir, build_id, cal["id"])
            self.assertFalse(ok)
            self.assertTrue(any("BlinkR.png" in msg for msg in issues), issues)

            calls.clear()
            faceflow.execute(self._build_args(work, lm_file), work, self.source_asset, self.profile)
            self.assertEqual([m for m, _ in calls], ["baseline", "install", "verify"])

            # 5. Pre-existing invalid/stale visual_review.json MUST NOT yield PASS
            bad_reviews = [
                {"build_id": "wrong_id", "neutral_identity": True, "no_lash_ghost": True, "contact_and_winks": True, "mouth_and_oblique": True, "notes": "stale"},
                {"build_id": build_id, "neutral_identity": True, "no_lash_ghost": False, "contact_and_winks": True, "mouth_and_oblique": True, "notes": "incomplete"},
                {"build_id": build_id, "neutral_identity": True, "no_lash_ghost": True, "contact_and_winks": True, "mouth_and_oblique": True, "eye_effects_follow_lids": True, "skin_boundaries": True, "notes": "   "},
            ]
            for bad in bad_reviews:
                landmarks.write(build_dir / "visual_review.json", bad)
                calls.clear()
                faceflow.execute(self._build_args(work, lm_file), work, self.source_asset, self.profile)
                self.assertEqual(calls, [])
                m = landmarks.read(work / "manifest.json")
                self.assertEqual(m["status"], "NEEDS_RENDER_REVIEW")
                self.assertTrue(m.get("visual_review_warning"))

            # 6. Passing invalid --visual-review raises ValueError
            bad_path = work / "bad_review.json"
            landmarks.write(bad_path, bad_reviews[0])
            with self.assertRaises(ValueError):
                faceflow.execute(
                    self._build_args(work, lm_file, visual_review=bad_path),
                    work,
                    self.source_asset,
                    self.profile,
                )

            # 7. Passing valid --visual-review promotes status to PASS and clears warning
            good_path = work / "good_review.json"
            landmarks.write(
                good_path,
                {
                    "build_id": build_id,
                    "neutral_identity": True,
                    "no_lash_ghost": True,
                    "contact_and_winks": True,
                    "mouth_and_oblique": True,
                    "eye_effects_follow_lids": True,
                    "skin_boundaries": True,
                    "notes": "Verified neutral, blinks, winks, and A/O/E previews.",
                },
            )
            calls.clear()
            faceflow.execute(
                self._build_args(work, lm_file, visual_review=good_path),
                work,
                self.source_asset,
                self.profile,
            )
            self.assertEqual(calls, [])
            m_pass = landmarks.read(work / "manifest.json")
            self.assertEqual(m_pass["status"], "PASS")
            self.assertIsNone(m_pass.get("visual_review_warning"))

            # 8. Subsequent cached build keeps PASS when visual_review.json is valid
            faceflow.execute(self._build_args(work, lm_file), work, self.source_asset, self.profile)
            self.assertEqual(landmarks.read(work / "manifest.json")["status"], "PASS")

    def test_live_blender_double_prepare_produces_identical_calibration_id(self) -> None:
        blender_exe = (
            os.environ.get("HELLO_3DNEKO_BLENDER_EXE")
            or os.environ.get("BLENDER_BIN")
            or shutil.which("blender")
        )
        if blender_exe and not Path(blender_exe).is_file() and not shutil.which(blender_exe):
            blender_exe = None
        if not blender_exe or not Path(blender_exe).is_file():
            self.skipTest("Blender executable not configured for live capture test")

        # Generate a minimal procedural textured Head .blend inside temp dir (zero private assets)
        synth_blend = self.root / "synth_head.blend"
        tex_png = self.root / "synth_face_albedo.png"
        Image.fromarray(self.face_rgba, mode="RGBA").save(tex_png)
        gen_script = self.root / "make_synth_head.py"
        gen_script.write_text(
            "\n".join(
                [
                    "import bpy, sys",
                    "out_blend, tex_path = sys.argv[-2], sys.argv[-1]",
                    "bpy.ops.wm.read_factory_settings(use_empty=True)",
                    "bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.12, location=(0, 0, 1.5))",
                    "obj = bpy.context.active_object",
                    "obj.name = 'Head'",
                    "mat = bpy.data.materials.new('HeadMat')",
                    "mat.use_nodes = True",
                    "nt = mat.node_tree",
                    "bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')",
                    "tex = nt.nodes.new('ShaderNodeTexImage')",
                    "tex.name = 'Face Albedo'",
                    "img = bpy.data.images.load(tex_path)",
                    "img.pack()",
                    "tex.image = img",
                    "nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])",
                    "obj.data.materials.append(mat)",
                    "bpy.ops.wm.save_as_mainfile(filepath=out_blend)",
                ]
            ),
            encoding="utf-8",
        )
        res = subprocess.run(
            [
                blender_exe,
                "--background",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python",
                str(gen_script),
                "--",
                str(synth_blend),
                str(tex_png),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stdout + "\n" + res.stderr)

        live_profile = self.root / "live_profile.json"
        p = landmarks.read(REPO_ROOT / "templates" / "face_expressions" / "profiles" / "stylized.json")
        p["capture"]["resolution"] = 256
        p["capture"]["azimuths"] = 4
        landmarks.write(live_profile, p)

        work_1 = self.root / "live_1"
        work_2 = self.root / "live_2"
        work_3 = self.root / "live_3"
        for work, extra in [
            (work_1, ["--front", "0", "-1", "0"]),
            (work_2, ["--front", "0", "-1", "0"]),
            (work_3, ["--front", "0", "-1", "0", "--frame", "0.5", "0.55", "0.8"]),
        ]:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "run_pipeline.py"),
                    "face-expressions",
                    "prepare",
                    "--input",
                    str(synth_blend),
                    "--work",
                    str(work),
                    "--blender",
                    blender_exe,
                    "--profile",
                    str(live_profile),
                    *extra,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)

        cal_1 = landmarks.read(work_1 / landmarks.read(work_1 / "manifest.json")["prepared"] / "calibration.json")
        cal_2 = landmarks.read(work_2 / landmarks.read(work_2 / "manifest.json")["prepared"] / "calibration.json")
        cal_3 = landmarks.read(work_3 / landmarks.read(work_3 / "manifest.json")["prepared"] / "calibration.json")

        self.assertEqual(cal_1["neutral_rgba_sha256"], cal_2["neutral_rgba_sha256"])
        self.assertEqual(cal_1["id"], cal_2["id"])
        self.assertNotEqual(cal_1["id"], cal_3["id"])

        # Real end-to-end reuse: landmarks from live_1 pass validation against live_2,
        # and are rejected as stale against live_3 (altered --frame).
        prep_1 = work_1 / landmarks.read(work_1 / "manifest.json")["prepared"]
        prep_2 = work_2 / landmarks.read(work_2 / "manifest.json")["prepared"]
        prep_3 = work_3 / landmarks.read(work_3 / "manifest.json")["prepared"]
        doc_1 = _author_reviewed_landmarks(landmarks.read(prep_1 / "face_landmarks.json"), cal_1)
        im_2 = landmarks.verify_calibration(cal_2, prep_2 / "neutral_face.png")
        _, errs_2 = landmarks.validate(doc_1, cal_2, p, im_2)
        self.assertNotIn("stale calibration/matrix", errs_2)

        im_3 = landmarks.verify_calibration(cal_3, prep_3 / "neutral_face.png")
        _, errs_3 = landmarks.validate(doc_1, cal_3, p, im_3)
        self.assertIn("stale calibration/matrix", errs_3)

        # Also verify eye_study.py sheet accepts doc_1 against prep_2 (different directory, same calibration_id)
        doc_1_file = self.root / "doc_from_live_1.json"
        landmarks.write(doc_1_file, doc_1)
        study_out = self.root / "study_on_live_2"
        study_proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "run_pipeline.py"),
                "face-expressions",
                "study",
                "sheet",
                "--prepared",
                str(prep_2),
                "--landmarks",
                str(doc_1_file),
                "--profile",
                str(live_profile),
                "--out",
                str(study_out),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(study_proc.returncode, 0, study_proc.stdout + "\n" + study_proc.stderr)
        self.assertTrue((study_out / "eyes.png").is_file())

    def test_external_dependency_change_invalidates_prepare_cache_and_calibration(self):
        """Offline verification that unpacked external textures invalidate prepare cache and calibration ID."""
        ext_png = self.root / "external_albedo.png"
        Image.fromarray(self.face_rgba, mode="RGBA").save(ext_png)
        ext_sha = landmarks.digest(ext_png)
        deps = [
            {
                "kind": "image",
                "name": "external_albedo.png",
                "raw_filepath": "//external_albedo.png",
                "path": str(ext_png.resolve()),
                "missing": False,
                "size": int(ext_png.stat().st_size),
                "sha256": ext_sha,
            }
        ]
        prep_dir = self.root / "prepare_ext"
        prep_dir.mkdir()
        neutral_path = prep_dir / "neutral_face.png"
        Image.fromarray(self.face_rgba, mode="RGBA").save(neutral_path)
        source_id = landmarks.digest(self.source_asset)
        cal = {
            "version": 1,
            "input_sha256": source_id,
            "external_dependencies": deps,
            "external_dependency_sha256": landmarks.external_dependency_digest(deps),
            "head": "Head",
            "objects": ["Head"],
            "topology": {"Head": "topo"},
            "originals": {"Head": {}},
            "material_sources": {"HeadMat": "named albedo"},
            "material_sockets": {"HeadMat": {}},
            "color_nodes": {},
            "color_management": {},
            "resolution": 256,
            "neutral_size": [256, 256],
            "world_to_chart": np.eye(4).tolist(),
            "chart_to_world": np.eye(4).tolist(),
            "span": 1.0,
            "front": [0, -1, 0],
            "up": [0, 0, 1],
            "center": [0, 0, 0],
            "neutral_sha256": landmarks.digest(neutral_path),
            "neutral_rgba_sha256": landmarks.rgba_digest(self.face_rgba),
        }
        cal["id"] = landmarks.calibration_id(cal)
        landmarks.write(prep_dir / "calibration.json", cal)
        landmarks.write(prep_dir / "face_landmarks.json", {"calibration_id": cal["id"]})
        (prep_dir / "landmark_overlay.png").write_bytes(b"overlay")
        (prep_dir / "view_candidates.jpg").write_bytes(b"views")

        ok, issues = faceflow.verify_prepare_cache(prep_dir, source_id, expected_source_path=self.source_asset)
        self.assertTrue(ok, issues)

        # Mutate the external PNG without touching source_asset.
        tinted = self.face_rgba.copy()
        tinted[:, :, 0] = np.clip(tinted[:, :, 0].astype(int) - 25, 0, 255).astype(np.uint8)
        Image.fromarray(tinted, mode="RGBA").save(ext_png)

        ok_after, issues_after = faceflow.verify_prepare_cache(
            prep_dir, source_id, expected_source_path=self.source_asset
        )
        self.assertFalse(ok_after)
        self.assertTrue(any("External dependency changed" in msg for msg in issues_after), issues_after)
        with self.assertRaisesRegex(ValueError, "External dependency changed"):
            landmarks.verify_calibration(
                cal, neutral_path, expected_input_sha256=source_id, expected_source_path=self.source_asset
            )

        # New dependency hash must change calibration_id even if pixels were untouched.
        new_deps = [dict(deps[0], sha256=landmarks.digest(ext_png))]
        cal_new = dict(cal, external_dependencies=new_deps, external_dependency_sha256=landmarks.external_dependency_digest(new_deps))
        self.assertNotEqual(landmarks.calibration_id(cal_new), cal["id"])

        # Missing external PNG must also invalidate cache.
        ext_png.unlink()
        ok_missing, issues_missing = faceflow.verify_prepare_cache(
            prep_dir, source_id, expected_source_path=self.source_asset
        )
        self.assertFalse(ok_missing)
        self.assertTrue(any("External dependency missing" in msg for msg in issues_missing), issues_missing)

    def test_live_blender_unpacked_texture_invalidates_prepare_cache(self):
        """Real Blender test: replacing an unpacked external PNG invalidates prepare cache in the same workspace."""
        blender_exe = (
            os.environ.get("HELLO_3DNEKO_BLENDER_EXE")
            or os.environ.get("BLENDER_BIN")
            or shutil.which("blender")
        )
        if blender_exe and not Path(blender_exe).is_file() and not shutil.which(blender_exe):
            blender_exe = None
        if not blender_exe or not Path(blender_exe).is_file():
            self.skipTest("Blender executable not configured for live capture test")

        synth_blend = self.root / "synth_unpacked.blend"
        tex_png = self.root / "unpacked_albedo.png"
        Image.fromarray(self.face_rgba, mode="RGBA").save(tex_png)
        gen_script = self.root / "make_unpacked_head.py"
        gen_script.write_text(
            "\n".join(
                [
                    "import bpy, sys",
                    "out_blend, tex_path = sys.argv[-2], sys.argv[-1]",
                    "bpy.ops.wm.read_factory_settings(use_empty=True)",
                    "bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.12, location=(0, 0, 1.5))",
                    "obj = bpy.context.active_object",
                    "obj.name = 'Head'",
                    "mat = bpy.data.materials.new('HeadMat')",
                    "mat.use_nodes = True",
                    "nt = mat.node_tree",
                    "bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')",
                    "tex = nt.nodes.new('ShaderNodeTexImage')",
                    "tex.name = 'Face Albedo'",
                    "img = bpy.data.images.load(tex_path)",
                    "tex.image = img",
                    "nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])",
                    "obj.data.materials.append(mat)",
                    "bpy.ops.wm.save_as_mainfile(filepath=out_blend, relative_remap=True)",
                ]
            ),
            encoding="utf-8",
        )
        res = subprocess.run(
            [
                blender_exe, "--background", "--factory-startup", "--python-exit-code", "1",
                "--python", str(gen_script), "--", str(synth_blend), str(tex_png),
            ],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(res.returncode, 0, res.stdout + "\n" + res.stderr)

        live_profile = self.root / "live_unpacked_profile.json"
        p = landmarks.read(REPO_ROOT / "templates" / "face_expressions" / "profiles" / "stylized.json")
        p["capture"]["resolution"] = 256
        p["capture"]["azimuths"] = 4
        landmarks.write(live_profile, p)

        def run_prepare(work_dir):
            return subprocess.run(
                [
                    sys.executable, str(REPO_ROOT / "run_pipeline.py"), "face-expressions", "prepare",
                    "--input", str(synth_blend), "--work", str(work_dir),
                    "--blender", blender_exe, "--profile", str(live_profile),
                    "--front", "0", "-1", "0",
                ],
                capture_output=True, text=True, check=False,
            )

        work_same = self.root / "unpacked_same"
        r1 = run_prepare(work_same)
        self.assertEqual(r1.returncode, 0, r1.stdout + "\n" + r1.stderr)
        prep_dir = work_same / landmarks.read(work_same / "manifest.json")["prepared"]
        cal_1 = landmarks.read(prep_dir / "calibration.json")
        self.assertTrue(cal_1.get("external_dependencies"))
        self.assertEqual(cal_1["external_dependencies"][0]["sha256"], landmarks.digest(tex_png))

        # Replace only the external PNG without modifying the .blend file.
        alt_rgba = self.face_rgba.copy()
        alt_rgba[:, :, 0] = np.clip(alt_rgba[:, :, 0].astype(int) - 45, 0, 255).astype(np.uint8)
        alt_rgba[:, :, 2] = np.clip(alt_rgba[:, :, 2].astype(int) + 35, 0, 255).astype(np.uint8)
        Image.fromarray(alt_rgba, mode="RGBA").save(tex_png)

        # Stale calibration must immediately fail verification before build can proceed.
        with self.assertRaisesRegex(ValueError, "External dependency changed"):
            landmarks.verify_calibration(
                cal_1, prep_dir / "neutral_face.png",
                expected_input_sha256=landmarks.digest(synth_blend),
                expected_source_path=synth_blend,
            )

        # Re-running prepare in the SAME workspace must invalidate cache and match an empty workspace.
        r2 = run_prepare(work_same)
        self.assertEqual(r2.returncode, 0, r2.stdout + "\n" + r2.stderr)
        cal_2 = landmarks.read(
            work_same / landmarks.read(work_same / "manifest.json")["prepared"] / "calibration.json"
        )
        self.assertNotEqual(cal_1["neutral_rgba_sha256"], cal_2["neutral_rgba_sha256"])
        self.assertNotEqual(cal_1["id"], cal_2["id"])

        work_fresh = self.root / "unpacked_fresh"
        r_fresh = run_prepare(work_fresh)
        self.assertEqual(r_fresh.returncode, 0, r_fresh.stdout + "\n" + r_fresh.stderr)
        cal_fresh = landmarks.read(
            work_fresh / landmarks.read(work_fresh / "manifest.json")["prepared"] / "calibration.json"
        )
        self.assertEqual(cal_2["neutral_rgba_sha256"], cal_fresh["neutral_rgba_sha256"])
        self.assertEqual(cal_2["id"], cal_fresh["id"])


if __name__ == "__main__":
    unittest.main()
