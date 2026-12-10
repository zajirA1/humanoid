"""Volný prostor kolem nosného rámu: kam v žádné poloze nesahá jiný díl robota (společné pro etapy 4–6).

Překážky = všechny ostatní díly robota ve všech polohách úkolů (obě strany) a v mřížce rozsahů sousedních kloubů,
přepočtené do souřadnic článku L. Už hotové nové rámy (web/app/tisk/pevnost/ram-*.stl) nahrazují rámy R16,
takže další díl respektuje i to, co přirostlo v předchozích etapách.
"""
import sys, os, re, json, itertools
from pathlib import Path
import numpy as np
from scipy import ndimage
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prepocet as P
import paze as PZ

TISK = ROOT / 'web/app/tisk/pevnost'

def nove_ramy(items, vynech=()):
    """Nahradí geometrii rámů R16 hotovými novými rámy (STL v souřadnicích článku). Vrací seznam nahrazených článků."""
    import trimesh
    nej = {}
    for f in sorted(TISK.glob('ram-*.stl')):
        m = re.fullmatch(r'ram-(\d\d)(?:-[lp])?(?:-[a-z]+)?-etapa(\d+)\.stl', f.name)
        if not m: continue
        L, e = int(m.group(1)), int(m.group(2))
        if L in vynech: continue
        nej.setdefault(L, []).append((e, f))
    hotovo = []
    for L, fs in nej.items():
        e = max(x[0] for x in fs); sit = [trimesh.load(x[1]) for x in fs if x[0] == e]
        v = np.vstack([s.vertices for s in sit]); off = np.cumsum([0] + [len(s.vertices) for s in sit[:-1]])
        f = np.vstack([s.faces + o for s, o in zip(sit, off)])
        for it in items:
            if it['frame'] and it['link'] == L: it['v'], it['f'] = np.asarray(v, float), np.asarray(f, int); it['novy'] = True; hotovo.append(L)
    return sorted(set(hotovo))

def mrizka(lo, hi, H):
    return np.ceil((np.asarray(hi) - np.asarray(lo)) / H).astype(int) + 1

def do_mrizky(pts, lo, shape, H):
    idx = np.round((pts - lo) / H).astype(int); ok = np.all((idx >= 0) & (idx < shape), axis=1)
    o = np.zeros(shape, bool); o[tuple(idx[ok].T)] = True; return o

def prekazky(data, items, L, lo, hi, H, Q, mriz, skupiny, krok_q=2, vlastni=lambda it: True):
    """Obsazenost voxelů (souřadnice článku L): pohyblivé díly ve všech polohách, vlastní díly článku L (bez rámu)."""
    Pm, Em = np.array(data['P']), np.array(data['E']); I9 = list(np.eye(3).reshape(-1)) + [0, 0, 0]
    lo, hi = np.asarray(lo, float), np.asarray(hi, float); shape = mrizka(lo, hi, H)
    pohyb = np.zeros(shape, bool); vl = np.zeros(shape, bool); S = {}
    def vz(it):
        if id(it) not in S: S[id(it)] = PZ.vzorky(it['v'], it['f'], 1.0).astype(np.float32)
        return S[id(it)]
    def rohy(v):
        a_, b_ = v.min(0), v.max(0); return np.array([[x, y, z] for x in (a_[0], b_[0]) for y in (a_[1], b_[1]) for z in (a_[2], b_[2])])
    for it in items:
        if it['link'] == L and not it['frame'] and vlastni(it): vl |= do_mrizky(vz(it), lo, shape, H)
    poz = list(Q[::krok_q])
    for sous in skupiny:
        n = 7 if len(sous) >= 3 else 11
        for vals in itertools.product(*[np.linspace(*mriz[j], n) for j in sous]):
            q = np.zeros(22); q[list(sous)] = vals; poz.append(q)
    BB = {id(it): rohy(it['v']) for it in items}
    for q in poz:
        w = P.fk(list(q), I9, Pm, Em)
        for it in items:
            if it['link'] == L: continue
            c = PZ.lokalni(w, L, it['link'], BB[id(it)])
            if np.any(c.max(0) < lo) or np.any(c.min(0) > hi): continue
            pohyb |= do_mrizky(PZ.lokalni(w, L, it['link'], vz(it)), lo, shape, H)
    return vl, pohyb, len(poz)

