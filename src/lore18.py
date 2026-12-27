"""Alternative sculpt for the K5 0.18.0-preview.1 Tyrant. Run on a separate stage.
Changes only WHM geometry. New surfaces sample existing K5 materials.
"""
from pathlib import Path
import argparse
import hashlib
from living15 import Tissue
from apex18 import warp, CARAPACE, ARMOR, MEAT, EYE, LAYERS, HOSTS
import remesh15 as whm

SHADOW = (230,312,236,306,2)
RED = (302,295,352,281,5)
FIELDS = ("positions","normals","uv","indices","weights")


def keep(m, count):
    """The cut must separate complete islands added after the original mesh."""
    assert len(m.materials)==1
    mask=m.faces<count
    assert (mask.all(axis=1)==mask.any(axis=1)).all()
    m.materials[0].faces=m.faces[mask.all(axis=1)]
    for attr in FIELDS:
        setattr(m,attr,getattr(m,attr)[:count].copy())


def sweep(t,side,bone,points,r,chart,aspect=.8,n=9):
    t.sweep([(-.118+side*x,y,z) for x,y,z in points],r,chart,aspect,n,bone,flutes=.025)


def skull(model,space):
    # Drop both generations of added mandibles. Retain the moving jaw, teeth,
    # tongue and single blade from the original rigged head.
    m=next(q for q in model.meshes if q.name=="basehead")
    assert len(m.positions)==2709
    keep(m,1095)
    t=Tissue(model,m.name,space)
    for s in (-1,1):
        def arc(a,b,c,r,chart,aspect=.8,bone="headbone07"):
            sweep(t,s,bone,(a,b,c),r,chart,aspect)
        # Cheek follows the contour of the skull. Three recessed dark slits
        # along each side, well behind the line of the teeth.
        arc((.12,4.087,1.012),(.328,4.18,.708),(.259,4.263,.188),
            [.022,.052,.067,.077,.081,.082,.071,.047,.021],MEAT,1.23)
        for j in range(3):
            z=.763-.132*j
            x=.277+.014*j
            y=4.048+.025*j
            arc((x,y-.025,z), (x+.066,y+.068,z+.017), (x+.009,y+.141,z-.023),
                [.014,.031,.038,.036,.023],SHADOW,.75)
        arc((.061,4.2,1.074),(.243,4.251,1.109),(.328,4.36,.588),
            [.034,.054,.06,.053,.04,.021],ARMOR,.76)
        arc((.08,4.164,1.069),(.186,4.18,1.113),(.268,4.225,.967),
            [.015,.026,.027,.02,.014],EYE,.70)
        # Small overlapping plates sweep back below the existing cranial blade.
        for j in range(4):
            z=1.032-.174*j
            y=4.304+.032*j
            arc((.043,y,z+.065),(.225,y+.161,z-.066),(.267+j*.016,y+.025,z-.242),
                [.027,.062,.087,.089,.075,.054,.033,.011],CARAPACE,.7,"headbone05")
        # The source jaw already includes animated teeth and a tongue.
    t.commit()


def thorax(model,space):
    # Remove the fans above the neck, keep the open dorsal chimneys separate.
    m=next(m for m in model.meshes if m.name=="basebody")
    assert len(m.positions)==5254
    keep(m,HOSTS[m.name])
    t=Tissue(model,m.name,space)
    for s in (-1,1):
        def arch(a,b,c,r,chart,aspect):
            sweep(t,s,"bodybone01",(a,b,c),r,chart,aspect)
        arch((.63,4.433,-.05),(1.142,4.501,.289),(1.438,4.884,.055),
             [.098,.155,.171,.156,.118,.074,.036],ARMOR,.57)
        for i in range(3):
            y=4.412+.128*i
            z=.103-.088*i
            arch((.039,y+.342,z),(.39,y+.221,z+.121),(.74,y+.045,z-.108),
                 [.034,.073,.087,.078,.061,.041,.018],CARAPACE,.72)
        for i,(y,z) in enumerate(((3.014,.365),(3.212,.476),(3.406,.548))):
            arch((.019,y-.02,z-.044),(.264,y+.024,z+.157),(.49+.049*i,y+.268,z-.191),
                 [.033,.051,.056,.053,.032],RED,.77)
            arch((.017,y-.015,z),(.083,y-.013,z+.069),(.167,y+.022,z+.062),
                 [.029,.053,.056,.043,.02],ARMOR,.8)
    t.commit()


