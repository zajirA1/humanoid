"""Simulace s poddajnými rámy nohou a předkorekce průhybu (etapa 7, rozhodnutí majitele 10. 12. 2026: „mez řetězce u nohou zvednout
(např. na 10 mm), průhyb předkorigovat v pohybu podle zatížení a ověřit v simulaci s poddajnými klouby“).

python3 -I kontrola/pevnost/poddajne.py [úkoly…]      (výchozí chůze a otočení) → zdroj/pevnost/ukoly/poddajne.json

Model: každý rám nohy (otočná kyčel, vidlice kyčle, stehno, bérec, kotník, chodidlo) dostane mezi úchyt vlastního serva a úchyt
dalšího článku pružný kloub se šesti stupni volnosti (3 posuvné, 3 rotační) v těžišti skupiny úchytu. Tuhosti jsou z poddajnosti
MKP (zdroj/pevnost/ukoly/poddajnost.json): matice D se převede na poddajnost kolem těžiště skupiny a rozloží se do hlavních
směrů posunu a natočení; vazba posunu s natočením se zanedbá (podíl se vypisuje). U chodidla nese pružný kloub podrážku
(dotyk s podlahou). Návlek holeně (opora jen při přelezu) zůstává tuhý.

Předkorekce: z tuhé simulace úkolu (stejné síly jako v retezec.py) se v každém okamžiku spočítá posun a natočení chodidla vůči
úchytu nohy na trupu, které způsobí průhyb rámů; úhly kloubů nohy se v povelu upraví o −J⁺·průhyb (J = Jacobiho matice
chodidla vůči pánvi v plánované poloze), takže prohnutá noha postaví chodidlo tam, kam ho plán dává. Ověření: tuhý model,
poddajný model bez korekce a poddajný model s korekcí – odchylka trupu, chodidel a úspěch úkolu.
"""
import sys, json, math
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prepocet as P
UK = ROOT / 'zdroj/pevnost/ukoly'
NOHY = {'L': (2, 3, 4, 5, 6, 7), 'P': (12, 13, 14, 15, 16, 17)}
ZETA = 0.2   # útlum pružných kloubů (poměr ke kritickému) – kvůli numerické stabilitě, PETG sám tlumí méně

def poddajnost_kolem_teziste(Pd, L):
    """6×6 poddajnost C kolem těžiště skupiny úchytu v SI (posun m a natočení rad na sílu N a moment N·m v těžišti), souřadnice
    článku. V SI je D souměrná (Maxwellova vzájemnost: posun od momentu = natočení od síly), proto se převádí před souměrněním."""
    import retezec as RZ
    D, cg, radky = RZ.poddajnost_clanku(Pd, L)
    st = np.array(radky[0][2], float); D6 = np.array(D, float)[:6].copy()   # hlavní zatížení: úchyt dalšího serva (u chodidla podlaha)
    D6[:, :3] *= 1e-3                                                 # posun mm → m
    r = (np.asarray(cg, float) - st) / 1000.0                         # m
    S = np.array([[0, -r[2], r[1]], [r[2], 0, -r[0]], [-r[1], r[0], 0]])
    Tw = np.eye(6); Tw[3:, :3] = S                                    # w_st = Tw · w_cg (M_st = M_cg + (cg − st) × f)
    C = D6.T @ Tw
    return 0.5 * (C + C.T), np.asarray(cg, float)

# Do MuJoCo jdou jen rámy a směry, které k průhybu chodidla přispívají: otočná kyčel, vidlice, stehno a bérec (v chůzi a otočení
# dohromady přes 90 % průhybu, kotník a chodidlo do 0,4 mm) a jen poddajné směry (posun < 500 N/mm, natočení < 30 N·m/°). Velmi tuhé
# směry na malých hmotách by s krokem 1 ms (a i 0,5 ms) numericky kmitaly a k průhybu přidávají setiny milimetru.
RAMY_SIM = (2, 3, 4, 5, 12, 13, 14, 15); KT_MAX = 5e5; KR_MAX = 30.0 * 180 / math.pi

