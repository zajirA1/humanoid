"""Lineární MKP nosných rámů – společné jádro pro etapy 4–8 (tetgen + scikit-fem, PETG plný materiál).

Síť: tetgen z povrchové sítě; `maxvol` omezuje objem prvku (jen s fixedvolume=True se v tetgenu opravdu uplatní).
Prvky: lineární (rad=1) nebo kvadratické čtyřstěny (rad=2, lépe vystihnou ohyb tenkých stěn).
Řešič: přímý rozklad do 250 tisíc neznámých, jinak sdružené gradienty s algebraickým multigridem (tuhé pohyby jako blízké jádro).
Zatížení: skupiny uzlů (úchyt serva, dlaň…), každá s jednotkovými stavy 3 síly + 3 momenty; sady skupin se kombinují
s náhodnými směry (nejhorší z n_komb kombinací) pro provoz (1,5× simulace) a mezní stav: moment v ose kloubu = blokovací moment
jeho serva, ohyb = větší z 1,5× simulace a blokovacího momentu serv dál v řetězci (Z['Mb_mezni']), síla 1,5× simulace.
"""
import sys, os
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kriteria as K

def _tet_proces(V_, F_, kw, cesta):
    import tetgen
    tg = tetgen.TetGen(V_, F_); nodes, elems, *_ = tg.tetrahedralize(order=1, verbose=0, **kw); np.savez(cesta, nodes=nodes, elems=elems)

def sit_tet(m, maxvol=None, minratio=2.0, presne=False):
    """Čtyřstěnná síť z uzavřené povrchové sítě (trimesh). Vrací (uzly, prvky) nebo (None, None).
    Tetgen běží v odděleném procesu – na některých sítích padá bez výjimky a strhl by celý výpočet."""
    import multiprocessing as mp, tempfile, os, pymeshfix
    ctx = mp.get_context('fork')
    # pořadí: požadovaná kvalita a velikost prvků, s opravou povrchu, mírnější kvalita, až nakonec bez kvality (hrubá síť, jen nouzově)
    kws = ([dict(minratio=minratio, maxvolume=maxvol, fixedvolume=True, quality=True), dict(minratio=max(minratio, 3.0), maxvolume=maxvol, fixedvolume=True, quality=True)] if maxvol else []) \
          + ([] if presne else [dict(minratio=minratio, quality=True), dict(minratio=3.0, quality=True), dict(quality=False)])   # presne: raději nic než hrubší síť
    V0, F0 = np.asarray(m.vertices, float), np.asarray(m.faces, int); opr = None
    for kw in kws:
        for oprava in (False, True):
            if oprava:
                if opr is None: mf = pymeshfix.MeshFix(V0, F0); mf.repair(); opr = (mf.points, mf.faces)
                V_, F_ = opr
            else: V_, F_ = V0, F0
            with tempfile.TemporaryDirectory() as td:
                cesta = os.path.join(td, 's.npz'); p = ctx.Process(target=_tet_proces, args=(V_, F_, kw, cesta)); p.start(); p.join()
                for f_ in ('_skipped.face', '_skipped.node'): Path(f_).unlink(missing_ok=True)
                if p.exitcode == 0 and os.path.exists(cesta):
                    z = np.load(cesta); return z['nodes'], z['elems']
    return None, None

def _tuhe_pohyby(basis):
    N = basis.N; X = basis.doflocs.T; comp = np.zeros(N, int)
    for c in range(3):
        comp[basis.nodal_dofs[c]] = c
        if basis.edge_dofs.size: comp[basis.edge_dofs[c]] = c
    c0 = X - X.mean(0); B = np.zeros((N, 6)); i = np.arange(N); B[i, comp] = 1
    rot = [np.c_[np.zeros(N), -c0[:, 2], c0[:, 1]], np.c_[c0[:, 2], np.zeros(N), -c0[:, 0]], np.c_[-c0[:, 1], c0[:, 0], np.zeros(N)]]
    for k in range(3): B[:, 3 + k] = rot[k][i, comp]
    return B

