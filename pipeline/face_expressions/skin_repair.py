# SPDX-License-Identifier: Apache-2.0
"""Reconstruct local albedo from manually marked skin and cleanup polygons."""
import cv2
import numpy as np


LUMA = np.array([.2126, .7152, .0722], dtype="f")


def check_region(part, name):
    def polygon(value):
        points = np.asarray(value, dtype=float)
        if (points.ndim != 2 or points.shape[1] != 2 or len(points) < 3
                or not np.isfinite(points).all() or np.any((points < 0) | (points > 1))
                or cv2.contourArea(points.astype("f")) == 0):
            raise ValueError(name + ": draw a non-degenerate polygon in normalized chart coordinates")
        return points

    cleanup = polygon(part.get("cleanup_polygon"))
    regions = part.get("skin_regions")
    if not isinstance(regions, list) or not regions:
        raise ValueError(name + ": manually mark clean exterior skin_regions")
    for region in regions:
        polygon(region)
    feather = part.get("cleanup_feather")
    if not isinstance(feather, (int, float)) or isinstance(feather, bool) or not 0 <= feather <= 1:
        raise ValueError(name + ": measure cleanup_feather as a fraction of chart width")
    for points in (part["upper"], part["lower"]):
        edge = np.asarray(points, dtype="f")
        if any(cv2.pointPolygonTest(cleanup.astype("f"), tuple(map(float, p)), True) < -1e-6
               for p in edge):
            raise ValueError(name + ": cleanup_polygon must contain the neutral opening")
    return cleanup


def chart_mask(polygons, shape, origin, scale):
    out = np.zeros(shape, np.uint8)
    for poly in polygons:
        coords = (np.asarray(poly) - origin) * scale - 0.5
        cv2.fillPoly(out, [np.rint(coords * 256).astype("int32")], 1, shift=8)
    return out


