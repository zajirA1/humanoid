"""R18: průřezy vydaných STL, obálka sil a přepočet průhybu řetězců.

Z kořene repozitáře s NumPy a Shapely >= 2.1:
  python -X utf8 kontrola/audit_plastu.py --sily ADRESAR_NPZ --prsty
Vstupní NPZ vzniká v auditu serv. Bez něj se počítá jen obálka uložených
složek sil a momentů. Zpřesnění průhybu vyžaduje současné síly všech úchytů.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'kontrola/pevnost'))
import kriteria as K
import retezec as R

UK = ROOT / 'zdroj/pevnost/ukoly'
TISK = ROOT / 'web/app/tisk/pevnost'
AUDIT = ROOT / 'zdroj/audit'
DATA = ROOT / 'kontrola/data'
MODEL = json.loads((DATA / 'model.json').read_bytes())
JMENA = MODEL['JN']
OSY = np.array(MODEL['AX'])
BODY = np.array(MODEL['P'])
STL = np.dtype([('normal', '<f4', (3,)), ('xyz', '<f4', (3, 3)), ('flags', '<u2')])
SLUPKA = 1.2  # minimum krycích vrstev 3MF, v řezu izotropní aproximace
VYPLN = 0.4


def nacti(nazev):
    return json.loads((UK / (nazev + '.json')).read_bytes())


def nacti_stl(dil):
    data = (TISK / dil['stl']).read_bytes()
    if hashlib.sha256(data).hexdigest() != dil['sha256'][dil['stl']]:
        raise ValueError(f"Neshoda STL a katalogu {dil['id']}")
    return np.frombuffer(data, dtype=STL, offset=84)['xyz'].astype(float)


def rez(tri, z):
    """Průsečnice uzavřené STL s horizontální rovinou v milimetrech."""
    horni = tri[:, :, 2] > z
    hit = horni.any(1) & ~horni.all(1)
    hrany = tri[hit][:, [[0, 1], [1, 2], [2, 0]]]
    hrany = hrany[(hrany[:, :, 0, 2] > z) != (hrany[:, :, 1, 2] > z)]
    # Orientace hrany podle výšky dává sdíleným vrcholům stejnou reprezentaci.
    a, b = hrany[:, 0], hrany[:, 1]
    smer = (a[:, 2] > b[:, 2])[:, None]
    od, do = np.where(smer, b, a), np.where(smer, a, b)
    body = od[:, :2] + (do[:, :2] - od[:, :2]) * (z - od[:, 2:]) / (do[:, 2:] - od[:, 2:])
    usecky = sh.multilinestrings(body.reshape(-1, 2, 2))
    tvar = sh.build_area(usecky)
    if tvar.is_empty or not tvar.is_valid or abs(tvar.length - usecky.length) > 0.01:
        raise ValueError(f'Otevřený řez v z = {z:.5f} mm')
    return tvar


def momenty(tvar):
    """Greenova věta: A, ∫x, ∫y, ∫x², ∫y² a ∫xy včetně všech děr."""
    soucet = np.zeros(6)
    for polygon in sh.get_parts(sh.orient_polygons(tvar)):
        for hranice in sh.get_rings(polygon):
            body = sh.get_coordinates(hranice)
            x, y = body[:-1].T
            u, v = body[1:].T
            w = x * v - y * u
            soucet += [
                w.sum() / 2,
                w @ (x + u) / 6, w @ (y + v) / 6,
                w @ (x*x + x*u + u*u) / 12,
                w @ (y*y + y*v + v*v) / 12,
                w @ (2*x*y + x*v + u*y + 2*u*v) / 24,
            ]
    return soucet


def prurez(tvar, z, vypln=VYPLN):
    """Lineární normálové napětí v krajních vláknech nesymetrického průřezu."""
    jadro = tvar.buffer(-SLUPKA, quad_segs=5)
    A, sx, sy, xx, yy, xy = momenty(tvar) - (1 - vypln) * momenty(jadro)
    x, y = sx / A, sy / A
    I = np.array([[yy - A*y*y, A*x*y - xy], [A*x*y - xy, xx - A*x*x]])
    # σ = Fz / A + [y, -x] I^-1 [Mx, My]. Extrém je na konvexním obalu.
    okraj = sh.get_coordinates(tvar.convex_hull)[:-1] - [x, y]
    B = np.column_stack((okraj[:, 1], -okraj[:, 0])) @ np.linalg.inv(I)
    W = 1 / np.linalg.norm(B, axis=1).max()
    return dict(z=z, A=A, W=W, stred=np.array([x, y, z]), B=B, plna=tvar.area)


def prurezy(tri, link, geometrie):
    """Volná rozpětí mezi komponentami. Kryty serv a šrouby přenášejí sílu
    uvnitř svého rozsahu, takže řez pouhým plastem v těchto místech je chybný.
    """
    typ = link - 10 if link >= 12 else link
    hranice = {1: 608, 7: 0, 10: 215, 11: 215}
    konec = hranice[typ] if typ in hranice else BODY[link + 1, 2]
    lo, hi = sorted((BODY[link, 2], konec))
    lo = max(lo, tri[:, :, 2].min()) + 1
    hi = min(hi, tri[:, :, 2].max()) - 1
    zakaz = []
    for it in geometrie:
        if it['link'] != link or it['frame'] or it['kind'] != 'cad' or 'index' in it['key']:
            continue
        z = np.asarray(it['v'])[2::3]
        zakaz.append((z.min() - 1, z.max() + 1))
    for z in np.linspace(lo, hi, int(np.ceil(hi-lo)) + 1):
        z += 0.000173
        if not any(a <= z <= b for a, b in zakaz):
            yield prurez(rez(tri, z), z)


def matice(rezy, bod, osa):
    """Součinitele napětí na 1 N a 1 N·m (Nm převádíme na Nmm)."""
    radky, ukazatele = [], []
    for i, r in enumerate(rezy):
        B = np.column_stack((r['B'], np.zeros(len(r['B']))))
        sila = np.cross(B, bod - r['stred'])
        sila[:, 2] += 1 / r['A']
        axial = B @ osa
        ohyb = np.linalg.norm(B - np.outer(axial, osa), axis=1)
        radky.append(np.column_stack((np.linalg.norm(sila, axis=1), 1000*ohyb, 1000*abs(axial))))
        ukazatele.extend([i] * len(B))
    return np.vstack(radky), np.array(ukazatele)


def zaokrouhli(x):
    return round(float(x), 5)


def vyhodnot(rezy, bod, osa, zatizeni):
    """Maxima nezávislých složek F, Mb, Mx se mohou sejít v různých časech."""
    koef, index = matice(rezy, bod, osa)
    napeti = np.array([s['sily'] for s in zatizeni]) @ koef.T
    vystup = []
    for sila, sigma in zip(zatizeni, napeti):
        i = int(np.argmax(sigma))
        r = rezy[index[i]]
        vystup.append(dict(id=sila['id'], peakMpa=zaokrouhli(sigma[i]),
                           limitMpa=zaokrouhli(sila['mez']), ratio=zaokrouhli(sigma[i] / sila['mez']),
                           torqueNm=zaokrouhli(np.linalg.norm(sila['sily'][1:])),
                           forceN=zaokrouhli(sila['sily'][0]), zMm=zaokrouhli(r['z']),
                           sectionMm2=zaokrouhli(r['A']), modulusMm3=zaokrouhli(r['W'])))
    return vystup


def profily(serva):
    """Primární nové simulace, doplněné historické (včetně neúspěšných pokusů)."""
    zaznamy = {}
    for profil in serva['profily']:
        if profil['typ'] != 'MuJoCo':
            continue
        osy = sorted(profil['osy'], key=lambda x: x['id'])
        if len(osy) == 22 and all(a.get(k) is not None for a in osy for k in ('F', 'Mb', 'Mx')):
            zaznamy[profil['id']] = (profil['nazev'], osy, 'R17')
    for u, data in nacti('obalka-etapa7')['ukoly'].items():
        if u.startswith('zved_rukama_'):
            continue
        nazev = {'chuze': 'Chůze', 'prelez': 'Přelez 210 mm', 'sed': 'Sed', 'otoceni': 'Otočení',
                 'zved_0': 'Zvedání naprázdno', 'zved_1500': 'Zvedání 1 500 g (model břemene)'}[u]
        zaznamy['e7-' + u] = (nazev + ' · etapa 7', [data['klouby'][j] for j in JMENA], 'etapa 7')
    for u, data in nacti('zved-rukama')['vysledky'].items():
        typ = 'pravá ruka' if u.endswith('_P') else 'obě ruce'
        nazev = f"Zvedání z {u.split('_')[0]} mm · {data['brem_g']:g} g · {typ} · etapa 7"
        if data['pad_s'] is not None:
            nazev += ' (do pádu)'
        zaznamy['e7-' + u] = (nazev, [data['klouby'][j] for j in JMENA], 'etapa 7')
    pomer = nacti('obalka-etapa7')['pomer_hmotnosti']
    for i, data in enumerate(nacti('vstavani')):
        osy = [{k: data['klouby'][j][k]*pomer for k in ('F', 'Mb', 'Mx')} for j in JMENA]
        zaznamy[f'vstat-{i}'] = ('Vstávání · ' + data['faze'], osy, 'R16 × poměr hmotností')
    return zaznamy


def sila_osy(profil, osa):
    return np.array([profil[osa][x] for x in ('F', 'Mb', 'Mx')])


BLOK = {0: K.STALL_XL330, 2: K.STALL_DVOJICE, 3: K.STALL_3250, 4: K.STALL_3250,
        5: K.STALL_3250, 6: K.STALL_3215, 7: K.STALL_3215, 8: K.STALL_3215, 9: K.STALL_3215, 10: 0}


def zateze(link, zaznamy, stara, mez, mezni, zdvihy):
    """Konce článků bez dalšího sériového kloubu berou reakci na vlastní ose."""
    typ = link - 10 if link >= 12 else link
    j = link if typ in (1, 7, 10, 11) else link + 1
    sily = []
    for id_, (_, osy, _) in zaznamy.items():
        slozky = sila_osy(osy, j)
        if typ == 11:
            # MuJoCo zde neřeší kontakt čelistí. Na jednu z obou ploch
            # předmětu připadá polovina tíhy v ruce, přítlak odpovídá μ = 0,5.
            if id_ in zdvihy and link-1 in zdvihy[id_]:
                kg, _ = zdvihy[id_][link-1]
                pritlak = kg * 9.80665 / (2 * .5)
                dostupny = min(pritlak, .104 / .045)
                sila = np.hypot(dostupny, .5 * dostupny)
                sily.append(dict(id=id_, sily=np.array([sila, 0, 0])*K.FAKTOR_PROVOZ,
                                 mez=mez, requiredGripNm=pritlak*.045, gripNm=dostupny*.045))
            continue
        sily.append(dict(id=id_, sily=K.FAKTOR_PROVOZ * slozky, mez=mez))
    if typ == 11:
        for id_, moment, faktor, limit in [('stisk', .104, K.FAKTOR_PROVOZ, mez), ('blok', K.STALL_XL330, 1, mezni)]:
            sily.append(dict(id=id_, sily=np.array([moment/.045, 0, 0])*faktor, mez=limit))
    elif typ == 1:
        sily.append(dict(id='temeno', sily=np.array([30., 0, 0]), mez=mezni))
    else:
        z = next(iter(stara['zatizeni'].values()))
        stall = BLOK[typ]
        dalsi = {2: K.STALL_3250, 9: K.STALL_XL330}.get(typ, z.get('Mb_mezni', 0))
        f, mb, mx = np.max([s['sily'] for s in sily] + [K.FAKTOR_PROVOZ * np.array([z['F'],z['Mb'],z['Mx']])], axis=0)
        sily.append(dict(id='blok', sily=np.array([f, max(mb, dalsi), max(mx, stall)]), mez=mezni))
    return j, sily


def profil_mkp(overeni):
    """Nové vyhodnocení všech čtyř původních pevnostních podmínek nad uloženými výsledky."""
    h = overeni['hodnoty']
    return [dict(id=k, peakMpa=zaokrouhli(h[k]), limitMpa=zaokrouhli(K.MEZE[m]),
                 ratio=zaokrouhli(h[k] / K.MEZE[m]), torqueNm=None)
            for k, m in [('provoz_vm', 'provoz_vm'), ('provoz_napric', 'provoz_z'),
                         ('mezni_vm', 'mezni_vm'), ('mezni_napric', 'mezni_z')]]


def soubezne(rezy, j, link, zaznamy, mez):
    """Normálové napětí ze současných vektorů reakcí místo nezávislých maxim.

    Vnitřní síla je uvedena k těžišti celého robota. Posuneme moment nejprve
    k počátku článku, poté v lokálních osách k těžišti každého řezu.
    """
    vysledky = {}
    if not zaznamy or link in (11, 21):
        return vysledky
    koef = []
    kde = []
    for r in rezy:
        B = np.column_stack((r['B'], np.zeros(len(r['B']))))
        sila = np.cross(B, -r['stred'])
        sila[:, 2] += 1 / r['A']
        koef.append(np.hstack((sila, 1000*B)))
        kde.extend([r['z']] * len(B))
    matice = np.vstack(koef).T
    # Mezní zkouška v každém čase zachová síly a ohyb, nahradí moment
    # v ose nejhorším znaménkem blokování jednoho pohonu (u kyčle páru).
    typ = link - 10 if link >= 12 else link
    moment = BLOK.get(typ, 0) if typ != 7 else 0
    axial = OSY[j] @ matice[3:]
    for nazev, d in zaznamy.items():
        R_ = d['mat'][:, link].reshape(-1, 3, 3)
        w = d['int'][:, j]
        F = w[:, 3:]
        M = w[:, :3] + np.cross(d['c'] - d['pos'][:, link], F)
        lokal = np.hstack([np.einsum('nji,nj->ni', R_, v) for v in (F, M)])
        # Dávky kvůli paměti u dlouhého přelezu.
        nej, cas, z = -1, 0, 0
        blok, cas_blok = 0, 0
        for start in range(0, len(lokal), 256):
            usek = lokal[start:start+256]
            sigma = usek @ matice
            hodnoty = np.abs(sigma)
            if moment:
                sigma -= np.outer(usek[:, 3:] @ OSY[j], axial)
                mezni = np.abs(sigma) * K.FAKTOR_PROVOZ + moment * np.abs(axial)
                a, b = np.unravel_index(mezni.argmax(), mezni.shape)
                if mezni[a, b] > blok:
                    blok, cas_blok = mezni[a, b], d['t'][start+a]
            t, k = np.unravel_index(hodnoty.argmax(), hodnoty.shape)
            if hodnoty[t, k] > nej:
                nej, cas, z = hodnoty[t, k], d['t'][start+t], kde[k]
        sigma = K.FAKTOR_PROVOZ * nej
        vysledky[nazev] = dict(simultaneousMpa=zaokrouhli(sigma), simultaneousRatio=zaokrouhli(sigma/mez),
                               timeS=zaokrouhli(cas), simultaneousZMm=zaokrouhli(z))
        if moment:
            vysledky[nazev].update(stallMpa=zaokrouhli(blok), stallTimeS=zaokrouhli(cas_blok),
                                    stallRatio=zaokrouhli(blok/(mez*K.REZERVA_PROVOZ/K.REZERVA_MEZNI)))
    return vysledky


def zesileni(tri, rezy, bod, osa, stavy, nej):
    """Citlivost na lokální změnu výplně v pásu širokém 20 mm v sestavě."""
    z = nej['zMm']
    lo, hi = max(tri[:, :, 2].min(), z - 10), min(tri[:, :, 2].max(), z + 10)
    silne = [prurez(rez(tri, r['z']), r['z'], .8) if lo <= r['z'] <= hi else r for r in rezy]
    nove = vyhodnot(silne, bod, osa, stavy)
    krit = max(nove, key=lambda x: x['ratio'])
    # Integrál po 0,5 mm přes celou zónu včetně okolí šroubů a patek.
    n = int(np.ceil((hi - lo) / .5))
    vzorky = lo + (np.arange(n) + .5) * (hi - lo) / n
    objem = sum(rez(tri, h + 1.73e-5).buffer(-SLUPKA, quad_segs=5).area for h in vzorky) * (hi - lo) / n
    pridano = objem * (.8 - VYPLN) * .00127
    porovnani = next(v for v in nove if v['id'] == nej['id'])
    return dict(fromZmm=zaokrouhli(lo), toZmm=zaokrouhli(hi), oldMpa=nej['peakMpa'],
                newMpa=porovnani['peakMpa'], addedG=zaokrouhli(pridano), ratio=krit['ratio'],
                profile=krit['id'], originalProfile=nej['id'], oldRatio=nej['ratio'])


def dil(d, tri, zaznamy, overeni, geometrie, casove, pady, zdvihy):
    link = d['clanek']
    typ = link - 10 if 12 <= link <= 21 else link
    hlavni = dict(id=d['id'], name=d['nazev'], side=d['strana'], material='PETG',
                   sectionMm2=None, modulusMm3=None, stl=d['stl'])
    loads = profil_mkp(overeni) if overeni else []
    poznamky = []
    if typ == 22:
        poznamky.append('MKP společné skříně včetně obou desek. Upevnění ramene ve stavu A překračuje 0,5° při obálce zatížení.')
        hlavni.update(rotationDeg=zaokrouhli(overeni['hodnoty']['natoceni_deg']), rotationLimitDeg=K.MEZE['natoceni_deg'])
    else:
        sila = 'z' if d['osa_tisku'] == 'z' else 'vm'
        j, z = zateze(link, zaznamy, overeni, K.MEZE['provoz_' + sila], K.MEZE['mezni_' + sila], zdvihy)
        bod = BODY[j].copy()
        if typ == 1:
            poznamky.append('Temeno zvlášť pro původní mezní zkoušku 30 N.')
        if typ == 10:
            # Pro celé předloktí přikládá MKP obálku síly lokte v místě dlaně.
            bod[:] = [(146 if link == 10 else -146), -12, 205]
            for stav in z:
                stav['sily'][1:] = 0
        if typ == 11:
            bod[:] = [(160 if link == 11 else -160), -13, 215]
            poznamky.append('Prototyp R18 tisknout naležato, osa +Y vzhůru. Rameno stisku XL330 45 mm. Spoj u šroubů a tření ověřit na vzorku.')
        rezy = list(prurezy(tri, link, geometrie))
        if not rezy:
            raise ValueError(f'Chybí volný řez rámu {link}')
        for s in z:
            if s['id'] == 'temeno':
                loads.extend(vyhodnot(rezy, np.array([1., 0., 608.]), OSY[j], [s]))
        vypocet = vyhodnot(rezy, bod, OSY[j], [s for s in z if s['id'] != 'temeno'])
        if typ == 11:
            for v, stav in zip(vypocet, z):
                if 'gripNm' in stav:
                    v.update(torqueNm=zaokrouhli(stav['gripNm'] * K.FAKTOR_PROVOZ),
                             requiredGripNm=zaokrouhli(stav['requiredGripNm']),
                             gripExceeded=bool(stav['requiredGripNm'] > .104))
                else:
                    v['torqueNm'] = zaokrouhli(v['forceN'] * .045)
            poznamky.append('Zdvihy počítají jen přenositelnou sílu při μ = 0,5 a klidové tíze. Při větší zátěži může úchop proklouznout.')
        nej = max(vypocet, key=lambda x: x['ratio'])
        hlavni.update(sectionMm2=nej['sectionMm2'], modulusMm3=nej['modulusMm3'],
                      sectionZMm=nej['zMm'], sectionProfile=nej['id'], sectionCount=len(rezy))
        if pady and typ != 11:
            model = []
            for p in pady:
                f = sila_osy(sorted(p['osy'], key=lambda x: x['id']), j)
                if typ == 10:
                    f[1:] = 0  # stejná náhrada síly na dlani jako v provozu
                model.append(dict(id=p['id'], sily=f, mez=K.MEZE['mezni_' + sila]))
            vysl = vyhodnot(rezy, bod, OSY[j], model)
            hlavni['impacts'] = vysl
            v = max(vysl, key=lambda x: x['ratio'])
            nazev = next(p['nazev'] for p in pady if p['id'] == v['id'])
            poznamky.append(f"Mimo provozní tabulku vychází obálka rázů až {100*v['ratio']:.1f} % mezní hodnoty ({nazev}).")
        soubeh = soubezne(rezy, j, link, casove, K.MEZE['provoz_' + sila])
        for radek in vypocet:
            radek.update(soubeh.get(radek['id'], {}))
        if soubeh:
            jmeno = max(soubeh, key=lambda x: soubeh[x]['simultaneousRatio'])
            hlavni.update(soubeh[jmeno], simultaneousProfile=jmeno)
            if 'stallRatio' in soubeh[jmeno]:
                test = max(soubeh, key=lambda x: soubeh[x]['stallRatio'])
                v = soubeh[test]
                hlavni.update(stallRatio=v['stallRatio'], stallProfile=test,
                              stallMpa=v['stallMpa'], stallTimeS=v['stallTimeS'])
                poznamky.append(f"Blokování připojeného pohonu se současnými silami a ohybem dosáhlo v řezech až {100*v['stallRatio']:.1f} % mezní hodnoty.")
        if nej['ratio'] > .8:
            uprava = zesileni(tri, rezy, bod, OSY[j], [s for s in z if s['id'] != 'temeno'], nej)
            hlavni['reinforcement'] = uprava
            poznamky.append(f"Lokální výplň 80 % přidá asi {uprava['addedG']:.2f} g. Maximum obálky řezů "
                            f"{100 * nej['ratio']:.1f} % → {100 * uprava['ratio']:.1f} % meze.")
        if typ == 10:
            maximalni = nej['forceN'] / nej['ratio'] / K.FAKTOR_PROVOZ
            hlavni['palmLimitN'] = zaokrouhli(maximalni)
            poznamky.append(f"Odhad provozní meze síly na dlani {maximalni:.1f} N pro model bodového zatížení. Ověřit zkouškou opory.")
        if typ == 11:
            blok = next(s for s in vypocet if s['id'] == 'blok')
            pomer = blok['peakMpa'] / K.MEZE['mezni_z']
            hlavni['verticalRisk'] = dict(ratio=zaokrouhli(pomer),
                                          maxStallNm=zaokrouhli(K.STALL_XL330 / pomer))
            poznamky.append(f"Při zablokování by tisk nastojato dosáhl {100*pomer:.1f} % meze. "
                            f"Naležato vychází {100*blok['ratio']:.1f} %. Pracovní mez pohonu zůstává 0,104 N·m.")
        loads.extend(vypocet)
        if typ in (0, 2, 3, 4, 5):
            poznamky.append('Zvýšený moment při zablokování vyžaduje novou MKP úchytu.')
        if typ in (1, 7, 10):
            poznamky.append('Síly na vlastní ose jsou náhradou rozloženého zatížení koncového dílu.')
    krit = max(loads, key=lambda x: x['ratio'])
    hlavni.update(peakMpa=krit['peakMpa'], limitMpa=krit['limitMpa'], ratio=krit['ratio'],
                  profile=krit['id'], status='prekroceni' if krit['ratio'] > 1 else 'odhad',
                  note=' '.join(poznamky), loads=loads)
    return hlavni


def bremena(profil):
    if not profil.get('bremeno_g'):
        return {}
    ruce = (10, 20) if profil['ruce'] == 2 else (20,)
    kg = profil['bremeno_g'] / 1000 / len(ruce)
    return {j: (kg, [160 if j == 10 else -160, -13, 215]) for j in ruce}


def tisk_prstu(nazev, strana, v, f, zapis):
    """Prst leží podélně v XY. Tisková výška je původní osa +Y sestavy.
    Pravý odraz CAD má opačné pořadí trojúhelníků, srovnáme jejich normály.
    """
    import tisk_ramu as T
    etiketa = 'Pohyblivý prst ' + strana + ' · R18'
    soubor = TISK / (nazev + '-etapa9.3mf')
    p = v[:, [2, 0, 1]]
    p -= (p.min(0) + p.max(0)) / 2
    p += [T.DESKA / 2, T.DESKA / 2, -p[:, 2].min()]
    t = p[f]
    objem = np.einsum('ij,ij->', t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6
    if objem < 0:
        f = f[:, ::-1]
    hrany = f[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    if (len(np.unique(hrany, axis=0)) != len(hrany) or
            not np.all(np.unique(np.sort(hrany, axis=1), axis=0, return_counts=True)[1] == 2)):
        raise ValueError(f'Neuzavřený povrch nebo nekonzistentní normály {nazev}')
    if zapis:
        nastaveni = T.sablona()
        nastaveni.update(T.PROFIL)
        T.projekt_3mf(soubor, etiketa, 'Prototyp R18 · PETG · prst tisknout naležato, ověřit úchyt a stisk.',
                      p, f, nastaveni, etapa=9)
    return dict(project=soubor.name, printAxis='+Y', contactMm2=zaokrouhli(rez(t, .10001).area),
                heightMm=zaokrouhli(np.ptp(p[:, 2])), volumeMm3=zaokrouhli(abs(objem)),
                sha256=hashlib.sha256(soubor.read_bytes()).hexdigest())


def retezce(casove, serva):
    if not casove:
        return {}
    poddajnost, trup = nacti('poddajnost'), R.poddajnost_trupu()
    chodidlo = np.array(MODEL['SOLE']['left']).mean(0)
    konce = {'noha L': (7, chodidlo), 'noha P': (17, chodidlo * [-1, 1, 1]),
             'ruka L': (10, [146, -12, 205]), 'ruka P': (20, [-146, -12, 205])}
    vysledky = {}
    for nazev, z in casove.items():
        profil = next(p for p in serva['profily'] if p['id'] == nazev)
        pohyb = R.pruhyb_ukolu(z, poddajnost, konce, t_od=-1e-6, trup=trup, bremena=bremena(profil))
        hodnoty = []
        for vetev, v in pohyb.items():
            limit = K.MEZE['retezec_nohy_mm' if vetev.startswith('noha') else 'retezec_mm']
            pruhyb = K.FAKTOR_PROVOZ * v['s_trupem']['max_mm']
            uhel = K.FAKTOR_PROVOZ * v['s_trupem']['natoceni_deg']
            hodnoty.append(dict(name=vetev, mm=zaokrouhli(pruhyb), limitMm=limit,
                                rotationDeg=zaokrouhli(uhel), rotationLimitDeg=K.MEZE['natoceni_deg'],
                                ratio=zaokrouhli(pruhyb/limit), timeS=zaokrouhli(v['s_trupem']['cas_s'])))
        vysledky[nazev] = hodnoty
    return vysledky


def nacti_prubeh(cesta, osy):
    """Ochrana proti smíchání NPZ z různých úprav pohybu stejného jména."""
    with np.load(cesta) as soubor:
        z = dict(soubor)
    if np.any(np.diff(z['t']) <= 0):
        raise ValueError(f'Neplatná časová osa {cesta.name}')
    sila = z['int'][:, :22, 3:]
    moment = z['int'][:, :22, :3] + np.cross(z['c'][:, None, :] - z['anchor'], sila)
    smer = np.einsum('tijk,ik->tij', z['mat'][:, :22].reshape(-1, 22, 3, 3), OSY)
    mx = np.sum(moment * smer, axis=2)
    ohyb = moment - mx[:, :, None] * smer
    nove = np.array([np.linalg.norm(sila, axis=2).max(0), np.linalg.norm(ohyb, axis=2).max(0), np.abs(mx).max(0)]).T
    puvodni = np.array([sila_osy(osy, i) for i in range(22)])
    if not np.allclose(nove, puvodni, rtol=0, atol=.000051):
        raise ValueError(f'Jiné maximum zatížení v {cesta.name} než v serva.json. Obnovit obě sady společně.')
    return z


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sily', type=Path)
    parser.add_argument('--prsty', action='store_true', help='Obnovit projekty 3MF pro prsty R18.')
    parser.add_argument('--vystup', type=Path, default=AUDIT / 'plasty.json')
    args = parser.parse_args()
    serva = json.loads((AUDIT / 'serva.json').read_bytes())
    zaznamy = profily(serva)
    pady = [p for p in serva['profily'] if p['typ'] == 'ráz']
    zdvihy = {p['id']: bremena(p) for p in serva['profily'] if p.get('bremeno_g')}
    casove = {}
    if args.sily:
        for id_ in zaznamy:
            cesta = args.sily / (id_ + '.npz')
            if cesta.exists():
                casove[id_] = nacti_prubeh(cesta, zaznamy[id_][1])
    nazvy = {'provoz_vm': 'MKP · provoz', 'provoz_napric': 'MKP · provoz napříč vrstvami',
             'mezni_vm': 'MKP · mezní stav', 'mezni_napric': 'MKP · mezní stav napříč vrstvami',
             'stisk': 'Stisk prstu', 'blok': 'Blokování · obálka', 'temeno': 'Temeno · 30 N'}
    prof = [dict(id=k, name=v, source='MKP etapy 7' if k.startswith(('provoz','mezni')) else 'R18') for k,v in nazvy.items()]
    prof += [dict(id=k, name=v[0], source=v[2]) for k, v in zaznamy.items()]
    overeni = nacti('overeni')['clanky']
    skrin = nacti('trup-skrin')['overeni']
    casti = []
    with gzip.open(DATA / 'geometrie.json.gz', 'rt', encoding='utf8') as f:
        geometrie = json.load(f)
    for d in nacti('tisk-ramu')['dily']:
        l = d['clanek']
        ref = skrin if l == 22 else overeni[str(l-10 if l >= 12 else l)]
        assert ref['smer_tisku'] == d['osa_tisku']
        casti.append(dil(d, nacti_stl(d), zaznamy, ref, geometrie, casove, pady, zdvihy))
    for it in geometrie:
        l = it['link']
        if not it['frame'] or l not in (11, 21):
            continue
        strana = 'L' if l == 11 else 'P'
        d = dict(clanek=l, id=f'ram-{l}-{strana.lower()}', nazev='Pohyblivý prst', strana=strana, stl=None, osa_tisku='y')
        v = np.array(it['v']).reshape(-1, 3)
        f = np.array(it['f']).reshape(-1, 3)
        prst = dil(d, v[f], zaznamy, None, geometrie, casove, pady, zdvihy)
        prst['print'] = tisk_prstu(d['id'], strana, v, f, args.prsty)
        casti.append(prst)
    for k, nazev, strany, material in [
            ('navlek-holene', 'Návlek holeně', 'LP', 'TPU'), ('opora-dlane', 'Kulová opora dlaně', 'LP', 'TPU'),
            ('podlozka-baterie', 'Podložka baterie', '-', 'TPU'), ('kryt-stehna', 'Kryt stehna', 'LP', 'PETG'),
            ('kryt-hlavy', 'Čelní kryt hlavy', '-', 'PETG'), ('stit', 'Tmavý štítek', '-', 'PETG'),
            ('svetlo', 'Světelná linka', 'LP', 'PETG')]:
        for strana in strany:
            id_ = k if strana == '-' else k + '-' + strana.lower()
            casti.append(dict(id=id_, name=nazev, side=None if strana == '-' else strana, material=material,
                              sectionMm2=None, modulusMm3=None, peakMpa=None, limitMpa=None, ratio=None, profile=None,
                              status='neovereno', loads=[], note='Chybí materiálová křivka a plocha styku.' if material == 'TPU'
                              else 'Kryt bez samostatného modelu nárazu a upevnění.'))
    vysledek = dict(
        method='R18 · řezy tiskových STL R17 a CAD obou prstů v rastru ≤ 1 mm mimo pouzdra a šrouby. Normálové napětí od tahu a ohybu, včetně nesymetrie průřezu a ramene síly. Plášť 1,2 mm a homogenizované jádro 40 %. Provoz 1,5×, blokování zvlášť.',
        limits=['Síly, ohyb a moment v ose tvoří nezávislou obálku. Maxima mohou nastat v různý čas. Při blokování jde o hypotetický mezní stav.',
                'Časové průběhy používají současné síly a momenty v lokálních osách. Zjednodušení u koncových článků přenáší reakci od kloubu bez rozdělení vlastní hmotnosti a kontaktů.',
                'Ve sloupcích MKP jsou původní 99,5. percentily plného PETG mimo 3 mm od úchytů. Nové řezy ověřují podélné napětí. Nehodnotí vruby, smyk, kroucení, spoje ani únavu.',
                'Meze 40/15 MPa v rovině/napříč vrstvami jsou předpoklady projektu. Rezerva 3 pro provoz, 1,5 pro blokování. Geometrii, adhezi a průhyb ověřit na výtisku.',
                'Průhyby z původních matic poddajnosti nově oddělují síly ramen, krku, baterie a kyčlí. Zůstává aproximace opor, plné výplně, síly čelistí a starší matice bez momentu krku.',
                'Výplň 80 % je jen srovnávací návrh v pásu ±10 mm okolo kritického řezu. Přírůstek hmotnosti vychází z předpokládané hustoty PETG 1,27 g/cm³. Změnu dynamiky neobsahuje.',
                'Vstávání vychází ze čtyř poloh R16 přepočtených poměrem hmotností. Rázy jsou oddělené mezní odhady pro kvádrový model s 1× reakcemi. Vzorkování 100 Hz může vynechat špičku, odolnost proti pádu není doložena.'],
        impactProfiles=[dict(id=p['id'], name=p['nazev']) for p in pady],
        profiles=prof, parts=casti, chains=retezce(casove, serva))
    args.vystup.parent.mkdir(parents=True, exist_ok=True)
    args.vystup.write_text(json.dumps(vysledek, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n', encoding='utf-8')
    for d in casti:
        if d['loads']:
            print(d['id'], d['profile'], d['ratio'], d.get('sectionZMm'), d.get('simultaneousRatio'), d.get('reinforcement',{}).get('ratio'))
    for k,vs in vysledek['chains'].items():
        print(k, [v['mm'] for v in vs])


if __name__ == '__main__':
    main()
