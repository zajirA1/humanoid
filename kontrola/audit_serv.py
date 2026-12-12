"""Audit pohonů H22 s geometrií R17 pro návrh R18.

node kontrola/export_r17.js <trasy.json>
python -X utf8 kontrola/audit_serv.py <trasy.json> [--sily cesta]
Vyžaduje MuJoCo 4.0.1, NumPy, SciPy a Node. Časové řady uloží jen pro
zvolené průměty do kontroly průhybu. Na výsledek nemá --sily vliv.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import mujoco
import numpy as np
from scipy.ndimage import gaussian_filter1d

K = Path(__file__).resolve().parent
ROOT = K.parent
R17 = ROOT / 'zdroj/revize/R17'
VYSTUP = ROOT / 'zdroj/audit'
POHYBY = ROOT / 'zdroj/pevnost/pohyby'
UKOLY = ROOT / 'zdroj/pevnost/ukoly'
sys.path.insert(0, str(K))
os.environ['H22_DATA'] = str(K / 'data')
import prepocet as P
import tempo_schodu as T

NAZVY = [s.replace('3250-C001', '3250-C002') for s in T.OSY]
DVOJICE = (3, 13)
ZAZNAM = {'prelez-40', 'chuze-power', 'otoceni-90-left', 'sed', 'tanec',
          'zvedani-40-750-obe', 'zvedani-80-1000-obe', 'chuze-power-90', 'chuze-power-95',
          'chuze-korekce-8', 'chuze-korekce-12', 'otoceni-180-right-110', 'otoceni-360-left', 'otoceni-360-right'}
ZDROJE = [
    dict(nazev='FEETECH ST-3215-C018, 12 V', url=T.ZDROJE['STS3215-C018']),
    dict(nazev='FEETECH STS3250, list výrobce', url=T.ZDROJE['STS3250-C001']),
    dict(nazev='STS3250-C002, specifikace dodavatele',
         url='https://fioparts.com/products/feetech-st-3250-c002-12v-50kg-ttl-servo'),
    dict(nazev='ROBOTIS XL330-M288-T, 5 V', url=T.ZDROJE['XL330-M288-T']),
]


def cti(f):
    return json.loads(f.read_text(encoding='utf-8-sig'))


def otisk(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def uloz(f, data):
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    obsah = text.encode('utf-8')
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.suffix == '.gz':
        obsah = gzip.compress(obsah, mtime=0)
    docasny = f.with_suffix(f.suffix + '.tmp')
    docasny.write_bytes(obsah)
    docasny.replace(f)


def cislo(x, n=4):
    return round(float(x), n)


class Zaznam:
    """Stavové veličiny v okamžiku vyčíslení sil před krokem integrátoru."""
    def __init__(self, delka, podrobne):
        n = round(delka * 1000) + 2
        self.t = np.zeros(n)
        self.tau = np.zeros((n, 22))
        self.omega = np.zeros_like(self.tau)
        self.odchylka = np.zeros_like(self.tau)
        self.n = 0
        self.sily = {k: [] for k in ('t', 'int', 'c', 'anchor', 'mat', 'pos', 'ext')}
        self.podrobne = podrobne

    def __call__(self, t, m, d):
        if self.n == 0:
            self.tela = [m.body(f'b{j}').id for j in range(23)]
            self.klouby = [m.joint(f'j{j}').id for j in range(22)]
            assert self.klouby == m.actuator_trnid[:, 0].tolist()
            self.kp = m.actuator_gainprm[:, 0].copy()
            self.kv = -m.actuator_biasprm[:, 2].copy()
            d0 = mujoco.MjData(m)
            mujoco.mj_forward(m, d0)
            self.pocatek = d0.xpos[self.tela].copy()
        i = self.n
        self.t[i] = t
        self.tau[i] = d.actuator_force
        self.omega[i] = d.actuator_velocity
        self.odchylka[i] = d.ctrl - d.actuator_length
        self.n += 1
        if i % 10 == 0:
            mujoco.mj_rnePostConstraint(m, d)
            self.sily['t'].append(t)
            self.sily['int'].append(d.cfrc_int[self.tela])
            self.sily['c'].append(d.subtree_com[self.tela[-1]].copy())
            self.sily['anchor'].append(d.xanchor[self.klouby])
            self.sily['mat'].append(d.xmat[self.tela])
            if self.podrobne:
                self.sily['pos'].append(d.xpos[self.tela])
                self.sily['ext'].append(d.cfrc_ext[self.tela])

    def zpracuj(self, pad, soubor):
        if not self.n:
            raise ValueError('Žádné vzorky dynamiky')
        self.n = self.n if pad is None else np.searchsorted(self.t[:self.n], pad, side='right')
        if self.n < 1:
            raise ValueError('Ztráta opory před prvním povelem')
        self.t = self.t[:self.n]
        self.tau = self.tau[:self.n]
        self.omega = self.omega[:self.n]
        self.pozadavek = self.kp * self.odchylka[:self.n] - self.kv * self.omega
        # Projekce prostorových sil z počátku ve společném těžišti do středu kloubu.
        z = {k: np.array(v[:(self.n + 9) // 10]) for k, v in self.sily.items() if v}
        if self.podrobne:
            soubor.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(soubor, o=self.pocatek, **z)
        sila = z['int'][:, :22, 3:]
        moment = z['int'][:, :22, :3] + np.cross(z['c'][:, None, :] - z['anchor'], sila)
        osy = np.einsum('tijk,ik->tij', z['mat'][:, :22].reshape(-1, 22, 3, 3), P.AX)
        krut = np.sum(moment * osy, axis=2)
        ohyb = moment - krut[:, :, None] * osy
        return dict(F=np.linalg.norm(sila, axis=2).max(0), Mb=np.linalg.norm(ohyb, axis=2).max(0),
                    Mx=np.abs(krut).max(0))


def prehled(klic, nazev, typ, t, tau, omega, poznamka, *, zadani=None, sily=None, meritko=1.,
            neuspech=False):
    """Pracovní mez je nižší z projektového limitu a směrové momentové charakteristiky."""
    smer = np.sign(tau) * omega / np.radians(T.RYCHLOST_OS)
    limit = meritko * np.minimum(P.LIM, T.POHON['blokovani_nm'] * np.clip(1 - smer, 0, 1))
    # Když rychlost překročí otáčky naprázdno v motorickém směru, požadavek
    # nelze splnit. Nepoužíváme umělou malou mez, která by zkreslila procenta.
    bez_momentu = (limit <= 0) & (np.abs(tau) > 1e-8)
    pomer = np.divide(np.abs(tau), limit, out=np.zeros_like(tau), where=limit > 0)
    osy = []
    for j, jmeno in enumerate(P.JN):
        i = int(pomer[:, j].argmax())
        vrchol = pomer[i, j]
        stav = 'v mezi modelu'
        if vrchol >= 0.999 or (zadani is not None and np.max(np.abs(zadani[:, j])) > P.LIM[j] * meritko):
            stav = 'ověřit'
        if vrchol > 1.0001 or bez_momentu[:, j].any():
            stav = 'přetížení'
        osa = dict(id=j, nazev=jmeno, servo=NAZVY[j], pocet=2 if j in DVOJICE else 1,
                   spicka_Nm=cislo(np.abs(tau[:, j]).max()), rms_Nm=cislo(np.sqrt(np.mean(tau[:, j] ** 2))),
                   limit_Nm=cislo(P.LIM[j] * meritko), vyuziti_pct=cislo(100 * vrchol, 2),
                   cas_s=cislo(t[i], 3), stav=stav)
        if zadani is not None:
            osa['pozadavek_PD_Nm'] = cislo(np.max(np.abs(zadani[:, j])))
            osa['omezeni_pct'] = cislo(100 * np.mean(np.abs(zadani[:, j] - tau[:, j]) > 1e-6), 2)
        if sily is not None:
            osa.update({k: cislo(v[j]) for k, v in sily.items()})
        osy.append(osa)
    nej = max(osy, key=lambda a: a['vyuziti_pct'])
    stav = nej['stav']
    if neuspech or any(o['stav'] == 'ověřit' for o in osy):
        stav = 'ověřit'
    if any(o['stav'] == 'přetížení' for o in osy):
        stav = 'přetížení'
    return dict(id=klic, nazev=nazev, typ=typ, vzorky=len(t), delka_s=cislo(t[-1], 3),
                stav=stav, maximum_pct=nej['vyuziti_pct'], kriticka_osa=nej['nazev'],
                poznamka=poznamka, osy=osy)


def dynamika(klic, nazev, data, geo, casy, cesta, *, doplnek='', reference=False, **parametry):
    soubor = cesta / (klic + '.npz') if cesta and klic in ZAZNAM else None
    z = Zaznam(casy[-1], soubor is not None)
    if not reference:
        parametry.update(casy_s=casy, pohon=T.POHON, hz_zaznamu=50)
    r, _ = P.simuluj(data['frames'], data['P'], data['E'], data['links'], geo,
                      data['dopredny_moment'], vzorek_auditu=z, **parametry)
    if r['pad_s'] is not None and r['pad_s'] < 0:
        # Zátěž může narušit rovnováhu už před prvním povelem. Nezapočítat
        # požadavky regulátoru při pádu jako provozní zatížení pohybu.
        return dict(id=klic, nazev=nazev, typ='MuJoCo', vzorky=0, delka_s=0, stav='bez dat',
                    maximum_pct=None, kriticka_osa=None, osy=[], dokoncil=False, pad_s=r['pad_s'],
                    na_mezi_pct=cislo(100 * r['na_mezi'], 2), odchylka_mm=cislo(r['odchylka_konec_mm'], 1),
                    poznamka=(f"Odchylka přes 60 mm již {abs(r['pad_s']):.2f} s před začátkem pohybu. "
                              f"Pokus se zátěží nemohl začít. {doplnek}")), z
    sily = z.zpracuj(r['pad_s'], soubor)
    ok = r['uspech'] and r['pad_s'] is None
    if klic.startswith('prelez') and not reference:
        ok = (ok and r['odchylka_pri_dokonceni_mm'] < 25 and r['naklon_pri_dokonceni_deg'] < 8
              and min(r['chodidla_na_schodu_N'] + r['chodidla_po_ustaleni_N']) > .5)
    if klic.startswith('zvedani'):
        ok = ok and r['naklon_max_deg'] < 5 and r['na_mezi'] <= .02
    stav = 'Dokončeno v modelu.' if ok else 'Podmínky dokončení nesplněny.'
    if r['pad_s'] is not None:
        stav = f"Odchylka nad 60 mm v {r['pad_s']:.2f} s, osy poté nehodnoceny."
    o = prehled(klic, nazev, 'MuJoCo', z.t, z.tau, z.omega, (stav + ' ' + doplnek).strip(),
                zadani=z.pozadavek, sily=sily, meritko=parametry.get('lim_scale', 1), neuspech=not ok)
    o.update(dokoncil=bool(ok), pad_s=r['pad_s'], odchylka_mm=cislo(r['odchylka_konec_mm'], 1),
             na_mezi_pct=cislo(100 * r['na_mezi'], 2))
    print(klic, o['stav'], o['na_mezi_pct'], '%,', stav, flush=True)
    return o, z


def prelez(cesta):
    cestap = R17 / 'pohyb.json'
    cestat = R17 / 'tempo-schodu.json'
    plan, tempo = cti(cestap), cti(cestat)
    if P.M['revize'] != 'R17' or mujoco.__version__ != tempo['mujoco']:
        raise ValueError('Vyžadována geometrie R17 a MuJoCo ' + tempo['mujoco'])
    if not np.allclose(P.M['q'], plan['q'], atol=1e-5) or not np.allclose(P.M['rt'], plan['rt'], atol=1e-6):
        raise ValueError('Odlišný výchozí pohyb')
    T.DATA = T.nacti_prizpusobeni()
    data = T.DATA[210]
    geo, _ = P.nacti_geometrii(data['edits'], pouze_vrcholy=True)
    sync = {}
    profily = []
    n = len(plan['q'])
    pevne = dict(q=plan['q'], rt=plan['rt'], drift=[0] * n, shift=[0] * n)
    ref = T.nacti_prizpusobeni((210,), pevne_polohy=pevne)[210]
    ref_geo, _ = P.nacti_geometrii({}, pouze_vrcholy=True)
    for klic, delka, zdroj, sit, archiv in [
        ('vybrany', 40, data, geo, tempo['vybrany']),
        ('reference', 190, ref, ref_geo, cti(R17 / 'dynamika.json')['souhrn']),
    ]:
        srovnani = klic == 'reference'
        casy = np.arange(n) / P.HZ if srovnani else T.casova_osa(delka, 'běžný')
        if not srovnani and not np.allclose(casy, archiv['casy_s'], atol=5.1e-9, rtol=0):
            raise ValueError('Odlišné časování přehrávače')
        o, z = dynamika(f'prelez-{delka}', f'Přelez 210 mm · {delka} s', zdroj, sit, casy, cesta,
                        reference=srovnani, doplnek='Referenční regulátor s pevným limitem.' if srovnani else '')
        profily.append(o)
        konec = archiv['pad_s'] if archiv['pad_s'] is not None else casy[-1]
        idx = np.arange(0, np.searchsorted(z.t, konec + 1e-8, side='right'), 10)
        sync[klic] = dict(casy_s=z.t[idx].round(3).tolist(), moment=z.tau[idx].round(4).tolist(),
                          omega=z.omega[idx].round(4).tolist(), pad_s=o['pad_s'], archiv_pad_s=archiv['pad_s'],
                          odchylka_konec_mm=o['odchylka_mm'], archiv_odchylka_konec_mm=archiv['odchylka_konec_mm'])
    uloz(VYSTUP / 'synchronni-momenty.json.gz', dict(
        revize='R17', mujoco=mujoco.__version__, jednotka='N·m', omega_jednotka='rad/s', krok_s=.001,
        vzorkovani_hz=100, osy=P.JN, pohyb_sha256=otisk(cestap), tempo_sha256=otisk(cestat), profily=sync))
    return profily, geo

def statika(frames):
    with tempfile.TemporaryDirectory() as td:
        a, b = Path(td)/'p.json', Path(td)/'v.json'
        a.write_text(json.dumps(dict(frames=frames)), encoding='utf-8')
        subprocess.run(['node', str(K/'pevnost/statika_pohybu.js'), str(T.MODEL), str(a), str(b)],
                       check=True, capture_output=True)
        return cti(b)['frames']


def priprava(d, data, schody=False):
    """Body chodidla z aktivní geometrie, tlak v kontaktech dopočte stejný řešič jako na webu."""
    plochy = {7: set(), 17: set()}
    for fl in P.M['contacts']:
        for k in range(0, len(fl), 4):
            if fl[k] in plochy:
                plochy[fl[k]].add(tuple(round(v, 2) for v in fl[k+1:k+4]))
    plochy = {j: np.array(sorted(v)) for j, v in plochy.items()}
    frames = []
    for i, (q, rt) in enumerate(zip(d['q'], d['rt'])):
        svet = P.fk(q, rt, np.array(data['P']), np.array(data['E']))
        fl = []
        for j, pts in plochy.items():
            R, t = svet[j]
            z = (pts @ R.T + t)[:, 2]
            for bod, vyska in zip(pts, z):
                dotyk = d['flags'][i] & (1 if j == 7 else 2) if schody else vyska < 8
                if dotyk and vyska < z.min() + 3:
                    fl += [j, *map(float, bod)]
        if schody:
            for j, bit, x in [(10, 4, 146), (20, 8, -146)]:
                if d['flags'][i] & bit:
                    fl.extend([j, x, -12, 193])
        frames.append(dict(q=q, rt=rt, fl=fl))
    r = statika(frames)
    ff = np.array([x['ff'] or [0] * 22 for x in r], dtype=float)
    ff[:, [11, 21]] = 0
    return dict(data, frames=frames, dopredny_moment=gaussian_filter1d(ff, 1.5, axis=0, mode='nearest')), r


def kvazistatika(klic, nazev, d, vypocet, poznamka):
    platne = np.array([p['tau'] is not None for p in vypocet])
    t = np.arange(len(platne)) / d['hz']
    tau = np.array([p['tau'] for p in vypocet if p['tau'] is not None])
    if not len(tau):
        return dict(id=klic, nazev=nazev, typ='statika', vzorky=0, delka_s=cislo(t[-1]), stav='bez dat',
                    maximum_pct=None, kriticka_osa=None, poznamka='Chybí rovnováha ve všech polohách.', osy=[])
    if not platne.all():
        poznamka += f' Bez rovnováhy v {int(sum(~platne))} z {len(t)} poloh, uvedeny pouze řešitelné.'
    o = prehled(klic, nazev, 'statika', t[platne], tau, np.zeros_like(tau), poznamka, neuspech=True)
    o['bez_opory'] = int(sum(~platne))
    return o


def navrh_opory(frames):
    """Výhradně statická studie. Potřebná poloha zábradlí se s oporou mění."""
    nove = []
    for frame in frames:
        fl = list(frame['fl'])
        for i in range(0, len(fl), 4):
            if fl[i] in (10, 20):
                # V místní ose Z předloktí je loket na 341 mm, dlaň na 193 mm.
                fl[i+3] += 40
        nove.append(dict(frame, fl=fl))
    vypocet = statika(nove)
    tau = [p['tau'] for p in vypocet if p['tau'] is not None]
    return dict(posun_mm=40, poloh=len(frames), bez_opory=len(frames)-len(tau),
                maximum_pct=cislo(100 * max(p['s50'] for p in vypocet if p['s50'] is not None), 2),
                loket_Nm=cislo(max(abs(v[j]) for v in tau for j in (10, 20))))


def podlaha(trasy, data, geo, cesta):
    jmena = {'vychozi': 'Stoj', 'tanec': 'Tanec', 'sed': 'Sed', 'chuze-power': 'Chůze · silnější kyčle',
             'chuze-r7': 'Chůze · R7', 'chuze-r6': 'Chůze · R6'}
    for klic, d in trasy.items():
        schody = klic.startswith('schody')
        podklad, vysledky = priprava(d, data, schody)
        if schody or klic == 'vychozi':
            nazev = f'Schody se zábradlím · {klic[-3:]} mm' if schody else jmena[klic]
            popis = ('Přepočet tíhy R17 a plánovaných opor chodidel a dlaní. Bez dynamiky zábradlí. '
                     'Starší pohyb má známé kolize.' if schody else 'Jediná poloha, bez setrvačných sil.')
            o = kvazistatika(klic, nazev, d, vysledky, popis)
            if schody:
                o['navrh_opory'] = navrh_opory(podklad['frames'])
            yield o
            continue
        if klic.startswith('otoceni'):
            _, uhel, smer = klic.split('-')
            nazev = f'Otočení {uhel}° ' + ('doleva' if smer == 'left' else 'doprava')
        else:
            nazev = jmena[klic]
        casy = np.arange(len(d['q'])) / d['hz']
        chybi = sum(f['ff'] is None for f in vysledky)
        poznamka = f'Bez statické předkorekce v {chybi} z {len(casy)} uzlů.' if chybi else ''
        if klic in ('chuze-r6', 'chuze-r7'):
            poznamka += ' Archivní krok se známými kolizemi.'
        o, _ = dynamika(klic, nazev, podklad, geo, casy, cesta, step_h=.01, doplnek=poznamka)
        yield o


def zvedani(data, geo, cesta):
    # Pro hmotnostní zátěž zachovat stejnou definici jako zved_rukama.py.
    # Břemeno je připojeno k těžišti předloktí přes bod sevření, čelist
    # posuzujeme samostatně, protože MuJoCo nemodeluje tření prstů.
    for vyska in (40, 80):
        for tezke in (False, True):
            oznaceni = str(vyska) + ('-tezke' if tezke else '')
            with gzip.open(POHYBY / f'zvedani-rukama-{oznaceni}.json.gz', 'rt', encoding='utf-8') as f:
                d = json.load(f)
            if tezke:
                faze = d['faze']
                a = faze.index('Sevření madla')
                b = len(faze) - faze[::-1].index('Otevření čelistí')
                d.update(q=d['q'][a:b], rt=d['rt'][a:b])
            podklad, _ = priprava(d, data)
            casy = np.arange(len(d['q'])) / d['hz']
            for nazev_rukou, ruce in [('obe', (10, 20)), ('prava', (20,))]:
                for gramy in ((500, 750, 1000, 1250, 1500) if tezke else (0, 150, 250)):
                    links = [list(v) for v in data['links']]
                    hmotnost = gramy / (1000 * len(ruce))
                    for j in ruce:
                        m, *c = links[j]
                        bod = np.array([160 if j == 10 else -160, -13, 215])
                        links[j] = [m + hmotnost, *((m * np.array(c) + hmotnost * bod) / (m + hmotnost))]
                    klic = f'zvedani-{vyska}-{gramy}-{nazev_rukou}'
                    nazev = f'Zdvih {gramy} g · {vyska} mm · ' + ('obě ruce' if len(ruce) == 2 else 'pravá ruka')
                    popis = 'Od sevření po otevření.' if tezke else 'Celý cyklus, stálá přidaná hmotnost.'
                    o, _ = dynamika(klic, nazev, dict(podklad, links=links), geo, casy, cesta,
                                    step_h=.01, doplnek=popis)
                    o.update(madlo_mm=vyska, bremeno_g=gramy, ruce=len(ruce))
                    # Pouze pro třecí držení ve dvou kontaktech na každé ruce.
                    pritlak = hmotnost * 9.80665 / (2 * .5)
                    moment = pritlak * .045
                    o['uchop_pct'] = cislo(moment / P.LIM[11] * 100, 1)
                    o['poznamka'] += f" Samotné sevření třením vyžaduje {o['uchop_pct']} % meze XL330."
                    if moment > P.LIM[11]:
                        o['stav'] = 'přetížení'
                        o['poznamka'] += ' Vyžaduje tvarové zachycení madla nebo nižší zátěž.'
                    yield o

def uprava_chuze(trasy, data, geo, cesta=None):
    d = trasy['chuze-power']
    v, _ = priprava(d, data)
    for koef in (.95, .9, .8, 1.05):
        casy = np.arange(len(d['q'])) / (d['hz'] * koef)
        pct = round(100 * koef)
        o, _ = dynamika(f'chuze-power-{pct}', f'Chůze · tempo {pct} %', v, geo, casy, cesta, step_h=.01,
                        doplnek='Změna časování povelů při stejné dráze a výchozí statické předkorekci.')
        o['tempo_pct'] = pct
        yield o

def pady(trasy, data):
    """Stejné vychýlení jako pevnost/pad.py, jeden model pro všechny směry."""
    sys.path.insert(0, str(K/'pevnost'))
    import pad
    start = trasy['chuze-power']
    rot, t = P.rt2T(start['rt'][0])
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, np.ascontiguousarray(rot).reshape(-1))
    smery = {'dopředu': [-2.5, 0, 0], 'dozadu': [2.5, 0, 0], 'vlevo': [0, 2.5, 0], 'vpravo': [0, -2.5, 0]}
    for sr in [None, .025]:
        m = mujoco.MjModel.from_xml_string(pad.model(data, sr))
        for index, (smer, rychlost) in enumerate(smery.items()):
            d = mujoco.MjData(m)
            d.qpos[:3] = (t + np.array([0, 0, 1])) * .001
            d.qpos[3:7] = quat
            d.ctrl[:] = d.qpos[7:29] = np.radians(start['q'][0])
            mujoco.mj_forward(m, d)
            mujoco.mj_step(m, d, nstep=800)
            d.qvel[3:6] = rychlost
            z = Zaznam(2.5, False)
            for i in range(2500):
                mujoco.mj_step(m, d)
                z(i * .001, m, d)
            sily = z.zpracuj(None, None)
            doba = 25 if sr else 4
            o = prehled(f'pad-{index}-{doba}', f'Pád {smer} · {doba} ms', 'ráz', z.t, z.tau, z.omega,
                        'Mimořádný stav. Přibližné kvádry článků, pohony drží polohu. Rázové špičky sil při 100 Hz mohou chybět.',
                        sily=sily, zadani=z.pozadavek, neuspech=True)
            print(o['id'], o['maximum_pct'], flush=True)
            yield o


def uprava_otocky(trasy, data, geo, cesta=None):
    for klic in ('otoceni-90-left', 'otoceni-180-right'):
        d = trasy[klic]
        v, _ = priprava(d, data)
        for koef in (.85, 1.1):
            casy = np.arange(len(d['q'])) / (d['hz'] * koef)
            pct = round(100 * koef)
            nazev = 'Otočení 90° doleva' if klic.endswith('left') else 'Otočení 180° doprava'
            o, _ = dynamika(f'{klic}-{pct}', f'{nazev} · tempo {pct} %', v, geo, casy, cesta, step_h=.01,
                            doplnek='Změna časování povelů při stejné dráze a výchozí statické předkorekci.')
            o['tempo_pct'] = pct
            yield o

def navrh_chuze(d, podklad, pct):
    # Polovina součtu zrcadlových úhlů kyčlí je antisymetrická složka kroku.
    # Opačná změna kotníku udržuje původní sklon chodidla v povelu.
    q = np.array(d['q'])
    delta = np.radians((q[:, 4] + q[:, 14]) / 2) * (pct / 100)
    ff = podklad['dopredny_moment'].copy()
    ff[:, [4, 14]] += 45 * delta[:, None]
    ff[:, [6, 16]] -= 45 * delta[:, None]
    return dict(podklad, dopredny_moment=ff), delta


def korekce_chuze(trasy, data, geo, cesta=None):
    """Prodloužení kroku změnou předkorekce, původní cílová dráha trupu se nemění."""
    d = trasy['chuze-power']
    v, _ = priprava(d, data)
    casy = np.arange(len(d['q'])) / d['hz']
    for pct in (8, 12, 16, 5):
        uprava, delta = navrh_chuze(d, v, pct)
        o, _ = dynamika(f'chuze-korekce-{pct}', f'Chůze · korekce kroku +{pct} %',
                        uprava, geo, casy, cesta, step_h=.01,
                        doplnek='Korekce úhlu obou kyčlí a kotníků v povelu. Dráha trupu i čas zůstávají původní. Bez nové kontroly kolizí.')
        o['korekce_kroku_pct'] = pct
        o['zmena_max_deg'] = cislo(np.max(np.abs(np.degrees(delta))), 3)
        yield o


def export_korekci(trasy, data, geo):
    """Uzly pro reprodukci přesného vstupu simulace, časová interpolace lineární."""
    model = mujoco.MjModel.from_xml_string(P.mj_xml(data['P'], data['E'], data['links'], step_h=.01, G=geo))
    kp = model.actuator_gainprm[:, 0]
    if not np.all(kp[[4, 6, 14, 16]] == 45):
        raise ValueError('Tuhost regulátoru se od návrhu změnila.')
    profily = []
    for zdroj, varianty in [('chuze-power', [(100, 8), (100, 12)]), ('otoceni-180-right', [(110, 0)])]:
        d = trasy[zdroj]
        v, _ = priprava(d, data)
        q = np.array(d['q'])
        for tempo, pct in varianty:
            id = f'chuze-korekce-{pct}' if pct else f'{zdroj}-{tempo}'
            ff = (navrh_chuze(d, v, pct)[0] if pct else v)['dopredny_moment']
            casy = np.arange(len(q)) / (d['hz'] * (tempo / 100))
            povel = np.radians(q) + ff / kp
            profily.append(dict(id=id, zdroj=zdroj, casy_s=casy.tolist(), q_deg=d['q'], rt=d['rt'],
                                dopredny_moment_Nm=ff.tolist(), povel_deg=np.degrees(povel).tolist(),
                                tempo_pct=tempo, korekce_kroku_pct=pct))
    uloz(VYSTUP/'korekce.json', dict(
        revize='R18', model='R17', osy=P.JN, kp_Nm_rad=kp.tolist(), profily=profily,
        upozorneni='Návrh pouze pro simulaci. Saturace pohonů přetrvává. Bez nové kontroly kolizí, '
                   'teploty a zkoušky na prototypu. Nepoužívat jako příkazy skutečnému stroji.',
        metoda='q_deg a rt jsou původní cíle. povel_deg zahrnuje předkorekci včetně tíhy. '
               'Interpolace lineární mezi casy_s, ustálení 1 s před začátkem a 3 s po konci.'))


def zkousky_schodu(data, geo):
    for vyska, d in data.items():
        pozice = dict(hz=P.HZ, q=[p['q'] for p in d['frames']])
        o = kvazistatika(f'statika-{vyska}', f'Statika přelezu · {vyska} mm', pozice, d['frames'],
                        'Předepsané opory při tření 0,50. Čas odpovídá referenční dráze.')
        o['statika_pct'] = {k: cislo(max(p[k] for p in d['frames'] if p[k] is not None) * 100, 2)
                            for k in ('s50', 's40', 's30')}
        o['bez_opory_mu'] = {k: sum(p[k] is None for p in d['frames']) for k in ('s50', 's40', 's30')}
        yield o
    casy = T.casova_osa(40, 'běžný')
    for jmeno, (vyska, parametry) in list(T.ZATEZ.items())[1:]:
        suffix = {'tření 0,35': 'treni', 'hmotnost +10 %': 'hmotnost', 'serva 85 %': 'serva',
                  'o 5 mm blíž': 'blize'}.get(jmeno, str(vyska))
        o, _ = dynamika('prelez-40-' + suffix, 'Přelez 40 s · ' + jmeno, data[vyska], geo, casy, None,
                        step_h=vyska, **parametry)
        yield o


def vstavani(data):
    sys.path.insert(0, str(K/'pevnost'))
    import vstavani as V
    for i, radek in enumerate(cti(UKOLY/'vstavani.json')):
        if not radek['mozna']:
            continue
        dalsi = list(V.SHIN.items()) if 'holeně' in radek['dotyky'] else [
            (j, p) for j, body in V.SOLE.items() for p in body]
        body = list(V.PALM.items()) + dalsi
        fl = [c for j, bod in body for c in [j, *bod]]
        rt, _, _ = V.koren(data, radek['q'], body)
        frames = [dict(q=radek['q'], rt=rt, fl=fl)]
        yield kvazistatika('vstavani-' + str(i), 'Vstávání · ' + radek['faze'], {'hz': 1},
                           statika(frames), 'Poloha s hmotnostmi R17. Přechody mezi polohami nejsou zadány.')


def srovnani(prehledy, trasy):
    # Rozhodne-li shodná mez na více osách, zobrazit tu s delším omezením.
    for o in prehledy:
        if o.get('pad_s') is not None:
            o['poznamka'] = o['poznamka'].replace('Ztráta opory v', 'Odchylka nad 60 mm v').replace('další průběh vynechán', 'osy poté nehodnoceny')
        if 'uchop_pct' in o:
            o['moment_pritlak_Nm'] = cislo(o['bremeno_g'] / (1000 * o['ruce']) * 9.80665 * .045)
        if not o['osy']:
            continue
        nej = max(o['osy'], key=lambda a: (a['vyuziti_pct'], a.get('omezeni_pct', 0)))
        o['kriticka_osa'] = nej['nazev']
        if o['id'] == 'otoceni-360-right':
            o['poznamka'] += (' Průhyb při otočení doprava je těsně nad mezí rámu. '
                             'Pro další zkoušku je vhodnější levá varianta. Zatím žádná z obou nesplnila podmínky dokončení.')
        if o['id'].startswith('schody-'):
            o['snizeni_momentu_pct'] = {
                str(a['id']): cislo(100 * (1 - 100 / a['vyuziti_pct']), 2)
                for a in o['osy'] if a['vyuziti_pct'] > 100}
            navrh = max(o['snizeni_momentu_pct'].values(), default=0)
            if navrh:
                o['poznamka'] += (f" Pro mez {nej['limit_Nm']} N·m je třeba snížit špičku loktů "
                                  f"alespoň o {navrh:.2f} % před rezervou.").replace('.', ',', 2)
                if any(a['vyuziti_pct'] > 100 for a in o['osy'] if a['id'] in (8, 18)):
                    o['poznamka'] += ' Mez překročila i obě ramena.'
            if 'navrh_opory' in o:
                z = o['navrh_opory']
                vysledek = str(z['maximum_pct']).replace('.', ',')
                o['poznamka'] += (f" Posun opory rukou o {z['posun_mm']} mm k loktům dává ve statice nejvýše "
                                  f"{vysledek} %. Vyžaduje novou opěrku, přizpůsobení zábradlí a kontrolu kolizí.")
    poradi = ['prelez-40', 'prelez-190', 'vychozi', 'tanec', 'sed']
    prehledy = sorted(prehledy, key=lambda a: (poradi.index(a['id']) if a['id'] in poradi else len(poradi), a['id']))
    archiv = cti(R17/'tempo-schodu.json')['zkousky']
    pokusy = [dict(delka_s=p['delka_s'], varianta=k, dokoncil=d['dokoncil'],
                   pad_s=d['pad_s'], na_mezi_pct=cislo(d['na_mezi'] * 100, 2))
              for p in archiv for k, d in p['varianty'].items()]
    return dict(revize='R17', navrh='R18', hmotnost_kg=cislo(sum(l[0] for l in P.M['LINKS'])),
                mujoco=mujoco.__version__, model_sha256=otisk(T.MODEL),
                trasy_sha256=otisk(trasy), profily=prehledy, zkousky_archiv=pokusy,
                metoda=[
                    'MuJoCo 4.0.1, krok 1 ms, 22 os a 24 serv. Výstupní moment a otáčky jsou ze stejného kroku. Síly v kloubech se vzorkují při 100 Hz.',
                    'Využití je maximum poměru dodaného momentu k pracovní mezi osy. V motorickém směru platí nižší z pracovní meze a lineární charakteristiky momentu při dané rychlosti. RMS je efektivní moment za sledovaný úsek.',
                    'STS3250-C002 při 12 V má podle dodavatele jmenovitě 16 kgf·cm, STS3215-C018 10 kgf·cm. Převod 1 kgf·cm = 0,0980665 N·m. U páru bočních kyčlí nese jedno servo až 70 % zatížení. XL330 při 5 V má projektovou mez 0,104 N·m, pětinu blokovacího momentu.',
                    'Saturace je omezení požadavku regulátoru. Při dosažení meze zobrazená špička určuje dodaný moment, skutečná potřeba pro přesné sledování dráhy může být vyšší. Požadavek PD před omezením je diagnostika regulace.',
                    'Podíl času na mezi zahrnuje i 3 sekundy ustálení po posledním povelu. Sleduje nejméně jednu osu kromě čelistí nad 99,9 % pevné pracovní meze. Údaje jednotlivých os jsou pouze za pohyb do první odchylky přes 60 mm. U shody maxim rozhoduje delší omezení regulátoru.',
                    'Zdvih se posuzuje ve dvou krocích. Zatížení působí u čelistí na předloktí. Pro držení pouze třením dopočítáváme moment přítlaku z hmotnosti, dvou ploch na ruku, μ = 0,5 a ramene 45 mm. Podíl úchopu je v poznámce a může překročit 100 % i při nižší špičce pohonu.',
                ],
                omezeni=[
                    'Výsledky patří výchozí R17 bez batohu a s tuhými rámy. Měření momentových křivek, teploty, napětí a únavové zkoušky chybí. Rychlost velkého serva převzata z listu řady STS3250, ověřit na C002.',
                    'Přelez a podlaha používají zjednodušené kontakty. U archivních schodů a vstávání jsou hodnocené jen statické polohy. Pohyb na zábradlí vyžaduje samostatný dynamický model a kontrolu kolizí.',
                    'Při odchylce nad 60 mm se vyhodnocení os ukončí. Souhrnná koncová odchylka a podíl pohonů na mezi popisují celý pokus. Neúspěšný pokus ani dokončená simulace nedokládají bezpečnost na skutečném stroji. Blokovací moment nelze použít jako trvalý pracovní.',
                    'Pokusy s jinými délkami přelezu v příloze zkousky_archiv jsou převzaté z protokolu R17. U sevření nejsou zahrnuty rázy ani nerovnoměrné rozdělení mezi rukama. Pád vyžaduje oddělené hodnocení rázu.',
                ],
                opravy=[
                    'Přepočet používá aktuální hmotnosti a trajektorie R17. U přelezu byly znovu spočteny synchronní průběhy pro 40 a 190 s.',
                    'Výsledek zvedání nyní zohledňuje samostatné omezení čelistí. Při čistě třecím držení vychází mez před rezervou 236 g na ruku. Vyšší zátěže vyžadují prokázaný tvarový zámek.',
                    'Ověřeny návrhy s předkorekcí chůze o 8 a 12 % a s tempem 110 % u otočení 180° doprava. Přesné vstupy simulace jsou v korekce.json. Nadále vyžadují kontrolu zatížení a kolizí.',
                    'Pro zatížení rámu se zaznamenává prostorová síla i čistý moment v ose kloubu a ohyb. Poměr saturace se vyhodnocuje i před omezením regulátoru.',
                ], zdroje=ZDROJE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trasy', type=Path)
    parser.add_argument('--sily', type=Path)
    args = parser.parse_args()
    trasy = cti(args.trasy)
    vysledky, geo = prelez(args.sily)
    data = T.DATA[210]
    vysledky.extend(podlaha(trasy, data, geo, args.sily))
    vysledky.extend(zvedani(data, geo, args.sily))
    vysledky.extend(uprava_chuze(trasy, data, geo, args.sily))
    vysledky.extend(korekce_chuze(trasy, data, geo, args.sily))
    vysledky.extend(uprava_otocky(trasy, data, geo, args.sily))
    export_korekci(trasy, data, geo)
    vysledky.extend(vstavani(data))
    vysledky.extend(pady(trasy, data))
    vysledky.extend(zkousky_schodu(T.DATA, geo))
    uloz(VYSTUP/'serva.json', srovnani(vysledky, args.trasy))


if __name__ == '__main__':
    main()
