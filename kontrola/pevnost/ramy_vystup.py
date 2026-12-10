"""Náhledy a tloušťky stěn nových rámů pro stránku (paže, nohy, krk).

python3 -I kontrola/pevnost/ramy_vystup.py [články…]
Čte zdroj/pevnost/ukoly/ramy.json a STL z web/app/tisk/pevnost; zapisuje zdroj/pevnost/ukoly/ramy-nahledy.json
(náhled R16 červeně × nový modře, tloušťka stěn, soubory ke stažení).
"""
import sys, json, re, base64, io
from pathlib import Path
import numpy as np
import trimesh
from scipy import ndimage
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import paze as PZ, prostor as PR

def nahled(m0, m1, dpi=70):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    fig, ax = plt.subplots(1, 3, figsize=(9, 3.4))
    for a, (i, j), t in zip(ax, [(0, 2), (1, 2), (0, 1)], ['zepředu', 'z boku', 'shora']):
        k = [q for q in range(3) if q not in (i, j)][0]
        for m, c, al in ((m1, (0.30, 0.45, 0.55), 0.95), (m0, (0.85, 0.35, 0.25), 0.55)):
            o = np.argsort(m.triangles_center[:, k]); v = m.vertices[m.faces[o]][:, :, [i, j]]; sh = 0.45 + 0.5 * np.abs(m.face_normals[o, k])
            a.add_collection(PolyCollection(v, facecolors=[(c[0] * s, c[1] * s, c[2] * s, al) for s in sh], edgecolor='none'))
        a.autoscale(); a.set_aspect('equal'); a.set_title(t, fontsize=9); a.set_xticks([]); a.set_yticks([])
        for s_ in a.spines.values(): s_.set_visible(False)
    plt.tight_layout(); b = io.BytesIO(); plt.savefig(b, format='png', dpi=dpi, transparent=True); plt.close(fig)
    return base64.b64encode(b.getvalue()).decode()

def tloustka(m, h=0.5):
    lo = np.floor(m.bounds[0] - 2) + PR.POSUN; shape = PR.mrizka(lo, m.bounds[1] + 2, h); occ = PR.voxelizuj(m.vertices, m.faces, lo - PR.POSUN, shape, h)
    e = ndimage.distance_transform_edt(occ) * h; hreben = (e == ndimage.maximum_filter(e, size=3)) & (e > h); t = 2 * e[hreben]
    return dict(p5_mm=float(np.percentile(t, 5)), p1_mm=float(np.percentile(t, 1)), podil_pod_3mm=float((t < 3.0).mean()))

def main():
    R = json.loads((ROOT / 'zdroj/pevnost/ukoly/ramy.json').read_text()); f = ROOT / 'zdroj/pevnost/ukoly/ramy-nahledy.json'
    N = json.loads(f.read_text()) if f.exists() else {}
    data, items = PZ.nacti(); chci = sys.argv[1:] or list(R)
    for L in chci:
        vzor = rf'ram-{int(L):02d}-etapa\d+\.stl' if int(L) in (0, 1) else rf'ram-({int(L):02d}-l|{int(L) + 10:02d}-p)-etapa\d+\.stl'   # krk a hlava bez strany
        vse = [p.name for p in PR.TISK.glob('ram-*.stl') if re.fullmatch(vzor, p.name)]
        e = max(int(re.search(r'etapa(\d+)', s_).group(1)) for s_ in vse); soubory = sorted(s_ for s_ in vse if s_.endswith(f'-etapa{e}.stl'))   # jen nejnovější etapa
        m1 = trimesh.load(PR.TISK / [s for s in soubory if '-l-' in s or int(L) in (0, 1)][0])
        ram = [it for it in items if it['frame'] and it['link'] == int(L)][0]; m0 = trimesh.util.concatenate(PR.hlavni_telesa(ram['v'], ram['f'], 1e-4))
        N[L] = dict(soubory=soubory, nahled=nahled(m0, m1), tloustka=tloustka(m1), ploch=int(len(m1.faces)), vodotesny=bool(m1.is_watertight))
        print(L, soubory, N[L]['tloustka'], N[L]['ploch'], N[L]['vodotesny'])
    f.write_text(json.dumps(N, ensure_ascii=False, indent=1))

if __name__ == '__main__': main()
