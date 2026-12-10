# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender-only scene I/O and orthographic registration."""

import bpy, numpy as np, json, hashlib, re, sys
from pathlib import Path
from mathutils import Vector


def load_asset(path):
    if path.suffix.lower() == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(path))
    elif path.suffix.lower() == ".glb":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(path))
    else:
        raise ValueError("Expected a .blend or .glb input")


def unit(x):
    a = np.asarray(x, dtype=float)
    if np.linalg.norm(a) < 1e-8:
        raise ValueError("Degenerate camera axes")
    return a / np.linalg.norm(a)


def coords(obj, evaluated=True):
    mesh = (
        obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        if evaluated
        else obj.data
    )
    a = np.empty(len(mesh.vertices) * 3, dtype="f")
    mesh.vertices.foreach_get("co", a)
    m = np.array(obj.matrix_world)
    return a.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def topology(obj):
    raw = np.empty(len(obj.data.loops), dtype="<i4")
    obj.data.loops.foreach_get("vertex_index", raw)
    return hashlib.sha256(raw.tobytes()).hexdigest()


def source_fingerprint(obj):
    m = obj.data

    def coords_hash(seq, prop, size):
        a = np.empty(len(seq) * size, "<f4")
        seq.foreach_get(prop, a)
        return hashlib.sha256(a.tobytes()).hexdigest()

    keys = m.shape_keys
    return dict(
        basis=coords_hash(m.vertices, "co", 3),
        transform=np.array(obj.matrix_world).round(7).tolist(),
        uv={u.name: coords_hash(u.data, "uv", 2) for u in m.uv_layers},
        old_shapes={
            k.name: [float(k.value), coords_hash(k.data, "co", 3)]
            for k in keys.key_blocks
            if not k.name.startswith("FaceFX.")
        }
        if keys
        else {},
    )


def find_subject(cfg, profile):
    mesh = [
        o
        for o in bpy.context.scene.objects
        if o.type == "MESH" and not o.hide_render and len(o.data.polygons)
    ]
    p = profile["capture"]
    if cfg.get("head"):
        h = next(o for o in mesh if o.name == cfg["head"])
        method = "override"
    else:

        def score(o):
            name = o.name.casefold()
            if any(k in name for k in p["exclude_names"] + p["detail_names"]):
                return 0
            return (
                (8 if any(k in name for k in p["head_names"]) else 0)
                + (
                    3
                    if any(
                        g.name.casefold() in p["head_names"] for g in o.vertex_groups
                    )
                    else 0
                )
                + min(0.9, np.log1p(len(o.data.vertices)) / 20)
            )

        h = max(mesh, key=score)
        method = (
            "mesh semantics" if score(h) >= 8 else "weighted bone or mesh complexity"
        )
    points = coords(h)
    up = unit(cfg.get("up") or p["up"])
    use = points
    head_groups = {
        g.index for g in h.vertex_groups if g.name.casefold() in p["head_names"]
    }
    if head_groups and len(points) == len(h.data.vertices):
        ids = [
            v.index
            for v in h.data.vertices
            if any(g.group in head_groups and g.weight > 0.5 for g in v.groups)
        ]
        if len(ids) > 8:
            use = points[ids]
            method += " + head weights"
    z = points @ up
    horiz = points - np.outer(z, up)
    if use is points and np.ptp(z) > p["whole_body_aspect"] * max(
        np.ptp(horiz, axis=0)
    ):
        use = points[z >= z.max() - np.ptp(z) * p["upper_body_fraction"]]
        method += " + upper crop"
    names = cfg.get("include", [])
    extra = [
        o
        for o in mesh
        if o != h
        and (
            o.name in names
            or (
                not cfg.get("only_head")
                and any(k in o.name.casefold() for k in p["detail_names"])
                and np.all(coords(o).mean(0) >= use.min(0) - np.ptp(use, axis=0) * 0.3)
                and np.all(coords(o).mean(0) <= use.max(0) + np.ptp(use, axis=0) * 0.3)
            )
        )
    ]
    if set(names) - {o.name for o in extra} - {h.name}:
        raise ValueError("Unknown --include object")
    return h, [h, *extra], use, method, up


def axes(front, up):
    up = unit(up)
    front = unit(np.array(front) - np.dot(front, up) * up)
    right = unit(np.cross(up, front))
    return right, up, front


