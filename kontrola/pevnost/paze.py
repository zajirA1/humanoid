"""Etapa 3 – nosné rámy paží: zesílení do volného prostoru, MKP proti kritériím, tuhost, hmotnost.

python3 -I kontrola/pevnost/paze.py [--ram 8,9,10] [--rust 2,4,6,8] [--vystup zdroj/pevnost/ukoly/paze.json] [--stl zdroj/pevnost/dily]

Postup pro rám článku L (levý; pravý je zrcadlový):
 1. Volný prostor v souřadnicích článku L: všechny ostatní díly robota ve všech polohách všech úkolů (přelez, chůze, otočení, sed,
    zvedání, vstání, zvednutí rukama) a v mřížce rozsahů sousedních kloubů, obou stran (pravá zrcadlená); odstup 2 mm od pohyblivých
    dílů, 0,5 mm od serv a pák na vlastním článku. Spodek předloktí se nezvětšuje (dlaň a čelist se opírají o schod a podlahu).
 2. Rám R16 se zesílí: přidá se materiál do volného prostoru do vzdálenosti g od původního rámu (voxely 0,5 mm), povrch se vyhladí.
 3. Lineární MKP (tetgen + scikit-fem, PETG E 1800 MPa, ν 0,38, plný materiál): vetknutí u pák vlastního kloubu, zatížení přes pouzdro
    serva dalšího kloubu (u předloktí přes dlaň a čelist), nejhorší z 250 směrů. Provoz = 1,5× špičky ze simulace, mezní stav = 1,5× síla
    a ohyb + blokovací moment serva (2,94 N·m). Tuhost = posun a natočení pouzdra dalšího serva v provozu.
 4. Vybere se nejmenší g, které splní kritéria (kontrola/pevnost/kriteria.py).
"""
import sys, json, gzip, argparse, warnings
from pathlib import Path
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost'))
import prepocet as P, tempo_schodu as T, ram, kriteria as K
warnings.filterwarnings('ignore')
H = 0.5            # voxel, mm
ODSTUP_POHYB = 2.0
ODSTUP_VLASTNI = 0.5
RO_PETG = 1.27e-3  # g/mm³
STALL = 3 * 0.980665
REZ_SITE = 0.9   # hrubá síť hledání podceňuje posun až o 20 % (ověřeno jemnou sítí) – tuhost se hledá s rezervou
ZATIZENI = {   # nejhorší ze všech úkolů, horší strana (zdroj/pevnost/ukoly, bez zrušených nástavců): F N, Mb N·m, Mx N·m
    8: dict(F=18.06, Mb=1.107, Mx=0.497, kloub='Rameno · boční zdvih'),
    9: dict(F=18.92, Mb=0.420, Mx=1.052, kloub='Loket'),
    10: dict(F=18.92, Mb=0.0, Mx=0.0, kloub='dlaň (opora při přelezu) a čelist (hák 0,75 kg)'),
}
DLAN = np.array([146.0, -12.0, 205.0]); CELIST = np.array([152.0, -13.0, 216.0])

def nacti():
    data = T.nacti_prizpusobeni((210,))[210]
    items = json.load(gzip.open(ROOT / 'kontrola/data/geometrie.json.gz', 'rt'))
    items = [dict(it, v=np.array(it['v'], float).reshape(-1, 3), f=np.array(it['f'], int).reshape(-1, 3)) for it in items]
    ram.prizpusob(items, data['edits'], P.PAR)
    for it in items:
        j = it['owner']; e = data['edits'].get(str(j)) if isinstance(j, int) else None
        if e and it['kind'] == 'cad' and not it['frame'] and j < 22:
            d = np.array(e['d']); E = np.array(e['E']); it['v'] = it['v'] + (d - E if it['link'] == j else d)
    return data, items

def vzorky(v, f, krok=1.0):
    out = [v]
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    n = (np.maximum(np.linalg.norm(b - a, axis=1), np.linalg.norm(c - a, axis=1)) / krok).astype(int) + 1
    for k in np.unique(n):
        if k < 2: continue
        sel = n == k; u, w = np.meshgrid(np.linspace(0, 1, k), np.linspace(0, 1, k)); m = (u + w) <= 1; u, w = u[m], w[m]
        A, B, C = a[sel], b[sel], c[sel]
        out.append((A[:, None, :] + u[None, :, None] * (B - A)[:, None, :] + w[None, :, None] * (C - A)[:, None, :]).reshape(-1, 3))
    return np.vstack(out)

