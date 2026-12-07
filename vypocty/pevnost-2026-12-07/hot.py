import numpy as np,json,sys
from scipy.cluster.hierarchy import fcluster,linkage
for pid,own in [a.split(':') for a in sys.argv[1:]]:
    D=np.load(f'vm_{pid}_{own}.npy'); cen,vm,sz,dl,dfx=D[:,:3],D[:,3],D[:,4],D[:,5],D[:,6]
    far=(dfx>3)&(dl>2); hot=far&(vm>15)
    print(pid,own,'hot',hot.sum())
    P=cen[hot]
    if len(P)<2: continue
    cl=fcluster(linkage(P,'single'),3,'distance')
    for c in np.unique(cl):
        q=P[cl==c]
        if len(q)>5 and np.ptp(q,axis=0).max()>0.5: print('  shluk',len(q),q.min(0).round(1),q.max(0).round(1),'vm',vm[hot][cl==c].max().round(1),'sz',sz[hot][cl==c].max().round(1))
