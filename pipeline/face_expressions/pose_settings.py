# SPDX-License-Identifier: Apache-2.0
"""Character pose overrides shared by atlas painting and the Blender subprocess."""
import math
import numpy as np


RIG_KEYS = ("brow_up_eye_height", "brow_in_eye_height", "brow_in_x_eye_width",
            "frown_drop_mouth_width", "lip_wide_stretch", "lip_round_forward")
# Character-scale settings shared by the profile rig and per-eye geometry.
LID_DEFAULTS = {
    "lid_apron_eye_width": .06, "lid_stiffness_eye_width": .08,
    "lid_prior_scale": 1., "lid_clean_relief_eye_width": .009,
    "lid_clean_depth_eye_width": .05, "lash_filter_eye_width": .065,
    "lash_detection_eye_width": .02,
}


LID_SWITCHES = ("lid_smoothing_xy_enabled", "lid_smoothing_z_enabled")


def lid_switches(rig, geometry):
    switches = {key: geometry.get(key, rig.get(key, True)) for key in LID_SWITCHES}
    for key, value in switches.items():
        if type(value) is not bool:
            raise ValueError(key + ": expected true or false")
    return switches


def lid_parameters(rig, geometry):
    result = {}
    for key, default in LID_DEFAULTS.items():
        result[key] = number(geometry.get(key, rig.get(key, default)), key)
    if result["lash_filter_eye_width"] <= 0:
        raise ValueError("lash_filter_eye_width must be positive")
    return result


POSE_TAGS = {"A": "Mouth", "O": "Round", "E": "Wide"}


def object_keys(value, allowed, label):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ValueError(f"{label}: expected an object with keys from {sorted(allowed)}")


def number(value, label, lower=0, upper=None):
    if (type(value) not in (float, int) or not math.isfinite(value)
            or (lower is not None and value < lower) or (upper is not None and value > upper)):
        raise ValueError(f"{label}: invalid finite numeric value")
    return value


def resolve_rig(rig, overrides):
    object_keys(overrides, (*RIG_KEYS, *LID_DEFAULTS, *LID_SWITCHES), "rig_overrides")
    for key, default in (("protected_feather_eye_width", .12), ("lid_seam_tolerance_eye_width", 1e-5)):
        if number(rig.get(key, default), key) <= 0:
            raise ValueError(key + " must be positive")
    brow = rig.get("brow_shift_eye_height", .22)
    legacy = (brow, brow*.7, .032, rig["smile_raise_mouth_width"], rig["lip_round_inset"], .013)
    return {**rig, **lid_parameters(rig, overrides), **lid_switches(rig, overrides), **{k: number(overrides.get(k, rig.get(k, default)), k)
                       for k, default in zip(RIG_KEYS, legacy)}}


def points(value, minimum, label):
    a = np.asarray(value)
    if (a.ndim != 2 or a.shape[1] != 2 or len(a) < minimum or a.dtype.kind not in "iuf"
            or not np.isfinite(a).all() or np.any((a < 0) | (a > 1))):
        raise ValueError(label + ": expected normalized chart coordinates")
    return a.astype(float)


def polygon(value, label):
    p = points(value, 3, label)
    x, y = p.T
    if abs(x @ np.roll(y, 1) - y @ np.roll(x, 1)) <= 1e-12:
        raise ValueError(label + ": degenerate polygon")


def check_eye_geometry(eye):
    geom = eye.get("geometry", {})
    object_keys(geom, ("depth_regions", "deform_polygon", "fixed_regions", "max_depth_eye_width",
                       "max_lateral_eye_width", "lid_drop_eye_height", "flatten_strength",
                       "edge_feather_eye_width", *LID_DEFAULTS, *LID_SWITCHES), "eye.geometry")
    lid_parameters({}, geom)
    lid_switches({}, geom)
    for k, v in geom.items():
        if k in LID_SWITCHES:
            continue
        if k == "deform_polygon":
            polygon(v, k)
        elif k in ("depth_regions", "fixed_regions"):
            if not isinstance(v, list) or (k == "depth_regions" and not v):
                raise ValueError(k + ": expected polygon list")
            for p in v:
                polygon(p, k)
        else:
            number(v, k, None if k == "lid_drop_eye_height" else 0, 1 if k == "flatten_strength" else None)


