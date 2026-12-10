# SPDX-License-Identifier: Apache-2.0
"""Image-space observations, draft proposals and measurable landmark checks."""

from pathlib import Path
from .eye_observation import observation_range, deprecated_eye_fields
from .pose_settings import check_protected, resolve_rig, check_eye_geometry, check_mouth
from .material_contract import validate_materials
from .skin_repair import chart_mask, check_region
from .eye_ink import blank_ink, check_ink
import hashlib, json
import cv2, numpy as np
from PIL import Image, ImageDraw


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def write(p, obj):
    Path(p).write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
    )


def digest(p):
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json_sha256(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    ).hexdigest()


def pixels(p):
    return np.array(Image.open(p).convert("RGBA"))


def rgba_digest(im):
    arr = np.ascontiguousarray(im, dtype=np.uint8)
    if arr.ndim != 3 or arr.shape[2] != 4:
        raise ValueError("Expected HxWx4 uint8 RGBA image")
    h = hashlib.sha256()
    h.update(f"RGBA:{arr.shape[0]}x{arr.shape[1]}:".encode("ascii"))
    h.update(arr.tobytes())
    return h.hexdigest()


CALIBRATION_IDENTITY_FIELDS = (
    "version",
    "input_sha256",
    "external_dependency_sha256",
    "head",
    "objects",
    "topology",
    "originals",
    "material_sources",
    "material_sockets",
    "color_nodes",
    "color_management",
    "resolution",
    "neutral_size",
    "world_to_chart",
    "chart_to_world",
    "span",
    "front",
    "up",
    "center",
    "neutral_rgba_sha256",
)


def external_dependency_digest(deps):
    """Order-independent content digest of external asset dependencies (excludes OS paths)."""
    if not deps:
        return None
    items = sorted(
        [
            str(dep.get("kind", "")),
            str(dep.get("name", "")),
            dep.get("sha256"),
            bool(dep.get("missing", False)),
        ]
        for dep in deps
    )
    return canonical_json_sha256(items)


def verify_external_dependencies(cal, expected_source_path=None):
    """Ensure all unpacked external images and linked libraries recorded at prepare time remain unchanged."""
    deps = cal.get("external_dependencies")
    if deps is None:
        return
    if not isinstance(deps, list):
        raise ValueError("Invalid external_dependencies in calibration; prepare again")
    if deps:
        expected_digest = external_dependency_digest(deps)
        if cal.get("external_dependency_sha256") != expected_digest:
            raise ValueError("External dependency digest mismatch in calibration; prepare again")
    elif cal.get("external_dependency_sha256") is not None:
        raise ValueError("Unexpected external_dependency_sha256 for empty dependencies; prepare again")
    for dep in deps:
        if not isinstance(dep, dict):
            raise ValueError("Invalid external dependency entry in calibration; prepare again")
        raw = dep.get("raw_filepath", "")
        if (
            expected_source_path is not None
            and isinstance(raw, str)
            and raw.startswith("//")
            and not dep.get("library")
        ):
            candidate = (Path(expected_source_path).resolve().parent / raw[2:]).resolve()
        else:
            path_val = dep.get("path")
            if not isinstance(path_val, str) or not path_val:
                raise ValueError("External dependency path missing in calibration; prepare again")
            candidate = Path(path_val)
        label = dep.get("name") or candidate.name
        if dep.get("missing"):
            if candidate.is_file():
                raise ValueError(
                    f"Previously missing external dependency now exists ({label}); prepare again"
                )
            continue
        if not candidate.is_file():
            raise ValueError(f"External dependency missing since prepare ({label}); prepare again")
        if digest(candidate) != dep.get("sha256"):
            raise ValueError(f"External dependency changed since prepare ({label}); prepare again")


def calibration_id(cal):
    """Stable registration ID based on normalized RGBA pixels, geometry, color settings, and projection.

    Raw PNG file bytes (``neutral_sha256``) are intentionally excluded so Blender PNG timestamps
    or render-time metadata chunks do not invalidate reusable drawings across identical captures.
    """
    payload = {k: cal[k] for k in CALIBRATION_IDENTITY_FIELDS if k in cal}
    return canonical_json_sha256(payload)