def volny_prostor(pohyb, H, odstup=2.0, seminko=None, lo=None):
    """Volno = dál než odstup od povrchu pohyblivých dílů a spojené se semínkem (vnitřky pohyblivých dílů se nepočítají)."""
    volno = ndimage.distance_transform_edt(~pohyb) * H > odstup
    if seminko is not None:
        lab, n = ndimage.label(volno); i = tuple(np.round((np.asarray(seminko) - lo) / H).astype(int))
        if lab[i] == 0: raise ValueError('semínko není ve volném prostoru')
        volno = lab == lab[i]
    return volno

# ---------- hustý průchod všemi pohyby (etapa 4 a dál) ----------
def sekvence(data, klicove=True):
    """Posloupnosti poloh kloubů všech pohybů: přelez R16, všechny pohyby stránky ve všech volbách a klíčové polohy
    vstávání a zvednutí rukama (mezi nimi se jde lineárně v kloubových úhlech – stejně se postaví pohyb v etapě 7)."""
    import gzip
    S = [('prelez', np.array([f['q'] for f in data['frames']], float))]
    f = ROOT / 'zdroj/pevnost/pohyby/vsechny-polohy.json.gz'
    V = json.load(gzip.open(f, 'rt')); Q = np.array(V['q'], float); o = 0
    for n, c in V['nazvy']: S.append((n, Q[o:o + c])); o += c
    if not klicove: return S
    U = ROOT / 'zdroj/pevnost/ukoly'; z0 = np.zeros(22)
    import ruka as RK
    R = [z for z in json.loads((U / 'ruka.json').read_text())['zved'] if z['mozne']] if (U / 'ruka.json').exists() else []
    for z in R:
        dq = np.array(z['q'], float); n_ = z['nosna_poloha']
        nos = RK.q_zved(sh=n_['sh'], el=n_['el'], roll=z['parametry']['roll'], hip=0, knee=0, ank=0)
        for g in (0, 30):
            def chap(q, g=g): q = q.copy(); q[11] = g; q[21] = -g; return q
            S.append((f'zved-rukama-{z["vyska_mm"]}-{g}', np.array([chap(z0), chap(dq), chap(nos), chap(z0)])))
    if (U / 'vstavani.json').exists():
        vst = [np.array(v['q'], float) for v in json.loads((U / 'vstavani.json').read_text()) if v['mozna']]
        if vst: S.append(('vstavani', np.array([z0] + vst + ([np.array(R[0]['q'], float)] if R else []) + [z0])))
    return S

def obe_strany(S):
    return S + [(n + '-zrcadlo', PZ.zrcadlo_q(q)) for n, q in S]

def retezec(L, k):
    """Klouby na cestě mezi články L a k (kloub j spojuje článek j s rodičem)."""
    def predci(a):
        out = [a]
        while a != 22: a = P.PAR[a]; out.append(a)
        return out
    A, B = predci(L), predci(k); spol = next(x for x in A if x in B)
    return sorted(A[:A.index(spol)] + B[:B.index(spol)])

def husta(X, krok=1.0, kvant=0.5):
    """Hustý průchod posloupností: mezi snímky lineárně po nejvýš `krok` stupních, zaokrouhleno na `kvant`, bez opakování."""
    if len(X) == 1: return np.round(X / kvant) * kvant
    d = np.abs(np.diff(X, axis=0)).max(1); n = np.maximum(1, np.ceil(d / krok).astype(int)); out = [X[:1]]
    for m in np.unique(n):
        i = np.where(n == m)[0]; t = (np.arange(1, m + 1) / m)[None, :, None]
        out.append((X[i][:, None, :] + t * (X[i + 1] - X[i])[:, None, :]).reshape(-1, X.shape[1]))
    return np.unique(np.round(np.vstack(out) / kvant) * kvant, axis=0)