def check_mouth(mouth):
    poses = mouth.get("poses", {})
    object_keys(poses, POSE_TAGS, "mouth.poses")
    for name, pose in poses.items():
        object_keys(pose, ("upper", "lower", "forward"), name)
        upper, lower = [points(pose.get(k), 3, name+"."+k) for k in ("upper", "lower")]
        if any((np.diff(p[:, 0]) <= 0).any() for p in (upper, lower)):
            raise ValueError(name + ": draw lip edges screen-left to screen-right")
        if not np.allclose(upper[[0,-1]], lower[[0,-1]], rtol=0, atol=1e-6):
            raise ValueError(name + ": upper and lower edges must share both corners")
        xs = np.union1d(upper[:, 0], lower[:, 0])
        gap = np.interp(xs, *lower.T) - np.interp(xs, *upper.T)
        if gap.min() < -1e-6 or gap.max() <= 0:
            raise ValueError(name + ": crossed or closed target aperture")
        if "forward" in pose:
            number(pose["forward"], name+".forward", None)
    interior = mouth.get("interior", {})
    object_keys(interior, ("cavity", "teeth", "tongue"), "mouth.interior")
    for name, spec in interior.items():
        allowed = {"color", "samples", "visible", "outline"}
        if name != "cavity":
            allowed.add("band")
        if "outline" in spec:
            polygon(spec["outline"], name+".outline")
        object_keys(spec, allowed, "mouth.interior."+name)
        if "visible" in spec and type(spec["visible"]) is not bool:
            raise ValueError(name + ".visible must be boolean")
        if "color" in spec:
            if ("samples" in spec or not isinstance(spec["color"], list) or len(spec["color"]) != 3
                    or any(type(c) is not int or not 0 <= c <= 255 for c in spec["color"])):
                raise ValueError(name + ": specify one 8-bit sRGB colour or sample points")
        if "samples" in spec:
            points(spec["samples"], 1, name+".samples")
        if "band" in spec:
            number(spec["band"], name+".band", 0, 1)


def mouth_displacement(mouth, pose, x, y):
    """Chart-space motion at neutral coordinates; the painter samples the same deformed chart."""
    seam = np.asarray(mouth["seam"])
    width = np.ptp(seam[:, 0])
    u0 = np.interp(x, *np.asarray(mouth["upper"]).T)
    d0 = np.interp(x, *np.asarray(mouth["lower"]).T)
    t = np.clip((x - seam[0,0]) / width, 0, 1)
    upper, lower = np.asarray(pose["upper"]), np.asarray(pose["lower"])
    target_x = upper[0,0] + t*np.ptp(upper[:,0])
    upper_y, lower_y = np.interp(target_x, *upper.T), np.interp(target_x, *lower.T)
    # A collapsed neutral opening has a single surface at that column.
    v = np.clip((y-u0) / np.maximum(d0-u0, 1e-9), 0, 1)
    v = np.where((d0-u0 < 1e-9) & (abs(y-u0) < 1e-9), .5, v)
    dx = target_x - (seam[0,0] + t * width)
    dy = (upper_y-u0)*(1-v) + (lower_y-d0)*v
    outside = np.hypot(x - (seam[0,0]+t*width), np.maximum(0, np.maximum(u0-y, y-d0)))
    weight = np.clip(1 - outside/(width*.5), 0, 1)
    weight = weight*weight*(3-2*weight)
    return dx*weight, dy*weight, weight


def bell(x, y, cx, cy, rx, ry):
    r2 = ((x-cx)/rx)**2 + ((y-cy)/ry)**2
    return np.exp(-r2*1.5)*np.clip(2.5-r2, 0, 1)


def brow_motion(side, eye, rig, x, y, width, height, pixel):
    points = np.asarray(eye["brow"])
    brow = bell(x, y, *points.mean(0), width*.62, max(height*.52, pixel))
    inner = points[0] if side == "L" else points[-1]
    knit = bell(x, y, *inner, width*.42, max(height*.56, pixel))
    inward = -1 if side == "L" else 1
    return {"BrowUp"+side: (0, -height*rig["brow_up_eye_height"]*brow),
            "BrowIn"+side: (inward*width*rig["brow_in_x_eye_width"]*knit,
                            height*rig["brow_in_eye_height"]*knit)}


def mouth_motion(mouth, rig, x, y):
    lip = np.asarray(mouth["seam"])
    width = np.ptp(lip[:, 0])
    cx, cy = lip.mean(0)
    result, corners = {}, []
    for side, point, sign in (("R", lip[0], -1), ("L", lip[-1], 1)):
        weight = bell(x, y, *point, width*.42, width*.32)
        corners.append(weight)
        result["Smile"+side] = (width*rig["smile_widen_mouth_width"]*sign*weight,
                                -width*rig["smile_raise_mouth_width"]*weight, 0)
    result["Frown"] = (0, width*rig["frown_drop_mouth_width"]*sum(corners), 0)
    area = bell(x, y, cx, cy, width*.78, width*.43)
    dx = np.clip((x-cx)/(width*.5), -1, 1)
    result["Round"] = (-dx*width*rig["lip_round_inset"]*area, 0, width*rig["lip_round_forward"]*area)
    result["Wide"] = (dx*width*rig["lip_wide_stretch"]*area, 0, 0)
    result["Open"] = (0, width*rig["lip_open_down"]*bell(x, y, cx, cy+width*.14, width*.65, width*.33), 0)
    for name, pose in mouth.get("poses", {}).items():
        mx, my, weight = mouth_displacement(mouth, pose, x, y)
        forward = pose.get("forward", rig["lip_round_forward"] if name == "O" else 0)
        key = "Open" if name == "A" else POSE_TAGS[name]
        result[key] = (mx, my, forward*width*weight)
    return result


