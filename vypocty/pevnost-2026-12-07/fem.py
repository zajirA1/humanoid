"""Lineární MKP nosných rámů R16 (tetgen + scikit-fem). Uchycení u páky vlastního kloubu, zatížení přes pouzdro serva dalšího kloubu."""
import json,gzip,sys,numpy as np,trimesh,tetgen,warnings
from scipy.spatial import cKDTree
import skfem as F
from skfem.models.elasticity import linear_elasticity,lame_parameters
warnings.filterwarnings('ignore')
sys.path.insert(0,'/home/claude/humanoid/kontrola'); import ram
cat={p['id']:p for p in json.load(open('/tmp/tisk/x/catalog.json'))['parts']}
REG=json.load(open('reg.json')); MX={int(k):v for k,v in json.load(open('maxima.json')).items()}
M=json.load(open('/home/claude/humanoid/kontrola/data/model.json')); JN=M['JN'];PAR=M['PAR'];AX=np.array(M['AX'],float);P0=np.array(M['P'],float)
G=json.load(gzip.open('/home/claude/humanoid/kontrola/data/geometrie.json.gz','rt'))
items=[dict(it,v=np.array(it['v'],float).reshape(-1,3)) for it in G]; ram.prizpusob(items,M['zaklad'],PAR)
for it in items:   # posun serv jako v nacti_geometrii (R16: d=E, takže díly na článku j se neposouvají)
    j=it['owner']; e=M['zaklad'].get(str(j)) if isinstance(j,int) else None
    if e and it['kind']=='cad' and not it['frame'] and j<22:
        d=np.array(e['d']);E=np.array(e['E']); it['v']=it['v']+(d-E if it['link']==j else d)
PJ=P0.copy()
for k,e in M['zaklad'].items(): PJ[int(k)]+=np.array(e['d'])
lam,mu=lame_parameters(1800.,0.38)
def body_points(link,owner):
    pts=[it['v'] for it in items if it['link']==link and it['owner']==owner and it['kind']=='cad' and not it['frame']]
    return np.vstack(pts) if pts else None
