"""Etapa 8 – zkoušky skutečného tisku (R17): zkušební vzorky PETG, vůle kapes serv a zatěžovací zkouška nosných rámů.

python3 -I kontrola/pevnost/zkousky.py
  → web/app/tisk/pevnost/vzorek-*.stl a .3mf   (stejná tiskárna a profil jako rámy: tisk_ramu.PROFIL, šablona miska.3mf)
  → zdroj/pevnost/ukoly/zkousky.json          (vzorky, očekávané hodnoty, zkušební zatížení rámů a předpověď z MKP)

1. Ohybové vzorky (konzola): tyčinka 10 × 6 × 90 mm, 30 mm upnutá svěrkou k desce stolu (zářez zespodu značí hranu upnutí),
   provázek se závažím v drážce zespodu 50 mm od hrany upnutí. Největší ohybové napětí je v hraně upnutí: σ = 6·F·a / (b·h²).
   Dva kusy: naplocho (XY – napětí podél vrstev) a nastojato (Z – napětí napříč vrstvami, tedy soudržnost vrstev). Očekávaná síla
   při lomu je podle pevnosti z kritérií (PETG 40 / 15 MPa, kontrola/pevnost/kriteria.py); hrana svěrky působí jako vrub, takže
   měření vychází spíš nižší (na straně bezpečnosti). Zářezy jsou na tlačené straně a lom neovlivní.
2. Kapsy serv: výřez rámu R17 kolem pouzdra serva s rezervou 6 mm – STS3250 (stehno, servo kolena), STS3215 (paže, servo lokte),
   XL330 (krk, servo předklonu hlavy); tisk se stejným směrem vrstev jako celý rám. Ověří skutečnou vůli tisku (model 0,5 mm).
3. Zatěžovací zkouška rámu: rám s vlastním servem upnutý za pouzdro serva (stejně jako okrajová podmínka MKP), závaží zavěšené
   v ose dalšího kloubu. Zkušební hmotnost = provozní síla obálky (1,5× simulace, overeni.json 'zatizeni') / g. Předpověď posunu
   a natočení úchytu ze zkušební síly v ose x, y, z článku podle poddajnosti D (MKP etapy 7, řádky = jednotkové stavy 1 N,
   sloupce = posun mm a natočení rad tuhého úchytu). Měřený průhyb obsahuje i vůli serva a upnutí – srovnává se jen řádově.
"""
import sys, json, math
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola/pevnost'))
import r16, tisk_ramu as TR, kriteria as K
UK = ROOT / 'zdroj/pevnost/ukoly'; TISK = TR.TISK; G = 9.81
DATA17 = ROOT / 'zdroj/revize/R17/data'
B, H_, L_, UPNUTI, RAMENO = 10.0, 6.0, 90.0, 30.0, 50.0
KAPSY = [  # (klíč, název, článek s pouzdrem, kloub serva, servo, klíče pouzdra)
    ('sts3250', 'Kapsa STS3250 – stehno, servo kolena', 4, 5, 'STS3250', ('r11_ST3250_case',)),
    ('sts3215', 'Kapsa STS3215 – paže, servo lokte', 9, 10, 'STS3215', ('ST0', 'ST1', 'ST2')),
    ('xl330', 'Kapsa XL330 – krk, servo předklonu hlavy', 0, 1, 'XL330', ('XL0', 'XL1', 'XL2')),
]
REZERVA = 6.0

def tycinka():
    """ohybový vzorek: kvádr L × B × H se zářezem (hrana upnutí, x = 30 mm) a drážkou pro provázek (x = 80 mm), obojí zespodu"""
    import trimesh
    tel = trimesh.creation.box(extents=[L_, B, H_]); tel.apply_translation([L_ / 2, 0, H_ / 2])
    for x, w, d in ((UPNUTI, 1.0, 0.4), (UPNUTI + RAMENO, 1.6, 0.8)):
        z = trimesh.creation.box(extents=[w, B + 2, 2 * d]); z.apply_translation([x, 0, 0]); tel = tel.difference(z, engine='manifold')
    return tel

