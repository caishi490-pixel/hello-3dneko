# SPDX-License-Identifier: Apache-2.0
"""Shared chart-space column selection for ink preflight, raster and decoded motion."""
import numpy as np


CENTRAL_RANGE = (.38, .64)
FALLBACK_RANGE = (.15, .85)


def observation_range(eye):
    if "audit_x_range" not in eye:
        return CENTRAL_RANGE, "central_default"
    v = eye["audit_x_range"]
    if (not isinstance(v, (tuple, list)) or len(v) != 2
            or any(type(x) not in (float, int) for x in v) or not 0 <= v[0] < v[1] <= 1):
        raise ValueError("audit_x_range must be [t0, t1], 0 <= t0 < t1 <= 1")
    return tuple(v), "manual_x_range"


def observe_columns(eye, t, eligible, occluded, measured):
    bounds, source = observation_range(eye)
    def candidates(interval):
        return eligible & (t >= interval[0]) & (t <= interval[1])
    region = candidates(bounds)
    minimum = max(3, int(np.ceil(np.count_nonzero(region)*.20)))
    valid = measured & ~occluded
    good = np.count_nonzero(region & valid)
    lost = np.count_nonzero(region & occluded)
    if source == "central_default" and good < minimum <= good + lost:
        bounds, source = FALLBACK_RANGE, "unoccluded_fallback"
        region = candidates(bounds)
    selected = np.flatnonzero(region & valid)
    return selected, dict(x_range=list(bounds), source=source, columns=len(selected),
                          selected_x_span=[float(t[selected[0]]), float(t[selected[-1]])] if len(selected) else [],
                          available_columns=int(region.sum()), min_columns=minimum,
                          occluded_columns=int((region & occluded).sum()))


def deprecated_eye_fields(eye):
    old = [key for key in ("cover_upper", "cover_lower") if key in eye]
    return (["Deprecated " + ", ".join(old) + ": ignored; use cleanup_polygon."] if old else [])
