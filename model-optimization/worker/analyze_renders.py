from pathlib import Path
import numpy as np,json
from PIL import Image,ImageDraw
from skimage.metrics import structural_similarity
from paths import EXPERIMENT_ROOT as ROOT
ref=ROOT/'renders'/'sobral-worker-desktop-raw'
rows=[]
for folder in sorted((ROOT/'renders').iterdir()):
 if folder==ref or not folder.is_dir():continue
 metrics={}
 for mode in ['original','clay']:
  metrics[mode]={}
  for view in ['front','back','side','closeup']:
   a=np.asarray(Image.open(ref/mode/f'{view}.png').convert('RGBA'))
   b=np.asarray(Image.open(folder/mode/f'{view}.png').convert('RGBA'))
   mask=(a[:,:,3]>127)|(b[:,:,3]>127)
   # Composite on neutral gray, use foreground-weighted local SSIM (background excluded).
   aa=a[:,:,:3].astype(float)*(a[:,:,3:]/255)+128*(1-a[:,:,3:]/255)
   bb=b[:,:,:3].astype(float)*(b[:,:,3:]/255)+128*(1-b[:,:,3:]/255)
   _,ss=structural_similarity(aa,bb,channel_axis=2,data_range=255,full=True)
   intersection=((a[:,:,3]>127)&(b[:,:,3]>127)).sum()
   metrics[mode][view]={'foreground_ssim':float(ss.mean(axis=2)[mask].mean()),'foreground_mae_255':float(np.abs(aa-bb)[mask].mean()),'silhouette_iou':float(intersection/mask.sum())}
 rows.append({'variant':folder.name,'views':metrics})
 for mode in ['original','clay']:
  sheet=Image.new('RGB',(640*4,680),(128,128,128));draw=ImageDraw.Draw(sheet)
  for i,v in enumerate(['front','back','side','closeup']):
   p=Image.open(folder/mode/f'{v}.png').convert('RGBA');sheet.paste(p,(640*i,40),p);draw.text((640*i+10,10),folder.name+' '+v,fill='white')
  sheet.save(ROOT/'renders'/f'{folder.name}-{mode}-contact.jpg')
(ROOT/'render-metrics.json').write_text(json.dumps(rows,indent=2))
for r in rows:
 print(r['variant'],*[f'{m} SSIM={np.mean([x["foreground_ssim"] for x in r["views"][m].values()]):.4f} minIoU={min(x["silhouette_iou"] for x in r["views"][m].values()):.5f}' for m in ['original','clay']])
# Direct reference comparison, enlarge closeups without changing evaluation input.
for ratio in ['05','10','20','30']:
 sheet=Image.new('RGB',(640*3,680),(128,128,128));draw=ImageDraw.Draw(sheet)
 for i,tag in enumerate(['sobral-worker-desktop-raw',f'worker-desktop-crease-baked-{ratio}pct-1024',f'worker-desktop-crease-baked-{ratio}pct-2048']):
  im=Image.open(ROOT/'renders'/tag/'clay'/'closeup.png').convert('RGBA');sheet.paste(im,(640*i,40),im);draw.text((640*i+8,10),tag,fill='white')
 sheet.save(ROOT/'renders'/f'compare-{ratio}pct-clay-closeup.jpg')
