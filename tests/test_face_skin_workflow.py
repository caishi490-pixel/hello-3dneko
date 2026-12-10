# SPDX-License-Identifier: Apache-2.0
"""Offline fixtures for measured skin, material bindings and physical lid coverage."""
import importlib.util as _iu
import unittest as _ut
if _iu.find_spec('numpy') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')
if _iu.find_spec('cv2') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')

from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.face_expressions.blink_audit import audit_coverage, audit_skin_boundary
from pipeline.face_expressions.material_contract import LAYERS, validate_materials
from pipeline.face_expressions.skin_repair import reconstruct_skin


def rect(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


class SkinWorkflowTests(unittest.TestCase):
    def test_clean_warm_strip_survives_full_blink_without_copying_open_lash(self):
        from pipeline.face_expressions.landmarks import read
        from pipeline.face_expressions.paint import draw_atlases

        n = 128
        skin = [210, 175, 162]
        makeup = [208, 162, 146]
        lash = [40, 31, 40]
        im = np.full((n,n,4), [*skin,255], dtype="uint8")
        im[35:47,30:99,:3] = makeup
        im[53:81,36:93,:3] = [102, 85, 99]
        im[54:57,36:93,:3] = lash
        def xy(points):
            return (np.asarray(points)/n).tolist()
        eye = dict(upper=xy([[32,66],[36,55],[92,55],[96,66]]),
                   lower=xy([[32,66],[36,81],[92,81],[96,66]]),
                   brow=xy([[30,25],[98,25]]), cleanup_polygon=xy(rect(29,47,99,88)),
                   skin_regions=[xy(rect(28,10,100,18)), xy(rect(28,98,100,107))],
                   cleanup_feather=5/n)
        protected = [dict(name="mark", geometry="paint_only", polygon=xy(rect(39,35,43,47)))]
        doc = dict(eyes={"L":eye}, protected=protected, colors={"lash_L":lash})
        profile = read(Path(__file__).resolve().parents[1]/"templates/face_expressions/profiles/stylized.json")
        with tempfile.TemporaryDirectory() as tmp:
            def render(image, name, strength):
                folder = Path(tmp)/name
                folder.mkdir()
                profile["style"]["upper_lid_tint_strength"] = strength
                metrics, _ = draw_atlases(image, doc, profile, folder, ("BlinkL",))
                atlas = read(folder/"atlases.json")["BlinkL"]
                x,y,dx,dy = atlas["rect"]
                w,h = atlas["tile"]
                with Image.open(folder/"BlinkL.png") as png:
                    full = np.array(png.crop((7*w,7*h,8*w,8*h)))
                    self.assertFalse(np.asarray(png.crop((0,0,w,h)))[:,:,3].any())
                iy,ix = np.mgrid[:h,:w]
                X,Y = (x+(ix+.5)*dx/w)*n, (y+(iy+.5)*dy/h)*n
                return full, X, Y, metrics["BlinkL"]["skin_sampling"]

            reference, X, Y, clean = render(im, "reference", 1)
            noisy = im.copy()
            noisy[46,48:83,:3] = lash                  # one native pixel on the rim
            noisy[43,50:78,:3] = [192,148,132]         # narrow dark crease, distinct from ink
            noisy[35:47,40:43,:3] = [104, 160, 195]    # excluded by protected
            noisy[42:47,85:90] = [80, 90, 230, 0]     # transparent pigment
            noisy[54:57,36:93,:3] = [15, 80, 130]     # old open lash inside the cleanup
            final, _, _, filtered = render(noisy, "contaminated", 1)
            untinted, _, _, _ = render(noisy, "strength_zero", 0)
            self.assertLess(filtered["ring_anchors"], clean["ring_anchors"])
            self.assertGreater(filtered["upper_tint_columns"], 0)
            inside = (X > 52) & (X < 77) & (Y > 60) & (Y < 67)
            self.assertTrue(np.all(final[inside,3] == 255))
            self.assertLessEqual(abs(final[inside,:3].astype(int)-reference[inside,:3]).max(), 2)
            self.assertLessEqual(abs(final[inside,:3].astype(int)-makeup).max(), 2)
            self.assertLess(np.median(final[inside,2]), np.median(untinted[inside,2])-2)
            below = (X > 52) & (X < 77) & (Y > 74)
            np.testing.assert_array_equal(final[below], untinted[below])
            noisy[54:57,36:93,:3] = [250,240,10]
            changed_lash, _, _, _ = render(noisy, "different_open_lash", 1)
            np.testing.assert_allclose(final, changed_lash, rtol=0, atol=1)
            # The source above remains warm relative to the swatches, while
            # the surrounding cheek now makes the repaired lid warmer still.
            noisy[46:95,25:103,:3] = [202,155,138]
            dark, _, _, _ = render(noisy, "warm_cheek", 0)
            carried, _, _, _ = render(noisy, "warm_cheek_carried", 1)
            delta = carried[inside,:3].astype(float)-dark[inside,:3]
            self.assertLessEqual(np.max(delta @ [.2126,.7152,.0722]), 1)

    def test_skin_boundary_reads_signed_composited_png_even_when_anchors_are_rejected(self):
        n = 64
        im = np.full((n,n,4), [201,150,160,255], dtype="uint8")
        protected = np.zeros((n,n), np.uint8)
        eye = dict(upper=[[.2,.4],[.8,.4]], lower=[[.2,.6],[.8,.6]],
                   cleanup_polygon=rect(.15,.35,.85,.65))
        tile = np.full_like(im, [201,130,190,128])
        tile[n//2:] = [201,151,158,255]
        # A half-alpha upper edge puts -10 G / +15 B on the visible skin.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"Blink.png"
            sheet = Image.new("RGBA",(8*n,8*n))
            sheet.paste(Image.fromarray(tile),(7*n,7*n))
            sheet.save(path)
            def measure():
                return audit_skin_boundary(path, im, protected, eye, [0,0], [1,1], 4)
            result, warnings = measure()
            self.assertEqual(len(warnings), 1)
            self.assertIn("upper", warnings[0])
            for edge, g, b in (("upper",-10.04,15.06), ("lower",1,-2)):
                self.assertGreater(result[edge]["pixels"], 0)
                self.assertAlmostEqual(result[edge]["median_delta_g"], g, places=2)
                self.assertAlmostEqual(result[edge]["median_delta_b"], b, places=2)
            im[:n//2,:,3] = 0
            protected[n//2:] = 1
            result, warnings = measure()
            for edge in ("upper","lower"):
                self.assertIsNone(result[edge]["median_delta_g"])
                self.assertEqual(result[edge]["pixels"], 0)
            self.assertEqual(len(warnings), 2)

    def test_repair_recovers_local_gradient_and_excludes_protected_pigment(self):
        n = 96
        y, x = np.mgrid[:n, :n]
        clean = np.stack([180+x//3, 144+y//2, 200-y//3], axis=2).astype("uint8")
        im = np.dstack([clean, np.full((n, n), 255, np.uint8)])
        im[34:62, 28:68, :3] = [18, 12, 16]  # old pigment inside the cleanup
        im[19:28, 39:56, :3] = [2, 3, 8]  # foreground lock in the top swatch
        im[70:77, 22:30] = [0, 0, 0, 0]
        region = dict(cleanup_polygon=rect(.27,.33,.74,.67), cleanup_feather=.025,
                      skin_regions=[rect(.18,.16,.82,.30), rect(.18,.70,.82,.84)])
        region.update(upper=[[.3,.40],[.7,.40]], lower=[[.3,.60],[.7,.60]])
        protected = [{"polygon": rect(.39,.19,.60,.31)}]
        skin, mask, count = reconstruct_skin(im, region, protected, (x+.5)/n, (y+.5)/n, "mouth")
        self.assertGreater(count, 500)
        self.assertLess(np.max(abs(skin[36:59,30:65] - clean[36:59,30:65])), 2)
        self.assertEqual(mask[45,45], 1)
        self.assertEqual(mask[15,45], 0)
        self.assertGreater(skin[58,48,1], skin[38,48,1] + 8)
        with self.assertRaisesRegex(ValueError, "insufficient"):
            reconstruct_skin(im, region, [{"polygon": rect(0,0,1,1)}], (x+.5)/n, (y+.5)/n, "mouth")


    def test_compiled_eye_masks_and_local_mouth_paint(self):
        from pipeline.face_expressions.landmarks import proposal, read, refresh_colors
        from pipeline.face_expressions.paint import draw_atlases, interp
        from tests.test_face_calibration_and_cache import _make_synthetic_face_rgba, _author_reviewed_landmarks

        im = _make_synthetic_face_rgba(256)
        profile = read(Path(__file__).resolve().parents[1] / "templates/face_expressions/profiles/stylized.json")
        ident = np.eye(4).tolist()
        cal = dict(id="synthetic", resolution=len(im), world_to_chart=ident, chart_to_world=ident)
        doc = _author_reviewed_landmarks(proposal(im, cal, profile), cal)
        refresh_colors(doc, im)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            metrics, errors = draw_atlases(im, doc, profile, out)
            self.assertEqual(errors, [])
            meta = read(out / "atlases.json")
            for side in ("L", "R"):
                tag = "Blink"+side
                x0,y0,dx,dy = meta[tag]["rect"]
                w,h = meta[tag]["tile"]
                col = w//2
                x = x0 + dx*(col+.5)/w
                eye = doc["eyes"][side]
                top, bottom = (interp(eye[e], x) for e in ("upper", "lower"))
                def row(ratio):
                    return int(((top + ratio*(bottom-top)) - y0) * h/dy)
                with Image.open(out / ("Lid"+side+".png")) as lid, Image.open(out / (tag+".png")) as ink:
                    self.assertEqual(lid.getpixel((col,row(.25))), 0)
                    for fraction, expected in [(.25,255),(.7,0)]:
                        pt = (col,4*h + row(fraction))
                        self.assertEqual(lid.getpixel(pt), expected)
                        self.assertEqual(ink.getpixel(pt)[3], expected)
                self.assertGreater(metrics[tag]["clean_skin_pixels"], 0)
            for tag in ("Mouth", "Round"):
                w,h = meta[tag]["tile"]
                with Image.open(out/(tag+".png")) as sheet:
                    full = np.asarray(sheet.crop((7*w,7*h,8*w,8*h)))
                    self.assertTrue(full[:,:,3].any())
                    self.assertFalse(full[0,:,3].any())
                    self.assertFalse(full[:,0,3].any())

    def test_measured_ports_support_separate_materials_and_skin_sources(self):
        cal = {"material_sources":{"skin":"detected","cornea":"detected"},
               "material_sockets":{
                   "skin":{"Skin shader":{"inputs":{"Colour":"RGBA"}}},
                   "cornea":{"Eye":{"inputs":{"Gloss":"VALUE","Normal":"VECTOR"}},
                             "Skin normal":{"outputs":{"Normal":"VECTOR"}}}}}
        config = {
            "skin":{"layers":list(LAYERS),"albedo_inputs":[{"node":"Skin shader","socket":"Colour"}],
                    "eye_effects":[]},
            "cornea":{"layers":[],"albedo_inputs":[],
                      "eye_effects":[{"node":"Eye","socket":"Gloss","covered_value":.21},
                                     {"node":"Eye","socket":"Normal",
                                      "skin_source":{"node":"Skin normal","socket":"Normal"}}]},
        }
        validate_materials(config, cal)
        del config["cornea"]["eye_effects"][0]["covered_value"]
        with self.assertRaisesRegex(ValueError, "measured covered_value"):
            validate_materials(config, cal)
        with self.assertRaisesRegex(ValueError, "map the participating material"):
            validate_materials({}, cal)
        config["cornea"]["eye_effects"] = []
        config["skin"]["albedo_inputs"][0]["socket"] = "Guess"
        with self.assertRaisesRegex(ValueError, "missing inputs socket"):
            validate_materials({"skin":config["skin"]}, cal)

    def test_coverage_gate_catches_highlights_suppressed_in_exposed_aperture(self):
        h, w = 16, 12
        raw = np.zeros((h*8, w*8), np.uint8)
        colour = np.zeros((h*8, w*8, 4), np.uint8)
        aperture = np.zeros((h,w))
        aperture[2:-2, 2:-2] = 1
        protected = np.ones_like(aperture)
        protected[:, 3] = 0
        full = (255*aperture*protected).astype("uint8")
        for frame in range(64):
            x, y = frame%8*w, frame//8*h
            tile = full.copy()
            tile[2+round((h-4)*frame/63):] = 0
            raw[y:y+h,x:x+w] = tile
            colour[y:y+h,x:x+w,3] = tile
        with tempfile.TemporaryDirectory() as tmp:
            lid, ink = [Path(tmp) / name for name in ("lid.png", "ink.png")]
            Image.fromarray(colour).save(ink)
            Image.fromarray(raw).save(lid)
            fractions, errors = audit_coverage(lid, ink, aperture, protected)
            self.assertEqual(errors, [])
            self.assertEqual(fractions["32"], .5)
            self.assertEqual(fractions["63"], 1)
            raw[4*h+11,6] = 255  # below half-closed lid, still exposed
            Image.fromarray(raw).save(lid)
            _, errors = audit_coverage(lid, ink, aperture, protected)
            self.assertTrue(any("frame 32" in message for message in errors))
