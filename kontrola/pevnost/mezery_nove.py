"""Mezery mezi články s novými rámy – stejná metoda jako automatická kontrola (kontrola/prepocet.py: FCL, vzdálenosti sítí).

python3 -I kontrola/pevnost/mezery_nove.py [--pohyb prelez|vse|<název>] [--bez-novych] [--krok 1] [--vynech 22] [--vystup soubor.json]
    <název> = pohyb ze zdroj/pevnost/pohyby (např. zvedani-rukama-40): jeho polohy a navíc nejnižší díl mimo chodidla nad podlahou
python3 -I kontrola/pevnost/mezery_nove.py --sousedni [--vystup soubor.json]
python3 -I kontrola/pevnost/mezery_nove.py --vlastni [--vystup soubor.json]

Rámy R16 se nahradí hotovými novými rámy (web/app/tisk/pevnost). Dvojice: všechny skupiny (článek, druh) na různých
článcích kromě přímých sousedů v kloubu; kryty i proti sousedům.
Pravidla projektu: nesousední články a kryty ≥ 10 mm (cíl), automatická kontrola přelezu vyžaduje ≥ 9,0 mm (ladí se na 9,5).
--sousedni: rám každého článku proti rámu a dílům souseda v celém rozsahu společného kloubu; nový rám nesmí být blíž
než rám R16, pokud je to pod 2 mm (nový materiál ≥ 2 mm).
--vlastni: nový rám proti vlastním dílům článku (serva, šrouby, páky, kryty a jejich úchyty); nesmí být blíž než R16,
pokud je to pod 0,5 mm – serva jdou vložit a kryty přichytit stejně jako u R16.
"""
import sys, json, gzip, argparse
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prepocet as P
import paze as PZ, prostor as PR

def skupiny(items):
    import fcl
    gr = {}
    for it in items:
        kind = 'sleeve' if it['key'] == 'r11_climb_TPU' else ('cover' if it['kind'] == 'cover' else 'body')
        gr.setdefault((it['link'], kind), []).append((np.asarray(it['v'], float), np.asarray(it['f'], int)))
    G = {}
    for k, parts in gr.items():
        vs = []; fs = []; o = 0
        for v, f in parts: vs.append(v); fs.append(f + o); o += len(v)
        V = np.vstack(vs); F = np.vstack(fs); lo, hi = V.min(0), V.max(0)
        m = fcl.BVHModel(); m.beginModel(len(V), len(F)); m.addSubModel(np.ascontiguousarray(V, float), np.ascontiguousarray(F, np.int32)); m.endModel()
        G[k] = dict(V=V, obj=fcl.CollisionObject(m, fcl.Transform()),
                    corners=np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]))
    return G

def soused(a, b): return (a < 22 and P.PAR[a] == b) or (b < 22 and P.PAR[b] == a)

def pary(G, sousedni=False):
    keys = list(G); out = []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            (la, ka), (lb, kb) = keys[i], keys[j]
            if la == lb: continue
            s = soused(la, lb) and ka != 'cover' and kb != 'cover'
            if s != sousedni: continue
            out.append((keys[i], keys[j]))
    return out

def minima(G, pairs, svety, cut=14.0):
    """Nejmenší vzdálenost každé dvojice přes všechny polohy (jen pod cut). svety = seznam w (výstup P.fk)."""
    import fcl
    req = fcl.DistanceRequest(); best = {}
    for i, w in enumerate(svety):
        for (l, k), g in G.items():
            R, t = w[l]; g['obj'].setTransform(fcl.Transform(np.ascontiguousarray(R), np.ascontiguousarray(t)))
            cw = g['corners'] @ R.T + t; g['lo'] = cw.min(0); g['hi'] = cw.max(0)
        for a, b in pairs:
            A, B = G[a], G[b]; lim = best.get((a, b), (cut, -1))[0]
            if np.maximum(0, np.maximum(A['lo'] - B['hi'], B['lo'] - A['hi'])).max() >= lim: continue
            d = fcl.distance(A['obj'], B['obj'], req, fcl.DistanceResult())
            if d < lim: best[(a, b)] = (float(d), i)
    return best

def svety_prelezu(data, krok=1):
    Pm, Em = np.array(data['P']), np.array(data['E'])
    return [P.fk(f['q'], f['rt'], Pm, Em) for f in data['frames'][::krok]]

def svety_poloh(data, Q):
    Pm, Em = np.array(data['P']), np.array(data['E']); I9 = list(np.eye(3).reshape(-1)) + [0, 0, 0]
    return [P.fk(list(q), I9, Pm, Em) for q in Q]