def pruziny(Pd, jen_sim=False):
    """Pro každý rám nohy: těžiště skupiny, hlavní osy a tuhosti posuvných (N/m) a rotačních (N·m/rad) pružných kloubů.
    jen_sim=True: jen rámy RAMY_SIM a poddajné směry (pro model MuJoCo)."""
    out = {}
    for strana, retez in NOHY.items():
        for L in retez:
            if jen_sim and L not in RAMY_SIM: continue
            C, cg = poddajnost_kolem_teziste(Pd, L)
            Ct, Cr, Ctr = C[:3, :3], C[3:, 3:], C[:3, 3:]
            wt, Vt = np.linalg.eigh(Ct); wr, Vr = np.linalg.eigh(Cr)
            # podíl vazby: posun těžiště od jednotkového momentu přes vazbu vůči posunu od natočení na rameni 0,1 m
            vazba = float(np.linalg.norm(Ctr, 2) / max(1e-15, 0.1 * np.linalg.norm(Cr, 2)))
            kt = 1.0 / np.maximum(wt, 1e-12); kr = 1.0 / np.maximum(wr, 1e-12); ot = Vt.T; orr = Vr.T
            if jen_sim:
                mt = kt < KT_MAX; mr = kr < KR_MAX; ot, kt, orr, kr = ot[mt], kt[mt], orr[mr], kr[mr]
            out[L] = dict(cg=cg, osy_t=ot, k_t=kt, osy_r=orr, k_r=kr, vazba=vazba, C=C, kladna=bool(np.all(np.linalg.eigvalsh(C) > 0)))
    return out

