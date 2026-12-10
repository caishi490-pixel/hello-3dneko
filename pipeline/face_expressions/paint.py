# SPDX-License-Identifier: Apache-2.0
"""Paint expression colours and measured eyelid coverage in the calibrated chart."""

import numpy as np, cv2
from PIL import Image
from .landmarks import write
from .eye_ink import EyeInk
from .pose_settings import POSE_TAGS, separate_wide, check_mouth, check_protected, mouth_displacement, number, signed_distance
from .eye_observation import observe_columns, deprecated_eye_fields
from .blink_audit import audit_coverage, audit_skin_boundary, measure_blink, save_motion_board
from .skin_repair import chart_mask, check_region, reconstruct_eye, reconstruct_skin


def smooth(lo, hi, x):
    t = np.clip((x - lo) / np.maximum(hi - lo, 1e-8), 0, 1)
    return t * t * (3 - 2 * t)


def interp(points, x):
    a = np.asarray(points)
    return np.interp(x, *a.T)


def mix(a, b, f):
    return a + (b - a) * np.asarray(f)[..., None]


def texture(image, x, y):
    n = image.shape[0]
    return cv2.remap(
        image,
        (x * n - 0.5).astype("f"),
        (y * n - 0.5).astype("f"),
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )


def interior_settings(mouth, colors, style, im, protected):
    lip = np.asarray(colors["lip"], dtype=float)
    dark = np.minimum(colors["lash_L"], colors["lash_R"])
    recipe = style["mouth_inner_paint"]
    def ratio(key, default):
        return number(recipe.get(key, default), key, 0, 1)
    defaults = {"cavity": mix(lip, dark, ratio("cavity_lash_mix", .63)),
                "tongue": lip*ratio("tongue_lip_value", .82),
                "teeth": mix(np.asarray(colors["skin_mouth"]), np.full(3, 255), ratio("tooth_white_mix", .45))}
    resolved = {}
    for name, default in defaults.items():
        spec = mouth.get("interior", {}).get(name, {})
        rgb, source = default, "style_default"
        if "color" in spec:
            rgb, source = spec["color"], "manual_color"
        elif "samples" in spec:
            x, y = np.minimum((np.asarray(spec["samples"])*len(im)).astype(int), len(im)-1).T
            if np.any((im[y,x,3] == 0) | (protected[y,x] > 0)):
                raise ValueError(name + ": interior sample is transparent or protected")
            rgb, source = np.median(im[y,x,:3], axis=0), "chart_samples"
        setting = dict(rgb=np.asarray(rgb, dtype=float).tolist(), source=source,
                       visible=spec.get("visible", True))
        if name != "cavity":
            setting["band"] = spec.get("band", recipe["tooth_band" if name == "teeth" else "tongue_band"])
        if "outline" in spec:
            setting["outline"] = spec["outline"]
        resolved[name] = setting
    return resolved


def oral_layers(settings, t, depth, f):
    layers = {}
    for name, spec in settings.items():
        if not spec["visible"]:
            alpha = np.zeros_like(depth)
        elif "outline" in spec:
            alpha = (signed_distance(t, depth, spec["outline"]) >= 0).astype(float)
        elif name == "cavity":
            alpha = np.ones_like(depth)
        elif spec["band"] == 0:
            alpha = np.zeros_like(depth)
        elif name == "tongue":
            alpha = .80*smooth(1-spec["band"], 1, depth)
        else:
            alpha = (.80*f*(1-smooth(min(.02, spec["band"]/2), spec["band"], depth))
                     * (1-smooth(.50, .94, abs(2*t-1))))
        layers[name] = alpha
    # Straight colour/alpha, so hiding the cavity also works with visible teeth or tongue.
    color = np.zeros((*depth.shape, 3))
    alpha = np.zeros_like(depth)
    for name in ("cavity", "tongue", "teeth"):
        a = layers[name]
        color = color*(1-a[...,None]) + a[...,None]*np.asarray(settings[name]["rgb"])
        alpha = alpha*(1-a) + a
    return color/np.maximum(alpha[...,None], 1e-8), alpha


