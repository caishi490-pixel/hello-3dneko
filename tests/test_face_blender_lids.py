# SPDX-License-Identifier: Apache-2.0
"""Headless Blender regression using only a generated split strip and synthetic landmarks."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def run_fixture(folder):
    import bpy
    import numpy as np
    sys.path[:0] = [str(ROOT/"blender_scripts"/"face_expressions"), str(ROOT)]
    from install import install
    from scene import source_fingerprint, topology
    from verify import verify

    job = json.loads((folder/"job.json").read_text())
    eye = job["landmarks"]["eyes"]["L"]
    cx, cy = np.asarray(eye["upper"]+eye["lower"]).mean(0)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    xyz, faces = [], []
    for xs in (np.linspace(0,cx,73),np.linspace(cx,1,37)):
        offset = len(xyz)
        for y in np.linspace(0,1,97):
            for x in xs:
                z = .025*np.exp(-((x-cx)/.012)**2-((y-cy)/.025)**2)
                xyz.append((x,y,z))
        for row in range(96):
            for col in range(len(xs)-1):
                a = offset + row*len(xs)+col
                faces.append((a,a+1,a+1+len(xs),a+len(xs)))
    mesh = bpy.data.meshes.new("Two UV islands")
    mesh.from_pydata(xyz, [], faces)
    mesh.update()
    mesh.uv_layers.new(name="Original UV")
    mat = bpy.data.materials.new("FaceMat")
    mat.use_nodes = True
    mat.node_tree.nodes.get("Principled BSDF").name = "Synthetic skin"
    mesh.materials.append(mat)
    objs = []
    for name in ("Head", "Bangs"):
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        objs.append(obj)
    bpy.context.view_layer.update()
    eye_names = [o.name for o in objs]
    job["calibration"] = dict(head="Head", objects=eye_names, world_to_chart=np.eye(4).tolist(),
                              chart_to_world=np.eye(4).tolist(), span=1, front=[0,0,1],up=[0,-1,0],
                              topology={o.name:topology(o) for o in objs},
                              originals={o.name:source_fingerprint(o) for o in objs})
    install(job,folder)
    bpy.ops.wm.open_mainfile(filepath=str(folder/"expressions.blend"))
    verify(job,folder)


class BlenderLidTests(unittest.TestCase):
    def test_saved_lids_follow_or_freeze_and_keep_split_edges_closed(self):
        import importlib.util
        for _dep in ('numpy', 'scipy', 'cv2'):
            if importlib.util.find_spec(_dep) is None:
                self.skipTest('Install optional face-expressions dependencies (pip install -e .[face])')
        import numpy as np
        from pipeline.face_expressions.landmarks import proposal, read, refresh_colors
        from pipeline.face_expressions.paint import draw_atlases
        from tests.test_face_calibration_and_cache import _author_reviewed_landmarks, _make_synthetic_face_rgba
        exe = os.getenv("HELLO_3DNEKO_BLENDER_EXE") or os.getenv("BLENDER_BIN") or shutil.which("blender")
        if exe and not Path(exe).is_file() and not shutil.which(exe):
            exe = None
        if not exe:
            self.skipTest("Blender executable not configured")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            profile = read(ROOT/"templates/face_expressions/profiles/stylized.json")
            profile.update(depth_resolution=128, preview_resolution=32, preview_samples=1)
            im = _make_synthetic_face_rgba(256)
            cal = dict(id="synthetic",resolution=256,world_to_chart=np.eye(4).tolist(),
                       chart_to_world=np.eye(4).tolist())
            doc = _author_reviewed_landmarks(proposal(im,cal,profile),cal)
            refresh_colors(doc,im)
            draw_atlases(im,doc,profile,folder)
            doc.setdefault("rig_overrides", {})["lid_smoothing_xy_enabled"] = False
            doc["eyes"]["R"].setdefault("geometry",{}).update(lid_smoothing_z_enabled=False,lid_drop_eye_height=0)
            eye = doc["eyes"]["L"]
            cx,cy = np.asarray(eye["upper"]+eye["lower"]).mean(0)
            ring = [[cx+dx,cy+dy] for dx,dy in ((-.012,-.012),(.012,-.012),(.012,.012),(-.012,.012))]
            doc["protected"] = [dict(name="mark",polygon=ring,geometry="paint_only"),
                                dict(name="clip",polygon=ring,geometry="freeze",objects=["Bangs"])]
            (folder/"job.json").write_text(json.dumps(dict(profile=profile,landmarks=doc,host_python=sys.executable)))
            result = subprocess.run([exe,"--background","--factory-startup","--threads","2","--python-exit-code","1",
                                     "--python",str(Path(__file__).resolve()),"--",tmp],
                                    capture_output=True,text=True,errors="replace")
            self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-5000:])
            qa = read(folder/"rig_qa.json")
            self.assertEqual(qa["errors"],[])
            self.assertEqual(qa["status"],"PASS")
            self.assertEqual(
                qa["metrics"]["preview_denoising"],
                {"requested": False, "enabled": False, "fallback_reason": None},
            )
            axis = np.asarray(qa["oblique_camera"]["matrix_world"])[:3,2]
            self.assertAlmostEqual(np.rad2deg(np.arccos(axis[2])),29.,places=3)
            audit = read(folder/"blink_audit.json")
            self.assertEqual(audit["status"],"PASS")
            self.assertEqual(qa["metrics"]["lid_smoothing"],audit["lid_smoothing"])
            self.assertEqual(audit["lid_smoothing"]["R"],dict(lid_smoothing_xy_enabled=False,lid_smoothing_z_enabled=False))
            self.assertEqual(qa["metrics"]["BlinkR_max_local_delta"],0.)
            for frame in audit["geometry"].values():
                self.assertTrue(frame["eyes"]["L"]["sculpted"])
                self.assertFalse(frame["eyes"]["R"]["sculpted"])
                self.assertLess(frame["eyes"]["L"]["residual_max_W"],.02)
                for part in frame["objects"].values():
                    self.assertEqual(part["seam"]["max_added_gap"],0.)
            objects = qa["metrics"]["lid_surfaces"]
            for report in objects.values():
                self.assertEqual(report["paired_edges"],96)
                for seam in report["blink"].values():
                    self.assertEqual(seam["max_added_gap"],0)
                    self.assertEqual(seam["max_delta_difference"],0)
            mark, = objects["Head"]["regions"]
            self.assertGreater(mark["poses"]["BlinkL"]["max_inside_delta_chart"],.001)
            clip = objects["Bangs"]["regions"][1]
            self.assertGreater(clip["crossing_edges"],0)
            for pose in clip["poses"].values():
                self.assertEqual(pose["max_inside_delta_chart"],0)

    def test_cycles_denoiser_defaults_off_and_falls_back_on_missing_oidn(self):
        """Offline unit test: Cycles verification defaults denoising off and falls back cleanly without OIDN."""
        import importlib.util
        import io
        import types
        from contextlib import redirect_stderr

        class _FakeEnumItem:
            def __init__(self, identifier):
                self.identifier = identifier

        class _FakeProp:
            def __init__(self, items):
                self.enum_items = [_FakeEnumItem(x) for x in items]

        class _FakeCycles:
            def __init__(self, items=("OPENIMAGEDENOISE",)):
                self.use_denoising = True
                self.denoiser = "OPENIMAGEDENOISE"
                self.bl_rna = types.SimpleNamespace(properties={"denoiser": _FakeProp(items)})

        fake_scene = types.SimpleNamespace(
            render=types.SimpleNamespace(engine="CYCLES", filepath=""),
            cycles=_FakeCycles(),
        )
        render_calls = []

        def _fake_render(write_still=False):
            render_calls.append((fake_scene.cycles.use_denoising, write_still))
            if fake_scene.cycles.use_denoising:
                raise RuntimeError("Failed to denoise, build has no OpenImageDenoise support")

        fake_bpy = types.SimpleNamespace(
            app=types.SimpleNamespace(build_options=types.SimpleNamespace(openimagedenoise=True)),
            context=types.SimpleNamespace(scene=fake_scene),
            ops=types.SimpleNamespace(render=types.SimpleNamespace(render=_fake_render)),
        )
        fake_mathutils = types.SimpleNamespace(Vector=lambda *a, **kw: a)

        prev_bpy = sys.modules.get("bpy")
        prev_mu = sys.modules.get("mathutils")
        try:
            sys.modules["bpy"] = fake_bpy
            sys.modules["mathutils"] = fake_mathutils
            spec = importlib.util.spec_from_file_location(
                "_test_face_scene_mod",
                ROOT / "blender_scripts" / "face_expressions" / "scene.py",
            )
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)

            # 1. Default profile leaves denoising OFF.
            state_default = mod.configure_preview_denoising(fake_scene, {})
            self.assertFalse(fake_scene.cycles.use_denoising)
            self.assertEqual(
                state_default,
                {"requested": False, "enabled": False, "fallback_reason": None},
            )

            # 2. Explicitly requested denoising on build_options.openimagedenoise=False falls back upfront.
            fake_bpy.app.build_options.openimagedenoise = False
            buf = io.StringIO()
            with redirect_stderr(buf):
                state_no_oidn = mod.configure_preview_denoising(fake_scene, {"preview_denoising": True})
            self.assertFalse(fake_scene.cycles.use_denoising)
            self.assertTrue(state_no_oidn["requested"])
            self.assertFalse(state_no_oidn["enabled"])
            self.assertIn("OpenImageDenoise", state_no_oidn["fallback_reason"])
            self.assertIn("falling back", buf.getvalue())

            # 3. Runtime OIDN failure during render() disables denoising, logs warning, and retries once.
            fake_bpy.app.build_options.openimagedenoise = True
            state_rt = mod.configure_preview_denoising(fake_scene, {"preview_denoising": True})
            self.assertTrue(fake_scene.cycles.use_denoising)
            self.assertTrue(state_rt["enabled"])
            buf2 = io.StringIO()
            with redirect_stderr(buf2):
                mod.render(Path("dummy.png"), denoising_state=state_rt)
            self.assertFalse(fake_scene.cycles.use_denoising)
            self.assertFalse(state_rt["enabled"])
            self.assertIn("OpenImageDenoise", state_rt["fallback_reason"])
            self.assertIn("falling back", buf2.getvalue())
            self.assertEqual(render_calls, [(True, True), (False, True)])
        finally:
            if prev_bpy is None:
                sys.modules.pop("bpy", None)
            else:
                sys.modules["bpy"] = prev_bpy
            if prev_mu is None:
                sys.modules.pop("mathutils", None)
            else:
                sys.modules["mathutils"] = prev_mu

    def test_public_curved_head_with_uv_seams_and_sculpted_lashes_end_to_end(self):
        """Public reproducible end-to-end sample: curved head with split UV seams and sculpted 3D lashes on both eyes."""
        import importlib.util
        for _dep in ("numpy", "scipy", "cv2"):
            if importlib.util.find_spec(_dep) is None:
                self.skipTest("Install optional face-expressions dependencies (pip install -e .[face])")
        import numpy as np
        from PIL import Image, ImageDraw
        from pipeline.face_expressions.landmarks import read, write, refresh_colors
        from pipeline.face_expressions.eye_ink import blank_ink
        from pipeline.face_expressions.cli import board

        exe = os.getenv("HELLO_3DNEKO_BLENDER_EXE") or os.getenv("BLENDER_BIN") or shutil.which("blender")
        if exe and not Path(exe).is_file() and not shutil.which(exe):
            exe = None
        if not exe:
            self.skipTest("Blender executable not configured")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            n = 512
            # Render a clean 512x512 procedural face texture aligned with chart coordinates (cx, cy).
            yy, xx = np.mgrid[:n, :n].astype(np.float32) / n
            img = np.zeros((n, n, 4), dtype=np.uint8)
            skin_r = np.clip(242 - 12 * ((xx - 0.5) ** 2 + (yy - 0.45) ** 2) * 4, 210, 250)
            skin_g = np.clip(213 - 14 * ((xx - 0.5) ** 2 + (yy - 0.45) ** 2) * 4, 180, 230)
            skin_b = np.clip(193 - 12 * ((xx - 0.5) ** 2 + (yy - 0.45) ** 2) * 4, 165, 215)
            # Add warm upper-lid blush and cheek tint to exercise skin continuity & upper_tint.
            for ex in (0.34, 0.66):
                blush = np.exp(-(((xx - ex) / 0.085) ** 2 + ((yy - 0.385) / 0.032) ** 2))
                skin_r = np.clip(skin_r + 6 * blush, 0, 255)
                skin_g = np.clip(skin_g - 14 * blush, 0, 255)
                skin_b = np.clip(skin_b - 16 * blush, 0, 255)
                cheek = np.exp(-(((xx - ex) / 0.08) ** 2 + ((yy - 0.58) / 0.055) ** 2))
                skin_r = np.clip(skin_r + 5 * cheek, 0, 255)
                skin_g = np.clip(skin_g - 10 * cheek, 0, 255)
                skin_b = np.clip(skin_b - 10 * cheek, 0, 255)
            img[:, :, 0] = skin_r.astype(np.uint8)
            img[:, :, 1] = skin_g.astype(np.uint8)
            img[:, :, 2] = skin_b.astype(np.uint8)
            img[:, :, 3] = 255

            pil = Image.fromarray(img, mode="RGBA")
            draw = ImageDraw.Draw(pil)

            def pt(x, y):
                return (int(round(x * n)), int(round(y * n)))

            for ex in (0.34, 0.66):
                # Eyebrow
                draw.line(
                    [pt(ex - 0.085, 0.345), pt(ex, 0.325), pt(ex + 0.085, 0.345)],
                    fill=(72, 54, 48, 255),
                    width=5,
                )
                # Eye aperture (sclera + iris + pupil + dark lashes)
                draw.ellipse([pt(ex - 0.075, 0.405), pt(ex + 0.075, 0.478)], fill=(248, 248, 252, 255))
                draw.ellipse([pt(ex - 0.038, 0.408), pt(ex + 0.038, 0.475)], fill=(78, 128, 198, 255))
                draw.ellipse([pt(ex - 0.017, 0.425), pt(ex + 0.017, 0.458)], fill=(24, 30, 44, 255))
                draw.ellipse([pt(ex - 0.022, 0.422), pt(ex - 0.010, 0.434)], fill=(255, 255, 255, 255))
                upper_pts = [
                    pt(ex + dx, 0.44 - 0.038 * (1.0 - (dx / 0.078) ** 2))
                    for dx in np.linspace(-0.078, 0.078, 13)
                ]
                lower_pts = [
                    pt(ex + dx, 0.44 + 0.036 * (1.0 - (dx / 0.078) ** 2))
                    for dx in np.linspace(-0.078, 0.078, 13)
                ]
                draw.line(upper_pts, fill=(32, 24, 26, 255), width=6)
                draw.line(lower_pts, fill=(76, 58, 56, 255), width=2)

            # Beauty mark under character-left eye (viewer right) to test paint_only protection
            draw.ellipse([pt(0.70, 0.515), pt(0.714, 0.529)], fill=(58, 40, 38, 255))
            # Neutral lips
            draw.line(
                [pt(0.415, 0.695), pt(0.46, 0.688), pt(0.50, 0.692), pt(0.54, 0.688), pt(0.585, 0.695)],
                fill=(196, 108, 106, 255),
                width=5,
            )
            tex_path = root / "public_head_albedo.png"
            pil.save(tex_path)

            # Build the curved 3D head .blend with split UV seams cutting through BOTH eye sockets
            # and sculpted 3D upper eyelash ridges on BOTH eyes.
            head_blend = root / "public_curved_head.blend"
            gen_script = root / "build_public_head.py"
            gen_script.write_text(
                "\n".join(
                    [
                        "import bpy, sys, numpy as np",
                        "out_blend, tex_path = sys.argv[-2], sys.argv[-1]",
                        "bpy.ops.wm.read_factory_settings(use_empty=True)",
                        "half = 0.10",
                        "span = 2.0 * half * 1.09",
                        "xs_a = np.linspace(-half, (0.34 - 0.5) * span, 52)",
                        "xs_b = np.linspace((0.34 - 0.5) * span, (0.66 - 0.5) * span, 64)",
                        "xs_c = np.linspace((0.66 - 0.5) * span, half, 52)",
                        "zs = np.linspace(-half, half, 160)",
                        "eye_w = 0.156",
                        "eye_w_world = eye_w * span",
                        "verts, faces, uvs = [], [], []",
                        "def eval_y(x, z):",
                        "    nx, nz = x / half, z / half",
                        "    cx = 0.5 + x / span",
                        "    cy = 0.5 - z / span",
                        "    y = -0.105 * np.cos(1.18 * nx) * np.cos(0.85 * nz)",
                        "    # Gentle brow ridge and cheeks",
                        "    y -= 0.004 * np.exp(-((cy - 0.335) / 0.04) ** 2) * np.exp(-((cx - 0.5) / 0.28) ** 2)",
                        "    y -= 0.003 * np.exp(-((cy - 0.58) / 0.08) ** 2) * np.exp(-((abs(cx - 0.5) - 0.18) / 0.10) ** 2)",
                        "    # Sculpted 3D upper eyelash ridge on BOTH eyes",
                        "    for ex in (0.34, 0.66):",
                        "        dx = (cx - ex) / 0.078",
                        "        if abs(dx) <= 1.0:",
                        "            y_up = 0.44 - 0.038 * (1.0 - dx * dx)",
                        "            env_x = max(0.0, 1.0 - dx * dx) ** 0.5",
                        "            y -= 0.072 * eye_w_world * env_x * np.exp(-((cy - y_up) / 0.0045) ** 2)",
                        "    return float(y)",
                        "for strip in (xs_a, xs_b, xs_c):",
                        "    offset = len(verts)",
                        "    for z in zs:",
                        "        for x in strip:",
                        "            verts.append((float(x), eval_y(x, z), float(z)))",
                        "            uvs.append((float(0.5 + x / span), float(0.5 + z / span)))",
                        "    cols = len(strip)",
                        "    for r in range(len(zs) - 1):",
                        "        for c in range(cols - 1):",
                        "            a = offset + r * cols + c",
                        "            faces.append((a, a + 1, a + 1 + cols, a + cols))",
                        "mesh = bpy.data.meshes.new('HeadMesh')",
                        "mesh.from_pydata(verts, [], faces)",
                        "mesh.update()",
                        "uv_layer = mesh.uv_layers.new(name='UVMap')",
                        "for poly in mesh.polygons:",
                        "    for loop_idx in poly.loop_indices:",
                        "        v_idx = mesh.loops[loop_idx].vertex_index",
                        "        uv_layer.data[loop_idx].uv = uvs[v_idx]",
                        "obj = bpy.data.objects.new('Head', mesh)",
                        "bpy.context.scene.collection.objects.link(obj)",
                        "mat = bpy.data.materials.new('FaceMat')",
                        "mat.use_nodes = True",
                        "nt = mat.node_tree",
                        "bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')",
                        "bsdf.inputs['Roughness'].default_value = 0.35",
                        "tex = nt.nodes.new('ShaderNodeTexImage')",
                        "tex.name = 'Face Albedo'",
                        "img = bpy.data.images.load(tex_path)",
                        "img.pack()",
                        "tex.image = img",
                        "nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])",
                        "mesh.materials.append(mat)",
                        "bpy.ops.wm.save_as_mainfile(filepath=out_blend)",
                    ]
                ),
                encoding="utf-8",
            )
            gen_res = subprocess.run(
                [
                    exe, "--background", "--factory-startup", "--python-exit-code", "1",
                    "--python", str(gen_script), "--", str(head_blend), str(tex_path),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(gen_res.returncode, 0, gen_res.stdout + "\n" + gen_res.stderr)

            profile = read(ROOT / "templates/face_expressions/profiles/stylized.json")
            profile["capture"]["resolution"] = 512
            profile["capture"]["azimuths"] = 4
            profile["depth_resolution"] = 256
            profile["preview_resolution"] = 256
            profile["preview_samples"] = 4
            profile_path = root / "sample_profile.json"
            write(profile_path, profile)

            work = root / "work"
            prep_res = subprocess.run(
                [
                    sys.executable, str(ROOT / "run_pipeline.py"), "face-expressions", "prepare",
                    "--input", str(head_blend), "--work", str(work),
                    "--blender", exe, "--profile", str(profile_path),
                    "--front", "0", "-1", "0",
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(prep_res.returncode, 0, prep_res.stdout + "\n" + prep_res.stderr)

            prep_dir = work / read(work / "manifest.json")["prepared"]
            cal = read(prep_dir / "calibration.json")
            doc = read(prep_dir / "face_landmarks.json")
            neutral_im = np.array(Image.open(prep_dir / "neutral_face.png").convert("RGBA"))

            # Author exact reviewed landmarks matching the procedural curved head.
            for side, ex in (("R", 0.34), ("L", 0.66)):
                xs = np.linspace(ex - 0.078, ex + 0.078, 7)
                upper = [[float(x), float(0.44 - 0.038 * (1.0 - ((x - ex) / 0.078) ** 2))] for x in xs]
                lower = [[float(x), float(0.44 + 0.036 * (1.0 - ((x - ex) / 0.078) ** 2))] for x in xs]
                brow = [[float(x), float(0.325 + 0.02 * ((x - ex) / 0.085) ** 2)] for x in np.linspace(ex - 0.085, ex + 0.085, 5)]
                # Closed ink trace follows 61% contact height from ear (T) to nose (N).
                t_xs = np.linspace(ex - 0.078, ex + 0.078, 7) if side == "R" else np.linspace(ex + 0.078, ex - 0.078, 7)
                trace = []
                for x in t_xs:
                    u_y = 0.44 - 0.038 * (1.0 - ((x - ex) / 0.078) ** 2)
                    l_y = 0.44 + 0.036 * (1.0 - ((x - ex) / 0.078) ** 2)
                    trace.append([float(x), float(u_y + 0.61 * (l_y - u_y))])
                cleanup = [
                    [ex - 0.095, 0.388], [ex + 0.095, 0.388],
                    [ex + 0.095, 0.495], [ex - 0.095, 0.495],
                ]
                skin_regions = [
                    [[ex - 0.085, 0.356], [ex + 0.085, 0.356], [ex + 0.085, 0.382], [ex - 0.085, 0.382]],
                    [[ex - 0.085, 0.505], [ex + 0.085, 0.505], [ex + 0.085, 0.555], [ex - 0.085, 0.555]],
                ]
                doc["eyes"][side].update(
                    upper=upper,
                    lower=lower,
                    brow=brow,
                    cleanup_polygon=cleanup,
                    cleanup_feather=0.012,
                    skin_regions=skin_regions,
                )
                ink = blank_ink(profile["style"])
                ink.update(
                    trace=trace,
                    half_width=[[0.0, 0.022], [0.25, 0.032], [0.5, 0.036], [0.75, 0.030], [1.0, 0.020]],
                    reviewed=True,
                    trace_note="Public procedural curved head closed lash trace",
                )
                doc["eyes"][side]["closed_ink"] = ink
            doc["samples"] = {
                "skin_R": [[0.34, 0.368], [0.34, 0.528], [0.27, 0.44]],
                "skin_L": [[0.66, 0.368], [0.66, 0.528], [0.73, 0.44]],
                "lash_R": [[0.34, 0.402], [0.31, 0.408], [0.37, 0.408]],
                "lash_L": [[0.66, 0.402], [0.63, 0.408], [0.69, 0.408]],
                "lip": [[0.50, 0.692], [0.46, 0.688], [0.54, 0.688]],
                "skin_mouth": [[0.50, 0.648], [0.50, 0.748]],
            }
            doc["mouth"].update(
                upper=[[float(x), 0.690] for x in np.linspace(0.415, 0.585, 5)],
                lower=[[float(x), 0.696] for x in np.linspace(0.415, 0.585, 5)],
                seam=[[float(x), 0.693] for x in np.linspace(0.415, 0.585, 5)],
                cleanup_polygon=[[0.395, 0.668], [0.605, 0.668], [0.605, 0.722], [0.395, 0.722]],
                cleanup_feather=0.012,
                skin_regions=[
                    [[0.41, 0.63], [0.59, 0.63], [0.59, 0.662], [0.41, 0.662]],
                    [[0.41, 0.73], [0.59, 0.73], [0.59, 0.77], [0.41, 0.77]],
                ],
            )
            doc["anchors"] = {"nose_tip": [0.5, 0.58], "chin": [0.5, 0.84]}
            doc["protected"] = [
                {
                    "name": "beauty_mark_L",
                    "polygon": [[0.695, 0.510], [0.719, 0.510], [0.719, 0.534], [0.695, 0.534]],
                    "geometry": "paint_only",
                }
            ]
            doc["materials"] = {
                "FaceMat": {
                    "layers": ["BlinkL", "BlinkR", "Mouth", "Round"],
                    "albedo_inputs": [{"node": "Principled BSDF", "socket": "Base Color"}],
                    "eye_effects": [{"node": "Principled BSDF", "socket": "Roughness", "covered_value": 0.72}],
                }
            }
            doc["review"] = {
                "accepted": True,
                "front_confirmed": True,
                "notes": "Public procedural curved head with UV seams and sculpted lashes",
            }
            refresh_colors(doc, neutral_im)
            lm_path = root / "reviewed_landmarks.json"
            write(lm_path, doc)

            build_res = subprocess.run(
                [
                    sys.executable, str(ROOT / "run_pipeline.py"), "face-expressions", "build",
                    "--input", str(head_blend), "--work", str(work),
                    "--blender", exe, "--profile", str(profile_path),
                    "--landmarks", str(lm_path),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(build_res.returncode, 0, build_res.stdout + "\n" + build_res.stderr)

            build_dir = work / read(work / "manifest.json")["build"]
            qa = read(build_dir / "rig_qa.json")
            audit = read(build_dir / "blink_audit.json")
            render_gate = read(build_dir / "render_gate.json")

            self.assertEqual(qa["status"], "PASS", qa["errors"])
            self.assertEqual(audit["status"], "PASS", audit["errors"])
            self.assertEqual(render_gate["errors"], [])
            self.assertEqual(
                qa["metrics"]["preview_denoising"],
                {"requested": False, "enabled": False, "fallback_reason": None},
            )

            # Verify split UV seams on BOTH eyes remain closed (zero added gap).
            head_surface = qa["metrics"]["lid_surfaces"]["Head"]
            self.assertGreaterEqual(head_surface["paired_edges"], 300)
            for k in ("BlinkL", "BlinkR"):
                self.assertEqual(head_surface["blink"][k]["max_added_gap"], 0.0)
                self.assertEqual(head_surface["blink"][k]["max_delta_difference"], 0.0)

            # Verify sculpted 3D lashes are detected and flattened on BOTH eyes, with stable outer skin & silhouette.
            for frame_name in ("half", "closed"):
                frame = audit["geometry"][frame_name]
                self.assertLessEqual(frame["skin_outline_29_max_W"], 0.005)
                head_eval = frame["objects"]["Head"]
                self.assertEqual(head_eval["seam"]["max_added_gap"], 0.0)
                for region_name in ("R_brow", "R_cheek", "R_temple", "L_brow", "L_cheek", "L_temple"):
                    region_m = head_eval["peripheral_skin"][region_name]
                    self.assertGreater(region_m["vertices"], 0, f"{frame_name} {region_name} should be sampled")
                    self.assertLessEqual(
                        region_m["max_W"], 0.005, f"{frame_name} {region_name} drift too high"
                    )
                for side in ("L", "R"):
                    eye_m = frame["eyes"][side]
                    self.assertTrue(eye_m["sculpted"], f"{frame_name} {side} should detect sculpted lashes")
                    self.assertLess(eye_m["residual_max_W"], 0.02)

            # Verify neutral identity and independent left/right wink isolation.
            rm = render_gate["metrics"]
            self.assertLessEqual(rm["neutral_vs_input_mae"], profile["gates"]["max_neutral_render_mae"])
            self.assertGreater(rm["wink_L_L"], 0.001)
            self.assertLess(rm["wink_L_R"], rm["wink_L_L"] * 0.28 + 0.003)
            self.assertGreater(rm["wink_R_R"], 0.001)
            self.assertLess(rm["wink_R_L"], rm["wink_R_R"] * 0.28 + 0.003)

            # Verify front and oblique comparison renders exist.
            for rel in (
                "previews/neutral.png",
                "previews/half.png",
                "previews/closed.png",
                "previews/wink_L.png",
                "previews/wink_R.png",
                "previews/oblique_half.png",
                "previews/oblique_half_clay.png",
                "previews/oblique_closed.png",
                "previews/oblique_closed_clay.png",
                "previews/oblique_closed_albedo.png",
                "oblique_diagnostics.png",
                "review.jpg",
            ):
                self.assertTrue((build_dir / rel).is_file(), f"missing {rel}")

            # Optional export hook for visual inspection & PR reporting.
            sample_out = os.getenv("HELLO_3DNEKO_FACE_SAMPLE_OUT")
            if sample_out:
                out_dir = Path(sample_out)
                out_dir.mkdir(parents=True, exist_ok=True)
                board(
                    build_dir / "previews",
                    [
                        ("Front Neutral", "neutral.png"),
                        ("Front Half", "half.png"),
                        ("Front Closed", "closed.png"),
                        ("Wink L (Independent)", "wink_L.png"),
                        ("Wink R (Independent)", "wink_R.png"),
                        ("Oblique Half", "oblique_half.png"),
                        ("Oblique Half Clay", "oblique_half_clay.png"),
                        ("Oblique Closed", "oblique_closed.png"),
                        ("Oblique Closed Clay", "oblique_closed_clay.png"),
                        ("Oblique Closed Albedo", "oblique_closed_albedo.png"),
                    ],
                    out_dir / "public_sample_board.png",
                    columns=5,
                    tile=256,
                )
                shutil.copyfile(build_dir / "oblique_diagnostics.png", out_dir / "oblique_diagnostics.png")
                write(
                    out_dir / "public_sample_summary.json",
                    {
                        "rig_qa_status": qa["status"],
                        "blink_audit_status": audit["status"],
                        "preview_denoising": qa["metrics"]["preview_denoising"],
                        "paired_edges": head_surface["paired_edges"],
                        "blink_seams": head_surface["blink"],
                        "geometry": audit["geometry"],
                        "render_metrics": rm,
                    },
                )


if __name__ == "__main__" and "--" in sys.argv:
    run_fixture(Path(sys.argv[-1]))