def mj_xml_poddajne(Pm, E, links, mu=0.5, step_h=P.STEP, mass_scale=1.0, lim_scale=1.0, kp_scale=1.0, G=None, pruz=None):
    """Jako prepocet.mj_xml, navíc pružné klouby rámů nohou (pruz z pruziny())."""
    MM = 1e-3; children = {i: [] for i in range(23)}
    for j in range(22): children[P.PAR[j]].append(j)
    box = {}
    for (l, k), g in G.items():
        lo, hi = g['V'].min(0), g['V'].max(0); a, b = box.get(l, (lo, hi)); box[l] = (np.minimum(a, lo), np.maximum(b, hi))
    def inertial(l, podil=1.0):
        m = links[l][0] * mass_scale * podil; c = np.array(links[l][1:]) * MM; lo, hi = box[l]; d = (hi - lo) * MM * 0.75
        I = np.maximum(m / 12 * np.array([d[1] ** 2 + d[2] ** 2, d[0] ** 2 + d[2] ** 2, d[0] ** 2 + d[1] ** 2]), 1e-7)
        return f'<inertial pos="{c[0]:.6f} {c[1]:.6f} {c[2]:.6f}" mass="{m:.6f}" diaginertia="{I[0]:.3e} {I[1]:.3e} {I[2]:.3e}"/>'
    def podrazka(l):
        s = 1 if l == 7 else -1
        return f'<geom name="sole{l}" type="box" pos="{s*57*MM:.4f} {-10*MM:.4f} {4*MM:.4f}" size="{38.5*MM:.4f} {60*MM:.4f} {4*MM:.4f}" class="foot"/>'
    def geoms(l):
        if l in (7, 17): return '' if (pruz and l in pruz) else podrazka(l)
        if l in (5, 15): s = 1 if l == 5 else -1; return f'<geom name="sleeve{l}" type="capsule" fromto="{s*54*MM:.4f} {-24*MM:.4f} {85*MM:.4f} {s*54*MM:.4f} {-24*MM:.4f} {122*MM:.4f}" size="{8*MM:.4f}" class="pad"/>'
        if l in (10, 20): s = 1 if l == 10 else -1; return f'<geom name="palm{l}" type="sphere" pos="{s*146*MM:.4f} {-12*MM:.4f} {205*MM:.4f}" size="{12*MM:.4f}" class="pad"/>'
        return ''
    hm = {}   # hmota a moment setrvačnosti za pružinou (pro útlum): celý podstrom
    def podstrom(j): return links[j][0] * mass_scale + sum(podstrom(c) for c in children[j])
    def pruzne_klouby(L, poloha, m_za):
        """6 pružných kloubů rámu L v bodě poloha (m, souřadnice těla, ve kterém jsou)."""
        p = pruz[L]; s = ''
        for n, (osa, k) in enumerate(zip(p['osy_t'], p['k_t'])):
            c = 2 * ZETA * math.sqrt(k * m_za)
            s += f'<joint name="pt{L}_{n}" type="slide" pos="{poloha[0]:.5f} {poloha[1]:.5f} {poloha[2]:.5f}" axis="{osa[0]:.6f} {osa[1]:.6f} {osa[2]:.6f}" stiffness="{k:.4g}" damping="{c:.4g}" armature="0.002"/>'
        I_za = max(1e-5, m_za * 0.08 ** 2)
        for n, (osa, k) in enumerate(zip(p['osy_r'], p['k_r'])):
            c = 2 * ZETA * math.sqrt(k * I_za)
            s += f'<joint name="pr{L}_{n}" type="hinge" pos="{poloha[0]:.5f} {poloha[1]:.5f} {poloha[2]:.5f}" axis="{osa[0]:.6f} {osa[1]:.6f} {osa[2]:.6f}" stiffness="{k:.4g}" damping="{c:.4g}" armature="0.0005"/>'
        return s
    mala = '<inertial pos="0 0 0" mass="0.0005" diaginertia="2e-8 2e-8 2e-8"/>'   # mezitělo pružného kloubu (MuJoCo: nejvýš 6 stupňů volnosti na tělo)
    def body(j):
        e = np.array(E[j]) * MM; a = (np.array(Pm[j]) - np.array(E[j])) * MM; L = P.PAR[j]
        obal = ''
        if pruz and L in pruz:   # rám rodiče je poddajný: pružné klouby v těžišti jeho skupiny úchytu (mezitělo), za ním servo článku j
            poloha = (pruz[L]['cg'] - np.array(E[j])) * MM
            obal = f'<body name="pruz{j}" pos="{e[0]:.5f} {e[1]:.5f} {e[2]:.5f}">{mala}{pruzne_klouby(L, poloha, podstrom(j))}'; e = np.zeros(3)
        s = (f'{obal}<body name="b{j}" pos="{e[0]:.5f} {e[1]:.5f} {e[2]:.5f}">{inertial(j, 0.85 if pruz and j in (7, 17) and j in pruz else 1.0)}'
             f'<joint name="j{j}" type="hinge" pos="{a[0]:.5f} {a[1]:.5f} {a[2]:.5f}" axis="{P.AX[j][0]:g} {P.AX[j][1]:g} {P.AX[j][2]:g}" damping="0.03" armature="0.004" frictionloss="0.01"/>{geoms(j)}')
        if pruz and j in (7, 17) and j in pruz:   # podrážka na pružném kloubu chodidla (15 % hmoty chodidla)
            poloha = pruz[j]['cg'] * MM
            s += f'<body name="podrazka{j}" pos="0 0 0">{inertial(j, 0.15)}{pruzne_klouby(j, poloha, links[j][0] * mass_scale * 0.15)}{podrazka(j)}</body>'
        for c in children[j]: s += body(c)
        return s + '</body>' + ('</body>' if obal else '')
    kp = {j: (45.0 if P.LIM[j] > 1.2 else 28.0 if P.LIM[j] > 0.5 else 3.0) * kp_scale for j in range(22)}
    act = ''.join(f'<position name="a{j}" joint="j{j}" kp="{kp[j]}" kv="{0.02*kp[j]+0.05:.3f}" forcerange="{-P.LIM[j]*lim_scale:.4f} {P.LIM[j]*lim_scale:.4f}"/>' for j in range(22))
    return f'''<mujoco model="emil"><compiler angle="degree" inertiafromgeom="false"/>
<option timestep="{'0.0005' if pruz else '0.001'}" integrator="implicitfast" cone="elliptic" impratio="10" noslip_iterations="4"/>
<default><geom condim="4" friction="{mu} 0.005 0.0001" solref="0.004 1" solimp="0.95 0.99 0.0005" contype="1" conaffinity="1"/>
<default class="env"><geom contype="1" conaffinity="2"/></default><default class="foot"><geom contype="2" conaffinity="1"/></default><default class="pad"><geom contype="2" conaffinity="1"/></default></default>
<worldbody><geom name="floor" type="plane" size="2 2 .1" class="env"/><geom name="step" type="box" pos="0 -0.14 {step_h*MM/2:.5f}" size="0.33 0.14 {step_h*MM/2:.5f}" class="env"/>
<body name="b22" pos="0 0 0"><freejoint name="root"/>{inertial(22)}{''.join(body(c) for c in children[22])}</body></worldbody><actuator>{act}</actuator></mujoco>'''

