# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify evaluated blink poses against fixed neutral rays, anatomy and seam pairs."""
import numpy as np
from install import depth_map, projected
from pipeline.face_expressions.lid_surface import seam_measurement
from pipeline.face_expressions.pose_settings import number, signed_distance


def skin_triangles(obj, xyz, eyes):
    obj.data.calc_loop_triangles()
    tri = np.empty(len(obj.data.loop_triangles)*3,dtype=np.int32)
    obj.data.loop_triangles.foreach_get("vertices",tri)
    tri = tri.reshape(-1,3)
    skin = np.ones(len(xyz),bool)
    for eye in eyes.values():
        ring = eye['cleanup_polygon']
        low,high = np.min(ring,axis=0),np.max(ring,axis=0)
        ids = np.flatnonzero(np.all((xyz[:,:2]>=low)&(xyz[:,:2]<=high),axis=1))
        skin[ids] &= signed_distance(xyz[ids,0],xyz[ids,1],ring)<0
    return tri[skin[tri].all(axis=1)]


def outline(xyz, tri, ys):
    """Projected extrema of actual triangle/plane intersections at ±29 degrees."""
    ymin = xyz[tri,1].min(axis=1)
    ymax = xyz[tri,1].max(axis=1)
    angle = np.deg2rad(29.)
    result = np.full((len(ys),2,2),np.nan)
    for row,y in enumerate(ys):
        cut = tri[(ymin<=y)&(ymax>y)]
        if not len(cut):
            continue
        a,b = cut.ravel(),np.roll(cut,-1,axis=1).ravel()
        crosses = (xyz[a,1]>y)!=(xyz[b,1]>y)
        p,q = xyz[a[crosses]],xyz[b[crosses]]
        pts = p+((y-p[:,1])/(q[:,1]-p[:,1]))[:,None]*(q-p)
        for i,sign in enumerate((-1,1)):
            x = pts[:,0]*np.cos(angle)+sign*pts[:,2]*np.sin(angle)
            result[row,i] = (x.min(),x.max())
    return result


def lash_relief(depth, field):
    n = len(depth)
    j,i = np.nonzero(field['tips'])
    if not len(i):
        return None
    ix = np.rint(field['x'][i]*n-.5).astype(int)
    iy = np.rint(field['y'][j]*n-.5).astype(int)
    r = int(field['radius'])
    steps = np.arange(-r,r+1)
    values = []
    for subset in np.array_split(np.arange(len(ix)),max(1,int(np.ceil(len(ix)/128)))):
        x,y = ix[subset],iy[subset]
        patch = depth[np.clip(y[:,None,None]+steps[None,:,None],0,n-1),
                      np.clip(x[:,None,None]+steps[None,None,:],0,n-1)]
        values.extend(depth[y,x]-np.nanmedian(patch,axis=(1,2)))
    return np.maximum(values,0)/float(field['width'])


