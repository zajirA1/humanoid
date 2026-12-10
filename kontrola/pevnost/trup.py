"""Etapa 4 – nosný rám trupu: zesílení do volného prostoru, MKP s více úchyty, pád přes chrániče.

python3 -I kontrola/pevnost/trup.py [--kroky 8] [--vystup zdroj/pevnost/ukoly/trup.json] [--stl /tmp/stl]

Stejný postup jako u paží (kontrola/pevnost/paze.py): volný prostor = ostatní díly ve všech polohách úkolů (obě strany) s odstupem 2 mm,
vlastní díly trupu (serva kyčlí, ramen, krku, baterie, řízení, kryty) 0,5 mm, přístup šroubovákem k průchozím šroubům pouzder.
Navíc se z rámu odebere materiál, který dnes zasahuje do vlastních dílů (přetvoření rámu R16 posunem ramenních serv – 8 varování rozpisu).
Zatížení (provoz 1,5×, mezní stav blokovací moment 3× jmenovitý; všechny úchyty najednou, nejhorší z 250 kombinací směrů):
  A  oboustranná opora v kyčlích (vetknutí průchozích šroubů obou serv kyčlí), zatížení ramena L+P, krk, baterie a řízení;
  B  stoj na jedné noze: vetknutí v kyčli stojné nohy (její reakce = vše nad ní), pravá kyčel nese švihovou nohu, k tomu ramena, krk,
     baterie (zrcadlově stejné – rám je souměrný);
  C  pád přes chránič (mezní stav): síla chrániče × podíl hmotnosti nohou (zbytek zabrzdí setrvačnost trupu), bok / předek / záda, opora v kyčlích.
Úchyty serv: průchozí šroub a dosedací plochy pouzdra v kapse rámu (do 1,3 mm od pouzdra).
Tuhost: posun a natočení úchytů ramen proti kyčlím v provozu (A, B) do 0,5 mm a 0,5°.
"""
import sys, json, argparse, itertools, warnings
from pathlib import Path
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prepocet as P, kriteria as K
import paze as PZ
warnings.filterwarnings('ignore')
H = 0.75
KRYTY = False
PZ.H = H
STALL = 3 * 0.980665
ZAT = {   # nejhorší ze všech úkolů (zdroj/pevnost/ukoly), F N, Mb N·m, Mx N·m
    'rameno': dict(F=17.19, Mb=1.057, Mx=1.033, stall=STALL),
    'kycel': dict(F=34.54, Mb=1.998, Mx=1.008, stall=STALL),
    'krk': dict(F=2.88, Mb=0.196, Mx=0.007, stall=3 * 0.104),
    'kycel_svih': dict(F=0.76 * 9.81 * 1.5, Mb=0.76 * 9.81 * 0.12 * 1.5, Mx=0.3, stall=STALL),   # švihová noha: váha nohy 0,76 kg, těžiště ~120 mm, dynamika 1,5×
    'baterie': dict(F=0.45 * 9.81 * 2, Mb=0.0, Mx=0.0, stall=0.0),   # baterie a řízení ~0,45 kg, dynamika 2 g
}
PAD_N = 563.0          # největší špička dopadu přes chránič 15 mm (pád na bok, zdroj/pevnost/ukoly/pad.json)
PODIL_NOHY = 1.52 / 3.03

def body(items, klic, owner=None):
    return np.vstack([PZ.vzorky(it['v'], it['f'], 0.5) for it in items if it['link'] == 22 and klic in it['key'] and (owner is None or it['owner'] == owner)])

