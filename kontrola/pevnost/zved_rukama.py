"""Etapa 7 (část 4) – pohyb Zvednutí rukama bez nástavců a jeho ověření s konečnou hmotností robota.

python3 -I kontrola/pevnost/zved_rukama.py pohyb [--vysky 40,80]
    → zdroj/pevnost/pohyby/zvedani-rukama-<výška>[-tezke].json.gz (polohy q, rt, hz, fáze, nese) a kontrola rovnováhy a statiky
python3 -I kontrola/pevnost/zved_rukama.py simulace [--vysky 40,80] [--lehke 0,250] [--tezke 500,750,1000,1250] [--jedna-ruka] [--zaznam]
    → zdroj/pevnost/ukoly/zved-rukama.json (MuJoCo s hmotnostmi nových rámů, břemeno v čelistech)
python3 -I kontrola/pevnost/zved_rukama.py obalka   → úspěšné běhy do obálky etapy 7 (obalka-etapa7.json)
python3 -I kontrola/pevnost/zved_rukama.py mezery   → přesná kontrola mezer obou drah s novými rámy (mezery_nove.py) do 'mezery'

Pohyb skládá klíčové polohy etapy 2 (ruka.json: dřep s čelistmi u madel ve výšce 40 a 80 mm nad zemí, madla vedle chodidel, a nosná
poloha ve stoji s předmětem u hrudi; prostor.sekvence: stoj → dřep → nosná poloha → stoj). Mezi nimi jde v kloubových úhlech
s plynulým rozjezdem a dojezdem. Kyčle vedou ohyb a zaostávají při narovnání (mezi(), exponent p), aby těžiště bez břemene zůstalo nad
chodidly: lineární průběh by v půli dřepu dostal těžiště prázdného robota 2 mm za paty. S těžkým předmětem v rukou je to naopak –
břemeno vpředu drží těžiště nad chodidly a pozdě narovnané kyčle by přetížily servo kyčle (statika 1 kg: p 1,5 → 114 %, p 1 → 92 %).
Proto dvě varianty: lehký předmět (do 250 g) celý cyklus s p = 1,5, těžký předmět vstává a spouští se lineárně (p = 1, stejná dráha
jako v kontrole mezer etap 4–7) a jen prázdné úseky mají p = 1,5. Obě chodidla stojí celou dobu naplocho na stejném místě (kořen
z roviny dotyků, vodorovný posun drží chodidla na místě).

Simulace: lehký předmět celý cyklus s břemenem po celou dobu; těžký předmět jen úsek s předmětem v rukou (od sevření madla v dřepu
po otevření čelistí v dřepu – předmět se bere a pokládá v klidu), prázdné úseky jsou tytéž jako u běhu bez břemene. Břemeno visí
v čelistech (bod sevření ruka.CELIST), oběma rukama napůl, s --jedna-ruka celé v pravé ruce (madlo u pravého chodidla).
"""
import sys, json, gzip, argparse, tempfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
UK = ROOT / 'zdroj/pevnost/ukoly'; POH = ROOT / 'zdroj/pevnost/pohyby'; VYSTUP = UK / 'zved-rukama.json'
HZ = 50
OTEVRENO, SEVRENO = 30.0, 0.0   # úhel prstu (°): otevřené čelisti 30°, sevřené na madle 0° (šířka asi 18 mm, ruka.json 'celisti')
# trvání (s), cílová poloha ('stoj' | 'drep' | 'nos'), úhel prstu na konci úseku, fáze, předmět v rukou
USEKY = [(1.0, 'stoj', SEVRENO, 'Stoj', False),
         (5.0, 'drep', OTEVRENO, 'Dřep k předmětu', False),
         (1.0, 'drep', SEVRENO, 'Sevření madla', False),
         (1.0, 'drep', SEVRENO, 'Převzetí váhy', True),
         (6.0, 'nos', SEVRENO, 'Vstávání s předmětem', True),
         (2.0, 'nos', SEVRENO, 'Výdrž ve stoji', True),
         (6.0, 'drep', SEVRENO, 'Spouštění', True),
         (1.0, 'drep', OTEVRENO, 'Otevření čelistí', False),
         (5.0, 'stoj', SEVRENO, 'Návrat do stoje', False),
         (1.0, 'stoj', SEVRENO, 'Stoj', False)]