def vyrez_kapsy(items, L, j, klice, stl):
    import trimesh
    V = np.vstack([np.array(it['v'], float).reshape(-1, 3) for it in items if it['link'] == L and it['owner'] == j and it['key'] in klice])
    lo, hi = V.min(0) - REZERVA, V.max(0) + REZERVA
    ram = trimesh.load(TISK / stl, process=True)
    box = trimesh.creation.box(extents=hi - lo); box.apply_translation((lo + hi) / 2)
    return ram.intersection(box, engine='manifold'), lo, hi

def projekt(jm, nazev, popis, msh, osa, nast):
    v = np.asarray(msh.vertices, float); f = np.asarray(msh.faces, int)
    o = TR.orientace(v, f, osa); f_ = f if np.linalg.det(o['R']) > 0 else f[:, ::-1]
    (TISK / (jm + '.stl')).write_bytes(__import__('trimesh').Trimesh(v, f, process=False).export(file_type='stl'))
    TR.projekt_3mf(TISK / (jm + '.3mf'), jm, popis, o['body'], f_, nast)
    return dict(stl=jm + '.stl', projekt=jm + '.3mf', rozmery_mm=[round(float(x), 1) for x in np.ptp(o['body'], axis=0)], objem_cm3=round(float(msh.volume) / 1000, 2),
                vodotesny=bool(msh.is_watertight), osa_tisku=osa, podpery=bool(o['rozbor']['previsy_mm2'] > 50.0))

