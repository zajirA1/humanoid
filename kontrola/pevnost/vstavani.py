"""Vstání po pádu (z lehu na břiše): klíčové polohy, kvazistatické zatížení a serva.

python3 -I kontrola/pevnost/vstavani.py [--vystup soubor.json]
Pohyb: leh na břiše → ruce pod rameny → klik (dlaně a holeně na zemi) → kolena pod boky (dlaně a holeně) → dřep s rukama
na zemi (dlaně a chodidla) → postavení (konec pohybu zvedání ze země). Každá poloha se vybere ze zkoušených úhlů tak, aby
dotykové body ležely na podlaze, nic jiného do podlahy nezasahovalo, statika jádra simulátoru měla řešení a serva byla co nejméně
vytížená a nesousední díly robota od sebe zůstaly aspoň 10 mm (stejná metoda jako automatická kontrola mezer); pak se poloha usadí v MuJoCo (serva drží úhly) a změří se vnitřní síly v kloubech. Pomalé přechody, bez setrvačnosti.
"""
import sys, json, itertools, argparse, subprocess, tempfile
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation as Rot
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import mujoco, prepocet as P, tempo_schodu as T
MM = 1e-3
PALM = {10: [146, -12, 205], 20: [-146, -12, 205]}            # střed dlaně (koule r 12 mm) v souřadnicích článku
SHIN = {5: [54, -32, 103], 15: [-54, -32, 103]}               # přední hrana rukávu holeně u kolena (kapsle r 8 mm)
SOLE = {7: [[18.5, 38, 0], [95.5, 38, 0], [18.5, -58, 0], [95.5, -58, 0]], 17: [[-18.5, 38, 0], [-95.5, 38, 0], [-18.5, -58, 0], [-95.5, -58, 0]]}

def q_z(sh=0, el=0, roll=0, hip=0, knee=0, ank=0):
    q = np.zeros(22)
    for j, v in ((8, sh), (10, el), (9, roll), (4, hip), (5, knee), (6, ank)): q[j], q[j + 10] = v, -v
    return q   # v jádru fk má pravá strana opačné znaménko: zrcadlený pohyb = −úhel (ověřeno polohou článků)

def koren(data, q, kontakty, geo=None, kcl=()):
    """Natočí robota tak, aby rovina proložená dotykovými body ležela na podlaze a tělo bylo nad ní (z obou stran roviny vybere lepší)."""
    Pm, Em = np.array(data['P']), np.array(data['E'])
    w = P.fk(list(q), list(np.eye(3).reshape(-1)) + [0, 0, 0], Pm, Em)
    B = np.array([w[l][0] @ np.array(p) + w[l][1] for l, p in kontakty]); c = B.mean(0)
    n = np.linalg.svd(B - c)[2][-1]; nej = None
    for sg in (1, -1):
        R = Rot.align_vectors([[0, 0, 1]], [sg * n])[0].as_matrix()
        z = (B - c) @ R.T; rt = list(R.T.reshape(-1)) + [0, 0, float(-(c @ R.T)[2] - z[:, 2].mean())]
        rozptyl = float(np.ptp(z[:, 2]))
        mz = min_z(data, geo, q, rt, kcl) if geo is not None else 0
        if nej is None or mz > nej[2]: nej = (rt, rozptyl, mz)
    return nej
def min_z(data, geo, q, rt, kontaktni_clanky):
    w = P.fk(list(q), rt, np.array(data['P']), np.array(data['E'])); m = 1e9
    for (l, k), g in geo.items():
        if l in kontaktni_clanky: continue
        R, t = w[l]; m = min(m, float((g['V'] @ R.T + t)[:, 2].min()))
    return m

def statika(q, rt, fl):
    with tempfile.TemporaryDirectory() as td:
        a, b = Path(td) / 'v.json', Path(td) / 'o.json'; a.write_text(json.dumps(dict(frames=[dict(q=list(map(float, q)), rt=rt, fl=fl)])))
        subprocess.run(['node', str(ROOT / 'kontrola/pevnost/statika_pohybu.js'), str(r16.DATA / 'model.json'), str(a), str(b)], check=True, capture_output=True)
        return json.loads(b.read_text())['frames'][0]

def usad(data, geo, q, rt, ff):
    m = mujoco.MjModel.from_xml_string(P.mj_xml(data['P'], data['E'], data['links'], G=geo, step_h=0.01)); d = mujoco.MjData(m)
    R0, t0 = P.rt2T(rt); quat = np.zeros(4); mujoco.mju_mat2Quat(quat, np.ascontiguousarray(R0).reshape(-1))
    kp = np.array([m.actuator_gainprm[j, 0] for j in range(22)])
    d.qpos[:3] = (t0 + np.array([0, 0, 2.0])) * MM; d.qpos[3:7] = quat; d.qpos[7:29] = np.radians(q); d.ctrl[:] = np.radians(q) + np.array(ff) / kp
    mujoco.mj_forward(m, d); ids = [m.body(f'b{j}').id for j in range(22)]; jid = [m.joint(f'j{j}').id for j in range(22)]
    for _ in range(2500): mujoco.mj_step(m, d)
    mujoco.mj_rnePostConstraint(m, d); c = d.subtree_com[1]; out = {}
    R = np.zeros(9); mujoco.mju_quat2Mat(R, d.qpos[3:7]); naklon = np.degrees(np.arccos(np.clip((np.trace(R.reshape(3, 3) @ R0.T) - 1) / 2, -1, 1)))
    for j in range(22):
        wr = d.cfrc_int[ids[j]]; f = wr[3:]; p = d.xanchor[jid[j]]; mm = wr[:3] + np.cross(c - p, f); ax = d.xaxis[jid[j]]
        mx = float(mm @ ax); out[P.JN[j]] = dict(F=float(np.linalg.norm(f)), Mb=float(np.linalg.norm(mm - mx * ax)), Mx=abs(mx), tau=float(abs(d.actuator_force[j])))
    return out, float(naklon), float(np.abs(d.qpos[7:29] - np.radians(q)).max() * 180 / np.pi)