KYCLE = (4, 14)
P_PRAZDNE, P_TEZKE = 1.5, 1.0   # exponent průběhu kyčlí: prázdné ruce a lehký předmět / těžký předmět v rukou
VARIANTY = {'': P_PRAZDNE, '-tezke': P_TEZKE}   # přípona souboru → exponent v úsecích s předmětem
LEHKE_DO_G = 250   # do této hmotnosti varianta pro lehký předmět

def hladce(u):
    return u * u * u * (10 + u * (-15 + 6 * u))

def mezi(qa, qb, u, p=P_PRAZDNE):
    """Poloha mezi qa a qb v podílu u: lineárně, jen kyčle jdou průběhem 1 − (1 − u)^p při ohybu a u^p při narovnání."""
    q = (1 - u) * qa + u * qb
    for j in KYCLE:
        uh = 1 - (1 - u) ** p if abs(qb[j]) > abs(qa[j]) else u ** p
        q[j] = (1 - uh) * qa[j] + uh * qb[j]
    return q

def klicove(vyska):
    import ruka as RK
    R = json.loads((UK / 'ruka.json').read_text())
    z = next(z for z in R['zved'] if z['mozne'] and int(z['vyska_mm']) == int(vyska))
    n_ = z['nosna_poloha']
    return z, dict(stoj=np.zeros(22), drep=np.array(z['q'], float),
                   nos=RK.q_zved(sh=n_['sh'], el=n_['el'], roll=z['parametry']['roll'], hip=0, knee=0, ank=0))

def s_prstem(q, g):
    q = np.array(q, float).copy(); q[11] = g; q[21] = -g; return q

def poloha_casu(K, p_nese):
    """Polohy kloubů po 1/HZ s; v každém úseku plynulý rozjezd a dojezd (5. stupeň). Vrátí polohy, fáze a příznak předmětu v rukou."""
    Q, F, N = [], [], []; q0 = s_prstem(K['stoj'], SEVRENO)
    for dt, cil, g, faze, nese in USEKY:
        q1 = s_prstem(K[cil], g); n = int(round(dt * HZ)); p = p_nese if nese else P_PRAZDNE
        for k in range(n):
            Q.append(mezi(q0, q1, hladce((k + 1) / n), p)); F.append(faze); N.append(nese)
        q0 = q1
    return np.vstack([s_prstem(K['stoj'], SEVRENO)] + Q), ['Stoj'] + F, [False] + N

def koreny(data, geo, Q):
    """Kořen každé polohy: rovina dotyků obou chodidel na podlaze (vstavani.koren), vodorovně posunutý tak, aby chodidla stála na
    místě prvního snímku. Vrátí rt, nejmenší výšku ostatních dílů nad podlahou a rozptyl dotyků (chodidla naplocho)."""
    import prepocet as P, vstavani as V
    kont = [(l, p) for l, ps in V.SOLE.items() for p in ps]; Pm, Em = np.array(data['P']), np.array(data['E'])
    RT, MZ, RZ = [], [], []; cil = None
    for q in Q:
        rt, rozptyl, mz = V.koren(data, q, kont, geo, {7, 17}); rt = list(map(float, rt))
        w = P.fk(list(q), rt, Pm, Em); B = np.array([w[l][0] @ np.array(p) + w[l][1] for l, p in kont])
        st = B[:, :2].mean(0)
        if cil is None: cil = st
        rt[9] += float(cil[0] - st[0]); rt[10] += float(cil[1] - st[1])
        RT.append(rt); MZ.append(float(mz)); RZ.append(float(rozptyl))
    return RT, np.array(MZ), np.array(RZ)

def rovnovaha(data, Q, RT, links, brem_g, ruce=(10, 20)):
    """Rezerva průmětu těžiště (s břemenem v čelistech) k okraji opory obou chodidel a výška čelistí nad podlahou po snímcích."""
    import ruka as RK
    rz, cz = [], []; L = links_s_bremenem(links, brem_g, ruce)
    for q, rt in zip(Q, RT):
        c, w = RK.teziste(data, q, rt, 0, links=L); hp, h = RK.podpora(w); rz.append(RK.rezerva(c, hp, h))
        cz.append(min(float((w[l][0] @ np.array(p) + w[l][1])[2]) for l, p in RK.CELIST.items()))
    return np.array(rz), np.array(cz)

