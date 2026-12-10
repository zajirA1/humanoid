"""MKP nového uzavřeného trupu (volá kontrola/pevnost/trup_skrin.py mkp).

Model: korpus + přední a zadní deska, spojené jen v nálitcích šroubů (desky odsazené 1 mm), voxely 0,5 mm → čtyřstěny.
Stavy (provoz 1,5× simulace, mezní stav blokovací moment serv, nejhorší z 250 kombinací směrů):
  A  opora v obou kyčlích: zatížení obou ramen, krku, baterie a řízení;
  B  opora v jedné kyčli: vetknutí jedné kyčle, druhá kyčel zatížená nejhorším zatížením kloubu ze všech úkolů (bezpečná obálka
     stoje na jedné noze i vzájemného přetlačování nohou), k tomu ramena, krk, baterie;
  C  pád přes chránič (jen mezní stav): na hruď, na záda a zezadu na rameno, opora v kyčlích.
Tuhost: posun a natočení úchytů ramen (A, B) a švihové kyčle (B) proti vetknutí do 0,5 mm a 0,5°.
"""
import sys, json
from pathlib import Path
import numpy as np
from scipy import ndimage
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prepocet as P, kriteria as K
import paze as PZ, prostor as PR, mkp as MK, ram_rust as RR, trup_skrin as TS
H = TS.H; PRAC = TS.PRAC
STALL = 3 * 0.980665
ZAT = {   # nejhorší ze všech úkolů (zdroj/pevnost/ukoly), F N, Mb N·m, Mx N·m
    'rameno': dict(F=17.19, Mb=1.057, Mx=1.033, stall=STALL, Mb_mezni=STALL),               # ohyb v mezním stavu: blokovací moment serva bočního zdvihu nebo lokte
    'kycel_svih': dict(F=0.76 * 9.81 * 1.5, Mb=0.76 * 9.81 * 0.12 * 1.5, Mx=0.3, stall=STALL, Mb_mezni=3 * 2.24152),
    # druhá kyčel ve stoji na jedné noze nese švihovou nohu (0,76 kg, těžiště ~120 mm, dynamika 1,5×). Špičky kloubu (34,5 N, 2,0 N·m z chůze) vznikají
    # ve stojné fázi, tedy na kyčli, která je ve stavu B vetknutá – přičíst je i druhé kyčli by je počítalo dvakrát. Přetlačování nohou ve stoji na obou
    # nohou kryje mezní stav: moment v ose = blokovací moment serva kyčle, ohyb = blokovací moment dvojice serv bočního náklonu.
    'krk': dict(F=2.88, Mb=0.196, Mx=0.007, stall=3 * 0.104, Mb_mezni=3 * 0.104),
    'baterie': dict(F=0.45 * 9.81 * 2, Mb=0.0, Mx=0.0, stall=0.0),                              # baterie a řízení ~0,45 kg, dynamika 2 g
}
ZAT_ZDROJ = 'etapa 4 (úkoly R16)'
def zat_etapa7():
    """Zatížení trupu z obálky těžšího robota (obalka-etapa7.json) a hmotnosti švihové nohy z hmotnosti.json; každá složka nejméně jako v etapě 4.
    Rameno = síla a ohyb v kloubu předozadního ramene (servo sedí v trupu), krk = kloub otáčení krku."""
    global ZAT_ZDROJ
    uk = ROOT / 'zdroj/pevnost/ukoly'; fo, fh = uk / 'obalka-etapa7.json', uk / 'hmotnosti.json'
    if not (fo.exists() and fh.exists()): return
    ob = json.loads(fo.read_text())['obalka']; LN = json.loads(fh.read_text())['LINKS_nove']
    def mx(j, q): return max(ob[j + s_][q] for s_ in (' · L', ' · P') if j + s_ in ob)
    for k_, j in (('rameno', 'Rameno · předozadní pohyb'), ('krk', 'Otáčení krku')):
        src = {q: (mx(j, q) if j + ' · L' in ob else ob[j][q]) for q in ('F', 'Mb', 'Mx')}
        for q, v in src.items(): ZAT[k_][q] = max(ZAT[k_][q], float(v))
    m_noha = sum(LN[i][0] for i in range(2, 8)); kv = ZAT['kycel_svih']
    kv['F'] = max(kv['F'], m_noha * 9.81 * 1.5); kv['Mb'] = max(kv['Mb'], m_noha * 9.81 * 0.12 * 1.5)
    ZAT_ZDROJ = f'etapa 7 (obalka-etapa7.json, švihová noha {m_noha:.2f} kg; složky nejméně jako v etapě 4)'
