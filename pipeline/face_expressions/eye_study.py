# SPDX-License-Identifier: Apache-2.0
"""Draw on the calibrated portrait, then proof the exact eye tiles without starting Blender."""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from .eye_ink import blank_ink, check_ink
from .landmarks import draw_eye_survey, digest, pixels, read, refresh_colors, verify_calibration, write
from .paint import draw_atlases
from .skin_repair import check_region
from .pose_settings import check_protected

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROFILE = REPO_ROOT / 'templates' / 'face_expressions' / 'profiles' / 'stylized.json'


def chart_panel(im, eye, n):
    bounds = np.asarray(eye["upper"] + eye["lower"] + eye["brow"])
    lo, hi = bounds.min(0), bounds.max(0)
    span = np.ptp(bounds[:,0])
    box = tuple(np.rint(np.r_[np.maximum(0, lo-span*np.array([.16,.12])),
                              np.minimum(1, hi+span*np.array([.16,.16]))]*n).astype(int))
    return tuple(map(int, box))


def registration(portrait, eye, side):
    im = portrait.copy()
    n = im.width
    draw = ImageDraw.Draw(im)
    def points(a):
        return [(round(x*n),round(y*n)) for x,y in a]
    for key, color in [("upper","#4cdee6"),("lower","#ffd462")]:
        draw.line(points(eye[key]), fill=color, width=1)
    for field, colour in (("skin_regions", "#56deb0"), ("cleanup_polygon", "#ff9160")):
        rings = eye.get(field, [])
        if field == "cleanup_polygon":
            rings = [rings]
        for ring in rings:
            if len(ring) >= 3:
                line = points(ring)
                draw.line(line + [line[0]], fill=colour, width=1)
    draw_eye_survey(draw, eye, n)
    art = eye.get("closed_ink", {})
    if art.get("trace"):
        xy = points(art["trace"])
        draw.line(xy, fill="#ed75ba",width=1)
        for i,(x,y) in enumerate(xy):
            draw.ellipse((x-1,y-1,x+1,y+1),fill="#fff7ef")
            if i in (0,len(xy)-1):
                draw.text((x-4,y+3),"T" if i==0 else "N",fill="white",stroke_width=1,stroke_fill="black")
    return im


def cell_on_face(portrait, directory, tag, frame):
    m = read(directory/"atlases.json")[tag]
    w,h = m["tile"]
    x,y,rw,rh = m["rect"]
    n = portrait.width
    x0,y0,x1,y1 = np.rint(np.array([x,y,x+rw,y+rh])*n).astype(int)
    with Image.open(directory/(tag+".png")) as sheet:
        i,j = frame%8,frame//8
        patch = sheet.crop((i*w,j*h,(i+1)*w,(j+1)*h)).resize((x1-x0,y1-y0),Image.Resampling.LANCZOS)
    out = portrait.copy()
    out.alpha_composite(patch,(x0,y0))
    return out


def make_board(portrait, doc, out, tiles=None, previous=None):
    columns = ["Neutral","Trace | T ear -> N nose"] + (["Half","Closed"] if tiles else [])
    if previous:
        columns += ["Previous closed"]
    board = Image.new("RGB",(len(columns)*300,2*197+24),"#262729")
    draw = ImageDraw.Draw(board)
    for i,label in enumerate(columns):
        draw.text((i*300+6,5),label,fill="white")
    for row,side in enumerate(("R","L")):
        e = doc["eyes"][side]
        box = chart_panel(portrait,e,portrait.width)
        views = [portrait,registration(portrait,e,side)]
        if tiles:
            views += [cell_on_face(portrait,tiles,"Blink"+side,i) for i in (32,63)]
        if previous:
            views.append(cell_on_face(portrait,previous,"Blink"+side,63))
        for col,v in enumerate(views):
            tile = v.crop(box)
            tile.thumbnail((296,166),Image.Resampling.LANCZOS)
            board.paste(tile.convert("RGB"),(col*300,24+row*197))
        draw.text((6,24+row*197+168),f"Character {side}   source crop {box} px",fill="white")
    board.save(out)


