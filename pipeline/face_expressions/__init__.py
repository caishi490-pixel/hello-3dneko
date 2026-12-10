# SPDX-License-Identifier: Apache-2.0
"""Data-driven facial expression authoring and QA subsystem for Hello 3DNeko.

Keep package import lightweight (pure stdlib) so ``run_pipeline.py`` remains usable
without optional ``[face]`` dependencies until a ``face-expressions`` subcommand runs.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from ..config import REPO_ROOT

DEFAULT_PROFILE = REPO_ROOT / "templates" / "face_expressions" / "profiles" / "stylized.json"


def _cmd_prepare_or_build(args: argparse.Namespace) -> int:
    from .cli import run_from_namespace

    return run_from_namespace(args)


def _cmd_study(args: argparse.Namespace) -> int:
    from .eye_study import run_study

    return run_study(args)


def _cmd_patch_eyes(args: argparse.Namespace) -> int:
    from .cli import run_patch_eyes

    return run_patch_eyes(args)


def add_parser(subparsers: argparse._SubParsersAction) -> argparse.ArgumentParser:
    """Register ``python run_pipeline.py face-expressions {prepare,study,build,patch-eyes}``."""
    p_face = subparsers.add_parser(
        "face-expressions",
        help="Author, proof, install, and verify data-driven facial expressions (BlinkL/R, Brow, Smile/Frown, A/O/E)",
    )
    face_sub = p_face.add_subparsers(dest="face_action", required=True)

    for mode in ("prepare", "build"):
        s = face_sub.add_parser(
            mode,
            help=(
                "Capture multi-azimuth unlit views, register camera, and propose initial landmarks"
                if mode == "prepare"
                else "Paint 8x8 expression atlases, solve thin-plate + C2 prior eyelids, install blendshapes, and run QA"
            ),
        )
        s.add_argument("--input", type=Path, required=True, help="Input .blend or .glb head/character asset")
        s.add_argument("--work", type=Path, required=True, help="Workspace directory for manifests, caches, and builds")
        s.add_argument("--blender", default=None, help="Optional Blender executable path")
        s.add_argument("--profile", type=Path, default=DEFAULT_PROFILE, help="Profile JSON path")
        if mode == "prepare":
            s.add_argument("--head", help="Explicit head mesh object name")
            s.add_argument("--include", action="append", default=[], help="Extra participating mesh object name (repeatable)")
            s.add_argument("--only-head", action="store_true", help="Exclude auto-detected detail meshes")
            s.add_argument("--up", nargs=3, type=float, help="Override world up axis vector")
            s.add_argument("--front", nargs=3, type=float, help="Override front viewing vector")
            s.add_argument("--frame", nargs=3, type=float, metavar=("CX", "CY", "SPAN"), help="Normalized crop frame")
            s.add_argument("--view", type=int, help="Force candidate view index")
            s.add_argument("--color-node", action="append", default=[], metavar="MATERIAL=NODE", help="Override unlit albedo node")
        else:
            s.add_argument("--legacy-eyes", action="store_true", help="Rebuild archived landmarks without individual closed_ink")
            s.add_argument("--landmarks", type=Path, help="Reviewed face_landmarks.json path")
            s.add_argument("--visual-review", type=Path, help="Completed visual_review.json path to mark PASS")
        s.set_defaults(mode=mode, func=_cmd_prepare_or_build)

    p_study = face_sub.add_parser(
        "study",
        help="Generate per-eye reference sheets or 2D atlas proofs without launching Blender",
    )
    p_study.add_argument("mode", choices=("sheet", "proof"), help="sheet = export close-up crops; proof = render 2D blink proof")
    p_study.add_argument("--prepared", type=Path, required=True, help="Prepared calibration directory (prepare_*)")
    p_study.add_argument("--landmarks", type=Path, help="Edited face_landmarks.json path")
    p_study.add_argument("--profile", type=Path, default=DEFAULT_PROFILE, help="Profile JSON path")
    p_study.add_argument("--out", type=Path, required=True, help="New output directory for this drawing revision")
    p_study.add_argument("--compare", type=Path, help="Previous proof/build directory for pixel diff comparison")
    p_study.set_defaults(func=_cmd_study)

    p_patch = face_sub.add_parser(
        "patch-eyes",
        help="Incrementally replace packed eye artwork in an existing FaceFX .blend without full rebuild",
    )
    p_patch.add_argument("--input", type=Path, required=True, help="Existing FaceFX .blend file")
    p_patch.add_argument("--previous", type=Path, required=True, help="Directory holding currently installed eye tiles")
    p_patch.add_argument("--proof", type=Path, required=True, help="Approved new proof directory")
    p_patch.add_argument("--side", action="append", choices=("L", "R"), required=True, help="Eye side(s) to replace")
    p_patch.add_argument("--out", type=Path, required=True, help="New output .blend path")
    p_patch.add_argument("--blender", default=None, help="Optional Blender executable path")
    p_patch.set_defaults(func=_cmd_patch_eyes)

    return p_face