def polohy(data):
    M = json.loads((ROOT / 'kontrola/data/model.json').read_text()); Q = [np.array(M['q'])[::4]]
    for p in ['chuze', 'otoceni', 'zvedani', 'sed']:
        Q.append(np.array(json.load(gzip.open(ROOT / f'zdroj/pevnost/pohyby/{p}.json.gz', 'rt'))['q'])[::4])
    U = ROOT / 'zdroj/pevnost/ukoly'
    if (U / 'vstavani.json').exists(): Q.append(np.array([v['q'] for v in json.loads((U / 'vstavani.json').read_text()) if v['mozna']]))
    if (U / 'ruka.json').exists():
        import ruka as RK
        for z in json.loads((U / 'ruka.json').read_text())['zved']:
            if z['mozne']: Q.append(np.array([z['q']]))
        Q.append(np.array([RK.q_zved(sh=0, el=-135, roll=0, hip=0, knee=0, ank=0)]))
    Q = np.vstack(Q)
    Q = np.vstack([Q, zrcadlo_q(Q)])   # obě strany: rám je pro levou i pravou paži stejný (zrcadlený)
    return Q

def zrcadlo_q(Q):
    Z = Q.copy()
    for j in range(2, 12): Z[:, j], Z[:, j + 10] = -Q[:, j + 10], -Q[:, j]
    Z[:, 0] = -Q[:, 0]; return Z

def rozsahy(Q):
    return {j: (float(Q[:, j].min()) - 5, float(Q[:, j].max()) + 5) for j in range(22)}

def lokalni(w, L, k, pts):
    R, t = w[k]; RL, tL = w[L]; return ((pts @ R.T + t) - tL) @ RL

def prekazky(data, items, L, mriz, Q):
    """Obsazenost voxelů v souřadnicích rámu L: pohyblivé díly ve všech polohách a vlastní díly článku L (serva, páky)."""
    import itertools
    Pm, Em = np.array(data['P']), np.array(data['E']); I9 = list(np.eye(3).reshape(-1)) + [0, 0, 0]
    ramL = [it for it in items if it['frame'] and it['link'] == L and it['v'][:, 0].mean() > 0][0]
    lo, hi = ramL['v'].min(0) - 12, ramL['v'].max(0) + 12; shape = np.ceil((hi - lo) / H).astype(int) + 1
    pohyb = np.zeros(shape, bool); vl = np.zeros(shape, bool)
    def rohy(v):
        a_, b_ = v.min(0), v.max(0); return np.array([[x, y, z] for x in (a_[0], b_[0]) for y in (a_[1], b_[1]) for z in (a_[2], b_[2])])
    S = {}
    def vz(it):
        if id(it) not in S: S[id(it)] = vzorky(it['v'], it['f'], 1.0).astype(np.float32)
        return S[id(it)]
    for it in items:
        if it is not ramL and it['link'] == L and np.all(rohy(it['v']).max(0) > lo) and np.all(rohy(it['v']).min(0) < hi):
            vl |= do_mrizky(vz(it), lo, shape)
    poz = list(Q); sous = [j for j in (L, L + 1, L + 2) if j <= 11]
    for vals in itertools.product(*[np.linspace(*mriz[j], 7 if len(sous) == 3 else 13) for j in sous]):
        q = np.zeros(22); q[sous] = vals; poz.append(q)
    BB = {id(it): rohy(it['v']) for it in items}
    for q in poz:
        w = P.fk(list(q), I9, Pm, Em)
        for it in items:
            if it is ramL or it['link'] == L: continue
            c = lokalni(w, L, it['link'], BB[id(it)])
            if np.any(c.max(0) < lo) or np.any(c.min(0) > hi): continue
            pohyb |= do_mrizky(lokalni(w, L, it['link'], vz(it)), lo, shape)
    return ramL, vl, pohyb, lo, hi, shape

def voxel_ram(ramL, lo, shape):
    import trimesh, pymeshfix
    m = trimesh.Trimesh(ramL['v'], ramL['f'], process=True)
    if not m.is_watertight:
        mf = pymeshfix.MeshFix(m.vertices, m.faces); mf.repair(); m = trimesh.Trimesh(mf.points, mf.faces)
    vg = m.voxelized(H).fill(); pts = vg.points
    return do_mrizky(pts, lo, shape)