def sousedni(data, items, krok=0.25, jen=()):
    """Rám článku proti rámu a ostatním dílům sousedního článku při průchodu celým rozsahem společného kloubu (po 0,25°).
    Rozsah kloubu = nejmenší až největší úhel ve všech čistých pohybech (obě strany). Vrací {(dítě, rodič, druh): (mm, úhel)}."""
    import fcl
    Pm, Em = np.array(data['P']), np.array(data['E']); I9 = list(np.eye(3).reshape(-1)) + [0, 0, 0]
    S = PR.obe_strany(PR.ciste(PR.sekvence(data))); lo = np.min([q.min(0) for _, q in S], axis=0); hi = np.max([q.max(0) for _, q in S], axis=0)
    def obj(its):
        if not its: return None
        vs = []; fs = []; o = 0
        for it in its: vs.append(np.asarray(it['v'], float)); fs.append(np.asarray(it['f'], int) + o); o += len(it['v'])
        V = np.vstack(vs); F = np.vstack(fs); m = fcl.BVHModel(); m.beginModel(len(V), len(F)); m.addSubModel(np.ascontiguousarray(V), np.ascontiguousarray(F, np.int32)); m.endModel()
        return fcl.CollisionObject(m, fcl.Transform())
    links = sorted(set(it['link'] for it in items))
    ram = {L: obj([it for it in items if it['link'] == L and it['frame']]) for L in links}
    dily = {L: obj([it for it in items if it['link'] == L and not it['frame'] and it['kind'] != 'cover']) for L in links}
    req = fcl.DistanceRequest(); out = {}
    for j in range(22):
        par = P.PAR[j]
        if jen and j not in jen and par not in jen: continue
        for ang in np.arange(np.floor(lo[j]), np.ceil(hi[j]) + krok / 2, krok):
            q = np.zeros(22); q[j] = ang; w = P.fk(list(q), I9, Pm, Em)
            for L in (j, par):
                for o in (ram[L], dily[L]):
                    if o is not None: o.setTransform(fcl.Transform(np.ascontiguousarray(w[L][0]), np.ascontiguousarray(w[L][1])))
            for A, B, druh in ((ram[j], ram[par], 'rám × rám'), (ram[j], dily[par], 'rám dítěte × díly rodiče'), (ram[par], dily[j], 'rám rodiče × díly dítěte')):
                if A is None or B is None: continue
                d = fcl.distance(A, B, req, fcl.DistanceResult()); k = (j, par, druh)
                if d < out.get(k, (1e9, 0))[0]: out[k] = (float(d), float(ang))
    return out

def _telesa_dilu(v, f):
    """Uzavřené součásti dílu s opravenou orientací (pro vinutí paprsku)."""
    import trimesh
    out = []
    for c in trimesh.Trimesh(v, f, process=True).split(only_watertight=False):
        c = c.copy(); c.fix_normals()
        if c.is_watertight and c.volume < 0: c.invert()
        if c.is_watertight and abs(c.volume) > 1e-3: out.append(c)
    return out

def prunik(telesa_a, telesa_b, h=0.25):
    """Objem průniku dvou skupin uzavřených těles (mm³) na mřížce h v jejich společném obalu; FCL vzdálenost průnik nerozliší
    od dotyku (šroub v otvoru R16 má vzdálenost 0 před i po zalití otvoru)."""
    lo = np.maximum(np.min([t.bounds[0] for t in telesa_a], 0), np.min([t.bounds[0] for t in telesa_b], 0)) - 0.5
    hi = np.minimum(np.max([t.bounds[1] for t in telesa_a], 0), np.max([t.bounds[1] for t in telesa_b], 0)) + 0.5
    if np.any(hi <= lo): return 0.0, None
    lo = np.floor(lo / h) * h + PR.POSUN; shape = tuple(np.ceil((hi - lo) / h).astype(int) + 1)
    def vox(telesa):
        D = np.zeros(shape, bool)
        for t in telesa:
            v = np.asarray(t.vertices); fc = np.asarray(t.faces); tri = v[fc]
            sel = np.all((tri[:, :, :2].max(1) >= lo[:2] - h) & (tri[:, :, :2].min(1) <= hi[:2] + h), axis=1)   # paprsky ve směru z: stačí plošky nad oblastí
            if sel.any(): D |= PR.voxelizuj(v, fc[sel], lo - PR.POSUN, shape, h)
        return D
    A = vox(telesa_a)
    if not A.any(): return 0.0, None
    B = vox(telesa_b); AB = A & B; n = int(AB.sum())
    return n * h ** 3, (lo + h * np.argwhere(AB).mean(0)).round(1).tolist() if n else None

