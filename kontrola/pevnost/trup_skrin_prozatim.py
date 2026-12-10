"""Prozatímní trup do web/app/tisk/pevnost jako překážka pro dorůstání paží (návrh + navržené zesílení, bez MKP dorůstání).

python3 -I kontrola/pevnost/trup_skrin_prozatim.py [--etapa 4]
Výsledný trup zapíše až trup_skrin_vystup.py (po MKP); tento skript jen vytvoří stejně pojmenované soubory dřív.
"""
import sys, argparse
from pathlib import Path
import numpy as np
import trimesh
from scipy import ndimage
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prostor as PR, ram_rust as RR, trup_skrin as TS, trup_skrin_mkp as TM

def main():
    a = argparse.ArgumentParser(); a.add_argument('--etapa', type=int, default=4); x = a.parse_args(); H = TS.H
    D = TS.priprav(); lo, shape = D['lo'], D['shape']
    model, korpus, ostatni = TM.model_voxely(lo, shape); korpus0 = korpus.copy()
    vz = PR.volno2(D['vl'], D['bl'], D['da'], H, lo, odstup_vlastni=0.2) & ~RR.pristup(D['items'], 22, lo, shape) & ~ndimage.binary_dilation(ostatni, iterations=3)
    pridat = TS.zesileni(D, vz); del vz; lab, _ = ndimage.label(korpus | pridat); pridat &= lab == lab[tuple(np.argwhere(korpus)[0])]
    korpus |= pridat
    vysl, jak = RR.sjednot([trimesh.load(TS.PRAC / 'korpus.stl')], korpus, korpus0, lo)
    for f in PR.TISK.glob('ram-22-*.stl'): f.unlink()
    vysl.export(PR.TISK / f'ram-22-korpus-etapa{x.etapa}.stl')
    for n in ('predni', 'zadni'): trimesh.load(TS.PRAC / f'{n}.stl').export(PR.TISK / f'ram-22-{n}-etapa{x.etapa}.stl')
    np.savez_compressed(TS.PRAC / 'prozatim.npz', korpus=korpus, korpus0=korpus0, lo=lo)
    print('prozatímní trup:', jak, round(vysl.volume / 1000, 1), 'cm³, vodotěsný', vysl.is_watertight)

if __name__ == '__main__': main()
