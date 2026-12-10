"""Pád ze stoje (MuJoCo): robot stojí, serva drží polohu, dostane šťouchnutí do jednoho ze 4 směrů a spadne na podlahu.

python3 -I kontrola/pevnost/pad.py [--vystup soubor.json]
Srážková geometrie: chodidla, rukávy a dlaně jako v kontrole + obálky (kvádry) všech článků, aby dopadlo i tělo.
Tuhost dopadu: solref 4 ms (tvrdá podlaha, tvrdý plast) – špičky sil jsou proto horní odhad; s pružnými chrániči budou nižší.
"""
import sys, json, re, argparse
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import mujoco, prepocet as P, tempo_schodu as T
MM = 1e-3

def model(data, solref_obal=None):
    geo, _ = P.nacti_geometrii(data['edits'], pouze_vrcholy=True)
    xml = P.mj_xml(data['P'], data['E'], data['links'], G=geo, step_h=0.01)
    box = {}
    for (l, k), g in geo.items():
        lo, hi = g['V'].min(0), g['V'].max(0); a, b = box.get(l, (lo, hi)); box[l] = (np.minimum(a, lo), np.maximum(b, hi))
    def obal(l):   # kvádr obálky článku v souřadnicích těla b{l} (tělo má počátek v E[l], geometrie je v souřadnicích modelu)
        lo, hi = box[l]; c = (lo + hi) / 2 - (np.array(data['E'][l]) if l < 22 else 0); s = np.maximum((hi - lo) / 2, 2.0)
        sr = f' solref="{solref_obal} 1"' if solref_obal else ''
        return f'<geom name="obal{l}" type="box" pos="{c[0]*MM:.5f} {c[1]*MM:.5f} {c[2]*MM:.5f}" size="{s[0]*MM:.5f} {s[1]*MM:.5f} {s[2]*MM:.5f}" class="pad" mass="0"{sr}/>'
    for l in range(23):
        if l in box and l not in (7, 17):
            tag = f'<body name="b{l}" pos=' if l < 22 else '<body name="b22" pos="0 0 0"><freejoint name="root"/>'
            i = xml.find(tag); j = xml.find('/>', xml.find('<inertial', i)) + 2
            xml = xml[:j] + obal(l) + xml[j:]
    return xml

def pad(smer, data, q0, rt0, trvani=2.5, solref_obal=None):
    m = mujoco.MjModel.from_xml_string(model(data, solref_obal)); d = mujoco.MjData(m)
    R0, t0 = P.rt2T(rt0); quat = np.zeros(4); mujoco.mju_mat2Quat(quat, np.ascontiguousarray(R0).reshape(-1))
    d.qpos[:3] = (t0 + np.array([0, 0, 1.0])) * MM; d.qpos[3:7] = quat; d.qpos[7:29] = np.radians(q0); d.ctrl[:] = np.radians(q0)
    mujoco.mj_forward(m, d)
    for _ in range(800): mujoco.mj_step(m, d)          # usazení
    w = {'dopredu': (1, 0), 'dozadu': (-1, 0), 'vlevo': (0, 1), 'vpravo': (0, -1)}[smer]
    # robot hledí do −y (přelez jde ke schodu v −y); pád dopředu = otočení kolem x
    d.qvel[3:6] = np.array([-w[0] * 2.5, w[1] * 2.5, 0.0])
    ids = [m.body(f'b{j}').id for j in range(22)]; jid = [m.joint(f'j{j}').id for j in range(22)]
    pk = dict(F=np.zeros(22), M=np.zeros(22), tau=np.zeros(22)); kontakt = 0.0; kde = None
    for k in range(int(trvani / m.opt.timestep)):
        mujoco.mj_step(m, d)
        if k % 2: continue
        mujoco.mj_rnePostConstraint(m, d); c = d.subtree_com[1]
        for j in range(22):
            wr = d.cfrc_int[ids[j]]; f = wr[3:]; p = d.xanchor[jid[j]]; mm = wr[:3] + np.cross(c - p, f)
            pk['F'][j] = max(pk['F'][j], np.linalg.norm(f)); pk['M'][j] = max(pk['M'][j], np.linalg.norm(mm)); pk['tau'][j] = max(pk['tau'][j], abs(d.actuator_force[j]))
        for i in range(d.ncon):
            f6 = np.zeros(6); mujoco.mj_contactForce(m, d, i, f6)
            if f6[0] > kontakt: kontakt = f6[0]; g = d.contact[i]; kde = m.geom(g.geom1 if g.geom1 != 0 else g.geom2).name
    vys = d.qpos[2] / MM
    return dict(smer=smer, solref_obal=solref_obal, sila_kontaktu_N=float(kontakt), dopad_na=kde, vyska_trupu_konec_mm=float(vys),
                klouby={P.JN[j]: dict(F=float(pk['F'][j]), M=float(pk['M'][j]), tau=float(pk['tau'][j])) for j in range(22)})

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--vystup'); x = a.parse_args()
    data = T.nacti_prizpusobeni((210,))[210]
    import gzip
    with gzip.open(ROOT / 'zdroj/pevnost/pohyby/chuze.json.gz', 'rt') as f: ch = json.load(f)
    # tvrdý dopad (4 ms) a dopad přes pružné chrániče (~15 mm TPU, časová konstanta 25 ms)
    out = [pad(s, data, ch['q'][0], ch['rt'][0], solref_obal=sr) for sr in (None, 0.025) for s in ('dopredu', 'dozadu', 'vlevo', 'vpravo')]
    for o in out: print(o['solref_obal'], o['smer'], round(o['sila_kontaktu_N']), o['dopad_na'], round(o['vyska_trupu_konec_mm']), max(o['klouby'].items(), key=lambda kv: kv[1]['M'])[0])
    if x.vystup: Path(x.vystup).write_text(json.dumps(out, ensure_ascii=False, indent=1))
