"""Celý robot s novými rámy (etapa 7): poddajnost rámů, dynamika úkolů s novými hmotnostmi a průhyb řetězců k dlani a chodidlu.

python3 -I kontrola/pevnost/retezec.py poddajnost [články…]   MKP nových rámů (jemná síť) → zdroj/pevnost/ukoly/poddajnost.json
python3 -I kontrola/pevnost/retezec.py dynamika [úkoly…]      MuJoCo úkolů s hmotnostmi R16 a s novými rámy → dynamika-etapa7.json,
                                                               časové řady sil a poloh do /tmp/retezec/zz-<úkol>.npz
python3 -I kontrola/pevnost/retezec.py pruhyb                 průhyb chodidel a dlaní vůči úchytu na trupu → retezec.json

Průhyb: každý rám je v MKP vetknutý u vlastního kloubu a zatížený v úchytu dalšího serva (chodidlo reakcí podlahy, předloktí
silou na dlani, bérec i silou na návleku). Poddajnost D (6 jednotkových stavů → posun a natočení úchytu jako tuhého tělesa)
se v každém okamžiku úkolu násobí silou v kloubu z MuJoCo (cfrc_int dalšího článku, cfrc_ext chodidla, dlaně a holeně)
převedenou do souřadnic rámu; příspěvky rámů se sečtou s rameny k chodidlu a dlani (malé deformace). Trup: když trup-skrin.json
obsahuje poddajnost D (ověření jemnou sítí od 10. 12. 2026), přičte se podíl skříně – u nohy jen ve švihu (kyčel méně zatížené nohy
vůči vetknuté stojné kyčli, stav B), u paže úchyt ramene vůči oběma kyčlím (stav A); vedle toho zůstává horní odhad z obálky.
Pravá strana: rámy jsou zrcadlem levých → D se zrcadlí (síla a posun jako vektory, moment a natočení jako pseudovektory).
"""
import sys, json, argparse
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
UK = ROOT / 'zdroj/pevnost/ukoly'; ZZ = Path('/tmp/retezec')
UKOLY = ('prelez', 'chuze', 'otoceni', 'zvedani', 'sed')
# zvednutí rukama bez nástavců s nejtěžším předmětem, který projde (záznamy dělá zved_rukama.py simulace --zaznam, úsek s předmětem)
ZVED_RUKAMA = ('zvedani-rukama-40-tezke-750', 'zvedani-rukama-80-tezke-1000')
NAZVY_UKOLU = {'prelez': 'přelez schodu 210 mm', 'chuze': 'chůze', 'otoceni': 'otočení', 'zvedani': 'zvedání (původní pohyb)', 'sed': 'sed'}
RETEZY = {'noha L': (2, 3, 4, 5, 6, 7), 'noha P': (12, 13, 14, 15, 16, 17), 'ruka L': (8, 9, 10), 'ruka P': (18, 19, 20)}
T6 = np.diag([-1.0, 1, 1, 1, -1, -1])   # zrcadlení v x: síla a posun (−x), moment a natočení jako pseudovektory

def cmd_poddajnost(clanky):
    import paze as PZ, ram_rust as RR
    f = UK / 'poddajnost.json'; out = json.loads(f.read_text()) if f.exists() else {}
    data, items = PZ.nacti()
    for L in clanky:
        z = np.load(f'/tmp/ramy/ram-{L}.npz'); fix, sady, tuhost, _ = RR.konfigurace(L, data, items)
        m, r = RR.mkp_voxely(z['new'], z['lo'], fix, sady, tuhost, plochy=40000, maxvol=1.0, pole=False, presne=True)
        if 'chyba' in r: raise SystemExit(f'{L}: {r}')
        (sada, v), = r.items(); (sk, t), = v['tuhost'].items()
        out[str(L)] = dict(skupina=sk, D=t['D'], teziste=t['teziste'], radky=t['radky'], posun_mm=t['posun_mm'], natoceni_deg=t['natoceni_deg'], prvku=v['prvku'])
        f.write_text(json.dumps(out, ensure_ascii=False, indent=1))
        print(L, sk, 'prvků', v['prvku'], f'obálka {t["posun_mm"]:.3f} mm {t["natoceni_deg"]:.3f}°', 'D', np.array(t['D']).shape, flush=True)

