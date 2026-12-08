"""Etapa 2 – ruka bez úchopových nástavců: čelisti, úchopová síla XL330 a zvednutí předmětu ze země přímo rukama.

python3 -I kontrola/pevnost/ruka.py [--vystup zdroj/pevnost/ukoly/ruka.json]

1. Čelisti: pohyblivý prst (článek 11, osa XL330 v [158, −3, 260] kolem −y) proti pevné čelisti rámu předloktí (článek 10).
   Šířka mezi čelistmi se měří na skutečných sítích (zahuštěné trojúhelníky) ve výškách 210 a 220 mm (souřadnice článku).
2. Úchopová síla: N = τ / rameno; rameno = svislá vzdálenost osy od středu dotyku (z 215 mm). Třením drží obě čelisti: W = 2 μ N.
3. Zvednutí ze země: dřep s chodidly na zemi a čelistmi u předmětu, těžiště nad chodidly, zbytek těla nad podlahou;
   statika jádra vybere nejméně namáhanou polohu, MuJoCo ji usadí s břemenem v čelistech (serva drží úhly) a změří momenty.
   Pak se ověří pomalé postavení s břemenem (8 mezipoloh).
"""
import sys, json, gzip, itertools, argparse
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rot
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost'))
import mujoco, prepocet as P, tempo_schodu as T
import vstavani as V

OSA = np.array([158.0, -3.0, 260.0]); SMER = np.array([0.0, -1.0, 0.0])
CELIST = {10: [160.0, -13.0, 215.0], 20: [-160.0, -13.0, 215.0]}   # střed sevření v souřadnicích předloktí
XL330 = dict(jmenovity=0.104, polovina_blokovaciho=0.26, blokovaci=0.52)   # N·m při 5 V (ROBOTIS XL330-M288-T)
NAVRH_G = 1500   # poloha dřepu se vybírá pro toto břemeno
MU = 0.5   # tření pružné plošky (TPU) o papír/plast – konzervativně

def site(v, f, krok=0.7):
    out = [v]
    for a, b, c in v[f]:
        n = int(max(np.linalg.norm(b - a), np.linalg.norm(c - a)) / krok) + 1
        if n > 1:
            u, w = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n)); m = (u + w) <= 1
            out.append(a + np.outer(u[m], b - a) + np.outer(w[m], c - a))
    return np.vstack(out)

def celisti():
    it = json.load(gzip.open(ROOT / 'kontrola/data/geometrie.json.gz', 'rt')); pev = []; poh = []
    for x in it:
        v = np.array(x['v']).reshape(-1, 3); f = np.array(x['f']).reshape(-1, 3)
        if v[:, 0].mean() < 0: continue
        if x['link'] == 11: poh.append(site(v, f))
        elif x['link'] == 10: pev.append(site(v, f))
    F = np.vstack(pev); M = np.vstack(poh)
    jf = F[(F[:, 2] < 245) & (F[:, 0] < 156) & (F[:, 1] < -5) & (F[:, 1] > -24)]
    delka = float(jf[:, 2].max() - jf[:, 2].min())
    rows = []
    for q in range(-25, 41, 5):
        R = Rot.from_rotvec(np.radians(q) * SMER).as_matrix(); Mq = (M - OSA) @ R.T + OSA; r = {}
        for zz in (210, 220):
            s = Mq[np.abs(Mq[:, 2] - zz) < 1.5]; g = jf[np.abs(jf[:, 2] - zz) < 1.5]
            r[zz] = round(float(s[:, 0].min() - g[:, 0].max()), 1) if len(s) and len(g) else None
        rows.append(dict(q=q, sirka_210=r[210], sirka_220=r[220]))
    zavreno = min((x['q'] for x in rows if x['sirka_210'] is not None and x['sirka_210'] > 0), default=None)
    return dict(sirky=rows, delka_pevne_celisti_mm=round(delka, 1), prvni_kladna_mezera_deg=zavreno,
                nejvetsi_sirka_mm=max(x['sirka_220'] or 0 for x in rows))

def sila():
    rameno = (OSA[2] - CELIST[10][2]) / 1000
    out = {}
    for k, t in XL330.items():
        N = t / rameno; out[k] = dict(tau_Nm=t, N_N=round(N, 2), drzi_jedna_ruka_kg=round(2 * MU * N / 9.81, 3), drzi_obe_kg=round(4 * MU * N / 9.81, 3))
    return dict(rameno_mm=rameno * 1000, mu=MU, urovne=out)

def teziste(data, q, rt, brem_g, links=None):
    Lk = np.array(links if links is not None else data['links']); w = P.fk(list(q), rt, np.array(data['P']), np.array(data['E']))
    m = 0; c = np.zeros(3)
    for i, (mi, *ci) in enumerate(Lk):
        R, t = w[i]; m += mi; c += mi * (R @ np.array(ci) + t)
    for l, p in CELIST.items():
        R, t = w[l]; mb = brem_g / 2000; m += mb; c += mb * (R @ np.array(p) + t)
    return c / m, w