def prekazky(data, items, Q, mriz):
    Pm, Em = np.array(data['P']), np.array(data['E']); I9 = list(np.eye(3).reshape(-1)) + [0, 0, 0]
    ram = [it for it in items if it['frame'] and it['link'] == 22][0]
    lo, hi = ram['v'].min(0) - 10, ram['v'].max(0) + 10; shape = np.ceil((hi - lo) / H).astype(int) + 1
    pohyb = np.zeros(shape, bool); vl = np.zeros(shape, bool); S = {}
    def vz(it):
        if id(it) not in S: S[id(it)] = PZ.vzorky(it['v'], it['f'], 1.2).astype(np.float32)
        return S[id(it)]
    def rohy(v):
        a_, b_ = v.min(0), v.max(0); return np.array([[x, y, z] for x in (a_[0], b_[0]) for y in (a_[1], b_[1]) for z in (a_[2], b_[2])])
    for it in items:
        if it is not ram and it['link'] == 22: vl |= PZ.do_mrizky(vz(it), lo, shape)
    poz = list(Q[::2])
    for sous in ((0, 1), (8, 9), (18, 19), (2, 3, 4), (12, 13, 14)):
        for vals in itertools.product(*[np.linspace(*mriz[j], 7 if len(sous) == 3 else 11) for j in sous]):
            q = np.zeros(22); q[list(sous)] = vals; poz.append(q)
    BB = {id(it): rohy(it['v']) for it in items}
    for q in poz:
        w = P.fk(list(q), I9, Pm, Em)
        for it in items:
            if it['link'] == 22: continue
            c = PZ.lokalni(w, 22, it['link'], BB[id(it)])
            if np.any(c.max(0) < lo) or np.any(c.min(0) > hi): continue
            pohyb |= PZ.do_mrizky(PZ.lokalni(w, 22, it['link'], vz(it)), lo, shape)
    return ram, vl, pohyb, lo, hi, shape, len(poz)

def pristup(items, lo, shape, delka=30.0, r=3.0):
    import trimesh
    zak = np.zeros(shape, bool)
    g = np.stack(np.meshgrid(*[lo[i] + H * np.arange(shape[i]) for i in range(3)], indexing='ij'), -1).astype(np.float32)
    for it in items:
        if it['link'] != 22 or 'case_screw' not in it['key']: continue
        for c in trimesh.Trimesh(it['v'], it['f'], process=True).split(only_watertight=False):
            v = c.vertices; m_ = v.mean(0); u = np.linalg.svd(v - m_)[2][0]; t = (v - m_) @ u; a_, b_ = t.min(), t.max()
            d = g - m_.astype(np.float32); tt = d @ u.astype(np.float32); rr = np.linalg.norm(d - tt[..., None] * u.astype(np.float32), axis=-1)
            for s0, s1 in ((b_, b_ + delka), (a_ - delka, a_)): zak |= (tt >= s0) & (tt <= s1) & (rr <= r)
    return zak