def compare_tiles(before, after, doc):
    """Report which actual frames and areas changed, without prescribing an art decision."""
    report = {}
    for side in ("L","R"):
        tag = "Blink"+side
        prev, curr = [read(d/"atlases.json")[tag] for d in (before,after)]
        if prev != curr:
            report[tag] = {"same_sampling_rectangle":False}
            continue
        a,b = [pixels(d/(tag+".png")) for d in (before,after)]
        w,h = curr["tile"]
        x0,_,span,_ = curr["rect"]
        art = doc["eyes"][side]["closed_ink"]
        ear,nose = np.asarray(art["trace"])[[0,-1],0]
        xx = x0 + (np.arange(w)+.5)*span/w
        t = (xx-ear)/(nose-ear)
        # Ignore invisible RGB differences in fully transparent texels.
        changed = np.any(a!=b,axis=2) & ((a[:,:,3]>0)|(b[:,:,3]>0))
        def cell(i):
            x,y = i%8*w, i//8*h
            return changed[y:y+h,x:x+w]
        report[tag] = {"same_sampling_rectangle":True, "identical_png":digest(before/(tag+".png"))==digest(after/(tag+".png")),
                       "changed_visible_pixels":{str(i):int(cell(i).sum()) for i in (0,32,63)},
                       "changed_pinned_pixels_at_full_close":int(cell(63)[:,(t>=art["pin_from"]) & (t<=1)].sum())}
    return report


def build_study_parser(ap=None):
    if ap is None:
        ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode",choices=("sheet","proof"))
    ap.add_argument("--prepared",type=Path,required=True)
    ap.add_argument("--landmarks",type=Path)
    ap.add_argument("--profile",type=Path,default=DEFAULT_PROFILE)
    ap.add_argument("--out",type=Path,required=True,help="new directory per drawing revision")
    ap.add_argument("--compare",type=Path,help="previous build or proof with atlases.json and face_landmarks.json")
    return ap


def run_study(a, ap=None):
    def _err(msg):
        if ap is not None:
            _err(msg)
        raise SystemExit(msg)
    cal=read(a.prepared/"calibration.json")
    neutral=a.prepared/"neutral_face.png"
    doc=read(a.landmarks or a.prepared/"face_landmarks.json")
    try:
        im=verify_calibration(cal,neutral)
    except ValueError as exc:
        _err(str(exc))
    if cal["id"]!=doc["calibration_id"]:
        _err("calibration does not match the drawing and portrait")
    if a.compare and read(a.compare/"face_landmarks.json")["calibration_id"]!=cal["id"]:
        _err("comparison uses a different projection")
    p=read(a.profile)
    try:
        check_protected(doc["protected"], cal.get("objects"))
    except ValueError as exc:
        if a.mode == "proof":
            _err(str(exc))
        print("Landmark migration:", exc)
    doc.setdefault("materials", {})
    for part in [*doc["eyes"].values(), doc["mouth"]]:
        part.setdefault("skin_regions", [])
        part.setdefault("cleanup_polygon", [])
        part.setdefault("cleanup_feather", None)
    for side in ("L","R"):
        eye=doc["eyes"][side]
        eye.setdefault("closed_ink",blank_ink(p["style"]))
        if a.mode=="proof":
            try:
                check_region(eye, side)
            except ValueError as exc:
                _err(str(exc))
            errors=check_ink(eye,side,p["gates"],require_review=False,protected=doc["protected"])
            if errors:
                _err(side+" "+str(errors))
    a.out.mkdir(parents=True,exist_ok=False)
    refresh_colors(doc,im)
    write(a.out/"face_landmarks.json",doc)
    portrait=Image.fromarray(im).convert("RGBA")
    if a.mode=="sheet":
        for side,eye in doc["eyes"].items():
            box=chart_panel(portrait,eye,len(im))
            portrait.crop(box).save(a.out/("eye_"+side+".png"))
    errors=[]
    if a.mode=="proof":
        metrics,errors=draw_atlases(im,doc,p,a.out,("BlinkL","BlinkR"))
        write(a.out/"paint_gate.json",dict(metrics=metrics,errors=errors))
        if a.compare:
            write(a.out/"ink_diff.json",compare_tiles(a.compare,a.out,doc))
    make_board(portrait,doc,a.out/"eyes.png",a.out if a.mode=="proof" else None,a.compare)
    print(a.out/"eyes.png")
    if errors:
        if ap is not None:
            ap.exit(2,"Paint gate: "+str(errors))
        raise SystemExit("Paint gate: "+str(errors))
    return 0


def main(argv=None):
    ap = build_study_parser()
    a = ap.parse_args(argv)
    return run_study(a, ap)


if __name__=="__main__":
    raise SystemExit(main())