def _skew(r):
    A = np.zeros((3 * len(r), 3))
    A[0::3, 1], A[0::3, 2] = r[:, 2], -r[:, 1]; A[1::3, 0], A[1::3, 2] = -r[:, 2], r[:, 0]; A[2::3, 0], A[2::3, 1] = r[:, 1], -r[:, 0]
    return A

def _vm(S):   # S (..., 6): xx yy zz xy yz xz
    return np.sqrt(0.5 * ((S[..., 0] - S[..., 1]) ** 2 + (S[..., 1] - S[..., 2]) ** 2 + (S[..., 2] - S[..., 0]) ** 2) + 3 * (S[..., 3] ** 2 + S[..., 4] ** 2 + S[..., 5] ** 2))

class Uloha:
    """Sestavená úloha pro jedno vetknutí; jednotková řešení se ukládají (napětí v prvcích, posuny uzlů)."""
    def __init__(self, nodes, elems, vetknuti, rad=1, vzd=1.3, log=None, rtol=1e-7, iteracni_od=250000):
        import skfem as F
        from skfem.models.elasticity import linear_elasticity, lame_parameters
        self.lam, self.mu = lame_parameters(K.PETG['modul_MPa'], K.PETG['poisson']); self.rad = rad; self.log = log or (lambda *a, **k: None)
        self.mesh = F.MeshTet(np.ascontiguousarray(nodes.T), np.ascontiguousarray(elems.T)); self.X = self.mesh.p.T; nel = self.mesh.t.shape[1]
        el = F.ElementVector(F.ElementTetP1() if rad == 1 else F.ElementTetP2()); self.el = el
        # číslování neznámých je společné pro celou síť; tabulky bázových funkcí všech prvků (přes 1 GB) nejsou potřeba
        self.basis = F.Basis(self.mesh, el, elements=np.arange(min(nel, 4))) if rad == 1 else F.Basis(self.mesh, el); N = self.basis.N
        davka = 60000 if rad == 1 else 12000; Kk = None
        for a in range(0, nel, davka):
            b = F.Basis(self.mesh, el, elements=np.arange(a, min(nel, a + davka))); Ki = F.asm(linear_elasticity(self.lam, self.mu), b).tocsr()
            Kk = Ki if Kk is None else Kk + Ki
        self.fixn = np.unique(np.concatenate([np.where(cKDTree(f).query(self.X)[0] < vzd)[0] for f in vetknuti]))
        D = [self.basis.nodal_dofs[:, self.fixn].reshape(-1)]
        if rad == 2:
            fx = np.zeros(len(self.X), bool); fx[self.fixn] = True; e = self.mesh.edges; D.append(self.basis.edge_dofs[:, fx[e[0]] & fx[e[1]]].reshape(-1))
        D = np.unique(np.concatenate(D)); self.volne = np.setdiff1d(np.arange(N), D); Kc = Kk[self.volne][:, self.volne].tocsr(); del Kk
        self.N = N; self.nel = nel; self.log(f'  MKP: prvků {nel}, neznámých {len(self.volne)}, řád {rad}', flush=True)
        self.iteracni = len(self.volne) > iteracni_od; self.iterace = []
        if self.iteracni:
            import pyamg
            from scipy.sparse.linalg import cg
            Bn = _tuhe_pohyby(self.basis)[self.volne]
            ml = pyamg.smoothed_aggregation_solver(Kc, B=Bn, max_coarse=1500, strength=('symmetric', {'theta': 0.02}))
            Mp = ml.aspreconditioner(cycle='V')
            def res(b_):
                it = [0]
                x_, info = cg(Kc, b_, M=Mp, rtol=rtol, maxiter=1500, callback=lambda *_: it.__setitem__(0, it[0] + 1)); self.iterace.append((it[0], info)); return x_
            self.res = res
        else:
            from scipy.sparse.linalg import factorized
            self.res = factorized(Kc.tocsc())
        vol = np.abs(np.linalg.det(np.stack([self.X[self.mesh.t[1]] - self.X[self.mesh.t[0]], self.X[self.mesh.t[2]] - self.X[self.mesh.t[0]],
                                             self.X[self.mesh.t[3]] - self.X[self.mesh.t[0]]], 1))) / 6
        if rad == 1:
            self.npt = 1; self.cen = self.X[self.mesh.t.T].mean(1); self.vol = vol
            x = self.mesh.p[:, self.mesh.t]; Dm = np.moveaxis(np.stack([x[:, 1] - x[:, 0], x[:, 2] - x[:, 0], x[:, 3] - x[:, 0]], axis=1), 2, 0); self._Dinv = np.linalg.inv(Dm)
        else:   # napětí ve 4 Gaussových bodech prvku
            a_, b_ = 0.5854101966249685, 0.1381966011250105
            Q = np.array([[b_, b_, b_], [a_, b_, b_], [b_, a_, b_], [b_, b_, a_]]).T
            self._bq = F.Basis(self.mesh, el, quadrature=(Q, np.full(4, 1 / 24))); self.npt = 4
            self.cen = np.moveaxis(self._bq.global_coordinates().value, 0, 2).reshape(-1, 3) if hasattr(self._bq, 'global_coordinates') else np.repeat(self.X[self.mesh.t.T].mean(1), 4, axis=0)
            self.vol = np.repeat(vol / 4, 4)

    def uzly(self, body, vzd=1.3):
        return np.setdiff1d(np.where(cKDTree(body).query(self.X)[0] < vzd)[0], self.fixn)

    def napeti(self, u):
        lam, mu = self.lam, self.mu
        if self.rad == 1:
            ux = u[self.basis.nodal_dofs]; uu = ux[:, self.mesh.t]
            Du = np.moveaxis(np.stack([uu[:, 1] - uu[:, 0], uu[:, 2] - uu[:, 0], uu[:, 3] - uu[:, 0]], axis=1), 2, 0); G = Du @ self._Dinv
        else:
            g = self._bq.interpolate(u).grad; G = np.moveaxis(np.asarray(g), (2, 3), (0, 1)).reshape(-1, 3, 3)   # (nel*4, 3, 3)
        e = 0.5 * (G + np.transpose(G, (0, 2, 1))); tr = e[:, 0, 0] + e[:, 1, 1] + e[:, 2, 2]
        return np.stack([2 * mu * e[:, 0, 0] + lam * tr, 2 * mu * e[:, 1, 1] + lam * tr, 2 * mu * e[:, 2, 2] + lam * tr,
                         2 * mu * e[:, 0, 1], 2 * mu * e[:, 1, 2], 2 * mu * e[:, 0, 2]], 1).astype(np.float32)

    def prave_strany(self, uz, stred, jen_sily=False, smer=None):
        """Pravé strany jednotkových stavů skupiny uzlů: 3 síly (1 N) působící v bodě stred a 3 čisté momenty (1 N·m); se zadaným
        směrem jen 1 N tím směrem v bodě stred. Uzly nesou rovnoměrnou sílu a rozložení momentu kolem svého těžiště c, které je
        k c přepočtené tak, aby výslednice k bodu stred byla přesně (F, M): M_c = M + (stred − c) × F.
        (Do 10. 12. 2026 působila síla v těžišti uzlů a moment se rozkládal kolem bodu stred, takže nesl i vedlejší sílu –
        u úchytů vzdálených od osy dalšího kloubu to zkreslovalo napětí i poddajnost; viz overeni.py.)"""
        X = self.X[uz]; c = X.mean(0); r = X - c; Ic = np.eye(3) * (r * r).sum() - r.T @ r + np.eye(3) * 1e-6; out = []
        for k in range(1 if smer is not None else 3 if jen_sily else 6):
            Fv = np.zeros(3); Mv = np.zeros(3)
            if smer is not None: Fv = np.asarray(smer, float) / np.linalg.norm(smer)
            elif k < 3: Fv[k] = 1.0
            else: Mv[k - 3] = 1000.0
            Mc = Mv + np.cross(np.asarray(stred, float) - c, Fv)          # N·mm
            f = Fv / len(uz) + np.cross(np.linalg.solve(Ic, Mc), r); b = np.zeros(self.N)
            for ax in range(3): b[self.basis.nodal_dofs[ax, uz]] += f[:, ax]
            out.append(b[self.volne])
        return out

    def _vyres(self, b):
        u = np.zeros(self.N); u[self.volne] = self.res(b); return self.napeti(u), u[self.basis.nodal_dofs].T.astype(np.float32)

    def res_vse(self, RHS, procesu=None):
        """Řešení [(napětí, posuny uzlů)] pro seznam pravých stran. Iterační řešič běží ve dvou podprocesech, které sdílejí
        matici a multigrid (fork, bez kopie); když podproces spadne (paměť), dopočítá se to postupně."""
        global _UL
        if procesu is None: procesu = 2 if len(self.volne) <= int(os.environ.get('H22_MKP_SOUBEZNE_DO', '320000')) else 1   # větší úlohy ve dvou procesech nevejdou do 8 GB (0 = vždy postupně)
        if procesu > 1 and self.iteracni and len(RHS) >= 4:
            import multiprocessing as mp
            from concurrent.futures import ProcessPoolExecutor
            casti = [list(range(k, len(RHS), procesu)) for k in range(procesu)]; _UL = (self, RHS)
            try:
                with ProcessPoolExecutor(procesu, mp_context=mp.get_context('fork')) as ex: vys = list(ex.map(_res_davka, casti))
                out = [None] * len(RHS)
                for cast, it in vys:
                    for i, s_, u_ in cast: out[i] = (s_, u_)
                    self.iterace += it
                return out
            except Exception as e: self.log(f'  souběžné řešení selhalo ({type(e).__name__}), počítám postupně', flush=True)
            finally: _UL = None
        return [self._vyres(b) for b in RHS]

    def jednotkove(self, uz, stred, jen_sily=False, smer=None):
        """Jednotková řešení skupiny uzlů. Vrací [(napětí, posuny uzlů)]."""
        return self.res_vse(self.prave_strany(uz, stred, jen_sily, smer))

