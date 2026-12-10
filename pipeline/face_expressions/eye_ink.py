# SPDX-License-Identifier: Apache-2.0
"""Per-eye authored ink. The trace runs from the ear toward the tear duct."""
from .pose_settings import signed_distance
from .eye_observation import observation_range, observe_columns
import cv2
import numpy as np


def blank_ink(style):
    return dict(trace=[], half_width=[], lashes=[], length=1.0,
                pin_from=style["preserve_inner_from"], thickness=1.0,
                reviewed=False, trace_note="")


def check_ink(eye, side, gates, require_review=True, protected=()):
    """Reject malformed, reversed or misplaced art before rasterizing it."""
    art = eye.get("closed_ink")
    if not isinstance(art, dict):
        return ["missing closed_ink; use run_pipeline.py face-expressions study sheet"]
    errors = []
    try:
        def pairs(name, minimum):
            a = np.asarray(art[name], dtype=float)
            if a.ndim != 2 or a.shape[1] != 2 or len(a) < minimum or not np.isfinite(a).all():
                raise ValueError(name + ": incomplete point list")
            return a

        trace = pairs("trace", gates["min_curve_points"])
        x, y = trace.T
        u, l = (np.asarray(eye[k]) for k in ("upper", "lower"))
        width = np.ptp(u[:, 0])
        if not np.all((trace >= 0) & (trace <= 1)):
            errors.append("trace outside chart")
        ordered = np.diff(x) * (1 if side == "R" else -1)
        if not np.all(ordered > 0):
            errors.append("trace must run temporal to nasal")
        for endpoint, corner in zip(x[[0,-1]], u[[0,-1] if side == "R" else [-1,0], 0]):
            if abs(endpoint-corner) > width * gates.get("ink_corner_margin", .23):
                errors.append("trace endpoint too far from its own corner")
        bounds, source = observation_range(eye)
        t = np.linspace(*bounds, 257) if source == "manual_x_range" else np.linspace(0, 1, 257)
        xs = u[0,0] + width*t
        line = np.interp(xs, x if side=="R" else x[::-1], y if side=="R" else y[::-1])
        top, bottom = np.interp(xs, *u.T), np.interp(xs, *l.T)
        occluded = np.zeros(t.shape, dtype=bool)
        for item in protected:
            poly = item["polygon"]
            # A vertical eye segment is occluded when an endpoint lies inside the
            # polygon or an edge crosses the segment, including thin strands.
            occluded |= signed_distance(xs, top, poly) >= 0
            for (ax, ay), (bx, by) in zip(poly, poly[1:]+poly[:1]):
                if ax == bx:
                    occluded |= (xs == ax) & (top <= max(ay, by)) & (bottom >= min(ay, by))
                else:
                    edge_y = ay + (by-ay)*(xs-ax)/(bx-ax)
                    occluded |= ((xs >= min(ax,bx)) & (xs <= max(ax,bx))
                                 & (top <= edge_y) & (edge_y <= bottom))
        valid = (bottom > top) & (xs >= x.min()) & (xs <= x.max())
        cols, info = observe_columns(eye, t, bottom > top, occluded, valid)
        # A covered guide cannot predict the PNG measurement. Let the paint gate
        # record the selected interval, zero usable columns and the actual failure.
        if len(cols) >= info["min_columns"]:
            contact = np.median(((line-top)/np.maximum(bottom-top, 1e-8))[cols])
            low, high = gates["closed_contact_range"]
            if not low <= contact <= high:
                errors.append("authored contact outside configured range in selected columns")
        wh = pairs("half_width", 3)
        if (wh[0,0] != 0 or wh[-1,0] != 1 or not np.all(np.diff(wh[:,0])>0)
                or np.any(wh[:,1]<0) or not 0 < wh[:,1].max() <= .5):
            errors.append("half_width needs positive ink and ordered fractions from 0 to 1")
        if max(wh[0,1],wh[-1,1]) >= wh[:,1].max():
            errors.append("stroke ends must taper")
        pin, length, scale = [float(art[k]) for k in ("pin_from","length","thickness")]
        # The derivative of smoothstep has a maximum of 1.5. Avoid folded tips.
        if not (0 < pin <= 1 and 0 < length <= 1 and (1-length)*1.5 < pin and 0 < scale <= 8):
            errors.append("invalid temporal trim, fixed boundary or thickness")
        if not isinstance(art["lashes"], list):
            raise ValueError("lashes must be a list")
        for lash in art["lashes"]:
            root, tip, rise, breadth = [float(lash[k]) for k in ("root","tip","rise","breadth")]
            if not (0 <= root <= 1 and -.35 <= tip <= 1.35 and -2 <= rise <= 2
                    and rise != 0 and 0 < breadth <= 1):
                errors.append("invalid lash root/tip/rise/breadth")
        if require_review and (art.get("reviewed") is not True or not str(art.get("trace_note","")).strip()):
            errors.append("missing individual drawing review")
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        errors.append(str(exc))
    return errors


