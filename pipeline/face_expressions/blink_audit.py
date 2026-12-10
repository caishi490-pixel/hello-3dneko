# SPDX-License-Identifier: Apache-2.0
"""Measure the visible aperture and closed ink on decoded, composited eye atlas tiles."""

import cv2
import numpy as np
from PIL import Image, ImageDraw
from .eye_observation import FALLBACK_RANGE, observation_range, observe_columns
from .skin_repair import chart_mask, exterior_ring


DISPLAY_FRAMES = (0, 16, 32, 48, 63)


def audit_skin_boundary(path, im, protected, eye, lo, hi, threshold):
    """Compare the decoded full blink over neutral at the same source-pixel centres."""
    n = len(im)
    polygon = np.asarray(eye["cleanup_polygon"])
    start = np.maximum(0, np.floor(polygon.min(0)*n).astype(int)-5)
    end = np.minimum(n, np.ceil(polygon.max(0)*n).astype(int)+5)
    xs, ys = (slice(a,b) for a,b in zip(start,end))
    neutral = im[ys,xs]
    core = chart_mask([polygon], neutral.shape[:2], start/n, n)
    eligible = exterior_ring(core) & (neutral[:,:,3] == 255) & (protected[ys,xs] == 0)
    with Image.open(path) as sheet:
        w, h = sheet.width//8, sheet.height//8
        tile = np.asarray(sheet.crop((7*w, 7*h, 8*w, 8*h)), dtype="f")
    iy, ix = np.indices(eligible.shape)
    x, y = (ix + start[0] + .5)/n, (iy + start[1] + .5)/n
    upper, lower = np.asarray(eye["upper"]), np.asarray(eye["lower"])
    t = (x-upper[0,0]) / np.ptp(upper[:,0])
    eligible &= (t >= .25) & (t <= .75)
    mid = .5*(np.interp(x, *upper.T) + np.interp(x, *lower.T))
    alpha = tile[:,:,3:]/255
    premul = np.dstack([tile[:,:,1:3]*alpha, alpha])
    sampled = cv2.remap(premul, ((x-lo[0])*w/(hi[0]-lo[0])-.5).astype("f"),
                        ((y-lo[1])*h/(hi[1]-lo[1])-.5).astype("f"), cv2.INTER_LINEAR)
    delta = sampled[:,:,:2] - neutral[:,:,1:3]*sampled[:,:,2:]
    result = dict(frame=63, unit="sRGB8", exterior_px=[1,4], x_range=[.25,.75],
                  warn_abs_delta=threshold)
    warnings = []
    for name, band in (("upper", y < mid), ("lower", y >= mid)):
        values = delta[eligible & band]
        g, b = np.median(values, axis=0) if len(values) else (None, None)
        result[name] = dict(pixels=len(values), median_delta_g=None if g is None else round(float(g), 2),
                            median_delta_b=None if b is None else round(float(b), 2))
        if not len(values):
            warnings.append(f"{name} cleanup boundary: no visible opaque pixels")
        elif max(abs(g), abs(b)) > threshold:
            warnings.append(f"{name} cleanup boundary: median G/B shift {g:+.2f}/{b:+.2f} exceeds {threshold:g} sRGB8")
    return result, warnings


def aperture_edge(rows, alpha_col, inside_col, row, neighbor, sign, step):
    """Resolve a partially covered iris texel; opaque RGB ink uses its pixel edge."""
    value = alpha_col[row]
    offset = value if 0 < value < 1 else 0.
    if offset == 0 and 0 <= neighbor < len(rows) and inside_col[neighbor]:
        other = alpha_col[neighbor]
        if 0 < other < 1:
            offset = other-1
    return rows[row] + sign*step*(offset-.5)


