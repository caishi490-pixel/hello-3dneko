# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
from pathlib import Path
import shutil
import subprocess
import bpy, numpy as np
from mathutils.bvhtree import BVHTree
from pipeline.face_expressions.lid_surface import LidSurface
from pipeline.face_expressions.pose_settings import check_protected, deformation_weight, brow_motion, mouth_motion, resolve_rig
from pipeline.face_expressions.lid_geometry import blink_shapes
from scene import coords, topology, image_output

IDS = (
    "BlinkL",
    "BlinkR",
    "BrowInL",
    "BrowInR",
    "BrowUpL",
    "BrowUpR",
    "SmileL",
    "SmileR",
    "Frown",
    "Open",
    "Round",
    "Wide",
)


def keyname(k):
    return "FaceFX." + k


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def projected(o, m):
    p = coords(o)
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    if (
        len(p) != len(o.data.vertices)
        or len(ev.data.loops) != len(o.data.loops)
        or topology(ev) != topology(o)
    ):
        raise ValueError(
            "Evaluated topology differs at calibration: "
            + o.name
            + "; provide a topology-stable rig mesh"
        )
    return p @ m[:3, :3].T + m[:3, 3]


def depth_map(objects, points, n):
    verts = []
    faces = []
    offset = 0
    for o, xyz in zip(objects, points):
        ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
        m = ev.data
        m.calc_loop_triangles()
        verts.extend(xyz.tolist())
        faces.extend(
            [tuple(int(v) + offset for v in f.vertices) for f in m.loop_triangles]
        )
        offset += len(xyz)
    bvh = BVHTree.FromPolygons(verts, faces, all_triangles=True)
    cap = max(v[2] for v in verts) + 1
    result = np.full((n, n), np.nan)
    for y in range(n):
        for x in range(n):
            pt, *_ = bvh.ray_cast(((x + 0.5) / n, (y + 0.5) / n, cap), (0, 0, -1))
            if pt is not None:
                result[y, x] = pt.z
    return result


def drive(head, prop, keys, name):
    head[prop] = 0.0
    d = head.driver_add('["' + prop + '"]').driver
    d.type = "AVERAGE"
    v = d.variables.new()
    v.type = "SINGLE_PROP"
    v.targets[0].id_type = "KEY"
    v.targets[0].id = keys
    v.targets[0].data_path = keys.key_blocks[keyname(name)].path_from_id("value")