def separate_wide(mouth):
    return bool({"A", "E"}.intersection(mouth.get("poses", {})))


def signed_distance(x, y, polygon):
    """Positive inside, measured in normalized chart units."""
    inside = np.zeros_like(x, dtype=bool)
    distance2 = np.full(x.shape, np.inf)
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:]+polygon[:1]):
        dx, dy = bx-ax, by-ay
        if dx == dy == 0:
            continue
        t = np.clip(((x-ax)*dx + (y-ay)*dy)/(dx*dx+dy*dy), 0, 1)
        distance2 = np.minimum(distance2, (x-ax-dx*t)**2 + (y-ay-dy*t)**2)
        if dy:
            inside ^= ((ay > y) != (by > y)) & (x < ax + dx*(y-ay)/dy)
    return np.where(inside, 1, -1) * np.sqrt(distance2)


def skin_depth_surface(sx, sy, sz, x, y, cx, cy, width, height):
    """Fit local skin curvature; use a plane when the swatches only constrain a plane."""
    def basis(u, v):
        u, v = (u-cx)/width, (v-cy)/height
        return np.column_stack((np.ones_like(u), u, v, u*u, u*v, v*v))
    design = basis(sx, sy)
    count = 6 if len(sx) >= 12 and np.linalg.cond(design) < 100 else 3
    design = design[:, :count]
    weights = np.ones(len(sx))
    for _ in range(4):
        coef = np.linalg.lstsq(design*weights[:, None], sz*weights, rcond=None)[0]
        weights = np.minimum(1, width*.035/np.maximum(abs(design@coef-sz), 1e-8))
    return basis(x, y)[:, :count] @ coef


def check_protected(items, object_names=None):
    if not isinstance(items, list):
        raise ValueError("protected must be an array")
    for i, item in enumerate(items):
        label = f"protected[{i}]"
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            raise ValueError(label + ": expected a named polygon")
        label += " (" + item["name"] + ")"
        if item.get("geometry") not in ("paint_only", "freeze"):
            raise ValueError(label + ".geometry: explicitly choose paint_only or freeze")
        polygon(item.get("polygon"), label)
        if "objects" in item:
            names = item["objects"]
            if (item["geometry"] != "freeze" or not isinstance(names, list) or not names
                    or any(not isinstance(n, str) or not n.strip() for n in names) or len(names) != len(set(names))):
                raise ValueError(label + ".objects: supply unique participating object names for freeze")
            if object_names is not None and set(names) - set(object_names):
                raise ValueError(label + ".objects not in calibration: " + str(sorted(set(names)-set(object_names))))


def freeze_weight(x, y, ring, feather):
    if not np.isfinite(feather) or feather <= 0:
        raise ValueError("geometry freeze feather must be finite and positive")
    distance = -signed_distance(x, y, ring)
    t = np.clip(np.where(distance <= 8*np.finfo(float).eps, 0., distance)/feather, 0, 1)
    return t*t*(3-2*t)


def deformation_weight(x, y, visibility, items, object_name, feather):
    weight = visibility.astype(float)
    for item in items:
        if item["geometry"] == "freeze" and ("objects" not in item or object_name in item["objects"]):
            weight = np.minimum(weight, freeze_weight(x, y, item["polygon"], feather))
    return weight


def geometry_field(eye, x, y, width, default_feather=.12, freeze_feather=.12):
    spec = eye.get("geometry", {})
    custom = "deform_polygon" in spec
    boundary = spec["deform_polygon"] if custom else eye["cleanup_polygon"]
    distance = signed_distance(x, y, boundary)
    feather = width * spec.get("edge_feather_eye_width", default_feather)
    if feather:
        t = np.clip(distance/feather + (0 if custom else 1), 0, 1)
        weight = t*t*(3-2*t)
    else:
        weight = (distance >= 0).astype(float)
    for fixed in spec.get("fixed_regions", []):
        weight = np.minimum(weight, freeze_weight(x, y, fixed, width*freeze_feather))
    return weight


def reference_depth(eye, depth, protected):
    n = len(depth)
    iy, ix = np.nonzero(np.isfinite(depth))
    x, y = (ix+.5)/n, (iy+.5)/n
    regions = eye.get("geometry", {}).get("depth_regions", eye["skin_regions"])
    ok = np.zeros(len(x), dtype=bool)
    for poly in regions:
        ok |= signed_distance(x, y, poly) >= 0
    ok &= signed_distance(x, y, eye["cleanup_polygon"]) < 0
    for item in protected:
        ok &= signed_distance(x, y, item["polygon"]) < 0
    if ok.sum() < 3 or np.linalg.matrix_rank(np.stack((x[ok], y[ok], np.ones(ok.sum())), axis=1)) < 3:
        raise ValueError("Insufficient visible skin depth; mark eyes.*.geometry.depth_regions or increase depth_resolution")
    return x[ok], y[ok], depth[iy[ok], ix[ok]]