def simuluj_poddajne(frames, Pm, E, links, G, ff, mu=0.5, step_h=P.STEP, mass_scale=1.0, lim_scale=1.0, y_offset=0.0, settle=1.0, tail=3.0,
                     *, casy_s=None, pohon=None, hz_zaznamu=6, pruz=None, korekce=None, zaznam_chodidel=None):
    """Kopie prepocet.simuluj pro model s pružnými klouby (adresy kloubů serv přes jnt_qposadr/jnt_dofadr).
    korekce: (n, 22) úhly ve stupních přičtené k povelu v uzlech (předkorekce průhybu).
    zaznam_chodidel: seznam, kam se ukládá (t, poloha podrážek ve světě) – pro porovnání s tuhým modelem."""
    import mujoco
    MM = 1e-3; m = mujoco.MjModel.from_xml_string(mj_xml_poddajne(Pm, E, links, mu, step_h, mass_scale, lim_scale, G=G, pruz=pruz)); d = mujoco.MjData(m)
    qa = np.array([m.jnt_qposadr[m.joint(f'j{j}').id] for j in range(22)]); va = np.array([m.jnt_dofadr[m.joint(f'j{j}').id] for j in range(22)])
    Q = np.radians(np.array([f['q'] for f in frames]) + (0 if korekce is None else np.asarray(korekce))); n = len(frames)
    osa = np.asarray(casy_s, dtype=float); T = float(osa[-1])
    kpv = np.array([m.actuator_gainprm[j, 0] for j in range(22)]); Q = Q + ff / kpv
    R0, t0 = P.rt2T(frames[0]['rt']); quat = np.zeros(4); mujoco.mju_mat2Quat(quat, np.ascontiguousarray(R0).reshape(-1))
    d.qpos[:3] = (t0 + np.array([0, y_offset, 0.3])) * MM; d.qpos[3:7] = quat; d.qpos[qa] = np.radians(frames[0]['q']); d.ctrl[:] = Q[0]; mujoco.mj_forward(m, d)
    dt = m.opt.timestep; nst = int(round((settle + T + tail) / dt)); every = max(1, int(round(1 / (hz_zaznamu * dt)))); lim = P.LIM * lim_scale
    pk = np.zeros(22); tt = []; root = []; qs = []; taupk = []; div = None; nsat = 0; ntot = 0
    usej = [j for j in range(22) if j not in (11, 21)]; indexy = np.arange(n)
    cesta = np.interp(np.arange(nst) * dt - settle, osa, indexy)
    naprazdno = np.radians(np.asarray(pohon["naprazdno_deg_s"])); blokovani = np.asarray(pohon["blokovani_nm"]) * lim_scale
    podr = [m.geom('sole7').id, m.geom('sole17').id]
    for k in range(nst):
        t = k * dt - settle; u = cesta[k]; i = min(int(u), n - 2); a = u - i; d.ctrl[:] = Q[i] * (1 - a) + Q[i + 1] * a
        v = d.qvel[va] / naprazdno
        m.actuator_forcerange[:, 0] = -np.minimum(lim, blokovani * np.clip(1 + v, 0, 1))
        m.actuator_forcerange[:, 1] = np.minimum(lim, blokovani * np.clip(1 - v, 0, 1))
        mujoco.mj_step(m, d); af = np.abs(d.actuator_force); pk = np.maximum(pk, af)
        if t >= 0: ntot += 1; nsat += bool((af[usej] >= lim[usej] * 0.999).any())
        if (k + 1) % every == 0:
            tt.append(t); root.append(d.qpos[:7].copy()); qs.append(np.degrees(d.qpos[qa])); taupk.append(pk.copy()); pk = np.zeros(22)
            if zaznam_chodidel is not None: zaznam_chodidel.append((t, d.geom_xpos[podr].copy() / MM, d.geom_xmat[podr].copy()))
        if not np.all(np.isfinite(d.qpos)): div = t; break
    tt = np.array(tt); ok = tt >= 0
    snimky = np.clip(np.rint(np.interp(tt, osa, indexy)).astype(int), 0, n - 1)
    plan = np.array([P.rt2T(frames[i]['rt'])[1] for i in snimky])
    err = np.linalg.norm(np.array(root)[:, :3] / MM - plan, axis=1)
    tilt = []; Rl = []
    for r, i in zip(root, snimky):
        R = np.zeros(9); mujoco.mju_quat2Mat(R, r[3:7]); R = R.reshape(3, 3); Rp = P.rt2T(frames[i]['rt'])[0]; Rl.append(R)
        tilt.append(math.degrees(math.acos(max(-1, min(1, (np.trace(R @ Rp.T) - 1) / 2)))))
    ratio = np.array(taupk) / lim; ratio[:, [11, 21]] = 0; bad = np.where(err > 60)[0]
    res = dict(uspech=bool(err[-1] < 25 and tilt[-1] < 8 and div is None), odchylka_konec_mm=float(err[-1]), odchylka_max_mm=float(err[ok].max()),
               naklon_konec_deg=float(tilt[-1]), naklon_max_deg=float(np.max(np.array(tilt)[ok])), moment_max=float(ratio[ok].max()),
               moment_kloub=P.JN[int(np.unravel_index(ratio[ok].argmax(), ratio[ok].shape)[1])], pad_s=None if not len(bad) else float(tt[bad[0]]),
               na_mezi=float(nsat / max(1, ntot)), pocet_dof=int(m.nv))
    states = [(Rl[i], np.array(root[i][:3]) / MM, qs[i], tt[i]) for i in range(len(tt))]
    return res, states