def soused(a, b): return (a < 22 and P.PAR[a] == b) or (b < 22 and P.PAR[b] == a)

def _retezec_dolu(L, k):
    """Klouby od společného předka dolů k článku L a k článku k (pořadí shora dolů)."""
    def predci(a):
        out = [a]
        while a != 22: a = P.PAR[a]; out.append(a)
        return out
    A, B = predci(L), predci(k); spol = next(x for x in A if x in B)
    return A[:A.index(spol)][::-1], B[:B.index(spol)][::-1]

def _fk_davka(klouby, J, U, Pm, Em):
    """Transformace článku na konci řetězce `klouby` vůči společnému předku pro všechny řádky U (sloupce U odpovídají kloubům J)."""
    n = len(U); R = np.broadcast_to(np.eye(3), (n, 3, 3)).copy(); t = np.zeros((n, 3))
    for j in klouby:
        a = np.radians(U[:, J.index(j)]); x, y, z = P.AX[j]; s_, c_ = np.sin(a), np.cos(a); v = 1 - c_
        Rj = np.stack([np.stack([c_ + x * x * v, x * y * v - z * s_, x * z * v + y * s_], -1),
                       np.stack([y * x * v + z * s_, c_ + y * y * v, y * z * v - x * s_], -1),
                       np.stack([z * x * v - y * s_, z * y * v + x * s_, c_ + z * z * v], -1)], 1)
        tj = Pm[j] - Rj @ Pm[j] + Rj @ Em[j]
        t = np.einsum('nij,nj->ni', R, tj) + t; R = R @ Rj
    return R, t

def _prekazky_clanku(k):
    """Obsazenost od dílů článku k (běží i v podprocesu; vstupy v _PK). Vrací (k, blízké, daleké zabalené po bitech, počty)."""
    data, items, L, lo, hi, H, S, shape = _PK
    Pm, Em = np.array(data['P'], float), np.array(data['E'], float)
    def vz(it, krok=1.0): return PZ.vzorky(it['v'], it['f'], krok).astype(np.float32)
    def rohy(v):
        a_, b_ = v.min(0), v.max(0); return np.array([[x, y, z] for x in (a_[0], b_[0]) for y in (a_[1], b_[1]) for z in (a_[2], b_[2])])
    J = retezec(L, k); sk = soused(L, k)
    # sousední články (mez 2 mm): polohy po 1°, body po 1 mm; nesousední (mez 10 mm): polohy po 2°, body po 2 mm
    U = np.unique(np.vstack([husta(q[:, J], *((1.0, 0.5) if sk else (2.0, 1.0))) for _, q in S]), axis=0)
    kL, kK = _retezec_dolu(L, k); RL, tL = _fk_davka(kL, J, U, Pm, Em); RK, tK = _fk_davka(kK, J, U, Pm, Em)
    R = np.einsum('nji,njk->nik', RL, RK); t = np.einsum('nji,nj->ni', RL, tK - tL); n = 0; out = []
    for vyber in ((lambda it: sk and it['kind'] != 'cover'), (lambda it: not (sk and it['kind'] != 'cover'))):
        cil = np.zeros(shape, bool); its = [it for it in items if it['link'] == k and vyber(it)]
        if its:
            p = np.vstack([vz(it, 1.0 if sk else 2.0) for it in its]); c = rohy(p)
            cc = np.einsum('nij,cj->nci', R, c) + t[:, None, :]
            zas = np.where(~(np.any(cc.max(1) < lo, axis=1) | np.any(cc.min(1) > hi, axis=1)))[0]
            for i in zas:
                idx = np.round((p @ R[i].T.astype(np.float32) + t[i].astype(np.float32) - lo) / H).astype(np.int32); ok = np.all((idx >= 0) & (idx < shape), axis=1)
                if ok.any(): cil[tuple(idx[ok].T)] = True; n += 1
        out.append(np.packbits(cil))
    return k, out[0], out[1], (J, len(U), n)