def links_s_bremenem(links, brem_g, ruce=(10, 20)):
    import ruka as RK
    L = [list(map(float, l)) for l in links]; mb = brem_g / 1000 / len(ruce)
    for j in ruce:
        m0, c = L[j][0], np.array(L[j][1:4]); L[j] = [m0 + mb, *((m0 * c + mb * np.array(RK.CELIST[j])) / (m0 + mb))]
    return L

def statika(Q, RT, links):
    """Statika jádra simulátoru (obě chodidla celou plochou) → využití serv k jmenovitému momentu po snímcích."""
    import subprocess, prepocet as P, vstavani as V
    kont = [(l, p) for l, ps in V.SOLE.items() for p in ps]; fl = [v for l, p in kont for v in [l, *p]]
    M = json.loads((r16.DATA / 'model.json').read_text()); M['LINKS'] = links
    with tempfile.TemporaryDirectory() as td:
        mp, a, b = Path(td) / 'm.json', Path(td) / 'v.json', Path(td) / 'o.json'; mp.write_text(json.dumps(M))
        a.write_text(json.dumps(dict(frames=[dict(q=list(map(float, q)), rt=rt, fl=fl) for q, rt in zip(Q, RT)])))
        subprocess.run(['node', str(ROOT / 'kontrola/pevnost/statika_pohybu.js'), str(mp), str(a), str(b)], check=True, capture_output=True)
        fr = json.loads(b.read_text())['frames']
    return np.array([[abs(t) / P.LIM[j] if j not in (11, 21) else 0.0 for j, t in enumerate(f['ff'])] if f['ff'] else [np.inf] * 22 for f in fr])

def cmd_pohyb(x):
    import prepocet as P, tempo_schodu as T
    data = T.nacti_prizpusobeni((210,))[210]; geo, _ = P.nacti_geometrii(data['edits'], pouze_vrcholy=True)
    LN = json.loads(Path(x.hmotnosti).read_text())['LINKS_nove']; out = {}
    for v in map(int, x.vysky.split(',')):
        z, K = klicove(v)
        for pr, p in VARIANTY.items():
            Q, F, N = poloha_casu(K, p); RT, MZ, RZ = koreny(data, geo, Q); N_ = np.array(N)
            rz0, cz = rovnovaha(data, Q, RT, LN, 0); o = dict(snimku=len(Q), delka_s=round((len(Q) - 1) / HZ, 2), p_kycle_s_predmetem=p,
                                                             min_vyska_dilu_mm=round(float(MZ.min()), 1), rozptyl_dotyku_mm=round(float(RZ.max()), 2),
                                                             celisti_min_z_mm=round(float(cz.min()), 1), prazdne_rezerva_mm=round(float(rz0[~N_].min()), 1), s_predmetem={})
            for g in ((0, 250, 1000) if not pr else (500, 750, 1000, 1250, 1500)):   # úseky s předmětem: rezerva těžiště a statika serv (lehká dráha s 1 kg pro srovnání)
                rz, _ = rovnovaha(data, Q[N_], [r for r, n in zip(RT, N) if n], LN, g)
                U = statika(Q[N_][::5], [r for r, n in zip(RT, N) if n][::5], links_s_bremenem(LN, g)); jm = U.max(0); k = int(jm.argmax())
                o['s_predmetem'][str(g)] = dict(rezerva_mm=round(float(rz.min()), 1), vyuziti=round(float(jm.max()), 3), kloub=P.JN[k])
            f = POH / f'zvedani-rukama-{v}{pr}.json.gz'
            with open(f, 'wb') as fh, gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0) as g_:   # bez času v hlavičce – stejný obsah, stejný soubor
                g_.write(json.dumps(dict(hz=HZ, q=[[round(float(a), 3) for a in q] for q in Q], rt=[[round(a, 6) if i < 9 else round(a, 3) for i, a in enumerate(r)] for r in RT],
                                         faze=F, nese=N, vyska_mm=v, p_kycle_s_predmetem=p, p_kycle_prazdne=P_PRAZDNE,
                                         useky=[dict(trvani_s=dt, cil=c, prst_deg=g, faze=fz, nese=ns) for dt, c, g, fz, ns in USEKY],
                                         klicove={k: list(map(float, q)) for k, q in K.items()}), separators=(',', ':')).encode('utf-8'))
            out[f'{v}{pr}'] = o; print(v, pr or '-lehke', o, flush=True)
    return out

