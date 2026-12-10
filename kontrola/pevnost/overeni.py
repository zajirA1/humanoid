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
raději chyba než hrubší síť). Když tetgen STL nesíťuje (split_subface/split_segment u úzkých trojúhelníků po sjednocení s R16), nouzově
voxely 0,5 mm s vyhlazeným povrchem – v ostrých koutech R16 dávají nižší napětí než STL. (Zkoušeno 10. 12.: povrch přesně zjemněný
a tetgen bez dělení povrchu (-Y) síť sestaví, ale asi 19 % čtyřstěnů jsou ploché „slivery“ – CG nedokonverguje a lineární prvky
jsou přetuhé: u kotníku vyšla poloviční poddajnost a o 30 % nižší napětí. Nepoužívat.) Vetknutí, skupiny zatížení a tuhosti jsou z ram_rust.konfigurace (stejné jako při růstu rámů).
"""
import sys, os, json, time, argparse
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost'))
UK = ROOT / 'zdroj/pevnost/ukoly'; TISK = ROOT / 'web/app/tisk/pevnost'
VYSTUP = UK / 'overeni.json'

def stl_clanku(L):
    """Nejnovější STL rámu (nejvyšší etapa) – levá strana, u krku a hlavy jediný."""
    import re, ram_rust as RR
    vzor = rf'ram-{L:02d}-etapa(\d+)\.stl' if L in RR.STRED else rf'ram-{L:02d}-l-etapa(\d+)\.stl'
    kand = [(int(m.group(1)), f) for f in TISK.glob(f'ram-{L:02d}-*.stl') for m in [re.fullmatch(vzor, f.name)] if m]
    if not kand: raise SystemExit(f'STL článku {L} nenalezeno')
    return max(kand)[1]

def over(L, maxvol=1.0, log=print, voxely=False):
    import trimesh, mkp as MK, ram_rust as RR, paze as PZ, kriteria as K
    data, items = PZ.nacti(); fix, sady, tuhost, _ = RR.konfigurace(L, data, items)
    f = stl_clanku(L); m = trimesh.load(f); t0 = time.time(); zdroj_site = 'STL'
    nodes, elems = (None, None) if voxely else MK.sit_tet(m, maxvol=maxvol, presne=True)
    if nodes is None:   # tetgen někdy jemnou síť přímo z STL nesestaví: STL → voxely 0,5 mm → vyhlazený povrch (jako při růstu rámů)
        import prostor as PR
        lo = np.floor(m.bounds[0]) - 2 * RR.H + PR.POSUN; shape = np.ceil((m.bounds[1] - lo) / RR.H).astype(int) + 3
        vox = PR.voxelizuj(m.vertices, m.faces, lo - PR.POSUN, shape, RR.H) > 0
        for var in (dict(), dict(sigma=1.0, taubin=10), dict(sigma=0.85, taubin=3)):
            mm = RR.sit_z_voxelu(vox, lo, plochy=40000, **var); nodes, elems = MK.sit_tet(mm, maxvol=maxvol, presne=True)
            if nodes is not None: zdroj_site = 'voxely z STL'; break
    if nodes is None: return dict(chyba='síť se nepodařilo vytvořit', stl=f.name)
    U = MK.Uloha(nodes, elems, fix, log=log); r = MK.vyhodnot(U, sady, tuhost=tuhost)
    if 'chyba' in r: return dict(chyba=r['chyba'], stl=f.name)
    smer, spl, hod = MK.kriteria(list(r.values()))
    (sada, v), = r.items(); tuh = v['tuhost']
    hodnotit_tuhost = bool(tuh) and L not in range(2, 8)   # u nohou rozhoduje řetězec (rozhodnutí majitele 9. 12.)
    if not hodnotit_tuhost: spl = {k: x for k, x in spl.items() if k not in ('posun', 'natoceni')}
    out = dict(stl=f.name, sit=zdroj_site, prvku=int(U.nel), cas_s=round(time.time() - t0), smer_tisku=smer, hodnoty=hod, kriteria=spl, splneno=bool(all(spl.values())),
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