zat_etapa7()

PAD_N = 563.0; PODIL_NOHY = 1.52 / 3.03   # špička dopadu přes chránič 15 mm (pád na bok) a podíl hmotnosti nohou
FAK = dict(provoz=(1.5, 1.5), mezni=(1.5, 1.5)); FAK_PAD = dict(provoz=(0.0, 0.0), mezni=(1.0, 0.0))

def body(items, owner=None, klic=''):
    p = [PZ.vzorky(it['v'], it['f'], 0.5) for it in items if it['link'] == 22 and not it['frame'] and it['kind'] != 'cover' and klic in it['key'] and (owner is None or it['owner'] == owner)]
    return np.vstack(p)

def model_voxely(lo, shape, korpus=None):
    """Voxely modelu MKP: korpus + desky odsazené 1 mm + spojky v nálitcích. Vrací (model, korpus, desky+spojky)."""
    import trimesh
    def vox(m, dy=0.0):
        v = np.asarray(m.vertices) + [0, dy, 0]; return PR.voxelizuj(v, m.faces, lo - PR.POSUN, shape, H)
    if korpus is None: korpus = vox(trimesh.load(PRAC / 'korpus.stl'))
    ostatni = vox(trimesh.load(PRAC / 'predni.stl'), -1.0) | vox(trimesh.load(PRAC / 'zadni.stl'), +1.0) | vox(trimesh.load(PRAC / 'spojky.stl'))
    return korpus | ostatni, korpus, ostatni

def skupiny(D):
    items, data = D['items'], D['data']; Pm = np.array(data['P']); AX = np.array(P.AX, float)
    g = lambda n, pts, j, Z, **kw: dict(nazev=n, body=pts, stred=Pm[j], osa=AX[j], Z=Z, fak=FAK, **kw)
    fixL, fixP = body(items, 2), body(items, 12)
    bat = np.vstack([body(items, None, 'podlozka_baterie'), body(items, None, 'pasek_baterie')])
    ramL = g('rameno L', body(items, 8), 8, ZAT['rameno']); ramP = g('rameno P', body(items, 18), 18, ZAT['rameno'])
    krk = g('krk', body(items, 0), 0, ZAT['krk'], jen_sily=True)
    bater = dict(nazev='baterie', body=bat, stred=bat.mean(0), osa=np.array([0, 0, 1.0]), Z=ZAT['baterie'], fak=FAK, jen_sily=True)
    kyc = g('kyčel P', fixP, 12, ZAT['kycel_svih'])
    return fixL, fixP, [ramL, ramP, krk, bater], kyc

def plosky_padu():
    """Plošky chráničů (body po 1 mm v souřadnicích modelu MKP): střed přední a zadní desky 40 × 40 mm a konec zadní stěny za levým ramenem.
    Body se zadávají geometricky – zjednodušená povrchová síť nemá uvnitř rovných ploch žádné vrcholy."""
    xs, zs = np.meshgrid(np.arange(-20.0, 20.01, 1.0), np.arange(421.0, 461.01, 1.0)); xs, zs = xs.ravel(), zs.ravel()
    pp = np.c_[xs, np.full(len(xs), TS.Y0 - TS.T_DESKA - 1.0), zs]; pz = np.c_[xs, np.full(len(xs), TS.Y1 + TS.T_DESKA + 1.0), zs]
    Z_ = TS.ZADNI_STENA; ys, zz = np.meshgrid(np.arange(Z_['y'][0], Z_['y'][1] + 0.01, 1.0), np.arange(Z_['z'][0], Z_['z'][1] + 0.01, 1.0))
    pb = np.c_[np.full(ys.size, Z_['x'][1]), ys.ravel(), zz.ravel()]
    Fb = PAD_N * PODIL_NOHY; Fp = PAD_N * 0.5 * PODIL_NOHY
    s = lambda n, pts, smer, F: dict(nazev=n, body=pts, stred=pts.mean(0), osa=np.array([1.0, 0, 0]), Z=dict(F=F, Mb=0, Mx=0, stall=0), fak=FAK_PAD, jen_sily=True, smer=smer, vzd=1.6)
    return [s('pád na hruď', pp, (0, 1, 0), Fp)], [s('pád na záda', pz, (0, -1, 0), Fp)], [s('pád zezadu na rameno', pb, (-1, 0, 0), Fb)]

