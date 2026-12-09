from pathlib import Path
import struct,json,io,hashlib
from PIL import Image
import numpy as np
from skimage.metrics import structural_similarity
from paths import EXPERIMENT_ROOT as ROOT

def glb(path):
 f=open(path,'rb');f.read(12);n,_=struct.unpack('<II',f.read(8));d=json.loads(f.read(n));n,_=struct.unpack('<II',f.read(8));return d,f.read(n)
def payload(d,b,i):
 v=d['bufferViews'][i['bufferView']];s=v.get('byteOffset',0);return b[s:s+v['byteLength']]
source,sourcebin=glb(ROOT.parent/'sobral-worker-desktop-raw.glb')
original_images={i['name']:hashlib.sha256(payload(source,sourcebin,i)).hexdigest() for i in source['images']}
rows=[]
for p in [ROOT.parent/'sobral-worker-desktop-raw.glb',*sorted((ROOT/'variants').glob('*.glb')),*sorted((ROOT/'compressed').glob('*.glb'))]:
 d,b=glb(p);vertices=triangles=0;views=set()
 for m in d['meshes']:
  for pr in m['primitives']:
   vertices+=d['accessors'][pr['attributes']['POSITION']]['count'];triangles+=d['accessors'][pr['indices']]['count']//3
   for a in [*pr['attributes'].values(),pr['indices']]:views.add(d['accessors'][a]['bufferView'])
 gpu_geo=sum(d['bufferViews'][v]['byteLength'] for v in views)
 images=[];gpu_textures=0
 for i in d['images']:
  data=payload(d,b,i)
  if i['mimeType']=='image/ktx2':
   w,h=struct.unpack_from('<II',data,20);levels=struct.unpack_from('<I',data,40)[0];gpu=int(sum(max(1,(max(1,w>>l)+3)//4)*max(1,(max(1,h>>l)+3)//4)*16 for l in range(levels)))
  else:
   w,h=Image.open(io.BytesIO(data)).size;gpu=0;ww,hh=w,h
   while True:
    gpu+=ww*hh*4
    if ww==1 and hh==1:break
    ww=max(1,ww//2);hh=max(1,hh//2)
  gpu_textures+=gpu
  images.append(dict(name=i['name'],mime=i['mimeType'],width=w,height=h,bytes=len(data),gpu_bytes=gpu,original_bytes_preserved=hashlib.sha256(data).hexdigest()==original_images.get(i['name'])))
 materials={m['name'] for m in d['materials']};nodes={n['name'] for n in d['nodes'] if 'mesh'in n}
 assert materials=={'fabric_primary','helmet','neutral','trousers','boots'},(p,materials)
 assert nodes=={'Worker_fabric_primary','Worker_helmet','Worker_neutral','Worker_trousers','Worker_boots'},(p,nodes)
 assert all('TEXCOORD_0'in pr['attributes'] and 'NORMAL'in pr['attributes'] for m in d['meshes'] for pr in m['primitives'])
 if 'meshopt'in p.name:assert 'EXT_meshopt_compression'in d['extensionsRequired']
 if 'uastc'in p.name:assert 'KHR_texture_basisu'in d['extensionsRequired']
 rows.append(dict(file=str(p.relative_to(ROOT.parent)),triangles=triangles,vertices=vertices,file_bytes=p.stat().st_size,geometry_gpu_bytes=gpu_geo,texture_gpu_bytes=gpu_textures,total_gpu_bytes=gpu_geo+gpu_textures,extensions=d.get('extensionsRequired',[]),images=images))
(ROOT/'asset-metrics.json').write_text(json.dumps(rows,indent=2))
# Browser renders validate compression fidelity, separately from Blender reduction comparison.
checks=[];ref=ROOT/'browser-renders'/'plain'
for tag in ['reference','meshopt','uastc-normal','uastc-all','selected-meshopt','selected-uastc-normal']:
 ref=ROOT/'browser-renders'/('20pct-1024' if tag.startswith('selected-') else 'plain')
 result={}
 for v in ['front','back','side','closeup']:
  a=np.array(Image.open(ref/f'{v}.png').convert('RGB'));b=np.array(Image.open(ROOT/'browser-renders'/tag/f'{v}.png').convert('RGB'))
  mask=np.any(a!=128,axis=2)|np.any(b!=128,axis=2)
  _,s=structural_similarity(a,b,channel_axis=2,data_range=255,full=True)
  result[v]={'foreground_ssim_vs_plain':float(s.mean(2)[mask].mean()),'mae_255':float(np.abs(a.astype(float)-b)[mask].mean())}
 checks.append(dict(tag=tag,views=result))
(ROOT/'compression-render-metrics.json').write_text(json.dumps(checks,indent=2))
for r in rows:print(f"{Path(r['file']).name:80} {r['triangles']:7,}tri {r['vertices']:7,}v {r['file_bytes']/2**20:6.2f}MiB GPU {r['total_gpu_bytes']/2**20:6.2f}MiB")
for c in checks:print(c['tag'],'SSIM vs plain',np.mean([x['foreground_ssim_vs_plain'] for x in c['views'].values()]))
fidelity=[]
for folder in sorted((ROOT/'browser-renders').iterdir()):
 if not folder.is_dir() or folder.name=='reference':continue
 scores={}
 for view in ['front','back','side','closeup']:
  a=np.array(Image.open(ROOT/'browser-renders/reference'/f'{view}.png').convert('RGB'));b=np.array(Image.open(folder/f'{view}.png').convert('RGB'))
  mask=np.any(a!=128,axis=2)|np.any(b!=128,axis=2)
  _,s=structural_similarity(a,b,channel_axis=2,data_range=255,full=True)
  scores[view]=float(s.mean(2)[mask].mean())
 fidelity.append(dict(tag=folder.name,mean_ssim=float(np.mean(list(scores.values()))),views=scores))
(ROOT/'browser-fidelity-metrics.json').write_text(json.dumps(fidelity,indent=2))
# Readable side-by-side final evidence. Exact metric inputs remain lossless PNGs.
from PIL import ImageDraw
for view in ['front','back','side','closeup']:
 sheet=Image.new('RGB',(640*3,680),(128,128,128));draw=ImageDraw.Draw(sheet)
 for i,(tag,label) in enumerate([('reference','Raw: 769,946 triangles'),('selected-uastc-normal','Selected: 153,983 triangles / 1024 normal'),('plain','Rejected 5%: zipper/UV distortion')]):
  im=Image.open(ROOT/'browser-renders'/tag/f'{view}.png').convert('RGB');sheet.paste(im,(640*i,40));draw.text((640*i+10,10),label,fill='white')
 sheet.save(ROOT/f'comparison-{view}.jpg',quality=93)