def camera_matrix(points, front, up, profile, frame):
    right, up, front = axes(front, up)
    q = points @ np.stack([right, up, front]).T
    lo, hi = q.min(0), q.max(0)
    mid = (hi + lo) / 2
    span = max(hi[0] - lo[0], hi[1] - lo[1]) * profile["capture"]["padding"]
    if frame:
        x, y, s = frame
        mid[0] += (x - 0.5) * span
        mid[1] += (0.5 - y) * span
        span *= s
    center = np.stack([right, up, front]).T @ mid
    matrix = np.eye(4)
    matrix[:3, :3] = [right / span, -up / span, front / span]
    matrix[:3, 3] = [0.5, 0.5, 0] - matrix[:3, :3] @ center
    return dict(
        world_to_chart=matrix.tolist(),
        chart_to_world=np.linalg.inv(matrix).tolist(),
        span=float(span),
        front=front.tolist(),
        up=up.tolist(),
        center=center.tolist(),
    )


def setup_camera(cal, n):
    s = bpy.context.scene
    data = bpy.data.cameras.new("Expression orthographic inspection")
    cam = bpy.data.objects.new("Expression inspection", data)
    s.collection.objects.link(cam)
    front = Vector(cal["front"])
    up = Vector(cal["up"])
    right = up.cross(front)
    from mathutils import Matrix

    cam.matrix_world = Matrix((right, up, front)).transposed().to_4x4()
    cam.location = Vector(cal["center"]) + front * (cal["span"] * 4)
    data.type = "ORTHO"
    data.ortho_scale = cal["span"]
    data.clip_start = cal["span"] * 0.001
    data.clip_end = cal["span"] * 20
    s.camera = cam
    s.render.resolution_x = n
    s.render.resolution_y = n
    s.render.resolution_percentage = 100
    s.render.pixel_aspect_x = s.render.pixel_aspect_y = 1
    s.render.use_border = False
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGBA"
    if hasattr(s.render.image_settings, "media_type"):
        s.render.image_settings.media_type = "IMAGE"
    s.render.use_sequencer = False
    s.render.use_compositing = False
    return cam


def image_output(mat, profile, override):
    nodes = mat.node_tree.nodes
    if mat.name in override:
        return nodes[override[mat.name]].outputs[0], "explicit"
    images = [n for n in nodes if n.type == "TEX_IMAGE" and n.image]
    hints = profile["capture"]["basecolor_hints"]
    for n in images:
        if any(
            k in (n.image.name + " " + n.label + " " + n.name).casefold() for k in hints
        ):
            return n.outputs["Color"], "named albedo"
    for n in nodes:
        if n.type in ("BSDF_PRINCIPLED", "BSDF_DIFFUSE", "EMISSION"):
            inp = n.inputs["Base Color" if n.type == "BSDF_PRINCIPLED" else "Color"]
            if inp.is_linked:
                return inp.links[0].from_socket, "surface color graph"
    if len(images) == 1:
        return images[0].outputs["Color"], "single image"
    for n in nodes:
        if n.type in ("BSDF_PRINCIPLED", "BSDF_DIFFUSE", "EMISSION"):
            return tuple(
                n.inputs[
                    "Base Color" if n.type == "BSDF_PRINCIPLED" else "Color"
                ].default_value
            ), "constant"
    return tuple(mat.diffuse_color), "fallback material color"