def harmonic_residual(residual, known):
    # Solve Laplace's equation with measured pixels held fixed. A coarse-to-fine
    # solve carries low-frequency blush across large holes without a face-size radius.
    h, w = known.shape
    if min(h, w) >= 8:
        size = ((w + 1) // 2, (h + 1) // 2)
        support = cv2.resize(known.astype("f"), size, interpolation=cv2.INTER_AREA)
        data = cv2.resize(residual * known[..., None], size, interpolation=cv2.INTER_AREA)
        data /= np.maximum(support[..., None], np.finfo("f").eps)
        coarse = harmonic_residual(data, support > 0)
        result = cv2.resize(coarse, (w, h), interpolation=cv2.INTER_LINEAR)
    else:
        result = np.zeros_like(residual)
    result[known] = residual[known]
    kernel = np.array([[0, .25, 0], [.25, 0, .25], [0, .25, 0]], dtype="f")
    for _ in range(128):
        updated = cv2.filter2D(result, -1, kernel, borderType=cv2.BORDER_REPLICATE)
        updated[known] = residual[known]
        change = np.max(abs(updated - result))
        result = updated
        if change < 0.05:  # below one encoded colour level
            break
    return result


def exterior_ring(core):
    distance = cv2.distanceTransform(1-core, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    return (distance >= 1) & (distance <= 4)


def clean_eye_pixels(rgb, field, swatches, lash):
    """Classify native pixels relative to this eye's fitted skin and measured ink."""
    residual = rgb - field
    light = residual @ LUMA
    chroma = np.max(abs(residual - light[..., None]), axis=2)
    # Robust swatch spread plus a floor in encoded colour levels admits broad
    # makeup gradients even when the hand-marked swatches are nearly uniform.
    light_limit = max(24., 4*np.median(abs(light[swatches])))
    chroma_limit = max(18., 4*np.median(chroma[swatches]))
    skin_distance = np.linalg.norm(residual, axis=2)
    ink_distance = np.linalg.norm(rgb-lash, axis=2)
    near_ink = (ink_distance < skin_distance) & (skin_distance > 6)
    luminance = rgb @ LUMA
    thin_dark = luminance < cv2.medianBlur(luminance, 3) - 8
    plausible = (abs(light) <= light_limit) & (chroma <= chroma_limit) & ~near_ink & ~thin_dark
    return plausible, ink_distance


def upper_tint(part, core, clean, residual, start, n):
    """Measure a low-frequency residual above each cleanup column, below the brow."""
    x = (start[0] + np.arange(core.shape[1]) + .5)/n
    y = np.arange(core.shape[0])[:, None]
    top = core.argmax(axis=0)
    brow = np.asarray(sorted(part["brow"]), dtype=float)
    brow_y = np.interp(x, *brow.T)*n - start[1] - .5
    upper = np.asarray(part["upper"])
    width_px = np.ptp(upper[:, 0])*n
    eye_height_px = np.ptp(np.vstack([upper, part["lower"]])[:, 1])*n
    # Use the half nearest the cleanup to stay away from the eyebrow itself.
    depth = np.minimum(.5*(top-brow_y), max(4., .35*eye_height_px))
    strip = (clean & core.any(axis=0) & (y < top) & (top-y <= depth)
             & (x >= max(upper[0,0], brow[0,0])) & (x <= min(upper[-1,0], brow[-1,0])))
    supported = strip.any(axis=0)
    column = np.zeros((len(x), 3), dtype="f")
    for i in np.flatnonzero(supported):
        column[i] = np.median(residual[strip[:,i], i], axis=0)
    # Normalize the blur by support. A fully occluded column supplies no tint.
    def blur(row):
        return cv2.GaussianBlur(row[None], (0, 1), max(1., .04*width_px),
                                borderType=cv2.BORDER_CONSTANT)[0]
    column = blur(column) / np.maximum(blur(supported.astype("f"))[:, None], 1e-6)
    # Carry only a measured warm shift; a neutral or cool source adds no warmth.
    warmth = column[:,0] - (column[:,1] + column[:,2])*.5
    support = np.clip(warmth, 0, 1) * supported
    return column, support, int(strip.sum())


def reconstruct_skin(im, part, protected, X, Y, name):
    skin, mask, count, _, _ = _reconstruct(im, part, protected, X, Y, name)
    return skin, mask, count


def reconstruct_eye(im, part, protected, X, Y, name, lash, min_contrast):
    return _reconstruct(im, part, protected, X, Y, name, lash, min_contrast)


def _reconstruct(im, part, protected, X, Y, name, lash=None, min_contrast=0):
    cleanup = check_region(part, name)
    n = len(im)
    # Fit at native source resolution, including swatches outside the atlas crop.
    bounds = np.vstack([cleanup, *part["skin_regions"],
                        [X.min(), Y.min()], [X.max(), Y.max()]])
    margin = 1
    if lash is not None:
        bounds = np.vstack([bounds, part["brow"]])
        margin = 5  # full four-pixel exterior ring and the filter neighborhood
    start = np.maximum(0, np.floor(bounds.min(0) * n).astype(int) - margin)
    end = np.minimum(n, np.ceil(bounds.max(0) * n).astype(int) + margin)
    x0, y0 = start
    x1, y1 = end
    local = im[y0:y1, x0:x1]
    shape = local.shape[:2]
    origin = start / n
    known = chart_mask(part["skin_regions"], shape, origin, n).astype(bool)
    core = chart_mask([cleanup], shape, origin, n)
    protected_mask = chart_mask([q["polygon"] for q in protected], shape, origin, n)
    known &= (core == 0) & (protected_mask == 0) & (local[:, :, 3] == 255)
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    xx = (xx + .5) / shape[1] - .5
    yy = (yy + .5) / shape[0] - .5
    basis = np.stack((np.ones_like(xx), xx, yy, xx*xx, xx*yy, yy*yy), axis=-1)
    fit = basis[known]
    if len(fit) < 3 or np.linalg.matrix_rank(fit[:, :3]) < 3:
        raise ValueError(name + ": insufficient visible, opaque exterior skin area")
    if np.linalg.matrix_rank(fit) < 6:
        fit, basis = fit[:, :3], basis[:, :, :3]
    values = local[known, :3].astype("f")
    weights = np.ones(len(values))
    for _ in range(4):
        coef = np.linalg.lstsq(fit * weights[:, None], values * weights[:, None], rcond=None)[0]
        error = np.linalg.norm(values - fit @ coef, axis=1)
        weights = np.minimum(1, max(1., np.median(error)) / np.maximum(error, 1e-6))
    field = np.clip(basis @ coef, values.min(0), values.max(0)).astype("f")
    rgb = local[:, :, :3].astype("f")
    residual = rgb - field
    sampling = {}
    tint = None
    if lash is not None:
        allowed = (core == 0) & (protected_mask == 0) & (local[:,:,3] == 255)
        plausible, ink_distance = clean_eye_pixels(rgb, field, known, lash)
        clean = allowed & plausible & (ink_distance > min_contrast*255*np.sqrt(3))
        ring = exterior_ring(core)
        anchors = ring & clean
        known = (known | ring) & clean
        if not known.any():
            raise ValueError(name + ": no clean eye skin anchors; review skin_regions and lash samples")
        column, support, strip_count = upper_tint(part, core, clean, residual, start, n)
        sampling = dict(ring_candidates=int(ring.sum()), ring_anchors=int(anchors.sum()),
                        upper_strip_pixels=strip_count, upper_tint_columns=int((support > 0).sum()))
    correction = harmonic_residual(residual, known)
    field += correction
    mx, my = (X*n-x0-.5).astype("f"), (Y*n-y0-.5).astype("f")
    skin = cv2.remap(np.clip(field, 0, 255), mx, my, cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)
    if lash is not None:
        # The harmonic field already carries part of the source offset. Transfer
        # only the missing residual so the upper swatch is never counted twice.
        missing = column[None] - correction
        # Some repaired skin is already warmer than the source. Reversing that
        # gain would stamp a pale copy of the old upper-edge silhouette on it.
        warm_gain = np.clip(missing[:,:,0] - .5*(missing[:,:,1]+missing[:,:,2]), 0, 1)
        missing -= np.maximum(missing @ LUMA, 0)[...,None]
        native_tint = missing * (support[None,:]*warm_gain)[...,None]
        tint = cv2.remap(native_tint, mx, my, cv2.INTER_LINEAR)
    feather = part["cleanup_feather"]
    if feather:
        distance = cv2.distanceTransform(1-core, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        t = np.clip(1 - distance / (n*feather), 0, 1)
        native_mask = t*t*(3-2*t)
    else:
        native_mask = core.astype("f")
    mask = cv2.remap(native_mask, mx, my, cv2.INTER_LINEAR)
    return skin, mask, int(known.sum()), tint, sampling