FAZE = [   # název, dotyky, mřížka parametrů (volitelně nejvyšší přípustná výška těla nad zemí – hrudník těsně nad podlahou)
    ('odlepení hrudníku', 'dlaně a holeně', dict(sh=[-20, -30, -40, -50, -60], el=[-60, -75, -90, -105], hip=[0, -10, -20], knee=[30, 60, 90], ank=[20, 40]), 40),
    ('klik', 'dlaně a holeně', dict(sh=[-70, -80, -90, -100], el=[0, -20], hip=[-20, -40, -60], knee=[60, 90, 110], ank=[20, 40])),
    ('kolena pod boky', 'dlaně a holeně', dict(sh=[-50, -60, -70, -80], el=[0, -20], hip=[-90, -105, -119], knee=[110, 120, 127], ank=[20, 40])),
    ('dřep s rukama na zemi', 'dlaně a chodidla', dict(sh=[-40, -60, -80, -100], el=[0, -30], hip=[-100, -110, -119], knee=[110, 120, 127], ank=[-40, -50, -60])),
]

def main():
    a = argparse.ArgumentParser(); a.add_argument('--vystup'); x = a.parse_args()
    data = T.nacti_prizpusobeni((210,))[210]; geo, _ = P.nacti_geometrii(data['edits'], pouze_vrcholy=True)
    import paze as PZ, mezery_nove as MN   # vlastní kolize: nesousední díly aspoň 10 mm od sebe
    _, items = PZ.nacti(); GG = MN.skupiny(items); pary = MN.pary(GG, False)
    def mezera(q):
        b = MN.minima(GG, pary, MN.svety_poloh(data, [q]), cut=12.0); return min((d for d, _ in b.values()), default=12.0)
    vysl = []
    for nazev, dot, mrizka, *mez in FAZE:
        kont = [(l, p) for l, p in PALM.items()] + ([(l, p) for l, p in SHIN.items()] if 'holeně' in dot else [(l, p) for l, ps in SOLE.items() for p in ps])
        kcl = {10, 20, 11, 21} | ({5, 15} if 'holeně' in dot else {7, 17})
        nej = None
        keys = list(mrizka)
        for vals in itertools.product(*[mrizka[k] for k in keys]):
            q = q_z(**dict(zip(keys, vals)))
            rt, rozptyl, mz = koren(data, q, kont, geo, kcl)
            if rozptyl > 3 or mz < 3 or (mez and mz > mez[0]): continue
            if mezera(q) < 10.0: continue
            fl = [v for l, p in kont for v in [l, *p]]
            s = statika(q, rt, fl)
            if s['s50'] is None: continue
            if nej is None or s['s50'] < nej[0]: nej = (s['s50'], dict(zip(keys, vals)), q, rt, s, mz)
        if nej is None: vysl.append(dict(faze=nazev, dotyky=dot, mozna=False)); print(nazev, 'žádná přípustná poloha'); continue
        s50, par, q, rt, s, mz = nej
        kl, naklon, odch = usad(data, geo, q, rt, s['ff'] or [0] * 22)
        jm = int(np.argmax([abs(t) / l if j not in (11, 21) else 0 for j, (t, l) in enumerate(zip(s['tau'], P.LIM))]))
        w = P.fk(list(q), rt, np.array(data['P']), np.array(data['E']))
        vysl.append(dict(faze=nazev, dotyky=dot, mozna=True, mezera_dilu_mm=float(mezera(q)), hlava_z=float((w[1][0] @ np.array(data['P'][1]) + w[1][1])[2]), panev_z=float((w[22][0] @ np.array(data['P'][2]) + w[22][1])[2]),
                         vyuziti_mujoco=max(kl[P.JN[j]]['tau'] / P.LIM[j] for j in range(22) if j not in (11, 21)),
                         kloub_mujoco=max((kl[P.JN[j]]['tau'] / P.LIM[j], P.JN[j]) for j in range(22) if j not in (11, 21))[1], parametry=par, vyuziti_statika=s50, kloub=P.JN[jm], min_vyska_mm=mz,
                         naklon_po_usazeni_deg=naklon, odchylka_kloubu_deg=odch, tau_statika=s['tau'], klouby=kl, q=list(map(float, q)), rt=rt))
        print(nazev, par, 'využití', round(s50, 2), P.JN[jm], 'naklon', round(naklon, 1), 'odch', round(odch, 1))
    if x.vystup: Path(x.vystup).write_text(json.dumps(vysl, ensure_ascii=False, indent=1))
if __name__ == '__main__': main()