def do_mrizky(pts, lo, shape):
    idx = np.round((pts - lo) / H).astype(int); ok = np.all((idx >= 0) & (idx < shape), axis=1)
    o = np.zeros(shape, bool); o[tuple(idx[ok].T)] = True; return o

def pristup(items, L, lo, shape, delka=30.0, r=3.0):
    """Volný přístup šroubovákem: válce v ose každého šroubu pák (vlastní servo) a průchozího šroubu dalšího serva, za oba konce."""
    import trimesh
    zak = np.zeros(shape, bool)
    g = np.stack(np.meshgrid(*[lo[i] + H * np.arange(shape[i]) for i in range(3)], indexing='ij'), -1)
    for it in items:
        if it['link'] != L or it['frame'] or it['v'][:, 0].mean() <= 0: continue
        if not (('horn_screws' in it['key'] and it['owner'] == L) or ('case_screw' in it['key'] and it['owner'] == L + 1)): continue
        for c in trimesh.Trimesh(it['v'], it['f'], process=True).split(only_watertight=False):
            v = c.vertices; m_ = v.mean(0); u = np.linalg.svd(v - m_)[2][0]; t = (v - m_) @ u; a_, b_ = t.min(), t.max()
            for s0, s1 in ((b_, b_ + delka), (a_ - delka, a_)):
                d = g - m_; tt = d @ u; rr = np.linalg.norm(d - tt[..., None] * u, axis=-1)
                zak |= (tt >= s0) & (tt <= s1) & (rr <= r)
    return zak

def zesil(occ, vlastni, pohyb, lo, shape, g, zakaz=None):
    bl_p = ndimage.distance_transform_edt(~pohyb) * H <= ODSTUP_POHYB
    vo = ndimage.binary_fill_holes(ndimage.binary_closing(vlastni, iterations=2))
    bl_v = ndimage.distance_transform_edt(~vo) * H <= ODSTUP_VLASTNI
    volno = ~(bl_p | bl_v)
    if zakaz is not None: volno &= ~zakaz
    d = ndimage.distance_transform_edt(~occ) * H
    new = occ | ((d <= g) & volno)
    lab, n = ndimage.label(new); new = lab == lab[tuple(np.argwhere(occ)[0])]   # jen souvislý celek s rámem
    return new, volno

def na_sit(new, lo, sigma=0.7, plochy=30000, taubin=6):
    import trimesh
    from skimage import measure
    pad = np.pad(new, 2).astype(float); pad = ndimage.gaussian_filter(pad, sigma)
    v, f, *_ = measure.marching_cubes(pad, 0.5, spacing=(H, H, H))
    v = v + lo - 2 * H
    m = trimesh.Trimesh(v, f[:, ::-1], process=True); trimesh.smoothing.filter_taubin(m, iterations=taubin)
    m = m.simplify_quadric_decimation(face_count=min(len(m.faces), plochy)) if len(m.faces) > plochy else m
    if m.body_count > 1:   # jen největší těleso (dutiny a odštěpky z vyhlazení pryč)
        parts = m.split(only_watertight=False); m = max(parts, key=lambda p: abs(p.volume))
    if m.volume < 0: m.invert()
    return m

