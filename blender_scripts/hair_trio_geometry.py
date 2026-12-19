# SPDX-License-Identifier: GPL-3.0-or-later
"""Procedural nape loft in millimetres. No imported scalp or template vertices."""

from itertools import product

import numpy as np


# Four three-way choices in mm: outer width, main sweep, depth and inward curl.
PRESETS = tuple(product((-2, 1, 4), (-5, 0, 5), (-1, 1, 3), (-3, 0, 3)))
# Stem order: 23 outer vertices from -X to +X, then 23 inner vertices in reverse.
# At the last station 6 == 40 and 17 == 29. Both sides share the saddle vertex.
CHILDREN = (
    [*range(7), *range(41, 46)],
    [*range(6, 18), *range(30, 40)],
    [*range(17, 29)],
)
ROLES = ("Stem", "Short A", "Main", "Short B", "Root cover")
PIVOT = np.array([0.0, 23.0, -102.0])


def ease(x):
    t = np.clip(x, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def sample(keys, t):
    """Cubic Hermite interpolation, one-sided tangents at the two ends."""
    x = t * (len(keys) - 1)
    i = min(int(x), len(keys) - 2)
    u = x - i
    a, b = keys[i:i + 2]
    left = (b - keys[i - 1]) / 2 if i else b - a
    right = (keys[i + 2] - a) / 2 if i + 2 < len(keys) else b - a
    return a + u * (left + u * (3 * (b - a) - 2 * left - right + u * (2 * (a - b) + left + right)))


def guides(preset):
    # Each station gives X bounds, two Y anchors, height Z, arch and half-thickness.
    w, s, d, c = PRESETS[preset]
    return np.array([
        [
            [-41, -18, 113.6, 118, -108, 3.9, 3.3],
            [-40.5 - w*.5, -17.9, 112, 115, -119, 3.6, 3.1],
            [-36.8 - w, -13, 111.6 + d*.3, 111, -131, 3.0, 2.65],
            [-29.6 - w, -7, 112 + d*.6, 109.6, -142, 2.3, 2.25],
            [-17 + c*.45, c*.42, 113 + d, 110, -151, 1.4, 1.68],
            [6 + c, 7 + c, 115 + d, 115 + d, -156, .03, .32],
        ],
        [
            [-18, 20, 118, 118, -108, 5.9, 4.3],
            [-16.1, 20.2, 117.7, 117.3, -121, 5.25, 4.3],
            [-11.6, 21.5, 118.4, 118, -135, 4.9, 3.95],
            [-5.4 + s*.15, 23.6 + s*.2, 119.3, 119.6, -148, 4.2, 3.4],
            [4.8 + s*.45, 26.3 + s*.57, 121, 122, -159, 2.85, 2.3],
            [27.5 + s, 28.6 + s, 127, 127, -167.5, .04, .35],
        ],
        [
            [20, 41 + w*.45, 118, 112, -108, 3.8, 3.15],
            [21.4, 42 + w*.75, 114.5, 110, -117, 3.35, 2.95],
            [21, 41.5 + w, 110 + d*.5, 108, -127, 3.0, 2.6],
            [19.7, 38.8 + w, 108 + d*.75, 106, -136, 2.5, 2.25],
            [18.6 - c*.5, 31.7 + w*.5 - c*.42, 107 + d, 105, -143.4, 1.4, 1.6],
            [13 - c, 14 - c, 107 + d, 107 + d, -147.6, .03, .32],
        ],
    ])


def section(count, guide, t):
    left, right, yl, yr, z, rise, thickness = guide
    angle = np.arange(count) * (2 * np.pi / count)
    u = -np.cos(angle)
    x = (left + right + (right - left) * u) / 2
    y_mid = (yl + yr) / 2 + thickness * np.sin(angle)
    # Gradually remove the crescent arch at the tip to keep its cap convex.
    y = y_mid + (1 - ease((t - .76) / .23)) * (
        (yr - yl) * u / 2 + rise * (1 - u*u) - .14 * u * thickness * np.sin(angle)
    )
    height = z + np.clip(.195 * x, -4.7, 4.7) * (1 - ease(t / .72))
    return np.column_stack((x, y, height))


def root_ring():
    """Two arcs with an analytic rim, independent of any character mesh."""
    u = np.linspace(-1, 1, 23)
    x = 40 * u
    arch = 127 - 12 * u*u
    half = 2.8 - 1.9 * u**8
    height = -83 + .145 * x
    outer = np.column_stack((x, arch + half, height))
    inner = np.column_stack((x, arch - half, height))
    return np.vstack((outer, inner[::-1]))


def fair(points, paths, saddles):
    """Smooth along each rail only. Pin both end rings and both branch points."""
    for _ in range(9):
        shift = np.zeros_like(points)
        for path in paths:
            rows = path[1:]
            p = points[rows]
            offset = .245 * (p[2:] + p[:-2] - 2 * p[1:-1])
            i = np.arange(len(offset))[:, None, None]
            shift[rows[1:-1]] = offset * ease((i + 1) / 5) * ease((len(i) - i) / 4)
        shift[saddles] = 0
        points += shift


def loft(preset):
    """Return one sealed genus-zero mesh with per-corner UVs and semantic groups."""
    if not 0 <= preset < len(PRESETS):
        raise ValueError("preset must be in [0, 80]")
    rails = guides(preset)
    root = root_ring()
    join = np.empty_like(root)
    for indices, rail in zip(CHILDREN, rails):
        join[indices] = section(len(indices), rail[0], 0)
    join[[40, 29]] = join[[6, 17]]
    points = list(root)
    faces, uv, roles = [], [], []

    def add(point):
        points.append(point)
        return len(points) - 1

    def face(indices, coords, role, tile):
        faces.append(indices)
        roles.append(role)
        # Eight islands: four strips, three tip discs and a detachable root cover.
        col, row = tile % 4, tile // 4
        uv.append((np.asarray(coords) * .94 + .03 + [col, row]) / [4, 2])

    def strip(prev, cur, step, steps, role):
        count = len(prev)
        for j in range(count):
            k = (j + 1) % count
            a, b = j / count, (j + 1) / count
            start, end = 1 - (step - 1) / steps, 1 - step / steps
            face([prev[j], prev[k], cur[k], cur[j]],
                 [(a, start), (b, start), (b, end), (a, end)], role, role)

    stem = [list(range(46))]
    for step in range(1, 9):
        t = step / 8
        ring = (1 - t) * root + t * join
        ring[:, 1] += .65 * np.sin(np.pi * t)
        current = []
        for j, point in enumerate(ring):
            if step == 8 and j in (29, 40):
                current.append(current[46 - j])
            else:
                current.append(add(point))
        strip(stem[-1], current, step, 8, 0)
        stem.append(current)

    saddles = [stem[-1][6], stem[-1][17]]
    paths, tips = [], []
    for role, (columns, rail, steps, offset) in enumerate(
        zip(CHILDREN, rails, (17, 22, 16), (.22, .24, -.19)), 1
    ):
        rows = list(np.asarray(stem)[:, columns])
        count = len(columns)
        for step in range(1, steps + 1):
            t = step / steps
            ring = section(count, sample(rail, t), t)
            current = [add(point) for point in ring]
            strip(rows[-1], current, step, steps, role)
            rows.append(current)
        paths.append(np.asarray(rows))
        tip = add(ring.mean(axis=0) + [offset, 0, -.45])
        tips.append(tip)
        for j in range(0, count, 2):
            arc = [j, j + 1, (j + 2) % count]
            theta = np.asarray(arc) * (2 * np.pi / count)
            disc = .5 + .478 * np.column_stack((np.cos(theta), np.sin(theta)))
            face([current[i] for i in arc] + [tip], np.vstack((disc, [.5, .5])), role, role + 3)

    for j in range(22):
        a, b = j / 22, (j + 1) / 22
        face([j + 1, j, 45 - j, 44 - j], [(b, 0), (a, 0), (a, 1), (b, 1)], 4, 7)

    vertices = np.asarray(points)
    fair(vertices, paths, saddles)
    return vertices, np.asarray(faces), np.asarray(uv), np.asarray(roles), saddles, tips

def smooth_ramp(t, radius=.11):
    """Linear centre with C1 quadratic transitions to both plateaus."""
    t = np.clip(t, 0, 1)
    q = np.minimum(t, 1 - t)
    y = np.where(q < radius, .5 * q*q / radius, q - .5 * radius) / (1 - radius)
    return np.where(t < .5, y, 1 - y)


def controls(vertices, faces, roles):
    """Displacements in mm. Opening is for inspection at frame one only."""
    x, _, z = vertices.T
    for role, name, start, end, sign in (
        (1, "Open A", 116, 156, -1),
        (3, "Open B", 108, 148, 1),
    ):
        ids = np.unique(faces[roles == role])
        delta = np.zeros_like(vertices)
        delta[ids, 0] = sign * (19 if role == 1 else 17) * ease((-z[ids] - start) / (end - start))
        yield name, delta

    weight = ease((-z - 92) / 65)[:, None]
    yield "Volume", weight * np.array([0., 6., -.4])
    yield "Sweep", weight * np.array([8., -1.25, .7])
    yield "Length", weight * np.array([0., 1.1, -5.5])

    # The stem's detachable upper rim stays fixed. Local X is lateral and +Y posterior.
    lower = smooth_ramp((-z - 92) / 45)
    for sign, name in ((1, "Guard -X"), (-1, "Guard +X")):
        side = smooth_ramp((71 - sign*x) / 100)
        yield name, (lower * side)[:, None] * [-sign * 2, 6, 8]


def poses():
    """Reproduce the 193-frame lift, reset and two-sided tilt in XYZ degrees."""
    keys = (
        (41, 0, 0, 0), (47, 0, 0, 0), (65, -10, -12, 20),
        (82, -20, -12, 20), (89, -20, -12, 20), (115, -20, 0, 0),
        (141, -20, 12, -20), (148, -20, 12, -20),
        (169, -10, 6, -10), (188, 0, 0, 0), (193, 0, 0, 0),
    )
    for frame in range(1, 42):
        yield frame, (abs(frame - 21) - 20, 0, 0)
    for start, end in zip(keys, keys[1:]):
        for frame in range(start[0] + 1, end[0] + 1):
            t = (frame - start[0]) / (end[0] - start[0])
            w = .5 - .5 * np.cos(np.pi * t)
            yield frame, (1 - w) * np.array(start[1:]) + w * np.array(end[1:])


def guard_expression(sign):
    # Local XYZ axes on the demo pivot are aligned with the world at rest.
    # Keep yaw and roll independent: a counter-turn must not cancel the tilt.
    # A pure lift leaves both guards off.
    return (
        "(.5-.5*cos(min(pi,max(0,(-rx-.035)*15.4))))*"
        f"(.5-.5*cos(min(pi,max(0,(max({sign}*rz,{-sign}*1.65*ry)-.009)*10))))"
    )
