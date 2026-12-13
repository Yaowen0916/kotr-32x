import zipfile, numpy as np
import os
def load_gfx(zip_path=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','mame','roms','knights.zip')):
    z=zipfile.ZipFile(zip_path); files={n:z.read(n) for n in z.namelist() if n.startswith('kr-')}
    g=bytearray(0x400000)
    for base,order in ((0,['kr-5m.3a','kr-7m.5a','kr-1m.4a','kr-3m.6a']),(0x200000,['kr-6m.7a','kr-8m.9a','kr-2m.8a','kr-4m.10a'])):
        for k,nm in enumerate(order):
            d=np.frombuffer(files[nm],np.uint8).reshape(-1,2); a=np.frombuffer(g,np.uint8)
            idx=base+np.arange(len(d))*8+k*2; a[idx]=d[:,0]; a[idx+1]=d[:,1]
    return bytes(g)
def pens(gfx,ts):
    a=np.frombuffer(gfx,np.uint8).reshape(-1,4); bits=np.unpackbits(a,axis=1).reshape(-1,4,8)
    p=((bits[:,3]<<3)|(bits[:,2]<<2)|(bits[:,1]<<1)|bits[:,0]).astype(np.uint8)
    return p.reshape(-1,ts,ts)
def pal_rgb(pal):
    v=pal.astype(int)
    return np.stack([((v>>8)&15)*17,((v>>4)&15)*17,(v&15)*17],-1).astype(np.uint8)