# ---------------------------------------------------------------------------------------------------------------------------
# předkorekce průhybu a porovnání tuhý / poddajný / poddajný s korekcí

def data_ukolu(pohyb, LN):
    """Pohyb úkolu s hmotnostmi nových rámů (stejně jako zatizeni_ukolu.simuluj s links_nove): data, snímky, časy, ff, výška schodu, geometrie."""
    import tempfile, zatizeni_ukolu as ZU, tempo_schodu as T
    td = tempfile.TemporaryDirectory(); M = json.loads(ZU.MODEL.read_text()); M['LINKS'] = [list(map(float, l)) for l in LN]
    p = Path(td.name) / 'model.json'; p.write_text(json.dumps(M)); puvodni = (ZU.MODEL, T.MODEL); ZU.MODEL = p; T.MODEL = p
    try: data, frames, casy, ff, step_h = ZU.nacti(pohyb)
    finally: ZU.MODEL, T.MODEL = puvodni; td.cleanup()
    geo, _ = P.nacti_geometrii(data['edits'], pouze_vrcholy=True)
    return data, frames, casy, ff, step_h, geo

def pruhyb_chodidel(z, Pd, bod_l):
    """Posun (mm) a natočení (rad) podrážky vůči úchytu nohy na trupu od průhybu rámů, ve světě, v každém vzorku záznamu z.
    Stejné síly a skládání jako retezec.pruhyb_ukolu, navíc natočení. Vrací {strana: (n, 6)}."""
    import retezec as RZ
    t = z['t']; F_int = z['int']; F_ext = z['ext']; C = z['c']; POS = z['pos'] * 1000; MAT = z['mat'].reshape(len(t), 23, 3, 3)
    out = {}
    for strana, retez in NOHY.items():
        Lk = retez[-1]; bod = bod_l * ([1, 1, 1] if strana == 'L' else [-1, 1, 1])
        kon = np.einsum('nij,j->ni', MAT[:, Lk], bod) + POS[:, Lk]; dp = np.zeros((len(t), 3)); dth = np.zeros((len(t), 3))
        for i, L in enumerate(retez):
            D, cg, radky = RZ.poddajnost_clanku(Pd, L); R = MAT[:, L]; p = POS[:, L]; coef = []
            for nm, k, st in radky:
                sw = np.einsum('nij,j->ni', R, np.array(st)) + p
                if L in (7, 17) or nm == 'návlek holeně': w = F_ext[:, L]; sgn = 1.0
                else: w = F_int[:, retez[i + 1]]; sgn = -1.0
                f = sgn * w[:, 3:]; tau_c = sgn * w[:, :3]; Ms = tau_c + np.cross(C * 1000 - sw, f) / 1000.0
                FL = np.einsum('nji,nj->ni', R, f); ML = np.einsum('nji,nj->ni', R, Ms); coef.append((FL if k < 3 else ML)[:, k % 3])
            d = np.stack(coef, 1) @ D
            tw = np.einsum('nij,nj->ni', R, d[:, :3]); th = np.einsum('nij,nj->ni', R, d[:, 3:]); cw = np.einsum('nij,j->ni', R, cg) + p
            dp += tw + np.cross(th, kon - cw); dth += th
        out[strana] = np.c_[dp, dth]
    return out