def verify_calibration(cal, neutral_path, expected_input_sha256=None, expected_source_path=None):
    """Verify calibration JSON, external dependencies, raw PNG digest, and pixel-level calibration ID."""
    neutral = Path(neutral_path)
    if not isinstance(cal, dict):
        raise ValueError("Invalid calibration payload; prepare again")
    if expected_input_sha256 is not None and cal.get("input_sha256") != expected_input_sha256:
        raise ValueError("Input asset digest mismatch against calibration; prepare again")
    verify_external_dependencies(cal, expected_source_path=expected_source_path)
    if not neutral.is_file():
        raise ValueError(f"Missing calibrated portrait: {neutral}; prepare again")
    if cal.get("neutral_sha256") != digest(neutral):
        raise ValueError("Portrait file SHA-256 mismatch (file altered or corrupted); prepare again")
    im = pixels(neutral)
    if "neutral_rgba_sha256" in cal:
        expected_size = [int(im.shape[1]), int(im.shape[0])]
        if cal.get("neutral_size") is not None and cal.get("neutral_size") != expected_size:
            raise ValueError("Portrait dimensions mismatch against calibration; prepare again")
        if cal.get("resolution") != int(im.shape[0]):
            raise ValueError("Portrait resolution mismatch against calibration; prepare again")
        if cal["neutral_rgba_sha256"] != rgba_digest(im):
            raise ValueError("Portrait RGBA pixel digest mismatch; prepare again")
        if calibration_id(cal) != cal.get("id"):
            raise ValueError("Calibration ID mismatch; prepare again")
    else:
        # Backward compatibility for archived v1 calibrations that hashed the full dict.
        if canonical_json_sha256({k: v for k, v in cal.items() if k != "id"}) != cal.get("id"):
            raise ValueError("Legacy calibration ID mismatch; prepare again")
    return im


def sample(img, uv, r=2, excluded=None):
    h, w = img.shape[:2]
    x, y = np.rint(np.array(uv) * [w, h]).astype(int)
    roi = np.s_[max(0,y-r):min(h,y+r+1), max(0,x-r):min(w,x+r+1)]
    patch = img[roi][:,:,:3]
    if excluded is not None:
        patch = patch[~excluded[roi]]
    if not patch.size:
        return None
    return np.median(patch.reshape(-1,3), axis=0).astype(int).tolist()


