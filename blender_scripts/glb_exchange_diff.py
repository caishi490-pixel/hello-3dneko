# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare evaluated geometry & triangulation between a source .blend and exported .glb.

Detects triangulation diagonal flips, vertex quantization drift at rest, and posed
deformation discrepancies introduced during glTF/GLB export and re-import (including
Blender's morph-proxy node indirection for meshes with shape keys).
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Any

import bpy
import numpy as np
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloth_rig_inspector import map_humanoid_skeleton
from cloth_rig_validator import _apply_stress_pose, _reset_pose


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blend", required=True, type=Path, help="Source .blend file")
    p.add_argument("--glb", required=True, type=Path, help="Exported .glb / .gltf file to read back")
    p.add_argument("--objects", default="", help="Optional comma-separated mesh object names (defaults to all shared meshes)")
    p.add_argument("--pose", default="rest", help="Pose to evaluate alongside rest (e.g., rest, arms_up, stride)")
    p.add_argument("--max-rest-mm", type=float, default=0.5, help="Max allowed rest-pose vertex drift in mm")
    p.add_argument("--max-pose-mm", type=float, default=2.0, help="Max allowed posed vertex drift in mm")
    p.add_argument("--out-json", type=Path, default=None, help="Optional JSON report output path")
    p.add_argument("--out-npz", type=Path, default=None, help="Optional compressed NPZ dump of mapped points & triangles")
    return p.parse_args(argv)


def _read_glb_json(glb_path: Path) -> dict[str, Any]:
    if glb_path.suffix.lower() == ".gltf":
        return json.loads(glb_path.read_text(encoding="utf-8"))
    with glb_path.open("rb") as stream:
        magic, version, _, length, kind = struct.unpack("<4sIII4s", stream.read(20))
        if (magic, version, kind) != (b"glTF", 2, b"JSON"):
            raise ValueError(f"Expected valid GLB 2.0 JSON chunk in {glb_path}")
        return json.loads(stream.read(length))


def _evaluated_mesh_state(obj: bpy.types.Object) -> tuple[list[Any], list[tuple[int, int, int]]]:
    deps = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(deps)
    mesh = eval_obj.to_mesh()
    try:
        mesh.calc_loop_triangles()
        mw = eval_obj.matrix_world
        pts = [mw @ v.co for v in mesh.vertices]
        tris = [tuple(t.vertices) for t in mesh.loop_triangles]
    finally:
        eval_obj.to_mesh_clear()
    return pts, tris


def _capture_scene_state(names: list[str], pose: str) -> dict[str, tuple[list[Any], list[tuple[int, int, int]]]]:
    arm = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)
    if arm is not None:
        if arm.animation_data:
            arm.animation_data_clear()
        _reset_pose(arm)
        if pose != "rest":
            try:
                skel_map = map_humanoid_skeleton(arm)
                _apply_stress_pose(arm, skel_map, pose)
            except Exception:
                pass
        bpy.context.view_layer.update()

    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and obj.data.shape_keys and obj.data.shape_keys.animation_data:
            obj.data.shape_keys.animation_data_clear()

    return {name: _evaluated_mesh_state(bpy.data.objects[name]) for name in names}


def _resolve_glb_mesh_proxies(document: dict[str, Any], names: list[str]) -> None:
    """Resolve Blender glTF importer morph-proxy empties back to their underlying MESH objects."""
    nodes = document.get("nodes", [])
    gltf_meshes = document.get("meshes", [])
    for name in names:
        placeholder = bpy.data.objects.get(name)
        if placeholder is not None and placeholder.type == "MESH":
            continue
        schema = next((n for n in nodes if n.get("name") == name and "mesh" in n), None)
        if schema is None:
            continue
        mesh_idx = schema["mesh"]
        if not (0 <= mesh_idx < len(gltf_meshes)):
            continue
        mesh_name = gltf_meshes[mesh_idx].get("name", "")
        actual = next((o for o in bpy.context.scene.objects if o.type == "MESH" and o.data.name == mesh_name), None)
        if actual is not None:
            if placeholder is not None:
                placeholder.name = f"{name} | morph proxy"
            actual.name = name