def jakobiany(data, frames, links, geo, bod_l):
    """Jacobiho matice podrážky (posun mm/rad, natočení rad/rad) vůči šesti kloubům nohy při pevném trupu, v plánované poloze
    každého snímku (tuhý model). Vrací {strana: (n, 6, 6)}."""
    import mujoco
    m = mujoco.MjModel.from_xml_string(P.mj_xml(data['P'], data['E'], links, G=geo)); d = mujoco.MjData(m)
    qa = np.array([m.jnt_qposadr[m.joint(f'j{j}').id] for j in range(22)]); va = np.array([m.jnt_dofadr[m.joint(f'j{j}').id] for j in range(22)])
    out = {s: np.zeros((len(frames), 6, 6)) for s in NOHY}; jp = np.zeros((3, m.nv)); jr = np.zeros((3, m.nv))
    for i, f in enumerate(frames):
        R0, t0 = P.rt2T(f['rt']); quat = np.zeros(4); mujoco.mju_mat2Quat(quat, np.ascontiguousarray(R0).reshape(-1))
        d.qpos[:3] = t0 / 1000; d.qpos[3:7] = quat; d.qpos[qa] = np.radians(f['q']); mujoco.mj_kinematics(m, d); mujoco.mj_comPos(m, d)
        for s, retez in NOHY.items():
            Lk = retez[-1]; b = m.body(f'b{Lk}').id; bod = bod_l * ([1, 1, 1] if s == 'L' else [-1, 1, 1])
            pw = d.xmat[b].reshape(3, 3) @ (bod / 1000) + d.xpos[b]
            mujoco.mj_jac(m, d, jp, jr, pw, b); cols = va[list(retez)]
            out[s][i] = np.r_[jp[:, cols] * 1000, jr[:, cols]]
    return out