def draw_atlases(im, doc, profile, out, tags=("BlinkL", "BlinkR", "Mouth", "Round")):
    rgb = im[:, :, :3].astype("f")
    n = len(im)
    st = profile["style"]
    gates = profile["gates"]
    meta = {}
    metrics = {}
    motion_panels = {}
    errors = []
    check_protected(doc["protected"])
    protected = chart_mask([q["polygon"] for q in doc["protected"]], (n, n), np.zeros(2), n)
    alpha_protect = (1 - protected).astype(np.float32)

    def colour(k):
        return np.asarray(doc["colors"][k], dtype="f")

    if "Mouth" in tags and "Wide" not in tags and separate_wide(doc["mouth"]):
        tags = (*tags, "Wide")
    if any(tag in POSE_TAGS.values() for tag in tags):
        check_mouth(doc["mouth"])
        interior = interior_settings(doc["mouth"], doc["colors"], st, im, protected)

    for tag in tags:
        eye = tag.startswith("Blink")
        side = tag[-1]
        e = doc["eyes"][side] if eye else doc["mouth"]
        upper, lower = e["upper"], e["lower"]
        a = np.asarray(upper + lower)
        lo = a.min(0)
        hi = a.max(0)
        width, height = hi - lo
        pad = np.asarray(st["eye_pad" if eye else "mouth_pad"]) * [width, height]
        pose = None
        if not eye:
            pose_name = next(k for k, v in POSE_TAGS.items() if v == tag)
            pose = e.get("poses", {}).get(pose_name)
            if pose:
                target = np.asarray(pose["upper"] + pose["lower"])
                pad = np.maximum(pad, np.maximum(lo-target.min(0), target.max(0)-hi)+2/n)
            pad[1] = max(pad[1], width * st["round_height"] * 0.88)
        measured = check_region(e, tag)
        pad = np.maximum(pad, np.maximum(lo - measured.min(0), measured.max(0) - hi)
                         + e["cleanup_feather"] + 1/n)
        art = EyeInk(e["closed_ink"], width, height) if eye and e.get("closed_ink") else None
        if art:
            outline = np.vstack([polygon for amount in (0,1) for polygon in art.outlines(amount)])
            pad = np.maximum(pad, np.maximum(lo-outline.min(0), outline.max(0)-hi) + 2/n)
        lo = np.maximum(0, lo - pad)
        hi = np.minimum(1, hi + pad)
        w, h = [max(st["min_tile"], round(v * n * st["tile_density"])) for v in hi - lo]
        ys, xs = np.mgrid[:h, :w]
        X = lo[0] + (xs + 0.5) / w * (hi[0] - lo[0])
        Y = lo[1] + (ys + 0.5) / h * (hi[1] - lo[1])
        px = (hi[1] - lo[1]) / h
        U = interp(upper, X)
        D = interp(lower, X)
        gap = np.maximum(0, D - U)
        x0 = upper[0][0]
        x1 = upper[-1][0]
        r = (X - x0) / width
        neutral = texture(rgb, X, Y)
        protection = texture(alpha_protect, X, Y)

        sheet = np.empty((8 * h, 8 * w, 4), dtype=np.uint8)
        if eye:
            skin, erase, sample_count, tint, sampling = reconstruct_eye(
                im, e, doc["protected"], X, Y, tag, colour("lash_" + side), gates["min_skin_lash_contrast"])
            strength = number(st.get("upper_lid_tint_strength", 1), "upper_lid_tint_strength", 0, 1)
            tint *= (strength * smooth(0, .15, np.minimum(r, 1-r)))[..., None]
        else:
            skin, erase, sample_count = reconstruct_skin(im, e, doc["protected"], X, Y, tag)
        metrics[tag] = {"clean_skin_pixels": sample_count}
        if not eye:
            metrics[tag].update(pose=pose_name, contour_source="manual" if pose else "profile", interior=interior)
            if pose:
                mx, my, _ = mouth_displacement(e, pose, X, Y)
        if eye:
            metrics[tag]["skin_sampling"] = sampling
            coverage_sheet = np.zeros((8*h, 8*w), dtype=np.uint8)
            between_corners = (X >= x0) & (X <= x1)
            open_aperture = between_corners * np.clip((np.minimum(Y+px/2, D)-np.maximum(Y-px/2, U))/px, 0, 1)
            if art:
                # The two moving edges meet on the authored line; corners outside the trace
                # ease back to the neutral contact guide, including shortened temporal tips.
                x = X[0]
                nominal = U[0] + st["contact_down"] * gap[0]
                left, right = sorted((art.x0, art.x0 + art.dx))
                distance = np.maximum(0, np.maximum(left-x, x-right))
                contact_offset = (art.center(x)-nominal) * (1-smooth(0, width*.08, distance))
            temporal = r if side == "R" else 1 - r
        for i in range(64):
            f = i / 63
            mask = np.zeros_like(X)
            if eye:
                # Through the half frame the visible lid travel follows the performance
                # ratio. Then translate both edges to the independently authored seam.
                settle = max(0., (i - 32) / 31)
                lift = (st["upper_share"] - st["contact_down"]) * gap * settle
                u = U + st["upper_share"] * gap * f - lift
                d = D - (1 - st["upper_share"]) * gap * f - lift
                blend = smooth(*st["closed_transition"], f)
                if art:
                    u = u + settle * contact_offset
                    d = d + settle * contact_offset
                slit = between_corners * np.clip((np.minimum(Y+px/2, d)-np.maximum(Y-px/2, u))/px, 0, 1)
                # Transport clean makeup only over newly covered upper skin. At
                # contact its weight vanishes, leaving the authored ink intact.
                travel = np.maximum(0, u-U)
                taper = np.maximum(px, .40*travel)
                swept = (smooth(U, U+taper, Y) * smooth(0, taper, u-Y)
                         * smooth(0, .45*height, travel))
                lid_skin = np.clip(skin + tint*swept[..., None], 0, 255)
                pigment = lid_skin
                # The moving open lash is a separate, temporary layer.
                distance = Y - u
                src = texture(rgb, X, U + distance / (1 - 0.4 * f))
                band = smooth(-height * 0.45, -height * 0.28, distance) * (
                    1 - smooth(-px, px, distance)
                )
                pigment = mix(pigment, src, band)
                low = texture(rgb, X, D + (Y - d) / (1 - 0.25 * f))
                band = smooth(-px, px, Y - d) * (
                    1 - smooth(height * 0.10, height * 0.25, Y - d)
                )
                pigment = mix(pigment, low, band * (1 - f))
                if art:
                    length = abs(art.dx) * art.art["length"] / width
                    ink = (art.raster(lo, hi, w, h, blend, X[0], u[0]-art.center(X[0]))
                           if blend > 0 else np.zeros_like(X))
                else:
                    length = 1 - (1 - st["closed_length"]) * blend
                    local = (temporal - (1 - length)) / length
                    # Keep the tear duct fixed. Ink covers a single line; its tail tapers before the reference outer corner.
                    line = (
                        U
                        + gap * st["contact_down"]
                        + (u - (U + gap * st["contact_down"])) * (1 - blend)
                    )
                    thick = (
                        width
                        * st["ink_halfwidth_eye_fraction"]
                        * (1 - smooth(0.17, 1, local))
                        * (0.42 + 0.58 * smooth(0, 0.12, local))
                    )
                    edge = smooth(-0.006, 0.012, local) * (1 - smooth(0.97, 1.006, local))
                    ink = (
                        1 - smooth(np.maximum(0, thick - px), thick + px, abs(Y - line))
                    ) * edge
                    for root, tip, flare in st["outer_lashes"]:
                        t = (root - local) / (root - tip)
                        tc = np.clip(t, 0, 1)
                        center = (
                            line
                            + height * flare * (tc**1.4)
                            + np.sign(flare) * thick * 0.45
                        )
                        rad = np.maximum(px * 0.15, thick * 0.66 * (1 - tc))
                        blade = (
                            (
                                1
                                - smooth(
                                    np.maximum(0, rad - px * 0.6),
                                    rad + px * 0.6,
                                    abs(Y - center),
                                )
                            )
                            * smooth(-0.12, 0.04, t)
                            * (1 - smooth(0.93, 1.03, t))
                        )
                        ink = np.maximum(ink, blade * edge)
                pigment = mix(pigment, mix(lid_skin, colour("lash_" + side), ink), blend)
                # Exposed iris keeps its source albedo and shading. The second mask
                # switches eye-only effects solely inside the original opening.
                covered_iris = np.clip(open_aperture - slit, 0, 1)
                mask = np.maximum(covered_iris, erase * (1 - slit) * smooth(0, 0.10, f)) * protection
                coverage = covered_iris * protection
                tile_y, tile_x = (i // 8)*h, (i % 8)*w
                coverage_sheet[tile_y:tile_y+h, tile_x:tile_x+w] = np.rint(255*coverage).astype("uint8")
                if i == 63:
                    # Measure the raster ink before occlusion; measure protected pixels separately below.
                    visible = (ink > 0.38).any(0)
                    span = np.ptp(X[0, visible]) / width if visible.any() else 0
                    metrics[tag].update({
                        "ink_span_ratio": round(float(span), 4),
                        "configured_upper_share": st["upper_share"],
                        "configured_contact_down": st["contact_down"],
                        "art_source": "individual_trace" if art else "legacy_interpolation",
                    })
                    inside = (Y >= U) & (Y <= D)
                    occluded = ((protection < .98) & inside).any(0)
                    iris = (inside & (np.max(abs(neutral-skin), axis=2) >= 18)).any(0)
                    ink_area = inside & (mask > .8)
                    band = ink_area & (ink > .48)
                    columns, info = observe_columns(e, r[0], gap[0] > 0, occluded, iris & band.any(0))
                    metrics[tag]["mask_observation"] = info
                    metrics[tag]["warnings"] = deprecated_eye_fields(e)
                    if not sampling["ring_anchors"]:
                        metrics[tag]["warnings"].append("No clean exterior ring anchors; using marked skin regions")
                    if not sampling["upper_strip_pixels"]:
                        metrics[tag]["warnings"].append("No clean visible upper strip; no upper-lid tint transferred")
                    if len(columns) >= info["min_columns"]:
                        rows = (band * Y).sum(0)[columns] / band.sum(0)[columns]
                        observed = float(np.median((rows - U[0, columns]) / gap[0, columns]))
                        metrics[tag]["mask_contact_down"] = round(observed, 4)
                        if art:
                            deviation = np.abs(rows-art.center(X[0,columns]))/height
                            error = float(np.quantile(deviation, .9))
                            metrics[tag]["central_trace_error_p90_eye_height"] = round(error,4)
                            if error > gates.get("max_ink_trace_error_eye_height", .075):
                                errors.append(tag + " observed raster misses authored trace")
                        if (
                            not gates["closed_contact_range"][0]
                            <= observed
                            <= gates["closed_contact_range"][1]
                        ):
                            errors.append(tag + " measured contact height")
                    else:
                        errors.append(
                            tag + " insufficient visible stroke columns in the selected audit interval"
                        )
                    for point in e.get("clear_samples", []):
                        col, row = np.rint(
                            (np.asarray(point) - lo) / (hi - lo) * [w, h] - 0.5
                        ).astype(int)
                        if not (
                            0 <= col < w
                            and 0 <= row < h
                            and mask[row, col] >= gates["min_cleanup_alpha"]
                            and ink[row, col] < 0.2
                        ):
                            errors.append(
                                tag + " uncovered stationary lash sample " + str(point)
                            )
                    if art:
                        stroke = np.vstack(list(art.outlines(1)))
                        length = np.ptp(stroke[:,0])/width
                        metrics[tag].update(authored_span_ratio=round(float(length),4),
                                            lash_count=len(art.art["lashes"]),
                                            temporal_retention=art.art["length"])
                        # Visible interior ink, away from all occluders, must survive compositing.
                        # Lash roots may legitimately sit behind hair at other columns.
                        if not np.any((ink_area & (ink > .8))[:, columns]):
                            errors.append(tag + " authored ink hidden")
                    if abs(span - length) > gates["max_ink_length_error"]:
                        errors.append(tag + " ink length")
            else:
                if pose:
                    # FaceFX.Projection stays on the neutral mesh. Evaluate the desired
                    # aperture at its deformed position to keep texture and lips registered.
                    sx, sy = X+f*mx, Y+f*my
                    tu, tl = np.asarray(pose["upper"]), np.asarray(pose["lower"])
                    left = (1-f)*x0 + f*tu[0,0]
                    right = (1-f)*x1 + f*tu[-1,0]
                    t = (sx-left)/(right-left)
                    seam = interp(e["seam"], x0+t*(x1-x0))
                    tx = tu[0,0] + t*(tu[-1,0]-tu[0,0])
                    top = (1-f)*seam + f*interp(tu, tx)
                    bottom = (1-f)*seam + f*interp(tl, tx)
                    norm = 2*t-1
                else:
                    if tag == "Wide":
                        f = int(np.floor(i*st.get("wide_open_share", .32)+.5))/63
                    sy = Y
                    seam = interp(e["seam"], X)
                    mid = (x0+x1)/2
                    rad = width*.5*(1-f+f*st["round_width"] if tag == "Round" else 1)
                    vertical = width*.5*f*st["round_height" if tag == "Round" else "oral_open_height"]
                    norm = (X-mid)/max(px, rad)
                    arc = np.sqrt(np.maximum(0, 1-np.minimum(1, norm*norm)))
                    top = seam + vertical*(.25-arc)
                    bottom = seam + vertical*(.25+arc)
                oral = (smooth(-px, px, sy-top)*(1-smooth(-px, px, sy-bottom))
                        *(1-smooth(.98, 1.01, abs(norm))))
                depth = np.clip((sy-top)/np.maximum(bottom-top, px), 0, 1)
                cavity, interior_alpha = oral_layers(interior, (norm+1)/2, depth, f)
                rim_distance = abs(sy-(top+bottom)/2)-(bottom-top)/2
                rim = np.exp(-(rim_distance/max(width*.022, px))**2)
                activation = smooth(0, 0.15, f)
                lip_alpha = rim * (abs(norm) <= 1) * .78 * f
                cavity_alpha = oral * activation * interior_alpha
                # Straight RGBA over the original skin. Reconstruct only the old
                # lip footprint exposed outside the animated cavity and rim.
                cavity_weight = cavity_alpha * (1 - lip_alpha)
                skin_weight = erase * activation * (1 - oral * activation) * (1 - lip_alpha)
                alpha = lip_alpha + cavity_weight + skin_weight
                pigment = (skin * skin_weight[..., None] + cavity * cavity_weight[..., None]
                           + colour("lip") * lip_alpha[..., None]) / np.maximum(alpha[..., None], 1e-8)
                mask = alpha * protection
            alpha8 = 255 * np.clip(mask, 0, 1)
            cell = np.dstack([np.clip(pigment, 0, 255), np.rint(alpha8) if eye else alpha8]).astype("uint8")
            if i == 0 and cell[:, :, 3].max() > gates["max_neutral_alpha"]:
                errors.append(tag + " active neutral")
            if np.any((protection == 0) & (cell[:, :, 3] > 0)):
                errors.append(tag + " protected ink")
            y = (i // 8) * h
            x = (i % 8) * w
            sheet[y : y + h, x : x + w] = cell
        Image.fromarray(sheet).save(out / (tag + ".png"))
        if eye:
            boundary, warnings = audit_skin_boundary(
                out / (tag + ".png"), im, protected, e, lo, hi,
                number(gates.get("warn_skin_boundary_delta_srgb8", 4), "warn_skin_boundary_delta_srgb8", 0, 255))
            metrics[tag]["skin_boundary"] = boundary
            metrics[tag]["warnings"].extend(warnings)
            coverage_path = out / ("Lid" + side + ".png")
            Image.fromarray(coverage_sheet).save(coverage_path)
            fractions, problems = audit_coverage(coverage_path, out / (tag + ".png"), open_aperture, protection)
            metrics[tag]["covered_aperture_fraction"] = fractions
            errors.extend(tag + " " + problem for problem in problems)
            motion, motion_panels[tag] = measure_blink(out / (tag + ".png"), neutral, skin,
                                                       colour("lash_" + side), X, Y, U, D, protection, e)
            metrics[tag]["motion"] = motion
            metrics[tag]["upper_share"] = motion["32"].get("upper_share")
            low, high = gates["upper_share_range"]
            for frame in ("16", "24", "32"):
                measured = motion[frame].get("upper_share")
                if measured is None or not low <= measured <= high:
                    errors.append(f"{tag} frame {frame}: measured upper lid share outside range or unreadable")
                elif abs(motion[frame]["lower_y"] - motion[frame]["upper_y"] - (1-int(frame)/63)) > max(0.08, 2*px/height):
                    errors.append(f"{tag} frame {frame}: measured opening differs from blink progress")
            contact = motion["63"].get("ink_contact")
            metrics[tag]["raster_contact_down"] = contact
            low, high = gates["closed_contact_range"]
            if contact is None or not low <= contact <= high:
                errors.append(tag + " decoded closed ink contact outside range or unreadable")
            else:
                delta = abs(contact-st["contact_down"])
                metrics[tag]["contact_target_error"] = round(delta, 5)
                tolerance = gates.get("max_contact_error_tile_px")
                if tolerance is not None and delta > 2*tolerance*motion["63"]["half_pixel_eye_height"] + .00005:
                    errors.append(tag + " decoded ink misses target contact height at tile resolution")
        meta[tag] = {
            "rect": [
                float(lo[0]),
                float(lo[1]),
                float(hi[0] - lo[0]),
                float(hi[1] - lo[1]),
            ],
            "tile": [w, h],
        }
        if eye:
            meta[tag]["coverage"] = "Lid" + side + ".png"
    write(out / "atlases.json", meta)
    if motion_panels:
        save_motion_board(motion_panels, out / "blink_motion.png")
    return metrics, errors
