# SPDX-License-Identifier: Apache-2.0
"""Host-side orthographic skin measurements and clamped thin-plate lid solve."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy import ndimage as nd, sparse
from scipy.sparse.linalg import spsolve
from .pose_settings import lid_parameters, resolve_rig, signed_distance
from .lid_geometry import amplitude, lid_dome, smootherstep


def thin_plate(z, free, stiffness_pixels):
    free = free.copy()
    free[[0,-1],:] = False
    free[:,[0,-1]] = False
    if not free.any():
        return z.copy()
    def lap(n):
        return sparse.diags([-np.ones(n-1),2*np.ones(n),-np.ones(n-1)],[-1,0,1],format='csr')
    L = sparse.kronsum(lap(z.shape[1]),lap(z.shape[0]),format='csr')
    Q = L + stiffness_pixels**2*(L@L)
    cells = np.flatnonzero(free)
    result = z.ravel().copy()
    result[cells] = 0
    result[cells] = spsolve(Q[cells][:,cells],-(Q@result)[cells])
    return result.reshape(z.shape)


def relief(z, radius):
    return z-nd.median_filter(z,size=2*radius+1,mode='nearest')


def fit_eye(depth, eye, side, rig, protected=(), object_name=None):
    geom = eye.get('geometry',{})
    cfg = lid_parameters(rig,geom)
    n = len(depth)
    upper,lower,brow = (np.asarray(eye[k]) for k in ('upper','lower','brow'))
    lids = np.vstack((upper,lower))
    width,height = np.ptp(lids,axis=0)
    cx,cy = (lids.min(0)+lids.max(0))/2
    apron = width*cfg['lid_apron_eye_width']
    # A per-eye legacy feather can further restrict the exterior width.
    if 'edge_feather_eye_width' in geom:
        apron = min(apron,width*geom['edge_feather_eye_width'])
    swatches = geom.get('depth_regions',eye['skin_regions'])
    controls = np.vstack([lids,brow,eye['cleanup_polygon'],geom.get('deform_polygon', lids),*swatches])
    lo = np.maximum(0,np.floor((controls.min(0)-width-apron)*n).astype(int))
    hi = np.minimum(n,np.ceil((controls.max(0)+width+apron)*n).astype(int))
    xs,ys = [(np.arange(a,b)+.5)/n for a,b in zip(lo,hi)]
    X,Y = np.meshgrid(xs,ys)
    measured = depth[lo[1]:hi[1],lo[0]:hi[0]]
    valid = np.isfinite(measured)
    ring = eye['upper']+eye['lower'][::-1]
    interior = signed_distance(X,Y,ring)
    distance = signed_distance(X,Y,eye['cleanup_polygon'])
    if not np.any(valid&(interior>=0)):
        raise ValueError('No neutral eye surface in the calibrated aperture: '+side)
    z = measured[tuple(nd.distance_transform_edt(~valid,return_distances=False,return_indices=True))]
    skin = np.zeros(z.shape,bool)
    for poly in swatches:
        skin |= signed_distance(X,Y,poly)>=0
    skin &= valid & (distance<0)
    for item in protected:
        skin &= signed_distance(X,Y,item['polygon'])<0
    if 'depth_regions' in geom:
        sy,sx = np.nonzero(skin)
        if len(sx)<3 or np.linalg.matrix_rank(np.column_stack((sx,sy,np.ones(len(sx)))))<3:
            raise ValueError('Insufficient visible skin in eye.geometry.depth_regions: '+side)
    fixed = np.zeros_like(valid)
    for poly in geom.get('fixed_regions',[]):
        fixed |= signed_distance(X,Y,poly)>=0
    for item in protected:
        if item['geometry']=='freeze' and ('objects' not in item or object_name in item['objects']):
            fixed |= signed_distance(X,Y,item['polygon'])>=0
    if 'deform_polygon' in geom:
        fixed |= signed_distance(X,Y,geom['deform_polygon'])<=0
    pixel = 1/n
    inside = (distance>=0)&valid&~fixed
    free = valid & ~fixed
    if 'deform_polygon' not in geom:
        free &= distance>=-apron
    if 'depth_regions' in geom:
        free &= ~skin
    stiffness = cfg['lid_stiffness_eye_width']*width*n
    provisional = thin_plate(z,free,stiffness)
    # Read brow ridge height near its measured landmark. The cheek crest and
    # lateral normal turning point come from the neutral skin extension, which
    # excludes lash spikes when locating the surrounding anatomical features.
    filtered = nd.gaussian_filter(provisional,max(1.,cfg['lash_filter_eye_width']*width*n/2))
    gx = np.gradient(filtered,pixel,axis=1)
    top = np.interp(xs,*upper.T)
    bottom = np.interp(xs,*lower.T)
    brow_y = np.interp(xs,*brow.T)
    gap = np.maximum(top-brow_y,pixel)
    band = (Y>=brow_y-gap/2)&(Y<=brow_y+gap/2)&valid
    crest = np.where(band.any(0),ys[np.argmax(np.where(band,filtered,-np.inf),axis=0)],brow_y)
    cheek_band = (Y>=bottom)&(distance<0)&valid&(Y<=controls[:,1].max()+height)
    cheek = np.where(cheek_band.any(0),ys[np.argmax(np.where(cheek_band,filtered,-np.inf),axis=0)],ys[-1])
    sign = 1 if side=='L' else -1
    canthus = cx+sign*width/2
    outward = sign*(X-canthus)
    turns = (outward>=0)&(-sign*gx>=1)&valid
    turn_dist = np.min(np.where(turns,outward,np.inf),axis=1)
    # For the 29-degree skin outline, maximize outward projected X on neutral
    # skin in each scanline. Rear layers at a fixed X cannot exceed its front ray.
    theta = np.deg2rad(29.)
    projection = sign*X*np.cos(theta)+z*np.sin(theta)
    skin_side = (distance<0)&valid&(outward>=0)
    edge = np.max(np.where(skin_side,projection,-np.inf),axis=1)
    separation = np.minimum.reduce([Y-crest,cheek-Y,
        turn_dist[:,None]-outward,edge[:,None]-projection])
    clearance = smootherstep((separation-pixel)/max(apron,pixel))*valid
    free &= (inside|(clearance>0))
    fair = thin_plate(z,free,stiffness)
    radius = max(1,int(round(cfg['lash_filter_eye_width']*width*n)))
    hp = relief(z,radius)
    u = np.interp(X,*upper.T)
    l = np.interp(X,*lower.T)
    # Fixed neutral footprint, also used for evaluated-pose QA.
    lash = inside & ((abs(Y-u)<.65*height)|(abs(Y-l)<.30*height))
    observed = hp[lash]
    noise = hp[skin & ~fixed]
    noise_floor = 0. if not noise.size else 4*np.median(abs(noise-np.median(noise)))
    threshold = max(cfg['lash_detection_eye_width']*width,noise_floor,np.finfo(float).eps)
    peak = float(np.percentile(observed,99.5)) if observed.size else 0.
    sculpted = peak>threshold
    tips = lash & (hp>=np.percentile(observed,95)) if observed.size else lash
    # Explicitly reliable upper skin samples may remain within the cleanup area.
    anchor_window = 2*max(1,int(round(cfg['lash_filter_eye_width']*width*n/4)))+1
    clean = nd.maximum_filter(abs(hp),size=anchor_window)<=cfg['lid_clean_relief_eye_width']*width
    clean &= nd.maximum_filter(abs(z-fair),size=anchor_window)<=cfg['lid_clean_depth_eye_width']*width
    anchor = clean & (Y<u) & (-interior>apron) & (distance<apron) & (abs(X-cx)<width/2)
    upper_fit = thin_plate(z,free&~anchor,stiffness)
    fair += smootherstep((u+.45*(l-u)-Y)/np.maximum(.4*(l-u),pixel))*(upper_fit-fair)
    # A half-pixel front-depth uncertainty in the local tangent plane with a
    # raster precision floor. Keep it local even next to a discontinuous lash.
    gy,gx = np.gradient(filtered,pixel)
    sampling = pixel*np.sqrt(1+gx**2+gy**2)
    recovery = np.zeros_like(z)
    if sculpted:
        protruding = lash & (hp>threshold)
        # Within a measured lash's footprint, a fold can lie below the plate
        # as well as below the frontmost ray. Estimate its reach in chart units
        # from this eye's protrusion and taper it onto surrounding clean skin.
        reach = max(peak,threshold)
        distance_to_relief = nd.distance_transform_edt(~protruding)*pixel
        influence = smootherstep(1.-distance_to_relief/reach)
        recovery = np.maximum(z-fair,0.) + reach*influence
    else:
        fair = z + smootherstep(interior/(height/2))*(fair-z)
    U,V = (X-cx)/width,(cy-Y)/height
    center = (interior>0)&(abs(U)<.22)&valid
    brow_band = (abs(U)<.22)&(V>.55)&(V<1.02)&valid
    drop = ((np.percentile(z[brow_band],80)-np.median(z[center]))/width
            if brow_band.any() and center.any() else 0.)
    amp = amplitude(V,height/width,drop)
    dome = lid_dome(interior/width,height/width)
    # Normalize a filtered amplitude inside the rim, then restore exact C2
    # support analytically at every vertex (including after virtual relaxation).
    num = nd.gaussian_filter(dome*amp,.0375*width*n)
    den = nd.gaussian_filter(dome,.0375*width*n)
    # With no authored stroke cap, use the measured endpoint excursion of
    # the visible surface plus the largest supported prior displacement.
    stroke = abs(fair-z)+abs(dome*amp)*width*cfg['lid_prior_scale']+sampling
    measured_limit = float(stroke[free].max()/width) if free.any() else 0.
    return dict(measured_depth_limit=measured_limit,x=xs,y=ys,front=z,fair=fair,clearance=clearance,valid=valid,
        recovery_depth=recovery,sampling_depth=sampling,width=width,height=height,apron=apron,
        amplitude=np.divide(num,den,out=np.zeros_like(num),where=den>0),
        smooth_residual=nd.gaussian_filter(dome*amp,.085*width*n),prior_scale=cfg['lid_prior_scale'],
        relief_threshold=threshold/width,neutral_relief_W=peak/width,sculpted=sculpted,
        tips=tips,radius=radius,crest=crest,cheek=cheek,turn_x=canthus+sign*turn_dist)


def main(folder):
    job = json.loads((folder/'lid_request.json').read_text(encoding='utf8'))
    depth = np.load(folder/'neutral_depth.npy')
    doc = job['landmarks']
    rig = resolve_rig(job['profile']['rig'],doc.get('rig_overrides',{}))
    for i,name in enumerate(job['calibration']['objects']):
        for side,eye in doc['eyes'].items():
            values = fit_eye(depth,eye,side,rig,doc['protected'],name)
            np.savez_compressed(folder/f'lid_{i}_{side}.npz',**values)


if __name__=='__main__':
    main(Path(sys.argv[1]))