def korekce_ukolu(z, Pd, casy, J, bod_l, tlumeni=1e-3, vyhlazeni=2.0, vyhlazeni_s=0.1):
    """Úhly kloubů nohou (°, (n, 22)) tak, aby J·Δq = −průhyb v každém snímku: průhyb z tuhé simulace přenesený na snímky pohybu.
    Průhyb se nejdřív vyhladí v čase (σ vyhlazeni_s): předkorekce vyrovná kvazistatickou část, rázy při došlapu dopředu odhadnout nejdou."""
    from scipy.ndimage import gaussian_filter1d
    pr = pruhyb_chodidel(z, Pd, bod_l); t = z['t'] - 1.0   # záznam začíná ustálením 1 s (settle)
    dtz = float(np.median(np.diff(z['t']))); pr = {s_: gaussian_filter1d(v, vyhlazeni_s / dtz, axis=0, mode='nearest') for s_, v in pr.items()}
    n = len(casy); kor = np.zeros((n, 22)); idx = np.arange(n)
    for s, retez in NOHY.items():
        dv = np.stack([np.interp(casy, t, pr[s][:, k]) for k in range(6)], 1)   # (n, 6) průhyb v čase snímků
        W = np.diag([1, 1, 1, 30, 30, 30])   # natočení (rad) váhově srovnané s posunem (mm) na rameni ~30 mm
        for i in idx:
            A = W @ J[s][i]; b = -W @ dv[i]
            dq = np.linalg.solve(A.T @ A + tlumeni * np.eye(6), A.T @ b)
            kor[i, list(retez)] = np.degrees(dq)
    return gaussian_filter1d(kor, vyhlazeni, axis=0, mode='nearest')

def podrazky_v_trupu(zaz, states):
    """Poloha podrážek (střed geometrie podrážky) v souřadnicích trupu (mm) po vzorcích záznamu: (n, 2, 3), čas (n,)."""
    t = np.array([s[3] for s in states]); out = np.array([(pg - p) @ R for (_, pg, _), (R, p, q, tt) in zip(zaz, states)])
    return out, t

def porovnej(pohyb, LN, Pd, bod_l):
    """Tuhý model, poddajný bez korekce a poddajný s korekcí: výsledek simulace a odchylka podrážek vůči trupu proti tuhému modelu."""
    import tempo_schodu as T, mujoco
    data, frames, casy, ff, step_h, geo = data_ukolu(pohyb, LN); links = data['links']; pruz = pruziny(Pd, jen_sim=True)
    vys = {}; traj = {}
    def beh(nazev, pz, kor):
        zc = []; r, st = simuluj_poddajne(frames, data['P'], data['E'], links, geo, ff, step_h=step_h, casy_s=casy, pohon=T.POHON, hz_zaznamu=50,
                                          pruz=pz, korekce=kor, zaznam_chodidel=zc)
        vys[nazev] = r; traj[nazev] = podrazky_v_trupu(zc, st); return r
    beh('tuhý', None, None)
    beh('poddajný', pruz, None)
    z = np.load(f'/tmp/retezec/zz-{pohyb}.npz'); J = jakobiany(data, frames, links, geo, bod_l)
    kor = korekce_ukolu(z, Pd, casy, J, bod_l); beh('poddajný s korekcí', pruz, kor)
    return vys, traj, kor