def lid_surface(mesh, xyz, span, rig):
    vertices = np.empty(len(mesh.loops), dtype=np.int32)
    starts = np.empty(len(mesh.polygons), dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", vertices)
    mesh.polygons.foreach_get("loop_start", starts)
    tolerance = span * rig.get("lid_seam_tolerance_eye_width", 1e-5)
    return LidSurface.from_loops(xyz, vertices, starts, tolerance)


def add_geometry(o, head, xyz, depth, mat, doc, p, fields):
    x, y, z = xyz.T
    n = len(depth)
    rig = resolve_rig(p["rig"], doc.get("rig_overrides", {}))
    eye = doc["eyes"]
    span = np.median([np.ptp(np.array(e["upper"])[:, 0]) for e in eye.values()])
    front = depth[
        np.clip((y * n).astype(int), 0, n - 1), np.clip((x * n).astype(int), 0, n - 1)
    ]
    visibility = (
        (x >= 0)
        & (x <= 1)
        & (y >= 0)
        & (y <= 1)
        & np.isfinite(front)
        & (front - z < rig["visibility_depth_eye_width"] * span)
    )
    feather = rig.get("protected_feather_eye_width", .12)
    deform = deformation_weight(x, y, visibility, doc["protected"], o.name, span*feather)
    surface = lid_surface(o.data, xyz, span, rig)
    if "FaceFX.Projection" in o.data.attributes:
        raise ValueError("FaceFX already installed on " + o.name)
    attr = o.data.attributes.new("FaceFX.Projection", "FLOAT_VECTOR", "POINT")
    attr.data.foreach_set(
        "vector", np.column_stack((x, y, visibility.astype(float))).astype("f").ravel()
    )

    if not o.data.shape_keys:
        o.shape_key_add(name="Basis", from_mix=False)
    keys = o.data.shape_keys
    if not keys.use_relative:
        raise ValueError("Absolute shape keys require conversion: " + o.name)
    basis = np.array([v.co[:] for v in keys.reference_key.data])
    to_local = np.linalg.inv(np.array(o.matrix_world)[:3, :3]) @ np.linalg.inv(
        mat[:3, :3]
    )

    def build(k, delta, auxiliary=False):
        if keyname(k) in keys.key_blocks:
            raise ValueError("Duplicate control " + k)
        shape = o.shape_key_add(name=keyname(k), from_mix=False)
        shape.data.foreach_set("co", (basis + delta @ to_local.T).astype("f").ravel())
        shape.value = 0
        if o != head and not auxiliary:
            dr = shape.driver_add("value").driver
            dr.type = "AVERAGE"
            v = dr.variables.new()
            v.type = "SINGLE_PROP"
            v.targets[0].id_type = "KEY"
            v.targets[0].id = head.data.shape_keys
            v.targets[0].data_path = head.data.shape_keys.key_blocks[
                keyname(k)
            ].path_from_id("value")

        return shape

    def build_motion(k, dx, dy, dz=0):
        delta = np.stack(np.broadcast_arrays(dx+0*x, dy+0*x, dz+0*x), axis=1)
        build(k, delta*deform[:,None])

    for side, e in eye.items():
        u = np.array(e["upper"])
        l = np.array(e["lower"])
        width = np.ptp(u[:,0])
        height = max(np.ptp(np.r_[u[:,1],l[:,1]]),1/n)
        full, early = blink_shapes(surface,xyz,fields[side],e,rig,doc["protected"],o.name)
        build("Blink"+side,full)
        if early is not None and p.get("early_lash_flattening",True):
            aux = build("LashFlatten"+side,early,auxiliary=True)
            driver = aux.driver_add("value").driver
            driver.type = "SCRIPTED"
            var = driver.variables.new()
            var.name = "blink"
            var.type = "SINGLE_PROP"
            var.targets[0].id_type = "KEY"
            var.targets[0].id = head.data.shape_keys
            var.targets[0].data_path = head.data.shape_keys.key_blocks[keyname("Blink"+side)].path_from_id("value")
            driver.expression = "min(1,(1-(1-blink)**5)/0.96875)-blink"
        for key, motion in brow_motion(side, e, rig, x, y, width, height, 1/n).items():
            build_motion(key, *motion)
    for key, motion in mouth_motion(doc["mouth"], rig, x, y).items():
        build_motion(key, *motion)
    for name in ("BlinkL", "BlinkR", "Open", "Round", "Wide"):
        drive(o, keyname(name), keys, name)


def bound_socket(tree, spec, output=False):
    node = tree.nodes.get(spec["node"])
    if node:
        sockets = node.outputs if output else node.inputs
        matches = [s for s in sockets if s.enabled and s.identifier == spec["socket"]]
        if not matches:
            matches = [s for s in sockets if s.enabled and s.name == spec["socket"]]
        if len(matches) == 1:
            return matches[0]
    raise ValueError(f"Missing or ambiguous material socket: {spec}")


def upstream_nodes(node):
    seen = set()
    queue = [node]
    while queue:
        node = queue.pop()
        if node not in seen:
            seen.add(node)
            queue.extend(link.from_node for inp in node.inputs for link in inp.links)
    return seen


def animated_default(tree, target):
    data = tree.animation_data
    if not data:
        return False
    path = target.path_from_id("default_value")
    if any(curve.data_path == path for curve in data.drivers):
        return True
    def has_curve(action, slot):
        if not action:
            return False
        if hasattr(action, "layers"):
            for layer in action.layers:
                for strip in layer.strips:
                    for bag in getattr(strip, "channelbags", ()):
                        if slot is None or bag.slot_handle == slot.handle:
                            if any(f.data_path == path for f in bag.fcurves):
                                return True
            return False
        return any(f.data_path == path for f in action.fcurves)
    if has_curve(data.action, getattr(data, "action_slot", None)):
        return True
    return any(has_curve(strip.action, getattr(strip, "action_slot", None))
               for track in data.nla_tracks for strip in track.strips if strip.type == "CLIP")


def bind_surface_input(tree, target, layers):
    """Interpolate at the measured input, leaving its consumers and other channels intact."""
    kind = target.type
    if kind not in ("RGBA", "VALUE", "VECTOR", "SHADER"):
        raise ValueError("Unsupported material input: " + target.path_from_id())
    if target.is_linked:
        original = target.links[0].from_socket
    else:
        if kind in ("VECTOR", "SHADER"):
            raise ValueError("Bind an explicitly connected vector/shader input: " + target.path_from_id())
        if animated_default(tree, target):
            raise ValueError("Bind upstream of the animated material default: " + target.path_from_id())
        original = tuple(target.default_value) if kind == "RGBA" else target.default_value

    def connect(value, socket):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value

    for tag, factor, replacement in layers:
        if kind == "SHADER":
            mix = tree.nodes.new("ShaderNodeMixShader")
            fac, a, b = mix.inputs
            result = mix.outputs[0]
        else:
            mix = tree.nodes.new("ShaderNodeMix")
            mix.data_type = {"RGBA": "RGBA", "VALUE": "FLOAT", "VECTOR": "VECTOR"}[kind]
            fac = next(s for s in mix.inputs if s.name == "Factor" and s.type == "VALUE")
            a, b = [next(s for s in mix.inputs if s.name == name and s.type == kind)
                    for name in ("A", "B")]
            result = next(s for s in mix.outputs if s.type == kind)
        mix.label = "FaceFX " + tag
        mix["facefx_binding"] = tag
        mix.location = (target.node.location.x - 240, target.node.location.y - 220)
        connect(factor, fac)
        connect(original, a)
        connect(replacement, b)
        original = result
    tree.links.new(original, target)


def shade(material, atlases, images, profile, color_override, binding):
    material.use_nodes = True
    t = material.node_tree
    out = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    if not out.inputs["Surface"].is_linked:
        raise ValueError("Unconnected material surface: " + material.name)
    # Resolve the authored endpoints before adding any nodes.
    existing_nodes = set(t.nodes)
    active = upstream_nodes(out.inputs["Surface"].links[0].from_node)
    albedos = [bound_socket(t, s) for s in binding["albedo_inputs"]]
    effects = []
    for spec in binding["eye_effects"]:
        target = bound_socket(t, spec)
        if "skin_source" in spec:
            value = bound_socket(t, spec["skin_source"], output=True)
            active.update(upstream_nodes(value.node))
            if value.type != target.type or target.node in upstream_nodes(value.node):
                raise ValueError("Incompatible or cyclic skin source: " + str(spec))
        else:
            if target.type != "VALUE":
                raise ValueError("covered_value requires a scalar socket: " + str(spec))
            value = spec["covered_value"]
        effects.append((target, value))
    if any(s.type != "RGBA" for s in albedos) or any(
            s.node not in active for s in albedos + [target for target, _ in effects]):
        raise ValueError("Choose live albedo colour inputs and eye-effect inputs on " + material.name)
    targets = albedos + [target for target, _ in effects]
    if len(set(targets)) != len(targets):
        raise ValueError("Two bindings resolve to the same material input on " + material.name)
    color, _ = image_output(material, profile, color_override)
    if isinstance(color, tuple):
        material["facefx_constant_albedo"] = list(color)
    else:
        material["facefx_albedo_node"] = color.node.name
        material["facefx_albedo_socket"] = color.identifier

    def node(kind, label):
        v = t.nodes.new(kind)
        v.label = label
        return v

    def setval(socket, v):
        if isinstance(v, (int, float)):
            socket.default_value = v
        else:
            t.links.new(v, socket)

    def calc(op, a, b=None):
        v = node("ShaderNodeMath", "FaceFX")
        v.operation = op
        setval(v.inputs[0], a)
        if b is not None:
            setval(v.inputs[1], b)
        return v.outputs[0]

    attr = node("ShaderNodeAttribute", "Neutral face coordinates")
    attr.attribute_name = "FaceFX.Projection"
    sep = node("ShaderNodeSeparateXYZ", "Calibrated face")
    t.links.new(attr.outputs["Vector"], sep.inputs[0])
    x, y, vis = sep.outputs
    params = {}
    for name in ("BlinkL", "BlinkR", "Open", "Round", "Wide"):
        a = node("ShaderNodeAttribute", name)
        a.attribute_type = "OBJECT"
        a.attribute_name = keyname(name)
        params[name] = a.outputs["Fac"]
    frames = [("BlinkL", params["BlinkL"]), ("BlinkR", params["BlinkR"])]
    if "Wide" in atlases:
        frames.extend([("Mouth", params["Open"]), ("Wide", params["Wide"])])
    else:
        oral = calc("MAXIMUM", params["Open"], calc("MULTIPLY", params["Wide"], profile["style"].get("wide_open_share", .32)))
        frames.append(("Mouth", oral))
    frames.append(("Round", params["Round"]))
    paint, covered = [], []
    diagnostic = {}
    for tag, frame in frames:
        needs_color = ("Mouth" if tag == "Wide" else tag) in binding["layers"]
        needs_coverage = bool(effects) and tag.startswith("Blink")
        if not (needs_color or needs_coverage):
            continue
        x0, y0, w, h = atlases[tag]["rect"]
        u = calc("DIVIDE", calc("SUBTRACT", x, x0), w)
        v = calc("DIVIDE", calc("SUBTRACT", y, y0), h)
        rect = calc(
            "MULTIPLY",
            calc("MULTIPLY", calc("GREATER_THAN", u, 0), calc("LESS_THAN", u, 1)),
            calc("MULTIPLY", calc("GREATER_THAN", v, 0), calc("LESS_THAN", v, 1)),
        )
        idx = calc("ROUND", calc("MULTIPLY", frame, 63))
        col = calc("MODULO", idx, 8)
        row = calc("FLOOR", calc("DIVIDE", idx, 8))
        co = node("ShaderNodeCombineXYZ", tag)
        setval(co.inputs[0], calc("DIVIDE", calc("ADD", col, u), 8))
        setval(
            co.inputs[1], calc("SUBTRACT", 1, calc("DIVIDE", calc("ADD", row, v), 8))
        )
        valid = calc("MULTIPLY", vis, rect)
        if needs_color:
            tex = node("ShaderNodeTexImage", tag)
            tex.image = images[tag]
            tex.extension = "CLIP"
            t.links.new(co.outputs[0], tex.inputs["Vector"])
            mask = calc("MULTIPLY", valid, tex.outputs["Alpha"])
            paint.append((tag, mask, tex.outputs["Color"]))
            diagnostic[tag] = [mask.node.name, tex.name]
        if needs_coverage:
            lid_tag = "Lid" + tag[-1]
            lid = node("ShaderNodeTexImage", lid_tag)
            lid.image = images[lid_tag]
            lid.extension = "CLIP"
            t.links.new(co.outputs[0], lid.inputs["Vector"])
            covered.append(calc("MULTIPLY", valid, lid.outputs["Color"]))
    for target in albedos:
        bind_surface_input(t, target, paint)
    if effects:
        closure = calc("MAXIMUM", *covered)
        for target, value in effects:
            if isinstance(value, bpy.types.NodeSocket) and target.node in upstream_nodes(value.node):
                raise ValueError("Cycle between eye effect bindings on " + material.name)
            bind_surface_input(t, target, [("lid coverage", closure, value)])
    material["facefx_paint_layers"] = json.dumps(diagnostic)
    # Arrange only the added nodes in topological columns.
    new = [n for n in t.nodes if n not in existing_nodes]
    levels = {}
    counts = {}
    for n in new:
        level = max(
            (levels.get(l.from_node, 0) + 1 for inp in n.inputs for l in inp.links),
            default=0,
        )
        levels[n] = level
        k = counts.get(level, 0)
        counts[level] = k + 1
        n.location = (
            out.location.x + (level - 14) * 190,
            out.location.y - 550 - k * 170,
        )


def install(job, w):
    cal = job["calibration"]
    doc = job["landmarks"]
    p = job["profile"]
    check_protected(doc["protected"], cal["objects"])
    objs = [bpy.data.objects[n] for n in cal["objects"]]
    # Separate data where other scene objects share the original mesh or materials.
    for o in objs:
        if topology(o) != cal["topology"][o.name]:
            raise ValueError("Stale topology: " + o.name)
        if o.data.users > 1:
            o.data = o.data.copy()
    m = np.array(cal["world_to_chart"])
    xyz = [projected(o, m) for o in objs]
    n = max(p.get("depth_resolution",256),doc["projection"]["resolution"])
    z = depth_map(objs,xyz,n)
    np.save(w/"neutral_depth.npy",z)
    request = w/"lid_request.json"
    request.write_text(json.dumps(job),encoding="utf8")
    # The host environment owns SciPy. Blender only exchanges numeric arrays.
    python = job.get("host_python") or os.environ.get("FACEFX_HOST_PYTHON") or shutil.which("python")
    if not python:
        raise ValueError("Set FACEFX_HOST_PYTHON to the host Python with FaceExpressions dependencies")
    try:
        subprocess.run([python,"-m","pipeline.face_expressions.lid_fit",str(w)],cwd=str(Path(__file__).resolve().parents[2]),check=True)
    finally:
        request.unlink(missing_ok=True)
    head = bpy.data.objects[cal['head']]
    for i in sorted(range(len(objs)),key=lambda i: objs[i]!=head):
        o,points = objs[i],xyz[i]
        fields = {}
        for side in doc["eyes"]:
            with np.load(w/f"lid_{i}_{side}.npz") as data:
                fields[side] = dict(data)
        add_geometry(o,head,points,z,m,doc,p,fields)
    meta = read(w / "atlases.json")
    imgs = {}
    image_tags = list(meta)
    if any(spec["eye_effects"] for spec in doc["materials"].values()):
        image_tags.extend(("LidL", "LidR"))
    for tag in image_tags:
        im = bpy.data.images.load(str(w / (tag + ".png")), check_existing=False)
        im.name = "FaceFX | " + tag
        im.alpha_mode = "STRAIGHT"
        if tag.startswith("Lid"):
            im.colorspace_settings.name = "Non-Color"
        im.pack()
        im.filepath = "//" + tag + ".png"
        im.packed_files[0].filepath = im.filepath
        imgs[tag] = im
    mats = {}
    bindings = doc["materials"]
    for o in objs:
        for slot in o.material_slots:
            old = slot.material
            if not old or old.name not in bindings:
                continue
            if old not in mats:
                new = old.copy()
                if not new.use_nodes:
                    new.use_nodes = True
                    new.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = old.diffuse_color
                override = cal.get("color_nodes", {}).get(old.name)
                shade(new, meta, imgs, p, {new.name: override} if override else {}, bindings[old.name])
                new["facefx_source_material"] = old.name
                mats[old] = new
            slot.material = mats[old]
    missing = set(bindings) - {m.name for m in mats}
    if missing:
        raise ValueError("Measured materials missing on installed objects: " + str(sorted(missing)))
    bpy.context.view_layer.update()
    h = head
    bpy.context.view_layer.objects.active = h
    h.select_set(True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(
        filepath=str(w / "expressions.blend"), compress=True, relative_remap=True
    )
