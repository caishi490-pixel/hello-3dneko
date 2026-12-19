"""CLI entrypoint for Hello 3DNeko — AI-driven end-to-end 3D asset & garment production workflow."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from math import isfinite
from pathlib import Path

from pipeline.config import (
    DEFAULT_BLENDER_EXE,
    REPO_ROOT,
    CodexSettings,
    ProjectConfig,
    init_project,
    load_project,
    require_blender,
)
from pipeline.asset_triage import triage_asset
from pipeline.glb_postprocess import repair_zero_tangents
from pipeline.hair_trio import add_hair_trio_parser
from pipeline.image_tools import audit_uv_atlas
from pipeline.experiment_ledger import compute_ledger_summary, load_experiments, rebuild_scorecard_markdown
from pipeline.stages import STAGE_ORDER, run_stage_range
from pipeline.topology_agent_loop import RetopoCriteria, run_closed_loop_retopo
from pipeline.uv_bake_agent_loop import UVBakeCriteria, run_closed_loop_uv_bake, run_uv_exchange_repair
from pipeline.uv_backends import DEFAULT_TEXELS_PER_UNIT, XAtlasProfile
from pipeline.cloth_rig_agent_loop import ClothRigCriteria, run_closed_loop_cloth_rig
from pipeline.studio_mcp import run_stdio_mcp
from pipeline.studio_server import run_studio_server
from pipeline.vrm_spring_bone import inject_vrm_spring_bones, inspect_vrm_spring_bones
from pipeline.uv_hd_retex import add_parser as add_uv_hd_retex_parser
from pipeline.face_expressions import add_parser as add_face_expressions_parser


def cmd_init(args: argparse.Namespace) -> int:
    projects_dir = Path(args.projects_dir) if args.projects_dir else REPO_ROOT / "projects"
    cfg = ProjectConfig(
        character_id=args.id,
        character_name=args.name,
        design_brief=args.brief,
        reference_images=[str(Path(p).resolve()) for p in (args.ref or [])],
        codex=CodexSettings(mode=args.codex_mode),
    )
    layout = init_project(projects_dir, cfg, overwrite=args.force)
    print(json.dumps({"status": "initialized", "project_root": str(layout.root)}, ensure_ascii=False, indent=2))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    layout, cfg, store = load_project(Path(args.project))
    manifest = store.load()
    print(
        json.dumps(
            {
                "character_id": cfg.character_id,
                "character_name": cfg.character_name,
                "project_root": str(layout.root),
                "codex_mode": cfg.codex.mode,
                "stages": manifest.get("stages", {}),
                "rodin_jobs": {k: {"action": v.get("action"), "status": v.get("status")} for k, v in manifest.get("rodin_jobs", {}).items()},
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    layout, cfg, store = load_project(Path(args.project))
    if args.codex_mode:
        cfg.codex.mode = args.codex_mode
    result = run_stage_range(
        layout,
        cfg,
        store,
        from_stage=args.from_stage,
        to_stage=args.to_stage,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_inspect_uv(args: argparse.Namespace) -> int:
    regions = json.loads(Path(args.regions_json).read_text(encoding="utf-8-sig"))
    res = audit_uv_atlas(Path(args.texture), regions, Path(args.out), starved_threshold_px=args.threshold)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_triage(args: argparse.Namespace) -> int:
    profile = triage_asset(args.input, args.out)
    print(json.dumps(profile, ensure_ascii=False, indent=2))
    return 0


def cmd_pack_glb(args: argparse.Namespace) -> int:
    result = repair_zero_tangents(args.input, args.out)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_retopo(args: argparse.Namespace) -> int:
    criteria = RetopoCriteria(
        min_faces=args.min_faces,
        max_faces=args.max_faces,
        min_quad_ratio=args.min_quad_ratio,
        min_valence4_ratio=args.min_valence4_ratio,
    )
    res = run_closed_loop_retopo(
        input_asset=Path(args.input),
        work_dir=Path(args.out),
        criteria=criteria,
        max_iterations=args.max_iters,
        dry_run=args.dry_run,
        shell_contract=json.loads(Path(args.shell_contract).read_text(encoding="utf-8-sig")) if args.shell_contract else None,
        pymeshlab_operation=args.pymeshlab_operation,
        knowledge_dir=args.knowledge_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") in ("delivered", "dry_run") else 1


def cmd_uv_bake(args: argparse.Namespace) -> int:
    if args.repair_uv_exchange:
        if args.high is not None or args.uv_backend != "blender" or args.texels_per_unit is not None:
            print(json.dumps({"status": "failed", "reason": "Repair-only mode does not accept a high-poly reference or a UV backend override"}))
            return 1
        res = run_uv_exchange_repair(Path(args.low), Path(args.out), dry_run=args.dry_run)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["status"] in {"delivered", "dry_run"} else 1
    if args.high is None:
        print(json.dumps({"status": "failed", "reason": "--high is required for UV baking"}))
        return 1
    profile = None
    if args.uv_backend == "xatlas":
        try:
            density = DEFAULT_TEXELS_PER_UNIT if args.texels_per_unit is None else args.texels_per_unit
            profile = XAtlasProfile(args.texture_size, density)
        except ValueError as error:
            print(json.dumps({"status": "failed", "reason": str(error)}))
            return 1
    elif args.texels_per_unit is not None:
        print(json.dumps({"status": "failed", "reason": "--texels-per-unit requires --uv-backend xatlas"}))
        return 1
    criteria = UVBakeCriteria(
        max_overlap_pct=args.max_overlap_pct,
        max_p95_stretch=args.max_p95_stretch,
        min_packing_coverage_pct=args.min_pack_pct,
        min_bake_coverage=args.min_bake_cov,
        max_heuristic_cross_layer_pct=args.max_heuristic_cross_layer_pct,
    )
    res = run_closed_loop_uv_bake(
        high_poly=Path(args.high),
        low_poly=Path(args.low),
        work_dir=Path(args.out),
        criteria=criteria,
        max_iterations=args.max_iters,
        texture_size=args.texture_size,
        seed=args.seed,
        dry_run=args.dry_run,
        xatlas_profile=profile,
        knowledge_dir=args.knowledge_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") in ("delivered", "dry_run") else 1


def cmd_cloth_rig(args: argparse.Namespace) -> int:
    criteria = ClothRigCriteria(
        max_rest_clipping_pct=args.max_rest_clip_pct,
        max_pose_clipping_pct=args.max_pose_clip_pct,
        max_penetration_mm=args.max_pen_mm,
        max_collapsed_edges_pct=args.max_collapse_pct,
        max_overstretched_edges_pct=args.max_stretch_pct,
    )
    res = run_closed_loop_cloth_rig(
        body_asset=Path(args.body),
        garment_asset=Path(args.garment),
        work_dir=Path(args.out),
        criteria=criteria,
        max_iterations=args.max_iters,
        seed=args.seed,
        dry_run=args.dry_run,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("status") in ("delivered", "dry_run") else 1


def cmd_cloth_audit(args: argparse.Namespace) -> int:
    asset = Path(args.asset).resolve()
    out_json = Path(args.out_json).resolve() if args.out_json else None
    if not asset.is_file() or asset.suffix.lower() not in {".blend", ".glb", ".gltf"}:
        print(json.dumps({"status": "failed", "reason": "Expected an existing .blend, .glb, or .gltf asset"}))
        return 1
    if out_json and (out_json == asset or (out_json.is_file() and out_json.samefile(asset))):
        print(json.dumps({"status": "failed", "reason": "The audit report must not overwrite the source asset"}))
        return 1
    if (
        any(not isfinite(v) or v < 0 for v in (args.threshold_mm, args.min_depth_mm))
        or args.min_depth_mm > args.threshold_mm or args.top_k < 1
    ):
        print(json.dumps({"status": "failed", "reason": "Require 0 <= min depth <= threshold (finite), and top-k >= 1"}))
        return 1

    for pair in args.layer_pair:
        outer, separator, inner = pair.partition(":")
        if not separator or not outer.strip() or not inner.strip() or outer.strip() == inner.strip():
            print(json.dumps({"status": "failed", "reason": "--layer-pair must name two different meshes: OUTER:INNER"}))
            return 1
    if args.poses is not None:
        poses = [part.strip() for part in args.poses.split(",")]
        if not set(poses) <= {"rest", "arms_up", "torso_twist", "deep_squat", "stride"}:
            print(json.dumps({"status": "failed", "reason": "--poses must list known pose names"}))
            return 1

    worker = REPO_ROOT / "blender_scripts" / "multi_layer_audit.py"
    try:
        if out_json:
            out_json.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".cloth_audit_", dir=out_json.parent if out_json else None) as tmp:
            staged_report = Path(tmp) / "report.json"
            cmd = [
                require_blender(DEFAULT_BLENDER_EXE), "-b", "--disable-autoexec",
                "--python-exit-code", "1", "--python", str(worker), "--",
                "--asset", str(asset), "--out-json", str(staged_report),
                "--threshold-mm", str(args.threshold_mm), "--min-depth-mm", str(args.min_depth_mm),
                "--top-k", str(args.top_k),
            ]
            if args.poses is not None:
                cmd.extend(["--poses", args.poses])
            for pair in args.layer_pair:
                cmd.extend(["--layer-pair", pair])
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=600, check=False)
            if proc.returncode or not staged_report.is_file():
                raise RuntimeError((proc.stderr or proc.stdout)[-2000:] or "Blender did not produce an audit report")
            payload = json.loads(staged_report.read_text(encoding="utf-8-sig"))
            passed = payload["passed"]
            if not isinstance(passed, bool):
                raise ValueError("Blender audit report is missing a Boolean verdict")
            if out_json:
                staged_report.replace(out_json)
    except (OSError, subprocess.TimeoutExpired, RuntimeError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"status": "failed", "reason": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if passed else 1


def cmd_experiments(args: argparse.Namespace) -> int:
    kdir = Path(args.knowledge_dir) if args.knowledge_dir else REPO_ROOT / "knowledge"
    rows = load_experiments(kdir)
    md = rebuild_scorecard_markdown(kdir)
    summary = compute_ledger_summary(rows)
    print(
        json.dumps(
            {
                "summary": summary,
                "scorecard_md": str(md),
                "runs": rows[-args.limit :] if args.limit > 0 else rows,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_visual_cull(args: argparse.Namespace) -> int:
    script = REPO_ROOT / "blender_scripts" / "visual_face_picker_culler.py"
    cmd = [
        DEFAULT_BLENDER_EXE,
        "-b",
        "--python-exit-code",
        "1",
        "--python",
        str(script),
        "--",
        "--input",
        str(Path(args.input).resolve()),
        "--out-dir",
        str(Path(args.out).resolve()),
        "--mode",
        args.mode,
        "--views",
        args.views,
        "--res",
        str(args.res),
        "--id-res",
        str(args.id_res),
        "--grow-angle-deg",
        str(args.grow_angle_deg),
        "--grow-hops",
        str(args.grow_hops),
        "--xray-depth-m",
        str(args.xray_depth_m),
        "--bisect-depth-m",
        str(args.bisect_depth_m),
        "--prune-cut-slivers",
        str(args.prune_cut_slivers),
        "--orphan-max-pct",
        str(args.orphan_max_pct),
    ]
    if args.target_mesh:
        cmd.extend(["--target-mesh", args.target_mesh])
    if args.xray_garment:
        cmd.append("--xray-garment")
    if args.auto_interior:
        cmd.append("--auto-interior")
    if args.mask_json:
        cmd.extend(["--mask-json", str(Path(args.mask_json).resolve())])
    for pk in args.pick or []:
        cmd.extend(["--pick", pk])
    for ex in args.exclude or []:
        cmd.extend(["--exclude", ex])
    for bi in args.bisect or []:
        cmd.extend(["--bisect", bi])
    if args.dry_run:
        print(json.dumps({"status": "dry_run", "command": "visual-cull", "mode": args.mode, "blender_cmd": cmd}, ensure_ascii=False, indent=2))
        return 0
    return int(subprocess.run(cmd, check=False).returncode)


def cmd_surgeon(args: argparse.Namespace) -> int:
    script = REPO_ROOT / "blender_scripts" / "agent_mesh_surgeon.py"
    cmd = [
        DEFAULT_BLENDER_EXE,
        "-b",
        "--python-exit-code",
        "1",
        "--python",
        str(script),
        "--",
        "--session",
        str(Path(args.session).resolve()),
        "--action",
        args.action,
        "--view",
        args.view,
        "--zoom",
        str(args.zoom),
        "--res",
        str(args.res),
        "--id-res",
        str(args.id_res),
        "--op",
        args.op,
        "--depth-m",
        str(args.depth_m),
        "--angle-deg",
        str(args.angle_deg),
        "--steps",
        str(args.steps),
        "--orphan-max-pct",
        str(args.orphan_max_pct),
    ]
    if args.input:
        cmd.extend(["--input", str(Path(args.input).resolve())])
    if args.target_mesh:
        cmd.extend(["--target-mesh", args.target_mesh])
    if args.focus_selected:
        cmd.append("--focus-selected")
    if args.box:
        cmd.extend(["--box", args.box])
    if args.point:
        cmd.extend(["--point", args.point])
    if args.xray:
        cmd.append("--xray")
    if args.quadify:
        cmd.append("--quadify")
    if args.out_blend:
        cmd.extend(["--out-blend", str(Path(args.out_blend).resolve())])
    if args.out_glb:
        cmd.extend(["--out-glb", str(Path(args.out_glb).resolve())])
    for ln in args.line or []:
        cmd.extend(["--line", ln])
    if args.dry_run:
        print(json.dumps({"status": "dry_run", "command": "surgeon", "action": args.action, "blender_cmd": cmd}, ensure_ascii=False, indent=2))
        return 0
    return int(subprocess.run(cmd, check=False).returncode)


def cmd_dojo(args: argparse.Namespace) -> int:
    script = REPO_ROOT / "blender_scripts" / "surgeon_dojo.py"
    cmd = [
        DEFAULT_BLENDER_EXE,
        "-b",
        "--python-exit-code",
        "1",
        "--python",
        str(script),
        "--",
        "--dojo-dir",
        str(Path(args.dojo_dir).resolve()),
        "--exam",
        args.exam,
        "--action",
        args.action,
        "--target-tris",
        str(args.target_tris),
    ]
    if args.candidate:
        cmd.extend(["--candidate", str(Path(args.candidate).resolve())])
    if args.session:
        cmd.extend(["--session", str(Path(args.session).resolve())])
    if args.dry_run:
        print(json.dumps({"status": "dry_run", "command": "dojo", "action": args.action, "blender_cmd": cmd}, ensure_ascii=False, indent=2))
        return 0
    return int(subprocess.run(cmd, check=False).returncode)


def cmd_hair_craft(args: argparse.Namespace) -> int:
    script = REPO_ROOT / "blender_scripts" / "hair_craft_toolkit.py"
    cmd = [
        DEFAULT_BLENDER_EXE,
        "-b",
        "--python-exit-code",
        "1",
        "--python",
        str(script),
        "--",
        "--mode",
        args.mode,
        "--out-dir",
        str(Path(args.out).resolve()),
        "--root-hex",
        args.root_hex,
        "--mid-hex",
        args.mid_hex,
        "--tip-hex",
        args.tip_hex,
        "--res",
        str(args.res),
    ]
    if args.input:
        cmd.extend(["--input", str(Path(args.input).resolve())])
    if args.body:
        cmd.extend(["--body", str(Path(args.body).resolve())])
    if args.hair_mesh:
        cmd.extend(["--hair-mesh", args.hair_mesh])
    if args.strip_uv:
        cmd.append("--strip-uv")
    if args.add_scalp_cap:
        cmd.append("--add-scalp-cap")
    if args.toon_mat:
        cmd.append("--toon-mat")
    if args.dry_run:
        print(json.dumps({"status": "dry_run", "command": "hair-craft", "mode": args.mode, "blender_cmd": cmd}, ensure_ascii=False, indent=2))
        return 0
    return int(subprocess.run(cmd, check=False).returncode)


def cmd_hair_rebuild(args: argparse.Namespace) -> int:
    script = REPO_ROOT / "blender_scripts" / "charm_hair_rebuilder.py"
    cmd = [
        DEFAULT_BLENDER_EXE,
        "-b",
        "--python-exit-code",
        "1",
        "--python",
        str(script),
        "--",
        "--input" if args.input else "--json",
        str(Path(args.input or args.json).resolve()),
        "--out-dir",
        str(Path(args.out).resolve()),
        "--root-hex",
        args.root_hex,
        "--mid-hex",
        args.mid_hex,
        "--tip-hex",
        args.tip_hex,
        "--samples",
        str(args.samples),
        "--res",
        str(args.res),
    ]
    if args.meta:
        cmd.extend(["--meta", str(Path(args.meta).resolve())])
    if args.gap_json:
        cmd.extend(["--gap-json", str(Path(args.gap_json).resolve())])
    if args.head:
        cmd.extend(["--head", str(Path(args.head).resolve())])
    if args.atlas:
        cmd.extend(["--atlas", str(Path(args.atlas).resolve())])
    if args.no_render:
        cmd.append("--no-render")
    if args.dry_run:
        print(json.dumps({"status": "dry_run", "command": "hair-rebuild", "blender_cmd": cmd}, ensure_ascii=False, indent=2))
        return 0
    return int(subprocess.run(cmd, check=False).returncode)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Hello 3DNeko — Multi-Agent 3D Character, Topology, UV/Bake & Garment Rigging Pipeline"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Initialize a new character project workspace")
    p_init.add_argument("--id", required=True, help="Slug ID (e.g., neko_demo_v1)")
    p_init.add_argument("--name", required=True, help="Character display name")
    p_init.add_argument("--brief", required=True, help="Visual & outfit design brief")
    p_init.add_argument("--ref", action="append", help="Optional reference image path (repeatable)")
    p_init.add_argument("--projects-dir", default="", help="Base projects folder override")
    p_init.add_argument("--codex-mode", default="manual", choices=("manual", "cli", "desktop"))
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_status = sub.add_parser("status", help="Show stage & Rodin manifest status for a project")
    p_status.add_argument("--project", required=True)
    p_status.set_defaults(func=cmd_status)

    stage_help = ", ".join(f"{s.index}={s.name}" for s in STAGE_ORDER)
    p_run = sub.add_parser("run", help=f"Run pipeline stages ({stage_help})")
    p_run.add_argument("--project", required=True)
    p_run.add_argument("--from-stage", default="0")
    p_run.add_argument("--to-stage", default="5")
    p_run.add_argument("--codex-mode", default="", choices=("", "manual", "cli", "desktop"))
    p_run.add_argument("--dry-run", action="store_true")
    p_run.set_defaults(func=cmd_run)

    p_uv = sub.add_parser("inspect-uv", help="Run UV pixel density audit and zoomed crop generator")
    p_uv.add_argument("--texture", required=True)
    p_uv.add_argument("--regions-json", required=True)
    p_uv.add_argument("--out", required=True)
    p_uv.add_argument("--threshold", type=int, default=48)
    p_uv.set_defaults(func=cmd_inspect_uv)

    p_ret = sub.add_parser("retopo", help="Run closed-loop autonomous topology repair and 6-pillar validation")
    p_ret.add_argument("--input", required=True, help="Raw .glb or .blend asset to retopologize")
    p_ret.add_argument("--out", required=True, help="Output closed-loop working directory")
    p_ret.add_argument("--max-iters", type=int, default=5)
    p_triage = sub.add_parser("triage", help="Inspect mesh parts and detect available backends")
    p_triage.add_argument("--input", required=True)
    p_triage.add_argument("--out", required=True)
    p_triage.set_defaults(func=cmd_triage)

    p_pack = sub.add_parser("pack-glb", help="Repair zero tangents in a GLB")
    p_pack.add_argument("--input", required=True)
    p_pack.add_argument("--out", help="Output GLB path. Defaults to the input.")
    p_pack.set_defaults(func=cmd_pack_glb)

    p_ret.add_argument("--shell-contract", help="JSON separation groups and world-space gap probes")
    p_ret.add_argument("--pymeshlab-operation", choices=("qecd-with-texture", "close-holes", "alpha-wrap"),
                       help="Run an isolated PyMeshLab route. Alpha Wrap requires an explicit single-shell envelope.")
    p_ret.add_argument("--knowledge-dir", type=Path, help="Local history directory override")
    p_ret.add_argument("--min-faces", type=int, default=2500)
    p_ret.add_argument("--max-faces", type=int, default=22000)
    p_ret.add_argument("--min-quad-ratio", type=float, default=0.80)
    p_ret.add_argument("--min-valence4-ratio", type=float, default=0.68)
    p_ret.add_argument("--dry-run", action="store_true")
    p_ret.set_defaults(func=cmd_retopo)

    p_uvb = sub.add_parser("uv-bake", help="Autonomous UV & Baking v0.1 (Seam unwrap, Overlap/Stretch QA, Normal/AO/BaseColor/ORM bake)")
    p_uvb.add_argument("--high", help="High-density reference .glb/.blend (required unless repairing an exchange atlas)")
    p_uvb.add_argument("--low", required=True, help="Retopologized low-poly .glb/.blend mesh")
    p_uvb.add_argument("--out", required=True, help="Output UV & Baking working directory")
    p_uvb.add_argument("--max-iters", type=int, default=4)
    p_uvb.add_argument("--texture-size", type=int, default=2048)
    p_uvb.add_argument("--uv-backend", choices=("blender", "xatlas"), default="blender")
    p_uvb.add_argument("--texels-per-unit", type=float, help="Fixed xatlas texels per world unit")
    p_uvb.add_argument("--knowledge-dir", type=Path, help="Local history directory override")
    p_uvb.add_argument("--max-overlap-pct", type=float, default=0.8)
    p_uvb.add_argument("--max-p95-stretch", type=float, default=4.5)
    p_uvb.add_argument("--min-pack-pct", type=float, default=30.0)
    p_uvb.add_argument("--min-bake-cov", type=float, default=0.96)
    p_uvb.add_argument("--max-heuristic-cross-layer-pct", type=float,
                       default=UVBakeCriteria.max_heuristic_cross_layer_pct)
    p_uvb.add_argument("--seed", type=int, default=42)
    p_uvb.add_argument("--repair-uv-exchange", action="store_true",
                       help="Repair the existing textured atlas on --low without re-unwrapping or baking")
    p_uvb.add_argument("--dry-run", action="store_true")
    p_uvb.set_defaults(func=cmd_uv_bake)

    p_exp = sub.add_parser("experiments", help="Show unified 7-metric experiment ledger and regenerate EXPERIMENT_SCORECARD.md")
    p_exp.add_argument("--knowledge-dir", default="")
    p_exp.add_argument("--limit", type=int, default=20)
    p_exp.set_defaults(func=cmd_experiments)

    p_cloth = sub.add_parser("cloth-rig", help="Run closed-loop garment fitting, skeleton weighting, and 4-pose stress test")
    p_cloth.add_argument("--body", required=True, help="Rigged basemesh .glb/.blend")
    p_cloth.add_argument("--garment", required=True, help="Retopologized/baked garment .glb/.blend")
    p_cloth.add_argument("--out", required=True)
    p_cloth.add_argument("--max-iters", type=int, default=4)
    p_cloth.add_argument("--max-rest-clip-pct", type=float, default=1.5)
    p_cloth.add_argument("--max-pose-clip-pct", type=float, default=3.5)
    p_cloth.add_argument("--max-pen-mm", type=float, default=14.0)
    p_cloth.add_argument("--max-collapse-pct", type=float, default=2.0)
    p_cloth.add_argument("--max-stretch-pct", type=float, default=3.5)
    p_cloth.add_argument("--seed", type=int, default=0)
    p_cloth.add_argument("--dry-run", action="store_true")
    p_cloth.set_defaults(func=cmd_cloth_rig)

    p_ca = sub.add_parser("cloth-audit", help="Audit penetration between named garment mesh layers in Blender")
    p_ca.add_argument("--asset", required=True, help="Input layered .blend, .glb, or .gltf scene")
    p_ca.add_argument("--layer-pair", required=True, action="append", help="OUTER_OBJ:INNER_OBJ; repeat for each pair")
    p_ca.add_argument("--poses", help="Comma-separated poses; defaults to rest and four stress poses")
    p_ca.add_argument("--threshold-mm", type=float, default=8.0)
    p_ca.add_argument("--min-depth-mm", type=float, default=0.05)
    p_ca.add_argument("--top-k", type=int, default=18)
    p_ca.add_argument("--out-json", help="Also write the JSON verdict to this file")
    p_ca.set_defaults(func=cmd_cloth_audit)

    p_vc = sub.add_parser("visual-cull", help="Universal visual Face-ID surgical culler & plane bisector (capture|preview|apply|bisect)")
    p_vc.add_argument("--input", required=True)
    p_vc.add_argument("--out", required=True)
    p_vc.add_argument("--mode", choices=("capture", "preview", "apply", "bisect"), required=True)
    p_vc.add_argument("--target-mesh", default="")
    p_vc.add_argument("--views", default="front,front_skirt,bottom_up,back")
    p_vc.add_argument("--res", type=int, default=512)
    p_vc.add_argument("--id-res", type=int, default=256)
    p_vc.add_argument("--pick", action="append", default=[])
    p_vc.add_argument("--exclude", action="append", default=[])
    p_vc.add_argument("--bisect", action="append", default=[])
    p_vc.add_argument("--xray-garment", action="store_true")
    p_vc.add_argument("--auto-interior", action="store_true", help="Preview enclosed components using 200 views.")
    p_vc.add_argument("--xray-depth-m", type=float, default=0.12)
    p_vc.add_argument("--bisect-depth-m", type=float, default=0.22)
    p_vc.add_argument("--grow-angle-deg", type=float, default=38.0)
    p_vc.add_argument("--grow-hops", type=int, default=1)
    p_vc.add_argument("--mask-json", default="")
    p_vc.add_argument("--prune-cut-slivers", type=int, default=4)
    p_vc.add_argument("--orphan-max-pct", type=float, default=3.0)
    p_vc.add_argument("--dry-run", action="store_true")
    p_vc.set_defaults(func=cmd_visual_cull)

    p_sg = sub.add_parser("surgeon", help="Stateful Edit-Mode mesh surgery workbench for Agents")
    p_sg.add_argument("--session", required=True)
    p_sg.add_argument(
        "--action",
        required=True,
        choices=("open", "look", "select-box", "select-linked", "select-backface", "grow", "shrink", "delete", "bisect", "clean", "undo", "export"),
    )
    p_sg.add_argument("--input", default="")
    p_sg.add_argument("--target-mesh", default="")
    p_sg.add_argument("--view", default="front_skirt")
    p_sg.add_argument("--zoom", type=float, default=1.0)
    p_sg.add_argument("--focus-selected", action="store_true")
    p_sg.add_argument("--res", type=int, default=448)
    p_sg.add_argument("--id-res", type=int, default=256)
    p_sg.add_argument("--box", default="")
    p_sg.add_argument("--point", default="")
    p_sg.add_argument("--op", choices=("set", "add", "sub"), default="set")
    p_sg.add_argument("--xray", action="store_true")
    p_sg.add_argument("--depth-m", type=float, default=0.16)
    p_sg.add_argument("--angle-deg", type=float, default=38.0)
    p_sg.add_argument("--steps", type=int, default=1)
    p_sg.add_argument("--orphan-max-pct", type=float, default=3.0)
    p_sg.add_argument("--line", action="append", default=[])
    p_sg.add_argument("--quadify", action="store_true")
    p_sg.add_argument("--out-blend", default="")
    p_sg.add_argument("--out-glb", default="")
    p_sg.add_argument("--dry-run", action="store_true")
    p_sg.set_defaults(func=cmd_surgeon)

    p_dj = sub.add_parser("dojo", help="Procedural Agent Practice Dojo: surgery (leg pouch cull) & retopo_500k (~500k high-poly quad retopo)")
    p_dj.add_argument("--dojo-dir", required=True)
    p_dj.add_argument("--exam", choices=("surgery", "retopo_500k"), default="surgery")
    p_dj.add_argument("--action", choices=("setup", "grade"), required=True)
    p_dj.add_argument("--candidate", default="")
    p_dj.add_argument("--session", default="")
    p_dj.add_argument("--target-tris", type=int, default=500000)
    p_dj.add_argument("--dry-run", action="store_true")
    p_dj.set_defaults(func=cmd_dojo)

    add_uv_hd_retex_parser(sub)

    p_hc = sub.add_parser(
        "hair-craft",
        help="Stylized anime 3D hair craft toolkit: 6-pillar audit, vertical strip UV, scalp cap, matte Toon halo atlas & template kit",
    )
    p_hc.add_argument("--mode", choices=("audit", "polish", "build-template"), required=True)
    p_hc.add_argument("--input", default="", help="Input hair .blend/.glb (required for audit/polish)")
    p_hc.add_argument("--body", default="", help="Optional basemesh .blend/.glb to fit scalp cap / template head")
    p_hc.add_argument("--out", required=True, help="Output workspace directory")
    p_hc.add_argument("--hair-mesh", default="")
    p_hc.add_argument("--strip-uv", action="store_true")
    p_hc.add_argument("--add-scalp-cap", action="store_true")
    p_hc.add_argument("--toon-mat", action="store_true")
    p_hc.add_argument("--root-hex", default="#4A5BD4")
    p_hc.add_argument("--mid-hex", default="#8C6CE8")
    p_hc.add_argument("--tip-hex", default="#F2A4D0")
    p_hc.add_argument("--res", type=int, default=512)
    p_hc.add_argument("--dry-run", action="store_true")
    p_hc.set_defaults(func=cmd_hair_craft)

    p_hr = sub.add_parser(
        "hair-rebuild",
        help="Rebuild separate mesh shells or control-point JSON into quad crescent hair with Smooth Cage normals",
    )
    hair_source = p_hr.add_mutually_exclusive_group(required=True)
    hair_source.add_argument("--json", help="Input strand control-point JSON")
    hair_source.add_argument("--input", help="Input hair-only .blend, .glb or .gltf mesh")
    p_hr.add_argument("--gap-json", default="", help="Additional world-space gap rays for mesh input")
    p_hr.add_argument("--out", required=True, help="Output directory")
    p_hr.add_argument("--meta", default="", help="Optional normalization meta JSON ({center, scale})")
    p_hr.add_argument("--head", default="", help="Optional reference head .glb/.blend")
    p_hr.add_argument("--atlas", default="", help="Optional vertical strip hair texture PNG")
    p_hr.add_argument("--root-hex", default="#4A5BD4")
    p_hr.add_argument("--mid-hex", default="#8C6CE8")
    p_hr.add_argument("--tip-hex", default="#F2A4D0")
    p_hr.add_argument("--samples", type=int, default=22)
    p_hr.add_argument("--res", type=int, default=512)
    p_hr.add_argument("--no-render", action="store_true")
    p_hr.add_argument("--dry-run", action="store_true")
    p_hr.set_defaults(func=cmd_hair_rebuild)
    add_hair_trio_parser(sub)

    p_st = sub.add_parser("studio", help="Launch lightweight local Hello 3DNeko Studio web UI & MCP hub")
    p_st.add_argument("--host", default="127.0.0.1")
    p_st.add_argument("--port", type=int, default=8765)
    p_st.add_argument("--workspace", default="", help="Optional local workspace directory for Studio state & renders")
    p_st.add_argument("--blender", default=DEFAULT_BLENDER_EXE, help="Optional Blender executable path")
    p_st.add_argument("--open", action="store_true", help="Open Studio in default browser on startup")
    p_st.set_defaults(
        func=lambda a: run_studio_server(
            host=a.host,
            port=a.port,
            workspace_dir=Path(a.workspace) if a.workspace else None,
            blender_exe=a.blender,
            open_browser=a.open,
        )
    )

    p_sm = sub.add_parser("studio-mcp", help="Run Stdio MCP server bridge connected to a running Studio instance")
    p_sm.add_argument("--studio-url", default="http://127.0.0.1:8765")
    p_sm.set_defaults(func=lambda a: run_stdio_mcp(studio_url=a.studio_url))

    p_sb = sub.add_parser(
        "pack-spring-bone",
        help="Inject or inspect VRMC_springBone 1.0 physics chains & colliders in a GLB 2.0 asset (pure Python, no Blender required)",
    )
    p_sb.add_argument("--input", required=True, help="Input .glb file")
    p_sb.add_argument("--spec", default="", help="JSON SpringBone spec file (required unless --inspect-only)")
    p_sb.add_argument("--out", default="", help="Optional output .glb path (defaults to in-place update)")
    p_sb.add_argument("--report", default="", help="Optional JSON report output path")
    p_sb.add_argument("--inspect-only", action="store_true", help="Read and inspect existing VRMC_springBone metadata without modifying the GLB")
    p_sb.add_argument("--skip-tangent-repair", action="store_true", help="Skip zero-tangent validation/repair after injection")

    def _cmd_pack_spring_bone(a: argparse.Namespace) -> int:
        if a.inspect_only:
            res = inspect_vrm_spring_bones(a.input)
        else:
            if not a.spec:
                raise SystemExit("--spec is required unless --inspect-only is set")
            res = inject_vrm_spring_bones(
                a.input,
                a.spec,
                out_path=Path(a.out) if a.out else None,
                repair_tangents=not a.skip_tangent_repair,
            )
        if a.report:
            rp = Path(a.report)
            rp.parent.mkdir(parents=True, exist_ok=True)
            rp.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    p_sb.set_defaults(func=_cmd_pack_spring_bone)

    add_face_expressions_parser(sub)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