_PK = None
PROCESU = int(os.environ.get('H22_PROCESU', '2'))

def prekazky2(data, items, L, lo, hi, H, S, vlastni=lambda it: True, log=print, procesu=None):
    """Obsazenost voxelů v souřadnicích článku L při hustém průchodu všemi pohyby:
    vl = vlastní díly článku L (bez rámu), blizke = díly sousedních článků (mez 2 mm), daleke = nesousední články a kryty (mez 10 mm).
    Články se počítají ve dvou podprocesech (H22_PROCESU)."""
    global _PK
    lo, hi = np.asarray(lo, float), np.asarray(hi, float); shape = mrizka(lo, hi, H)
    vl = np.zeros(shape, bool); blizke = np.zeros(shape, bool); daleke = np.zeros(shape, bool)
    for it in items:
        if it['link'] == L and not it['frame'] and vlastni(it): vl |= do_mrizky(PZ.vzorky(it['v'], it['f'], 1.0).astype(np.float32), lo, shape, H)
    _PK = (data, items, L, lo, hi, H, S, shape); clanky = sorted(set(it['link'] for it in items) - {L}); npoz = {}; n = procesu or PROCESU
    def prijmi(r):
        k, b, d, (J, nu, nz) = r; N = int(np.prod(shape))
        blizke[...] |= np.unpackbits(b)[:N].reshape(shape).astype(bool); daleke[...] |= np.unpackbits(d)[:N].reshape(shape).astype(bool); npoz[k] = (nu, nz)
        if log: log(f'  článek {k}: řetězec {J}, poloh {nu}, zasahuje v {nz}', flush=True)
    if n > 1:
        import multiprocessing as mp
        with mp.get_context('fork').Pool(n) as pool:
            for r in pool.imap_unordered(_prekazky_clanku, clanky): prijmi(r)
    else:
        for k in clanky: prijmi(_prekazky_clanku(k))
    _PK = None
    return vl, blizke, daleke, npoz

ODSTUP_BLIZKE, ODSTUP_DALEKE = 2.5, 10.5   # pravidla 2 mm a 10 mm + 0,5 mm rezerva na vzorkování poloh, voxely a vyhlazení sítě
                                           # (přesná kontrola sítí mezery_nove.py ukázala u růstu bez rezervy 1,66 a 9,63 mm)

def volno2(vl, blizke, daleke, H, lo, seminko=None, odstup_blizke=ODSTUP_BLIZKE, odstup_daleke=ODSTUP_DALEKE, odstup_vlastni=0.5):
    """Kam smí nový materiál: ≥ 2 mm od sousedních článků, ≥ 10 mm od nesousedních a krytů (obojí s rezervou 0,5 mm), ≥ 0,5 mm od vlastních dílů."""
    v = ndimage.distance_transform_edt(~blizke) * H > odstup_blizke
    v &= ndimage.distance_transform_edt(~daleke) * H > odstup_daleke
    vo = ndimage.binary_fill_holes(ndimage.binary_closing(vl, iterations=max(1, int(round(1.0 / H)))))
    v &= ndimage.distance_transform_edt(~vo) * H > odstup_vlastni
    if seminko is not None:
        lab, n = ndimage.label(v); i = tuple(np.round((np.asarray(seminko) - lo) / H).astype(int))
        if lab[i] == 0: raise ValueError('semínko není ve volném prostoru')
        v = lab == lab[i]
    return v

VYRAZENE = ('schody-', 'chuze-r6', 'chuze-r7')   # staré pohyby stránky, které se už v geometrii R16 samy srážejí (paže × stehno, chodidlo × návlek)

def ciste(S):
    return [(n, q) for n, q in S if not n.startswith(VYRAZENE)]

def vsechny_polohy(data):
    """Posloupnosti pro volný prostor: čisté pohyby stránky + přelez + klíčové polohy, obě strany."""
    return obe_strany(ciste(sekvence(data)))