def plan_podrazek(data, frames, casy, links, geo, t):
    """Plánovaná poloha podrážek v souřadnicích trupu v časech t (úhly z plánu, tuhá kinematika): (n, 2, 3) mm."""
    import mujoco
    m = mujoco.MjModel.from_xml_string(P.mj_xml(data['P'], data['E'], links, G=geo)); d = mujoco.MjData(m)
    qa = np.array([m.jnt_qposadr[m.joint(f'j{j}').id] for j in range(22)]); podr = [m.geom('sole7').id, m.geom('sole17').id]
    Q = np.array([f['q'] for f in frames]); idx = np.arange(len(frames)); out = []
    for tt in t:
        u = np.interp(tt, casy, idx); i = min(int(u), len(frames) - 2); a = u - i; q = Q[i] * (1 - a) + Q[i + 1] * a
        d.qpos[:] = 0; d.qpos[3] = 1; d.qpos[qa] = np.radians(q); mujoco.mj_kinematics(m, d)
        out.append(d.geom_xpos[podr] * 1000)   # trup v počátku, bez natočení
    return np.array(out)

def metriky(traj, ref):
    """Odchylka podrážek vůči trupu proti tuhému modelu (mm): největší a 95. percentil přes obě chodidla, od začátku pohybu."""
    (a, ta), (b, tb) = traj, ref; n = min(len(a), len(b)); ok = ta[:n] >= 0
    d = np.linalg.norm(a[:n] - b[:n], axis=2)[ok]
    return dict(max_mm=float(d.max()), p95_mm=float(np.percentile(d, 95)), p50_mm=float(np.median(d)))

def main():
    import argparse
    a = argparse.ArgumentParser(); a.add_argument('ukoly', nargs='*'); x = a.parse_args()
    LN = json.loads((UK / 'hmotnosti.json').read_text())['LINKS_nove']; Pd = json.loads((UK / 'poddajnost.json').read_text())
    M = json.loads((r16.DATA / 'model.json').read_text()); bod_l = np.array(M['SOLE']['left']).mean(0)
    f = UK / 'poddajne.json'; out = json.loads(f.read_text()) if f.exists() else {}
    out['popis'] = __doc__.strip().splitlines()[0]
    out['pruziny'] = {str(L): dict(teziste_mm=p['cg'].round(2).tolist(), k_t_N_mm=(p['k_t'] / 1000).round(2).tolist(), k_r_Nm_deg=(p['k_r'] * math.pi / 180).round(3).tolist(),
                                   vazba=round(p['vazba'], 3), kladne_definitni=p['kladna']) for L, p in pruziny(Pd).items() if L in NOHY['L']}
    out.setdefault('ukoly', {})
    for u in (x.ukoly or ['chuze', 'otoceni']):
        vys, traj, kor = porovnej(u, LN, Pd, bod_l)
        data, frames, casy, ff, step_h, geo = data_ukolu(u, LN); t = traj['tuhý'][1]
        pl = (plan_podrazek(data, frames, casy, data['links'], geo, np.clip(t, 0, casy[-1])), t)
        r = dict(vysledky=vys, korekce_max_deg=float(np.abs(kor).max()),
                 odchylka_podrazek=dict(poddajny=metriky(traj['poddajný'], traj['tuhý']), s_korekci=metriky(traj['poddajný s korekcí'], traj['tuhý'])),
                 odchylka_od_planu={k: metriky(v, pl) for k, v in traj.items()})
        out['ukoly'][u] = r; f.write_text(json.dumps(out, ensure_ascii=False, indent=1))
        print(u, {k: (v['uspech'], v['pad_s'], round(v['odchylka_max_mm'], 1), round(100 * v['na_mezi'], 1)) for k, v in vys.items()},
              'podrážky vůči trupu proti tuhému: bez korekce', {k: round(v, 2) for k, v in r['odchylka_podrazek']['poddajny'].items()},
              's korekcí', {k: round(v, 2) for k, v in r['odchylka_podrazek']['s_korekci'].items()}, 'korekce max', round(r['korekce_max_deg'], 2), '°',
              '| od plánu:', {k: (round(v['max_mm'], 1), round(v['p95_mm'], 1)) for k, v in r['odchylka_od_planu'].items()}, flush=True)

if __name__ == '__main__': main()
