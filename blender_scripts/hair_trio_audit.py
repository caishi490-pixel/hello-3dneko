# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent readback of a saved trio. Never import the builder or save the scene."""

import hashlib
import itertools
import json
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


def require(condition, message):
    if not condition:
        raise ValueError(message)


def evaluated(obj):
    instance = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = instance.data
    xyz = np.empty(3 * len(mesh.vertices), dtype="f")
    mesh.vertices.foreach_get("co", xyz)
    matrix = np.asarray(instance.matrix_world, dtype=float)
    points = xyz.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    mesh.calc_loop_triangles()
    tris = np.empty(3 * len(mesh.loop_triangles), dtype="i")
    mesh.loop_triangles.foreach_get("vertices", tris)
    return points * 1000, tris.reshape(-1, 3)


def tree(points, triangles):
    return BVHTree.FromPolygons(points.tolist(), triangles.tolist(), all_triangles=True)


def self_contact(bvh, triangles):
    # Ignore the shared edge or vertex of adjacent triangles.
    return any(
        i < j and not set(triangles[i]).intersection(triangles[j])
        for i, j in bvh.overlap(bvh)
    )


def topology(hair):
    mesh = hair.data
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        require((len(bm.verts), len(bm.edges), len(bm.faces)) == (1295, 2586, 1293),
                "Unexpected vertex, edge or face count")
        require(all(len(f.verts) == 4 for f in bm.faces), "Expected all quads")
        require(all(e.is_manifold and e.is_contiguous for e in bm.edges), "Bad edge or winding")
        require(all(v.is_manifold for v in bm.verts), "Non-manifold vertex")
        volume = bm.calc_volume(signed=True) * 1e9
        require(volume > 0, "Expected a positive enclosed volume")
    finally:
        bm.free()

    group = hair.vertex_groups["Junctions"].index
    ids = [v.index for v in mesh.vertices if any(g.group == group for g in v.groups)]
    require(len(ids) == 2, "Expected two shared junctions")
    tip_group = hair.vertex_groups["Tips"].index
    tips = [v.index for v in mesh.vertices if any(g.group == tip_group for g in v.groups)]
    require(len(tips) == 3, "Expected three distinct tips")
    for vertex in ids:
        y = [mesh.corner_normals[i].vector.y for i, loop in enumerate(mesh.loops)
             if loop.vertex_index == vertex]
        require(len(y) == 8 and sum(v > .7 for v in y) == sum(v < -.7 for v in y) == 4,
                f"Broken inside/outside normal fans at {vertex}")
    return {"vertices": len(mesh.vertices), "quads": len(mesh.polygons), "volume_mm3": volume,
            "junctions": ids, "tips": tips}


def uv_audit(mesh):
    """Reject positive-area UV intersections, permitting shared chart boundaries."""
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers.active
    corners = np.array([loop.uv[:] for loop in uv.data])
    require(np.isfinite(corners).all() and corners.min() >= 0 and corners.max() <= 1,
            "Invalid atlas coordinates")
    triangles = corners[[tri.loops[:] for tri in mesh.loop_triangles]]
    edges = np.roll(triangles, -1, axis=1) - triangles
    cross = edges[:, 0, 0] * edges[:, 1, 1] - edges[:, 0, 1] * edges[:, 1, 0]
    min_area = float(np.abs(cross).min() / 2)
    require(min_area > 1e-10, "Zero-area UV triangle")
    axes = np.stack([-edges[:, :, 1], edges[:, :, 0]], axis=-1)
    axes /= np.linalg.norm(axes, axis=2, keepdims=True)
    low, high = triangles.min(axis=1), triangles.max(axis=1)
    for i, t in enumerate(triangles):
        candidates = np.flatnonzero(np.all(
            (high[i] - low[:i] > 1e-7) & (high[:i] - low[i] > 1e-7), axis=1
        ))
        for j in candidates:
            normal = np.vstack((axes[i], axes[j])).T
            a, b = t @ normal, triangles[j] @ normal
            overlap = np.minimum(a.max(0), b.max(0)) - np.maximum(a.min(0), b.min(0))
            require(not np.all(overlap > 1e-7), f"Overlapping UV triangles {j}, {i}")
    mesh.calc_tangents(uvmap=uv.name)
    tangents = np.array([loop.tangent[:] for loop in mesh.loops])
    mesh.free_tangents()
    require(np.isfinite(tangents).all() and np.linalg.norm(tangents, axis=1).min() > 1e-6,
            "Missing tangent")
    return {"min_area": min_area, "overlap_pairs": 0, "zero_tangents": 0}


