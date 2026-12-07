import sys,json,numpy as np,trimesh,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from scipy.spatial import cKDTree
pid,own=sys.argv[1],sys.argv[2]
cat={p['id']:p for p in json.load(open('/tmp/tisk/x/catalog.json'))['parts']}
S=trimesh.load('/tmp/tisk/x/'+cat[pid]['files']['stl'])
D=np.load(f'vm_{pid}_{own}.npy'); tree=cKDTree(D[:,:3])
fc=S.triangles_center; d,i=tree.query(fc); vm=D[i,3]
cmap=plt.get_cmap('turbo'); norm=matplotlib.colors.Normalize(0,20)
fig=plt.figure(figsize=(12,5.5))
for k,(el,az) in enumerate([(25,-60),(25,120)]):
    ax=fig.add_subplot(1,2,k+1,projection='3d')
    pc=Poly3DCollection(S.triangles,facecolors=cmap(norm(np.minimum(vm,20))),edgecolor='none',linewidth=0)
    ax.add_collection3d(pc); b=S.bounds; ax.set_xlim(b[0,0],b[1,0]);ax.set_ylim(b[0,1],b[1,1]);ax.set_zlim(b[0,2],b[1,2])
    ax.set_box_aspect(b[1]-b[0]); ax.view_init(el,az); ax.set_xlabel('X');ax.set_ylabel('Y');ax.set_zlabel('Z (tisk)')
sm=plt.cm.ScalarMappable(norm=norm,cmap=cmap); fig.colorbar(sm,ax=fig.axes,shrink=.7,label='von Mises, MPa (nejhorší kombinace, ≥20 = červená)')
fig.suptitle(f'{cat[pid]["name"]} ({pid}) – napětí při přelezu, zatížení přes servo dalšího kloubu')
plt.savefig(f'obr_{pid}.png',dpi=110,bbox_inches='tight')