def simuluj_s(ZU, u, links_nove=None, zaznam=None, **kw):
    """ZU.simuluj s parametry fyzikální simulace (lim_scale = násobek momentů serv, mass_scale) – jen pro diagnostiku."""
    import prepocet as P
    orig = P.simuluj
    def sim(*a, **k): k.update(kw); return orig(*a, **k)
    P.simuluj = sim
    try: return ZU.simuluj(u, links_nove=links_nove, zaznam=zaznam)
    finally: P.simuluj = orig

def cmd_dynamika(ukoly):
    import zatizeni_ukolu as ZU
    ZZ.mkdir(exist_ok=True); f = UK / 'dynamika-etapa7.json'; out = json.loads(f.read_text()) if f.exists() else {}
    LN = json.loads((UK / 'hmotnosti.json').read_text())['LINKS_nove']
    vy = lambda r: max(v['tau'] / v['jmen'] for v in r['klouby'].values())
    for u in ukoly:
        r16 = ZU.simuluj(u); nov = ZU.simuluj(u, links_nove=LN, zaznam=ZZ / f'zz-{u}.npz')
        out[u] = dict(r16=r16, nove=nov)
        if not nov['uspech'] and nov.get('pad_s'):   # pád: zjistit, kolik momentu serv chybí; průhyb řetězců ze simulace, která doběhne
            for k in (1.1, 1.25, 1.5):
                rr = simuluj_s(ZU, u, LN, zaznam=ZZ / f'zz-{u}.npz', lim_scale=k)
                out[u][f'serva_{int(round(100 * k))}'] = rr
                if rr['uspech']: break
            for ms in (1.1, 1.15, 1.21):
                out[u][f'r16_hmotnost_{int(round(100 * ms))}'] = simuluj_s(ZU, u, None, mass_scale=ms)
            if u == 'prelez':   # pomalejší přelez (delší časová osa „běžný“) se stávajícími servy
                import tempo_schodu as T
                orig = T.casova_osa
                for k in (1.5, 2.0):
                    T.casova_osa = lambda d, p, k=k: orig(d * k, p)
                    try: out[u][f'tempo_{int(round(100 * k))}'] = ZU.simuluj(u, links_nove=LN)
                    finally: T.casova_osa = orig
        f.write_text(json.dumps(out, ensure_ascii=False, indent=1))
        print(u, 'R16', r16['uspech'], f'{vy(r16):.2f}', '→ nové', nov['uspech'], f'{vy(nov):.2f}', nov['moment_kloub'],
              {k: (v['uspech'], v.get('pad_s')) for k, v in out[u].items() if k.startswith(('serva', 'r16_', 'tempo'))}, flush=True)

def poddajnost_clanku(Pd, L):
    """(D, těžiště skupiny, řádky) pro článek L; pravá strana zrcadlením levé."""
    l = L - 10 if 12 <= L <= 20 else L; p = Pd[str(l)]; D = np.array(p['D']); c = np.array(p['teziste']); radky = [list(x) for x in p['radky']]
    if l != L:
        n = D.shape[0]; Tr = np.eye(n); i = 0
        for nm, k, st in radky:   # řádky po jednotkových stavech: síly (k < 3) jako vektor, momenty jako pseudovektor
            Tr[i, i] = T6[k, k]; i += 1
        D = Tr @ D @ T6; c = c * [-1, 1, 1]; radky = [[nm, k, (np.array(st) * [-1, 1, 1]).tolist()] for nm, k, st in radky]
    return D, c, radky

def sila_hmoty(kg, poloha_mm, cas):
    """Reakce připojené hmoty [N] včetně setrvačných sil ve světových osách."""
    v = np.gradient(poloha_mm / 1000, cas, axis=0)
    return kg * (np.array([0, 0, -9.81]) - np.gradient(v, cas, axis=0))

