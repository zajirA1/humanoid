"""Přelez schodu s těžším robotem (etapa 7, rozhodnutí majitele 10. 12. 2026: doladit pomalejší přelez, serva zůstanou).

python3 -I kontrola/pevnost/prelez_tezsi.py ladeni [--cil 0.6] [--rezerva 15]       doladění posunu pánve (prelez_ladeni.js) → prelez-ladeni.json
python3 -I kontrola/pevnost/prelez_tezsi.py simulace [--delky 33,36,40,45] [--varianty …] [--mezery]   MuJoCo s doladěným pohybem → prelez-ladeni.json
python3 -I kontrola/pevnost/prelez_tezsi.py puvodni [--delky 40,50,60,66] [--profily běžný]          bez doladění (jen přizpůsobení) → prelez-tezsi.json
python3 -I kontrola/pevnost/prelez_tezsi.py ladeni --start zdroj/pevnost/ukoly/prelez-ladeni.json --pole <pole.bin> --vystup <soubor.json> [--okna …]
    etapa 8: doladění navíc hlídá mezery dílů (≥ cil_dily) a odstup od podlahy a schodu (≥ cil_okoli) podle vzdálenostních polí dílů R17
    (kontrola/pevnost/mezery_pole.py, mezery_pole.js) – doladěný přelez z etapy 7 s novými rámy procházel schodem. Ladění přes všechna
    okna zvedlo statiku (J 1,07); přelez R17 proto vzniká v kontrola/pevnost/prelez_r17.py (volné končetiny + krátká okna se stropem statiky).

Stejný postup a kritéria dokončení jako výběr tempa R16 (kontrola/tempo_schodu.py: odchylka trupu < 25 mm a < 8°, obě chodidla
na schodu, povel pod otáčkami naprázdno), s hmotnostmi nových rámů (zdroj/pevnost/ukoly/hmotnosti.json).

Doladění: přizpůsobený pohyb R16 mění jen posun pánve v uzlech po 10 snímcích (retarget jádra simulátoru drží opory). Posun hledá
prelez_ladeni.js společně pro schody 205, 210 a 215 mm tak, aby klesl nejvyšší poměr statického momentu serva k mezi při rozložení
sil téměř bez tření (podle něj vzniká dopředný moment) a těžiště mělo v ploše opor rezervu aspoň 12 mm (nebo jako v R16, je-li větší, počítá se nejvýš 15 mm);
opory se smějí posunout nejvýš o 1 mm. Výsledné polohy jdou do prizpusob.js jako pevné polohy (statika, dopředné momenty).
"""
import sys, json, argparse, tempfile, subprocess, time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prepocet as P, tempo_schodu as T
UK = ROOT / 'zdroj/pevnost/ukoly'
VYSTUP = UK / 'prelez-tezsi.json'; LADENI = UK / 'prelez-ladeni.json'
OKNA = [[80, 130], [205, 242], [288, 420], [460, 470], [705, 752], [798, 825], [990, 1025]]   # snímky, kde statika R16 s novými hmotnostmi přesahuje 70 % meze
# uzly navíc 2 a 5 snímků po odlehčení opory (pravá dlaň 241, pravá noha 293, pravá dlaň 463, levé koleno 709): pánev se hned po
# zvednutí nohy musí rychle zvednout – před ním ji drží noha ještě na zemi (opory nesmějí ujet)
DALSI_UZLY = [e + d for e in (241, 293, 463, 709) for d in (2, 5)]
VARIANTY = ['nominál', 'schod 205 mm', 'schod 215 mm', 'tření 0,35', 'hmotnost +10 %', 'serva 85 %', 'o 5 mm blíž']

def model_tezsi(adresar, links_nove):
    M = json.loads(T.MODEL.read_text()); M['LINKS'] = [list(map(float, l)) for l in links_nove]
    p = Path(adresar) / 'model.json'; p.write_text(json.dumps(M)); return p

def ladeni_js(model, zadani):
    with tempfile.TemporaryDirectory() as d:
        zp = Path(d) / 'z.json'; op = Path(d) / 'o.json'; zp.write_text(json.dumps(zadani))
        subprocess.run(['node', str(ROOT / 'kontrola/pevnost/prelez_ladeni.js'), str(model), str(zp), str(op)], check=True)
        return json.loads(op.read_text())

def priprav(links_nove):
    """DATA (205/210/215) bez doladění, s novými hmotnostmi; vrací dočasný adresář (musí žít po dobu výpočtu)."""
    td = tempfile.TemporaryDirectory(); p = model_tezsi(td.name, links_nove); puvodni = T.MODEL; T.MODEL = p
    try: T.DATA = T.nacti_prizpusobeni()
    finally: T.MODEL = puvodni
    T.G, T.PARY = P.nacti_geometrii(T.DATA[210]['edits'])
    return td

def priprav_doladene(links_nove, uzly, nastaveni, vysky=(205, 210, 215)):
    """DATA s doladěným posunem pánve: polohy z prelez_ladeni.js (jen vyhodnocení uzlů) → prizpusob.js jako pevné polohy."""
    td = tempfile.TemporaryDirectory(); p = model_tezsi(td.name, links_nove); puvodni = T.MODEL; T.MODEL = p; DATA = {}; info = {}
    try:
        for h in vysky:
            dh = int(round(h - P.STEP)); o = ladeni_js(p, dict(nastaveni, vysky_dh=[dh], uzly=uzly, jen_vyhodnot=True))['vysky'][str(dh)]
            DATA[h] = T.nacti_prizpusobeni((h,), pevne_polohy={k: o[k] for k in ('q', 'rt', 'drift', 'shift')})[h]; info[h] = o
    finally: T.MODEL = puvodni
    T.DATA = DATA; T.G, T.PARY = P.nacti_geometrii(DATA[210]['edits'])
    return td, info

def osa_s_prenosy(delka, profil):
    """Profil „běžný + přenosy X s“: časová osa běžného profilu na delka − přídavky a navíc X s před každým odlehčením opory
    (opora v následujícím snímku zmizí) rozložených do okna 1,2 s plánu – váha se přenese pomalu, než se opora zvedne."""
    if not profil.startswith('běžný + přenosy'): return T._casova_osa_puvodni(delka, profil)
    X = float(profil.split()[3].replace(',', '.')); sup = [set(s_) for s_ in P.M['support']]; n = len(T.DATA[210]['frames'])
    udal = [i for i in range(n - 1) if sup[i] - sup[i + 1] and i > 0]
    zaklad = np.diff(T._casova_osa_puvodni(delka - X * len(udal), 'běžný')); okno = int(round(1.2 * P.HZ)); navic = np.zeros(n - 1)
    for i in udal:
        a_ = max(0, i - okno); w = np.hanning(i - a_ + 2)[1:-1] if i - a_ > 0 else np.ones(1); navic[a_:i] += X * w / w.sum()
    return np.r_[0., np.cumsum(zaklad + navic)]

def souhrn(r):
    out = {k: r.get(k) for k in ('dokoncil', 'uspech', 'pad_s', 'moment_max', 'moment_kloub', 'na_mezi', 'odchylka_max_mm', 'odchylka_pri_dokonceni_mm',
                                 'naklon_max_deg', 'rychlost_povelu_pomer', 'rychlost_povelu_kloub', 'chodidla_na_schodu_N')}
    if 'mezery_skutecne_simulace' in r: out['mezery'] = r['mezery_skutecne_simulace']
    return out

def simuluj(ukoly, procesy=2, vypis=''):
    with ProcessPoolExecutor(max_workers=procesy, mp_context=get_context('fork')) as pool:
        for u, r in zip(ukoly, pool.map(T.vypocti, ukoly)):
            d, p, v = u[:3]
            print(f'{vypis}{d:g} s · {p:10s} {v:16s} dokončil {r["dokoncil"]!s:5s} pád {r["pad_s"]} na mezi {100 * r["na_mezi"]:.1f} % '
                  f'odchylka {r["odchylka_pri_dokonceni_mm"]:.0f} mm povel {r["rychlost_povelu_pomer"]:.2f}', flush=True)
            yield u, r

def cmd_ladeni(x, LN):
    td = tempfile.TemporaryDirectory(); p = model_tezsi(td.name, LN); LADENI = Path(x.vystup)
    puv = json.loads(LADENI.read_text()) if LADENI.exists() else {}
    start = [list(u) for u in (json.loads(Path(x.start).read_text())['uzly'] if x.start else puv.get('uzly', []) if x.navazat else [])]
    nastaveni = dict(cil=x.cil, rozestup=10, vyhlazeni=1.5, hladkost=0.002, rezerva_min_mm=x.rezerva, rezerva_horni_mm=max(15.0, x.rezerva),
                     drift_max_mm=1.0, pruchody_retargetu=2, dalsi_uzly=DALSI_UZLY)
    if x.pole: nastaveni.update(mezery_pole=str(Path(x.pole).resolve()), cil_dily=x.cil_dily, cil_okoli=x.cil_okoli, vaha_mezer=x.vaha_mezer)
    kroky = [float(k) for k in x.kroky.split(',')]
    okna_lad = [[int(a_) for a_ in w.split('-')] for w in x.okna.split(',')] if x.okna else ([] if x.jen_mezery else OKNA)
    if x.okna: nastaveni['okna_mezer'] = False   # ladí jen zadaná okna
    t0 = time.time(); o = ladeni_js(p, dict(nastaveni, vysky_dh=[-5, 0, 5], okna=okna_lad, kroky=kroky, pruchody=x.pruchody, uzly=start))
    okna = {}
    for dh, v in o['vysky'].items():
        J0, J, r0, r = map(np.array, (v['J0'], v['J'], v['rez0'], v['rez']))
        okna[str(int(P.STEP) + int(dh))] = [dict(od=a, do=b, J0=float(J0[a:b].max()), J=float(J[a:b].max()), rezerva0_mm=float(r0[a:b].min()), rezerva_mm=float(r[a:b].min()),
                                            drift_mm=float(max(v['drift'][a:b]))) for a, b in OKNA]
        okna[str(int(P.STEP) + int(dh))].append(dict(od=0, do=len(J), J0=float(J0.max()), J=float(J.max()), rezerva0_mm=float(np.nanmin(r0)), rezerva_mm=float(np.nanmin(r)),
                                                drift_mm=float(max(v['drift']))))
    out = dict(popis=__doc__.strip().splitlines()[0], nastaveni=nastaveni, okna_snimku=okna_lad, uzly=o['uzly'], posun_max_mm=float(np.abs(np.array(o['posun'])).max()),
               posun=o['posun'], statika=okna, cas_s=round(time.time() - t0), simulace={})
    if x.pole:   # odhad mezer z vzdálenostních polí po doladění (přesně je spočítá FCL v kontrole)
        out['mezery_odhad'] = {str(int(P.STEP) + int(dh)): dict(dily_mm=min(m for m in v['md'] if m is not None), okoli_mm=min(m for m in v['me'] if m is not None))
                               for dh, v in o['vysky'].items() if any(m is not None for m in v['md'])}
        out['okna_mezer'] = o.get('okna_mezer', []); out['start'] = x.start or ('navázáno' if x.navazat else 'nula')
    LADENI.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for h, ok in okna.items():
        print(h, 'mm:', '; '.join(f"{w['od']}–{w['do']}: J {w['J0']:.2f}→{w['J']:.2f}, rezerva {w['rezerva0_mm']:.1f}→{w['rezerva_mm']:.1f} mm" for w in ok))

def cmd_simulace(x, LN):
    LADENI = Path(x.vystup); L_ = json.loads(LADENI.read_text()); td, info = priprav_doladene(LN, L_['uzly'], {k: L_['nastaveni'][k] for k in ('rozestup', 'vyhlazeni', 'pruchody_retargetu', 'dalsi_uzly')})
    varianty = x.varianty.split(';') if x.varianty else VARIANTY
    ukoly = [(float(d), 'běžný', v, False, x.mezery) for d in x.delky.split(',') for v in varianty]
    sim = L_.setdefault('simulace', {})
    for (d, p, v, _, _), r in simuluj(ukoly, x.procesy):
        sim.setdefault(f'{d:g} s', {})[v] = souhrn(r); LADENI.write_text(json.dumps(L_, ensure_ascii=False, indent=1))
    td.cleanup()

def cmd_puvodni(x, LN):
    td = priprav(LN)
    if not hasattr(T, '_casova_osa_puvodni'): T._casova_osa_puvodni = T.casova_osa; T.casova_osa = osa_s_prenosy
    varianty = x.varianty.split(';') if x.varianty else ['nominál', 'schod 205 mm', 'schod 215 mm']
    ukoly = [(float(d), p, v, False, False) for d in x.delky.split(',') for p in x.profily.split(';') for v in varianty]
    out = json.loads(VYSTUP.read_text()) if VYSTUP.exists() else {'popis': 'Přelez s těžším robotem bez doladění (jen přizpůsobení hmotnostem).', 'pokusy': {}}
    for (d, p, v, _, _), r in simuluj(ukoly, x.procesy):
        out['pokusy'].setdefault(f'{d:g} s · {p}', {})[v] = souhrn(r); VYSTUP.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    td.cleanup()

def main():
    a = argparse.ArgumentParser(); a.add_argument('prikaz', choices=['ladeni', 'simulace', 'puvodni'])
    a.add_argument('--delky', default='33,36,40,45'); a.add_argument('--profily', default='běžný'); a.add_argument('--varianty', default='')
    a.add_argument('--procesy', type=int, default=2); a.add_argument('--mezery', action='store_true'); a.add_argument('--cil', type=float, default=0.6)
    a.add_argument('--rezerva', type=float, default=12.0); a.add_argument('--navazat', action='store_true', help='ladění začne z uložených uzlů')
    a.add_argument('--start', default='', help='ladění začne z uzlů v zadaném souboru (klíč uzly)')
    a.add_argument('--hmotnosti', default=str(UK / 'hmotnosti.json'))
    a.add_argument('--vystup', default=str(LADENI), help='soubor doladění (ladeni zapisuje, simulace čte a doplní)')
    a.add_argument('--pole', default='', help='vzdálenostní pole dílů (mezery_pole.py) – doladění hlídá i mezery dílů a odstup od schodu')
    a.add_argument('--cil-dily', type=float, default=10.5); a.add_argument('--cil-okoli', type=float, default=4.5); a.add_argument('--vaha-mezer', type=float, default=20.0)
    a.add_argument('--kroky', default='12,6,3'); a.add_argument('--pruchody', type=int, default=3)
    a.add_argument('--jen-mezery', action='store_true', help='ladí jen okna s mezerou pod cílem (uzly ze startu jinde beze změny)')
    a.add_argument('--okna', default='', help='ladí jen zadaná okna snímků, např. 200-320,980-1030'); x = a.parse_args()
    LN = json.loads(Path(x.hmotnosti).read_text())['LINKS_nove']
    {'ladeni': cmd_ladeni, 'simulace': cmd_simulace, 'puvodni': cmd_puvodni}[x.prikaz](x, LN)

if __name__ == '__main__': main()