def mkp_trup(m, skupiny_fix, sady, hledat_tuhost=()):
    """skupiny_zat: [(nazev, body, stred, osa, Z, faktory)], vrací max. napětí a posuny skupin."""
    import tetgen, skfem as F, pymeshfix
    from skfem.models.elasticity import linear_elasticity, lame_parameters
    from scipy.sparse.linalg import factorized
    lam, mu = lame_parameters(K.PETG['modul_MPa'], K.PETG['poisson'])
    nodes = None; mf = pymeshfix.MeshFix(m.vertices, m.faces); mf.repair()
    for V_, F_ in ((m.vertices, m.faces), (mf.points, mf.faces)):
        for kw in (dict(minratio=2.0, maxvolume=25.0, quality=True), dict(maxvolume=25.0, quality=False), dict(quality=False)):
            if KRYTY and kw.get('quality'): continue
            try: tg = tetgen.TetGen(V_, F_); nodes, elems, *_ = tg.tetrahedralize(order=1, verbose=0, **kw); break
            except Exception: pass
        if nodes is not None: break
    if nodes is None: return dict(chyba='síť MKP se nepodařilo vytvořit')
    mesh = F.MeshTet(nodes.T.copy(), elems.T.copy()); basis = F.Basis(mesh, F.ElementVector(F.ElementTetP1())); print('  prvků', elems.shape[0], flush=True)
    Kk = F.asm(linear_elasticity(lam, mu), basis); X = mesh.p.T
    fixn = np.unique(np.concatenate([np.where(cKDTree(f).query(X)[0] < 1.3)[0] for f in skupiny_fix]))
    D = basis.get_dofs(nodes=fixn).all() if hasattr(basis.get_dofs(nodes=fixn), 'all') else basis.get_dofs(nodes=fixn).flatten()
    volne = np.setdiff1d(np.arange(basis.N), D); Kc = Kk[volne][:, volne].tocsr()
    if len(volne) > 250000:   # velká síť: iterační řešič (AMG + CG s tuhými pohyby), přímý rozklad by se nevešel do paměti
        import pyamg
        from scipy.sparse.linalg import cg
        ml = pyamg.smoothed_aggregation_solver(Kc, B=PZ.tuhe_pohyby(X, basis, volne), max_coarse=2000)
        Mp = ml.aspreconditioner(cycle='V')
        def res(b_):
            x_, info_ = cg(Kc, b_, M=Mp, rtol=1e-8, maxiter=800)
            return x_
    else:
        res = factorized(Kc.tocsc())
    sig = []; dis = []; info = []; lon_all = []; vid = {}; US = []
    skupiny_zat = []
    for sada in sady.values():
        for gz in sada:
            if gz[0] not in vid: vid[gz[0]] = len(skupiny_zat); skupiny_zat.append(gz)
    for nazev, pts, stred, osa, Z, fak in skupiny_zat:
        lon = np.setdiff1d(np.where(cKDTree(pts).query(X)[0] < 1.3)[0], fixn); lon_all.append(lon)
        if len(lon) < 6: return dict(chyba=f'málo uzlů zatížení {nazev}: {len(lon)}')
        r = X[lon] - stred; Ic = np.eye(3) * (r * r).sum() - r.T @ r + np.eye(3) * 1e-6
        for k in range(6):
            Fv = np.zeros(3); Mv = np.zeros(3)
            if k < 3: Fv[k] = 1.0
            else: Mv[k - 3] = 1000.0
            om = np.linalg.solve(Ic, Mv); f = Fv / len(lon) + np.cross(om, r); b = np.zeros(basis.N)
            for ax in range(3): b[basis.nodal_dofs[ax, lon]] += f[:, ax]
            u = np.zeros(basis.N); u[volne] = res(b[volne]); sig.append(PZ.napeti(mesh, basis, u, lam, mu).astype(np.float32)); US.append(u[basis.nodal_dofs].T.astype(np.float32))
            dis.append([(u[basis.nodal_dofs][:, l].T.mean(0), np.linalg.lstsq(PZ.skew_stack(X[l] - X[l].mean(0)), (u[basis.nodal_dofs][:, l].T - u[basis.nodal_dofs][:, l].T.mean(0)).reshape(-1), rcond=None)[0]) for l in [lon]])
        info.append((nazev, stred, osa, Z, fak, len(lon)))
    sig = np.array(sig); cen = X[mesh.t.T].mean(1); dis2 = {}
    for h in range(len(info)):
        for g in range(len(info)):
            l = lon_all[g]; r_ = X[l] - X[l].mean(0); A_ = PZ.skew_stack(r_); lst = []
            for k in range(6):
                ul = US[6 * h + k][l]; tr = ul.mean(0); lst.append((tr, np.linalg.lstsq(A_, (ul - tr).reshape(-1), rcond=None)[0]))
            dis2[(h, g)] = lst
    del US
    blizko = np.concatenate([fixn] + lon_all)
    far = cKDTree(X[blizko]).query(cen)[0] > 3
    vol = np.abs(np.linalg.det(np.stack([X[mesh.t[1]] - X[mesh.t[0]], X[mesh.t[2]] - X[mesh.t[0]], X[mesh.t[3]] - X[mesh.t[0]]], 1))) / 6
    vysl = {}
    for jmeno, sada in sady.items():
        idx = [vid[gz[0]] for gz in sada]; out = {}
        for stav in ('provoz', 'mezni'):
            rng = np.random.default_rng(1); best = np.zeros(sig.shape[1], np.float32); bz = np.zeros((sig.shape[1], 3), np.float32)
            sub = np.concatenate([np.arange(6 * g, 6 * g + 6) for g in idx]); sg = sig[sub]
            for s_ in range(250):
                coef = []
                for g in idx:
                    nazev, stred, osa, Z, fak, _ = info[g]; fF, fM = fak[stav]
                    fd = rng.normal(size=3); fd /= np.linalg.norm(fd); th = rng.uniform(0, 2 * np.pi)
                    u_ = np.cross(osa, [1, 0, 0]); u_ = u_ if np.linalg.norm(u_) > .1 else np.cross(osa, [0, 1, 0]); u_ /= np.linalg.norm(u_); w_ = np.cross(osa, u_)
                    Mx = (Z['stall'] if stav == 'mezni' and Z['stall'] > 0 else fM * Z['Mx'])
                    coef += list(fF * Z['F'] * fd) + list(rng.choice([-1, 1]) * Mx * osa + fM * Z['Mb'] * (np.cos(th) * u_ + np.sin(th) * w_))
                St = np.tensordot(np.array(coef, np.float32), sg, 1)
                vm = np.sqrt(0.5 * ((St[:, 0, 0] - St[:, 1, 1]) ** 2 + (St[:, 1, 1] - St[:, 2, 2]) ** 2 + (St[:, 2, 2] - St[:, 0, 0]) ** 2) + 3 * (St[:, 0, 1] ** 2 + St[:, 1, 2] ** 2 + St[:, 0, 2] ** 2))
                best = np.maximum(best, vm); bz = np.maximum(bz, np.stack([St[:, 0, 0], St[:, 1, 1], St[:, 2, 2]], 1))
            def pct(v, q):
                o = np.argsort(v[far]); cv = np.cumsum(vol[far][o]); i = np.searchsorted(cv, cv[-1] * q); return float(v[far][o][min(i, len(o) - 1)])
            out[stav] = dict(vm_995=pct(best, .995), sz_995_xyz=[pct(bz[:, k], .995) for k in range(3)], vm_max=float(best[far].max()))
            out['_pole_' + stav] = best.copy()
        out['_pole'] = (cen, np.maximum(out.pop('_pole_provoz') * 1.5 / K.MEZE['provoz_vm'], out.pop('_pole_mezni') / K.MEZE['mezni_vm']), far)
        tuh = {}
        for g in idx:   # posun a natočení úchytu g od všech zatížení sady najednou, nejhorší z 250 kombinací směrů (provoz)
            nazev = info[g][0]
            if nazev not in hledat_tuhost: continue
            rng = np.random.default_rng(2); mt = 0; mr = 0
            for s_ in range(250):
                tr = np.zeros(3); ro = np.zeros(3)
                for h in idx:
                    _, stred, osa, Z, fak, _ = info[h]; fF, fM = fak['provoz']
                    fd = rng.normal(size=3); fd /= np.linalg.norm(fd); th = rng.uniform(0, 2 * np.pi)
                    u_ = np.cross(osa, [1, 0, 0]); u_ = u_ if np.linalg.norm(u_) > .1 else np.cross(osa, [0, 1, 0]); u_ /= np.linalg.norm(u_); w_ = np.cross(osa, u_)
                    c6 = np.r_[fF * Z['F'] * fd, rng.choice([-1, 1]) * fM * Z['Mx'] * osa + fM * Z['Mb'] * (np.cos(th) * u_ + np.sin(th) * w_)]
                    for k in range(6):
                        d_tr, d_ro = dis2[(h, g)][k]; tr += c6[k] * d_tr; ro += c6[k] * d_ro
                mt = max(mt, np.linalg.norm(tr)); mr = max(mr, np.degrees(np.linalg.norm(ro)))
            tuh[nazev] = dict(posun_mm=float(mt), natoceni_deg=float(mr))
        out['tuhost'] = tuh; out['prvku'] = int(sig.shape[1]); out['uzly_vetknuti'] = int(len(fixn)); vysl[jmeno] = out
    return vysl