def podpora(w):
    B = np.array([w[l][0] @ np.array(p) + w[l][1] for l, ps in V.SOLE.items() for p in ps])[:, :2]
    from scipy.spatial import ConvexHull
    h = ConvexHull(B); return B[h.vertices], h

def rezerva(c, hull_pts, hull):
    # vzdálenost průmětu těžiště od okraje podpory (kladná = uvnitř)
    eq = hull.equations; return float(-(eq[:, :2] @ c[:2] + eq[:, 2]).max())

def links_s_bremenem(data, brem_g):
    L = [list(l) for l in data['links']]
    for j, p in CELIST.items():
        m0, c = L[j][0], np.array(L[j][1:4]); mb = brem_g / 2000
        L[j] = [m0 + mb, *((m0 * c + mb * np.array(p)) / (m0 + mb))]
    return L

def usad(data, geo, q, rt, ff, links, kroky=2500):
    m = mujoco.MjModel.from_xml_string(P.mj_xml(data['P'], data['E'], links, G=geo, step_h=0.01)); d = mujoco.MjData(m)
    R0, t0 = P.rt2T(rt); quat = np.zeros(4); mujoco.mju_mat2Quat(quat, np.ascontiguousarray(R0).reshape(-1))
    kp = np.array([m.actuator_gainprm[j, 0] for j in range(22)])
    d.qpos[:3] = (t0 + np.array([0, 0, 2.0])) * V.MM; d.qpos[3:7] = quat; d.qpos[7:29] = np.radians(q); d.ctrl[:] = np.radians(q) + np.array(ff) / kp
    mujoco.mj_forward(m, d)
    for _ in range(kroky): mujoco.mj_step(m, d)
    R = np.zeros(9); mujoco.mju_quat2Mat(R, d.qpos[3:7])
    naklon = float(np.degrees(np.arccos(np.clip((np.trace(R.reshape(3, 3) @ R0.T) - 1) / 2, -1, 1))))
    posun = float(np.linalg.norm(d.qpos[:2] - t0[:2] * V.MM) * 1000)
    tau = np.abs(d.actuator_force[:22]).copy()
    return tau, naklon, posun

def vyuziti(tau):
    v = [(tau[j] / P.LIM[j], P.JN[j]) for j in range(22) if j not in (11, 21)]; return max(v)

def statika_b(q, rt, fl, brem_g, data):
    import subprocess, tempfile
    M = json.loads((ROOT / 'kontrola/data/model.json').read_text()); L = links_s_bremenem(dict(links=M['LINKS']), brem_g); M['LINKS'] = L
    with tempfile.TemporaryDirectory() as td:
        mp, a, b = Path(td) / 'm.json', Path(td) / 'v.json', Path(td) / 'o.json'; mp.write_text(json.dumps(M))
        a.write_text(json.dumps(dict(frames=[dict(q=list(map(float, q)), rt=rt, fl=fl)])))
        subprocess.run(['node', str(ROOT / 'kontrola/pevnost/statika_pohybu.js'), str(mp), str(a), str(b)], check=True, capture_output=True)
        return json.loads(b.read_text())['frames'][0]

def q_zved(sh, el, roll, hip, knee, ank, pas=0):
    q = V.q_z(sh=sh, el=el, roll=roll, hip=hip, knee=knee, ank=ank); return q

def hledej_drep(data, geo, vyska, brem_g=0):
    kont = [(l, p) for l, ps in V.SOLE.items() for p in ps]; kcl = {7, 17}; nej = None
    mriz = dict(sh=[-30, -45, -60, -75], el=[0, -20, -40], roll=[0, 5], hip=[-80, -95, -110, -119], knee=[90, 105, 120, 127], ank=[-30, -40, -50, -60])
    keys = list(mriz); n = 0
    for vals in itertools.product(*[mriz[k] for k in keys]):
        q = q_zved(**dict(zip(keys, vals)))
        rt, rozptyl, mz = V.koren(data, q, kont, geo, kcl)
        if rozptyl > 1 or mz < 3: continue
        c, w = teziste(data, q, rt, brem_g); hp, h = podpora(w); rz = rezerva(c, hp, h)
        if rz < 12: continue
        cz = [w[l][0] @ np.array(p) + w[l][1] for l, p in CELIST.items()]
        if max(abs(z[2] - vyska) for z in cz) > 12: continue
        if cz[0][1] > -20: continue   # čelisti před špičkami chodidel (předmět leží před robotem)
        n += 1
        fl = [v for l, p in kont for v in [l, *p]]; s = statika_b(q, rt, fl, brem_g, data)
        if s['s50'] is None: continue
        if nej is None or s['s50'] < nej['s50']:
            nej = dict(s50=s['s50'], par=dict(zip(keys, vals)), q=q, rt=rt, ff=s['ff'], rezerva_mm=rz, celisti=[list(map(float, z)) for z in cz], min_z=mz)
    return nej, n

