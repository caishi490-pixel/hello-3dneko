# SPDX-License-Identifier: GPL-3.0-or-later
"""Closed-eye material and geometry inspection in the disposable verification scene."""

import json
import bpy
from mathutils import Vector
from scene import image_output, render


def diagnostic_surface(mat, profile, clay=False, overrides=None):
    if not mat.use_nodes:
        mat.use_nodes = True
        mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = mat.diffuse_color
    tree = mat.node_tree
    nodes = tree.nodes
    output = next(n for n in nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
    principled = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if clay:
        shader = nodes.new("ShaderNodeBsdfDiffuse")
        shader.inputs[0].default_value = (0.45, 0.45, 0.45, 1)
    else:
        shader = nodes.new("ShaderNodeEmission")
        # Read the original colour source and the installed layer masks. All
        # inspection-only nodes stay in this verification subprocess.
        if "facefx_albedo_node" in mat:
            original = nodes[mat["facefx_albedo_node"]]
            color = next(sock for sock in original.outputs if sock.identifier == mat["facefx_albedo_socket"])
        elif "facefx_constant_albedo" in mat:
            color = tuple(mat["facefx_constant_albedo"])
        else:
            color, _ = image_output(mat, profile, overrides or {})
        for mask_name, tex_name in json.loads(mat.get("facefx_paint_layers", "{}")).values():
            layer = nodes.new("ShaderNodeMixRGB")
            tree.links.new(nodes[mask_name].outputs[0], layer.inputs[0])
            if isinstance(color, tuple):
                layer.inputs[1].default_value = color
            else:
                tree.links.new(color, layer.inputs[1])
            tree.links.new(nodes[tex_name].outputs["Color"], layer.inputs[2])
            color = layer.outputs[0]
        if isinstance(color, tuple):
            shader.inputs[0].default_value = color
        else:
            tree.links.new(color, shader.inputs[0])
    surface = shader.outputs[0]
    # Preserve alpha-cut cards without carrying a bump map or a lighting normal into clay.
    if principled:
        alpha = principled.inputs["Alpha"]
        if alpha.is_linked or alpha.default_value < 1:
            mix = nodes.new("ShaderNodeMixShader")
            if alpha.is_linked:
                tree.links.new(alpha.links[0].from_socket, mix.inputs[0])
            else:
                mix.inputs[0].default_value = alpha.default_value
            tree.links.new(nodes.new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
            tree.links.new(surface, mix.inputs[2])
            surface = mix.outputs[0]
    tree.links.new(surface, output.inputs["Surface"])


def render_oblique_diagnostics(objects, light, camera_chart, profile, previews, overrides=None, denoising_state=None):
    materials = {slot.material for obj in objects for slot in obj.material_slots if slot.material}
    for mat in materials:
        diagnostic_surface(mat, profile, overrides=overrides)
    render(previews / "oblique_closed_albedo.png", denoising_state=denoising_state)
    for mat in materials:
        diagnostic_surface(mat, profile, clay=True)
    front, up = Vector(camera_chart["front"]), Vector(camera_chart["up"])
    center, span = Vector(camera_chart["center"]), camera_chart["span"]
    light.location = center + (front * 0.65 + up * 0.45 - up.cross(front) * 2) * span
    light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()
    light.data.size = span
    light.data.energy = 48 * span**2
    bpy.context.scene.world.node_tree.nodes.get("Background").inputs["Strength"].default_value = 0.18
    render(previews / "oblique_closed_clay.png", denoising_state=denoising_state)
