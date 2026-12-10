# SPDX-License-Identifier: Apache-2.0
"""Synthetic neutral surfaces exercise the production solve at several facial proportions."""
import importlib.util as _iu
import unittest as _ut
if _iu.find_spec('numpy') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')
if _iu.find_spec('scipy') is None:
    raise _ut.SkipTest('Install optional face-expressions dependencies (pip install -e .[face]) to run face tests')

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pipeline.face_expressions.lid_fit import fit_eye
from pipeline.face_expressions.lid_geometry import blink_shapes, residual, smootherstep
from pipeline.face_expressions.lid_surface import LidSurface
from pipeline.face_expressions.pose_settings import check_eye_geometry, lid_parameters, lid_switches


def neutral_eye(center=.53, width=.26, wall=.87, spike=False, resolution=256):
    s = np.linspace(-.5,.5,9)
    def curve(level):
        return np.column_stack((center+width*s,.45+level*width*(1-4*s*s))).tolist()
    def rect(x0,y0,x1,y1):
        return [[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
    eye = dict(upper=curve(-.23),lower=curve(.20),
               brow=[[center-width/2,.45-.45*width],[center+width/2,.45-.45*width]],
               cleanup_polygon=rect(center-.54*width,.45-.29*width,center+.54*width,.45+.26*width),
               skin_regions=[rect(center-.35*width,.45+.29*width,center+.35*width,.45+.48*width)])
    x,y = np.meshgrid(*[(np.arange(resolution)+.5)/resolution]*2)
    z = .025*width*np.exp(-((y-.45+.45*width)/(.12*width))**2)-2.5*np.maximum(x-wall,0)
    if spike:
        z += .22*width*np.exp(-((x-center)/(.16*width))**2-((y-.45+.19*width)/(.022*width))**2)
    return eye,z


class NeutralPriorTests(unittest.TestCase):
    rig = dict(flatten_eye_depth_limit=.5,lid_smoothing_iterations=0,lid_drop_eye_height=0,
               flatten_strength=1)

    def test_relief_recovers_layers_only_under_sculpt(self):
        for center,width,wall in ((.34,.19,.50),(.67,.31,.91)):
            for spike in (False,True):
                eye,z = neutral_eye(center,width,wall,spike)
                f = fit_eye(z,eye,'L',self.rig)
                self.assertEqual(bool(f['sculpted']),spike)
                self.assertEqual(bool(f['recovery_depth'].any()),spike)
                xyz = np.array([[center,.45-.19*width,z[round((.45-.19*width)*256-.5),round(center*256-.5)]],
                                [center,.45,-2*width],[center,.45,0]])
                cloud = LidSurface.from_loops(xyz,[],[],1e-5)
                motion,early = blink_shapes(cloud,xyz,f,eye,self.rig,[],'Head')
                self.assertEqual(early is not None,spike)
                np.testing.assert_array_equal(motion[1],0)
                self.assertGreater(motion[2,2],0)
                self.assertAlmostEqual(np.median(f['turn_x'][np.isfinite(f['turn_x'])]),wall,delta=.025)
                if spike:
                    self.assertLess(early[0,2],-.04*width)
                else:
                    np.testing.assert_allclose(f['fair'][f['clearance']==0],f['front'][f['clearance']==0],atol=1e-6)

    def test_residual_exact_on_and_beyond_rim_and_c2_from_inside(self):
        for n in (160,320):
            eye,z = neutral_eye(resolution=n)
            f = fit_eye(z,eye,'L',self.rig)
            x,y = np.array(eye['upper']).T
            np.testing.assert_allclose(residual(f,eye,x,y),0,atol=1e-32)
            np.testing.assert_array_equal(residual(f,eye,x,y-.001),0)
            x,y = x[4:5],y[4:5]
            a,b = [residual(f,eye,x,y+h) for h in (1e-6,2e-6)]
            self.assertTrue(7.9 < (b/a).item() < 8.1)
        self.assertEqual(smootherstep(-.1),0)
        self.assertEqual(smootherstep(1.1),1)

    def test_paint_mark_follows_skin_scoped_freeze_pins_it(self):
        eye,z = neutral_eye()
        mark = dict(name='mark',geometry='paint_only',polygon=eye['cleanup_polygon'])
        freeze = dict(mark,geometry='freeze',objects=['Pin'])
        xyz = np.array([[.53,.45,0],[.53,.45,-1]])
        cloud = LidSurface.from_loops(xyz,[],[],1e-5)
        def motion(items,name):
            field = fit_eye(z,eye,'L',self.rig,items,name)
            return blink_shapes(cloud,xyz,field,eye,self.rig,items,name)[0]
        bare = motion([],'Head')
        self.assertGreater(bare[0,2],0)
        np.testing.assert_array_equal(motion([mark,freeze],'Head'),bare)
        np.testing.assert_array_equal(motion([mark,freeze],'Pin'),0)

    def test_wink_support_respects_eye_spacing_and_face_sidewall(self):
        for center, other, width, wall in ((.57,.41,.11,.72),(.68,.30,.23,.93)):
            eye,z = neutral_eye(center,width,wall,spike=True)
            f = fit_eye(z,eye,'L',self.rig)
            xyz = np.array([[center,.45,0],[other,.45,0],[wall,.45,0]])
            cloud = LidSurface.from_loops(xyz,[],[],1e-5)
            motion,early = blink_shapes(cloud,xyz,f,eye,self.rig,[],'Head')
            self.assertGreater(motion[0,2],0)
            np.testing.assert_array_equal(motion[1:],0)
            if early is not None:
                np.testing.assert_array_equal(early[1:],0)

    def test_independent_blink_axes_preserve_welded_motion_and_authored_drop(self):
        eye,z = neutral_eye(spike=True)
        f = fit_eye(z,eye,'L',self.rig)
        # A nonuniform interior vertex gives graph relaxation a lateral displacement.
        xs = np.linspace(.48,.58,7)
        ys = np.linspace(.37,.44,7)
        x,y = np.meshgrid(xs,ys)
        x[3,3] += .007
        xyz = np.column_stack((x.ravel(),y.ravel(),z[(y*256).astype(int),(x*256).astype(int)].ravel()))
        quad = np.array([[i,i+1,i+8,i+7] for i in range(42) if i%7<6])
        surface = LidSurface.from_loops(xyz,quad.ravel(),np.arange(0,quad.size,4),1e-6)
        rig = dict(self.rig,lid_smoothing_iterations=8,lid_drop_eye_height=.04)
        def solve(xy,depth):
            g = dict(lid_smoothing_xy_enabled=xy,lid_smoothing_z_enabled=depth)
            return blink_shapes(surface,xyz,f,dict(eye,geometry=g),rig,[],'Head')
        enabled,early = solve(True,True)
        xy_only,early_xy = solve(True,False)
        depth_only,early_z = solve(False,True)
        drop,empty = solve(False,False)
        np.testing.assert_array_equal(xy_only[:,:2],enabled[:,:2])
        np.testing.assert_array_equal(early_xy[:,:2],early[:,:2])
        np.testing.assert_array_equal(xy_only[:,2],0)
        np.testing.assert_array_equal(early_xy[:,2],0)
        np.testing.assert_array_equal(depth_only[:,:2],drop[:,:2])
        np.testing.assert_array_equal(early_z[:,:2],0)
        self.assertTrue(np.any(xy_only[:,0]))
        self.assertTrue(np.any(depth_only[:,2]))
        self.assertTrue(np.any(drop[:,1]))
        np.testing.assert_array_equal(drop[:,[0,2]],0)
        self.assertIsNone(empty)

    def test_switch_types_and_per_eye_precedence(self):
        key = "lid_smoothing_z_enabled"
        self.assertTrue(lid_switches({}, {})[key])
        self.assertFalse(lid_switches({key:False}, {})[key])
        self.assertTrue(lid_switches({key:False}, {key:True})[key])
        for bad in (0,1,None,"false"):
            with self.assertRaises(ValueError):
                check_eye_geometry({"geometry":{key:bad}})

    def test_per_eye_parameters_validate_and_override_rig(self):
        eye,z = neutral_eye()
        eye['geometry'] = dict(lid_prior_scale=0,lid_stiffness_eye_width=.05)
        check_eye_geometry(eye)
        f = fit_eye(z,eye,'L',dict(self.rig,lid_prior_scale=2))
        self.assertEqual(residual(f,eye,np.array([.53]),np.array([.45])).item(),0)
        for key,value in [('lid_apron_eye_width',-1),('lash_filter_eye_width',0),
                          ('lid_prior_scale',float('nan')),('lid_clean_relief_eye_width',True)]:
            with self.assertRaises(ValueError):
                lid_parameters({}, {key:value})

