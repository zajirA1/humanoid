import json,gzip,numpy as np,trimesh,warnings
from scipy.spatial import cKDTree
from itertools import permutations,product
warnings.filterwarnings('ignore')
G=json.load(gzip.open('/home/claude/humanoid/kontrola/data/geometrie.json.gz','rt'))
cat=json.load(open('/tmp/tisk/x/catalog.json'))
import sys; sys.path.insert(0,'/home/claude/humanoid/kontrola'); import ram
M=json.load(open('/home/claude/humanoid/kontrola/data/model.json'))
# geometrie s přetvořeným rámem jako v R16
items=[dict(it,v=np.array(it['v'],float).reshape(-1,3)) for it in G]; ram.prizpusob(items,M['zaklad'],M['PAR'])
def kabsch(A,B):
    ca,cb=A.mean(0),B.mean(0); H=(A-ca).T@(B-cb); U,S,Vt=np.linalg.svd(H); D=np.eye(3); D[2,2]=np.sign(np.linalg.det(Vt.T@U.T)); R=Vt.T@D@U.T; return R,cb-R@ca
out={}
rng=np.random.default_rng(0)
for p in cat['parts']:
    if not (p.get('printable') and p['process_id']=='rigid-structure' and p['id'].startswith('ram')): continue
    so=p['source_objects'][0]; it=[g for g in items if g['key']==so['key'] and g['link']==so['link']][0]
    S=trimesh.load('/tmp/tisk/x/'+p['files']['stl']); Gm=trimesh.Trimesh(it['v'],np.array(it['f']).reshape(-1,3))
    sp,_=trimesh.sample.sample_surface(S,1500,seed=1); gp,_=trimesh.sample.sample_surface(Gm,4000,seed=2); tree=cKDTree(gp)
    best=None
    for perm in permutations(range(3)):
        for sg in product([1,-1],repeat=3):
            R=np.zeros((3,3))
            for i,(a,s) in enumerate(zip(perm,sg)): R[a,i]=s
            if np.linalg.det(R)<0: continue
            t=gp.mean(0)-(sp@R.T).mean(0)
            for _ in range(40):
                q=sp@R.T+t; d,ix=tree.query(q); R2,t2=kabsch(sp,gp[ix]); R,t=R2,t2
            d,_=tree.query(sp@R.T+t); c=np.mean(d)
            if best is None or c<best[2]: best=(R,t,c)
    out[p['id']]=dict(R=best[0].tolist(),t=best[1].tolist(),err=float(best[2]),link=so['link'])
    print(p['id'],round(best[2],3),flush=True)
json.dump(out,open('reg.json','w'))
