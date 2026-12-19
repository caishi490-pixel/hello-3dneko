# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the editable, standalone nape fixture in a clean Blender subprocess."""

import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hair_trio_geometry import PIVOT, PRESETS, ROLES, controls, guard_expression, loft, poses


def material(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = .48
    return mat


def mesh_object(name, points, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata((points / 1000).tolist(), [], faces.tolist())
    mesh.update()
    if mesh.validate():
        raise ValueError(f"{name}: Blender repaired invalid input geometry")
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for poly in mesh.polygons:
        poly.use_smooth = True
    return obj


def split_fans(mesh, faces, saddles):
    """Keep common saddle vertices, but shade the inner and outer fans separately."""
    normals = np.zeros((len(mesh.loops), 3))
    for saddle in saddles:
        loops = np.flatnonzero(faces.ravel() == saddle)
        directions = np.array([mesh.polygons[int(i) // 4].normal[:] for i in loops])
        for sign in (1, -1):
            selected = directions[:, 1] * sign > 0
            if selected.sum() != 4:
                raise ValueError("Expected four corners per normal fan")
            axis = directions[selected].mean(axis=0)
            normals[loops[selected]] = axis / np.linalg.norm(axis)
    mesh.normals_split_custom_set(normals.tolist())
    mesh.update()


def make_hair(pivot, preset):
    points, faces, uv, roles, saddles, tips = loft(preset)
    hair = mesh_object("NapeTrio", points - PIVOT, faces)
    hair.parent = pivot
    hair["preset"] = preset
    hair["parameters_mm"] = list(PRESETS[preset])
    mesh = hair.data
    colors = [(.49, .44, .36), (.86, .39, .13), (.068, .49, .48), (.96, .58, .22), (.08, .12, .17)]

    def group(name, ids):
        hair.vertex_groups.new(name=name).add(list(map(int, ids)), 1, "REPLACE")

    for i, (name, color) in enumerate(zip(ROLES, colors)):
        mesh.materials.append(material(name, color))
        group(name, np.unique(faces[roles == i]))
    group("Junctions", saddles)
    group("Tips", tips)
    for poly, role in zip(mesh.polygons, roles):
        poly.material_index = int(role)
        poly.use_smooth = bool(role != 4)
    for edge in mesh.edges:
        a, b = edge.key
        edge.use_edge_sharp = b < 46 and (b - a in (1, 45))
    layer = mesh.uv_layers.new(name="TrioAtlas")
    layer.data.foreach_set("uv", uv.astype("f").ravel())
    mesh.update()
    split_fans(mesh, faces, saddles)
    hair.shape_key_add(name="Basis", from_mix=False)
    for name, delta in controls(points, faces, roles):
        key = hair.shape_key_add(name=name, from_mix=False)
        key.data.foreach_set("co", ((points + delta - PIVOT) / 1000).astype("f").ravel())
        key.value = 0
        if name in ("Volume", "Sweep", "Length"):
            key.slider_min = -1
        if name.startswith("Guard"):
            driver = key.driver_add("value").driver
            driver.type = "SCRIPTED"
            for axis in "xyz":
                var = driver.variables.new()
                var.name = "r" + axis
                var.type = "TRANSFORMS"
                target = var.targets[0]
                target.id = pivot
                target.transform_type = "ROT_" + axis.upper()
                target.transform_space = "TRANSFORM_SPACE"
                target.rotation_mode = "XYZ"
            driver.expression = guard_expression(1 if name == "Guard -X" else -1)
    hair.active_shape_key_index = 1
    return hair


def make_collar():
    # A closed torus for the contact regression. No body or garment asset.
    n, m = 96, 16
    a, b = np.meshgrid(np.arange(n) * (2*np.pi/n), np.arange(m) * (2*np.pi/m), indexing="ij")
    r = 83 + 4 * np.cos(b)
    points = np.stack((r*np.cos(a), r*np.sin(a), -177 + 4*np.sin(b)), axis=-1)
    ids = np.arange(n*m).reshape(n, m)
    next_row = np.roll(ids, -1, axis=0)
    faces = np.stack((ids, next_row, np.roll(next_row, -1, axis=1), np.roll(ids, -1, axis=1)), axis=-1)
    collar = mesh_object("TestCollar", points.reshape(-1, 3), faces.reshape(-1, 4))
    collar.data.materials.append(material("Collar", (.18, .26, .32)))


def setup_view():
    center = Vector((0., .114, -.128))
    rotation = (-Vector((.37, 1, .08))).to_track_quat("-Z", "Y")
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.clip_start = .0001
                space.overlay.show_overlays = False
                space.shading.type = "SOLID"
                space.shading.color_type = "MATERIAL"
                view = space.region_3d
                view.view_location = center
                view.view_rotation = rotation
                view.view_distance = .245
                view.view_perspective = "ORTHO"
            elif area.type == "PROPERTIES":
                area.spaces.active.context = "DATA"


def build(path, preset):
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Use a fresh background Blender process")
    if path.exists() or path.suffix != ".blend":
        raise FileExistsError(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    pivot = bpy.data.objects.new("HeadPivot", None)
    scene.collection.objects.link(pivot)
    pivot.location = PIVOT / 1000
    pivot.rotation_mode = "XYZ"
    pivot.empty_display_size = .012
    hair = make_hair(pivot, preset)
    make_collar()
    for frame, angles in poses():
        pivot.rotation_euler = np.radians(angles)
        pivot.keyframe_insert(data_path="rotation_euler", frame=frame)
    scene.frame_end = 193
    scene.render.fps = 20
    for frame, label in [(1, "Rest"), (21, "Lift"), (41, "Reset"), (82, "-X"), (141, "+X"), (188, "Rest")]:
        scene.timeline_markers.new(label, frame=frame)
    scene.frame_set(1)
    hair.select_set(True)
    bpy.context.view_layer.objects.active = hair
    setup_view()
    bpy.data.texts.new("README").write(
        "NapeTrio | frame 1: Open A / Open B for inspection. Reset all sliders before playback.\n"
        "Frames 1-41: lift and return. Frames 42-193: coupled turns with driven guards.\n"
        "TestCollar is a synthetic regression fixture. Root cover is removable (22 quads).\n"
    )
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)


if __name__ == "__main__":
    target, variant = sys.argv[sys.argv.index("--") + 1:]
    build(Path(target).resolve(), int(variant))