# ---------- přesná voxelizace a sjednocení s přesnou sítí R16 ----------
POSUN = np.array([0.0137, 0.0291, 0.0173])   # nepatrný posun mřížky, aby paprsky nešly přesně hranami sítě

def voxelizuj(v, f, lo, shape, H):
    """Voxely, jejichž střed leží uvnitř uzavřené sítě (vinutí paprsku ve směru z; překrývající se tělesa se sjednotí)."""
    v = np.asarray(v, float); f = np.asarray(f, int); lo = np.asarray(lo, float) + POSUN
    D = np.zeros(tuple(shape) + (), np.int16); nx, ny, nz = shape
    A, B, C = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    nzn = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])   # 2× průmět plochy (znaménko = n_z)
    for t in np.where(np.abs(nzn) > 1e-12)[0]:
        a, b, c = A[t], B[t], C[t]
        i0 = max(0, int(np.ceil((min(a[0], b[0], c[0]) - lo[0]) / H))); i1 = min(nx - 1, int(np.floor((max(a[0], b[0], c[0]) - lo[0]) / H)))
        j0 = max(0, int(np.ceil((min(a[1], b[1], c[1]) - lo[1]) / H))); j1 = min(ny - 1, int(np.floor((max(a[1], b[1], c[1]) - lo[1]) / H)))
        if i1 < i0 or j1 < j0: continue
        X, Y = np.meshgrid(lo[0] + H * np.arange(i0, i1 + 1), lo[1] + H * np.arange(j0, j1 + 1), indexing='ij')
        w0 = (b[0] - a[0]) * (Y - a[1]) - (b[1] - a[1]) * (X - a[0]); w1 = (c[0] - b[0]) * (Y - b[1]) - (c[1] - b[1]) * (X - b[0])
        w2 = (a[0] - c[0]) * (Y - c[1]) - (a[1] - c[1]) * (X - c[0])
        s = np.sign(nzn[t]); ins = (w0 * s > 0) & (w1 * s > 0) & (w2 * s > 0)
        if not ins.any(): continue
        z = (w1 * a[2] + w2 * b[2] + w0 * c[2]) / nzn[t]
        k = np.ceil((z[ins] - lo[2]) / H).astype(int); ii, jj = np.where(ins); ok = k < nz; k = np.maximum(k, 0)
        np.add.at(D, (ii[ok] + i0, jj[ok] + j0, k[ok]), -int(s))    # n_z < 0: paprsek vstupuje (+1), n_z > 0: vystupuje (−1)
    return np.cumsum(D, axis=2) > 0

def vlastni_plne(items, L, lo, shape, H, vyber=lambda it: True):
    """Plná obsazenost vlastních dílů článku L (mimo rám): voxely uvnitř uzavřených součástí (orientace opravená).
    Doplňuje obsazenost z bodů povrchu – u velkých dílů s dlouhými ploškami (pouzdro serva jako kvádr) zůstanou v povrchu
    z bodů mezery, vyplnění dutin pak selže a nový materiál by mohl dorůst dovnitř serva (zjištěno v etapě 6)."""
    import trimesh
    lo = np.asarray(lo, float); out = np.zeros(tuple(shape), bool); hi = lo + H * (np.asarray(shape) - 1)
    for it in items:
        if it['link'] != L or it['frame'] or not vyber(it): continue
        v = np.asarray(it['v'], float)
        if np.any(v.max(0) < lo) or np.any(v.min(0) > hi): continue
        for c in trimesh.Trimesh(v, it['f'], process=True).split(only_watertight=False):
            c = c.copy(); c.fix_normals()
            if not c.is_watertight: continue
            if c.volume < 0: c.invert()
            out |= voxelizuj(c.vertices, c.faces, lo - POSUN, shape, H)
    return out

def hlavni_telesa(v, f, min_objem=0.5):
    """Uzavřené součásti sítě rámu (hlavní těleso a drobné kolíky); zdegenerované plošky se zahodí."""
    import trimesh
    m = trimesh.Trimesh(v, f, process=True); out = []
    for p in m.split(only_watertight=False):
        if p.is_watertight and abs(p.volume) > min_objem:
            if p.volume < 0: p.invert()
            out.append(p)
    return out