_UL = None
def _res_davka(idx):
    U, RHS = _UL; U.iterace = []
    return [(i,) + U._vyres(RHS[i]) for i in idx], U.iterace

def _nahodne(rng, G, stav):
    """Náhodný směr síly a ohybu skupiny, velikosti podle stavu. Vrací 6 (nebo 3) koeficientů jednotkových stavů."""
    Z = G['Z']; fF, fM = G['fak'][stav]; osa = np.asarray(G['osa'], float)
    if G.get('smer') is not None: return [fF * Z['F'] * rng.choice([-1, 1] if G.get('obousmerne') else [1])]
    fd = rng.normal(size=3); fd /= np.linalg.norm(fd); c = list(fF * Z['F'] * fd)
    if G.get('jen_sily'): return c
    th = rng.uniform(0, 2 * np.pi); u_ = np.cross(osa, [1, 0, 0]); u_ = u_ if np.linalg.norm(u_) > .1 else np.cross(osa, [0, 1, 0]); u_ /= np.linalg.norm(u_); w_ = np.cross(osa, u_)
    Mx = Z['stall'] if stav == 'mezni' and Z.get('stall', 0) > 0 else fM * Z['Mx']
    Mb = max(fM * Z['Mb'], Z.get('Mb_mezni', 0.0)) if stav == 'mezni' else fM * Z['Mb']   # Mb_mezni: blokovací moment serva dál v řetězci jde tímto úchytem jako ohyb
    return c + list(rng.choice([-1, 1]) * Mx * osa + Mb * (np.cos(th) * u_ + np.sin(th) * w_))

