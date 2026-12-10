"""Přesný ořez nového rámu podle nesousedních článků (FCL na skutečných sítích ve skutečných polohách).

python3 -I kontrola/pevnost/orez_presny.py <článek> [--mez 10.3] [--etapa 5] [--kola 3]
python3 -I kontrola/pevnost/orez_presny.py <článek> --vlastni [--mez 0.5] [--pridavek 0.75] [--etapa 5]

Volný prostor pro dorůstání (prostor.py) vzniká z poloh kvantovaných po 1°; u dlouhých řetězců (noha × paže, noha × druhá noha)
to dává chybu několika milimetrů. Tento nástroj projde stejné polohy jako mezery_nove.py --pohyb vse a přelez, pro každou
polohu, kde je nový rám článku L (i jeho zrcadlový rám L+10) blíž než `mez` k nesousednímu článku nebo krytu, vezme nejbližší
bod na rámu a odebere nový materiál (ne materiál R16) v kouli o poloměru (mez − vzdálenost + 0,3 mm). Opakuje do splnění.
Odebrané oblasti uloží do /tmp/ramy/zakaz-L.npz (ram_rust.py je při dalším dorůstání nepoužije), rám zapíše do STL
a ramy.json se aktualizuje přes ram_rust.py --jen-overeni (spustit zvlášť).
--vlastni: vlastní díly článku (serva, šrouby, páky, kryty a jejich úchyty) bez pohybu – odebere nový materiál blíž než
mez + přídavek ke skutečným sítím dílů (body po 0,25 mm), aby serva šla vložit a kryty přichytit; materiál R16 zůstává.
"""
import sys, json, argparse
from pathlib import Path
import numpy as np
from scipy import ndimage
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prepocet as P
import paze as PZ, prostor as PR, mezery_nove as MN, ram_rust as RR

def polohy(data, krok=2):
    S = PR.ciste(PR.sekvence(data)); Q = [PR.husta(q, 2.0, 0.5) if len(q) < 12 else q[::krok] for _, q in S]
    return MN.svety_poloh(data, np.vstack(Q)) + MN.svety_prelezu(data, 1)

def polohy_sousedni(data, L, krok=0.25):
    """Průchod klouby článku L (vlastní kloub L a kloub dítěte L+1) a zrcadlově L+10, L+11 celým rozsahem z čistých pohybů, ostatní klouby 0."""
    Pm, Em = np.array(data['P']), np.array(data['E']); I9 = list(np.eye(3).reshape(-1)) + [0, 0, 0]
    S = PR.obe_strany(PR.ciste(PR.sekvence(data))); lo = np.min([q.min(0) for _, q in S], axis=0); hi = np.max([q.max(0) for _, q in S], axis=0); out = []
    for j in (L, L + 1, L + 10, L + 11):
        if j >= 22 or j < 0: continue
        for ang in np.arange(np.floor(lo[j]), np.ceil(hi[j]) + krok / 2, krok):
            q = np.zeros(22); q[j] = ang; out.append(P.fk(list(q), I9, Pm, Em))
    return out

def omezeni(data, items, L, mez, svety, sousedni=False):
    """Body na novém rámu článku L (souřadnice článku L) a potřebný poloměr odebrání; z rámu L i zrcadlového L+10."""
    import fcl
    G = MN.skupiny(items); out = []
    for LL, zrc in ((L, False), (L + 10, True)):
        ram = [it for it in items if it['frame'] and it['link'] == LL][0]
        m = fcl.BVHModel(); m.beginModel(len(ram['v']), len(ram['f'])); m.addSubModel(np.ascontiguousarray(ram['v'], float), np.ascontiguousarray(ram['f'], np.int32)); m.endModel()
        R0 = fcl.CollisionObject(m, fcl.Transform())
        cile = [k for k in G if k[0] != LL and ((k[1] != 'cover' and MN.soused(LL, k[0])) if sousedni else (k[1] == 'cover' or not MN.soused(LL, k[0])))]
        req = fcl.DistanceRequest(enable_nearest_points=True)
        lo_r, hi_r = ram['v'].min(0), ram['v'].max(0); rohy = np.array([[x, y, z] for x in (lo_r[0], hi_r[0]) for y in (lo_r[1], hi_r[1]) for z in (lo_r[2], hi_r[2])])
        for iw, w in enumerate(svety):
            Rl, tl = w[LL]; R0.setTransform(fcl.Transform(np.ascontiguousarray(Rl), np.ascontiguousarray(tl)))
            cw = rohy @ Rl.T + tl; a_lo, a_hi = cw.min(0), cw.max(0)
            for k in cile:
                g = G[k]; R_, t_ = w[k[0]]; c2 = g['corners'] @ R_.T + t_
                if np.maximum(0, np.maximum(a_lo - c2.max(0), c2.min(0) - a_hi)).max() >= mez: continue
                g['obj'].setTransform(fcl.Transform(np.ascontiguousarray(R_), np.ascontiguousarray(t_)))
                res = fcl.DistanceResult(); d = fcl.distance(R0, g['obj'], req, res)
                if d < mez:
                    p = np.asarray(res.nearest_points[0], float); pl = Rl.T @ (p - tl)            # do souřadnic článku LL
                    if zrc: pl = pl * np.array([-1.0, 1, 1])                                     # pravý rám = zrcadlo levého v x
                    out.append((pl, mez - d + 0.3, d, k, iw, LL, zrc))
    return out

