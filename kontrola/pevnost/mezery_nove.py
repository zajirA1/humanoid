"""Mezery mezi články s novými rámy – stejná metoda jako automatická kontrola (kontrola/prepocet.py: FCL, vzdálenosti sítí).

python3 -I kontrola/pevnost/mezery_nove.py [--pohyb prelez|vse] [--bez-novych] [--krok 1] [--vynech 22] [--vystup soubor.json]
python3 -I kontrola/pevnost/mezery_nove.py --sousedni [--vystup soubor.json]

Rámy R16 se nahradí hotovými novými rámy (web/app/tisk/pevnost). Dvojice: všechny skupiny (článek, druh) na různých
článcích kromě přímých sousedů v kloubu; kryty i proti sousedům.
Pravidla projektu: nesousední články a kryty ≥ 10 mm (cíl), automatická kontrola přelezu vyžaduje ≥ 9,0 mm (ladí se na 9,5).
--sousedni: rám každého článku proti rámu a dílům souseda v celém rozsahu společného kloubu; nový rám nesmí být blíž
než rám R16, pokud je to pod 2 mm (nový materiál ≥ 2 mm).
"""
import sys, json, gzip, argparse
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost'))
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

def sousedni(data, items, krok=0.25):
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

def main():
    a = argparse.ArgumentParser(); a.add_argument('--pohyb', default='prelez'); a.add_argument('--bez-novych', action='store_true')
    a.add_argument('--krok', type=int, default=1); a.add_argument('--vystup'); a.add_argument('--vynech', default='')
    a.add_argument('--sousedni', action='store_true', help='jen rámy proti sousedním článkům v celém rozsahu kloubu, R16 × nové')
    x = a.parse_args(); data, items = PZ.nacti()
    if x.sousedni:
        r0 = sousedni(data, items); nove = PR.nove_ramy(items, vynech=tuple(int(v) for v in x.vynech.split(',') if v)); r1 = sousedni(data, items); out = []
        for k in sorted(r0):
            d0, a0 = r0[k]; d1, a1 = r1[k]; zmena = k[0] in nove or k[1] in nove
            ok = d1 >= min(d0, 2.0) - 0.05
            out.append(dict(dite=k[0], rodic=k[1], druh=k[2], r16_mm=d0, nove_mm=d1, uhel=a1, novy_ram=zmena, ok=bool(ok)))
            if zmena: print(f'  kloub {k[0]:2d} ({k[0]}↔{k[1]}) {k[2]:28s} R16 {d0:6.2f} mm → nové {d1:6.2f} mm při {a1:7.2f}°', 'OK' if ok else 'PORUŠENO', flush=True)
        print('sousední články: nové rámy', nove, 'porušení', sum(1 for o in out if not o['ok']))
        if x.vystup: Path(x.vystup).write_text(json.dumps(out, ensure_ascii=False, indent=1))
        return
    nove = [] if x.bez_novych else PR.nove_ramy(items, vynech=tuple(int(v) for v in x.vynech.split(',') if v))
    G = skupiny(items)
    if x.pohyb == 'prelez': W = svety_prelezu(data, x.krok); nazvy = None
    else:   # všechny čisté pohyby stránky, přelez a klíčové polohy (přechody mezi nimi po 2°); zrcadlové polohy dávají stejné mezery
        S = PR.ciste(PR.sekvence(data)); nazvy = []; Q = []
        for n, q in S:
            qq = PR.husta(q, 2.0, 0.5) if len(q) < 12 else q[::x.krok]; Q.append(qq); nazvy += [n] * len(qq)
        W = svety_poloh(data, np.vstack(Q))
    b = minima(G, pary(G, False), W, cut=14.0)
    r = sorted(((d, i, a_, b_) for (a_, b_), (d, i) in b.items()), key=lambda t: t[0])
    jm = (lambda i: nazvy[i]) if nazvy else (lambda i: 'prelez')
    out = [dict(mm=d, poloha=i, pohyb=jm(i), a=list(a_), b=list(b_)) for d, i, a_, b_ in r if d < 12.0]
    print('nesousední články a kryty: poloh', len(W), 'nové rámy', nove, 'minimum', round(r[0][0], 2) if r else None, flush=True)
    for d, i, a_, b_ in r[:14]:
        if d < 11.5: print('  ', round(d, 2), 'mm', a_, b_, 'poloha', i, jm(i), flush=True)
    if x.vystup: Path(x.vystup).write_text(json.dumps(dict(poloh=len(W), nove_ramy=nove, minimum_mm=r[0][0] if r else None, dvojice=out), ensure_ascii=False, indent=1))

if __name__ == '__main__': main()