def vyhodnot(U, sady, tuhost=(), n_komb=250, pole=False):
    """U = Uloha; sady = {jméno: [skupina…]}, skupina = dict(nazev, body, stred, osa, Z, fak, jen_sily?, smer?).
    Vrací {jméno: dict(provoz, mezni, tuhost, …)}; s pole=True i pole využití po prvcích (pro růst)."""
    jedn = {}; uz = {}; RHS = []; kde = {}
    for sada in sady.values():
        for G in sada:
            if G['nazev'] in kde: continue
            n = U.uzly(G['body'], G.get('vzd', 1.3))
            if len(n) < 6: return dict(chyba=f'málo uzlů zatížení {G["nazev"]}: {len(n)}')
            b = U.prave_strany(n, np.asarray(G['stred'], float), G.get('jen_sily', False), G.get('smer'))
            uz[G['nazev']] = n; kde[G['nazev']] = (len(RHS), len(b)); RHS += b
    X_ = U.res_vse(RHS); del RHS
    for nazev, (o, c) in kde.items(): jedn[nazev] = X_[o:o + c]
    del X_
    blizko = np.concatenate([U.fixn] + list(uz.values())); far = cKDTree(U.X[blizko]).query(U.cen)[0] > 3
    vol = U.vol; M = K.MEZE; vysl = {}
    def pct(v, q):
        o = np.argsort(v[far]); cv = np.cumsum(vol[far][o]); i = np.searchsorted(cv, cv[-1] * q); return float(v[far][o][min(i, len(o) - 1)])
    for jmeno, sada in sady.items():
        out = {}; S = np.concatenate([np.stack([s for s, _ in jedn[G['nazev']]]) for G in sada])   # (n_jedn, nel*npt, 6)
        nk = 1 if all(G.get('smer') is not None and not G.get('obousmerne') for G in sada) else n_komb
        for stav in ('provoz', 'mezni'):
            rng = np.random.default_rng(1); best = np.zeros(S.shape[1], np.float32); bz = np.zeros((S.shape[1], 3), np.float32)
            for _ in range(nk):
                coef = np.array([c for G in sada for c in _nahodne(rng, G, stav)], np.float32); St = np.tensordot(coef, S, 1)
                best = np.maximum(best, _vm(St)); bz = np.maximum(bz, St[:, :3])
            out[stav] = dict(vm_995=pct(best, .995), sz_995_xyz=[pct(bz[:, k], .995) for k in range(3)], vm_max=float(best[far].max()))
            if pole: out['_' + stav] = best
        if pole: out['_pole'] = (U.cen, np.maximum(out.pop('_provoz') / M['provoz_vm'], out.pop('_mezni') / M['mezni_vm']), far)
        tuh = {}
        if tuhost and not hasattr(U, '_w_uzlu'):   # objem materiálu příslušející uzlu (čtvrtina objemu sousedních čtyřstěnů)
            ve = U.vol if U.rad == 1 else U.vol.reshape(-1, 4).sum(1); U._w_uzlu = np.zeros(len(U.X)); np.add.at(U._w_uzlu, U.mesh.t.T.ravel(), np.repeat(ve / 4, 4))
        for G in sada:
            if G['nazev'] not in tuhost: continue
            # tuhý pohyb úchytu = pohyb materiálu úchytu: posun a natočení vážené objemem uzlů (od 10. 12. 2026). Se stejnými vahami uzlů
            # určovaly natočení husté shluky malých prvků u ostrých hran a tenkých stěn (boční rameno: 4,0° místo 1,0° na téže síti).
            l = uz[G['nazev']]; wl = U._w_uzlu[l]; c_ = (wl[:, None] * U.X[l]).sum(0) / wl.sum(); r_ = U.X[l] - c_
            sw = np.sqrt(np.repeat(wl / wl.mean(), 3)); A_ = _skew(r_) * sw[:, None]; rng = np.random.default_rng(2)
            D = []   # posun a natočení skupiny G od každého jednotkového stavu sady
            for H_ in sada:
                for _, uu in jedn[H_['nazev']]:
                    ul = uu[l]; tr = (wl[:, None] * ul).sum(0) / wl.sum(); D.append(np.r_[tr, np.linalg.lstsq(A_, (ul - tr).reshape(-1) * sw, rcond=None)[0]])
            D = np.array(D); mt = mr = 0.0
            for _ in range(n_komb):
                coef = np.array([c for H_ in sada for c in _nahodne(rng, H_, 'provoz')]); d = coef @ D
                mt = max(mt, float(np.linalg.norm(d[:3]))); mr = max(mr, float(np.degrees(np.linalg.norm(d[3:]))))
            tuh[G['nazev']] = dict(posun_mm=mt, natoceni_deg=mr, hodnotit_natoceni=not G.get('bez_natoceni', False),
                                   # poddajnost pro řetězec (etapa 7): řádek = jednotkový stav (1 N, 1 N·m kolem středu skupiny, pořadí skupin sady),
                                   # sloupce = posun (mm) a natočení (rad) skupiny G jako tuhého tělesa kolem jejího těžiště
                                   D=D.tolist(), teziste=c_.tolist(),
                                   radky=[[H_['nazev'], k, np.asarray(H_['stred'], float).tolist()] for H_ in sada for k in range(len(jedn[H_['nazev']]))])
        out['tuhost'] = tuh; out['prvku'] = int(U.nel); out['neznamych'] = int(len(U.volne)); out['rad'] = U.rad; vysl[jmeno] = out
    return vysl

