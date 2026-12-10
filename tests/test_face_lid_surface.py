# SPDX-License-Identifier: Apache-2.0
"""Synthetic regressions for virtual seams, frozen geometry and saved-key measurements."""
import importlib.util as _iu
import unittest as _ut
if _iu.find_spec('numpy') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.face_expressions.lid_surface import LidSurface, audit_shape_geometry, boundary_probes, seam_measurement
from pipeline.face_expressions.pose_settings import check_protected, deformation_weight, geometry_field, reference_depth


def surface(xyz, faces, tolerance=1e-5):
    return LidSurface.from_loops(np.asarray(xyz, dtype=float), np.concatenate(faces),
                                 np.cumsum([0]+[len(f) for f in faces[:-1]]), tolerance)


def strip(angle=0, shift=0, bump=0):
    angle = np.deg2rad(angle)
    xyz, faces = [], []
    for island in (0, 1):
        for y in (-1, 0, 1):
            for col in (0, 1):
                x = island+col-1
                z = bump if x == y == 0 else 0.
                xyz.append((x*np.cos(angle)+shift, y, z+x*np.sin(angle)) if island else (x,y,z))
        for row in (0,1):
            a = island*6 + row*2
            faces.append([a,a+1,a+3,a+2])
    return np.asarray(xyz), faces


