# SPDX-License-Identifier: Apache-2.0
"""Local two-stage face authoring coordinator. The Blender boundary is a subprocess."""

import argparse, contextlib, hashlib, json, os, shutil, subprocess, sys, uuid
from pathlib import Path
from ..config import DEFAULT_BLENDER_EXE
import numpy as np
from PIL import Image, ImageDraw
from .landmarks import (
    read,
    write,
    digest,
    canonical_json_sha256,
    external_dependency_digest,
    pixels,
    rgba_digest,
    calibration_id,
    verify_calibration,
    pair_proposal,
    proposal,
    overlay,
    refresh_colors,
    validate,
)
from .paint import draw_atlases
from .pose_settings import POSE_TAGS, separate_wide

PKG_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PKG_ROOT.parents[1]
WORKER_DIR = REPO_ROOT / 'blender_scripts' / 'face_expressions'
WORKER_SCRIPT = WORKER_DIR / 'worker.py'
PATCH_EYES_SCRIPT = WORKER_DIR / 'patch_eyes.py'
DEFAULT_PROFILE = REPO_ROOT / 'templates' / 'face_expressions' / 'profiles' / 'stylized.json'

POSE_PREVIEWS = (
    "neutral",
    "half",
    "closed",
    "wink_L",
    "wink_R",
    "brow_smile",
    "A",
    "O",
    "E",
    "oblique_closed",
)
ATLAS_FILES = ("BlinkL.png", "BlinkR.png", "Mouth.png", "Round.png", "LidL.png", "LidR.png")
OBLIQUE_VIEWS = (
    ("Unlit albedo", "oblique_closed_albedo.png"),
    ("Side-lit clay", "oblique_closed_clay.png"),
    ("Final material", "oblique_closed.png"),
)
REQUIRED_PREPARE_FILES = (
    "calibration.json",
    "neutral_face.png",
    "face_landmarks.json",
    "landmark_overlay.png",
    "view_candidates.jpg",
)
REQUIRED_BUILD_FILES = (
    "expressions.blend",
    *ATLAS_FILES,
    "atlases.json",
    "face_landmarks.json",
    "profile.json",
    "paint_gate.json",
    "rig_qa.json",
    "blink_audit.json",
    "previews/oblique_half.png",
    "previews/oblique_half_clay.png",
    "previews/half_clay.png",
    "previews/closed_clay.png",
    "render_gate.json",
    "review.jpg",
    "oblique_diagnostics.png",
    "blink_motion.png",
    "previews/oblique_closed_albedo.png",
    "previews/oblique_closed_clay.png",
    "visual_review.template.json",
    "previews/source_neutral.png",
    *(f"previews/{pose}.png" for pose in POSE_PREVIEWS),
)
VISUAL_REVIEW_FLAGS = (
    "neutral_identity",
    "no_lash_ghost",
    "contact_and_winks",
    "mouth_and_oblique",
    "eye_effects_follow_lids",
    "skin_boundaries",
)


def signature(v):
    return canonical_json_sha256(v)


def publish_dir(staged, target):
    """Atomically publish a staged directory, replacing an incomplete existing target safely on Windows/POSIX."""
    backup = None
    try:
        if target.exists():
            backup = target.with_name(f".{target.name}.stale-{uuid.uuid4().hex}")
            target.rename(backup)
        staged.rename(target)
    except Exception:
        if backup is not None and backup.exists() and not target.exists():
            backup.rename(target)
        raise
    else:
        if backup is not None and backup.exists():
            shutil.rmtree(backup, ignore_errors=True)


