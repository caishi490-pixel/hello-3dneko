# SPDX-License-Identifier: Apache-2.0
"""Plan a synthetic nape build and independent Blender readback."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from .config import DEFAULT_BLENDER_EXE, REPO_ROOT, require_blender


def preset_index(raw: str) -> int:
    value = int(raw)
    if not 0 <= value <= 80:
        raise argparse.ArgumentTypeError("preset must be an integer from 0 through 80")
    return value


def add_hair_trio_parser(sub):
    parser = sub.add_parser("hair-trio", help="Create and audit a procedural three-tip nape study")
    parser.add_argument("--out", type=Path, required=True, help="New directory for trio.blend and audit.json")
    parser.add_argument("--preset", type=preset_index, default=78, help="Shape index 0..80 (default: 78)")
    parser.add_argument("--blender", default=DEFAULT_BLENDER_EXE, help="Blender executable")
    parser.add_argument("--dry-run", action="store_true", help="Print both commands without writing files")
    parser.set_defaults(func=run)


def commands(executable: str, directory: Path, preset: int) -> list[list[str]]:
    scripts = REPO_ROOT / "blender_scripts"
    model = str(directory / "trio.blend")
    report = str(directory / "audit.json")
    common = [executable, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1"]
    return [
        common + ["-P", str(scripts / "hair_trio_build.py"), "--", model, str(preset)],
        common + [model, "-P", str(scripts / "hair_trio_audit.py"), "--", report],
    ]


def run(args: argparse.Namespace) -> int:
    directory = args.out.expanduser().absolute()
    if args.dry_run:
        print(json.dumps({"status": "dry_run", "commands": commands(args.blender, directory, args.preset)},
                         ensure_ascii=False, indent=2))
        return 0

    try:
        executable = require_blender(args.blender)
        directory.mkdir(parents=True, exist_ok=False)
        for command in commands(executable, directory, args.preset):
            result = subprocess.run(command, check=False)
            if result.returncode:
                return result.returncode
        model = directory / "trio.blend"
        report = json.loads((directory / "audit.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"hair-trio: {exc}")
        return 1

    if (not isinstance(report, dict) or report.get("passed") is not True
            or report.get("preset") != args.preset or not model.is_file()
            or report.get("sha256") != hashlib.sha256(model.read_bytes()).hexdigest()):
        print("hair-trio: missing, failed or mismatched readback")
        return 1
    print(f"hair-trio PASS: {model} (preset {args.preset})")
    return 0
