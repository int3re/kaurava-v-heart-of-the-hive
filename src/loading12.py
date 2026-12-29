"""DE single-player loading plates and checks for the campaign overview."""
import hashlib
import re
import struct
import subprocess
from pathlib import Path

from gfx import tags
from metamap import I, ids, order, point
import routes7


# Mission-specific plates in DXP3Data.sga are 3840 x 1648, uncompressed,
# bottom-up BGR24. Do not replace the racial fallback used in other campaigns.
WIDTH, HEIGHT = 3840, 1648
HEADER = struct.pack('<BBB9xHHBB', 0, 0, 2, WIDTH, HEIGHT, 24, 0)
FOOTER = bytes(8) + b'TRUEVISION-XFILE.\x00'
PIXELS = WIDTH * HEIGHT * 3
from inputs19 import ASSETS
STILLS = ASSETS / 'delta13'


def plates(data):
    sp = data / 'scenarios/sp'
    for row, name in enumerate(order):
        desc = (sp / (name.lower() + '.ter')).read_text('latin1')
        missions = re.findall(r'(?m)^MissionFile(?:Attacking(?:Conquered)?|Defending)\s*=\s*"([^"]+)"', desc)
        assert len(missions) == 3 and len(set(missions)) == 1, name
        key = missions[0].lower()
        assert re.fullmatch(r'4p_k5_[a-z0-9_]+', key) and (sp / (key + '.sgb')).is_file(), key
        yield row, sp / 'loading' / (key + '.tga')


def build(data):
    import tempfile
    tool='texconv.exe'
    for row, dest in plates(data):
        dest.parent.mkdir(parents=True, exist_ok=True)
        # The citadel plate is a Blender study of the v0.15 campaign models.
        # Map card, territory history and loading screen share this source.
        still=(STILLS.parent/'hive15/cistern.png' if dest.stem=='4p_k5_cistern'
               else STILLS/(dest.stem[6:]+'.png'))
        assert struct.unpack_from('>2I',still.read_bytes(),16)==(1920,1061)
        # Native canvas is wider than the viewport and FE trims the sides.
        vf=f'crop=1920:824:0:128,scale={WIDTH}:{HEIGHT}:flags=lanczos,vflip'
        result=subprocess.run(['ffmpeg','-v','error','-nostdin','-i',str(still),'-vf',vf,
            '-frames:v','1','-pix_fmt','bgr24','-f','rawvideo','pipe:1'],stdout=subprocess.PIPE,check=True)
        # Territory panel & chronological record load the same 1024x512 BC3 plate.
        with tempfile.TemporaryDirectory(prefix='k5-views-') as tmp:
            name='territory_icon_'+order[row].lower()
            card=Path(tmp)/(name+'.png')
            subprocess.run(['ffmpeg','-v','error','-nostdin','-i',str(still),'-vf',
                'crop=1536:1024:192:18,scale=1024:512:flags=lanczos','-frames:v','1',str(card)],check=True)
            subprocess.run([str(tool),'-nologo','-f','BC3_UNORM','-m','1','-o',tmp,str(card)],stdout=subprocess.PIPE,check=True)
            (data/'art/ui/swf/icons'/(name+'.dds')).write_bytes(card.with_suffix('.dds').read_bytes())
        assert len(result.stdout) == PIXELS
        with dest.open('wb') as f:
            f.write(HEADER)
            f.write(result.stdout)
            f.write(FOOTER)
    check(data)


def check(data):
    hashes = set()
    for _, file in plates(data):
        raw = file.read_bytes()
        assert len(raw) == len(HEADER) + PIXELS + len(FOOTER), file
        assert raw.startswith(HEADER) and raw.endswith(FOOTER), file
        hashes.add(hashlib.sha256(raw).digest())
    assert len(hashes) == 5

    raw = (data / 'art/ui/swf/metamap.gfx').read_bytes()
    definitions = {I(d): d for _, k, d, _ in tags(raw, 21) if k == 39}
    buttons = {602 + 4*i for i in range(5)}
    def placed(movie, offset):
        return [I(d[3:]) for _, k, d, _ in tags(movie, offset) if k == 26 and d[0] & 2]
    root = placed(raw, 21)
    assert not set(root) & buttons and 217 in root
    overlay = definitions[217]
    assert b'disabled\0' in overlay and b'appear\0' in overlay and 208 in placed(overlay, 4)
    fill = placed(definitions[208], 4)
    assert all(fill.count(i) == 1 for i in buttons)
    for symbol in (637, 661, 668):
        assert fill.count(symbol) == 1 and symbol not in root
    assert raw.count(b'stronghold_tyranids\0') == 2
    assert all(state in definitions[637] for state in (b'enabled\0', b'disabled\0', b'pulse\0'))
    assert I(definitions[660][2:]) == 192 and 660 in placed(definitions[661], 4)
    # Each white route is bidirectional. Match the actual campaign files,
    # not just the number of segments, and exclude interplanetary links.
    links = set()
    for name in ids:
        desc = (data / 'scenarios/sp' / (name + '.ter')).read_text('latin1')
        block = re.search(r'NeighborTerritories\s*=\s*\{([^}]*)\}', desc)[1]
        links.update((name, s.lower()) for s in re.findall(r'"([^"]+)"', block) if s.lower() in ids)
    centres = {key:point(j,.5,.68) for j,key in enumerate(ids)}
    roads = routes7.roads(centres)
    assert len(roads) == 8 and links == set(roads) | {(end, start) for start,end in roads}
    controls = {I(d): d for _, k, d, _ in tags(raw, 21) if k == 34}
    for j, name in enumerate(ids):
        symbol = 602 + 4*j
        key = next(x for x in order if x.lower() == name).encode() + b'\0'
        pos = next(d for _, k, d, _ in tags(definitions[208], 4)
                   if k == 26 and d[0] & 2 and I(d[3:]) == symbol)
        assert I(pos[1:]) == 66 + j and pos.endswith(key)
        for event in (b'Clicked', b'RollOver', b'RollOut'):
            assert b'FSCommand:Button' + event + b'\0' + key in controls[symbol]
    print('K5 LOADING PASS - five mission plates, animated limb, fortress, 8 surface links, frontiers inside UIOverlay.Fill')
