"""Zatížení kloubů v úkolech robota (MuJoCo, vnitřní síly cfrc_int), volitelně s břemenem v rukou.

python3 -I kontrola/pevnost/zatizeni_ukolu.py <pohyb> [--brem_g 0] [--ff] [--vystup soubor.json]
<pohyb> = chuze | otoceni | zvedani | sed (zdroj/pevnost/pohyby/*.json.gz) | prelez (pohyb R16 z kontroly).
Výstup: pro každý kloub maximum síly, ohybového momentu, momentu v ose a momentu serva; úspěch simulace (pád = ne).
"""
import sys, json, gzip, argparse
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import mujoco, prepocet as P, tempo_schodu as T
MODEL = r16.DATA / 'model.json'   # při nových hmotnostech dočasná kopie s jinými LINKS (simuluj, prizpusobit=True)

def nacti(pohyb):
    data = T.nacti_prizpusobeni((210,))[210]
    if pohyb == 'prelez':
        T.DATA = {210: data}
        tempo = json.loads((ROOT / 'zdroj/revize/R16/tempo-schodu.json').read_text())
        return data, data['frames'], T.casova_osa(tempo['vybrany']['delka_s'], 'běžný'), data['dopredny_moment'], P.STEP
    soubor = Path(pohyb) if str(pohyb).endswith('.json.gz') else ROOT / f'zdroj/pevnost/pohyby/{pohyb}.json.gz'   # název pohybu nebo cesta k souboru
    with gzip.open(soubor, 'rt') as f: d = json.load(f)
    frames = [dict(q=q, rt=rt) for q, rt in zip(d['q'], d['rt'])]
    casy = np.arange(len(frames)) / d['hz']
    return data, frames, casy, dopredny(data, frames), 0.01

def body_chodidel():
    # body chodidel (souřadnice článku 7 a 17) ze všech dotyků přelezu R16
    M = json.loads(MODEL.read_text()); B = {7: set(), 17: set()}
    for fl in M['contacts']:
        for k in range(0, len(fl), 4):
            if fl[k] in B: B[fl[k]].add(tuple(round(v, 2) for v in fl[k + 1:k + 4]))
    return {k: np.array(sorted(v)) for k, v in B.items()}

def dopredny(data, frames, tol=3.0):
    # dotyky = body chodidel do 3 mm nad podlahou; statika jádra simulátoru → dopředný moment (jako u přelezu)
    import subprocess, tempfile
    from scipy.ndimage import gaussian_filter1d
    B = body_chodidel(); vst = []
    for f in frames:
        w = P.fk(f['q'], f['rt'], np.array(data['P']), np.array(data['E'])); fl = []
        for l, pts in B.items():
            R, t = w[l]; z = (pts @ R.T + t)[:, 2]
            zmin = z.min()
            for p_, zz in zip(pts, z):
                if zz < zmin + tol and zz < 8: fl += [l, *map(float, p_)]
        vst.append(dict(q=f['q'], rt=f['rt'], fl=fl))
    with tempfile.TemporaryDirectory() as td:
        a, b = Path(td) / 'v.json', Path(td) / 'o.json'; a.write_text(json.dumps(dict(frames=vst)))
        subprocess.run(['node', str(ROOT / 'kontrola/pevnost/statika_pohybu.js'), str(MODEL), str(a), str(b)], check=True, capture_output=True)
        o = json.loads(b.read_text())
    ff = np.array([x['ff'] or [0] * 22 for x in o['frames']]); ff[:, [11, 21]] = 0
    return gaussian_filter1d(ff, 1.5, axis=0, mode='nearest')