# ---------- podlaha a schod ----------
SOLE = {7: [[18.5, 38, 0], [95.5, 38, 0], [18.5, -58, 0], [95.5, -58, 0]], 17: [[-18.5, 38, 0], [-95.5, 38, 0], [-18.5, -58, 0], [-95.5, -58, 0]]}

def zrcadlo_rt(rt):
    R, t = P.rt2T(rt); M = np.diag([-1.0, 1, 1]); return list((M @ R @ M).T.reshape(-1)) + list(M @ t)

def svetove_polohy(data, krok=2):
    """Polohy se známou polohou trupu ve světě: (q, rt, schod?, výška podlahy). Přelez R16 (podlaha 0 a schod), čisté pohyby stránky
    (podlaha = nejnižší bod chodidel v daném snímku), klíčové polohy vstávání a zvednutí rukama (podlaha 0). Obě strany."""
    import gzip
    Pm, Em = np.array(data['P'], float), np.array(data['E'], float); out = [(np.array(f['q'], float), list(f['rt']), True, 0.0) for f in data['frames'][::krok]]
    V = json.load(gzip.open(ROOT / 'zdroj/pevnost/pohyby/vsechny-polohy.json.gz', 'rt')); o = 0
    for n, c in V['nazvy']:
        if not n.startswith(VYRAZENE):
            for i in range(o, o + c, krok):
                q = np.array(V['q'][i], float); rt = V['rt'][i]; w = P.fk(list(q), rt, Pm, Em)
                pz = min(float((w[l][0] @ np.array(p) + w[l][1])[2]) for l, ps in SOLE.items() for p in ps); out.append((q, rt, False, pz))
        o += c
    U = ROOT / 'zdroj/pevnost/ukoly'
    for f, klic in (('vstavani.json', None), ('ruka.json', 'zved')):
        if (U / f).exists():
            d = json.loads((U / f).read_text()); d = d[klic] if klic else d
            out += [(np.array(v['q'], float), list(v['rt']), False, 0.0) for v in d if v.get('q') and v.get('rt')]
    return out + [(PZ.zrcadlo_q(q[None])[0], zrcadlo_rt(rt), s, pz) for q, rt, s, pz in out]

def u_podlahy_a_schodu(data, L, body, odstup_prelez=3.5, odstup=3.0, polohy=None):
    """Maska bodů (souřadnice článku L), které se v některé poloze dostanou k podlaze nebo ke schodu blíž než odstup."""
    Pm, Em = np.array(data['P'], float), np.array(data['E'], float); body = np.asarray(body, np.float32); zak = np.zeros(len(body), bool)
    a_, b_ = body.min(0), body.max(0); rohy = np.array([[x, y, z] for x in (a_[0], b_[0]) for y in (a_[1], b_[1]) for z in (a_[2], b_[2])])
    for q, rt, schod, pz in (polohy if polohy is not None else svetove_polohy(data)):
        w = P.fk(list(q), rt, Pm, Em); R, t = w[L]; cw = rohy @ R.T + t
        if cw[:, 2].min() - pz < odstup:
            zak |= (body @ R[2].astype(np.float32) + np.float32(t[2] - pz)) < odstup
        if schod and cw[:, 2].min() < P.STEP + odstup_prelez and cw[:, 1].min() < odstup_prelez and cw[:, 1].max() > -280 - odstup_prelez:
            W = body @ R.T.astype(np.float32) + t.astype(np.float32)
            dx = np.maximum(np.abs(W[:, 0]) - 330, 0); dy = np.maximum(np.maximum(W[:, 1], -280 - W[:, 1]), 0); dz = np.maximum(W[:, 2] - P.STEP, 0)
            zak |= np.sqrt(dx * dx + dy * dy + dz * dz) < odstup_prelez
    return zak