def vlastni(items16, itemsN, links):
    """Rám proti každému vlastnímu dílu článku zvlášť (stejné souřadnice, bez pohybu). Vrací seznam dvojic s mezerou R16 a novou
    a objemem průniku (R16 a nový rám); porušení = nový rám blíž než R16 pod 0,5 mm nebo průnik větší o víc než 1 mm³."""
    import fcl, trimesh
    def obj(V, F):
        V = np.ascontiguousarray(V, float); F = np.ascontiguousarray(F, np.int32)
        m = fcl.BVHModel(); m.beginModel(len(V), len(F)); m.addSubModel(V, F); m.endModel(); return fcl.CollisionObject(m, fcl.Transform())
    req = fcl.DistanceRequest(); out = []
    for L in links:
        r16 = [it for it in items16 if it['link'] == L and it['frame']][0]; rn = [it for it in itemsN if it['link'] == L and it['frame']][0]
        A16 = obj(r16['v'], r16['f']); AN = obj(rn['v'], rn['f'])
        T16 = PR.hlavni_telesa(r16['v'], r16['f'], min_objem=1e-4); TN = rn.get('telesa') or PR.hlavni_telesa(rn['v'], rn['f'], min_objem=1e-4)
        for it in items16:
            if it['link'] != L or it['frame'] or (L == 22 and it['kind'] == 'cover'): continue   # kryty trupu nahradily nosné desky (etapa 4)
            B = obj(it['v'], it['f'])
            d0 = max(0.0, float(fcl.distance(A16, B, req, fcl.DistanceResult()))); d1 = max(0.0, float(fcl.distance(AN, B, req, fcl.DistanceResult())))   # průnik = 0
            p0 = p1 = 0.0; kde = None
            if d1 < 0.05:   # dotyk nebo průnik – rozliší objem průniku
                TD = _telesa_dilu(it['v'], it['f'])
                if TD: p0, _ = prunik(TD, T16); p1, kde = prunik(TD, TN)
            ok = d1 >= min(d0, 0.5) - 0.05 and p1 <= p0 + 1.0
            out.append(dict(clanek=L, dil=it['key'], druh=it['kind'], vlastnik=it.get('owner'), r16_mm=d0, nove_mm=d1, prunik_r16_mm3=p0, prunik_novy_mm3=p1, kde=kde, ok=bool(ok)))
    return out