def compare_blend_vs_glb(
    blend_path: Path,
    glb_path: Path,
    *,
    object_names: list[str] | None = None,
    pose: str = "rest",
    max_rest_mm: float = 0.5,
    max_pose_mm: float = 2.0,
    out_npz: Path | None = None,
) -> dict[str, Any]:
    bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False)
    blend_meshes = sorted(o.name for o in bpy.context.scene.objects if o.type == "MESH")
    if object_names:
        missing = [n for n in object_names if n not in blend_meshes]
        if missing:
            raise ValueError(f"Objects missing from source .blend: {missing}; available: {blend_meshes}")
        target_names = list(object_names)
    else:
        target_names = blend_meshes

    blend_rest = _capture_scene_state(target_names, "rest")
    blend_posed = blend_rest if pose == "rest" else _capture_scene_state(target_names, pose)

    document = _read_glb_json(glb_path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "disable_bone_shape" in bpy.ops.import_scene.gltf.get_rna_type().properties:
        bpy.ops.import_scene.gltf(filepath=str(glb_path), disable_bone_shape=True)
    else:
        bpy.ops.import_scene.gltf(filepath=str(glb_path))
    _resolve_glb_mesh_proxies(document, target_names)

    glb_meshes = {o.name for o in bpy.context.scene.objects if o.type == "MESH"}
    if object_names:
        missing_glb = [n for n in target_names if n not in glb_meshes]
        if missing_glb:
            raise ValueError(f"Objects missing from imported GLB: {missing_glb}; available: {sorted(glb_meshes)}")
    else:
        target_names = [n for n in target_names if n in glb_meshes]
        if not target_names:
            raise ValueError(f"No shared mesh names between .blend ({blend_meshes}) and .glb ({sorted(glb_meshes)})")

    glb_rest = _capture_scene_state(target_names, "rest")
    glb_posed = glb_rest if pose == "rest" else _capture_scene_state(target_names, pose)

    per_object: dict[str, Any] = {}
    npz_payload: dict[str, Any] = {}
    worst_rest_mm = 0.0
    worst_pose_mm = 0.0

    for name in target_names:
        base_pts, base_tris = blend_rest[name]
        posed_pts, _ = blend_posed[name]
        g_rest_pts, g_tris = glb_rest[name]
        g_posed_pts, _ = glb_posed[name]

        tree = KDTree(len(base_pts))
        for i, pt in enumerate(base_pts):
            tree.insert(pt, i)
        tree.balance()

        map_id: list[int] = []
        rest_errs: list[float] = []
        for pt in g_rest_pts:
            _, src_idx, err = tree.find(pt)
            map_id.append(src_idx)
            rest_errs.append(float(err))

        exported_tri_set = {tuple(sorted(map_id[j] for j in tri)) for tri in g_tris}
        blend_tri_set = {tuple(sorted(tri)) for tri in base_tris}
        added_tris = len(exported_tri_set - blend_tri_set)
        removed_tris = len(blend_tri_set - exported_tri_set)

        rest_mm_arr = 1000.0 * np.asarray(rest_errs, dtype=np.float64)
        pose_mm_arr = 1000.0 * np.asarray(
            [(gp - posed_pts[src_idx]).length for gp, src_idx in zip(g_posed_pts, map_id)],
            dtype=np.float64,
        )

        obj_rest_max = float(rest_mm_arr.max()) if len(rest_mm_arr) else 0.0
        obj_pose_q = [round(float(v), 4) for v in np.quantile(pose_mm_arr, [0.5, 0.95, 0.99, 1.0])] if len(pose_mm_arr) else [0.0, 0.0, 0.0, 0.0]
        obj_pose_max = obj_pose_q[-1]
        worst_idx = int(np.argmax(pose_mm_arr)) if len(pose_mm_arr) else -1

        obj_passed = bool(obj_rest_max <= max_rest_mm and obj_pose_max <= max_pose_mm)
        per_object[name] = {
            "blend_verts": len(base_pts),
            "glb_verts": len(g_rest_pts),
            "blend_tris": len(blend_tri_set),
            "glb_tris": len(exported_tri_set),
            "added_tris": added_tris,
            "removed_tris": removed_tris,
            "rest_max_mm": round(obj_rest_max, 4),
            "pose_quantiles_mm": {
                "p50": obj_pose_q[0],
                "p95": obj_pose_q[1],
                "p99": obj_pose_q[2],
                "max": obj_pose_q[3],
            },
            "worst_glb_vertex": worst_idx,
            "worst_source_vertex": map_id[worst_idx] if worst_idx >= 0 else -1,
            "passed": obj_passed,
        }
        worst_rest_mm = max(worst_rest_mm, obj_rest_max)
        worst_pose_mm = max(worst_pose_mm, obj_pose_max)

        if out_npz is not None:
            npz_payload[f"{name}_points"] = np.asarray([tuple(p) for p in g_posed_pts], dtype=np.float32)
            npz_payload[f"{name}_tris"] = np.asarray(g_tris, dtype=np.int32)
            npz_payload[f"{name}_ids"] = np.asarray(map_id, dtype=np.int32)
            npz_payload[f"{name}_source"] = np.asarray([tuple(p) for p in posed_pts], dtype=np.float32)

    if out_npz is not None:
        out_npz.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(out_npz, **npz_payload)

    return {
        "blend": blend_path.name,
        "glb": glb_path.name,
        "pose": pose,
        "max_rest_mm_limit": max_rest_mm,
        "max_pose_mm_limit": max_pose_mm,
        "worst_rest_mm": round(worst_rest_mm, 4),
        "worst_pose_mm": round(worst_pose_mm, 4),
        "passed": bool(worst_rest_mm <= max_rest_mm and worst_pose_mm <= max_pose_mm),
        "objects": per_object,
    }


def main() -> int:
    args = _parse_args()
    names = [s.strip() for s in args.objects.split(",") if s.strip()] if args.objects else None
    report = compare_blend_vs_glb(
        args.blend,
        args.glb,
        object_names=names,
        pose=args.pose,
        max_rest_mm=args.max_rest_mm,
        max_pose_mm=args.max_pose_mm,
        out_npz=args.out_npz,
    )
    if args.out_json is not None:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
