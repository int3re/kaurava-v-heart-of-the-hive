import re,struct
def read(n,ext='whm'):
    from gfx import a
    return a.read('art/ui/3d_models/'+n+'.'+ext)
def parts(b,start=0):
    i=start
    while i<len(b):
        tag,ver,size,k=struct.unpack_from('<8sIII',b,i)
        name=b[i+20:i+20+k]
        p=i+20+k
        yield tag.decode(),name,ver,b[p:p+size],p
        i=p+size
    if i!=len(b): raise ValueError(i)
def walk(b,start=24,path=''):
    for tag,n,v,d,p in parts(b,start):
        yield tag,n,v,d,path
        if tag.startswith('FOLD'):yield from walk(d,0,path+'/'+tag)
def get(n,k):
 return next(d for tag,_,_,d,_ in walk(read(n)) if tag==k)
def s(b,i):
    l=struct.unpack_from('<I',b,i)[0]
    return b[i+4:i+4+l].decode('latin1'),i+4+l
def vals(b,i,fmt):return struct.unpack_from('<'+fmt,b,i)
