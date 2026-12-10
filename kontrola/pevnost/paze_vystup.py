"""Etapa 3 – výstupy zesílených rámů paží: STL levý a pravý (zrcadlený), tloušťka stěn, hmotnost, náhled pro stránku.

python3 -I kontrola/pevnost/paze_vystup.py <paze.json> <složka STL> [--etapa 3]
Vstup: výsledek kontrola/pevnost/paze.py (vybraný krok) a jeho STL `ram-LL-k<krok>.stl` ve složce STL.
Výstup: web/app/tisk/pevnost/ram-LL-l-etapaN.stl a ram-(LL+10)-p-etapaN.stl (souřadnice článku robota), zdroj/pevnost/ukoly/paze-vystup.json
"""
import sys, json, base64, io, argparse
from pathlib import Path
import numpy as np
import trimesh
from scipy import ndimage
ROOT = Path(__file__).resolve().parents[2]
NAZEV = {8: 'Rám předozadního ramene (drží servo bočního zdvihu)', 9: 'Rám bočního ramene (drží servo lokte)',
         10: 'Rám předloktí (drží servo prstu, pevná čelist, dlaň)'}

def tloustka(m, h=0.4):
    vg = m.voxelized(h).fill(); occ = vg.matrix
    e = ndimage.distance_transform_edt(occ) * h
    hreben = (e == ndimage.maximum_filter(e, size=3)) & (e > h)
    t = 2 * e[hreben]
    return dict(p5_mm=float(np.percentile(t, 5)), min_mm=float(t.min()), p1_mm=float(np.percentile(t, 1)), podil_pod_3mm=float((t < 3.0).mean()))

def nahled(m0, m1):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    fig, ax = plt.subplots(1, 3, figsize=(9, 3.2))
    for a, (i, j), t in zip(ax, [(0, 2), (1, 2), (0, 1)], ['zepředu', 'z boku', 'shora']):
        for m, c, al in ((m1, (0.30, 0.45, 0.55), 0.9), (m0, (0.85, 0.35, 0.25), 0.55)):
            k = [q for q in range(3) if q not in (i, j)][0]; o = np.argsort(m.triangles_center[:, k])
            v = m.vertices[m.faces[o]][:, :, [i, j]]; sh = 0.45 + 0.5 * np.abs(m.face_normals[o, k])
            a.add_collection(PolyCollection(v, facecolors=[(c[0] * s, c[1] * s, c[2] * s, al) for s in sh], edgecolor='none'))
        a.autoscale(); a.set_aspect('equal'); a.set_title(t, fontsize=9); a.set_xticks([]); a.set_yticks([])
        for s_ in a.spines.values(): s_.set_visible(False)
    plt.tight_layout(); b = io.BytesIO(); plt.savefig(b, format='png', dpi=80, transparent=True); plt.close(fig)
    return base64.b64encode(b.getvalue()).decode()

def main():
    a = argparse.ArgumentParser(); a.add_argument('vysledek'); a.add_argument('stl'); a.add_argument('--etapa', type=int, default=3); x = a.parse_args()
    sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16; import paze as PZ
    R = json.loads(Path(x.vysledek).read_text()); data, items = PZ.nacti()
    cil = ROOT / 'web/app/tisk/pevnost'; cil.mkdir(parents=True, exist_ok=True); out = {}
    for L, r in sorted(R.items(), key=lambda kv: int(kv[0])):
        L = int(L); k = r['vybrano']
        var = r['varianty']; vyb = next(v for v in var if v.get('krok') == k) if k is not None else var[-1]
        m1 = trimesh.load(Path(x.stl) / f'ram-{L:02d}-k{vyb["krok"]}.stl')
        if not m1.is_watertight:
            import pymeshfix; mf = pymeshfix.MeshFix(m1.vertices, m1.faces); mf.repair(); m1 = trimesh.Trimesh(mf.points, mf.faces)
        m1.fix_normals()
        ramL = [it for it in items if it['frame'] and it['link'] == L and it['v'][:, 0].mean() > 0][0]
        m0 = trimesh.Trimesh(ramL['v'], ramL['f'], process=True)
        pr = m1.copy(); pr.apply_transform(np.diag([-1.0, 1, 1, 1]))
        if pr.volume < 0: pr.invert()
        fl = cil / f'ram-{L:02d}-l-etapa{x.etapa}.stl'; fp = cil / f'ram-{L + 10:02d}-p-etapa{x.etapa}.stl'
        m1.export(fl); pr.export(fp)
        v0 = abs(m0.volume) / 1000 if m0.is_watertight else r.get('puvodni_objem_cm3')
        out[str(L)] = dict(nazev=NAZEV[L], krok=vyb['krok'], splneno=bool(vyb.get('splneno')), puvodni=var[0], nove=vyb,
                           objem_cm3=float(m1.volume / 1000), puvodni_objem_cm3=v0, tloustka=tloustka(m1),
                           soubory=[fl.name, fp.name], nahled=nahled(m0, m1), vodotesny=bool(m1.is_watertight),
                           jemna_sit=r.get('overeni_jemnou_siti'))
        print(L, fl.name, round(m1.volume / 1000, 1), 'cm³', out[str(L)]['tloustka'], 'vodotěsný', m1.is_watertight)
    Path(ROOT / 'zdroj/pevnost/ukoly/paze-vystup.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))

if __name__ == '__main__': main()