def build_files(folder):
    extras = []
    try:
        mouth = read(folder / "face_landmarks.json")["mouth"]
        if separate_wide(mouth):
            extras.append("Wide.png")
        for name in mouth.get("poses", {}):
            if name in POSE_TAGS:
                extras.append(f"previews/oblique_{name}.png")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass  # The required landmarks file is independently verified against the manifest.
    qa_path = folder / "rig_qa.json"
    if qa_path.is_file():
        try:
            surfaces = read(qa_path)["metrics"].get("lid_surfaces", {})
            extras.extend(f"lid_{i}_{side}.npz" for i in range(len(surfaces)) for side in ("L","R"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass  # The QA document itself is required and checked separately.
    return (*REQUIRED_BUILD_FILES, *extras)


def write_deliverables_manifest(folder, build_id, cal_id):
    files = {}
    missing = []
    for rel in build_files(folder):
        path = folder / rel
        if not path.is_file() or path.stat().st_size <= 0:
            missing.append(rel)
            continue
        files[rel] = {
            "size": int(path.stat().st_size),
            "sha256": digest(path),
        }
    if missing:
        raise ValueError("Cannot record incomplete build deliverables: " + ", ".join(missing))
    manifest = {
        "version": 1,
        "build_id": build_id,
        "calibration_id": cal_id,
        "files": files,
    }
    write(folder / "deliverables.json", manifest)
    return manifest


def verify_prepare_cache(folder, expected_input_sha256, expected_source_path=None):
    if not folder.is_dir():
        return False, ["prepare directory missing"]
    issues = []
    for rel in REQUIRED_PREPARE_FILES:
        path = folder / rel
        if not path.is_file():
            issues.append(f"missing: {rel}")
        elif path.stat().st_size <= 0:
            issues.append(f"empty: {rel}")
    if issues:
        return False, issues
    try:
        cal = read(folder / "calibration.json")
        verify_calibration(
            cal,
            folder / "neutral_face.png",
            expected_input_sha256=expected_input_sha256,
            expected_source_path=expected_source_path,
        )
        doc = read(folder / "face_landmarks.json")
        if not isinstance(doc, dict) or doc.get("calibration_id") != cal.get("id"):
            issues.append("face_landmarks.json calibration_id mismatch")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        issues.append(str(exc))
    return not issues, issues


def verify_build_cache(folder, expected_build_id, expected_calibration_id=None):
    if not folder.is_dir():
        return False, ["build directory missing"]
    issues = []
    required = build_files(folder)
    for rel in required:
        path = folder / rel
        if not path.is_file():
            issues.append(f"missing: {rel}")
        elif path.stat().st_size <= 0:
            issues.append(f"empty: {rel}")

    for gate_name in ("paint_gate.json", "render_gate.json", "blink_audit.json", "rig_qa.json"):
        gate_path = folder / gate_name
        if gate_path.is_file():
            try:
                gate_doc = read(gate_path)
                if (not isinstance(gate_doc, dict) or gate_doc.get("errors") != []
                        or (gate_name in ("rig_qa.json", "blink_audit.json") and gate_doc.get("status") != "PASS")):
                    issues.append(f"failed gate: {gate_name}")
            except (OSError, ValueError, json.JSONDecodeError):
                issues.append(f"corrupt JSON: {gate_name}")

    manifest_path = folder / "deliverables.json"
    if not manifest_path.is_file():
        issues.append("missing: deliverables.json")
    else:
        try:
            manifest = read(manifest_path)
            if not isinstance(manifest, dict) or manifest.get("version") != 1:
                issues.append("invalid deliverables.json schema")
            elif manifest.get("build_id") != expected_build_id:
                issues.append("deliverables.json build_id mismatch")
            elif (
                expected_calibration_id is not None
                and manifest.get("calibration_id") != expected_calibration_id
            ):
                issues.append("deliverables.json calibration_id mismatch")
            else:
                recorded = manifest.get("files")
                if not isinstance(recorded, dict):
                    issues.append("deliverables.json missing files map")
                else:
                    for rel in required:
                        entry = recorded.get(rel)
                        if not isinstance(entry, dict):
                            issues.append(f"unlisted in deliverables.json: {rel}")
                            continue
                        path = folder / rel
                        if not path.is_file():
                            continue
                        actual_size = int(path.stat().st_size)
                        if actual_size != entry.get("size"):
                            issues.append(f"size mismatch: {rel}")
                        elif digest(path) != entry.get("sha256"):
                            issues.append(f"sha256 mismatch: {rel}")
        except (OSError, ValueError, json.JSONDecodeError):
            issues.append("corrupt JSON: deliverables.json")

    return not issues, issues


def validate_visual_review(review, expected_build_id):
    if not isinstance(review, dict):
        return False, "visual review must be a JSON object"
    if review.get("build_id") != expected_build_id:
        return False, "visual review build_id mismatch"
    for flag in VISUAL_REVIEW_FLAGS:
        if review.get(flag) is not True:
            return False, f"visual review check not passed: {flag}"
    notes = review.get("notes")
    if not isinstance(notes, str) or not notes.strip():
        return False, "visual review notes cannot be empty"
    return True, ""


def atomic(file, obj):
    temp = file.with_name("." + file.name + "." + uuid.uuid4().hex)
    try:
        write(temp, obj)
        os.replace(temp, file)
    finally:
        temp.unlink(missing_ok=True)


@contextlib.contextmanager
def lock(project):
    project.mkdir(parents=True, exist_ok=True)
    with (project / ".lock").open("a+b") as f:
        if f.tell() == 0:
            f.write(b" ")
            f.flush()
        f.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def state(project, stage, status, **values):
    f = project / "manifest.json"
    m = read(f) if f.exists() else {}
    m.update(stage=stage, status=status, **values)
    atomic(f, m)
    with (project / "knowledge.jsonl").open("a", encoding="utf8") as s:
        s.write(
            json.dumps({"stage": stage, "status": status, **values}, ensure_ascii=False)
            + "\n"
        )


def blender(exe, mode, source, job, folder):
    req = folder / "worker_request.json"
    write(req, job)
    try:
        with (folder / (mode + ".log")).open("wb") as log:
            r = subprocess.run(
                [
                    exe,
                    "--background",
                    "--factory-startup",
                    "--threads",
                    str(job["profile"].get("threads", 8)),
                    "--python-exit-code",
                    "3",
                    "--python",
                    str(WORKER_SCRIPT),
                    "--",
                    mode,
                    str(source),
                    str(req),
                    str(folder),
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        if r.returncode:
            raise ValueError(
                mode
                + " failed: "
                + (folder / (mode + ".log")).read_text(
                    encoding="utf8", errors="replace"
                )[-1600:]
            )
    finally:
        req.unlink(missing_ok=True)


def board(folder, items, out, columns, tile=256, guides=None):
    rows = (len(items) + columns - 1) // columns
    board = Image.new("RGB", (tile * columns, (tile + 24) * rows), "#888888")
    d = ImageDraw.Draw(board)
    for i, (label, name) in enumerate(items):
        pic = (
            Image.open(folder / name)
            .convert("RGBA")
            .resize((tile, tile), Image.Resampling.LANCZOS)
        )
        x = i % columns * tile
        y = i // columns * (tile + 24)
        for line in (guides or {}).get(label, []):
            ImageDraw.Draw(pic).line([tuple(np.asarray(pt)*tile) for pt in line], fill="#49ffcf", width=1)
        board.paste(pic, (x, y), pic)
        d.text((x + 5, y + tile + 4), label, fill="white")
    board.save(out)


def audit_pixels(w, doc, p):
    qa = read(w / "rig_qa.json")
    issues = list(qa["errors"])
    results = {}
    c = np.asarray(qa["preview_chart_center"])
    span = qa["preview_chart_span"]

    def region(points, n):
        a = (np.asarray(points) - c) / span + 0.5
        lo, hi = (
            (np.clip(a.min(0), 0, 1) * n).astype(int),
            (np.clip(a.max(0), 0, 1) * n).astype(int),
        )
        if np.any(hi <= lo):
            raise ValueError("empty preview measurement region")
        return np.s_[lo[1] : hi[1], lo[0] : hi[0]]

    neutral = pixels(w / "previews/neutral.png")[:, :, :3].astype("f") / 255
    baseline = pixels(w / "previews/source_neutral.png")[:, :, :3].astype("f") / 255
    results["neutral_vs_input_mae"] = float(abs(neutral - baseline).mean())
    if results["neutral_vs_input_mae"] > p["gates"]["max_neutral_render_mae"]:
        issues.append("neutral appearance changed")
    guides = {name: [((np.asarray(pose[key])-c)/span+.5).tolist() for key in ("upper", "lower")]
              for name, pose in doc["mouth"].get("poses", {}).items()}
    for name in ("half", "closed", "wink_L", "wink_R", "A", "O", "E", "brow_smile"):
        actual = pixels(w / f"previews/{name}.png")[:, :, :3].astype("f") / 255
        for side, curves in [*doc["eyes"].items(), ("mouth", doc["mouth"])]:
            outline = curves["upper"] + curves["lower"]
            if side == "mouth" and name in guides:
                pose = curves["poses"][name]
                outline = outline + pose["upper"] + pose["lower"]
            roi = region(outline, len(actual))
            results[name + "_" + side] = round(
                float(abs(actual - neutral)[roi].mean()), 6
            )
    for label, k in [
        ("wink_L", "L"),
        ("wink_R", "R"),
        ("closed", "L"),
        ("closed", "R"),
        ("half", "L"),
        ("half", "R"),
        ("A", "mouth"),
        ("O", "mouth"),
        ("E", "mouth"),
    ]:
        if results[label + "_" + k] < p["gates"]["min_pose_image_delta"]:
            issues.append(label + " inactive " + k)
    for side, other in [("L", "R"), ("R", "L")]:
        if (
            results["wink_" + side + "_" + other]
            > results["wink_" + side + "_" + side]
            * p["gates"].get("max_wink_crosstalk", 0.28)
            + 0.003
        ):
            issues.append("wink crosstalk " + side)
    return dict(metrics=results, geometry=qa["metrics"], errors=issues, mouth_target_guides=guides,
                oblique_diagnostics={"camera": qa["oblique_camera"],
                                     "views": ["previews/" + file for _, file in OBLIQUE_VIEWS]})


def execute(a, project, src, p):
    project.mkdir(parents=True, exist_ok=True)
    code = signature(
        [
            digest(f)
            for f in sorted(
                [*PKG_ROOT.glob("*.py"), *WORKER_DIR.glob("*.py")]
            )
        ]
    )
    source_id = digest(src)
    exe = (
        a.blender
        or os.environ.get("HELLO_3DNEKO_BLENDER_EXE")
        or os.environ.get("BLENDER_BIN")
        or shutil.which("blender")
        or (DEFAULT_BLENDER_EXE if Path(DEFAULT_BLENDER_EXE).is_file() else shutil.which(DEFAULT_BLENDER_EXE))
    )
    if not exe:
        raise ValueError("Set HELLO_3DNEKO_BLENDER_EXE / BLENDER_BIN or pass --blender")
    if a.mode == "prepare":
        opts = {
            "head": a.head,
            "include": a.include,
            "front": a.front,
            "up": a.up,
            "frame": a.frame,
            "only_head": a.only_head,
            "color_nodes": dict(v.split("=", 1) for v in a.color_node),
        }
        if a.frame and a.frame[2] <= 0:
            raise ValueError("frame scale must be positive")
        sig = signature([code, source_id, p["capture"], p["detect"], opts, a.view])
        target = project / ("prepare_" + sig[:12])
        cache_ok, cache_issues = verify_prepare_cache(target, source_id, expected_source_path=src)
        if not cache_ok:
            if target.exists():
                print(
                    f"Prepare cache incomplete for {target.name} ({'; '.join(cache_issues)}); rebuilding...",
                    file=sys.stderr,
                )
            tmp = project / (".prepare-" + uuid.uuid4().hex)
            tmp.mkdir()
            try:
                blender(exe, "prepare", src, {"options": opts, "profile": p}, tmp)
                data = read(tmp / "capture.json")
                views = data.pop("views")
                scores = [pair_proposal(pixels(tmp / v["image"]), p)[0] for v in views]
                i = a.view if a.view is not None else int(np.argmax(scores))
                if not 0 <= i < len(views):
                    raise ValueError("view index outside captured views")
                chosen = views[i]
                im = pixels(tmp / chosen["image"])
                shutil.copyfile(tmp / chosen["image"], tmp / "neutral_face.png")
                ext_deps = data.get("external_dependencies") or []
                cal = dict(
                    **chosen,
                    **data,
                    version=1,
                    input_sha256=source_id,
                    resolution=len(im),
                    neutral_size=[int(im.shape[1]), int(im.shape[0])],
                    selected_view=i,
                    view_scores=scores,
                    neutral_sha256=digest(tmp / "neutral_face.png"),
                    neutral_rgba_sha256=rgba_digest(im),
                )
                if ext_deps:
                    cal["external_dependency_sha256"] = external_dependency_digest(ext_deps)
                ranked = sorted(scores, reverse=True)
                cal["orientation_review_needed"] = bool(
                    ranked[0] < p["detect"]["min_pair_score"]
                    or (
                        len(ranked) > 1
                        and ranked[0] - ranked[1] < p["detect"]["min_front_margin"]
                    )
                )
                cal["id"] = calibration_id(cal)
                write(tmp / "calibration.json", cal)
                doc = proposal(im, cal, p)
                write(tmp / "face_landmarks.json", doc)
                overlay(im, doc, tmp / "landmark_overlay.png")
                board(
                    tmp,
                    [
                        (f"{j} | score {s:.3f}", v["image"])
                        for j, (s, v) in enumerate(zip(scores, views))
                    ],
                    tmp / "view_candidates.jpg",
                    min(4, len(views)),
                )
                publish_dir(tmp, target)
            except Exception:
                print("Diagnostic files:", tmp)
                raise
        state(
            project,
            "prepare",
            "NEEDS_LANDMARK_REVIEW",
            prepared=target.name,
            input_sha256=source_id,
            build=None,
        )
        print(target / "face_landmarks.json")
        return
    m = read(project / "manifest.json")
    prepared = project / m["prepared"]
    cal = read(prepared / "calibration.json")
    im = verify_calibration(
        cal,
        prepared / "neutral_face.png",
        expected_input_sha256=source_id,
        expected_source_path=src,
    )
    doc = read(a.landmarks or prepared / "face_landmarks.json")
    colour_errors = []
    try:
        refresh_colors(doc, im)
    except ValueError as exc:
        colour_errors.append(str(exc))
    metrics, errors = validate(doc, cal, p, im, legacy_eyes=a.legacy_eyes)
    errors.extend(colour_errors)
    alpha = im[:, :, 3] > 127
    rgb = im[:, :, :3].astype(int)
    metrics["opaque_fraction"] = float(alpha.mean())
    metrics["missing_texture_fraction"] = float(
        (
            (rgb[:, :, 0] > 235) & (rgb[:, :, 2] > 235) & (rgb[:, :, 1] < 22) & alpha
        ).sum()
        / max(1, alpha.sum())
    )
    if (
        metrics["opaque_fraction"] < p["gates"]["min_opaque_fraction"]
        or metrics["missing_texture_fraction"]
        > p["gates"]["max_missing_texture_fraction"]
    ):
        errors.append("capture too empty or missing textures")
    style = p["style"]
    g = p["gates"]
    for k, gate in [
        ("upper_share", "upper_share_range"),
        ("contact_down", "closed_contact_range"),
    ]:
        if not g[gate][0] <= style[k] <= g[gate][1]:
            errors.append(k + " outside configured gate")
    if not 0 < style["closed_length"] <= 1 or style["ink_halfwidth_eye_fraction"] <= 0:
        errors.append("invalid closed lash profile")
    atomic(project / "landmark_gate.json", dict(metrics=metrics, errors=errors))
    overlay(im, doc, project / "review_overlay.png")
    if errors:
        state(project, "prepare", "NEEDS_LANDMARK_REVIEW", errors=errors)
        raise ValueError(errors)
    sig = signature([cal["id"], doc, p, code])
    target = project / ("build_" + sig[:12])
    cache_ok, cache_issues = verify_build_cache(target, sig, cal["id"])
    if not cache_ok:
        if target.exists():
            print(
                f"Build cache incomplete for {target.name} ({'; '.join(cache_issues)}); rebuilding...",
                file=sys.stderr,
            )
        tmp = project / (".build-" + uuid.uuid4().hex)
        tmp.mkdir()
        try:
            write(tmp / "face_landmarks.json", doc)
            write(tmp / "profile.json", p)
            ink, errors = draw_atlases(im, doc, p, tmp)
            write(tmp / "paint_gate.json", dict(metrics=ink, errors=errors))
            if errors:
                raise ValueError(errors)
            job = dict(profile=p, landmarks=doc, calibration=cal, host_python=sys.executable)
            blender(exe, "baseline", src, job, tmp)
            blender(exe, "install", src, job, tmp)
            blender(exe, "verify", tmp / "expressions.blend", job, tmp)
            result = audit_pixels(tmp, doc, p)
            write(tmp / "render_gate.json", result)
            board(tmp / "previews", OBLIQUE_VIEWS, tmp / "oblique_diagnostics.png", 3,
                  tile=result["oblique_diagnostics"]["camera"]["resolution"])
            board(
                tmp / "previews",
                [(s, s + ".png") for s in POSE_PREVIEWS]
                + [(f"oblique_{s}", f"oblique_{s}.png") for s in doc["mouth"].get("poses", {})],
                tmp / "review.jpg",
                5, guides=result.get("mouth_target_guides"),
            )
            if result["errors"]:
                raise ValueError(result["errors"])
            write(
                tmp / "visual_review.template.json",
                {
                    "build_id": sig,
                    "neutral_identity": False,
                    "no_lash_ghost": False,
                    "contact_and_winks": False,
                    "mouth_and_oblique": False,
                    "eye_effects_follow_lids": False,
                    "skin_boundaries": False,
                    "notes": "",
                },
            )
            write_deliverables_manifest(tmp, sig, cal["id"])
            publish_dir(tmp, target)
        except Exception:
            print("Diagnostic files:", tmp)
            raise
    post_ok, post_issues = verify_build_cache(target, sig, cal["id"])
    if not post_ok:
        raise ValueError("Build deliverables incomplete: " + "; ".join(post_issues))
    status = "NEEDS_RENDER_REVIEW"
    review_warning = None
    existing_review_path = target / "visual_review.json"
    if a.visual_review:
        review = read(a.visual_review)
        rev_ok, rev_reason = validate_visual_review(review, sig)
        if not rev_ok:
            raise ValueError("Visual review incomplete or stale: " + rev_reason)
        atomic(existing_review_path, review)
        status = "PASS"
    elif existing_review_path.exists():
        try:
            existing_review = read(existing_review_path)
            rev_ok, rev_reason = validate_visual_review(existing_review, sig)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            rev_ok, rev_reason = False, f"corrupt visual_review.json: {exc}"
        if rev_ok:
            status = "PASS"
        else:
            review_warning = rev_reason
            print(
                f"Ignoring invalid cached visual_review.json ({rev_reason}); keeping {status}.",
                file=sys.stderr,
            )
    state(
        project,
        "build",
        status,
        prepared=prepared.name,
        build=target.name,
        build_id=sig,
        errors=[],
        visual_review_warning=review_warning,
    )
    print(target / "expressions.blend", status)


def run_patch_eyes(a):
    exe = (
        a.blender
        or os.environ.get("HELLO_3DNEKO_BLENDER_EXE")
        or os.environ.get("BLENDER_BIN")
        or shutil.which("blender")
        or (DEFAULT_BLENDER_EXE if Path(DEFAULT_BLENDER_EXE).is_file() else shutil.which(DEFAULT_BLENDER_EXE))
    )
    if not exe:
        raise ValueError("Set HELLO_3DNEKO_BLENDER_EXE / BLENDER_BIN or pass --blender")
    cmd = [
        exe, "--background", str(a.input.resolve(strict=True)),
        "--python-exit-code", "3", "--python", str(PATCH_EYES_SCRIPT), "--",
        "--previous", str(a.previous.resolve(strict=True)),
        "--proof", str(a.proof.resolve(strict=True)),
        "--out", str(a.out.resolve()),
    ]
    for side in a.side:
        cmd.extend(["--side", side])
    r = subprocess.run(cmd)
    if r.returncode:
        raise SystemExit(r.returncode)
    return 0


def run_from_namespace(a):
    project = a.work.resolve()
    with lock(project):
        try:
            execute(a, project, a.input.resolve(strict=True), read(a.profile))
        except Exception as e:
            print("Gate or worker:", str(e), file=sys.stderr)
            with (project / "knowledge.jsonl").open("a", encoding="utf8") as f:
                f.write(
                    json.dumps(
                        {"stage": a.mode, "status": "BLOCKED", "reason": str(e)},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            raise SystemExit(2)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("prepare", "build"):
        s = sub.add_parser(mode)
        s.add_argument("--input", type=Path, required=True)
        s.add_argument("--work", type=Path, required=True)
        s.add_argument("--blender")
        s.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
        if mode == "prepare":
            s.add_argument("--head")
            s.add_argument("--include", action="append", default=[])
            s.add_argument("--only-head", action="store_true")
            s.add_argument("--up", nargs=3, type=float)
            s.add_argument("--front", nargs=3, type=float)
            s.add_argument("--frame", nargs=3, type=float, metavar=("CX", "CY", "SPAN"))
            s.add_argument("--view", type=int)
            s.add_argument(
                "--color-node", action="append", default=[], metavar="MATERIAL=NODE"
            )
        else:
            s.add_argument("--legacy-eyes", action="store_true", help="Rebuild archived landmarks without individual ink")
            s.add_argument("--landmarks", type=Path)
            s.add_argument("--visual-review", type=Path)
    a = parser.parse_args(argv)
    return run_from_namespace(a)


if __name__ == "__main__":
    main()
