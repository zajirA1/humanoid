"""Výstup uzavřeného trupu (etapa 4) pro stránku a tisk.

python3 -I kontrola/pevnost/trup_skrin_vystup.py [--etapa 4]
Čte výsledek MKP z /tmp/trup (trup_skrin.py mkp): korpus-vysledny.stl, predni.stl, zadni.stl, vysledek.json, navrh.json.
Zapisuje STL do web/app/tisk/pevnost (ram-22-korpus/predni/zadni-etapaN.stl, souřadnice trupu, mm)
a zdroj/pevnost/ukoly/trup-skrin.json (výsledky, náhled R16 červeně × nový modře, tloušťky stěn, parametry návrhu).
"""
import sys, json, argparse
from pathlib import Path
import numpy as np
import trimesh
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import paze as PZ, prostor as PR, ramy_vystup as RV, trup_skrin as TS

def main():
    a = argparse.ArgumentParser(); a.add_argument('--etapa', type=int, default=4); x = a.parse_args()
    P = TS.PRAC; V = json.loads((P / 'vysledek.json').read_text())
    if not V.get('splneno'): raise SystemExit('výsledek MKP trupu nesplňuje kritéria – výstup nevzniká')
    dily = dict(korpus=trimesh.load(P / 'korpus-vysledny.stl'), predni=trimesh.load(P / 'predni.stl'), zadni=trimesh.load(P / 'zadni.stl'))
    PR.TISK.mkdir(parents=True, exist_ok=True); soubory = {}
    for f in PR.TISK.glob('ram-22-*.stl'): f.unlink()   # starší varianty trupu (pevnostní varianta 0.16.0)
    for n, m in dily.items():
        if not m.is_watertight: raise SystemExit(f'{n}: síť není vodotěsná')
        jm = f'ram-22-{n}-etapa{x.etapa}.stl'; m.export(PR.TISK / jm); soubory[n] = jm
    data, items = PZ.nacti(); r16 = [it for it in items if it['frame'] and it['link'] == 22][0]
    m0 = trimesh.util.concatenate(PR.hlavni_telesa(r16['v'], r16['f'], 1e-4)); m1 = trimesh.util.concatenate(list(dily.values()))
    out = dict(V, soubory=soubory, nahled=RV.nahled(m0, m1), nahled_korpus=RV.nahled(m0, dily['korpus']),
               tloustka={n: RV.tloustka(m) for n, m in dily.items()},
               ploch={n: int(len(m.faces)) for n, m in dily.items()},
               parametry=dict(deska_mm=TS.T_DESKA, nalitku_na_desku=2 * len(TS.NALITKY) - sum(1 for p in TS.NALITKY if p[0] == 0),
                              zalisky='M3, otvor Ø4 × 6,5 mm', nalitek='Ø8,5 × 12 mm'))
    f = ROOT / 'zdroj/pevnost/ukoly/trup-skrin.json'; f.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print('zapsáno', soubory, {n: round(m.volume / 1000, 1) for n, m in dily.items()}, out['tloustka'])

if __name__ == '__main__': main()