def mkp(m, fix_pts, zat_pts, stred, osa, Z, puvodni=None):
    import tetgen, skfem as F
    from skfem.models.elasticity import linear_elasticity, lame_parameters
    lam, mu = lame_parameters(K.PETG['modul_MPa'], K.PETG['poisson'])
    nodes = None; import pymeshfix
    mf = pymeshfix.MeshFix(m.vertices, m.faces); mf.repair(); opr = (mf.points, mf.faces)
    for V_, F_ in ((m.vertices, m.faces), opr):
        for kw in (dict(minratio=2.0, maxvolume=4.0, quality=True), dict(maxvolume=4.0, quality=False), dict(quality=False)):
            try: tg = tetgen.TetGen(V_, F_); nodes, elems, *_ = tg.tetrahedralize(order=1, verbose=0, **kw); break
            except Exception: pass
        if nodes is not None: break
    if nodes is None: return dict(chyba='síť MKP se nepodařilo vytvořit')
    mesh = F.MeshTet(nodes.T.copy(), elems.T.copy()); basis = F.Basis(mesh, F.ElementVector(F.ElementTetP1()))
    Kk = F.asm(linear_elasticity(lam, mu), basis); X = mesh.p.T
    fixn = np.where(cKDTree(fix_pts).query(X)[0] < 1.2)[0]
    lon = np.setdiff1d(np.where(cKDTree(zat_pts).query(X)[0] < (2.0 if len(zat_pts) > 3000 else 1.2))[0], fixn)
    if False and puvodni is not None:   # jen styčné plochy původního rámu (šrouby a dosedací plochy zůstávají), ne přidaný materiál kolem serva
        occ, lo = puvodni; occ2 = ndimage.binary_dilation(occ, iterations=2)
        def uvnitr(ix):
            i = np.round((X[ix] - lo) / H).astype(int); ok = np.all((i >= 0) & (i < occ.shape), axis=1); r_ = np.zeros(len(ix), bool)
            r_[ok] = occ2[tuple(i[ok].T)]; return ix[r_]
        fixn = uvnitr(fixn); lon = uvnitr(lon)
    if len(fixn) < 10 or len(lon) < 10: return dict(chyba=f'málo uzlů: vetknutí {len(fixn)}, zatížení {len(lon)}')
    D = basis.get_dofs(nodes=fixn).flatten() if not hasattr(basis.get_dofs(nodes=fixn), 'all') else basis.get_dofs(nodes=fixn).all()
    r = X[lon] - stred; Ic = np.eye(3) * (r * r).sum() - r.T @ r
    sig = []; dis = []
    from scipy.sparse.linalg import factorized
    volne = np.setdiff1d(np.arange(basis.N), D); Kc = Kk[volne][:, volne]
    print('  prvků', mesh.t.shape[1], 'neznámých', len(volne), flush=True)
    if len(volne) > 250000:   # velká síť: iterační řešič (AMG + CG s tuhými pohyby), přímý rozklad by se nevešel do paměti
        import pyamg
        from scipy.sparse.linalg import cg
        Kc = Kc.tocsr(); ml = pyamg.smoothed_aggregation_solver(Kc, B=tuhe_pohyby(X, basis, volne), max_coarse=2000); Mp = ml.aspreconditioner(cycle='V')
        def res(b_):
            return cg(Kc, b_, M=Mp, rtol=1e-8, maxiter=1000)[0]
    else:
        res = factorized(Kc.tocsc())
    for k in range(6):
        Fv = np.zeros(3); Mv = np.zeros(3)
        if k < 3: Fv[k] = 1.0
        else: Mv[k - 3] = 1000.0
        om = np.linalg.solve(Ic, Mv); f = Fv / len(lon) + np.cross(om, r); b = np.zeros(basis.N)
        for ax in range(3): b[basis.nodal_dofs[ax, lon]] += f[:, ax]
        u = np.zeros(basis.N); u[volne] = res(b[volne]); sig.append(napeti(mesh, basis, u, lam, mu))
        ul = u[basis.nodal_dofs][:, lon].T; tr = ul.mean(0); rot = np.linalg.lstsq(np.c_[np.zeros((len(r), 0))] if False else skew_stack(r), (ul - tr).reshape(-1), rcond=None)[0]
        dis.append((tr, rot))
    sig = np.array(sig); cen = X[mesh.t.T].mean(1)
    far = (cKDTree(X[fixn]).query(cen)[0] > 3) & (cKDTree(X[lon]).query(cen)[0] > 2)
    vol = np.abs(np.linalg.det(np.stack([X[mesh.t[1]] - X[mesh.t[0]], X[mesh.t[2]] - X[mesh.t[0]], X[mesh.t[3]] - X[mesh.t[0]]], 1))) / 6
    u_ = np.cross(osa, [1, 0, 0]); u_ = u_ if np.linalg.norm(u_) > .1 else np.cross(osa, [0, 1, 0]); u_ /= np.linalg.norm(u_); w_ = np.cross(osa, u_)
    out = {}
    for stav, (fF, fM, Mx) in dict(provoz=(1.5, 1.5, 1.5 * Z['Mx']), mezni=(1.5, 1.5, STALL if Z['Mx'] > 0 else 3 * Z['Mx'])).items():
        rng = np.random.default_rng(1); best = np.zeros(sig.shape[1]); bz = np.zeros((sig.shape[1], 3)); posun = 0; nat = 0
        for s in range(250):
            fd = rng.normal(size=3); fd /= np.linalg.norm(fd); th = rng.uniform(0, 2 * np.pi)
            Mv = rng.choice([-1, 1]) * Mx * osa + fM * Z['Mb'] * (np.cos(th) * u_ + np.sin(th) * w_); Fv = fF * Z['F'] * fd
            coef = np.r_[Fv, Mv]; St = np.tensordot(coef, sig, 1)
            vm = np.sqrt(0.5 * ((St[:, 0, 0] - St[:, 1, 1]) ** 2 + (St[:, 1, 1] - St[:, 2, 2]) ** 2 + (St[:, 2, 2] - St[:, 0, 0]) ** 2) + 3 * (St[:, 0, 1] ** 2 + St[:, 1, 2] ** 2 + St[:, 0, 2] ** 2))
            # tah napříč vrstvami: největší hlavní napětí (směr tisku zatím nevolen – horní odhad)
            best = np.maximum(best, vm); bz = np.maximum(bz, np.stack([St[:, 0, 0], St[:, 1, 1], St[:, 2, 2]], 1))
            if stav == 'provoz':
                tr = sum(c * d[0] for c, d in zip(coef, dis)); ro = sum(c * d[1] for c, d in zip(coef, dis))
                posun = max(posun, np.linalg.norm(tr)); nat = max(nat, np.degrees(np.linalg.norm(ro)))
        def pct(v, q):
            o = np.argsort(v[far]); cv = np.cumsum(vol[far][o]); i = np.searchsorted(cv, cv[-1] * q); return float(v[far][o][min(i, len(o) - 1)])
        sz = [pct(bz[:, k], .995) for k in range(3)]
        out[stav] = dict(vm_995=pct(best, .995), sz_995_xyz=sz, vm_max=float(best[far].max()))
        if stav == 'provoz': out['posun_mm'] = float(posun); out['natoceni_deg'] = float(nat)
    out.update(prvku=int(sig.shape[1]), uzly_vetknuti=int(len(fixn)), uzly_zatizeni=int(len(lon)))
    # energie napjatosti: návrhové velikosti složek zatížení (síla 1,5 F do všech os, ohyb 1,5 Mb, moment v ose 1,5 Mx)
    wF = 1.5 * Z['F']; wM = 1.5 * max(Z['Mb'], Z['Mx'])
    vmk = [np.sqrt(0.5 * ((S_[:, 0, 0] - S_[:, 1, 1]) ** 2 + (S_[:, 1, 1] - S_[:, 2, 2]) ** 2 + (S_[:, 2, 2] - S_[:, 0, 0]) ** 2) + 3 * (S_[:, 0, 1] ** 2 + S_[:, 1, 2] ** 2 + S_[:, 0, 2] ** 2)) for S_ in sig]
    out['_pole'] = (cen, np.sqrt(sum((wF if k < 3 else wM) ** 2 * vmk[k] ** 2 for k in range(6))), far)
    return out

