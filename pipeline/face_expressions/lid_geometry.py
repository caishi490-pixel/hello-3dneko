# SPDX-License-Identifier: Apache-2.0
"""NumPy evaluation of a precomputed neutral lid surface in orthographic chart units."""
import numpy as np
from .pose_settings import deformation_weight, freeze_weight, lid_switches, signed_distance

# Frozen topology-balanced fit on 38 eyes. All depth terms are in eye widths.
COEFFICIENTS = (0.09215367793185571, 0.00672654426154611, -0.002465866596678402,
                0.015731659446788095, 0.04823886292011168)


def smootherstep(t):
    s = np.clip(t, 0., 1.)
    return s**3 * (10. + s * (-15. + 6.*s))


def lid_dome(distance_in_widths, aspect):
    return smootherstep(distance_in_widths/max(.5*aspect,1/80))


def amplitude(v_over_height, aspect, brow_drop):
    a,b,c,d,e = COEFFICIENTS
    return (a + b*np.clip(brow_drop,-.6,.6) + c*(aspect-.5)
            + d*np.exp(-((v_over_height+.22)/.12)**2)
            + e*np.exp(-((v_over_height-.30)/.14)**2))


def sample(field, key, x, y):
    xs,ys = field['x'],field['y']
    i = np.clip((x-xs[0])/(xs[1]-xs[0]),0,len(xs)-1)
    j = np.clip((y-ys[0])/(ys[1]-ys[0]),0,len(ys)-1)
    a,b = np.minimum(i.astype(int),len(xs)-2),np.minimum(j.astype(int),len(ys)-2)
    i,j = i-a,j-b
    z = field[key]
    return ((1-j)*((1-i)*z[b,a]+i*z[b,a+1]) + j*((1-i)*z[b+1,a]+i*z[b+1,a+1]))


def residual(field, eye, x, y):
    width,height = field['width'],field['height']
    d = signed_distance(x,y,eye['upper']+eye['lower'][::-1])/width
    raw = width*lid_dome(d,height/width)*sample(field,'amplitude',x,y)
    mix = smootherstep(d/.14)
    return (raw + mix*(sample(field,'smooth_residual',x,y)*width-raw))*field['prior_scale']


def blink_shapes(surface, xyz, field, eye, rig, protected, name):
    """Scatter both endpoint and optional early relief deltas through the same seam groups."""
    width,height = float(field['width']),float(field['height'])
    geom = eye.get('geometry',{})
    limit = geom.get('max_depth_eye_width',rig.get('flatten_eye_depth_limit'))
    if limit is None:
        limit = float(field['measured_depth_limit'])
    strength = geom.get('flatten_strength',rig.get('flatten_strength',.85))
    lateral = geom.get('max_lateral_eye_width',rig.get('lid_smoothing_xy_eye_width',.0075))
    drop = height*geom.get('lid_drop_eye_height',rig.get('lid_drop_eye_height',.065))
    switches = lid_switches(rig,geom)
    settings = dict(rig,flatten_eye_depth_limit=limit,lid_smoothing_xy_eye_width=lateral)
    x,y,z = xyz.T
    xs,ys = field['x'],field['y']
    ids = np.flatnonzero((x>=xs[0])&(x<=xs[-1])&(y>=ys[0])&(y<=ys[-1]))
    weight = np.zeros(len(x))
    early_offset = np.zeros(len(x))
    if len(ids):
        xx,yy,zz = xyz[ids].T
        dist = signed_distance(xx,yy,eye['cleanup_polygon'])
        apron = float(field['apron'])
        exterior = smootherstep(1+dist/max(apron,np.finfo(float).eps))
        if 'deform_polygon' in geom:
            exterior = 1.
        gate = np.where(dist>=0,1.,exterior*sample(field,'clearance',xx,yy))
        gate *= sample(field,'valid',xx,yy)
        feather = rig.get('protected_feather_eye_width',.12)*width
        gate *= deformation_weight(xx,yy,np.ones(len(ids),bool),protected,name,feather)
        if 'deform_polygon' in geom:
            inside = signed_distance(xx,yy,geom['deform_polygon'])
            soft = geom.get('edge_feather_eye_width',rig.get('edge_feather_eye_width',.12))*width
            gate *= smootherstep(inside/soft) if soft else (inside>=0)
        for ring in geom.get('fixed_regions',[]):
            gate = np.minimum(gate,freeze_weight(xx,yy,ring,feather))
        front = sample(field,'front',xx,yy)
        fair = sample(field,'fair',xx,yy)
        tolerance = sample(field,'sampling_depth',xx,yy)
        # Recover only layers directly under measured positive relief. A smooth
        # painted lid admits just the neutral front layer within ray precision.
        recovery = sample(field,'recovery_depth',xx,yy)
        # Fade through the buried layer, leaving points on the fair sheet
        # fully engaged where a sculpted front layer obscures them.
        fade = np.maximum(tolerance, .25*np.maximum(recovery-np.maximum(front-fair,0.),0.))
        gate *= smootherstep((zz-front+recovery+2*tolerance)/fade)
        weight[ids] = gate
        layer = np.minimum(zz-front,0.)*.012
        clean = smootherstep(1-abs(fair-front)/tolerance)*smootherstep(1-abs(zz-front)/tolerance)
        early_offset[ids] = (fair + layer + clean*(zz-front-layer) - zz)*strength
    # Use the virtual graph for tangential smoothing. Reproject depth after XY
    # relaxation so smoothing cannot pull an occluded tip back above the lid.
    no_relax = dict(settings,lid_smoothing_iterations=0)
    motion = np.zeros_like(xyz)
    if switches["lid_smoothing_xy_enabled"] and lateral:
        motion = surface.blink_delta(weight,early_offset,0.,width,settings)
        confidence = smootherstep(abs(early_offset)/max(width*float(field['relief_threshold']),1.e-12))
        shared = np.ones(len(surface.points))
        np.minimum.at(shared,surface.group,confidence)
        motion[:,:2] *= shared[surface.group,None]
    if not switches["lid_smoothing_z_enabled"]:
        # Keep the authored lid drop and the XY timing independently of relief in Z.
        motion[:,2] = 0.
        full = surface.blink_delta(weight,np.zeros(len(weight)),drop,width,no_relax) + motion
        early = motion if bool(field['sculpted']) and np.any(motion) else None
        return full,early
    ids = np.flatnonzero(weight>0)
    xx,yy = (xyz[ids,:2]+motion[ids,:2]).T
    early_offset[ids] += strength*(sample(field,'fair',xx,yy)-sample(field,'fair',x[ids],y[ids]))
    final_offset = early_offset.copy()
    final_offset[ids] += strength*residual(field,eye,xx,yy)
    full = surface.blink_delta(weight,final_offset,drop,width,no_relax)
    full[:,:2] += motion[:,:2]
    early = None
    if bool(field['sculpted']) and strength and np.any(early_offset[ids]):
        early = surface.blink_delta(weight,early_offset,0.,width,no_relax)
        early[:,:2] = motion[:,:2]
    return full,early