def unlight(objects, p, override):
    used = {}
    for o in objects:
        for slot in o.material_slots:
            mat = slot.material
            if not mat or mat.name in used:
                continue
            mat.use_nodes = True
            t = mat.node_tree
            src, how = image_output(mat, p, override)
            used[mat.name] = how
            out = next(
                n for n in t.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output
            )
            em = t.nodes.new("ShaderNodeEmission")
            if isinstance(src, tuple):
                em.inputs[0].default_value = src
            else:
                t.links.new(src, em.inputs[0])
            surf = em.outputs[0]
            bs = next((n for n in t.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bs and (
                bs.inputs["Alpha"].is_linked or bs.inputs["Alpha"].default_value < 1
            ):
                mix = t.nodes.new("ShaderNodeMixShader")
                tr = t.nodes.new("ShaderNodeBsdfTransparent")
                alpha = bs.inputs["Alpha"]
                if alpha.is_linked:
                    t.links.new(alpha.links[0].from_socket, mix.inputs[0])
                else:
                    mix.inputs[0].default_value = alpha.default_value
                t.links.new(tr.outputs[0], mix.inputs[1])
                t.links.new(surf, mix.inputs[2])
                surf = mix.outputs[0]
            t.links.new(surf, out.inputs["Surface"])
    return used


def _file_sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _collect_node_tree_images(tree, seen_trees, images):
    if tree is None:
        return
    tree_id = tree.as_pointer()
    if tree_id in seen_trees:
        return
    seen_trees.add(tree_id)
    for node in tree.nodes:
        img = getattr(node, "image", None)
        if img is not None:
            images[img.as_pointer()] = img
        sub = getattr(node, "node_tree", None)
        if sub is not None:
            _collect_node_tree_images(sub, seen_trees, images)


def _expand_image_paths(img):
    raw = img.filepath_raw or img.filepath
    if not raw:
        return []
    abs_raw = bpy.path.abspath(raw, library=img.library)
    if img.source == "TILED" and len(getattr(img, "tiles", ())):
        paths = []
        for tile in img.tiles:
            code = str(tile.number)
            if "<UDIM>" in raw:
                r = raw.replace("<UDIM>", code)
                a = abs_raw.replace("<UDIM>", code)
            else:
                r = re.sub(r"(?<!\d)1\d{3}(?!\d)", code, raw, count=1)
                a = re.sub(r"(?<!\d)1\d{3}(?!\d)", code, abs_raw, count=1)
            paths.append((r, a))
        return paths
    return [(raw, abs_raw)]


def external_dependencies(objects):
    """Collect deterministic content records for unpacked external images and linked libraries."""
    images = {}
    seen_trees = set()
    for obj in objects:
        for slot in obj.material_slots:
            mat = slot.material
            if mat and mat.use_nodes:
                _collect_node_tree_images(mat.node_tree, seen_trees, images)
        for mod in getattr(obj, "modifiers", ()):
            tex = getattr(mod, "texture", None)
            if tex is not None and getattr(tex, "image", None) is not None:
                images[tex.image.as_pointer()] = tex.image
            ng = getattr(mod, "node_group", None)
            if ng is not None:
                _collect_node_tree_images(ng, seen_trees, images)

    records = []
    seen = set()

    def add_record(kind, name, raw_filepath, abs_path, library=None):
        resolved = Path(abs_path).resolve() if abs_path else None
        path_str = str(resolved) if resolved is not None else str(abs_path or "")
        key = (kind, name, raw_filepath, path_str)
        if key in seen:
            return
        seen.add(key)
        entry = {
            "kind": kind,
            "name": name,
            "raw_filepath": raw_filepath,
            "path": path_str,
        }
        if library:
            entry["library"] = library
        if resolved is not None and resolved.is_file():
            entry["missing"] = False
            entry["size"] = int(resolved.stat().st_size)
            entry["sha256"] = _file_sha256(resolved)
        else:
            entry["missing"] = True
            entry["size"] = 0
            entry["sha256"] = None
        records.append(entry)

    for img in images.values():
        if img.packed_file is not None:
            continue
        if img.source not in ("FILE", "SEQUENCE", "MOVIE", "TILED"):
            continue
        lib_name = img.library.name if img.library else None
        for raw_fp, abs_fp in _expand_image_paths(img):
            add_record("image", img.name, raw_fp, abs_fp, library=lib_name)

    for lib in bpy.data.libraries:
        raw_fp = lib.filepath
        if not raw_fp:
            continue
        parent = getattr(lib, "parent", None)
        abs_fp = bpy.path.abspath(raw_fp, library=parent)
        add_record("library", lib.name, raw_fp, abs_fp, library=parent.name if parent else None)

    records.sort(key=lambda d: (d["kind"], d["name"], d["raw_filepath"], d["path"]))
    return records


def configure_preview_denoising(scene, profile):
    """Default Cycles preview denoising off for portability; fall back gracefully if requested without OIDN."""
    requested = bool(profile.get("preview_denoising", False))
    state = {"requested": requested, "enabled": False, "fallback_reason": None}
    if not requested:
        scene.cycles.use_denoising = False
        return state
    build_opts = getattr(bpy.app, "build_options", None)
    oidn_built = getattr(build_opts, "openimagedenoise", None) if build_opts is not None else None
    denoiser_prop = scene.cycles.bl_rna.properties.get("denoiser")
    available = [item.identifier for item in denoiser_prop.enum_items] if denoiser_prop else []
    selected = getattr(scene.cycles, "denoiser", "OPENIMAGEDENOISE")
    if (selected == "OPENIMAGEDENOISE" and oidn_built is False) or (
        available and selected not in available
    ):
        reason = "Blender build lacks OpenImageDenoise support"
        scene.cycles.use_denoising = False
        state["fallback_reason"] = reason
        print(
            f"Warning: {reason}; falling back to Cycles use_denoising=False.",
            file=sys.stderr,
        )
        return state
    scene.cycles.use_denoising = True
    state["enabled"] = True
    return state


def render(path, denoising_state=None):
    sc = bpy.context.scene
    sc.render.filepath = str(path)
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as exc:
        msg = str(exc)
        if (
            sc.render.engine == "CYCLES"
            and sc.cycles.use_denoising
            and ("denoise" in msg.casefold() or "openimagedenoise" in msg.casefold())
        ):
            sc.cycles.use_denoising = False
            if denoising_state is not None:
                denoising_state["enabled"] = False
                denoising_state["fallback_reason"] = msg
            print(
                f"Warning: Cycles denoising failed ({msg}); falling back to use_denoising=False.",
                file=sys.stderr,
            )
            bpy.ops.render.render(write_still=True)
        else:
            raise


def capture(cfg, p, w):
    h, objects, points, method, up = find_subject(cfg, p)
    for o in bpy.context.scene.objects:
        if (
            o.type in ("MESH", "CURVE", "FONT", "SURFACE", "VOLUME", "POINTCLOUD")
            and o not in objects
        ):
            o.hide_render = True
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples = 1
    s.cycles.use_denoising = False
    s.render.film_transparent = True
    s.view_settings.view_transform = "Standard"
    s.view_settings.look = "None"
    s.view_settings.exposure = 0
    s.view_settings.gamma = 1
    s.render.dither_intensity = 0
    # Record external unpacked dependencies and source sockets before temporary unlit capture rewires anything.
    ext_deps = external_dependencies(objects)
    materials = {slot.material for obj in objects for slot in obj.material_slots if slot.material}
    material_sockets = {}
    for material in materials:
        if not material.use_nodes:
            material.use_nodes = True
            material.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = material.diffuse_color
        material_sockets[material.name] = {
            node.name: {
                "label": node.label, "type": node.type,
                "inputs": {s.identifier: s.type for s in node.inputs if s.enabled},
                "outputs": {s.identifier: s.type for s in node.outputs if s.enabled},
            } for node in material.node_tree.nodes
        }
    used = unlight(objects, p, cfg.get("color_nodes", {}))
    sequence = []
    if cfg.get("front"):
        dirs = [cfg["front"]]
    else:
        base = np.array((0, -1.0, 0))
        if abs(up @ base) > 0.95:
            base = np.array((1.0, 0, 0))
        r, u, f = axes(base, up)
        count = p["capture"]["azimuths"]
        dirs = [
            f * np.cos(a) + r * np.sin(a) for a in np.arange(count) * 2 * np.pi / count
        ]
        cams = [
            o
            for o in s.objects
            if o.type == "CAMERA"
            and any(k in o.name.casefold() for k in p["capture"]["camera_front_hints"])
        ]
        if cams:
            dirs.append(
                np.array(cams[0].matrix_world.to_quaternion() @ Vector((0, 0, 1)))
            )
    for i, vec in enumerate(dirs):
        cal = camera_matrix(points, vec, up, p, cfg.get("frame"))
        setup_camera(cal, p["capture"]["resolution"])
        name = f"view_{i:02d}.png"
        render(w / name)
        sequence.append(dict(**cal, image=name))
    (w / "capture.json").write_text(
        json.dumps(
            dict(
                views=sequence,
                head=h.name,
                objects=[o.name for o in objects],
                topology={o.name: topology(o) for o in objects},
                method=method,
                material_sources=used,
                material_sockets=material_sockets,
                color_nodes=cfg.get("color_nodes", {}),
                color_management=dict(
                    view_transform=str(s.view_settings.view_transform),
                    look=str(s.view_settings.look),
                    exposure=float(s.view_settings.exposure),
                    gamma=float(s.view_settings.gamma),
                    dither_intensity=float(s.render.dither_intensity),
                    color_mode=str(s.render.image_settings.color_mode),
                    film_transparent=bool(s.render.film_transparent),
                ),
                originals={o.name: source_fingerprint(o) for o in objects},
                external_dependencies=ext_deps,
            ),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )
