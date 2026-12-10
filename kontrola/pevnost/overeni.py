"""Opakované ověření nových rámů z hotových STL s opravenými jednotkovými stavy MKP (etapa 7, 10. 12. 2026).

python3 -I kontrola/pevnost/overeni.py [články…] [--maxvol 1.0] [--voxely] [--ramy]     (výchozí 0 1 2 3 4 5 6 7 8 9 10)
  → zdroj/pevnost/ukoly/overeni.json (napětí v provozu a v mezním stavu, tuhost, poddajnost D, porovnání s dosavadním ověřením)
  → u článků řetězců (2–10) přepíše zdroj/pevnost/ukoly/poddajnost.json (vstup retezec.py pruhyb a poddajne.py)

Proč: do 10. 12. 2026 mkp.Uloha.prave_strany kladla jednotkovou sílu do těžiště uzlů úchytu (ne do bodu 'stred' = osa dalšího
kloubu) a jednotkový moment rozkládala kolem bodu 'stred', takže nesl i vedlejší sílu. U úchytů, jejichž uzly leží 20–30 mm od osy
dalšího kloubu, to zkreslovalo napětí (většinou nahoru, tedy na bezpečnou stranu) i poddajnost (u stehna vycházela záporná
natočení od momentu – fyzikálně nemožné). Zatížení (obálky sil a momentů v kloubech, kombinace, kritéria) se nemění; mění se jen
to, jak se jednotkové stavy kladou do sítě.

Síť: hotové STL z web/app/tisk/pevnost (to, co se tiskne), čtyřstěny tetgen s maxvol 1 mm³ jako jemné ověření (presne=True –
raději chyba než hrubší síť). STL se vždy nejdřív vyčistí přes manifold3d (simplify s tolerancí 0,005 mm, výš jen když tetgen
nesíťuje; objem beze změny): sjednocení s R16 nechává desítky tisíc téměř shodných vrcholů (blíž než 0,01 mm), které se v síti chovají
jako trhliny a volné shluky – boční rameno 10. 12. 2026: tuhé natočení úchytu 42–87°, na vyčištěné síti 1,0°. Síť musí projít kontrolou
kvality (nejvýš 1 000 prvků v uzlu, nejvýš 3 % plochých čtyřstěnů – pymeshfix umí díru zalepit vějířem). Když nejde ani to (stehno:
samoprůniky už v tělese R16), nouzově voxely 0,5 mm s vyhlazeným povrchem. Zkoušeno a zamítnuto: tetgen bez dělení povrchu (-Y)
na zjemněném povrchu – asi 19 % plochých čtyřstěnů, CG nedokonverguje, prvky přetuhé (kotník: poloviční poddajnost, −30 % napětí).
Tuhost úchytu (posun, natočení, poddajnost D) = tuhý pohyb materiálu úchytu vážený objemem uzlů (mkp.vyhodnot, od 10. 12. 2026).
Vetknutí, skupiny zatížení a tuhosti jsou z ram_rust.konfigurace (stejné jako při růstu rámů).
"""
import sys, os, json, time, argparse
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
UK = ROOT / 'zdroj/pevnost/ukoly'; TISK = ROOT / 'web/app/tisk/pevnost'
VYSTUP = UK / 'overeni.json'

def stl_clanku(L):
    """Nejnovější STL rámu (nejvyšší etapa) – levá strana, u krku a hlavy jediný."""
    import re, ram_rust as RR
    vzor = rf'ram-{L:02d}-etapa(\d+)\.stl' if L in RR.STRED else rf'ram-{L:02d}-l-etapa(\d+)\.stl'
    kand = [(int(m.group(1)), f) for f in TISK.glob(f'ram-{L:02d}-*.stl') for m in [re.fullmatch(vzor, f.name)] if m]
    if not kand: raise SystemExit(f'STL článku {L} nenalezeno')
    return max(kand)[1]

def kvalita_site(nodes, elems):
    """Nejvyšší počet prvků v uzlu a podíl plochých čtyřstěnů (normovaný poměr vepsané koule k nejdelší hraně < 0,05).
    pymeshfix (záloha tetgenu v mkp.sit_tet) umí díru zalepit vějířem s uzlem v tisících prvků – taková síť zkreslí MKP a AMG na ní
    vyčerpá paměť (krk a stehno 10. 12. 2026)."""
    X = np.asarray(nodes, float); T = np.asarray(elems)[:, :4]; val = np.bincount(T.ravel(), minlength=len(X)); P = X[T]
    a, b, c, d = P[:, 0], P[:, 1], P[:, 2], P[:, 3]; vol = np.abs(np.einsum('ij,ij->i', np.cross(b - a, c - a), d - a)) / 6
    pl = lambda p_, q, r: 0.5 * np.linalg.norm(np.cross(q - p_, r - p_), axis=1)
    S = pl(a, b, c) + pl(a, b, d) + pl(a, c, d) + pl(b, c, d)
    hr = np.max(np.stack([np.linalg.norm(x - y, axis=1) for x, y in ((a, b), (a, c), (a, d), (b, c), (b, d), (c, d))]), 0)
    q = 2 * np.sqrt(6) * (3 * vol / S) / hr
    return int(val.max()), float((q < 0.05).mean())

def sit_v_poradku(nodes, elems):
    if nodes is None: return False
    vmax, plochych = kvalita_site(nodes, elems); return vmax <= 1000 and plochych <= 0.03

def sit_stl_manifold(m, maxvol, tolerance=(0.005, 0.02, 0.05)):
    """Síť z STL, které tetgen přímo nesíťuje: STL → manifold3d (hlavní těleso, odhodí nulové obrácené skořepinky) → simplify s malou tolerancí
    (odstraní téměř zdegenerované trojúhelníky po sjednocení s R16, tvar se změní nejvýš o toleranci) → výstup v double → běžný tetgen s kvalitou."""
    import trimesh, manifold3d as M3, mkp as MK
    man = M3.Manifold(M3.Mesh(np.asarray(m.vertices, np.float32), np.asarray(m.faces, np.uint32)))
    if man.status() != M3.Error.NoError: return None, None, None
    hl = max(man.decompose(), key=lambda d: abs(d.volume()))
    for tol in tolerance:
        ms = hl.simplify(tol); o = ms.to_mesh64()
        t = trimesh.Trimesh(np.asarray(o.vert_properties, float)[:, :3], np.asarray(o.tri_verts, np.int64), process=False)
        if abs(ms.volume() - m.volume) > 1e-3 * abs(m.volume): continue   # tvar se nesmí znatelně změnit
        nodes, elems = MK.sit_tet(t, maxvol=maxvol, presne=True)   # může zkusit i pymeshfix – ten místy umí ubrat materiál, proto kontrola objemu sítě
        if not sit_v_poradku(nodes, elems): continue
        P = np.asarray(nodes, float)[np.asarray(elems)[:, :4]]
        objem = np.abs(np.einsum('ij,ij->i', np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), P[:, 3] - P[:, 0])).sum() / 6
        if abs(objem - m.volume) <= 1e-3 * abs(m.volume): return nodes, elems, tol
    return None, None, None