def cast_s_predmetem(nazev):
    """Úsek pohybu s předmětem v rukou (od začátku sevření madla po konec otevření čelistí) jako dočasný soubor pohybu."""
    d = json.load(gzip.open(POH / f'{nazev}.json.gz', 'rt')); F = d['faze']
    i0 = F.index('Sevření madla'); i1 = len(F) - 1 - F[::-1].index('Otevření čelistí')
    td = tempfile.TemporaryDirectory(); f = Path(td.name) / f'{nazev}-s-predmetem.json.gz'
    with gzip.open(f, 'wt', encoding='utf-8') as g: json.dump(dict(hz=d['hz'], q=d['q'][i0:i1 + 1], rt=d['rt'][i0:i1 + 1]), g)
    return td, f, (i1 - i0) / d['hz']

def cmd_simulace(x):
    import zatizeni_ukolu as ZU, ruka as RK
    LN = json.loads(Path(x.hmotnosti).read_text())['LINKS_nove']
    J = json.loads(VYSTUP.read_text()) if VYSTUP.exists() else {}
    J['popis'] = __doc__.strip().splitlines()[0]; J['hmotnosti'] = Path(x.hmotnosti).name; J.setdefault('vysledky', {})
    J['useky'] = [dict(trvani_s=dt, cil=c, prst_deg=g, faze=f, nese=n) for dt, c, g, f, n in USEKY]; J['bod_bremene'] = 'čelisti (ruka.CELIST)'
    ruce = (20,) if x.jedna_ruka else (10, 20); pr = '_P' if x.jedna_ruka else ''
    for v in map(int, x.vysky.split(',')):
        for var, brema in (('lehke', x.lehke), ('tezke', x.tezke)):
            for g in [float(b) for b in brema.split(',') if b]:
                klic = f'{v}_{var}_{int(g)}{pr}'; zz = f'/tmp/retezec/zz-zvedani-rukama-{v}-{var}-{int(g)}{pr}.npz' if x.zaznam else None
                if zz: Path(zz).parent.mkdir(parents=True, exist_ok=True)
                td = None
                if var == 'lehke': pohyb = f'zvedani-rukama-{v}'; cast = 'celý cyklus'
                else: td, pohyb, delka = cast_s_predmetem(f'zvedani-rukama-{v}-tezke'); cast = f'úsek s předmětem ({delka:.0f} s)'
                try: r = ZU.simuluj(str(pohyb), brem_g=g, ruce=ruce, links_nove=LN, bod_bremene=RK.CELIST, zaznam=zz)
                finally:
                    if td: td.cleanup()
                r.update(pohyb=f'zvedani-rukama-{v}' + ('' if var == 'lehke' else '-tezke'), vyska_mm=v, varianta=var, cast=cast, ruce='pravá' if x.jedna_ruka else 'obě')
                J['vysledky'][klic] = r; VYSTUP.write_text(json.dumps(J, ensure_ascii=False, indent=1))
                print(klic, cast, 'úspěch', r['uspech'], 'pád', r['pad_s'], f'nejvíc {r["moment_kloub"]} {100 * r["moment_max"]:.0f} %, na mezi {100 * r["na_mezi"]:.1f} % času,',
                      f'náklon {r["naklon_max_deg"]:.1f}°, odchylka {r["odchylka_max_mm"]:.1f} mm', flush=True)
    # nejtěžší břemeno, které projde: bez pádu, náklon do 5°, serva na jmenovité mezi nejvýš 2 % času
    J['zvladne'] = {}
    for k, r in J['vysledky'].items():
        kk = f'{r["vyska_mm"]}_{"prava" if r.get("ruce") == "pravá" else "obe"}'; J['zvladne'].setdefault(kk, 0)
        if prosel(r): J['zvladne'][kk] = max(J['zvladne'][kk], r['brem_g'])
    VYSTUP.write_text(json.dumps(J, ensure_ascii=False, indent=1)); print('zvládne', J['zvladne'])

def prosel(r):
    return bool(r['uspech'] and r['naklon_max_deg'] < 5 and r['na_mezi'] <= 0.02)

