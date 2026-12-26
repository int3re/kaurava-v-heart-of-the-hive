from pathlib import Path
from sga import SGA
import os,struct,re
a=SGA(Path(os.environ["GAME"])/'DXP3/DXP3Data.sga')
def get(name):return a.read('art/ui/swf/'+name+'.gfx')
def tags(b,offset=0):
    i=offset
    while i<len(b):
        tag=struct.unpack_from('<H',b,i)[0]
        p=i+2;k=tag>>6;n=tag&63
        if n==63:n=struct.unpack_from('<I',b,p)[0];p+=4
        yield i,k,b[p:p+n],p
        i=p+n
def walk(b,offset=21,path='root'):
    for i,k,d,p in tags(b,offset):
        yield path,i,k,d,p
        if k==39:
            yield from walk(d,4,path+'/'+str(int.from_bytes(d[:2],'little')))