_SP = None
def _stav(ktery):
    """Jeden stav vetknutí (vstupy v _SP): 'A' = obě kyčle (+ pády), 'B' = jedna kyčel."""
    nodes, elems, sady, fix, tuhost, pole, rtol = _SP[ktery][:7]
    U = MK.Uloha(nodes, elems, fix, log=print, rtol=rtol, iteracni_od=_SP['iter']); r = MK.vyhodnot(U, sady, tuhost=tuhost, pole=pole)
    return ktery, r, getattr(U, 'iterace', None)

def spocti(model, lo, D, plochy=15000, maxvol=15.0, pole=True, log=print, rtol=1e-5, iteracni_od=400000):
    """MKP modelu ve stavech A, C (obě kyčle) a B (jedna kyčel)."""
    global _SP
    import multiprocessing as mp
    fixL, fixP, zatA, kyc = skupiny(D)
    for var in (dict(), dict(sigma=1.0, taubin=10), dict(sigma=0.85, taubin=3)):
        m = RR.sit_z_voxelu(model, lo, plochy=plochy, **var); nodes, elems = MK.sit_tet(m, maxvol=maxvol, presne=bool(maxvol and maxvol <= 3.0))
        if nodes is None: continue
        log(f'  síť: {len(m.faces)} ploch povrchu, {len(elems)} prvků, {len(nodes)} uzlů', flush=True)
        c1, c2, c3 = plosky_padu()
        _SP = dict(A=(nodes, elems, {'A': zatA, 'C hruď': c1, 'C záda': c2, 'C rameno': c3}, [fixL, fixP], ('rameno L', 'rameno P'), pole, rtol),
                   B=(nodes, elems, {'B': zatA + [kyc]}, [fixL], ('rameno L', 'rameno P', 'kyčel P'), pole, rtol), iter=iteracni_od)
        import gc
        vys = []
        for ktery in ('A', 'B'):   # stavy postupně (paměť); jednotková řešení uvnitř běží ve dvou podprocesech
            vys.append(_stav(ktery)); gc.collect()
            if 'chyba' in vys[-1][1]: break
        _SP = None; r = {}; chyba = None; its = []
        for _, rr, it in vys:
            if 'chyba' in rr: chyba = rr['chyba']
            else: r.update(rr)
            its += it or []
        if chyba: log('  ', chyba); continue
        if its: log('  iterace CG nejvýš', max(i for i, _ in its), 'nedokonvergovalo', sum(1 for _, c in its if c), flush=True)
        return m, r
    return None, dict(chyba='síť MKP se nepodařilo vytvořit')

TUHOST_STAVY = ('A', 'B')

def zhodnot(r, rezerva=1.0):
    """Kritéria: pevnost ze všech stavů, tuhost ze stavů TUHOST_STAVY (ostatní se jen vykážou). Vrací (směr tisku, splnění, hodnoty)."""
    smer, s, h = MK.kriteria([v if n in TUHOST_STAVY else dict(v, tuhost={}) for n, v in r.items()], rezerva_tuhosti=rezerva)
    h['stavy'] = {n: dict(provoz_vm=v['provoz']['vm_995'], mezni_vm=v['mezni']['vm_995'], provoz_napric=v['provoz']['sz_995_xyz']['xyz'.index(smer)],
                          mezni_napric=v['mezni']['sz_995_xyz']['xyz'.index(smer)], tuhost=v['tuhost']) for n, v in r.items()}
    return smer, s, h

