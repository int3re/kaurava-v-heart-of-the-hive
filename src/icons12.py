"""Import the two four-column illustration sheets into DE's campaign icon slots."""
from pathlib import Path
import tempfile,subprocess,shutil,struct,hashlib
root=Path(__file__).resolve().parent
from inputs19 import ASSETS
src=ASSETS/'wastes12'
tool='texconv.exe'
squads='termagant hormagaunt genestealer warrior ravener zoanthropes lictor carnifex gargoyle hive_tyrant_hg_dxp3'.split()
indices=[1,0,2,4,3,5,7,8,9,6]

def export():
    output=src/'icons'
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='k5icons-') as tmp:
        tmp=Path(tmp)
        for sheet in ['biomorphs','broods']:
            image=src/(sheet+'.png')
            w,h=struct.unpack_from('>2I',image.read_bytes(),16)
            assert abs(w/4-h/3)<2
            files=[]
            for j in range(10):
                left=round(w*(j%4)/4)
                top=round(h*(j//4)/3)
                f=tmp/f'{sheet}{j}.png'
                subprocess.run(['ffmpeg','-v','error','-nostdin','-i',str(image),'-vf',
                   f'crop={int(w/4)}:{int(h/3)}:{left}:{top}:exact=1','-frames:v','1',str(f)],check=True)
                files.append(str(f))
            for size in (256,512 if sheet=='biomorphs' else 1024):
                folder=output/str(size)
                folder.mkdir(exist_ok=True)
                subprocess.run([str(tool),'-y','-nologo','-w',str(size),'-h',str(size),'-f','BC3_UNORM',
                    '-m','0','-o',str(folder),*files],stdout=subprocess.DEVNULL,check=True)
def build(data,gear):
    icons=data/'art/ui/swf/icons'
    for i,((key,_),unit) in enumerate(zip(gear,squads)):
        for suffix,size in [('',256),('_preview',512)]:
            p=src/'icons'/str(size)/f'biomorphs{indices[i]}.dds'
            shutil.copyfile(p,icons/f'tyranids_{key}_research{suffix}.dds')
            if i==0:shutil.copyfile(p,icons/('wargear_awarded_tyranids_race'+('_large' if suffix else '')+'.dds'))
        for suffix,size in [('',256),('_large',1024)]:
            shutil.copyfile(src/'icons'/str(size)/f'broods{i}.dds',icons/f'tyranids_squad_{unit}{suffix}.dds')
def check(data, garrison=False):
    icons=data/'art/ui/swf/icons'
    for key,sz in [('tyranids_*_research_preview.dds',512),('tyranids_squad_*_large.dds',1024)]:
        group=[f.read_bytes() for f in icons.glob(key)]
        expected=11 if garrison and sz==1024 else 10
        assert len(group)==len({hashlib.sha256(b).digest() for b in group})==expected
        assert all(struct.unpack_from('<II',b,12)==(sz,sz) for b in group)
    print('K5 ART PASS - ten unique gear previews and',expected,'squad portraits')
if __name__=='__main__':export()
