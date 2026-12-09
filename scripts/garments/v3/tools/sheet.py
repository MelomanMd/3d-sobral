"""Contact sheet: blender -b --python tools/sheet.py -- out.png col1.png col2a.png,col2b.png ... (comma = stack in one column)."""
import bpy, numpy as np, sys, os
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]; cols=a[1:]   # each col: path[,path2] stacked
def load(p):
    im=bpy.data.images.load(p,check_existing=False); W,H=im.size
    x=np.empty(W*H*4,np.float32); im.pixels.foreach_get(x); bpy.data.images.remove(im)
    x=x.reshape(H,W,4)[::-1]; rgb=x[...,:3]*x[...,3:]+(1-x[...,3:]); return rgb
def resize(img,h):
    H,W=img.shape[:2]; w=int(W*h/H); r=(np.arange(h)+.5)*H/h-.5; c=(np.arange(w)+.5)*W/w-.5
    r=np.clip(r,0,H-1).astype(int); c=np.clip(c,0,W-1).astype(int); return img[r][:,c]
HT=900; pieces=[]
for col in cols:
    ps=col.split(','); hh=HT//len(ps)
    ims=[resize(load(p),hh) for p in ps]; w=max(i.shape[1] for i in ims)
    ims=[np.pad(i,((0,0),(0,w-i.shape[1]),(0,0)),constant_values=1) for i in ims]
    c=np.concatenate(ims,0); c=np.pad(c,((0,HT-c.shape[0]),(10,10),(0,0)),constant_values=1); pieces.append(c)
img=np.concatenate(pieces,1); H,W=img.shape[:2]
im=bpy.data.images.new('s',W,H); im.pixels.foreach_set(np.concatenate([img[::-1],np.ones((H,W,1))],2).ravel().astype(np.float32))
im.filepath_raw=out; im.file_format='PNG'; im.save(); print('SHEET',W,H)