def prispevek(D, cg, radky, R, p, vnitrni, cas, C, kon, natoceni=False):
    """Průhyb trupu od samostatných reakcí obou ramen, krku, baterie a případně švihové kyčle."""
    coef = []
    slozky = {}
    for nm, k, st in radky:
        if nm not in slozky:
            sw = np.einsum('nij,j->ni', R, np.array(st)) + p
            if nm == 'baterie':
                # Hmotnost baterie s řízením podle trup_skrin_mkp.ZAT.
                f = sila_hmoty(0.45, sw, cas)
                Ms = np.zeros_like(f)
            else:
                # Při zrcadlení stavu B se prohodí i strany úchytů.
                j = {'rameno': 8, 'kyčel': 2, 'krk': 0}[nm.split()[0]]
                if st[0] < 0 and j != 0:
                    j += 10
                w = -vnitrni[:, j]
                f = w[:, 3:]
                Ms = w[:, :3] + np.cross(C - sw / 1000, f)
            slozky[nm] = np.hstack([np.einsum('nji,nj->ni', R, a) for a in (f, Ms)])
        coef.append(slozky[nm][:, k])
    d = np.stack(coef, 1) @ D; tw = np.einsum('nij,nj->ni', R, d[:, :3]); th = np.einsum('nij,nj->ni', R, d[:, 3:])
    posun = tw + np.cross(th, kon - (np.einsum('nij,j->ni', R, cg) + p))
    return (posun, th) if natoceni else posun

def poddajnost_trupu():
    """Poddajnost skříně trupu pro řetězce (trup-skrin.json, ověření jemnou sítí): kyčel P vůči vetknuté kyčli L (stav B) a úchyty ramen vůči oběma
    kyčlím (stav A). Levá kyčel zrcadlením pravé. Vrací {řetěz: (D, těžiště, řádky)} v souřadnicích trupu, nebo {} když D chybí."""
    T = json.loads((UK / 'trup-skrin.json').read_text(encoding='utf-8')).get('overeni') or {}; st = (T.get('hodnoty') or {}).get('stavy') or {}
    def g(stav, sk): return (st.get(stav) or {}).get('tuhost', {}).get(sk)
    out = {}
    for ret, stav, sk, zrc in (('noha P', 'B', 'kyčel P', False), ('noha L', 'B', 'kyčel P', True), ('ruka L', 'A', 'rameno L', False), ('ruka P', 'A', 'rameno P', False)):
        t = g(stav, sk)
        if not t or 'D' not in t: continue
        D = np.array(t['D']); c = np.array(t['teziste']); radky = [list(x) for x in t['radky']]
        if zrc:
            Tr = np.diag([T6[k, k] for _, k, _ in radky]); D = Tr @ D @ T6; c = c * [-1, 1, 1]; radky = [[nm, k, (np.array(st_) * [-1, 1, 1]).tolist()] for nm, k, st_ in radky]
        out[ret] = (D, c, radky)
    return out