def analyze(pid,cases):
    p=cat[pid]; reg=REG[pid]; R=np.array(reg['R']);t=np.array(reg['t']); L=reg['link']
    S=trimesh.load('/tmp/tisk/x/'+p['files']['stl'])
    nodes=None
    for kw in (dict(mindihedral=10,minratio=1.6,maxvolume=1.5,quality=True),dict(minratio=2.0,maxvolume=1.5,quality=True),dict(maxvolume=1.5,quality=False),dict(quality=False)):
        try:
            tg=tetgen.TetGen(S.vertices,S.faces); nodes,elems,*_=tg.tetrahedralize(order=1,verbose=0,**kw); break
        except Exception as ex: print('tetgen',kw,ex,file=sys.stderr)
    if nodes is None:
        import pymeshfix; mf=pymeshfix.MeshFix(S.vertices,S.faces); mf.repair(); tg=tetgen.TetGen(mf.points,mf.faces); nodes,elems,*_=tg.tetrahedralize(order=1,maxvolume=1.5,quality=True,verbose=0)
    mesh=F.MeshTet(nodes.T.copy(),elems.T.copy())
    toP=lambda q:(q-t)@R      # link → tisk (s = Rᵀ(q−t))
    vec=lambda v:v@R
    basis=F.Basis(mesh,F.ElementVector(F.ElementTetP1()))
    K=F.asm(linear_elasticity(lam,mu),basis)
    X=mesh.p.T
    out=[]
    for fixed_spec,load_owner,label in cases:
        fx=np.vstack([toP(body_points(*s)) for s in fixed_spec])
        d_fx,_=cKDTree(fx).query(X); fixn=np.where(d_fx<2.5)[0]
        lp=toP(body_points(L,load_owner)); d_l,_=cKDTree(lp).query(X); lon=np.where(d_l<2.0)[0]
        lon=np.setdiff1d(lon,fixn)
        if len(fixn)<10 or len(lon)<10: out.append(dict(kloub=label,chyba=f'málo uzlů fix {len(fixn)} zatížení {len(lon)}'));continue
        c=toP(PJ[load_owner][None,:])[0]; a=vec(AX[load_owner][None,:])[0]
        r=X[lon]-c; Ic=np.eye(3)*(r*r).sum()-r.T@r
        D=basis.get_dofs(nodes=fixn).all() if hasattr(basis.get_dofs(nodes=fixn),'all') else basis.get_dofs(nodes=fixn).flatten()
        sig=[]
        for k in range(6):
            Fv=np.zeros(3);Mv=np.zeros(3)
            if k<3: Fv[k]=1.0
            else: Mv[k-3]=1000.0   # 1 N·m = 1000 N·mm
            om=np.linalg.solve(Ic,Mv); f=Fv/len(lon)+np.cross(om,r)
            b=np.zeros(basis.N); 
            for ax in range(3): b[basis.nodal_dofs[ax,lon]]+=f[:,ax]
            u=F.solve(*F.condense(K,b,D=D))
            # napětí po prvcích
            ue=u[basis.element_dofs]  # (12,nelem)
            gb=basis.dx if False else None
            sig.append(stress(mesh,basis,u))
        sig=np.array(sig)  # (6,nelem,3,3)
        Fm,Mb,Mx=MX[load_owner]['F'],MX[load_owner]['Mb'],MX[load_owner]['Mx']
        rng=np.random.default_rng(1); best=np.zeros(sig.shape[1]); bz=np.zeros(sig.shape[1])
        u_=np.cross(a,[1,0,0]); u_=u_ if np.linalg.norm(u_)>.1 else np.cross(a,[0,1,0]); u_/=np.linalg.norm(u_); w_=np.cross(a,u_)
        for s in range(1500):
            fd=rng.normal(size=3); fd/=np.linalg.norm(fd); th=rng.uniform(0,2*np.pi)
            Mv=rng.choice([-1,1])*Mx*a+Mb*(np.cos(th)*u_+np.sin(th)*w_); Fv=Fm*fd
            coef=np.r_[Fv,Mv]; St=np.tensordot(coef,sig,1)
            vm=np.sqrt(0.5*((St[:,0,0]-St[:,1,1])**2+(St[:,1,1]-St[:,2,2])**2+(St[:,2,2]-St[:,0,0])**2)+3*(St[:,0,1]**2+St[:,1,2]**2+St[:,0,2]**2))
            best=np.maximum(best,vm); bz=np.maximum(bz,St[:,2,2])
        cen=X[mesh.t.T].mean(1); dfx,_=cKDTree(X[fixn]).query(cen); dl,_=cKDTree(X[lon]).query(cen)
        vol=np.abs(np.linalg.det(np.stack([X[mesh.t[1]]-X[mesh.t[0]],X[mesh.t[2]]-X[mesh.t[0]],X[mesh.t[3]]-X[mesh.t[0]]],1)))/6
        far=(dfx>3)&(dl>2)   # mimo ostrou hranu vetknutí a bodové vnášení zatížení
        def pct(v,m,q):
            o=np.argsort(v[m]); cv=np.cumsum(vol[m][o]); i=np.searchsorted(cv,cv[-1]*q); return float(v[m][o][min(i,len(o)-1)])
        i_max=np.argmax(np.where(far,best,0))
        out.append(dict(kloub=label,F=Fm,Mb=Mb,Mx=Mx,uzly_fix=int(len(fixn)),uzly_zat=int(len(lon)),prvku=int(sig.shape[1]),
            vm_max=float(best[far].max()),vm_99=pct(best,far,0.99),vm_995=pct(best,far,0.995),sz_max=float(bz[far].max()),sz_99=pct(bz,far,0.99),
            kde_max=cen[i_max].round(1).tolist(),kde_vzd_zat=float(dl[i_max]),kde_vzd_fix=float(dfx[i_max]),
            objem_nad_10=float(vol[far&(best>10)].sum()),objem_nad_20=float(vol[far&(best>20)].sum())))
        np.save(f'vm_{pid}_{load_owner}.npy',np.c_[cen,best,bz,dl,dfx])
    return out
def stress(mesh,basis,u):
    # P1 tetra: konstantní napětí v prvku
    X=mesh.p; T=mesh.t; U=u.reshape(-1,3) if False else None
    ux=u[basis.nodal_dofs]  # (3,nn)
    x=X[:,T]  # (3,4,ne)
    Dm=np.stack([x[:,1]-x[:,0],x[:,2]-x[:,0],x[:,3]-x[:,0]],axis=1)  # (3,3,ne) columns
    Dm=np.moveaxis(Dm,2,0); Dinv=np.linalg.inv(Dm)
    uu=ux[:,T]; Du=np.stack([uu[:,1]-uu[:,0],uu[:,2]-uu[:,0],uu[:,3]-uu[:,0]],axis=1); Du=np.moveaxis(Du,2,0)
    Gd=Du@Dinv; eps=0.5*(Gd+np.transpose(Gd,(0,2,1))); tr=np.trace(eps,axis1=1,axis2=2)
    return 2*mu*eps+lam*tr[:,None,None]*np.eye(3)
if __name__=='__main__':
    pid=sys.argv[1]; L=REG[pid]['link']
    ch=[j for j in range(22) if PAR[j]==L]
    if L==22: fixed=[(22,2),(22,12)]
    else: fixed=[(L,L)]
    cases=[(fixed,c,JN[c]) for c in ch if body_points(L,c) is not None]
    r=analyze(pid,cases)
    json.dump(r,open(f'fem_{pid}.json','w'),ensure_ascii=False)
    for x in r: print(pid,json.dumps(x,ensure_ascii=False))
