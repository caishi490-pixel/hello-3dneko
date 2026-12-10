# SPDX-License-Identifier: Apache-2.0
"""Exercise the blink measurement using hand-constructed PNG tiles."""
import importlib.util as _iu
import unittest as _ut
if _iu.find_spec('numpy') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')
if _iu.find_spec('cv2') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')


import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.face_expressions.blink_audit import measure_blink


class BlinkAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "eye.png"
        self.h, self.w = 100, 40
        row, col = np.mgrid[:self.h, :self.w]
        self.x = (col + 0.5) / self.w
        self.y = (row + 0.5) / self.h
        self.skin = np.full((self.h, self.w, 3), 220.)
        self.iris = np.full_like(self.skin, (65, 45, 80))
        self.lash = np.array([23., 14., 17.])
        self.protection = np.ones_like(self.x)

    def save_eye(self, top, bottom, ink_row):
        sheet = Image.new("RGBA", (8 * self.w, 8 * self.h))
        tile = np.full((self.h, self.w, 4), 255, dtype=np.uint8)
        tile[:, :, :3] = self.skin
        tile[top:bottom, :, :3] = self.iris[top:bottom]
        sheet.paste(Image.fromarray(tile), (0, 4 * self.h))  # frame 32
        tile[:, :, :3] = self.skin
        tile[ink_row-1:ink_row+1, :, :3] = self.lash
        sheet.paste(Image.fromarray(tile), (7 * self.w, 7 * self.h))
        sheet.save(self.path)

    def measure(self, eye=None):
        samples, _ = measure_blink(
            self.path, self.iris, self.skin, self.lash, self.x, self.y,
            np.zeros_like(self.x), np.ones_like(self.x), self.protection,
            {"upper": [[0., 0.], [1., 0.]], **(eye or {})},
        )
        return samples

    def test_positions_follow_encoded_pixels(self):
        for top, bottom, share, contact in [(45, 95, .9, 61), (25, 75, .5, 73)]:
            with self.subTest(share=share):
                self.save_eye(top, bottom, contact)
                samples = self.measure()
                self.assertEqual(samples["32"]["upper_y"], top / 100)
                self.assertEqual(samples["32"]["lower_y"], bottom / 100)
                self.assertEqual(samples["32"]["upper_share"], share)
                self.assertEqual(samples["63"]["ink_contact"], contact / 100)
                self.assertNotIn("upper_share", samples["16"])  # transparent tile

    def test_protected_central_columns_fall_back_to_visible_iris(self):
        self.save_eye(45, 95, 61)
        t = self.x[0]
        self.protection[:, (t >= .38) & (t <= .64)] = 0
        samples = self.measure()
        for frame, key, expected in [("32", "upper_share", .9), ("63", "ink_contact", .61)]:
            result = samples[frame]
            self.assertEqual(result["source"], "unoccluded_fallback")
            self.assertEqual(result["x_range"], [.15, .85])
            self.assertEqual(result[key], expected)
            self.assertEqual(result["columns"], ((t >= .15) & (t <= .85) &
                                                (self.protection[0] == 1)).sum())

    def test_manual_range_is_strict_even_when_occluded(self):
        self.save_eye(45, 95, 61)
        bounds = [.15, .35]
        t = self.x[0]
        cols = (t >= bounds[0]) & (t <= bounds[1])
        with Image.open(self.path) as original:
            pixels = np.array(original)
        half = pixels[4*self.h:5*self.h, :self.w]
        half[:,cols,:3] = self.skin[:,cols]
        half[25:75,cols,:3] = self.iris[25:75,cols]
        closed = pixels[7*self.h:, 7*self.w:]
        closed[:,cols,:3] = self.skin[:,cols]
        closed[72:74,cols,:3] = self.lash
        Image.fromarray(pixels).save(self.path)
        eye = {"audit_x_range": bounds}
        samples = self.measure(eye)
        self.assertEqual(samples["32"]["upper_share"], .5)
        self.assertEqual(samples["63"]["ink_contact"], .73)
        for frame in ("32", "63"):
            self.assertEqual(samples[frame]["source"], "manual_x_range")
            self.assertEqual(samples[frame]["x_range"], bounds)
            self.assertEqual(samples[frame]["columns"], cols.sum())
        self.protection[:, cols] = 0
        samples = self.measure(eye)
        self.assertNotIn("upper_share", samples["32"])
        self.assertNotIn("ink_contact", samples["63"])
        self.assertEqual(samples["32"]["source"], "manual_x_range")

    def test_invalid_manual_range_is_rejected(self):
        from pipeline.face_expressions.eye_observation import observation_range
        for value in ([.5,.5], [.6,.4], [0,1.01], ["0",1], [False,1], [0,float("nan")], []):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "audit_x_range"):
                observation_range({"audit_x_range":value})

    def test_occluded_columns_cannot_supply_a_measurement(self):
        self.save_eye(45, 95, 61)
        self.protection[70, :] = 0
        samples = self.measure()
        self.assertEqual(samples["32"]["columns"], 0)
        self.assertNotIn("upper_share", samples["32"])
        self.assertNotIn("ink_contact", samples["63"])

    def test_similar_opaque_skin_cannot_extend_a_clear_aperture(self):
        self.save_eye(45, 95, 61)
        # The light sclera looks like skin in part of this column. Only the
        # transparent span is exposed, although adjacent opaque skin matches.
        self.iris[40:98] = self.skin[40:98]
        with Image.open(self.path) as saved:
            sheet = np.array(saved)
        sheet[4*self.h+45:4*self.h+95,:self.w,3] = 0
        Image.fromarray(sheet).save(self.path)
        half = self.measure()["32"]
        self.assertEqual((half["upper_y"], half["lower_y"], half["upper_share"]), (.45,.95,.9))

    def test_open_iris_cannot_be_reported_as_closed_ink(self):
        self.save_eye(45, 95, 61)
        with Image.open(self.path) as saved:
            sheet = saved.copy()
        sheet.paste(Image.fromarray(self.iris.astype("uint8")).convert("RGBA"),
                    (7 * self.w, 7 * self.h))
        sheet.save(self.path)
        self.assertNotIn("ink_contact", self.measure()["63"])