def main(x):
    import trimesh
    D = TS.priprav(); lo, shape = D['lo'], D['shape']; cm3 = lambda v: float(v.sum()) * H ** 3 / 1000
    model, korpus, ostatni = model_voxely(lo, shape); korpus0 = korpus.copy()
    volno = PR.volno2(D['vl'], D['bl'], D['da'], H, lo)
    y = lo[1] + H * np.arange(shape[1])
    volno &= ((y > TS.Y0 + 0.25) & (y < TS.Y1 - 0.25))[None, :, None] & ~ndimage.binary_dilation(ostatni, iterations=3)   # korpus neroste do desek ani přes roviny otvorů
    volno &= ~RR.pristup(D['items'], 22, lo, shape)
    # navržené zesílení pod skříní a u ramen (podstavce kyčlí, kýl, žlaby ramen) – dosedací plochy 0,25 mm od serv
    vz = PR.volno2(D['vl'], D['bl'], D['da'], H, lo, odstup_vlastni=0.2) & ~RR.pristup(D['items'], 22, lo, shape) & ~ndimage.binary_dilation(ostatni, iterations=3)
    pridat = TS.zesileni(D, vz); del vz; lab, _ = ndimage.label(korpus | pridat); pridat &= lab == lab[tuple(np.argwhere(korpus)[0])]; del lab
    zesil_cm3 = cm3(pridat & ~korpus); korpus = korpus | pridat; del pridat
    print(f'model {cm3(korpus | ostatni):.1f} cm³ (korpus {cm3(korpus):.1f} z toho zesílení {zesil_cm3:.1f}, desky a spojky {cm3(ostatni):.1f}), R16 {cm3(D["r16"]):.1f}', flush=True)
    global TUHOST_STAVY
    if getattr(x, 'bez_rustu', False):   # rozhodnutí majitele 9. 12. 2026: skříň bez dorůstání, tuhost na jedné noze (B) posoudí řetězec v etapě 7
        TUHOST_STAVY = ('A',); x.kroky = 0
    rows = []; rez = 0.9; k = 0; overeni = None; prubeh = PRAC / 'prubeh.npz'
    if getattr(x, 'pokracuj', False) and prubeh.exists():   # navázat na přerušený výpočet
        z = np.load(prubeh, allow_pickle=True); korpus = z['korpus']; k = int(z['k']); rows = json.loads(str(z['rows'])); rez = float(z['rez']); print(f'pokračuji od kroku {k}', flush=True)
    while True:
        np.savez_compressed(prubeh, korpus=korpus, k=k, rows=json.dumps(rows), rez=rez)
        if getattr(x, 'bez_rustu', False):   # jen ověření jemnou sítí
            row = dict(krok=0, objem_korpusu_cm3=cm3(korpus), bez_rustu=True); rows.append(row); row['splneno'] = True; s = {}; h = {}
        else:
            m, r = spocti(korpus | ostatni, lo, D)
            if 'chyba' in r: rows.append(dict(krok=k, **r)); print('krok', k, r); break
            pole = [v.pop('_pole') for v in r.values()]; smer, s, h = zhodnot(r, rez)
            row = dict(krok=k, objem_korpusu_cm3=cm3(korpus), smer_tisku=smer, hodnoty=h, splneno=bool(all(s.values())), kriteria=s, prvku=r['A']['prvku']); rows.append(row)
            print('krok', k, f'korpus {row["objem_korpusu_cm3"]:.1f} tisk {smer} provoz {h["provoz_vm"]:.1f}/{h["provoz_napric"]:.1f} mezní {h["mezni_vm"]:.1f}/{h["mezni_napric"]:.1f} '
                  f'posun {h["posun_mm"]:.3f} nat {h["natoceni_deg"]:.3f}', {n: (round(v['provoz_vm'], 1), round(v['mezni_vm'], 1)) for n, v in h['stavy'].items()},
                  'OK' if row['splneno'] else [n for n, v in s.items() if not v], flush=True)
        (PRAC / 'mkp-prubeh.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1))
        if row['splneno']:
            mj, rj = spocti(korpus | ostatni, lo, D, plochy=70000, maxvol=1.5, pole=False, rtol=1e-7, iteracni_od=250000)
            if 'chyba' not in rj:
                sj, s2, h2 = zhodnot(rj); overeni = dict(krok=k, prvku=rj['A']['prvku'], smer_tisku=sj, hodnoty=h2, splneno=bool(all(s2.values())), kriteria=s2)
                print('  jemná síť', overeni['prvku'], f'provoz {h2["provoz_vm"]:.1f}/{h2["provoz_napric"]:.1f} mezní {h2["mezni_vm"]:.1f}/{h2["mezni_napric"]:.1f} posun {h2["posun_mm"]:.3f} nat {h2["natoceni_deg"]:.3f}',
                      'OK' if overeni['splneno'] else [n for n, v in s2.items() if not v], flush=True)
                if overeni['splneno']: break
                rez *= 0.85
            else: print('  jemná síť selhala', rj); break
        if k >= x.kroky: break
        cen = np.vstack([p[0] for p in pole]); vyuz = np.concatenate([p[1] for p in pole])
        blizko_cile = all(v for n, v in s.items() if n not in ('posun', 'natoceni')) and h['posun_mm'] <= 1.5 * K.MEZE['posun_mm'] and h['natoceni_deg'] <= 1.5 * K.MEZE['natoceni_deg']
        vr = 0.5 if blizko_cile else 1.5
        hv = ndimage.binary_dilation(PR.do_mrizky(cen[vyuz >= np.quantile(vyuz, 0.80)], lo, shape, H), iterations=4)
        d = ndimage.distance_transform_edt(~korpus) * H
        add = (d <= vr) & volno & ndimage.binary_dilation(hv & korpus, iterations=int(round((vr + 1.0) / H)))
        if not add.any(): print('není kam růst'); break
        korpus = korpus | add; k += 1
    np.savez_compressed(PRAC / 'vysledek.npz', korpus=korpus, korpus0=korpus0, ostatni=ostatni, lo=lo)
    presny = trimesh.load(PRAC / 'korpus.stl')
    vysl, jak = RR.sjednot([presny], korpus, korpus0, lo, plochy=14000)   # 14 000 ploch jako v etapě 4: se 40 000 má výstup manifoldu po uložení do STL nerozlišitelné vrcholy
    # etapa 6: serva a šrouby pouzder odečíst i z přidaného zesílení – vyhlazený povrch voxelů jinak v koutech kapes vystoupí až k servům
    vysl = TS.tm(TS.man(vysl.vertices, vysl.faces) - TS.vlastni_telesa(D['items']) - TS.srouby_pouzder(D['items']))
    hm = lambda v: RR.hmotnost_tisku(v)
    predni = PR.voxelizuj(*(lambda t: (t.vertices, t.faces))(trimesh.load(PRAC / 'predni.stl')), lo - PR.POSUN, shape, H)
    zadni = PR.voxelizuj(*(lambda t: (t.vertices, t.faces))(trimesh.load(PRAC / 'zadni.stl')), lo - PR.POSUN, shape, H)
    out = dict(kroky=rows, overeni=overeni, splneno=bool(overeni and overeni['splneno']), sit_korpusu=jak, navrh=json.loads((PRAC / 'navrh.json').read_text()),
               objem_cm3=dict(korpus=float(vysl.volume / 1000), predni=cm3(predni), zadni=cm3(zadni), r16=cm3(D['r16'])),
               hmotnost_g=dict(korpus=hm(korpus), predni=hm(predni), zadni=hm(zadni), r16=hm(D['r16'])),
               zatizeni=dict(ZAT, pad_N=PAD_N, podil_nohy=PODIL_NOHY), nove_ramy=D['nove'], zesileni_cm3=zesil_cm3, tuhost_stavy=list(TUHOST_STAVY),
               bez_rustu=bool(getattr(x, 'bez_rustu', False)))
    vysl.export(PRAC / 'korpus-vysledny.stl')
    (PRAC / 'vysledek.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print('výsledek:', jak, out['objem_cm3'], {k_: round(v) for k_, v in out['hmotnost_g'].items()}, 'SPLNĚNO' if out['splneno'] else 'NESPLNĚNO', flush=True)