def main():
    import gzip, trimesh
    S = TR.sablona(); nast = dict(S); nast.update(TR.PROFIL)
    Ov = json.loads((UK / 'overeni.json').read_text())['clanky']; M = K.MEZE
    out = dict(popis=__doc__.strip().splitlines()[0], profil=TR.PROFIL, vzorky=[], kapsy=[], ramy=[])
    # 1. ohybové vzorky
    tel = tycinka(); W = B * H_ ** 2 / 6.0   # průřezový modul mm³
    for osa, oz, mez, popis in (('z', 'xy', K.PETG['pevnost_vrstvy_MPa'], 'naplocho – napětí podél vrstev'), ('x', 'z', K.PETG['pevnost_napric_MPa'], 'nastojato – napětí napříč vrstvami (soudržnost vrstev)')):
        jm = f'vzorek-ohyb-{oz}'
        info = projekt(jm, f'Ohybový vzorek {oz.upper()}', f'Emil H22 R17, zkouška tisku: ohybová konzola {B:g} × {H_:g} × {L_:g} mm, {popis}. Stejný profil jako nosné rámy.', tel, osa, nast)
        F = mez * W / RAMENO
        info.update(id=jm, nazev=f'Ohybový vzorek {oz.upper()} ({popis})', smer_napeti=oz, pevnost_predpoklad_mpa=mez, lom_predpoklad_N=round(F, 1), lom_predpoklad_kg=round(F / G, 2),
                    vzorec='σ = 6·F·a / (b·h²) = F·a / W', a_mm=RAMENO, b_mm=B, h_mm=H_, W_mm3=round(W, 1), upnuti_mm=UPNUTI)
        out['vzorky'].append(info)
    # 2. kapsy serv (výřez z rámu R17)
    items = json.load(gzip.open(DATA17 / 'geometrie.json.gz', 'rt'))
    for kl, nazev, L, j, servo, klice in KAPSY:
        stl = next(it for it in items if it['link'] == L and it['frame'])['zdroj']
        osa = Ov[str(L)]['smer_tisku']; m, lo, hi = vyrez_kapsy(items, L, j, klice, stl)
        jm = f'vzorek-kapsa-{kl}'
        info = projekt(jm, nazev, f'Emil H22 R17, zkouška vůle: {nazev}, výřez z {stl} s rezervou {REZERVA:g} mm kolem pouzdra. Směr vrstev jako u rámu – neotáčet.', m, osa, nast)
        info.update(id=jm, nazev=nazev, servo=servo, z_ramu=stl, clanek=L, kloub=j, oblast_mm=[[round(float(x), 1) for x in lo], [round(float(x), 1) for x in hi]], vule_model_mm=0.5)
        out['kapsy'].append(info)
    # 3. zatěžovací zkouška rámů: zkušební síla a předpověď z poddajnosti D
    for L in sorted(Ov, key=int):
        v = Ov[L]
        for sk, z in v['zatizeni'].items():
            t = v['tuhost'].get(sk)
            if not t: continue
            D = np.array(t['D'], float); radky = [i for i, r in enumerate(t['radky']) if r[0] == sk]
            if len(radky) < 3: continue
            F = float(z['F']); m = math.ceil(F / G * 10) / 10
            osy = []
            for a in range(3):
                r = D[radky[a]]; osy.append(dict(osa='xyz'[a], posun_mm=round(float(np.linalg.norm(r[:3]) * m * G), 3), natoceni_deg=round(float(np.degrees(np.linalg.norm(r[3:6])) * m * G), 3)))
            nej = max(osy, key=lambda o: o['posun_mm'])
            out['ramy'].append(dict(clanek=int(L), stl=v['stl'], skupina=sk, provoz_sila_N=round(F, 1), zkusebni_kg=m, osy=osy, nejpoddajnejsi=nej['osa'],
                                    stred_od_uchytu_mm=round(float(v['odstup_stredu_mm'].get(sk, 0.0)), 1), smer_tisku=v['smer_tisku'],
                                    provoz_vm_mpa=round(float(v['hodnoty']['provoz_vm']), 1), provoz_napric_mpa=round(float(v['hodnoty']['provoz_napric']), 1)))
    out['kriteria_prijeti'] = [
        'Vzorek: zatěžovat po 0,5 kg s odstupem 30 s až do lomu; zapsat hmotnost při lomu a místo lomu. Vyhoví, když vydrží aspoň polovinu předpokladu '
        f'(rezerva rámů v provozu je nejméně {K.REZERVA_PROVOZ:g}) – nižší výsledek u Z znamená slabou soudržnost vrstev (teplota trysky, chlazení, sušení PETG).',
        'Kapsa: servo vklouzne rukou bez násilí a bez viklání, šrouby pouzdra jdou dotáhnout bez praskání stěny. Těsná kapsa: zvětšit vůli ve sliceru (XY kompenzace děr) a vzorek zopakovat.',
        'Rám: zkušební závaží 60 s – bez prasknutí, zbělání nebo vrzání; po odlehčení se vzdálenost os kloubů změní nejvýš o 0,1 mm (posuvné měřítko). '
        'Změřený posun může být kvůli vůli serva a upnutí větší než předpověď MKP; víc než trojnásobek předpovědi znamená poddajnější tisk nebo chybu upnutí – zastavit a zkontrolovat.',
    ]
    out['zkousky_robota'] = [
        'Stání 5 minut na napájení: teplota serv kotníků a kolen pod 60 °C, žádné cukání.',
        'Dřep a vstávání bez předmětu (pohyb Zvednutí rukama, dřep 80 mm), robot jištěný lankem nad sebou.',
        'Zvednutí oběma rukama 0,25 → 0,5 → 0,75 kg z výšky 80 mm, potom 40 mm; po každém kroku zkontrolovat rámy a šrouby.',
        'Přelez schodu: nejdřív 205 mm v tempu 45 s s jištěním, potom 210 mm v 40 s; po přelezu zkontrolovat rámy holení, kotníků a dlaní.',
        'Po všech zkouškách znovu změřit vzdálenosti os kloubů a porovnat s mírou před zkouškou.',
    ]
    (UK / 'zkousky.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for x in out['vzorky']: print(x['id'], x['rozmery_mm'], 'lom', x['lom_predpoklad_kg'], 'kg', 'vodotěsný', x['vodotesny'])
    for x in out['kapsy']: print(x['id'], x['rozmery_mm'], x['objem_cm3'], 'cm³', 'vodotěsný', x['vodotesny'], 'podpěry', x['podpery'])
    for x in out['ramy']: print(x['clanek'], x['skupina'], x['zkusebni_kg'], 'kg', x['nejpoddajnejsi'], max(o['posun_mm'] for o in x['osy']), 'mm')

if __name__ == '__main__': main()
