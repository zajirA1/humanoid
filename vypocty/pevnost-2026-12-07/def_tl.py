import json,gzip,sys,numpy as np,trimesh,warnings
warnings.filterwarnings('ignore')
sys.path.insert(0,'/home/claude/humanoid/kontrola'); import ram
M=json.load(open('/home/claude/humanoid/kontrola/data/model.json'))
G=json.load(gzip.open('/home/claude/humanoid/kontrola/data/geometrie.json.gz','rt'))
it0=[g for g in G if g['key']=='r12_trup_ram'][0]; f=np.array(it0['f']).reshape(-1,3)
items=[dict(it,v=np.array(it['v'],float).reshape(-1,3)) for it in G]; ram.prizpusob(items,M['zaklad'],M['PAR'])
v0=np.array(it0['v']).reshape(-1,3); v1=[i for i in items if i['key']=='r12_trup_ram'][0]['v']
m0=trimesh.Trimesh(v0,f,process=False); m1=trimesh.Trimesh(v1,f,process=False)
fi=np.arange(len(f)); c0=m0.triangles_center; sel=np.abs(c0[:,0])>55
moved=np.linalg.norm(v1-v0,axis=1)
print('vrcholů posunutých >0.1 mm',(moved>0.1).sum(),'z',len(v0))
t0=trimesh.proximity.thickness(m0,c0[sel],exterior=False,normals=m0.face_normals[sel],method='ray')
t1=trimesh.proximity.thickness(m1,m1.triangles_center[sel],exterior=False,normals=m1.face_normals[sel],method='ray')
ok=np.isfinite(t0)&np.isfinite(t1)&(t0<30)
r=t1[ok]/t0[ok]
print('plošek v oblasti ramen',ok.sum(),'poměr tloušťky min %.2f  5%% %.2f  medián %.2f'%(r.min(),np.percentile(r,5),np.median(r)))
print('tenčí o >20 %%: %d plošek, nejtenčí po přetvoření %.2f mm (předtím %.2f)'%((r<0.8).sum(),t1[ok][np.argmin(r)],t0[ok][np.argmin(r)]))
print('tl. < 2 mm po: %d, před: %d'%((t1[ok]<2).sum(),(t0[ok]<2).sum()))
idx=np.where(sel)[0][ok][r<0.8]
cc=c0[idx]; print('kde (souřadnice robota) x %.0f..%.0f y %.0f..%.0f z %.0f..%.0f'%(cc[:,0].min(),cc[:,0].max(),cc[:,1].min(),cc[:,1].max(),cc[:,2].min(),cc[:,2].max()))
for q in [0.3,0.5,0.8]: print(q,(r<q).sum())
# max sklon posunu podél x pro smoothstep: 1.5/R*D
print('max spád', 1.5*26.5/max(25,1.6*26.5))