def hodnoceni(rA, rB, rC):
    M = K.MEZE
    k = min(range(3), key=lambda k: max(max(r['provoz']['sz_995_xyz'][k] for r in (rA, rB)) / M['provoz_z'],
                                       max(r['mezni']['sz_995_xyz'][k] for r in (rA, rB, rC)) / M['mezni_z']))
    kr = dict(provoz_vm=max(rA['provoz']['vm_995'], rB['provoz']['vm_995']) <= M['provoz_vm'],
              provoz_napric=max(rA['provoz']['sz_995_xyz'][k], rB['provoz']['sz_995_xyz'][k]) <= M['provoz_z'],
              mezni_vm=max(r['mezni']['vm_995'] for r in (rA, rB, rC)) <= M['mezni_vm'],
              mezni_napric=max(r['mezni']['sz_995_xyz'][k] for r in (rA, rB, rC)) <= M['mezni_z'],
              tuhost=all(t['posun_mm'] <= M['posun_mm'] and t['natoceni_deg'] <= M['natoceni_deg'] for r in (rA, rB) for t in r['tuhost'].values()))
    return 'xyz'[k], kr

def main():
    a = argparse.ArgumentParser(); a.add_argument('--kroky', type=int, default=8); a.add_argument('--vystup'); a.add_argument('--stl'); a.add_argument('--kryty', action='store_true'); x = a.parse_args()
    data, items = PZ.nacti(); Q = PZ.polohy(data); mriz = PZ.rozsahy(Q)
    cache = Path('/tmp/trup_prekazky.npz')  # stejné pro obě varianty
    if cache.exists():
        z = np.load(cache); vl, pohyb, lo, hi = z['vl'], z['pohyb'], z['lo'], z['hi']; shape = np.array(vl.shape); npoz = int(z['npoz'])
        ram = [it for it in items if it['frame'] and it['link'] == 22][0]
    else:
        ram, vl, pohyb, lo, hi, shape, npoz = prekazky(data, items, Q, mriz); np.savez_compressed(cache, vl=vl, pohyb=pohyb, lo=lo, hi=hi, npoz=npoz)
    occ = PZ.voxel_ram(ram, lo, shape)
    global KRYTY; KRYTY = x.kryty
    if x.kryty:   # hrudní a zádový kryt nosné: přišroubované k rámu, tvoří s ním uzavřenou skříň
        kr = [it for it in items if it['link'] == 22 and it['kind'] == 'cover' and any(k_ in it['key'] for k_ in ('chest', 'back'))]
        for it in kr:
            import trimesh
            mm = trimesh.Trimesh(it['v'], it['f'], process=True); occ |= PZ.do_mrizky(mm.voxelized(H).fill().points, lo, shape)
        vl = vl & ~ndimage.binary_dilation(np.any([PZ.do_mrizky(PZ.vzorky(it['v'], it['f'], 0.5), lo, shape) for it in kr], axis=0), iterations=2)
        occ = ndimage.binary_closing(occ, iterations=2)
    vo = ndimage.binary_fill_holes(ndimage.binary_closing(vl, iterations=2)); bl_v = ndimage.distance_transform_edt(~vo) * H <= PZ.ODSTUP_VLASTNI
    kolize = occ & bl_v; occ0 = occ.copy(); occ = occ & ~bl_v   # odebrat zásah do vlastních dílů
    lab, n = ndimage.label(occ); sizes = ndimage.sum(occ, lab, range(1, n + 1)); occ = lab == (1 + int(np.argmax(sizes)))
    print(f'trup: poloh {npoz}, voxelů překážek {int(pohyb.sum())}, rám {int(occ0.sum())}, odebráno kvůli kolizím {int(kolize.sum())}', flush=True)
    zak = pristup(items, lo, shape)
    _, volno = PZ.zesil(occ, vl, pohyb, lo, shape, 0.0, zak)
    Pm = np.array(data['P'])
    # úchyt serva = průchozí šroub + dosedací plochy pouzdra v kapse rámu (jeden šroub sám by byl kloub)
    fixL, fixP = body(items, '', 2), body(items, '', 12)
    ramL, ramP, krk = body(items, '', 8), body(items, '', 18), body(items, '', 0)
    bat = np.vstack([body(items, 'podlozka_baterie'), body(items, 'pasek_baterie')])
    fak = dict(provoz=(1.5, 1.5), mezni=(1.5, 1.5))
    zr = lambda n_, p_, j, Z: (n_, p_, Pm[j], np.array(P.AX[j], float), Z, fak)
    zatA = [zr('rameno L', ramL, 8, ZAT['rameno']), zr('rameno P', ramP, 18, ZAT['rameno']), zr('krk', krk, 0, ZAT['krk']),
            ('baterie', bat, bat.mean(0), np.array([0, 0, 1.0]), ZAT['baterie'], fak)]
    zatB = zatA + [zr('kyčel P', fixP, 12, ZAT['kycel_svih'])]
    # pád: plošky chráničů na povrchu rámu (bok u ramene, hruď, záda)
    import trimesh
    def ploska(m, maska):
        v = m.vertices; return v[maska(v)]
    new = occ.copy(); rows = []; stl = Path(x.stl) if x.stl else None
    if stl: stl.mkdir(parents=True, exist_ok=True)
    for k in range(x.kroky + 1):
        for var in (dict(), dict(sigma=1.0, plochy=50000, taubin=10), dict(sigma=0.85, plochy=30000, taubin=3)):
            var = dict(dict(plochy=12000), **var); m = PZ.na_sit(new, lo, **var)
            Fb = PAD_N * PODIL_NOHY
            v_ = m.vertices; pas = (v_[:, 2] > 420) & (v_[:, 2] < 480); hor = v_[:, 2] > 455
            pb = v_[hor & (v_[:, 0] > v_[hor, 0].max() - 6)]
            pp = v_[pas & (v_[:, 1] < v_[pas, 1].min() + 6)]
            pz = v_[pas & (v_[:, 1] > v_[pas, 1].max() - 6)]
            padfak = dict(provoz=(0.0, 0.0), mezni=(1.0, 0.0))
            zatC = [('pád bok', pb, pb.mean(0), np.array([1.0, 0, 0]), dict(F=Fb, Mb=0, Mx=0, stall=0), padfak),
                    ('pád předek', pp, pp.mean(0), np.array([0, 1.0, 0]), dict(F=PAD_N * 0.5 * PODIL_NOHY, Mb=0, Mx=0, stall=0), padfak),
                    ('pád záda', pz, pz.mean(0), np.array([0, 1.0, 0]), dict(F=PAD_N * 0.5 * PODIL_NOHY, Mb=0, Mx=0, stall=0), padfak)]
            r2 = mkp_trup(m, [fixL, fixP], dict(A=zatA, C=zatC), hledat_tuhost=('rameno L', 'rameno P'))
            if 'chyba' in r2: print(r2); continue
            rB = mkp_trup(m, [fixL], dict(B=zatB), hledat_tuhost=('rameno L', 'rameno P', 'kyčel P'))
            if 'chyba' in rB: print(rB); continue
            rA, rC, rB = r2['A'], r2['C'], rB['B']; break
        if 'chyba' in r2 or 'chyba' in rB: rows.append(dict(krok=k, chyba='síť nebo uzly')); break
        cenA, vmA, _ = rA.pop('_pole'); cenB, vmB, _ = rB.pop('_pole'); cenC, vmC, _ = rC.pop('_pole')
        smer, kr = hodnoceni(rA, rB, rC); ok = all(kr.values())
        row = dict(krok=k, objem_cm3=float(m.volume / 1000), A=rA, B=rB, C=rC, smer_tisku=smer, kriteria=kr, splneno=ok); rows.append(row)
        tA = max([t['posun_mm'] for r in (rA, rB) for t in r['tuhost'].values()]); nA = max([t['natoceni_deg'] for r in (rA, rB) for t in r['tuhost'].values()])
        print('trup krok', k, 'objem', round(m.volume / 1000, 1), 'tisk', smer, 'provoz A/B', round(rA['provoz']['vm_995'], 1), round(rB['provoz']['vm_995'], 1),
              'mezní A/B/C', round(rA['mezni']['vm_995'], 1), round(rB['mezni']['vm_995'], 1), round(rC['mezni']['vm_995'], 1), 'posun', round(tA, 3), 'nat', round(nA, 3),
              {k_: v for k_, v in kr.items() if not v}, 'OK' if ok else '', flush=True)
        if stl: m.export(stl / f'trup{"-kryty" if x.kryty else ""}-k{k}.stl')
        if x.vystup: Path(x.vystup).write_text(json.dumps(dict(poloh=npoz, odebrano_cm3=float(kolize.sum() * H ** 3 / 1000), varianty=rows,
                                                           vybrano=next((r['krok'] for r in rows if r.get('splneno')), None)), ensure_ascii=False, indent=1))
        if ok or k == x.kroky: break
        # růst kolem nejnamáhanějších míst ze všech stavů (normované mezemi)
        cen = np.vstack([cenA, cenB, cenC]); sc = np.concatenate([vmA, vmB, vmC])
        hot = cen[sc >= np.quantile(sc, 0.80)]
        hv = ndimage.binary_dilation(PZ.do_mrizky(hot, lo, new.shape), iterations=int(round(2.0 / H)))
        d = ndimage.distance_transform_edt(~new) * H
        horsi = max(rA['provoz']['vm_995'], rB['provoz']['vm_995']) / K.MEZE['provoz_vm']; vr = 3.0 if horsi > 2 else 1.5
        add = (d <= vr) & volno & ndimage.binary_dilation(hv & new, iterations=int(round((vr + 1.0) / H)))
        new = new | add; lab, n = ndimage.label(new); new = lab == lab[tuple(np.argwhere(occ)[0])]
    np.savez_compressed('/tmp/trup_ram.npz', new=new, lo=lo)

if __name__ == '__main__': main()