def measure_blink(path, neutral, skin, lash, X, Y, upper, lower, protection, eye):
    """Use unchanged iris pixels to track the two edges, independently of the animator."""
    h, w = X.shape
    top, bottom = upper[0], lower[0]
    height = bottom - top
    x0, x1 = eye["upper"][0][0], eye["upper"][-1][0]
    t = (X[0] - x0) / (x1 - x0)
    bounds, source = observation_range(eye)
    search = bounds if source == "manual_x_range" else FALLBACK_RANGE
    candidates = np.flatnonzero((t >= search[0]) & (t <= search[1]) & (height > 0))
    rows = Y[:, 0]
    step = rows[1] - rows[0]
    inside = (Y >= top) & (Y <= bottom)
    iris_contrast = np.max(abs(neutral - skin), axis=2) >= 18
    occluded = ((protection < .98) & inside).any(0)
    samples = {}
    panels = {0: Image.fromarray(np.uint8(np.clip(neutral, 0, 255)))}
    with Image.open(path) as sheet:
        for frame in (8, 16, 24, 32, 40, 48, 56, 63):
            x, y = frame % 8 * w, frame // 8 * h
            cell = np.asarray(sheet.crop((x, y, x+w, y+h)), dtype=float)
            alpha = cell[:, :, 3:4] / 255
            actual = neutral * (1-alpha) + cell[:, :, :3] * alpha
            visible = (protection > 0.98) & (alpha[:, :, 0] > 0.8)
            neutral_match = np.max(abs(actual - neutral), axis=2) <= 6
            if frame == 63:
                # Estimate ink coverage from its measured colour relative to local skin.
                direction = lash - skin
                ink = ((actual-skin)*direction).sum(2) / np.maximum((direction**2).sum(2), 1)
                valid = inside & visible & (ink > 0.50)
            else:
                valid = inside & (protection > 0.98) & neutral_match
            positions = {}
            markers = {}
            preview = None
            if frame in DISPLAY_FRAMES:
                panels[frame] = Image.fromarray(np.uint8(np.clip(actual, 0, 255)))
                preview = ImageDraw.Draw(panels[frame])
            for col in candidates:
                if occluded[col]:
                    continue
                # Transparent pixels are the visible iris. Require evidence of an
                # actual painted lid in this column to reject empty/unchanged tiles.
                painted = inside[:, col] & visible[:, col] & ~neutral_match[:, col]
                if not painted.any():
                    continue
                clear = valid[:,col] & (alpha[:,col,0] == 0)
                # When paint alpha exposes the iris, opaque neighbouring skin of
                # the same colour must not extend the measured opening.
                clear_aperture = frame != 63 and clear.sum() >= 2
                hits = np.flatnonzero(clear if clear_aperture else valid[:, col])
                if not len(hits):
                    continue
                runs = np.split(hits, np.flatnonzero(np.diff(hits) != 1) + 1)
                run = max(runs, key=len)
                if frame == 63:
                    # A surviving iris can be as dark as the ink and have a plausible centroid.
                    iris = inside[:, col] & iris_contrast[:, col]
                    if not iris.any() or neutral_match[iris, col].mean() >= 0.5:
                        continue
                    contact = np.average(rows[run], weights=ink[run, col])
                    positions[col] = ((contact-top[col])/height[col],)
                    markers[col] = [(round((contact-rows[0])/step), "#fb68bf")]
                    continue
                # Flat skin matching both open and closed colours cannot locate a lid.
                if len(run) < 2 or not (iris_contrast[:,col] & inside[:,col]).any():
                    continue
                if not clear_aperture and np.median(np.max(abs(neutral[run, col]-skin[run, col]), axis=1)) < 18:
                    continue
                first, last = run[0], run[-1]
                upper_edge = aperture_edge(rows, alpha[:,col,0], inside[:,col], first, first-1, 1, step)
                lower_edge = aperture_edge(rows, alpha[:,col,0], inside[:,col], last, last+1, -1, step)
                u = max(0., (upper_edge-top[col])/height[col])
                d = max(0., (bottom[col]-lower_edge)/height[col])
                if u+d > 0:
                    positions[col] = (u, 1-d, u/(u+d))
                    markers[col] = [(int(run[0]), "#32e1ee"), (int(run[-1]), "#ffd140")]
            readable = np.zeros(w, dtype=bool)
            readable[list(positions)] = True
            selected, entry = observe_columns(eye, t, height > 0, occluded, readable)
            if len(selected) >= entry["min_columns"]:
                if preview:
                    for col in selected[::8]:
                        for row, color in markers[col]:
                            preview.circle((int(col), row), 2, fill=color)
                values = np.median([positions[col] for col in selected], axis=0).round(4).tolist()
                if frame == 63:
                    entry["ink_contact"] = values[0]
                    entry["half_pixel_eye_height"] = float(np.median(.5*step/height[selected]))
                else:
                    entry.update(zip(("upper_y", "lower_y", "upper_share_raw"), values))
                    # Report performance to 0.1 percentage point. A single 8-bit
                    # coverage step can move the fourth decimal at typical eye sizes.
                    entry["upper_share"] = round(float(np.median([positions[c][2] for c in selected])), 3)
            samples[str(frame)] = entry
    return samples, panels


def audit_coverage(path, color_path, chart_aperture, protection):
    """Check the packed mask against the original eye and the decoded paint alpha."""
    h, w = chart_aperture.shape
    fully_inside = chart_aperture >= 1 - 1e-6
    maximum = np.rint(255 * chart_aperture * protection).astype(int)
    fractions, errors = {}, []
    with Image.open(path) as masks, Image.open(color_path) as colors:
        for frame in range(64):
            x, y = frame % 8 * w, frame // 8 * h
            rect = (x, y, x+w, y+h)
            mask = np.asarray(masks.crop(rect), dtype=int)
            if (mask > maximum + 1).any() or (mask[maximum == 0] != 0).any():
                errors.append(f"frame {frame}: lid coverage leaks outside the visible original eye")
            if frame == 0 and mask.any():
                errors.append("neutral lid coverage is active")
            if frame == 63 and np.any(abs(mask - maximum) > 1):
                errors.append("full closure misses the measured aperture")
            alpha = np.asarray(colors.crop(rect).getchannel("A"), dtype=int)
            if np.any(abs(alpha[fully_inside] - mask[fully_inside]) > 1):
                errors.append(f"frame {frame}: lid coverage and visible paint disagree inside the eye")
            if frame in DISPLAY_FRAMES:
                fractions[str(frame)] = round(float(mask.sum()) / max(1, maximum.sum()), 4)
    return fractions, errors


def save_motion_board(eyes, out):
    width, height = 300, 180
    result = Image.new("RGB", (width*len(DISPLAY_FRAMES), 24+height*len(eyes)), "#222428")
    labels = ImageDraw.Draw(result)
    for col, frame in enumerate(DISPLAY_FRAMES):
        labels.text((col*width+6, 5), f"Frame {frame}/63", fill="white")
    for row, (tag, frames) in enumerate(eyes.items()):
        for col, frame in enumerate(DISPLAY_FRAMES):
            im = frames[frame]
            im.thumbnail((width-4, height-20), Image.Resampling.LANCZOS)
            result.paste(im, (col*width, 24+row*height))
        labels.text((6, 24+(row+1)*height-16), tag+"   upper: cyan   lower: gold   ink: pink", fill="white")
    result.save(out)