def tuhe_pohyby(X, basis, volne):
    # 6 tuhých pohybů (posuny a natočení) na volných neznámých – blízký nulový prostor pro AMG
    B = np.zeros((basis.N, 6)); c = X - X.mean(0)
    for ax in range(3): B[basis.nodal_dofs[ax], ax] = 1.0
    B[basis.nodal_dofs[1], 3], B[basis.nodal_dofs[2], 3] = -c[:, 2], c[:, 1]
    B[basis.nodal_dofs[0], 4], B[basis.nodal_dofs[2], 4] = c[:, 2], -c[:, 0]
    B[basis.nodal_dofs[0], 5], B[basis.nodal_dofs[1], 5] = -c[:, 1], c[:, 0]
    return B[volne]

def skew_stack(r):
    # u_i = θ × r_i  →  lineární soustava pro θ
    A = np.zeros((3 * len(r), 3))
    A[0::3, 1], A[0::3, 2] = r[:, 2], -r[:, 1]
    A[1::3, 0], A[1::3, 2] = -r[:, 2], r[:, 0]
    A[2::3, 0], A[2::3, 1] = r[:, 1], -r[:, 0]
    return A

def napeti(mesh, basis, u, lam, mu):
    X = mesh.p; Tt = mesh.t; ux = u[basis.nodal_dofs]; x = X[:, Tt]
    Dm = np.moveaxis(np.stack([x[:, 1] - x[:, 0], x[:, 2] - x[:, 0], x[:, 3] - x[:, 0]], axis=1), 2, 0)
    uu = ux[:, Tt]; Du = np.moveaxis(np.stack([uu[:, 1] - uu[:, 0], uu[:, 2] - uu[:, 0], uu[:, 3] - uu[:, 0]], axis=1), 2, 0)
    G = Du @ np.linalg.inv(Dm); eps = 0.5 * (G + np.transpose(G, (0, 2, 1))); tr = np.trace(eps, axis1=1, axis2=2)
    return 2 * mu * eps + lam * tr[:, None, None] * np.eye(3)

