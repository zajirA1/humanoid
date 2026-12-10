"""Etapa 4 – výstup zesíleného rámu trupu: STL (souřadnice trupu, mm), tloušťka stěn, objem, náhled pro stránku.

python3 -I kontrola/pevnost/trup_vystup.py <trup.json> <STL vybrané varianty> [--etapa 4]
Vstup: výsledek kontrola/pevnost/trup.py (doplněný o ověření jemnější sítí) a STL vybraného kroku.
Výstup: web/app/tisk/pevnost/ram-22-etapaN.stl, zdroj/pevnost/ukoly/trup-vystup.json
"""
import sys, json, argparse
from pathlib import Path
import numpy as np
import trimesh
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16

def main():
    a = argparse.ArgumentParser(); a.add_argument('vysledek'); a.add_argument('stl'); a.add_argument('--etapa', type=int, default=4); x = a.parse_args()
    import paze as PZ, paze_vystup as PV
    R = json.loads(Path(x.vysledek).read_text()); data, items = PZ.nacti()
    m1 = trimesh.load(x.stl)
    if not m1.is_watertight:
        import pymeshfix; mf = pymeshfix.MeshFix(m1.vertices, m1.faces); mf.repair(); m1 = trimesh.Trimesh(mf.points, mf.faces)
    m1.fix_normals()
    if m1.volume < 0: m1.invert()
    ram = [it for it in items if it['frame'] and it['link'] == 22][0]
    m0 = trimesh.Trimesh(ram['v'], ram['f'], process=True)
    cil = ROOT / 'web/app/tisk/pevnost'; cil.mkdir(parents=True, exist_ok=True)
    f = cil / f'ram-22-etapa{x.etapa}.stl'; m1.export(f)
    out = dict(soubor=f.name, objem_cm3=float(m1.volume / 1000), puvodni_objem_cm3=float(abs(m0.volume) / 1000) if m0.is_watertight else None,
               tloustka=PV.tloustka(m1, h=0.6), vodotesny=bool(m1.is_watertight), nahled=PV.nahled(m0, m1))
    Path(ROOT / 'zdroj/pevnost/ukoly/trup-vystup.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f.name, round(out['objem_cm3'], 1), 'cm³', out['tloustka'], 'vodotěsný', out['vodotesny'])

if __name__ == '__main__': main()