def main():
    a = argparse.ArgumentParser(); a.add_argument('--pohyb', default='prelez'); a.add_argument('--bez-novych', action='store_true')
    a.add_argument('--krok', type=int, default=1); a.add_argument('--vystup'); a.add_argument('--vynech', default='')
    a.add_argument('--sousedni', action='store_true', help='jen rámy proti sousedním článkům v celém rozsahu kloubu, R16 × nové')
    a.add_argument('--vlastni', action='store_true', help='nové rámy proti vlastním dílům článku (serva, kryty a úchyty), R16 × nové')
    a.add_argument('--clanky', default='', help='jen tyto články (čárkami): --vlastni jen jejich rámy, jinak jen dvojice a klouby s nimi')
    x = a.parse_args(); data, items = PZ.nacti(); vyber = [int(v) for v in x.clanky.split(',') if v]
    if x.vlastni:
        import copy
        items16 = copy.deepcopy(items); nove = PR.nove_ramy(items)
        out = vlastni(items16, items, sorted(L for L in nove if (L < 12 or L == 22) and (not vyber or L in vyber)))   # pravé rámy jsou zrcadlem levých
        for L in sorted(set(o['clanek'] for o in out)):
            o_ = [o for o in out if o['clanek'] == L]; por = [o for o in o_ if not o['ok']]
            zm = [o for o in o_ if o['nove_mm'] < o['r16_mm'] - 0.05]
            print(f'  článek {L:2d}: dílů {len(o_)}, nový rám blíž než R16 u {len(zm)}' + (f' (nejblíž {min(o["nove_mm"] for o in zm):.2f} mm, {min(zm, key=lambda o: o["nove_mm"])["dil"]})' if zm else ''),
                  'OK' if not por else f'PORUŠENO {[(o["dil"], o["vlastnik"], round(o["r16_mm"], 2), round(o["nove_mm"], 2), round(o["prunik_r16_mm3"], 1), round(o["prunik_novy_mm3"], 1), o["kde"]) for o in por]}', flush=True)
        print('vlastní díly: nové rámy', nove, 'porušení', sum(1 for o in out if not o['ok']))
        if x.vystup: Path(x.vystup).write_text(json.dumps(out, ensure_ascii=False, indent=1))
        return
    if x.sousedni:
        r0 = sousedni(data, items, jen=vyber); nove = PR.nove_ramy(items, vynech=tuple(int(v) for v in x.vynech.split(',') if v)); r1 = sousedni(data, items, jen=vyber); out = []
        for k in sorted(r0):
            d0, a0 = r0[k]; d1, a1 = r1[k]; zmena = k[0] in nove or k[1] in nove
            ok = d1 >= min(d0, 2.0) - 0.05
            out.append(dict(dite=k[0], rodic=k[1], druh=k[2], r16_mm=d0, nove_mm=d1, uhel=a1, novy_ram=zmena, ok=bool(ok)))
            if zmena: print(f'  kloub {k[0]:2d} ({k[0]}↔{k[1]}) {k[2]:28s} R16 {d0:6.2f} mm → nové {d1:6.2f} mm při {a1:7.2f}°', 'OK' if ok else 'PORUŠENO', flush=True)
        print('sousední články: nové rámy', nove, 'porušení', sum(1 for o in out if not o['ok']))
        if x.vystup: Path(x.vystup).write_text(json.dumps(out, ensure_ascii=False, indent=1))
        return
    nove = [] if x.bez_novych else PR.nove_ramy(items, vynech=tuple(int(v) for v in x.vynech.split(',') if v))
    G = skupiny(items); podlaha = None
    soubor = ROOT / f'zdroj/pevnost/pohyby/{x.pohyb}.json.gz'
    if x.pohyb == 'prelez': W = svety_prelezu(data, x.krok); nazvy = None
    elif x.pohyb != 'vse' and soubor.exists():   # jeden pohyb (q, rt) – mezery a nejnižší díl nad podlahou (bez chodidel), nové rámy včetně
        d_ = json.load(gzip.open(soubor, 'rt')); Q = np.array(d_['q'], float)[::x.krok]; RT = d_['rt'][::x.krok]
        W = svety_poloh(data, Q); nazvy = [x.pohyb] * len(W); Pm, Em = np.array(data['P']), np.array(data['E']); podlaha = (1e9, None, -1)
        for i, (q, rt) in enumerate(zip(Q, RT)):
            w = P.fk(list(q), rt, Pm, Em)
            for (l, k), g in G.items():
                if l in (7, 17): continue
                R, t = w[l]
                if float((g['corners'] @ R.T + t)[:, 2].min()) > podlaha[0]: continue
                z = float((g['V'] @ R.T + t)[:, 2].min())
                if z < podlaha[0]: podlaha = (z, [l, k], i)
        print(f'nejnižší díl mimo chodidla {podlaha[0]:.1f} mm nad podlahou: {podlaha[1]} v poloze {podlaha[2]}', flush=True)
    else:   # všechny čisté pohyby stránky, přelez a klíčové polohy (přechody mezi nimi po 2°); zrcadlové polohy dávají stejné mezery
        S = PR.ciste(PR.sekvence(data)); nazvy = []; Q = []
        for n, q in S:
            qq = PR.husta(q, 2.0, 0.5) if len(q) < 12 else q[::x.krok]; Q.append(qq); nazvy += [n] * len(qq)
        W = svety_poloh(data, np.vstack(Q))
    pp = [p for p in pary(G, False) if not vyber or p[0][0] in vyber or p[1][0] in vyber]
    b = minima(G, pp, W, cut=14.0)
    r = sorted(((d, i, a_, b_) for (a_, b_), (d, i) in b.items()), key=lambda t: t[0])
    jm = (lambda i: nazvy[i]) if nazvy else (lambda i: 'prelez')
    out = [dict(mm=d, poloha=i, pohyb=jm(i), a=list(a_), b=list(b_)) for d, i, a_, b_ in r if d < 12.0]
    print('nesousední články a kryty: poloh', len(W), 'nové rámy', nove, 'minimum', round(r[0][0], 2) if r else None, flush=True)
    for d, i, a_, b_ in r[:14]:
        if d < 11.5: print('  ', round(d, 2), 'mm', a_, b_, 'poloha', i, jm(i), flush=True)
    vys = dict(poloh=len(W), nove_ramy=nove, minimum_mm=r[0][0] if r else None, dvojice=out, jen_clanky=vyber)
    if podlaha: vys['podlaha'] = dict(mm=podlaha[0], dil=podlaha[1], poloha=podlaha[2], krok=x.krok)
    if x.vystup: Path(x.vystup).write_text(json.dumps(vys, ensure_ascii=False, indent=1))

if __name__ == '__main__': main()
