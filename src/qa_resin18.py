from hashlib import sha256
from pathlib import Path
import numpy as np
from lupa.lua51 import LuaRuntime
from world3d import walk
import resin18

CASES=("other skirmish no_fx error end alone levels loss range loaded building owners cap paired "
       "stagger reorder").split()

# One digest per 0.19.0 variant, in the order TGA then events 1 through 6.
# This verifies the actual legacy bytes without retaining the old generator.
PUBLISHED_190 = (
    "6f6ee9d05d6668aab58e360af8dc94f3f2c8fdc8f02ebc8a694593ccd8c80414",
    "34cf7edb44736c30244d0d49be74b52be656a6fe390d0391d8799a584b3b8652",
)


# Check the exact old fragments only when verifying an older delivery.
# A current package must contain the complete sources from this checkout.
_PREVIOUS = {
    "K5Ecology.scar": (6241, "9328552a64739592999360ffcf3b26ed6258d4cf1a3b21d3599ea8d1f6dfaa1a"),
    "K5Resin.scar": (4397, "9dbfb70275f624b3ea1a0323ec97f8ad56ba6d3ebaab9ca7a7a5897e5e21ef1d"),
}
_PREVIOUS_193 = {
    "K5Ecology.scar": (7380, "da3583f2402d6fc66b6374300c3dbf1d78577480fa5d33775ed78188e9202278"),
    "K5Resin.scar": (4928, "d7ee1c0db7d74b9911ef3baa19dcaf2ddfb43fadeafa401e0e2bf91d5cb2f695"),
}


def check_script(data,scar,source):
    marker=data.parent.parent/"k5-build.txt"
    build=marker.read_text("ascii").strip() if marker.is_file() else ""
    text=source.read_text("ascii").strip()
    scar=scar.replace("\r\n","\n")
    if build in ("0.19.0 preview","0.19.1 preview","0.19.2 preview","0.19.3 preview"):
        size,digest=(_PREVIOUS_193 if build=="0.19.3 preview" else _PREVIOUS)[source.name]
        first=text.splitlines()[0]
        assert scar.count(first)==1
        start=scar.index(first)
        assert sha256(scar[start:start+size].encode("ascii")).hexdigest()==digest
    else:
        assert scar.count(text)==1,source.name


def _texture(blob, legacy=False):
    # Uncompressed 512 x 512 BGRA with eight alpha bits. A clear guard band
    # prevents the footprint acquiring a square frame under minification.
    assert blob[:18] == bytes.fromhex("000002000000000000000000000200022008")
    pixels = np.frombuffer(blob, dtype=np.uint8, offset=18).reshape(512,512,4)
    if legacy:
        alpha = pixels[:,:,3]
        assert not alpha[[0,-1],:].any() and not alpha[:,[0,-1]].any()
        assert alpha[170:342,170:342].mean() > 165 and 32 < alpha.mean() < 95
        assert pixels[:,:,2].mean() > 2*pixels[:,:,1].mean()
        return alpha.astype('f') / 255
    alpha = pixels[:,:,3].astype('f') / 255
    radius = np.hypot(*np.ogrid[-255.5:256, -255.5:256])
    assert not alpha[radius >= 248].any()
    assert .65 < alpha[170:342,170:342].mean() < .9 and .20 < alpha.mean() < .32
    # Keep bright wet ridges sparse. Main branches must stay legible in
    # the outer band occupied by thin capillary tips.
    red = pixels[:,:,2]
    assert red.mean() > 2*pixels[:,:,1].mean()
    assert (red[alpha>.5] > 200).mean() < .015
    assert (alpha > .9).mean() < .065
    assert np.count_nonzero((radius > 192) & (alpha > .65)) >= 120
    assert (alpha[radius > 208] > .5).mean() < .03
    for level, diameter in enumerate(resin18.DIAMETERS, 1):
        # Match the outer edge of K5Eco_Level's recovery area. The thin
        # outer film should reach that far without drawing a targeting ring.
        edge = 512*(4+2*level)/diameter
        assert .10 < alpha[np.abs(radius-edge) < 2].mean() < .25
    return alpha


def _renewal(opts):
    period = 8
    lifetime = float(opts["decal_lifetime"])
    attack = float(opts["decal_fade_in"])
    release = float(opts["decal_fade_out"])
    assert lifetime == 9 and attack > 0 and release > 0
    # Linear source-over model of two coincident pulses. At 8 s the old
    # patch still covers the footprint while the next begins to appear.
    def opacity(age):
        return np.clip(np.minimum(age/attack, (lifetime-age)/release), 0, 1)
    age = np.linspace(0, period, 161)
    mix = 1 - (1-opacity(age)) * (1-opacity(age+period))
    assert mix.min() >= .75 and opacity(lifetime) == 0


def check(data,scar):
    if isinstance(scar,bytes):
        scar=scar.decode('ascii')
    check_script(data,scar,resin18.SRC)
    assert resin18.DIAMETERS == (16,21,26,31,36,41)
    marker = data.parent.parent / 'k5-build.txt'
    legacy = marker.is_file() and marker.read_text('ascii').strip() == '0.19.0 preview'
    layers = []
    for v in (0,1):
        blob=(data/f'art/decals/k5/resin_{v}.tga').read_bytes()
        layers.append(_texture(blob,legacy))
        if legacy:
            digest=sha256(blob)
        for level,d in enumerate(resin18.DIAMETERS,1):
            payload=(data/f'art/events/k5/resin_{v}_{level}.events').read_bytes()
            if legacy:
                digest.update(payload)
            else:
                assert payload==resin18.event(v,level)
            raw,=[b for k,_,_,b,_ in walk(payload) if k=='DATAEVNT']
            assert int.from_bytes(raw[:4],'little')==7
            pos=4
            def take():
                nonlocal pos
                size=int.from_bytes(raw[pos:pos+4],'little')
                pos+=4
                s=raw[pos:pos+size].decode('ascii')
                pos+=size
                return s
            opts={take():take() for _ in range(7)}
            assert opts['decal']==f'k5\\resin_{v}' and pos==len(raw)
            assert abs(float(opts['decal_texel_size'])*512-d)<.001
            if legacy:
                assert (opts['decal_lifetime'],opts['decal_fade_in'],opts['decal_fade_out']) == ('9','2','3')
            else:
                _renewal(opts)
        if legacy:
            assert digest.hexdigest() == PUBLISHED_190[v], v
    assert np.abs(layers[0]-layers[1]).mean() > .05
    for case in CASES:
        vm=LuaRuntime(register_eval=False,register_builtins=False)
        vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil print=function() end")
        vm.execute(Path(__file__).with_name("test_resin18.lua").read_bytes())
        vm.execute(scar)
        assert vm.globals().verifyResin(case),case
        if case=="cap" and vm.globals().densityStats:
            print("RESIN CACHE PASS |",vm.globals().densityStats)
    print("RESIN PASS - 2 membranes, 12 timed decals,",len(CASES),"density, placement and lifetime cases")
