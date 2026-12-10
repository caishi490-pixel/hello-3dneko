# SPDX-License-Identifier: Apache-2.0
"""Offline geometry, atlas and contract checks on a synthetic calibrated portrait."""
import importlib.util as _iu
import unittest as _ut
if _iu.find_spec('numpy') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')
if _iu.find_spec('cv2') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')

import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image
from tests.test_face_calibration_and_cache import _author_reviewed_landmarks, _make_synthetic_face_rgba
from pipeline.face_expressions.landmarks import proposal, read, refresh_colors, validate
from pipeline.face_expressions.paint import draw_atlases, interior_settings, oral_layers
from pipeline.face_expressions.pose_settings import (RIG_KEYS, LID_DEFAULTS, LID_SWITCHES, brow_motion, check_eye_geometry, check_mouth, geometry_field,
                           mouth_motion, reference_depth, resolve_rig, skin_depth_surface)


class CharacterSettingsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.profile = read(self.root / "templates/face_expressions/profiles/stylized.json")
        self.im = _make_synthetic_face_rgba(256)
        ident = np.eye(4).tolist()
        self.cal = dict(id="1"*64, resolution=256, world_to_chart=ident, chart_to_world=ident,
                        material_sources={"FaceMat":"detected"})
        self.doc = _author_reviewed_landmarks(proposal(self.im, self.cal, self.profile), self.cal)
        refresh_colors(self.doc, self.im)
        self.mouth = self.doc["mouth"]
        self.rig = self.profile["rig"]

    def test_legacy_rig_and_independent_controls(self):
        legacy = {k:v for k,v in self.rig.items() if k not in RIG_KEYS}
        legacy.update(brow_shift_eye_height=.30, smile_raise_mouth_width=.08, lip_round_inset=.04)
        values = resolve_rig(legacy, {})
        np.testing.assert_allclose([values[k] for k in RIG_KEYS], [.30, .21, .032, .08, .04, .013])
        current = resolve_rig(self.rig, {})
        np.testing.assert_allclose([current[k] for k in RIG_KEYS], [.22,.154,.032,.065,.075,.013])
        x, y = np.asarray(self.mouth["seam"]).T
        eye = self.doc["eyes"]["L"]
        def motions(rig):
            return {**mouth_motion(self.mouth, rig, x, y),
                    **brow_motion("L", eye, rig, *np.asarray(eye["brow"]).T, .1, .04, 1/256)}
        before = motions(current)
        for field, affected in zip(RIG_KEYS, ("BrowUpL","BrowInL","BrowInL","Frown","Wide","Round")):
            with self.subTest(field=field):
                after = motions(resolve_rig(self.rig, {field: .35}))
                for key in before:
                    changed = any(not np.array_equal(a,b) for a,b in zip(before[key], after[key]))
                    self.assertEqual(changed, key == affected, key)
        for invalid in ({"lip_round_inset":.1},{"lip_wide_stretch":float("nan")},{"lip_round_forward":True}):
            with self.assertRaises(ValueError):
                resolve_rig(self.rig, invalid)

    def test_depth_fit_and_fixed_islands(self):
        axis = (np.arange(256)+.5)/256
        X,Y = np.meshgrid(axis, axis)
        eye = self.doc["eyes"]["R"]
        width = np.ptp(np.array(eye["upper"])[:,0])
        middle = np.asarray(eye["upper"])[:,0].mean()
        eye["geometry"] = {"depth_regions":eye["skin_regions"], "deform_polygon":eye["cleanup_polygon"],
                           "fixed_regions":[[[0,0],[middle,0],[middle,1],[0,1]]]}
        check_eye_geometry(eye)
        weight = geometry_field(eye, X, Y, width)
        self.assertEqual(weight[X<middle].max(), 0.)
        self.assertGreater(weight.max(), 0)
        depth = .3+X*.4-Y*.2+X*Y*.03
        top = eye["skin_regions"][0]
        cover = [dict(polygon=top)]
        sx,sy,sz = reference_depth(eye, depth, cover)
        self.assertTrue(np.all(sy > np.array(top)[:,1].max()))
        ax,ay,az = reference_depth(eye, depth, [])
        cx,cy = np.asarray(eye["upper"]).mean(0)
        fitted = skin_depth_surface(ax,ay,az, np.array([cx]), np.array([cy]), cx,cy,width,width*.4)
        self.assertAlmostEqual(fitted[0], .3+cx*.4-cy*.2+cx*cy*.03, places=5)

    def test_custom_pose_reaches_lip_edges_and_wide_is_independent(self):
        m = self.mouth
        xs, ys = np.asarray(m["seam"]).T
        y = ys.mean()
        mid, width = (xs[-1]+xs[0])/2, np.ptp(xs)
        target = {"upper":[[mid-width*.35,y], [mid,y-.03], [mid+width*.38,y]],
                  "lower":[[mid-width*.35,y], [mid,y+.04], [mid+width*.38,y]], "forward":.06}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            draw_atlases(self.im, self.doc, self.profile, out, ("Mouth","Round"))
            before = {k:(out/(k+".png")).read_bytes() for k in ("Mouth","Round")}
            m["poses"] = {"E":target}
            check_mouth(m)
            for edge in ("upper","lower"):
                x, y = np.asarray(m[edge]).T
                dx,dy,dz = mouth_motion(m,resolve_rig(self.rig,{}),x,y)["Wide"]
                np.testing.assert_allclose(y+dy, np.interp(x+dx,*np.asarray(target[edge]).T), atol=1e-6)
                np.testing.assert_allclose(dz, width*.06)
            metrics, errors = draw_atlases(self.im, self.doc, self.profile, out, ("Mouth","Round"))
            self.assertFalse(errors)
            self.assertEqual(metrics["Wide"]["contour_source"], "manual")
            for k in before:
                self.assertEqual((out/(k+".png")).read_bytes(), before[k])
            with Image.open(out/"Wide.png") as sheet:
                w,h = read(out/"atlases.json")["Wide"]["tile"]
                self.assertIsNone(sheet.crop((0,0,w,h)).getchannel("A").getbbox())
                original = np.asarray(sheet.crop((7*w,7*h,8*w,8*h))).copy()
                self.assertTrue(original[:,:,3].any())
            m["interior"] = {"cavity":{"color":[15,170,36]}, "teeth":{"visible":False},
                             "tongue":{"visible":False}}
            draw_atlases(self.im, self.doc, self.profile, out, ("Mouth",))
            with Image.open(out/"Wide.png") as sheet:
                modified = np.asarray(sheet.crop((7*w,7*h,8*w,8*h)))
                self.assertTrue(np.any(np.all(modified[:,:,:3] == [15,170,36], axis=2)))
                self.assertFalse(np.array_equal(modified, original))


    def test_custom_A_preserves_default_E_and_O(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            draw_atlases(self.im,self.doc,self.profile,out,("Mouth","Round"))
            original_round = (out/"Round.png").read_bytes()
            neutral_meta = read(out/"atlases.json")["Mouth"]
            w,h = neutral_meta["tile"]
            with Image.open(out/"Mouth.png") as sheet:
                i = round(63*self.profile["style"]["wide_open_share"])
                expected = np.asarray(sheet.crop((i%8*w,i//8*h,(i%8+1)*w,(i//8+1)*h))).copy()
            self.mouth["poses"] = {"A":{"upper":self.mouth["upper"],"lower":self.mouth["lower"]}}
            metrics, errors = draw_atlases(self.im,self.doc,self.profile,out,("Mouth","Round"))
            self.assertFalse(errors)
            self.assertEqual(metrics["Wide"]["contour_source"],"profile")
            self.assertEqual(read(out/"atlases.json")["Wide"], neutral_meta)
            with Image.open(out/"Wide.png") as sheet:
                np.testing.assert_array_equal(np.asarray(sheet.crop((7*w,7*h,8*w,8*h))),expected)
            self.assertEqual((out/"Round.png").read_bytes(),original_round)

    def test_closed_contact_is_compared_with_target_after_decoding(self):
        eye = self.doc["eyes"]["R"]
        for point in eye["closed_ink"]["trace"]:
            x = point[0]
            top, bottom = [np.interp(x, *np.asarray(eye[k]).T) for k in ("upper","lower")]
            point[1] = top + .69*(bottom-top)
        with tempfile.TemporaryDirectory() as tmp:
            metrics,errors = draw_atlases(self.im,self.doc,self.profile,Path(tmp),("BlinkR",))
            self.assertGreater(metrics["BlinkR"]["contact_target_error"],.04)
            self.assertTrue(any("target contact" in message for message in errors))

    def test_oral_color_samples_visibility_and_boundaries(self):
        colors = self.doc["colors"]
        mouth = {"interior":{"teeth":{"samples":[[.5,.6]],"band":.25},
                              "tongue":{"outline":[[.2,.3],[.8,.3],[.5,1]],"color":[4,17,30]},
                              "cavity":{"visible":False}}}
        check_mouth(mouth)
        protected = np.zeros((256,256))
        settings = interior_settings(mouth, colors, self.profile["style"], self.im, protected)
        self.assertEqual(settings["teeth"]["source"], "chart_samples")
        self.assertEqual(settings["teeth"]["rgb"], self.im[int(.6*256),128,:3].tolist())
        t,depth = np.array([.5,.5,.99]), np.array([.1,.6,.9])
        rgb, alpha = oral_layers(settings,t,depth,1)
        self.assertGreater(alpha[0],0)
        np.testing.assert_equal(rgb[1],[4,17,30])
        self.assertEqual(alpha[2],0)
        protected[int(.6*256),128] = 1
        with self.assertRaisesRegex(ValueError, "protected"):
            interior_settings(mouth, colors, self.profile["style"], self.im, protected)

    def test_deprecated_fields_warn_and_schema_lists_optional_fields(self):
        self.doc["eyes"]["R"]["cover_upper"] = "invalid old data"
        metrics,errors = validate(self.doc,self.cal,self.profile,self.im)
        self.assertFalse(errors)
        self.assertTrue(any("cover_upper" in v and "cleanup_polygon" in v for v in metrics["warnings"]))
        schema = read(self.root/"templates/face_expressions/face_landmarks.schema.json")
        self.assertEqual(set(schema["$defs"]["rigOverrides"]["properties"]), set(RIG_KEYS) | set(LID_DEFAULTS) | set(LID_SWITCHES))
        self.assertNotIn("cover_upper", schema["$defs"]["eye"]["properties"])
        self.assertIn("audit_x_range", schema["$defs"]["eye"]["properties"])
        self.assertNotIn("rig_overrides", schema["required"])
        self.assertNotIn("poses", schema["properties"]["mouth"]["required"])

    def test_migrating_old_protection_blocks_build_and_keeps_2d_pixels(self):
        eye = self.doc["eyes"]["R"]
        cx,cy = np.mean(eye["upper"] + eye["lower"], axis=0)
        ring = [[cx+dx,cy+dy] for dx,dy in ((-.006,-.006),(.006,-.006),(.006,.006),(-.006,.006))]
        mark = dict(name="flat_mark",polygon=ring)
        self.doc["protected"] = [mark]
        _,errors = validate(self.doc,self.cal,self.profile,self.im)
        self.assertTrue(any("flat_mark" in e and "paint_only or freeze" in e for e in errors))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            mark["geometry"] = "paint_only"
            draw_atlases(self.im,self.doc,self.profile,out,("BlinkR",))
            before = [(out/f).read_bytes() for f in ("BlinkR.png","LidR.png")]
            mark["geometry"] = "freeze"
            mark["objects"] = ["Bangs"]
            draw_atlases(self.im,self.doc,self.profile,out,("BlinkR",))
            self.assertEqual(before, [(out/f).read_bytes() for f in ("BlinkR.png","LidR.png")])
            _,errors = validate(self.doc,dict(self.cal,objects=["Head"]),self.profile,self.im)
            self.assertTrue(any("objects not in calibration" in e for e in errors))

    def test_protected_swatches_never_tint_skin_palette(self):
        self.im[:,:,:3] = [255,210,160]
        self.im[95:106,95:106,:3] = [19,8,15]
        self.doc["samples"]["skin_mouth"] = [[100/256,100/256],[120/256,120/256]]
        ring = [[.36,.36],[.43,.36],[.43,.43],[.36,.43]]
        for role in ("paint_only","freeze"):
            self.doc["protected"] = [dict(name="mark",geometry=role,polygon=ring)]
            refresh_colors(self.doc,self.im)
            self.assertEqual(self.doc["colors"]["skin_mouth"], [255,210,160])

    def test_paint_reports_selected_range_and_strict_manual_failure(self):
        eye = self.doc["eyes"]["R"]
        x0,x1 = np.asarray(eye["upper"])[[0,-1],0]
        a,b = x0+(x1-x0)*.37, x0+(x1-x0)*.65
        self.doc["protected"] = [dict(name="fringe", geometry="freeze", polygon=[[a,0],[b,0],[b,1],[a,1]])]
        with tempfile.TemporaryDirectory() as tmp:
            for manual in (False,True):
                if manual:
                    eye["audit_x_range"] = [.4,.6]
                metrics,errors = draw_atlases(self.im,self.doc,self.profile,Path(tmp),("BlinkR",))
                metric = metrics["BlinkR"]
                source = "manual_x_range" if manual else "unoccluded_fallback"
                for obs in (metric["mask_observation"],metric["motion"]["32"],metric["motion"]["63"]):
                    self.assertEqual(obs["source"],source)
                if manual:
                    self.assertIsNone(metric["upper_share"])
                    self.assertIsNone(metric["raster_contact_down"])
                    self.assertTrue(errors)
                else:
                    self.assertFalse(errors)
                    self.assertIsNotNone(metric["upper_share"])
                    self.assertAlmostEqual(metric["raster_contact_down"], .61, delta=.03)