def over(L, maxvol=1.0, log=print, voxely=False):
    import trimesh, mkp as MK, ram_rust as RR, paze as PZ, kriteria as K
    data, items = PZ.nacti(); fix, sady, tuhost, _ = RR.konfigurace(L, data, items)
    f = stl_clanku(L); m = trimesh.load(f); t0 = time.time(); zdroj_site = 'STL'
    nodes = elems = None
    if not voxely:   # STL vždy přes manifold3d: simplify s tolerancí 0,005 mm sloučí téměř shodné vrcholy, které po sjednocení s R16 zůstávají
        # (desítky tisíc uzlů blíž než 0,01 mm – v síti jako trhliny a volné shluky; boční rameno 10. 12.: tuhé natočení úchytu 42–87°)
        nodes, elems, tol = sit_stl_manifold(m, maxvol)
        if nodes is not None: zdroj_site = f'STL (vyčištěné, tolerance {tol:g} mm)'.replace('.', ',')
    if nodes is None:   # tetgen někdy jemnou síť přímo z STL nesestaví: STL → voxely 0,5 mm → vyhlazený povrch (jako při růstu rámů)
        import prostor as PR
        lo = np.floor(m.bounds[0]) - 2 * RR.H + PR.POSUN; shape = np.ceil((m.bounds[1] - lo) / RR.H).astype(int) + 3
        vox = PR.voxelizuj(m.vertices, m.faces, lo - PR.POSUN, shape, RR.H) > 0
        for var in (dict(), dict(sigma=1.0, taubin=10), dict(sigma=0.85, taubin=3)):
            mm = RR.sit_z_voxelu(vox, lo, plochy=40000, **var); nodes, elems = MK.sit_tet(mm, maxvol=maxvol, presne=True)
            if nodes is not None: zdroj_site = 'voxely z STL'; break
    if nodes is None: return dict(chyba='síť se nepodařilo vytvořit', stl=f.name)
    vmax, plochych = kvalita_site(nodes, elems)
    U = MK.Uloha(nodes, elems, fix, log=log); r = MK.vyhodnot(U, sady, tuhost=tuhost)
    if 'chyba' in r: return dict(chyba=r['chyba'], stl=f.name)
    smer, spl, hod = MK.kriteria(list(r.values()))
    (sada, v), = r.items(); tuh = v['tuhost']
    hodnotit_tuhost = bool(tuh) and L not in range(2, 11)   # u nohou (9. 12.) a paží (10. 12.) rozhoduje řetězec k chodidlu a dlani – rozhodnutí majitele
    if not hodnotit_tuhost: spl = {k: x for k, x in spl.items() if k not in ('posun', 'natoceni')}
    out = dict(stl=f.name, sit=zdroj_site, prvku=int(U.nel), kvalita_site=dict(uzel_prvku_max=vmax, plochych_proc=round(100 * plochych, 2)), cas_s=round(time.time() - t0), smer_tisku=smer, hodnoty=hod, kriteria=spl, splneno=bool(all(spl.values())),
               tuhost_hodnoti_se=hodnotit_tuhost,
               tuhost={k: dict(posun_mm=t['posun_mm'], natoceni_deg=t['natoceni_deg'], D=t['D'], teziste=t['teziste'], radky=t['radky']) for k, t in tuh.items()})
    if U.iteracni and U.iterace:   # iterační řešič (velké sítě): kolik iterací CG a zda všechna jednotková řešení dokonvergovala
        out['iterace_cg'] = dict(nejvys=int(max(i for i, _ in U.iterace)), nedokonvergovalo=int(sum(1 for _, c in U.iterace if c)), reseni=len(U.iterace))
    out['zatizeni_zdroj'] = RR.ZATIZENI_ZDROJ
    out['zatizeni'] = {G['nazev']: {k: (float(v) if isinstance(v, (int, float, np.floating)) else v) for k, v in G['Z'].items()} for G in sady[sada]}
    # vzdálenost bodu 'stred' od těžiště uzlů úchytu (velikost dřívější chyby)
    out['odstup_stredu_mm'] = {G['nazev']: float(np.linalg.norm(U.X[U.uzly(G['body'], G.get('vzd', 1.3))].mean(0) - np.asarray(G['stred'], float))) for G in sady[sada]}
    return out

def zapis_ramy(L, o):
    """ramy.json ← ověření z tiskového STL (stránka ho ukazuje v tabulkách rámů): hodnoty, kritéria, síť, objem a hmotnost tisku podle STL."""
    import trimesh, prostor as PR, ram_rust as RR
    R = json.loads((UK / 'ramy.json').read_text()); f = stl_clanku(L); m = trimesh.load(f)
    lo = np.floor(m.bounds[0]) - 2 * RR.H + PR.POSUN; shape = np.ceil((m.bounds[1] - lo) / RR.H).astype(int) + 3
    vox = PR.voxelizuj(m.vertices, m.faces, lo - PR.POSUN, shape, RR.H) > 0
    r = R[str(L)]; r['objem_cm3'] = float(m.volume / 1000); r['hmotnost_g'] = RR.hmotnost_tisku(vox); r['vodotesny'] = bool(m.is_watertight); r['ploch'] = int(len(m.faces))
    r['overeni'] = dict(krok=(r.get('overeni') or {}).get('krok'), prvku=o['prvku'], smer_tisku=o['smer_tisku'], hodnoty=o['hodnoty'], splneno=o['splneno'],
                        kriteria=o['kriteria'], sit=o.get('sit', 'STL'), jednotkove_stavy='opravené 10. 12. 2026', zatizeni=o.get('zatizeni_zdroj'))
    r['splneno'] = o['splneno']; r['stl'] = f.name
    if o.get('zatizeni'): r['zatizeni'] = o['zatizeni']
    (UK / 'ramy.json').write_text(json.dumps(R, ensure_ascii=False, indent=1))