def smer_tisku(r):
    # směr stavby (osa článku x/y/z), ve kterém je tah napříč vrstvami nejmenší vůči mezím obou stavů
    M = K.MEZE; k = min(range(3), key=lambda k: max(r['provoz']['sz_995_xyz'][k] / M['provoz_z'], r['mezni']['sz_995_xyz'][k] / M['mezni_z']))
    return k

def adaptivni(occ, volno, lo, fix, zat, stred, osa, Z, kroky=6, vrstva=1.5, podil=0.25, stl=None, L=0):
    """Přidává materiál jen tam, kde je rám namáhaný: kolem prvků s nejvyšším napětím (horní podíl) o vrstvu 1,5 mm do volného prostoru."""
    new = occ.copy(); rows = []
    for k in range(kroky + 1):
        for var in (dict(), dict(sigma=1.0, plochy=40000, taubin=10), dict(sigma=0.85, plochy=24000, taubin=3)):
            m = na_sit(new, lo, **var); r = mkp(m, fix, zat, stred, osa, Z)
            if 'chyba' not in r: break
        if 'chyba' in r: rows.append(dict(krok=k, **r)); break
        cen, vm, far = r.pop('_pole')
        r.update(krok=k, objem_cm3=float(m.volume / 1000), hmotnost_plna_g=float(m.volume * RO_PETG), splneno=bool(splneno(r))); rows.append(r)
        print(L, 'krok', k, 'objem', round(m.volume / 1000, 1), 'tisk', r['smer_tisku'], 'provoz', round(r['provoz']['vm_995'], 1), round(r['provoz']['s_napric'], 1),
              'mezní', round(r['mezni']['vm_995'], 1), round(r['mezni']['s_napric'], 1), 'posun', round(r['posun_mm'], 3), 'nat', round(r['natoceni_deg'], 3), 'OK' if r['splneno'] else '', flush=True)
        if stl: m.export(Path(stl) / f'ram-{L:02d}-k{k}.stl')
        if r['splneno'] or k == kroky: break
        blizko = r['posun_mm'] <= 1.5 * K.MEZE['posun_mm'] and r['natoceni_deg'] <= 1.5 * K.MEZE['natoceni_deg'] and all(
            v for k_, v in r['kriteria'].items() if k_ not in ('posun', 'natoceni'))
        vr = 0.5 if blizko else vrstva   # u cíle jemnější krok, ať rám zbytečně netěžkne
        hot = cen[vm >= np.quantile(vm, 1 - podil)]
        hv = do_mrizky(hot, lo, new.shape); hv = ndimage.binary_dilation(hv, iterations=int(round(2.0 / H)))
        d = ndimage.distance_transform_edt(~new) * H
        add = (d <= vr) & volno & ndimage.binary_dilation(hv & new, iterations=int(round((vr + 1.0) / H)))
        new = new | add
        lab, n = ndimage.label(new); new = lab == lab[tuple(np.argwhere(occ)[0])]
    return new, rows

def splneno(r):
    M = K.MEZE; k = smer_tisku(r); r['smer_tisku'] = 'xyz'[k]
    r['provoz']['s_napric'] = r['provoz']['sz_995_xyz'][k]; r['mezni']['s_napric'] = r['mezni']['sz_995_xyz'][k]
    r['kriteria'] = dict(provoz_vm=r['provoz']['vm_995'] <= M['provoz_vm'], provoz_napric=r['provoz']['s_napric'] <= M['provoz_z'],
                         mezni_vm=r['mezni']['vm_995'] <= M['mezni_vm'], mezni_napric=r['mezni']['s_napric'] <= M['mezni_z'],
                         posun=r['posun_mm'] <= REZ_SITE * M['posun_mm'], natoceni=r['natoceni_deg'] <= REZ_SITE * M['natoceni_deg'])
    return all(r['kriteria'].values())