def pair_proposal(im, p):
    # Score bilateral local ink/color islands. The result is a draft until anatomical review.
    small = cv2.resize(im, (256, 256), interpolation=cv2.INTER_AREA)
    rgb = small[:, :, :3].astype("f") / 255
    light = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype="f")
    local = cv2.GaussianBlur(light, (0, 0), 6)
    red = rgb[:, :, 0] - np.maximum(rgb[:, :, 1], rgb[:, :, 2])
    features = np.maximum(local - light, 0) + np.maximum(red, 0) * 0.65
    x0, y0, x1, y1 = (np.array(p["detect"]["eye_search"]) * 256).astype(int)
    yy, xx = np.mgrid[:256, :256]
    valid = (small[:, :, 3] > 180) & (yy >= y0) & (yy <= y1) & (xx >= x0) & (xx <= x1)
    # Search the midline symmetrically at a range of separation scales and heights.
    best = (-1, None)
    blur = cv2.GaussianBlur(features, (0, 0), 2)
    for gap in range(8, min(90, (x1 - x0) // 2), 2):
        a, b = 128 - gap, 128 + gap
        va = blur[y0:y1, a]
        vb = blur[y0:y1, b]
        skin = (
            light[np.minimum(np.arange(y0, y1) + max(4, gap // 3), 255), a]
            + light[np.minimum(np.arange(y0, y1) + max(4, gap // 3), 255), b]
        ) / 2
        score = (
            np.minimum(va, vb)
            * np.sqrt(np.maximum(skin, 0))
            * (valid[y0:y1, a] & valid[y0:y1, b])
        )
        j = int(np.argmax(score))
        if score[j] > best[0]:
            best = (float(score[j]), (a, b, j + y0, gap))
    a, b, y, gap = best[1]
    separation = 2 * gap / 256
    return best[0], a / 256, b / 256, y / 256, separation


def arch(x, y, width, height):
    offset = np.linspace(-0.5, 0.5, 7)
    wave = np.sin(np.linspace(0, np.pi, 7))
    xs = x + offset * width
    return {
        "upper": np.column_stack([xs, y - height * 0.5 * wave]).tolist(),
        "lower": np.column_stack([xs, y + height * 0.5 * wave]).tolist(),
    }


def proposal(im, cal, p):
    score, r, l, y, sep = pair_proposal(im, p)
    width = sep * 0.59
    height = width * 0.32
    eyes = {}
    samples = {}
    for side, x in [("R", r), ("L", l)]:
        eye = arch(x, y, width, height)
        eye["brow"] = [
            [x - width * 0.42, y - height],
            [x, y - height * 1.35],
            [x + width * 0.42, y - height * 0.95],
        ]
        eye["closed_ink"] = blank_ink(p["style"])
        eyes[side] = eye
        samples["skin_" + side] = [[x, y + height * 0.94]]
        samples["lash_" + side] = [[x, y - height * 0.46]]
    mouth = arch((l + r) / 2, y + sep * 0.73, sep * 0.58, height * 0.32)
    mouth["seam"] = ((np.array(mouth["upper"]) + mouth["lower"]) / 2).tolist()
    samples["lip"] = [mouth["seam"][3]]
    samples["skin_mouth"] = [[0.5, mouth["seam"][3][1] + height * 0.5]]
    for part in [*eyes.values(), mouth]:
        part.update(skin_regions=[], cleanup_polygon=[], cleanup_feather=None)
    return {
        "materials": {},
        "version": 1,
        "calibration_id": cal["id"],
        "projection": {
            k: cal[k] for k in ("world_to_chart", "chart_to_world", "resolution")
        },
        "coordinates": "normalized_top_left_anatomical_L_is_screen_right",
        "eyes": eyes,
        "mouth": mouth,
        "anchors": {
            "nose_tip": [0.5, y + sep * 0.45],
            "chin": [0.5, min(0.99, y + sep * 1.18)],
        },
        "protected": [],
        "samples": samples,
        "colors": {k: sample(im, v[0]) for k, v in samples.items()},
        "review": {
            "accepted": False,
            "front_confirmed": False,
            "method": "automatic draft",
            "notes": "",
        },
        "proposal_score": score,
    }


def refresh_colors(doc, img):
    mask = chart_mask([p["polygon"] for p in doc["protected"]], img.shape[:2], np.zeros(2), len(img)).astype(bool)
    for name, pts in doc["samples"].items():
        excluded = mask if name.startswith("skin_") else None
        swatches = [rgb for pt in pts if (rgb := sample(img, pt, excluded=excluded)) is not None]
        if not swatches:
            raise ValueError("No usable colour samples outside protection for " + name)
        doc["colors"][name] = np.median(swatches,axis=0).astype(int).tolist()


def draw_eye_survey(draw, eye, size):
    """Show character-specific geometry and observation columns on the calibrated portrait."""
    try:
        check_eye_geometry(eye)
        bounds, source = observation_range(eye)
    except (ValueError, TypeError):
        return  # The landmark gate reports the invalid field; retain the neutral guide.
    geom = eye.get("geometry", {})
    groups = [(geom.get("depth_regions", []), "#88c6ff"),
              ([geom["deform_polygon"]] if "deform_polygon" in geom else [], "#ffce72"),
              (geom.get("fixed_regions", []), "#ff6b95")]
    for rings, color in groups:
        for ring in rings:
            points = [tuple(point) for point in np.rint(np.asarray(ring)*size).astype(int)]
            draw.line(points + [points[0]], fill=color, width=2)
    if source == "manual_x_range":
        upper, lower = np.asarray(eye["upper"]), np.asarray(eye["lower"])
        for t in bounds:
            x = upper[0,0] + t*(upper[-1,0]-upper[0,0])
            draw.line([(round(x*size), round(np.interp(x,*line.T)*size)) for line in (upper,lower)],
                      fill="#f7f6ef", width=1)


def overlay(img, doc, out):
    im = Image.fromarray(img).convert("RGB")
    d = ImageDraw.Draw(im)
    w, h = im.size

    def pts(v):
        return [(round(x * w), round(y * h)) for x, y in v]

    for part, curves in [*doc["eyes"].items(), ("mouth", doc["mouth"])]:
        for ring in [curves.get("cleanup_polygon", []), *curves.get("skin_regions", [])]:
            if len(ring) >= 3:
                line = pts(ring)
                d.line(line + [line[0]], fill="#56deb0" if ring in curves.get("skin_regions", []) else "#ff9160", width=2)
        if part != "mouth":
            draw_eye_survey(d, curves, w)
        for name, curve in curves.items():
            if name not in ("upper", "lower", "brow", "seam"):
                continue
            a = pts(curve)
            c = {
                "upper": "#00e5f9",
                "lower": "#ffd14b",
                "brow": "#83f18b",
                "seam": "#ff85cb",
            }[name]
            d.line(a, fill=c, width=2)
            for x, y in a:
                d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=c)
    for q in doc["protected"]:
        a = pts(q["polygon"])
        color = {"paint_only":"#bb7dff", "freeze":"#f85d68"}.get(q.get("geometry"), "#aaaaaa")
        d.line(a + [a[0]], fill=color, width=2)
    for a in doc["samples"].values():
        for x, y in pts(a):
            d.ellipse((x - 3, y - 3, x + 3, y + 3), outline="#00ff8b", width=2)
    im.save(out)


def validate(doc, cal, p, img, review=True, legacy_eyes=False):
    errors = []
    metrics = {}
    warnings = [side + ": " + message for side, eye in doc.get("eyes", {}).items()
                for message in deprecated_eye_fields(eye)]
    if warnings:
        metrics["warnings"] = warnings
    g = p["gates"]
    n = img.shape[0]

    def test(ok, msg):
        if not ok:
            errors.append(msg)

    def points(v, minlen):
        a = np.asarray(v, dtype=float)
        if (
            a.ndim != 2
            or a.shape[1] != 2
            or len(a) < minlen
            or not np.isfinite(a).all()
            or np.any((a < 0) | (a > 1))
        ):
            raise ValueError("Invalid normalized x/y points or count")
        return a

    try:
        test(
            doc["version"] == 1
            and doc["calibration_id"] == cal["id"]
            and all(
                np.allclose(doc["projection"][k], cal[k])
                for k in ("world_to_chart", "chart_to_world", "resolution")
            ),
            "stale calibration/matrix",
        )
        test(
            doc["coordinates"] == "normalized_top_left_anatomical_L_is_screen_right",
            "coordinate system",
        )
        check_protected(doc["protected"], cal.get("objects"))
        validate_materials(doc.get("materials"), cal)
        resolved = resolve_rig(p["rig"], doc.get("rig_overrides", {}))
        metrics["rig_overrides"] = {k: resolved[k] for k in doc.get("rig_overrides", {})}
        check_mouth(doc["mouth"])
        spans = {}
        centers = {}
        for name, e in [*doc["eyes"].items(), ("mouth", doc["mouth"])]:
            check_region(e, name)
            u = points(e["upper"], g["min_curve_points"])
            l = points(e["lower"], g["min_curve_points"])
            test(
                np.all(np.diff(u[:, 0]) > 0) and np.all(np.diff(l[:, 0]) > 0),
                name + " contours must run screen left to right",
            )

            span = np.ptp(u[:, 0])
            x = np.linspace(u[0, 0], u[-1, 0], 81)
            gap = np.interp(x, *l.T) - np.interp(x, *u.T)
            test(
                min(gap) >= -1 / n and max(gap) > 0,
                name + " crossed/collapsed contours",
            )
            test(
                abs(u[[0, -1]] - l[[0, -1]]).max()
                < span * g["max_corner_gap_fraction"] + 1 / n,
                name + " corners disagree",
            )
            test(
                span * n
                >= (
                    g["min_eye_span_px"] if name != "mouth" else g["min_mouth_span_px"]
                ),
                name + " too few source pixels",
            )
            spans[name] = span
            centers[name] = np.mean(np.vstack((u, l)), axis=0)
            metrics[name + "_width_px"] = round(span * n, 2)
            if name != "mouth":
                if not legacy_eyes or "closed_ink" in e:
                    errors.extend(name+" "+err for err in check_ink(e,name,g,review,doc["protected"]))
                check_eye_geometry(e)
                observation_range(e)
                if e.get("cleanup_polygon"):
                    points(e["cleanup_polygon"], 3)
                if e.get("clear_samples"):
                    points(e["clear_samples"], 1)
                b = points(e["brow"], 2)
                test(b[:, 1].mean() < centers[name][1], name + " brow ordering")
                test(max(gap) * n >= g["min_eye_height_px"], name + " eye too flat")
            else:
                s = points(e["seam"], g["min_curve_points"])
                test(
                    np.all(np.diff(s[:, 0]) > 0)
                    and np.all(s[:, 1] >= np.interp(s[:, 0], *u.T) - 1 / n)
                    and np.all(s[:, 1] <= np.interp(s[:, 0], *l.T) + 1 / n),
                    "lip seam outside vermilion",
                )
        m = (spans["R"] + spans["L"]) / 2
        spacing = (centers["L"][0] - centers["R"][0]) / m
        test(
            g["min_eye_spacing_in_spans"] < spacing < g["max_eye_spacing_in_spans"],
            "eye order/spacing",
        )
        test(
            min(spans["L"], spans["R"]) / max(spans["L"], spans["R"])
            >= g["min_eye_width_ratio"],
            "eye width imbalance",
        )
        test(
            abs(centers["L"][1] - centers["R"][1])
            <= m * g["max_eye_level_delta_in_spans"],
            "eye line tilt",
        )
        nose, chin = [points([doc["anchors"][k]], 1)[0] for k in ("nose_tip", "chin")]
        test(
            min(centers["R"][1], centers["L"][1])
            < nose[1]
            < centers["mouth"][1]
            < chin[1],
            "eye/nose/mouth/chin vertical order",
        )
        for tag in ("skin_R", "skin_L", "lash_R", "lash_L", "lip", "skin_mouth"):
            pts = points(doc["samples"][tag], 1)
            c = np.asarray(doc["colors"][tag])
            test(
                c.shape == (3,) and np.all((c >= 0) & (c <= 255)), tag + " invalid sRGB"
            )
            for pt in pts:
                xx, yy = np.minimum(np.floor(pt * n).astype(int), n - 1)
                test(img[yy, xx, 3] >= 128, tag + " on transparent background")
        for side in ("L", "R"):
            contrast = (
                np.linalg.norm(
                    np.array(doc["colors"]["skin_" + side])
                    - doc["colors"]["lash_" + side]
                )
                / 441.67
            )
            test(contrast >= g["min_skin_lash_contrast"], side + " skin/ink contrast")
        if review:
            test(
                doc["review"]["accepted"] and doc["review"]["front_confirmed"],
                "visual review of frontal registration and contours required",
            )
        metrics["eye_center_spacing_in_eye_widths"] = round(spacing, 3)
    except (KeyError, ValueError, IndexError, TypeError) as e:
        errors.append(str(e))
    return metrics, errors