def pruhyb_ukolu(z, Pd, konce, t_od=1.0, trup=None, bremena=None):
    """Průhyb konců řetězců (mm, svět) v každém vzorku záznamu. konce = {řetěz: (článek, bod v souřadnicích článku, mm)}.
    trup = poddajnost_trupu(): podíl skříně – u nohy jen ve švihu (méně zatížená kyčel; stojná kyčel vetknutá), u paže vůči oběma kyčlím."""
    t = z['t']; ok = np.where(t > t_od)[0]; F_int = z['int']; F_ext = z['ext']; C = z['c']; POS = z['pos'] * 1000; MAT = z['mat'].reshape(len(t), 23, 3, 3)
    if bremena:
        # MuJoCo zahrnuje břemeno do hmotnosti předloktí. Osy nad ním už
        # nesou jeho tíhu, ale vnější zatížení vlastní dlaně v cfrc_ext chybí.
        F_ext = F_ext.copy()
        for L, (kg, bod) in bremena.items():
            misto = POS[:, L] + np.einsum('nij,j->ni', MAT[:, L], bod)
            sila = sila_hmoty(kg, misto, t)
            F_ext[:, L, 3:] += sila
            F_ext[:, L, :3] += np.cross(misto / 1000 - C, sila)
    vys = {}; svih = {'noha L': np.linalg.norm(F_int[:, 2, 3:], axis=1) < np.linalg.norm(F_int[:, 12, 3:], axis=1)}; svih['noha P'] = ~svih['noha L']
    for nazev, retez in RETEZY.items():
        Lk, bod = konce[nazev]; Rk = MAT[:, Lk]; pk = POS[:, Lk]; kon = np.einsum('nij,j->ni', Rk, bod) + pk   # konec ve světě (mm)
        celkem = np.zeros((len(t), 3)); prisp = {}
        for i, L in enumerate(retez):
            D, cg, radky = poddajnost_clanku(Pd, L); R = MAT[:, L]; p = POS[:, L]
            coef = []
            for nm, k, st in radky:
                sw = np.einsum('nij,j->ni', R, np.array(st)) + p           # střed jednotkových stavů ve světě (mm)
                if L in (7, 17) or (L in (10, 20) and nm.startswith('dlaň')) or nm == 'návlek holeně':
                    w = F_ext[:, L]; sgn = 1.0                               # vnější síla na článek (podlaha, dlaň, hrana schodu)
                else:
                    w = F_int[:, retez[i + 1]]; sgn = -1.0                   # síla dalšího článku na rám = −(rám → další článek)
                f = sgn * w[:, 3:]; tau_c = sgn * w[:, :3]
                Ms = tau_c + np.cross(C * 1000 - sw, f) / 1000.0              # moment kolem středu stavu (N·m)
                FL = np.einsum('nji,nj->ni', R, f); ML = np.einsum('nji,nj->ni', R, Ms)   # do souřadnic rámu (Rᵀ)
                coef.append((FL if k < 3 else ML)[:, k % 3])
            d = np.stack(coef, 1) @ D                                         # (n, 6): posun mm, natočení rad v souřadnicích rámu
            tw = np.einsum('nij,nj->ni', R, d[:, :3]); th = np.einsum('nij,nj->ni', R, d[:, 3:])
            cw = np.einsum('nij,j->ni', R, cg) + p
            dl = tw + np.cross(th, kon - cw); celkem += dl; prisp[L] = dl
        mag = np.linalg.norm(celkem, axis=1); i_max = ok[np.argmax(mag[ok])]
        s_trupem = None
        if trup and nazev in trup:   # skříň trupu: síla končetiny na trup = −(trup → první článek)
            D_, cg_, rad_ = trup[nazev]
            dt, th = prispevek(D_, cg_, rad_, MAT[:, 22], POS[:, 22], F_int, t, C, kon, natoceni=True)
            if nazev in svih:
                dt = dt * svih[nazev][:, None]
                th = th * svih[nazev][:, None]
            m2 = np.linalg.norm(celkem + dt, axis=1); j2 = ok[np.argmax(m2[ok])]
            s_trupem = dict(max_mm=float(m2[j2]), cas_s=float(t[j2]), trup_mm=float(np.linalg.norm(dt[j2])), trup_max_mm=float(np.linalg.norm(dt[ok], axis=1).max()))
            s_trupem['natoceni_deg'] = float(np.degrees(np.linalg.norm(th[ok], axis=1).max()))
        import kriteria as K
        mez_sim = (K.MEZE['retezec_nohy_mm'] if nazev.startswith('noha') else K.MEZE['retezec_mm']) / K.FAKTOR_PROVOZ   # mez řetězce v provozu převedená na simulaci
        vys[nazev] = dict(max_mm=float(mag[i_max]), p95_mm=float(np.percentile(mag[ok], 95)), p50_mm=float(np.median(mag[ok])), cas_s=float(t[i_max]),
                          podil_nad_mezi=float((mag[ok] > mez_sim).mean()),
                          prispevky_mm={str(L): float(np.linalg.norm(v[i_max])) for L, v in prisp.items()},
                          prispevky_max_mm={str(L): float(np.linalg.norm(v[ok], axis=1).max()) for L, v in prisp.items()})
        if s_trupem: vys[nazev]['s_trupem'] = s_trupem
    return vys