def check_sliders(hair, collar, rest):
    keys = hair.data.shape_keys.key_blocks
    faces = np.array([poly.vertices[:] for poly in hair.data.polygons])
    base = np.array([v.co[:] for v in keys[0].data])
    for key in keys[1:]:
        delta = np.array([v.co[:] for v in key.data]) - base
        require(np.isfinite(delta).all() and np.max(np.abs(delta)) > 1e-5,
                f"Empty or invalid deformation: {key.name}")
        require(np.max(np.abs(delta[:46])) < 1e-7, f"Root moved: {key.name}")
    # Both diagonal choices must keep each quad oriented consistently.
    triangles = np.concatenate([faces[:, ids] for ids in (
        [0, 1, 2], [0, 2, 3], [0, 1, 3], [1, 2, 3],
    )])

    def normals(points):
        v = points[triangles]
        n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
        length = np.linalg.norm(n, axis=1)
        require(length.min() > 2e-5, "Collapsed triangle")
        return n / length[:, None]

    reference = normals(rest)
    report = {}
    for name, names, values in (
        ("opening", ["Open A", "Open B"], np.linspace(0, 1, 11)),
        ("shaping", ["Volume", "Sweep", "Length"], np.linspace(-1, 1, 5)),
    ):
        count = 0
        for weights in itertools.product(values, repeat=len(names)):
            for label, value in zip(names, weights):
                keys[label].value = value
            bpy.context.view_layer.update()
            points, _ = evaluated(hair)
            directions = normals(points)
            a, b, c, d = np.split(directions, 4)
            require((a*b).sum(1).min() > 0 and (c*d).sum(1).min() > 0
                    and (reference*directions).sum(1).min() > .01, f"Fold at {name}: {weights}")
            bvh = tree(points, triangles)
            require(not self_contact(bvh, triangles), f"Self-contact at {name}: {weights}")
            require(not bvh.overlap(collar), f"Collar contact at {name}: {weights}")
            count += 1
        for label in names:
            keys[label].value = 0
        bpy.context.view_layer.update()
        require(np.max(np.abs(evaluated(hair)[0] - rest)) < .001, "Sliders failed to reset")
        report[name] = count
    return report

def check_motion(scene, hair, collar, rest):
    """Mute the real guards for the control measurement, then restore them."""
    keys = hair.data.shape_keys
    guards = [keys.key_blocks[name] for name in ("Guard -X", "Guard +X")]
    drivers = keys.animation_data.drivers
    require(len(drivers) == 2 and all(d.driver.is_valid and d.driver.is_simple_expression
                                     for d in drivers), "Invalid or non-simple drivers")
    require(not any(k.mute for k in guards), "Guard muted at load")
    pivot = scene.objects["HeadPivot"]
    require(hair.parent == pivot and scene.frame_end == 193, "Missing demo action")

    def compare(poses, set_pose):
        samples, raw_hits, corrected_hits = 0, [], []
        peak = np.zeros(2)
        for pose in poses:
            set_pose(pose)
            bpy.context.view_layer.update()
            points, indices = evaluated(hair)
            bvh = tree(points, indices)
            if bvh.overlap(collar) or self_contact(bvh, indices):
                corrected_hits.append(pose)
            peak = np.maximum(peak, [key.value for key in guards])
            for key in guards:
                key.mute = True
            bpy.context.view_layer.update()
            if tree(*evaluated(hair)).overlap(collar):
                raw_hits.append(pose)
            for key in guards:
                key.mute = False
            samples += 1
        require(peak.min() > .99, "Each guard must activate on its own side")
        return {"samples": samples, "muted_collar_contacts": raw_hits,
                "corrected_failures": corrected_hits, "peak_weights": peak.tolist()}

    def set_frame(frame):
        scene.frame_set(int(frame), subframe=frame % 1)

    def check_reset():
        bpy.context.view_layer.update()
        error = float(np.max(np.abs(evaluated(hair)[0] - rest)))
        require(error < .001 and max(abs(key.value) for key in guards) < 1e-6, "Failed reset")
        return error

    clip = compare((1 + j / 4 for j in range(769)), set_frame)
    clip["reset_mm"] = check_reset()
    require(clip["samples"] == 769, "Missing quarter-frame samples")
    scene.frame_set(1)
    # Readback process only. Never save the copy after detaching its action.
    pivot.animation_data_clear()

    def set_rotation(angles):
        pivot.rotation_euler = np.radians(angles)

    rotations = itertools.product(
        (-20, -17.5, -15, -12.5, -10, -7.5, -5, -2.5, 0, 7.5, 15),
        range(-12, 13, 3), range(-20, 21, 5),
    )
    grid = compare(rotations, set_rotation)
    set_rotation((0, 0, 0))
    grid["reset_mm"] = check_reset()
    return clip, grid


def audit(path):
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.context.view_layer.update()
    hair = scene.objects["NapeTrio"]
    keys = hair.data.shape_keys.key_blocks
    require(all(abs(k.value) < 1e-6 for k in keys[1:]), "Controls must start at zero")
    rest, _ = evaluated(hair)
    collar = tree(*evaluated(scene.objects["TestCollar"]))
    report = {
        "blender": bpy.app.version_string,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "preset": hair["preset"],
        "parameters_mm": list(hair["parameters_mm"]),
        "topology": topology(hair),
        "uv": uv_audit(hair.data),
        "sliders": check_sliders(hair, collar, rest),
    }
    clip, grid = check_motion(scene, hair, collar, rest)
    report.update(clip=clip, grid=grid)
    report["passed"] = not clip["corrected_failures"] and not grid["corrected_failures"]
    return report


if __name__ == "__main__":
    output = Path(sys.argv[sys.argv.index("--") + 1])
    try:
        result = audit(Path(bpy.data.filepath))
    except Exception as exc:
        result = {"passed": False, "error": str(exc)}
        with output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
        raise
    with output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
    require(result["passed"], "Contact regression. See audit report.")