class LidSurfaceTests(unittest.TestCase):
    rig = dict(flatten_eye_depth_limit=1., lid_smoothing_xy_eye_width=.1, lid_smoothing_iterations=16)

    def test_hard_folds_and_loose_normal_veto(self):
        for angle, count in [(0,2),(60,2),(90,2),(100,2),(119,2),(120,2),(121,0),(150,0)]:
            with self.subTest(angle=angle):
                xyz, faces = strip(angle=angle)
                mesh = surface(xyz,faces)
                self.assertEqual(mesh.stats["paired_edges"],count)
                self.assertEqual(mesh.group[3] == mesh.group[8], count > 0)
                self.assertEqual(mesh.locked[mesh.group[3]], count == 0)

    def test_endpoint_tolerance_is_three_dimensional_and_crosses_cell_boundaries(self):
        xyz, faces = strip()
        for dz, expected in [(0.00009,2),(.00011,0)]:
            # A loose vertex sets the spatial-grid origin halfway between seam samples.
            pts = np.vstack([xyz, [0,0,-.00005]])
            pts[6:12,2] += dz
            self.assertEqual(surface(pts,faces,.0001).stats["paired_edges"], expected)
        # Midpoints and one endpoint can coincide within tolerance while the other endpoint fails.
        xyz[8,2] += .00019
        self.assertEqual(surface(xyz,faces,.0001).stats["paired_edges"],0)

    def test_rejects_same_direction_single_point_and_ambiguous_segments(self):
        xyz, faces = strip(35)
        same = faces[:2] + [f[::-1] for f in faces[2:]]
        self.assertEqual(surface(xyz,same).stats["paired_edges"],0)
        xyz[6:,1] += 2
        self.assertEqual(surface(xyz,faces).stats["paired_edges"],0)
        xyz, faces = strip(35)
        # A third incident edge, even with invalid winding/normal, destroys uniqueness.
        pts = np.vstack([xyz, xyz[1],xyz[3],[.75,-.4,.9]])
        graph = surface(pts,faces+[[12,13,14]])
        self.assertEqual(graph.stats["paired_edges"],1)
        self.assertEqual(graph.stats["ambiguous_edges"],3)
        self.assertTrue(graph.locked[graph.group[3]])
        self.assertTrue(graph.locked[graph.group[8]])

    def test_existing_interior_edge_cannot_supply_a_missing_halfedge(self):
        points = [[0,0,0],[1,0,0],[.5,1,0],[.5,-1,0],[0,0,0],[1,0,0],[.5,0,1]]
        g = surface(points,[[0,1,2],[1,0,3],[4,5,6]])
        self.assertEqual(g.stats["paired_edges"],0)
        self.assertTrue(g.locked[g.group[0]])

    def test_split_and_welded_reference_agree_and_actually_smooth(self):
        xyz, faces = strip(bump=.04)
        g = surface(xyz,faces)
        welded, ids = np.unique(xyz,axis=0,return_inverse=True)
        welded_mesh = surface(welded,[ids[f] for f in faces])
        dw = welded_mesh.blink_delta(np.ones(len(welded)),np.zeros(len(welded)),.025,1.,self.rig)
        d = g.blink_delta(np.ones(len(xyz)),np.zeros(len(xyz)),.025,1.,self.rig)
        np.testing.assert_allclose(d, dw[ids], atol=1e-14)
        self.assertLess(abs(xyz[3,2]+d[3,2]),1e-4)
        self.assertEqual(seam_measurement(xyz,d,g.pairs)["max_added_gap"],0.)
        np.testing.assert_allclose(d[0],[0,.025,0])  # true open boundary skips relaxation only

    def test_nonidentical_twins_get_one_final_delta_even_with_smoothing_off(self):
        xyz,faces = strip(shift=5e-6)
        g = surface(xyz,faces)
        weight = np.ones(len(xyz))
        weight[8] = .5
        z = np.zeros(len(xyz))
        z[[3,8]] = [.02,.03]
        d = g.blink_delta(weight,z,.1,1.,dict(self.rig,lid_smoothing_iterations=0))
        np.testing.assert_allclose(d[[3,8]],[[0,.05,.0125]]*2)
        self.assertAlmostEqual(np.linalg.norm(xyz[3]+d[3]-xyz[8]-d[8]),5e-6)
        weight[8] = 0.
        d = g.blink_delta(weight,z,.1,1.,self.rig)
        np.testing.assert_array_equal(d[[3,8]],0.)

    def test_deformation_weights_and_object_scope(self):
        ring = [[.3,.3],[.6,.3],[.6,.6],[.3,.6]]
        x = np.array([.5,.6,.65,.7,.8])
        y = np.full_like(x,.4)
        visible = np.array([1,1,1,1,0],dtype=bool)
        item = dict(name="mole", polygon=ring,geometry="paint_only")
        np.testing.assert_equal(deformation_weight(x,y,visible,[item],"Head",.1),visible)
        item.update(geometry="freeze",objects=["Bangs"])
        np.testing.assert_equal(deformation_weight(x,y,visible,[item],"Head",.1),visible)
        np.testing.assert_allclose(deformation_weight(x,y,visible,[item],"Bangs",.1),[0,0,.5,1,0])
        item.pop("objects")
        np.testing.assert_allclose(deformation_weight(x,y,visible,[item],"Head",.1),[0,0,.5,1,0])
        eye = dict(cleanup_polygon=[[0,0],[1,0],[1,1],[0,1]],geometry={"fixed_regions":[ring]})
        np.testing.assert_allclose(geometry_field(eye,x,y,1.,freeze_feather=.1),[0,0,.5,1,1])

    def test_migration_and_depth_exclusion(self):
        ring = [[.2,.2],[.4,.2],[.4,.4],[.2,.4]]
        item = dict(name="mole",polygon=ring)
        with self.assertRaisesRegex(ValueError, "mole.*choose paint_only or freeze"):
            check_protected([item],["Head"])
        for names in ([], ["Ghost"], ["Head","Head"]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                check_protected([dict(item,geometry="freeze",objects=names)],["Head"])
        check_protected([dict(item,geometry="freeze",objects=["Head"])],["Head"])
        with self.assertRaises(ValueError):
            check_protected([dict(item,geometry="paint_only",objects=["Head"])],["Head"])
        eye=dict(cleanup_polygon=[[.6,.6],[.7,.6],[.7,.7],[.6,.7]],
                 skin_regions=[[[0,0],[1,0],[1,1],[0,1]]])
        depth=np.ones((32,32))
        for role in ("paint_only","freeze"):
            x,y,_ = reference_depth(eye,depth,[dict(item,geometry=role)])
            self.assertFalse(np.any((x>.2)&(x<.4)&(y>.2)&(y<.4)))

    def test_independent_qa_flags_seam_slip_and_frozen_key_motion(self):
        xyz,faces = strip()
        graph = surface(xyz,faces)
        ring = [[-.1,-.1],[.1,-.1],[.1,.1],[-.1,.1]]
        doc = dict(eyes={},protected=[dict(name="frame",polygon=ring,geometry="freeze")])
        probes=boundary_probes(xyz,graph.edges,np.ones(len(xyz),bool),doc,"Head")
        delta=np.zeros_like(xyz)
        delta[3,2]=.02
        for key in ("BlinkL","BrowUpL","SmileR","Open"):
            seam,errors=audit_shape_geometry(key,xyz,delta,graph.pairs,probes,1.,1e-7)
            self.assertTrue(any("frozen" in e for e in errors))
            self.assertEqual(any("seam" in e for e in errors), key == "BlinkL")
            self.assertEqual(probes[0][-1]["poses"][key]["max_boundary_delta_eye_width"],.02)
            if seam:
                self.assertAlmostEqual(seam["max_added_gap"],.02)