def zatez_body(items, L, ramL):
    if L == 10:
        sph = DLAN + np.random.default_rng(0).normal(size=(400, 3)) * 0
        ang = np.random.default_rng(0).normal(size=(2000, 3)); ang /= np.linalg.norm(ang, axis=1)[:, None]
        pts = np.vstack([DLAN + 14 * ang, CELIST + np.c_[np.random.default_rng(1).uniform(-3, 3, (300, 1)), np.zeros((300, 1)), np.random.default_rng(2).uniform(-8, 8, (300, 1))]])
        return pts, DLAN, np.array([1.0, 0, 0])
    o = L + 1   # pouzdro dalšího serva drží průchozí šroub (case_screw) – zatížení se vnáší stěnami jeho otvorů
    pts = np.vstack([vzorky(it['v'], it['f'], 0.5) for it in items if it['link'] == L and it['owner'] == o and 'case_screw' in it['key'] and it['v'][:, 0].mean() > 0])
    return pts, None, None

def main():
    a = argparse.ArgumentParser(); a.add_argument('--ram', default='8,9,10'); a.add_argument('--kroky', type=int, default=8); a.add_argument('--start'); a.add_argument('--vystup'); a.add_argument('--stl')
    x = a.parse_args(); data, items = nacti(); Q = polohy(data); mriz = rozsahy(Q); Pm = np.array(data['P'])
    vysl = json.loads(Path(x.vystup).read_text()) if x.vystup and Path(x.vystup).exists() else {}
    for L in map(int, x.ram.split(',')):
        cache = Path(f'/tmp/paze_prekazky_{L}.npz')
        if cache.exists():
            z = np.load(cache); vl, pohyb, lo, hi = z['vl'], z['pohyb'], z['lo'], z['hi']; shape = np.array(vl.shape)
            ramL = [it for it in items if it['frame'] and it['link'] == L and it['v'][:, 0].mean() > 0][0]
        else:
            ramL, vl, pohyb, lo, hi, shape = prekazky(data, items, L, mriz, Q); np.savez_compressed(cache, vl=vl, pohyb=pohyb, lo=lo, hi=hi)
        occ = voxel_ram(ramL, lo, shape)
        zakaz = None
        if L == 10:   # spodek předloktí (dlaň, čelist) se nezvětšuje
            zz = lo[2] + H * np.arange(shape[2]); zakaz = np.broadcast_to((zz < 228)[None, None, :], shape)
        # vetknutí: šrouby pák vlastního serva (rám je k pákám přišroubovaný)
        fix = np.vstack([vzorky(it['v'], it['f'], 0.5) for it in items if it['link'] == L and it['owner'] == L and 'horn_screws' in it['key'] and it['v'][:, 0].mean() > 0])
        zat, stred, osa = zatez_body(items, L, ramL)
        if stred is None: stred = Pm[L + 1]; osa = np.array(P.AX[L + 1], float)
        Z = ZATIZENI[L]
        print(f'rám {L}: poloh {len(Q)}, voxelů překážek {int(pohyb.sum())}, rám {int(occ.sum())}', flush=True)
        if x.stl: Path(x.stl).mkdir(parents=True, exist_ok=True)
        pz = pristup(items, L, lo, shape)
        zakaz = pz if zakaz is None else (zakaz | pz)
        _, volno = zesil(occ, vl, pohyb, lo, shape, 0.0, zakaz)
        start = occ
        if x.start:   # pokračovat z uloženého výsledku (voxely), např. po zpřísnění kritéria
            z_ = np.load(x.start); assert np.allclose(z_['lo'], lo); start = z_['new']
        new, rows = adaptivni(start, volno, lo, fix, zat, stred, osa, Z, kroky=x.kroky, stl=x.stl, L=L)
        np.savez_compressed(f'/tmp/paze_ram_{L}.npz', new=new, lo=lo)
        import trimesh
        m0 = trimesh.Trimesh(ramL['v'], ramL['f'])
        vysl[str(L)] = dict(ram=ramL['key'], zatizeni=Z, puvodni_objem_cm3=float(abs(m0.volume) / 1000) if m0.is_watertight else None, varianty=rows,
                           vybrano=next((r['krok'] for r in rows if r.get('splneno')), None))
        if x.vystup: Path(x.vystup).write_text(json.dumps(vysl, ensure_ascii=False, indent=1))
if __name__ == '__main__': main()