def hermite(t, knots, values):
    """Shape-preserving cubic interpolation through the actual marked knots."""
    delta = np.diff(knots)
    sec = np.diff(values) / delta
    a,b = sec[:-1],sec[1:]
    inner = np.zeros_like(a)
    ok = a*b > 0
    inner[ok] = 2*a[ok]*b[ok]/(a[ok]+b[ok])
    slopes = np.r_[sec[0],inner,sec[-1]]
    j = np.clip(np.searchsorted(knots,t,side="right")-1,0,len(delta)-1)
    v = np.clip((t-knots[j])/delta[j],0,1)
    return ((1+2*v)*(1-v)**2*values[j]+v*(1-v)**2*delta[j]*slopes[j]
            +v*v*(3-2*v)*values[j+1]+v*v*(v-1)*delta[j]*slopes[j+1])


def bezier(points):
    a,b,c,d = np.asarray(points)
    t = np.linspace(0,1,30)[:,None]
    return (1-t)**3*a + 3*t*(1-t)**2*b + 3*t*t*(1-t)*c + t**3*d


class EyeInk:
    def __init__(self, art, eye_width, eye_height):
        self.art = art
        x,y = np.asarray(art["trace"]).T
        self.x0, self.dx = x[0], x[-1]-x[0]
        self.knots, self.y = (x-x[0])/self.dx, y
        self.eye_height = eye_height
        self.wknots, widths = np.asarray(art["half_width"]).T
        self.radii = widths * eye_width * art["thickness"]
        t = np.linspace(0,1,257)
        rad = self.radius(t)
        self.polygons = [(np.r_[t,t[::-1]], np.r_[-rad,rad[::-1]])]
        for lash in art["lashes"]:
            root, tip, rise, breadth = (lash[k] for k in ("root","tip","rise","breadth"))
            h = rise*eye_height*art["thickness"]
            sign = np.sign(h)
            a,b = root+breadth*.5,root-breadth*.5
            end = [tip,h+sign*self.radius(tip)*.65]
            edge_a = bezier([[a,sign*self.radius(a)*.3],[root,h*.5],
                             [tip+(root-tip)*.18,end[1]-h*.17],end])
            edge_b = bezier([end,[tip+(root-tip)*.36,end[1]-h*.07],
                             [b,h*.30],[b,sign*self.radius(b)*.30]])
            self.polygons.append(np.vstack([edge_a,edge_b]).T)

    def radius(self,t):
        return hermite(t,self.wknots,self.radii)

    def center(self,x):
        return hermite((x-self.x0)/self.dx,self.knots,self.y)

    def shift(self,t,amount):
        q = np.clip(t/self.art["pin_from"],0,1)
        return t + (1-self.art["length"])*amount*(1-q*q*(3-2*q))

    def outlines(self, amount):
        for ts, offsets in self.polygons:
            x = self.x0+self.dx*self.shift(ts,amount)
            yield np.column_stack([x,self.center(x)+offsets])

    def raster(self,lo,hi,w,h,amount,chart_x,travel):
        ss = 3
        mask = np.zeros((h*ss,w*ss),np.uint8)
        for xy in self.outlines(amount):
            xy[:,1] += np.interp(xy[:,0],chart_x,travel)
            ij = ((xy-lo)/(hi-lo)*[w*ss,h*ss]-.5).round().astype("int32")
            cv2.fillPoly(mask,[ij],255)
        return cv2.resize(mask,(w,h),interpolation=cv2.INTER_AREA).astype("f")/255