def stoj_s_bremenem(data, geo, drep, brem_g):
    # cílová poloha: stoj s předmětem u hrudi; vybere se úhel ramene a lokte s nejmenším vytížením serv
    kont = [(l, p) for l, ps in V.SOLE.items() for p in ps]; fl = [v for l, p in kont for v in [l, *p]]; nej = None
    for sh, el in itertools.product([10, 0, -10, -20], [-80, -100, -120, -135]):
        q = q_zved(sh=sh, el=el, roll=drep['par']['roll'], hip=0, knee=0, ank=0)
        rt, rozptyl, mz = V.koren(data, q, kont, geo, {7, 17})
        if mz < 3: continue
        s = statika_b(q, rt, fl, brem_g, data)
        if s['s50'] is not None and (nej is None or s['s50'] < nej[0]): nej = (s['s50'], q, dict(sh=sh, el=el))
    return nej[1], nej[2]

def postaveni(data, geo, drep, brem_g, kroky=8):
    kont = [(l, p) for l, ps in V.SOLE.items() for p in ps]; q0 = drep['q']; q1, drep['nos'] = stoj_s_bremenem(data, geo, drep, brem_g); out = []
    L = links_s_bremenem(data, brem_g)
    for k in range(kroky + 1):
        a = k / kroky; q = (1 - a) * q0 + a * q1
        rt, rozptyl, mz = V.koren(data, q, kont, geo, {7, 17})
        c, w = teziste(data, q, rt, brem_g); hp, h = podpora(w); rz = rezerva(c, hp, h)
        fl = [v for l, p in kont for v in [l, *p]]; s = statika_b(q, rt, fl, brem_g, data)
        tau, nak, pos = usad(data, geo, q, rt, s['ff'] or [0] * 22, L, kroky=1500)
        v, j = vyuziti(tau); out.append(dict(a=a, rezerva_mm=rz, vyuziti=float(v), kloub=j, naklon=nak, posun_mm=pos))
    return out

def main():
    a = argparse.ArgumentParser(); a.add_argument('--vystup'); x = a.parse_args()
    data = T.nacti_prizpusobeni((210,))[210]; geo, _ = P.nacti_geometrii(data['edits'], pouze_vrcholy=True)
    vysl = dict(celisti=celisti(), sila=sila())
    print('čelisti', vysl['celisti']['nejvetsi_sirka_mm'], 'mm; síla', vysl['sila']['urovne']['jmenovity'])
    vysl['zved'] = []
    for vyska in (40, 80):
        drep, n = hledej_drep(data, geo, vyska, NAVRH_G)
        if drep is None: vysl['zved'].append(dict(vyska_mm=vyska, mozne=False, kandidatu=n)); print(vyska, 'bez polohy'); continue
        rows = []
        for g in (0, 500, 1000, 1250, 1500, 1750, 2000, 2500, 3000):
            L = links_s_bremenem(data, g); tau, nak, pos = usad(data, geo, drep['q'], drep['rt'], drep['ff'] or [0] * 22, L)
            c, w = teziste(data, drep['q'], drep['rt'], g); hp, h = podpora(w); rz = rezerva(c, hp, h)
            v, j = vyuziti(tau); rows.append(dict(brem_g=g, vyuziti=float(v), kloub=j, naklon=nak, posun_mm=pos, rezerva_mm=rz))
            print(vyska, g, round(v, 2), j, 'náklon', round(nak, 1), 'rezerva', round(rz))
        mez = max((r['brem_g'] for r in rows if r['vyuziti'] <= 1.0 and r['naklon'] < 5 and r['rezerva_mm'] > 0), default=0)
        mez_st = 0; st = None
        for g in (2000, 1500, 1000, 500, 0):
            if g > mez: continue
            st = postaveni(data, geo, drep, g)
            if max(x['vyuziti'] for x in st) <= 1.0 and max(x['naklon'] for x in st) < 5 and min(x['rezerva_mm'] for x in st) > 0: mez_st = g; break
        kl, _, _ = V.usad(dict(data, links=links_s_bremenem(data, mez)), geo, drep['q'], drep['rt'], drep['ff'] or [0] * 22)
        vysl['zved'].append(dict(vyska_mm=vyska, mozne=True, klouby=kl, kandidatu=n, parametry=drep['par'], s50=drep['s50'], rezerva_mm=drep['rezerva_mm'],
                                 celisti=drep['celisti'], brema=rows, mez_serv_g=mez, postaveni_brem_g=mez_st, postaveni=st, nosna_poloha=drep.get('nos'),
                                 q=list(map(float, drep['q'])), rt=drep['rt']))
        print(vyska, 'mez serv', mez, 'g; postavení', [round(s['vyuziti'], 2) for s in st])
    if x.vystup: Path(x.vystup).write_text(json.dumps(vysl, ensure_ascii=False, indent=1))
if __name__ == '__main__': main()