def blades(model):
    for name in ("sthl","sthr","stll","stlr"):
        m=next(q for q in model.meshes if q.name==name)
        count=HOSTS[name]
        assert len(m.positions)==count+177
        # Keep a continuous cutting line. The existing weapon already has
        # its own hooks above the elbow and a long ivory point.
        keep(m,count)


def organs(model,space):
    for m in model.meshes:
        if m.name not in LAYERS:continue
        bone=m.palette[0][0]
        assert bone==("headbone05" if m.name=="k5rage" else "bodybone01")
        keep(m,0)
        t=Tissue(model,m.name,space)
        for s in (-1,1):
            def arc(a,b,c,r,chart,aspect=.8):
                sweep(t,s,bone,(a,b,c),r,chart,aspect)
            if m.name=="k5rage":
                # A continuous ribbed blade root instead of free antlers.
                for j in range(3):
                    z=1.12-.211*j
                    y=4.395+.035*j
                    arc((.022,y,z+.01),(.208,y+.347,z-.19),(.316,y+.228,z-.47),
                        [.042,.089,.117,.127,.121,.092,.057,.024],ARMOR,.67)
            elif m.name=="k5plate":
                for j in range(3):
                    x=.842+.086*j
                    y=4.178+.146*j
                    arc((x-.246,y+.093,.122),(x+.262,y+.287,.397),(x+.561,y-.057,.072),
                        [.047,.119,.152,.172,.143,.095,.044],CARAPACE,.87)
            elif m.name=="k5leap":
                # Slide rear guards along the carapace, clear of the vents.
                for j in range(3):
                    x=.963-.038*j
                    y=4.18+.167*j
                    arc((x-.165,y,-.619),(x+.43,y+.037,-1.528),(x+.482,y+.302,-2.205+.165*j),
                        [.092,.153,.177,.16,.122,.103,.071,.032],CARAPACE,.49)
            else:
                for j in range(2):
                    x=.71+.102*j
                    y=3.42+.199*j
                    arc((x-.168,y-.105,.335),(x+.15,y+.142,.656),(x+.046,y+.323,.247),
                        [.066,.098,.127,.135,.117,.076,.039],MEAT,1.08)
                    arc((x-.073,y-.032,.476),(x+.093,y+.104,.694),(x+.087,y+.239,.461),
                        [.024,.036,.03,.021],ARMOR)
        t.commit()


# The cuts use exact vertex offsets in the preview builds. Check the three
# source files before constructing or writing any replacement.
EXPECTED = {
    "k5titan_fe.whm": "b314aaefdfbcfdab426ff7c17d95f729aef0cf682e0636f9dcecc94df83aced6",
    "k5_frontend.whm": "f1165a5f42a63f56b876bee9df811c08aa7df6031632b1a38fc87c670c5dcdc8",
    "k5_wargear.whm": "7e9b502ef34e8e4b7bd5f7d0688cefd3b413865e37cc23b0411e5d5d891c432b",
}


def build(src,dst):
    if not __debug__:
        raise RuntimeError("Enable geometry assertions")
    src=Path(src).resolve(strict=True)
    dst=Path(dst).resolve()
    if dst.exists() or dst.is_relative_to(src):
        raise ValueError("Choose a new output directory outside the source tree")
    inputs={p:(src/p).read_bytes() for p in whm.MODELS}
    if {Path(p).name:hashlib.sha256(b).hexdigest() for p,b in inputs.items()} != EXPECTED:
        raise ValueError("Expected unmodified K5 0.18.0-preview.1 WHMs")
    source=None
    results={}
    for rel,b in inputs.items():
        original=whm.read(b)
        if source is None:
            source=next(m.positions.copy() for m in original.meshes if m.name=="basebody")
        space=warp(source,original)
        skull(original,space)
        thorax(original,space)
        blades(original)
        organs(original,space)
        f=dst/rel
        data=whm.write(original)
        if whm.write(whm.read(data))!=data or list(whm._rig(b))!=list(whm._rig(data)):
            raise ValueError("unexpected changes to skeleton or tracks")
        results[f]=data
    dst.mkdir(parents=True,exist_ok=False)
    for path,blob in results.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as out:
            out.write(blob)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("src",type=Path,help="0.18.0-preview.1 Mod/Data")
    cli.add_argument("dst",type=Path,help="new separate output directory")
    args=cli.parse_args()
    build(args.src,args.dst)