def orez_vlastni(L, mez, pridavek, etapa, prac):
    """Ořez nového materiálu u vlastních dílů článku L (statický, celý rám najednou), zápis STL a voxelů; vrací odebraný objem cm³."""
    from scipy.spatial import cKDTree
    H = RR.H; z = np.load(prac / f'ram-{L}.npz'); new, r16, lo = z['new'], z['r16'], z['lo']
    data, items = PZ.nacti(); ram0 = [it for it in items if it['frame'] and it['link'] == L][0]
    body = np.vstack([PZ.vzorky(it['v'], it['f'], 0.25) for it in items if it['link'] == L and not it['frame']])
    pridane = new & ~r16; ii = np.argwhere(pridane); dd, _ = cKDTree(body).query(lo + H * ii, distance_upper_bound=mez + pridavek + 0.1)
    pryc = ii[dd <= mez + pridavek]; fz = prac / f'zakaz-{L}.npz'; zakaz = np.load(fz)['zakaz'] if fz.exists() else np.zeros(new.shape, bool)
    zakaz[tuple(pryc.T)] = True
    zakaz |= pridane & PR.vlastni_plne(items, L, lo, new.shape, H)   # i nový materiál uvnitř dílů (dál od povrchu než mez + přídavek)
    new = r16 | (new & ~zakaz); lab, _ = ndimage.label(new); new = lab == lab[tuple(np.argwhere(r16)[0])]
    odebrano = (int(pridane.sum()) - int((new & ~r16).sum())) * H ** 3 / 1000
    telesa = [t for t in PR.hlavni_telesa(ram0['v'], ram0['f'], min_objem=0.5)] + [t for t in PR.hlavni_telesa(ram0['v'], ram0['f'], min_objem=1e-4) if abs(t.volume) <= 0.5]
    vysl, jak = RR.sjednot(telesa, new, r16, lo); RR.zapis_stl(vysl, L, etapa)
    np.savez_compressed(prac / f'ram-{L}.npz', new=new, r16=r16, lo=lo); np.savez_compressed(fz, zakaz=zakaz)
    print(f'{L}: u vlastních dílů odebráno {odebrano:.2f} cm³ nového materiálu (voxely blíž než {mez + pridavek:.2f} mm), zapsáno: {jak}, {vysl.volume / 1000:.1f} cm³', flush=True)
    return odebrano