def cmd_pruhyb():
    import paze as PZ, kriteria as K
    Pd = json.loads((UK / 'poddajnost.json').read_text()); M = json.loads((r16.DATA / 'model.json').read_text())
    S = np.array(M['SOLE']['left']).mean(0); konce = {'noha L': (7, S), 'noha P': (17, S * [-1, 1, 1]), 'ruka L': (10, PZ.DLAN), 'ruka P': (20, PZ.DLAN * [-1, 1, 1])}
    out = dict(popis='Průhyb chodidla a dlaně vůči úchytu končetiny na trupu (mm) z poddajnosti nových rámů a sil v kloubech v úkolech '
                     '(MuJoCo s hmotnostmi nových rámů); provoz = 1,5× simulace; trup jako pevný bod, jeho podíl zvlášť (horní odhad).',
               faktor_provoz=K.FAKTOR_PROVOZ, mez_mm=K.MEZE['retezec_mm'], mez_nohy_mm=K.MEZE['retezec_nohy_mm'], ukoly={})
    TR = poddajnost_trupu(); out['trup_spocten'] = sorted(TR)
    for u in UKOLY + ZVED_RUKAMA:
        f = ZZ / f'zz-{u}.npz'
        if not f.exists(): continue
        out['ukoly'][u] = pruhyb_ukolu(np.load(f), Pd, konce, trup=TR)
        print(u, {k: f'{v["max_mm"]:.2f} mm (p95 {v["p95_mm"]:.2f}, nad mezí {100 * v["podil_nad_mezi"]:.0f} % času)' for k, v in out['ukoly'][u].items()}, flush=True)
    # trup ve stoji na jedné noze (stav B, obálka 1,5× simulace): úchyt švihové kyčle a ramen vůči stojné kyčli
    T = json.loads((UK / 'trup-skrin.json').read_text()); B = T['overeni']['hodnoty']['stavy']['B']['tuhost']; Pm = np.array(M['P'])
    def horni(sk, kon, kloub):   # posun + natočení × vzdálenost úchytu od konce (nejdelší v nulové poloze)
        return B[sk]['posun_mm'] + np.radians(B[sk]['natoceni_deg']) * float(np.linalg.norm(kon - Pm[kloub]))
    out['trup_horni_odhad_mm'] = {'noha P': horni('kyčel P', S * [-1, 1, 1], 12), 'ruka L': horni('rameno L', PZ.DLAN, 8), 'ruka P': horni('rameno P', PZ.DLAN * [-1, 1, 1], 18)}
    souhrn = {}
    for r in RETEZY:
        mx = max((v[r]['max_mm'], u) for u, v in out['ukoly'].items())
        souhrn[r] = dict(sim_mm=mx[0], ukol=mx[1], provoz_mm=K.FAKTOR_PROVOZ * mx[0], s_trupem_horni_mm=K.FAKTOR_PROVOZ * mx[0] + out['trup_horni_odhad_mm'].get(r, 0.0),
                         mez_mm=K.MEZE['retezec_nohy_mm'] if r.startswith('noha') else K.MEZE['retezec_mm'])
        st_ = [(v[r]['s_trupem']['max_mm'], u, v[r]['s_trupem']['trup_max_mm']) for u, v in out['ukoly'].items() if 's_trupem' in v[r]]
        if st_:
            m_ = max(st_); souhrn[r].update(s_trupem_sim_mm=m_[0], s_trupem_ukol=m_[1], s_trupem_provoz_mm=K.FAKTOR_PROVOZ * m_[0], trup_max_sim_mm=max(x[2] for x in st_))
    out['souhrn'] = souhrn; (UK / 'retezec.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for r, v in souhrn.items(): print(f'{r}: {v["sim_mm"]:.2f} mm v úkolu {v["ukol"]}, provoz {v["provoz_mm"]:.2f} mm, s trupem nejvýš {v["s_trupem_horni_mm"]:.2f} mm (horní odhad)'
                                      + (f', s poddajností trupu {v["s_trupem_provoz_mm"]:.2f} mm ({v["s_trupem_ukol"]})' if 's_trupem_provoz_mm' in v else ''))

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('prikaz', choices=['poddajnost', 'dynamika', 'pruhyb']); a.add_argument('co', nargs='*'); x = a.parse_args()
    if x.prikaz == 'poddajnost': cmd_poddajnost([int(v) for v in x.co] or [2, 3, 4, 5, 6, 7, 8, 9, 10])
    elif x.prikaz == 'dynamika': cmd_dynamika(x.co or list(UKOLY))
    else: cmd_pruhyb()