def cmd_mezery(x):
    """Přesná kontrola mezer s novými rámy (mezery_nove.py, po 2 snímcích = 0,04 s) pro oba soubory pohybu každé výšky → 'mezery'."""
    import subprocess
    J = json.loads(VYSTUP.read_text()) if VYSTUP.exists() else {}; J.setdefault('mezery', {})
    for v in map(int, x.vysky.split(',')):
        for pr in VARIANTY:
            n = f'zvedani-rukama-{v}{pr}'
            with tempfile.TemporaryDirectory() as td:
                f = Path(td) / 'm.json'
                subprocess.run([sys.executable, '-I', str(ROOT / 'kontrola/pevnost/mezery_nove.py'), '--pohyb', n, '--krok', '2', '--vystup', str(f)], check=True)
                m = json.loads(f.read_text())
            J['mezery'][n] = dict(poloh=m['poloh'], minimum_mm=round(m['minimum_mm'], 2), podlaha_mm=round(m['podlaha']['mm'], 1), podlaha_dil=m['podlaha']['dil'],
                                  pod_10mm=[d for d in m['dvojice'] if d['mm'] < 10.0])
            VYSTUP.write_text(json.dumps(J, ensure_ascii=False, indent=1)); print(n, J['mezery'][n], flush=True)

def cmd_obalka(x):
    """Úspěšné běhy (meze jako 'zvladne') přidá do obálky etapy 7 jako úkoly zved_rukama_<klíč>; obálka se zvětší, kde je zvednutí
    rukama vyšší. Rámy berou každou složku nejméně jako v etapě 1 (ram_rust.zatizeni_etapa7), trup z kloubů ramene a krku."""
    f = UK / 'obalka-etapa7.json'; O = json.loads(f.read_text()); Z = json.loads(VYSTUP.read_text()); ob = O['obalka']; zmeny = []
    O['ukoly'] = {k: v for k, v in O['ukoly'].items() if not k.startswith('zved_rukama_')}
    for k, r in Z['vysledky'].items():
        if not prosel(r): continue
        u = f'zved_rukama_{k}'; O['ukoly'][u] = r
        for j, v in r['klouby'].items():
            o = ob.setdefault(j, dict(F=0.0, Fk='', Mb=0.0, Mbk='', Mx=0.0, tau=0.0, jmen=v['jmen']))
            if v['F'] > o['F']: o['F'], o['Fk'] = v['F'], u; zmeny.append(f'{j} F')
            if v['Mb'] > o['Mb']: o['Mb'], o['Mbk'] = v['Mb'], u; zmeny.append(f'{j} Mb')
            if v['Mx'] > o['Mx']: o['Mx'] = v['Mx']; zmeny.append(f'{j} Mx')
            o['tau'] = max(o['tau'], v['tau'])
    O['zved_rukama'] = dict(popis='zvednutí rukama bez nástavců (zved-rukama.json, úspěšné běhy)', zvetsene_slozky=sorted(set(zmeny)))
    f.write_text(json.dumps(O, ensure_ascii=False, indent=1)); print('obálka: zvětšené složky', sorted(set(zmeny)))

def main():
    a = argparse.ArgumentParser(); a.add_argument('prikaz', choices=('pohyb', 'simulace', 'obalka', 'mezery')); a.add_argument('--vysky', default='40,80')
    a.add_argument('--lehke', default='0,250'); a.add_argument('--tezke', default='500,750,1000,1250')
    a.add_argument('--hmotnosti', default=str(UK / 'hmotnosti.json'))
    a.add_argument('--zaznam', action='store_true', help='časové řady sil pro retezec.py (/tmp/retezec/zz-zvedani-rukama-*.npz)')
    a.add_argument('--jedna-ruka', action='store_true', help='celé břemeno jen v pravé ruce (madlo u pravého chodidla)'); x = a.parse_args()
    if x.prikaz == 'pohyb':
        o = cmd_pohyb(x); J = json.loads(VYSTUP.read_text()) if VYSTUP.exists() else {}; J['pohyb'] = o; VYSTUP.write_text(json.dumps(J, ensure_ascii=False, indent=1))
    elif x.prikaz == 'obalka': cmd_obalka(x)
    elif x.prikaz == 'mezery': cmd_mezery(x)
    else: cmd_simulace(x)

if __name__ == '__main__': main()