def simuluj(pohyb, brem_g=0.0, ruce=(10, 20), krok_zaznamu=5, links_nove=None, zaznam=None, prizpusobit=True, bod_bremene=None):
    """links_nove: hmotnosti a těžiště článků místo modelu (etapa 7, hmotnosti.json LINKS_nove). S prizpusobit=True se s nimi spočítá
    i dopředný moment ze statiky a přelez se přizpůsobí jako u nové revize (prizpusob.js – rovnováha, momenty); jinak zůstanou z R16.
    zaznam: cesta .npz – uloží časové řady sil cfrc_int/cfrc_ext, poloh článků a kotev kloubů pro výpočet průhybu řetězců.
    bod_bremene: {článek: bod v souřadnicích článku} – kde visí břemeno (výchozí osa chapadla; zvednutí rukama: čelisti ruka.CELIST)."""
    global MODEL
    import tempfile
    puvodni = (MODEL, T.MODEL); td = None
    if links_nove is not None and prizpusobit:
        td = tempfile.TemporaryDirectory(); M = json.loads(MODEL.read_text()); M['LINKS'] = [list(map(float, l)) for l in links_nove]
        p = Path(td.name) / 'model.json'; p.write_text(json.dumps(M)); MODEL = p; T.MODEL = p
    try:
        data, frames, casy, ff, step_h = nacti(pohyb)
    finally:
        MODEL, T.MODEL = puvodni
        if td: td.cleanup()
    links = [list(l) for l in (links_nove if links_nove is not None and not prizpusobit else data['links'])]
    if brem_g:   # břemeno rozdělené do obou rukou, těžiště u dlaně (konec článku předloktí)
        for j in ruce:
            m0, c = links[j][0], np.array(links[j][1:4]); mb = brem_g / 1000 / len(ruce)
            dl = np.array(bod_bremene[j], float) if bod_bremene else (np.array(data['P'][j + 1]) if j + 1 < 22 else c)   # osa chapadla ~ dlaň
            links[j] = [m0 + mb, *((m0 * c + mb * dl) / (m0 + mb))]
    geo, _ = P.nacti_geometrii(data['edits'], pouze_vrcholy=True)
    rec = dict(t=[], F=[], M=[], ax=[], tau=[]); st = {}; real = mujoco.mj_step; cnt = [0]
    zz = dict(t=[], int=[], ext=[], c=[], anchor=[], pos=[], mat=[]) if zaznam else None
    def step(m, d):
        real(m, d); cnt[0] += 1
        if 'ids' not in st:
            st['ids'] = [m.body(f'b{j}').id for j in range(22)]; st['jid'] = [m.joint(f'j{j}').id for j in range(22)]; st['b23'] = st['ids'] + [m.body('b22').id]
            if zz is not None:   # počátky těl v nulové poloze (souřadnice dílů modelu = nulová poloha, m)
                d0 = mujoco.MjData(m); mujoco.mj_forward(m, d0); st['o'] = d0.xpos[st['b23']].copy()
        if cnt[0] % krok_zaznamu: return
        mujoco.mj_rnePostConstraint(m, d); c = d.subtree_com[1].copy(); F = []; Mm = []; A = []
        if zz is not None:
            b = st['b23']; zz['t'].append(d.time); zz['int'].append(d.cfrc_int[b].astype(np.float32)); zz['ext'].append(d.cfrc_ext[b].astype(np.float32)); zz['c'].append(c)
            zz['anchor'].append(d.xanchor[st['jid']].copy()); zz['pos'].append(d.xpos[b].copy()); zz['mat'].append(d.xmat[b].astype(np.float32))
        for j in range(22):
            w = d.cfrc_int[st['ids'][j]]; p = d.xanchor[st['jid'][j]]; f = w[3:].copy()
            F.append(f); Mm.append(w[:3] + np.cross(c - p, f)); A.append(d.xaxis[st['jid'][j]].copy())
        rec['t'].append(d.time); rec['F'].append(F); rec['M'].append(Mm); rec['ax'].append(A); rec['tau'].append(d.actuator_force.copy())
    mujoco.mj_step = step
    try:
        res, _ = P.simuluj(frames, data['P'], data['E'], links, geo, ff, step_h=step_h, casy_s=casy, pohon=T.POHON, hz_zaznamu=50)
    finally:
        mujoco.mj_step = real
    if zz is not None:
        np.savez_compressed(zaznam, o=st['o'], **{k: np.array(v) for k, v in zz.items()})
    t = np.array(rec['t']); ok = t > 1.0
    if res.get('pad_s'): ok &= t < res['pad_s']   # po pádu serva jen zápasí s podlahou – do vytížení se nepočítá
    F = np.array(rec['F'])[ok]; M = np.array(rec['M'])[ok]; A = np.array(rec['ax'])[ok]; tau = np.array(rec['tau'])[ok]
    out = dict(pohyb=pohyb, brem_g=brem_g, uspech=bool(res['uspech']), pad_s=res.get('pad_s'), moment_max=res.get('moment_max'), moment_kloub=res.get('moment_kloub'),
               odchylka_max_mm=res.get('odchylka_max_mm'), odchylka_konec_mm=res.get('odchylka_konec_mm'), naklon_max_deg=res.get('naklon_max_deg'), na_mezi=res.get('na_mezi'), klouby={})
    lim = np.array(T.POHON['blokovani_nm']) / np.array([T.POMER_MOMENTU[n] for n in T.OSY])   # jmenovité momenty
    for j in range(22):
        f = np.linalg.norm(F[:, j], axis=1); mx = np.einsum('ij,ij->i', M[:, j], A[:, j]); mb = np.linalg.norm(M[:, j] - mx[:, None] * A[:, j], axis=1)
        out['klouby'][P.JN[j]] = dict(F=float(f.max()), Mb=float(mb.max()), Mx=float(np.abs(mx).max()), tau=float(np.abs(tau[:, j]).max()),
                                       tau95=float(np.percentile(np.abs(tau[:, j]), 95)), jmen=float(lim[j]))
    return out

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('pohyb'); a.add_argument('--brem_g', type=float, default=0); a.add_argument('--vystup')
    a.add_argument('--hmotnosti', help='hmotnosti.json – článek s novými rámy (LINKS_nove)'); a.add_argument('--zaznam', help='.npz s časovými řadami sil a poloh')
    x = a.parse_args(); LN = json.loads(Path(x.hmotnosti).read_text())['LINKS_nove'] if x.hmotnosti else None
    r = simuluj(x.pohyb, x.brem_g, links_nove=LN, zaznam=x.zaznam)
    print(json.dumps({k: v for k, v in r.items() if k != 'klouby'}, ensure_ascii=False))
    if x.vystup: Path(x.vystup).write_text(json.dumps(r, ensure_ascii=False, indent=1))
