"""Read a subset of a local DoW SGA v2. No changes to the archive."""
import struct, zlib
from pathlib import Path

class SGA:
    def __init__(self, path):
        self.path=Path(path)
        with self.path.open("rb") as f:
            if f.read(12)!=b'_ARCHIVE\x02\0\0\0':
                raise ValueError(f'Unsupported SGA {path}')
            f.seek(172)
            size,self.start=struct.unpack('<II',f.read(8))
            t=f.read(size)
        _,_,dirs,nd,files,nf,names,_=struct.unpack_from('<IHIHIHIH',t)
        def name(i):
            return t[names+i:t.index(0,names+i)].decode('latin1').lower().replace('\\','/')
        self.files={}
        for i in range(nd):
            pos,_,_,lo,hi=struct.unpack_from('<IHHHH',t,dirs+12*i)
            d=name(pos)
            for j in range(lo,hi):
                p,flag,off,c,r=struct.unpack_from('<IIIII',t,files+20*j)
                self.files[(d+'/'+name(p)).lstrip('/')]=(flag,off,c,r)
        if len(self.files)!=nf: raise ValueError('invalid file count')
    def read(self,name):
        flag,offset,c,r=self.files[name.lower()]
        with self.path.open("rb") as f:
            f.seek(self.start+offset)
            b=f.read(c)
        if flag&0x30: b=zlib.decompress(b)
        if len(b)!=r: raise ValueError(name)
        return b