def main():
    a = argparse.ArgumentParser(); a.add_argument('L', type=int); a.add_argument('--mez', type=float, default=10.3); a.add_argument('--etapa', type=int, default=5)
    a.add_argument('--kola', type=int, default=3); a.add_argument('--pracovni', default='/tmp/ramy'); a.add_argument('--sousedni', action='store_true', help='sousední články v rozsahu kloubů, mez typicky 2,3 mm')
    a.add_argument('--pridavek', type=float, default=1.0, help='o kolik dál od překážky se odebírají voxely nového materiálu (mm)')
    a.add_argument('--vlastni', action='store_true', help='vlastní díly článku (serva, kryty a úchyty), bez pohybu; mez typicky 0,5 mm')
    x = a.parse_args(); L = x.L; prac = Path(x.pracovni); H = RR.H
    if x.vlastni: orez_vlastni(L, x.mez, x.pridavek, x.etapa, prac); return
    z = np.load(prac / f'ram-{L}.npz'); new, r16, lo = z['new'], z['r16'], z['lo']; shape = new.shape
    g1 = [lo[i] + H * np.arange(shape[i]) for i in range(3)]
    zakaz = np.zeros(shape, bool); fz = prac / f'zakaz-{L}.npz'
    if fz.exists(): zakaz = np.load(fz)['zakaz']
    import trimesh
    for kolo in range(x.kola):
        data, items = PZ.nacti(); PR.nove_ramy(items); svety = polohy_sousedni(data, L) if x.sousedni else polohy(data)
        om = omezeni(data, items, L, x.mez, svety, x.sousedni)
        print(f'kolo {kolo}: poloh {len(svety)}, porušení {len(om)}', (f'nejmenší {min(o[2] for o in om):.2f} mm' if om else ''), flush=True)
        if not om: break
        pridane = new & ~r16; pred = int(pridane.sum()); r16_blizko = 0; uprav = 0
        from scipy.spatial import cKDTree
        body_sk = {}
        for p, r, d, k, iw, LL, zrc in om:
            i0 = np.floor((p - r - 1.0 - lo) / H).astype(int).clip(0); i1 = np.ceil((p + r + 1.0 - lo) / H).astype(int).clip(max=np.array(shape) - 1)
            sl = tuple(slice(i0[i], i1[i] + 1) for i in range(3))
            X, Y, Z = np.meshgrid(*[g1[i][sl[i]] for i in range(3)], indexing='ij'); koule = (X - p[0]) ** 2 + (Y - p[1]) ** 2 + (Z - p[2]) ** 2 <= (r + 1.0) ** 2
            if not pridane[sl][koule].any(): r16_blizko += 1; continue   # nejbližší místo je na materiálu R16 – ořez nového materiálu nepomůže (stav R16)
            # odebrat všechen nový materiál blíž než mez + 0,3 mm k překážce v této poloze (překážka převedená do souřadnic článku)
            if k not in body_sk:
                body_sk[k] = np.vstack([PZ.vzorky(it['v'], it['f'], 0.8) for it in items if it['link'] == k[0] and
                                        (('cover' == k[1]) == (it['kind'] == 'cover')) and (k[1] != 'sleeve' or it['key'] == 'r11_climb_TPU')])
            w = svety[iw]; R_, t_ = w[k[0]]; Rl, tl = w[LL]; pw = body_sk[k] @ R_.T + t_; pl_ = (pw - tl) @ Rl
            if zrc: pl_ = pl_ * np.array([-1.0, 1, 1])
            ii = np.argwhere(pridane); c = lo + H * ii; blizko = np.all(np.abs(c - p) <= x.mez + 6.0, axis=1); ii, c = ii[blizko], c[blizko]   # okolí místa dotyku
            if len(ii):
                dd, _ = cKDTree(pl_).query(c, distance_upper_bound=x.mez + x.pridavek + 0.1); pryc = ii[dd <= x.mez + x.pridavek]   # pridavek: vyhlazená síť vystupuje nad voxely až o ~0,6 mm
                zakaz[tuple(pryc.T)] = True
            uprav += 1
        if not uprav: print('  zbylá porušení jsou jen u materiálu R16 (stav R16, nový materiál je nezhoršuje)', flush=True); break
        new = r16 | (new & ~zakaz); lab, _ = ndimage.label(new); new = lab == lab[tuple(np.argwhere(r16)[0])]
        print(f'  odebráno {(pred - int((new & ~r16).sum())) * H ** 3 / 1000:.2f} cm³ nového materiálu ({uprav} míst); porušení jen u materiálu R16: {r16_blizko}', flush=True)
        # nový rám do STL (stejně jako ram_rust), aby další kolo kontrolovalo skutečnou síť
        ram = [it for it in items if it['frame'] and it['link'] == L][0]
        data0, items0 = PZ.nacti(); ram0 = [it for it in items0 if it['frame'] and it['link'] == L][0]
        telesa = [t for t in PR.hlavni_telesa(ram0['v'], ram0['f'], min_objem=0.5)] + [t for t in PR.hlavni_telesa(ram0['v'], ram0['f'], min_objem=1e-4) if abs(t.volume) <= 0.5]
        vysl, jak = RR.sjednot(telesa, new, r16, lo); RR.zapis_stl(vysl, L, x.etapa)
        np.savez_compressed(prac / f'ram-{L}.npz', new=new, r16=r16, lo=lo); np.savez_compressed(fz, zakaz=zakaz)
        print(f'  zapsáno: {jak}, {vysl.volume / 1000:.1f} cm³', flush=True)
    else:
        data, items = PZ.nacti(); PR.nove_ramy(items); om = omezeni(data, items, L, x.mez, polohy_sousedni(data, L) if x.sousedni else polohy(data), x.sousedni)
        print('po posledním kole porušení', len(om), (f'nejmenší {min(o[2] for o in om):.2f} mm' if om else ''))

if __name__ == '__main__': main()
