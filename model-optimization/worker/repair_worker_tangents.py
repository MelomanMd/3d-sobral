"""Repair only zero tangents on degenerate UV triangles in this worker's exports."""
from pathlib import Path
import json,struct,numpy as np
from paths import EXPERIMENT_ROOT as ROOT

def repair_worker_export(path):
 path=Path(path).resolve()
 assert path.parent==ROOT/'variants' and path.name.startswith('worker-desktop-crease-baked-')
 blob=bytearray(path.read_bytes());n=struct.unpack_from('<I',blob,12)[0];d=json.loads(blob[20:20+n]);base=28+n;fixed=0
 for m in d['meshes']:
  for pr in m['primitives']:
   def array(key,columns):
    a=d['accessors'][pr['attributes'][key]];v=d['bufferViews'][a['bufferView']]
    assert a['componentType']==5126
    return np.ndarray((a['count'],columns),dtype='<f4',buffer=blob,offset=base+v.get('byteOffset',0)+a.get('byteOffset',0),strides=(v.get('byteStride',columns*4),4))
   t=array('TANGENT',4);normal=array('NORMAL',3);bad=np.linalg.norm(t[:,:3],axis=1)<1e-8
   for i in np.flatnonzero(bad):
    normal_i=normal[i];axis=np.eye(3)[int(np.argmin(np.abs(normal_i)))];direction=np.cross(normal_i,axis);direction/=np.linalg.norm(direction);t[i,:3]=direction;t[i,3]=1;fixed+=1
 path.write_bytes(blob)
 return fixed

if __name__=='__main__':
 report={p.name:repair_worker_export(p) for p in sorted((ROOT/'variants').glob('worker-desktop-crease-baked-*.glb'))}
 (ROOT/'tangent-repair.json').write_text(json.dumps(report,indent=2));print(report)
