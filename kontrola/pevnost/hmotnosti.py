"""Hmotnosti článků s novými rámy (etapa 7): k hmotnosti a těžišti článku z modelu (kontrola/data/model.json, LINKS)
se přičte rozdíl hmotnosti tisku nového rámu proti rámu R16 v těžišti přidaného materiálu.

python3 -I kontrola/pevnost/hmotnosti.py [--vystup zdroj/pevnost/ukoly/hmotnosti.json]

Hmotnost tisku obou rámů stejným odhadem (ramy.json, trup-skrin.json: 5 obvodů 2,25 mm + 40 % výplň, PETG 1,27 g/cm³),
těžiště z objemu sítě (STL nového rámu, přesná síť R16) – rozdíl se tak nezávisle na tom, jak byl odhadnut základ LINKS.
Pravé články (12–20) jsou zrcadlem levých v ose x, krk a hlava a trup jsou uprostřed.
"""
import sys, json, argparse, re
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import paze as PZ, prostor as PR

def teziste(meshes):
    """Objem (mm³) a těžiště skupiny uzavřených sítí."""
    V = sum(abs(m.volume) for m in meshes)
    return V, sum(abs(m.volume) * np.asarray(m.center_mass) for m in meshes) / V

def nove_site(L):
    import trimesh
    if L == 22: vzor = r'ram-22-[a-z]+-etapa(\d+)\.stl'
    elif L in (0, 1): vzor = rf'ram-{L:02d}-etapa(\d+)\.stl'
    else: vzor = rf'ram-{L:02d}-l-etapa(\d+)\.stl'
    fs = [(int(re.fullmatch(vzor, f.name).group(1)), f) for f in PR.TISK.glob('ram-*.stl') if re.fullmatch(vzor, f.name)]
    e = max(x[0] for x in fs); return [trimesh.load(f) for x, f in fs if x == e], e

def main():
    a = argparse.ArgumentParser(); a.add_argument('--vystup', default=str(ROOT / 'zdroj/pevnost/ukoly/hmotnosti.json')); x = a.parse_args()
    M = json.loads((r16.DATA / 'model.json').read_text()); LINKS = [list(map(float, l)) for l in M['LINKS']]
    R = json.loads((ROOT / 'zdroj/pevnost/ukoly/ramy.json').read_text()); T = json.loads((ROOT / 'zdroj/pevnost/ukoly/trup-skrin.json').read_text())
    data, items = PZ.nacti(); out = {}; nove = [list(l) for l in LINKS]
    for L in [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 22]:
        ram = [it for it in items if it['frame'] and it['link'] == L][0]; r16 = PR.hlavni_telesa(ram['v'], ram['f'], 1e-4)
        sit, e = nove_site(L)
        if L == 22:
            hm = T['hmotnost_g']; m_n = hm['korpus'] + hm['predni'] + hm['zadni']; m_0 = hm['r16']
            # korpus a desky mají každý svůj odhad tisku (různá tloušťka) – těžiště nového trupu váhou jejich hmotností
            jm = {'korpus': 0, 'predni': 1, 'zadni': 2}; casti = sorted(PR.TISK.glob(f'ram-22-*-etapa{e}.stl'))
            import trimesh
            c_n = sum(hm[f.name.split('-')[2]] * np.asarray(trimesh.load(f).center_mass) for f in casti) / m_n
        else:
            m_n, m_0 = R[str(L)]['hmotnost_g'], R[str(L)]['hmotnost_r16_g']; _, c_n = teziste(sit)
        _, c_0 = teziste(r16); dm = (m_n - m_0) / 1000.0
        c_d = (m_n * c_n - m_0 * c_0) / (m_n - m_0) if abs(m_n - m_0) >= 1.0 else c_n   # pod 1 g se těžiště rozdílu neurčuje (dělení malým číslem)
        cil = [L] if L in (0, 1, 22) else [L, L + 10]
        for j in cil:
            cd = c_d * np.array([-1.0, 1, 1]) if j >= 12 and j != 22 else c_d
            m0, c0 = LINKS[j][0], np.array(LINKS[j][1:4])
            nove[j] = [m0 + dm, *((m0 * c0 + dm * cd) / (m0 + dm)).tolist()]
            out[str(j)] = dict(ram_g=m_n, ram_r16_g=m_0, rozdil_g=m_n - m_0, teziste_rozdilu_mm=cd.tolist(), clanek_kg=m0, clanek_novy_kg=m0 + dm,
                               teziste_mm=c0.tolist(), teziste_nove_mm=nove[j][1:4], posun_tezist_mm=float(np.linalg.norm(np.array(nove[j][1:4]) - c0)), etapa_stl=e)
    m_r16 = sum(l[0] for l in LINKS); m_nov = sum(l[0] for l in nove)
    vysl = dict(popis='Hmotnosti článků (kg) a těžiště (mm, souřadnice robota v nulové poloze) s novými rámy – LINKS modelu + rozdíl tisku rámu',
                hmotnost_r16_kg=m_r16, hmotnost_nova_kg=m_nov, narust_kg=m_nov - m_r16, narust_proc=100 * (m_nov - m_r16) / m_r16,
                LINKS_r16=LINKS, LINKS_nove=nove, clanky=out)
    Path(x.vystup).write_text(json.dumps(vysl, ensure_ascii=False, indent=1))
    print(f'robot {m_r16:.3f} kg → {m_nov:.3f} kg (+{1000 * (m_nov - m_r16):.0f} g, +{vysl["narust_proc"]:.1f} %)')
    for j in sorted(out, key=int): o = out[j]; print(f'  článek {j:>2}: {1000 * o["clanek_kg"]:6.1f} → {1000 * o["clanek_novy_kg"]:6.1f} g, těžiště posunuto o {o["posun_tezist_mm"]:.1f} mm')

if __name__ == '__main__': main()
