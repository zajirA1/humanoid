"""Etapa 8 (vydání R17): přelez R17 = doladěný přelez z etapy 7 upravený pro rámy R17 (mezery dílů a odstup od schodu).

Doladěný přelez z etapy 7 s novými rámy procházel schodem (FCL: holeň −12,9 mm) a díly se k sobě přibližovaly na 1,2 mm
(zdroj/revize/R17/mezery-etapa7.json). Postup:
 1. volné končetiny – prelez_volne.py z uzlů pánve etapy 7 (prelez-ladeni.json): úseky švihu a pak jednotlivé polohy jako
    automatická kontrola (kontrola/doladeni.py), mezery z vzdálenostních polí R17, cíl 10,5 mm díly / 4,5 mm schod,
    změna kloubu v poloze nejvýš 20°,
 2. posun pánve v oknech, kde mezera zůstala pod cílem – prelez_ladeni.js s polem mezer (cil_dily, cil_okoli) a se stropem
    statiky j_strop 0,70: J nad max(0,70; J výchozího snímku) se silně trestá. Bez stropu ladění mezer zvedlo J v 288–420
    z 0,63 na 0,90 a robot v MuJoCo ve 33–50 s padal v 50–54 s (zvedání zadní nohy; serva 85 %, hmotnost +10 %).
Výsledek {q, rt} 210 mm (205 a 215 mm přizpůsobí prizpusob.js jako u každé revize). Odhad z polí je jen vodítko (proti FCL
−0,6…+0,7 mm u dílů, 0…+1,1 mm od schodu) – přesné mezery dává automatická kontrola (zdroj/revize/revize_pevnost.py kontrola),
dynamiku tempo_schodu.py --revize R17.

python3 -I kontrola/pevnost/prelez_r17.py [--pole /tmp/r17/pole-r17.bin] [--vystup zdroj/pevnost/ukoly/prelez-r17-pohyb.json]
    (pole se sestaví, když chybí: H22_DATA=zdroj/revize/R17/data python3 -I kontrola/pevnost/mezery_pole.py <pole.bin>;
     data R17 musí existovat – zdroj/revize/revize_pevnost.py data)
"""
import sys, os, json, argparse, tempfile, subprocess, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
UK = ROOT / 'zdroj/pevnost/ukoly'
R16 = ROOT / 'zdroj/revize/R16/data'; R17 = ROOT / 'zdroj/revize/R17/data'
# průchody posunu pánve: okna snímků (6 snímků/s), cíl mezery dílů a odstupu od schodu (odhad z polí, mm)
PRUCHODY = [
    dict(okna=[[110, 170], [255, 315]], cil_dily=9.9, cil_okoli=4.3),    # levá noha u hrany schodu 23 s; otočná kyčel × stehno 48 s
    dict(okna=[[200, 230], [985, 1015]], cil_dily=10.2, cil_okoli=4.3),  # levé stehno × chodidlo na koleni 36 s; trup × pravé stehno 167 s
]
J_STROP = 0.70
SPOLECNE = dict(vysky_dh=[0], okna_mezer=False, kroky=[4, 2, 1], pruchody=3, uzly=[], vaha_mezer=20, cil=0.6, rozestup=10,
                vyhlazeni=1.5, hladkost=0.002, rezerva_min_mm=12, rezerva_horni_mm=15, drift_max_mm=1.0, pruchody_retargetu=2, dalsi_uzly=[])

def model(q, rt, adresar):
    """model R16 s hmotnostmi rámů R17 (jako prelez_tezsi.model_tezsi) a daným pohybem"""
    M = json.loads((R16 / 'model.json').read_text()); LN = json.loads((UK / 'hmotnosti.json').read_text())['LINKS_nove']
    M['LINKS'] = [list(map(float, l)) for l in LN]; M['q'] = q; M['rt'] = rt
    p = Path(adresar) / 'model.json'; p.write_text(json.dumps(M)); return p

def main():
    a = argparse.ArgumentParser(); a.add_argument('--pole', default='/tmp/r17/pole-r17.bin'); a.add_argument('--vystup', default=str(UK / 'prelez-r17-pohyb.json'))
    a.add_argument('--volne', default='', help='hotový výsledek kroku 1 (prelez_volne.py) – krok 1 se přeskočí'); x = a.parse_args()
    t0 = time.time(); pole = Path(x.pole)
    if not pole.exists():
        pole.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, '-I', str(ROOT / 'kontrola/pevnost/mezery_pole.py'), str(pole)], check=True, env=dict(os.environ, H22_DATA=str(R17)))
    with tempfile.TemporaryDirectory() as td:
        vp = Path(x.volne) if x.volne else Path(td) / 'volne.json'
        if not x.volne:
            subprocess.run([sys.executable, '-I', str(ROOT / 'kontrola/pevnost/prelez_volne.py'), str(UK / 'prelez-ladeni.json'), str(pole), str(vp), '--maxp', '20'], check=True)
        V = json.loads(vp.read_text()); q, rt = V['q'], V['rt']; souhrn = []
        for k, pr in enumerate(PRUCHODY):
            mp = model(q, rt, td); zp = Path(td) / 'z.json'; op = Path(td) / 'o.json'
            zp.write_text(json.dumps(dict(SPOLECNE, mezery_pole=str(pole), j_strop=J_STROP, **pr)))
            subprocess.run(['node', str(ROOT / 'kontrola/pevnost/prelez_ladeni.js'), str(mp), str(zp), str(op)], check=True)
            O = json.loads(op.read_text()); v = O['vysky']['0']; J0 = np.array(v['J0']); J = np.array(v['J'])
            md = [t for t in v['md'] if t is not None]; me = [t for t in v['me'] if t is not None]
            s = dict(pr, j_strop=J_STROP, uzly=O['uzly'], J_max=[round(float(J0.max()), 3), round(float(J.max()), 3)],
                     J_okna=[[w[0], w[1], round(float(J0[w[0]:w[1] + 1].max()), 3), round(float(J[w[0]:w[1] + 1].max()), 3)] for w in pr['okna']],
                     odhad_dily_mm=min(md) if md else None, odhad_okoli_mm=min(me) if me else None, drift_max_mm=round(float(max(v['drift'])), 3))
            souhrn.append(s); q, rt = v['q'], v['rt']
            print(f"[{time.time() - t0:6.0f} s] průchod {k + 1}: okna {pr['okna']}, J {s['J_max'][0]} → {s['J_max'][1]}, okna {s['J_okna']}, "
                  f"odhad díly {s['odhad_dily_mm']} mm, schod {s['odhad_okoli_mm']} mm", flush=True)
    out = dict(popis=__doc__.strip().splitlines()[0], h=210, volne=dict(cil_dily=V['cil_dily'], cil_okoli=V['cil_okoli'], maxp=V['maxp'], zasahy=V['zasahy']),
               pruchody=souhrn, q=q, rt=rt)
    Path(x.vystup).write_text(json.dumps(out)); print('→', x.vystup, f'({time.time() - t0:.0f} s)')

if __name__ == '__main__':
    main()