def main():
    a = argparse.ArgumentParser(); a.add_argument('clanky', nargs='*', type=int); a.add_argument('--maxvol', type=float, default=1.0)
    a.add_argument('--voxely', action='store_true', help='síť přes voxely 0,5 mm (vyhlazený povrch 40 tis. ploch) – když jemné detaily STL nafouknou úlohu nad paměť')
    a.add_argument('--ramy', action='store_true', help='výsledek zapsat i do ramy.json (tabulky rámů na stránce)'); x = a.parse_args()
    os.environ.setdefault('H22_MKP_SOUBEZNE_DO', '0')
    clanky = x.clanky or [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    out = json.loads(VYSTUP.read_text()) if VYSTUP.exists() else {}
    out.setdefault('popis', __doc__.strip().splitlines()[0]); out.setdefault('clanky', {})
    ramy = json.loads((UK / 'ramy.json').read_text())
    for L in clanky:
        r = over(L, x.maxvol, voxely=x.voxely)
        dr = ramy.get(str(L), {}).get('overeni') or {}
        r['drive'] = dict(prvku=dr.get('prvku'), hodnoty=dr.get('hodnoty'))
        dh = dr.get('hodnoty') or {}
        if 'hodnoty' in r and dh.get('posun_mm'):   # poddajnost se mezi sítěmi nesmí lišit řádově – jinak je úchyt v síti STL zkreslený (boční rameno 10. 12.)
            pom = [r['hodnoty'][k] / dh[k] for k in ('posun_mm', 'natoceni_deg') if dh.get(k)]
            if pom and (max(pom) > 2 or min(pom) < 0.5):
                r['varovani'] = f'poddajnost se liší od předchozího ověření {", ".join(f"{x:.1f}×" for x in pom)} – zkontrolovat úchyt v síti'; print(L, 'POZOR:', r['varovani'], flush=True)
        out['clanky'][str(L)] = r; VYSTUP.write_text(json.dumps(out, ensure_ascii=False, indent=1))
        if 'chyba' in r: print(L, 'CHYBA', r['chyba'], flush=True); continue
        h, d = r['hodnoty'], (dr.get('hodnoty') or {})
        print(L, r['stl'], r.get('sit'), r['prvku'], 'prvků', f"{r['cas_s']} s", 'splněno', r['splneno'], r.get('iterace_cg', ''),
              ' '.join(f"{k} {d.get(k, float('nan')):.2f}→{h[k]:.2f}" for k in ('provoz_vm', 'provoz_napric', 'mezni_vm', 'mezni_napric', 'posun_mm', 'natoceni_deg')),
              'odstup', {k: round(v, 1) for k, v in r['odstup_stredu_mm'].items()}, flush=True)
        if x.ramy and str(L) in json.loads((UK / 'ramy.json').read_text()): zapis_ramy(L, r)
        if 2 <= L <= 10 and r['tuhost']:   # poddajnost pro řetězec
            pf = UK / 'poddajnost.json'; Pd = json.loads(pf.read_text()) if pf.exists() else {}
            (sk, t), = r['tuhost'].items()
            Pd[str(L)] = dict(skupina=sk, D=t['D'], teziste=t['teziste'], radky=t['radky'], posun_mm=t['posun_mm'], natoceni_deg=t['natoceni_deg'], prvku=r['prvku'],
                              jednotkove_stavy='opravené 10. 12. 2026 (síla v bodě stred, čistý moment)')
            pf.write_text(json.dumps(Pd, ensure_ascii=False, indent=1))

if __name__ == '__main__': main()
