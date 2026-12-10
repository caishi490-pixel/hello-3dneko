# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender background entry point. Replace only selected FaceFX eye artwork in a new file."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline.face_expressions.pose_settings import check_protected


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source_node(node, index, operation):
    links = node.inputs[index].links
    if len(links) != 1 or getattr(links[0].from_node,"operation",None) != operation:
        raise ValueError("Edited FaceFX sampling graph at "+node.name)
    return links[0].from_node


def rectangle(texture):
    co=texture.inputs[0].links[0].from_node
    if co.type!="COMBXYZ": raise ValueError("Unrecognized FaceFX projection")
    u=source_node(source_node(source_node(co,0,"DIVIDE"),0,"ADD"),1,"DIVIDE")
    flipped=source_node(co,1,"SUBTRACT")
    v=source_node(source_node(source_node(flipped,1,"DIVIDE"),0,"ADD"),1,"DIVIDE")
    return [source_node(u,0,"SUBTRACT").inputs[1],source_node(v,0,"SUBTRACT").inputs[1],
            u.inputs[1],v.inputs[1]]


def linked_textures(tag):
    return [n for m in bpy.data.materials if m.node_tree for n in m.node_tree.nodes
            if n.type=="TEX_IMAGE" and n.label==tag and n.image and n.image.packed_file]


ap=argparse.ArgumentParser()
ap.add_argument("--previous",type=Path,required=True,help="Directory with currently installed tiles")
ap.add_argument("--proof",type=Path,required=True)
ap.add_argument("--side",action="append",choices=("L","R"),required=True)
ap.add_argument("--out",type=Path,required=True)
a=ap.parse_args(sys.argv[sys.argv.index("--")+1:])
out=a.out.resolve()
if out.suffix.lower()!=".blend" or out.exists() or not bpy.data.filepath:
    ap.error("open the input .blend in background and choose a new .blend path")
old_doc,new_doc=[read(folder/"face_landmarks.json") for folder in (a.previous,a.proof)]
try:
    check_protected(new_doc["protected"], [obj.name for obj in bpy.data.objects])
except ValueError as exc:
    ap.error(str(exc))
if old_doc["calibration_id"]!=new_doc["calibration_id"]:
    ap.error("registration changed; rebuild from the calibrated input")
if read(a.proof/"paint_gate.json")["errors"]:
    ap.error("paint gate failed")
old_meta,new_meta=[read(folder/"atlases.json") for folder in (a.previous,a.proof)]
expected={}
for side in sorted(set(a.side)):
    tag="Blink"+side
    art=new_doc["eyes"][side].get("closed_ink",{})
    if art.get("reviewed") is not True or not art.get("trace_note","").strip():
        ap.error(tag+" drawing still needs review")
    # Geometry/visibility still use the old neutral landmarks, occluders and cleaning mask.
    def geometry_fields(doc):
        art_only = {"closed_ink", "audit_x_range", "cover_upper", "cover_lower"}
        return ({k:v for k,v in doc["eyes"][side].items() if k not in art_only},
                doc["protected"], doc.get("rig_overrides", {}), doc["mouth"])
    if geometry_fields(old_doc)!=geometry_fields(new_doc):
        ap.error(tag+" neutral contours, geometry or occluders changed; use a full build")
    asset_tags = [tag]
    if old_meta[tag].get("coverage") != new_meta[tag].get("coverage") or old_doc.get("materials") != new_doc.get("materials"):
        ap.error("Material bindings or eyelid coverage format changed; use a full build")
    if new_meta[tag].get("coverage") and any(m["eye_effects"] for m in new_doc["materials"].values()):
        asset_tags.append("Lid"+side)

    # Colour and coverage can share coordinates. Validate all old rectangles
    # before writing any of them, including when the new artwork crop differs.
    sockets = {}
    replacements = []
    for asset in asset_tags:
        old_hash = sha((a.previous/(asset+".png")).read_bytes())
        textures = linked_textures(asset)
        if not textures or any(sha(n.image.packed_file.data) != old_hash for n in textures):
            ap.error(asset+" packed source differs from the previous artwork")
        new_file = (a.proof/(asset+".png")).resolve()
        new = bpy.data.images.load(str(new_file), check_existing=False)
        if list(new.size) != [v*8 for v in new_meta[tag]["tile"]]:
            ap.error(asset+" tile size mismatch")
        new.alpha_mode = textures[0].image.alpha_mode
        new.colorspace_settings.name = textures[0].image.colorspace_settings.name
        new.pack()
        new.filepath = "//"+asset+".png"
        new.packed_files[0].filepath = new.filepath
        new.name = "FaceFX | "+asset+" | ink"
        for tex in textures:
            for s, prev, nxt in zip(rectangle(tex), old_meta[tag]["rect"], new_meta[tag]["rect"]):
                if s.is_linked or abs(s.default_value-prev) > 2e-6:
                    ap.error(asset+" projection differs from previous artwork")
                sockets[s.as_pointer()] = (s, nxt)
            replacements.append((tex, new))
        expected[asset] = sha(new_file.read_bytes())
    for s, value in sockets.values():
        s.default_value = value
    for tex, new in replacements:
        tex.image = new
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(out),compress=True,relative_remap=True)
bpy.ops.wm.open_mainfile(filepath=str(out))
for tag,value in expected.items():
    nodes=linked_textures(tag)
    if not nodes or any(sha(n.image.packed_file.data)!=value for n in nodes):
        raise ValueError("Reopen check failed: "+tag)
print("Reopened and verified selected packed eye tiles:",", ".join(expected))
