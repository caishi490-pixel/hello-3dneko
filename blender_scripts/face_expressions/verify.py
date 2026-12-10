# SPDX-License-Identifier: GPL-3.0-or-later
import bpy, numpy as np, json
from mathutils import Vector
from scene import setup_camera, render, topology, source_fingerprint, configure_preview_denoising
from pipeline.face_expressions.pose_settings import separate_wide, resolve_rig, lid_switches
from install import IDS, bound_socket, keyname, lid_surface, projected
from pipeline.face_expressions.lid_surface import audit_shape_geometry, boundary_probes
from eyelid_views import render_oblique_diagnostics
from lid_qa import BlinkAudit


def verify(job, w, baseline=False):
    cal = job["calibration"]
    p = job["profile"]
    doc = job["landmarks"]
    hd = bpy.data.objects[cal["head"]]
    objects = [bpy.data.objects[n] for n in cal["objects"]]
    ks = hd.data.shape_keys
    keys = ks.key_blocks if ks else {}
    errors = []
    metrics = {}
    rig = resolve_rig(p["rig"], doc.get("rig_overrides", {}))
    disabled = set()
    if not rig["brow_up_eye_height"]:
        disabled.update(("BrowUpL", "BrowUpR"))
    if not (rig["brow_in_eye_height"] or rig["brow_in_x_eye_width"]):
        disabled.update(("BrowInL", "BrowInR"))
    if not rig["frown_drop_mouth_width"]:
        disabled.add("Frown")
    if not rig["lip_wide_stretch"] and "E" not in doc["mouth"].get("poses", {}):
        disabled.add("Wide")
    if not (rig["lip_round_inset"] or rig["lip_round_forward"]) and "O" not in doc["mouth"].get("poses", {}):
        disabled.add("Round")
    axis_settings = {side: lid_switches(rig,eye.get("geometry",{})) for side,eye in doc["eyes"].items()}
    metrics["lid_smoothing"] = axis_settings
    # XY smoothing is relief dependent. With Z off and no authored drop, a
    # smooth eye can have a stationary Blink key that still drives the artwork.
    stationary_blinks = set()
    for side,axes in axis_settings.items():
        geometry = doc["eyes"][side].get("geometry",{})
        if not axes["lid_smoothing_z_enabled"] and not geometry.get("lid_drop_eye_height",rig.get("lid_drop_eye_height",.065)):
            stationary_blinks.add("Blink"+side)
    metrics["disabled_by_rig"] = sorted(disabled)
    span = float(np.median([np.ptp(np.asarray(e["upper"])[:,0]) for e in doc["eyes"].values()]))
    chart = np.asarray(cal["world_to_chart"])
    metrics["lid_surfaces"] = {}
    neutral_points, pairs = [], []
    for o in [] if baseline else objects:
        original = cal["originals"][o.name]
        new = source_fingerprint(o)
        if not original["old_shapes"] and list(new["old_shapes"]) == ["Basis"]:
            new["old_shapes"] = {}
        if original != new:
            errors.append("original shape, base, transform or UV changed: " + o.name)
        if topology(o) != cal["topology"][o.name]:
            errors.append("changed topology: " + o.name)
        xyz = projected(o, chart)
        surface = lid_surface(o.data, xyz, span, rig)
        neutral_points.append(xyz)
        pairs.append(surface.pairs)
        projection = np.empty((len(xyz), 3), dtype="f")
        o.data.attributes["FaceFX.Projection"].data.foreach_get("vector", projection.ravel())
        probes = boundary_probes(xyz, surface.edges, projection[:,2] > .5, doc, o.name)
        result = dict(surface.stats, blink={}, regions=[p[-1] for p in probes])
        metrics["lid_surfaces"][o.name] = result
        base = np.empty((len(xyz),3), dtype="f")
        o.data.shape_keys.reference_key.data.foreach_get("co", base.ravel())
        to_chart = chart[:3,:3] @ np.asarray(o.matrix_world)[:3,:3]
        for k in IDS:
            block = o.data.shape_keys.key_blocks.get(keyname(k))
            if not block:
                errors.append("missing " + k)
                continue
            positions = np.empty_like(base)
            block.data.foreach_get("co", positions.ravel())
            local_delta = positions.astype(float)-base
            # Shape keys store float32 local positions. Bound accumulation of their
            # rounding error in chart units, independently of the pairing tolerance.
            magnitude = max(float(np.max(abs(positions))), float(np.max(abs(base))), 1e-12)
            precision = 8*np.finfo(np.float32).eps*magnitude*np.linalg.norm(to_chart, ord=2)
            chart_delta = local_delta @ to_chart.T
            if k.startswith("Blink"):
                side = k[-1]
                axes = axis_settings[side]
                if not axes["lid_smoothing_z_enabled"] and np.max(abs(chart_delta[:,2])) > precision:
                    errors.append(k + " moves in disabled depth axis on " + o.name)
                if not axes["lid_smoothing_xy_enabled"]:
                    drop = doc["eyes"][side].get("geometry",{}).get("lid_drop_eye_height",rig.get("lid_drop_eye_height",.065))
                    if np.max(abs(chart_delta[:,:1 if drop else 2])) > precision:
                        errors.append(k + " moves in disabled smoothing axes on " + o.name)
            seam, failures = audit_shape_geometry(k, xyz, chart_delta, surface.pairs, probes, span, precision)
            errors.extend(o.name + ": " + message for message in failures)
            if seam is not None:
                result["blink"][k] = dict(seam, rounding_tolerance_chart=float(precision))
            if o == hd:
                metrics[k + "_max_local_delta"] = float(abs(local_delta).max())
                if k not in disabled and k not in stationary_blinks and not np.any(local_delta):
                    errors.append("inactive shape on head: " + k)
    if not baseline:
        installed = {slot.material.get("facefx_source_material"): slot.material
                     for obj in objects for slot in obj.material_slots
                     if slot.material and "facefx_source_material" in slot.material}
        for name, binding in doc["materials"].items():
            mat = installed.get(name)
            if mat is None:
                errors.append("missing measured material: " + name)
                continue
            tree = mat.node_tree
            layers = json.loads(mat["facefx_paint_layers"])
            expected = set(binding["layers"])
            if "Mouth" in expected and separate_wide(doc["mouth"]):
                expected.add("Wide")
            if set(layers) != expected:
                errors.append("missing paint layers: " + name)
            for endpoint in binding["albedo_inputs"]:
                socket = bound_socket(tree, endpoint)
                if not socket.links or socket.links[0].from_node.get("facefx_binding") != next(reversed(layers), None):
                    errors.append("disconnected albedo: " + name + " " + str(endpoint))
            for endpoint in binding["eye_effects"]:
                socket = bound_socket(tree, endpoint)
                if not socket.links or socket.links[0].from_node.get("facefx_binding") != "lid coverage":
                    errors.append("disconnected eyelid coverage: " + name + " " + str(endpoint))
    for v in bpy.data.images:
        if v.name.startswith("FaceFX |") and not v.packed_file:
            errors.append("unpacked " + v.name)
    sc = bpy.context.scene
    for o in sc.objects:
        if (
            o.type in ("MESH", "CURVE", "FONT", "SURFACE", "VOLUME", "POINTCLOUD")
            and o not in objects
        ):
            o.hide_render = True
        if o.type == "LIGHT":
            o.hide_render = True
    sc.render.engine = "CYCLES"
    sc.cycles.samples = p.get("preview_samples", 8)
    denoising_state = configure_preview_denoising(sc, p)
    metrics["preview_denoising"] = denoising_state
    sc.render.film_transparent = False
    world = bpy.data.worlds.new("Expression check world")
    world.use_nodes = True
    world.node_tree.nodes.get("Background").inputs[0].default_value = (
        0.55,
        0.55,
        0.55,
        1,
    )
    sc.world = world
    corners = np.array(
        [
            *doc["mouth"]["lower"],
            *(pt for pose in doc["mouth"].get("poses", {}).values() for k in ("upper","lower") for pt in pose[k]),
            *doc["eyes"]["R"]["brow"],
            *doc["eyes"]["L"]["brow"],
            doc["anchors"]["chin"],
        ]
    )
    lo, hi = corners.min(0), corners.max(0)
    center = np.r_[(lo + hi) / 2, 0.0, 1.0]
    c = dict(cal)
    c["center"] = (np.array(cal["chart_to_world"]) @ center)[:3].tolist()
    c["span"] = cal["span"] * max(hi - lo) * p["rig"]["preview_padding"]
    size = p.get("preview_resolution", 512)
    camera = setup_camera(c, size)
    light = bpy.data.lights.new("Expression soft light", "AREA")
    l = bpy.data.objects.new("Expression soft light", light)
    sc.collection.objects.link(l)
    right = Vector(c["up"]).cross(Vector(c["front"]))
    l.location = (
        Vector(c["center"])
        + (Vector(c["front"]) * 2 + Vector(c["up"]) - right * 0.65) * c["span"]
    )
    l.rotation_euler = (
        (Vector(c["center"]) - l.location).to_track_quat("-Z", "Y").to_euler()
    )
    light.size = c["span"] * 3
    light.energy = 45 * c["span"] ** 2
    poses = {
        "neutral": {},
        "half": {"BlinkL": 0.5, "BlinkR": 0.5},
        "closed": {"BlinkL": 1, "BlinkR": 1},
        "wink_L": {"BlinkL": 1},
        "wink_R": {"BlinkR": 1},
        "brow_smile": {"BrowInL": 0.8, "BrowUpR": 0.7, "SmileL": 1, "SmileR": 1},
        "A": {"Open": 1},
        "O": {"Round": 1},
        "E": {"Wide": 1},
        "oblique_closed": {"BlinkL": 1, "BlinkR": 1},
    }
    q = w / "previews"
    q.mkdir(exist_ok=True)
    if baseline:
        render(q / "source_neutral.png", denoising_state=denoising_state)
        return
    # The shared oblique camera is set once. Render the closed diagnostic last.
    audit = BlinkAudit(job,w,objects,neutral_points,pairs)
    blink_frames,blink_errors = {},[]
    bpy.context.view_layer.update()
    front_camera = camera.matrix_world.copy()
    closed = poses.pop("oblique_closed")
    oblique = {f"oblique_{k}": poses[k] for k in doc["mouth"].get("poses", {})}
    oblique["oblique_half"] = poses["half"]
    oblique["oblique_closed"] = closed
    for label, values in {**poses, **oblique}.items():
        for name in IDS:
            keys[keyname(name)].value = values.get(name, 0.0)
        bpy.context.view_layer.update()
        for o in objects:
            ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            for k in ("Open", "Round", "Wide", "BlinkL", "BlinkR"):
                if abs(ev[keyname(k)] - values.get(k, 0)) > 0.0001:
                    errors.append("driver " + o.name + " " + k + " " + label)
            for side in ("L","R"):
                aux = ev.data.shape_keys.key_blocks.get(keyname("LashFlatten"+side))
                if aux:
                    blink = values.get("Blink"+side,0.)
                    expected = min(1.,(1.-(1.-blink)**5)/.96875)-blink
                    if abs(aux.value-expected)>1.e-5:
                        errors.append("lash driver " + o.name + " " + side + " " + label)
        if label in ("half","closed"):
            frame,failures = audit.measure()
            blink_frames[label] = frame
            blink_errors.extend(label+": "+failure for failure in failures)
        if label == next(iter(oblique)):
            distance = (camera.location-Vector(c["center"])).length
            camera.location += right.normalized() * distance * np.tan(np.deg2rad(29.))
            camera.rotation_euler = (
                (Vector(c["center"]) - camera.location)
                .to_track_quat("-Z", "Y")
                .to_euler()
            )
        render(q / (label + ".png"), denoising_state=denoising_state)
    # The last pose and camera are still the closed oblique view. Only change shading.
    render_oblique_diagnostics(
        objects, l, c, p, q, cal.get("color_nodes"), denoising_state=denoising_state
    )
    oblique_matrix = np.array(camera.matrix_world).tolist()
    for label,amount in (("oblique_half_clay",.5),("half_clay",.5),("closed_clay",1.)):
        if label=="half_clay":
            camera.matrix_world = front_camera
        for side in ("L","R"):
            keys[keyname("Blink"+side)].value = amount
        bpy.context.view_layer.update()
        render(q/(label+".png"), denoising_state=denoising_state)
    errors.extend(blink_errors)
    metrics["blink_geometry"] = blink_frames
    paint_path = w/"paint_gate.json"
    paint = json.loads(paint_path.read_text(encoding="utf8")) if paint_path.is_file() else {}
    audit_errors = blink_errors + paint.get("errors",[])
    (w/"blink_audit.json").write_text(json.dumps(dict(
        status="FAIL" if audit_errors else "PASS",errors=audit_errors,geometry=blink_frames,lid_smoothing=axis_settings,
        paint_motion={tag:entry["motion"] for tag,entry in paint.get("metrics",{}).items()
                      if tag.startswith("Blink") and "motion" in entry}),indent=2,allow_nan=False),encoding="utf8")
    (w / "rig_qa.json").write_text(
        json.dumps(
            {
                "status": "FAIL" if errors else "PASS",
                "metrics": metrics,
                "errors": errors,
                "preview_chart_center": center[:2].tolist(),
                "preview_chart_span": c["span"] / cal["span"],
                "oblique_camera": {
                    "matrix_world": oblique_matrix,
                    "azimuth_degrees": float(np.degrees(np.arccos(np.clip(
                        np.dot(np.asarray(oblique_matrix)[:3,2],cal["front"]),-1.,1.)))),
                    "ortho_scale": camera.data.ortho_scale,
                    "resolution": size,
                    "pose": {"BlinkL": 1.0, "BlinkR": 1.0},
                },
            }
        ),
        encoding="utf8",
    )