def smer_tisku(vysl_sad):
    """Osa (x, y, z článku) jako svislý směr tisku, při které je tah napříč vrstvami nejmenší vůči mezím. vysl_sad = seznam výsledků sad."""
    M = K.MEZE
    return min(range(3), key=lambda k: max(max(r['provoz']['sz_995_xyz'][k] / M['provoz_z'], r['mezni']['sz_995_xyz'][k] / M['mezni_z']) for r in vysl_sad))

def kriteria(vysl_sad, rezerva_tuhosti=1.0):
    """Splnění pevnosti (provoz, mezní stav) a tuhosti pro seznam výsledků sad. Vrací (směr tisku, dict splnění, dict hodnot)."""
    M = K.MEZE; k = smer_tisku(vysl_sad)
    h = dict(provoz_vm=max(r['provoz']['vm_995'] for r in vysl_sad), provoz_napric=max(r['provoz']['sz_995_xyz'][k] for r in vysl_sad),
             mezni_vm=max(r['mezni']['vm_995'] for r in vysl_sad), mezni_napric=max(r['mezni']['sz_995_xyz'][k] for r in vysl_sad),
             posun_mm=max([t['posun_mm'] for r in vysl_sad for t in r['tuhost'].values()] or [0.0]),
             natoceni_deg=max([t['natoceni_deg'] for r in vysl_sad for t in r['tuhost'].values() if t.get('hodnotit_natoceni', True)] or [0.0]))
    s = dict(provoz_vm=h['provoz_vm'] <= M['provoz_vm'], provoz_napric=h['provoz_napric'] <= M['provoz_z'], mezni_vm=h['mezni_vm'] <= M['mezni_vm'],
             mezni_napric=h['mezni_napric'] <= M['mezni_z'], posun=h['posun_mm'] <= rezerva_tuhosti * M['posun_mm'], natoceni=h['natoceni_deg'] <= rezerva_tuhosti * M['natoceni_deg'])
    return 'xyz'[k], s, h
