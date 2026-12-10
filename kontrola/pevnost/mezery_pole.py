"""Vzdálenostní pole dílů pro rychlý odhad mezer v doladění přelezu (etapa 8, vydání R17).

python3 -I kontrola/pevnost/mezery_pole.py <výstup.bin> [--krok 1.0] [--okraj 14] [--bodu 1000]
    (data revize podle H22_DATA jako automatická kontrola; bez něj kontrola/data)

Skupiny dílů (článek, druh) jsou stejné jako v automatické kontrole (prepocet.nacti_geometrii se zapečenými posuny revize
a přizpůsobeným rámem). Pro každou skupinu:
 - mřížka vzdálenosti k povrchu v souřadnicích článku (krok 1 mm, okraj 14 mm, uint8 po 0,1 mm, nejvýš 25,5 mm):
   povrch se navzorkuje po trojúhelnících (rozestup nejvýš polovina kroku), označí se nejbližší uzly mřížky a vzdálenost
   dá eukleidovská transformace vzdálenosti – chyba asi do 1 mm (uzel mřížky od povrchu), proto doladění míří s rezervou,
 - body povrchu (nejvzdálenější výběr z vrcholů) pro dotaz do pole druhé skupiny a pro odstup od podlahy a schodu.
Mezera dvojice = menší z (body B v poli A, body A v poli B); bez znaménka – průnik dílů pole nepozná (doladění začíná
z pohybu bez průniku dílů, průnik do schodu se počítá analyticky se znaménkem). Přesnou hodnotu dává vždy FCL
v automatické kontrole (kontrola/prepocet.py).
Formát: uint32 délka hlavičky, JSON hlavička (skupiny: článek, druh, počátek, krok, rozměry, posun bloků) a binární bloky
(body float32 n×3, pole uint8 nx·ny·nz v pořadí x nejrychleji).
"""
import sys, os, json, gzip, struct, argparse
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'kontrola'))

def skupiny(P):
    """{(článek, druh): (V, F)} stejně jako prepocet.nacti_geometrii(zaklad)"""
    import ram
    M = P.M; ed = M.get('zaklad') or {}
    items = json.load(gzip.open(os.path.join(P.DATA, 'geometrie.json.gz'), 'rt'))
    items = [dict(it, v=np.array(it['v'], float).reshape(-1, 3)) for it in items]; ram.prizpusob(items, ed, P.PAR, zaklad=M.get('zaklad'))
    G = {}
    for it in items:
        v = it['v']; f = np.array(it['f'], int).reshape(-1, 3); j = it['owner']; e = ed.get(str(j)) if isinstance(j, int) else None
        if e and it['kind'] == 'cad' and not it['frame'] and j < 22:
            d = np.array(e['d'], float)
            if e.get('rot'):
                Rr, tr = P.rot(P.AX[j], e['rot'], M['P'][j])
                if it['link'] == P.PAR[j]: v = v @ Rr.T + tr
            if 'E' in e: v = v + (d - np.array(e['E'], float) if it['link'] == j else d)
            elif not (e.get('carry') and it['link'] == j): v = v + d
        kind = 'sleeve' if it['key'] == 'r11_climb_TPU' else ('cover' if it['kind'] == 'cover' else 'body')
        G.setdefault((it['link'], kind), []).append((v, f))
    out = {}
    for k, parts in G.items():
        vs, fs, o = [], [], 0
        for v, f in parts: vs.append(v); fs.append(f + o); o += len(v)
        out[k] = (np.vstack(vs), np.vstack(fs))
    return out

def vzorky_povrchu(V, F, rozestup):
    """body na trojúhelnících po barycentrické mřížce s hranou nejvýš rozestup"""
    T = V[F]; e = np.max(np.linalg.norm(T[:, [1, 2, 0]] - T, axis=2), axis=1); n = np.maximum(1, np.ceil(e / rozestup).astype(int)); out = [V]
    for m in np.unique(n):
        sel = T[n == m]
        if m == 1: out.append(sel.mean(1)); continue
        ij = np.array([(i, j) for i in range(m + 1) for j in range(m + 1 - i)], float) / m
        w = np.c_[1 - ij.sum(1), ij]; out.append(np.einsum('kb,tbc->tkc', w, sel).reshape(-1, 3))
    return np.vstack(out)

def nejvzdalenejsi(V, n):
    V = np.unique(np.round(V, 3), axis=0)
    sel = [int(np.argmin(V[:, 2] + 1e-3 * V[:, 1] + 1e-6 * V[:, 0]))]; d = np.linalg.norm(V - V[sel[0]], axis=1)
    for _ in range(min(n, len(V)) - 1):
        i = int(np.argmax(d)); sel.append(i); d = np.minimum(d, np.linalg.norm(V - V[i], axis=1))
    return V[sel]

def main():
    a = argparse.ArgumentParser(); a.add_argument('vystup'); a.add_argument('--krok', type=float, default=1.0); a.add_argument('--okraj', type=float, default=14.0)
    a.add_argument('--bodu', type=int, default=1000); x = a.parse_args()
    import prepocet as P
    from scipy.ndimage import distance_transform_edt
    G = skupiny(P); order = {'body': 0, 'cover': 1, 'sleeve': 2}; keys = sorted(G, key=lambda k: (k[0], order[k[1]]))
    hlav = dict(revize=P.M.get('revize'), krok=x.krok, okraj=x.okraj, skupiny=[]); bloky = []; pos = 0
    for k in keys:
        V, F = G[k]; h = x.krok
        lo = V.min(0) - x.okraj; hi = V.max(0) + x.okraj; dims = np.ceil((hi - lo) / h).astype(int) + 1
        S = vzorky_povrchu(V, F, h / 2)
        idx = np.clip(np.rint((S - lo) / h).astype(int), 0, dims - 1)
        mask = np.ones(tuple(dims), bool); mask[idx[:, 0], idx[:, 1], idx[:, 2]] = False
        D = distance_transform_edt(mask) * h
        pole = np.clip(np.rint(D * 10), 0, 255).astype(np.uint8)
        body = nejvzdalenejsi(V, x.bodu).astype(np.float32)
        b1 = body.tobytes(); b2 = np.ascontiguousarray(pole.transpose(2, 1, 0)).tobytes()   # x nejrychleji
        hlav['skupiny'].append(dict(clanek=int(k[0]), druh=k[1], pocatek=[round(float(v), 4) for v in lo], rozmery=[int(v) for v in dims],
                                    bodu=len(body), body_od=pos, pole_od=pos + len(b1)))
        bloky += [b1, b2]; pos += len(b1) + len(b2)
        print(k, 'mřížka', dims.tolist(), 'vzorků povrchu', len(S), 'bodů', len(body), flush=True)
    hj = json.dumps(hlav, ensure_ascii=False).encode('utf-8')
    with open(x.vystup, 'wb') as f:
        f.write(struct.pack('<I', len(hj))); f.write(hj)
        for b in bloky: f.write(b)
    print('vzdálenostní pole:', x.vystup, round(os.path.getsize(x.vystup) / 1e6, 1), 'MB', flush=True)

if __name__ == '__main__': main()