class BlinkAudit:
    def __init__(self, job, folder, objects, neutral, pairs):
        self.chart = np.asarray(job['calibration']['world_to_chart'])
        self.eyes = job['landmarks']['eyes']
        self.objects = objects
        self.neutral = neutral
        self.pairs = pairs
        self.n = max(job['profile'].get('depth_resolution',256),job['landmarks']['projection']['resolution'])
        gates = job['profile']['gates']
        self.lash_limit = number(gates.get('max_lash_residual_eye_width',.02),'max_lash_residual_eye_width')
        self.skin_limit = number(gates.get('max_outer_skin_motion_eye_width',.005),'max_outer_skin_motion_eye_width')
        self.outline_limit = number(gates.get('max_skin_outline_eye_width',self.skin_limit),'max_skin_outline_eye_width')
        self.width = min(np.ptp(np.asarray(e['upper'])[:,0]) for e in self.eyes.values())
        self.ys = np.linspace(min(np.min(np.asarray(e['brow'])[:,1]) for e in self.eyes.values()),
                              max(np.max(np.asarray(e['lower'])[:,1]) for e in self.eyes.values()),101)
        self.tris = [skin_triangles(o,p,self.eyes) for o,p in zip(objects,neutral)]
        self.ref_outline = self.contour(neutral)
        self.fields = {}
        self.freeze_groups = []
        names = {o.name for o in objects}
        for item in job['landmarks']['protected']:
            scoped = set(item.get('objects', ()))
            if item['geometry']=='freeze' and scoped and scoped < names:
                self.freeze_groups.append((scoped,item['polygon']))
        self.freeze_feather = job['profile']['rig'].get('protected_feather_eye_width',.12)
        self.regions = []
        for i,(obj,p) in enumerate(zip(objects,neutral)):
            regions = {}
            for side,e in self.eyes.items():
                with np.load(folder/f'lid_{i}_{side}.npz') as data:
                    f = dict(data)
                # Surface rays see the combined meshes; audit them once on the head.
                if obj.name==job['calibration']['head']:
                    self.fields[side] = f
                x,y,z = p.T
                xs,ys = f['x'],f['y']
                corner = np.asarray(e['upper'])[[0,-1],0]
                outward = 1 if side=='L' else -1
                lo,hi = np.min(e['cleanup_polygon'],axis=0),np.max(e['cleanup_polygon'],axis=0)
                ids = np.flatnonzero((x>=xs[0])&(x<=xs[-1])&(y>=ys[0])&(y<=ys[-1])
                                     &(outward*(x-corner.mean())>=-f['width']/2))
                skin = signed_distance(x[ids],y[ids],e['cleanup_polygon'])<0
                j = np.clip(np.rint((y[ids]-ys[0])*self.n).astype(int),0,len(ys)-1)
                k = np.clip(np.rint((x[ids]-xs[0])*self.n).astype(int),0,len(xs)-1)
                skin &= f['valid'][j,k] & (abs(z[ids]-f['front'][j,k])<=2*f['sampling_depth'][j,k])
                across = (x[ids]>=lo[0])&(x[ids]<=hi[0])
                for region,mask in [('brow',across&(y[ids]<=f['crest'][k])),
                                    ('cheek',across&(y[ids]>=f['cheek'][k])),
                                    ('temple',(y[ids]>=lo[1])&(y[ids]<=hi[1])&(outward*(x[ids]-f['turn_x'][j])>=0))]:
                    regions[side+'_'+region] = (ids[mask&skin],float(f['width']))
            self.regions.append(regions)

    def contour(self, points):
        arr = np.stack([outline(p,t,self.ys) for p,t in zip(points,self.tris)])
        return np.stack([np.nanmin(arr[:,:,:,0],axis=0),np.nanmax(arr[:,:,:,1],axis=0)],axis=-1)

    def measure(self):
        posed = [projected(o,self.chart) for o in self.objects]
        layers = []
        if self.freeze_groups:
            layers = [depth_map([o],[p],self.n) for o,p in zip(self.objects,posed)]
            depth = np.fmax.reduce(layers)
        else:
            depth = depth_map(self.objects,posed,self.n)
        outline_pose = self.contour(posed)
        delta_outline = abs(outline_pose-self.ref_outline)/self.width
        errors = []
        if not np.array_equal(np.isfinite(self.ref_outline),np.isfinite(outline_pose)):
            errors.append('skin silhouette lost a neutral section')
        outline_max = float(np.nanmax(delta_outline)) if np.isfinite(delta_outline).any() else None
        if outline_max is None or outline_max>self.outline_limit:
            errors.append('29-degree skin silhouette exceeds limit')
        result = dict(skin_outline_29_max_W=outline_max,objects={},eyes={})
        for side,f in self.fields.items():
            values = lash_relief(depth,f)
            composite_max = (float(np.nanmax(values)) if values is not None and
                             np.isfinite(values).any() else None)
            overlap = 0
            if layers and values is not None:
                # Remove only the authored part of each frozen object's depth
                # layer. A nearer unfrozen surface still wins the same ray.
                x,y = np.meshgrid(f['x'],f['y'])
                start_x,start_y = (int(round(axis[0]*self.n-.5)) for axis in (f['x'],f['y']))
                roi = np.s_[start_y:start_y+len(f['y']),start_x:start_x+len(f['x'])]
                visible = np.full_like(x,np.nan)
                for obj,layer in zip(self.objects,layers):
                    part = layer[roi].copy()
                    for names,ring in self.freeze_groups:
                        if obj.name in names:
                            part[signed_distance(x,y,ring)>=-self.freeze_feather*f['width']] = np.nan
                    visible = np.fmax(visible,part)
                target = depth.copy()
                target[roi] = np.where(np.isfinite(visible),visible,depth[roi])
                underlying = lash_relief(target,f)
                overlap = int(np.sum(~np.isclose(underlying,values,atol=0,rtol=0,equal_nan=True)))
                values = underlying
            finite = values is not None and np.isfinite(values).all()
            peak = float(np.max(values)) if finite else None
            sculpted = bool(f['sculpted'])
            result['eyes'][side] = dict(sculpted=sculpted,neutral_relief_W=float(f['neutral_relief_W']),
                composite_residual_max_W=composite_max,accessory_adjusted_rays=overlap,
                threshold_W=float(f['relief_threshold']),tip_rays=0 if values is None else len(values),
                residual_p95_W=float(np.percentile(values,95)) if finite else None,residual_max_W=peak)
            if sculpted and (peak is None or peak>=self.lash_limit):
                errors.append(side+' evaluated lash residual exceeds limit or rays are missing')
        for obj,p,q,pairs,regions in zip(self.objects,self.neutral,posed,self.pairs,self.regions):
            delta = q-p
            seam = seam_measurement(p,delta,pairs)
            precision = 8*np.finfo(np.float32).eps*max(np.ptp(p,axis=0))
            if seam['vertex_pairs'] and max(seam['max_added_gap'],seam['max_delta_difference'])>precision:
                errors.append(obj.name+' evaluated blink opens a paired seam')
            skin = {}
            for label,(ids,w) in regions.items():
                peak = float(np.linalg.norm(delta[ids],axis=1).max()/w) if len(ids) else None
                skin[label] = dict(vertices=len(ids),max_W=peak,
                    max_xy_W=float(np.linalg.norm(delta[ids,:2],axis=1).max()/w) if len(ids) else None,
                    max_abs_z_W=float(abs(delta[ids,2]).max()/w) if len(ids) else None)
                if peak is not None and peak>self.skin_limit:
                    errors.append(obj.name+' '+label+' skin displacement exceeds limit')
            result['objects'][obj.name] = dict(seam=seam,peripheral_skin=skin)
        return result,errors

