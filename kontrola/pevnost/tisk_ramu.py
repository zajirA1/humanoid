"""Etapa 7 (část 5) – tiskový katalog nových nosných rámů: orientace, podpěry, projekty 3MF a profil pro Anycubic Kobra S1 Max.

python3 -I kontrola/pevnost/tisk_ramu.py
    → web/app/tisk/pevnost/ram-*-etapa*.3mf (projekt OrcaSlicer / Anycubic Slicer Next: díl natočený a posazený na desku)
    → zdroj/pevnost/ukoly/tisk-ramu.json (katalog: orientace, podpěry, rozměry, hmotnost, profil; pořadí montáže z kinematického stromu)

Díly: platné STL nových rámů (web/app/tisk/pevnost/platne.txt) – rámy článků 0–10 a 12–20 (pravé jsou zrcadlem levých) a skříň trupu
(korpus, přední a zadní deska).
Orientace: směr vrstev určil pevnostní výpočet – MKP posuzuje tah napříč vrstvami ve směru tisku, který pro každý rám vybrala
(overeni.json 'smer_tisku', trup trup-skrin.json); díl se tedy tiskne s touto osou svisle, jinak by neplatilo ověření pevnosti.
Ze dvou smyslů osy se vybere ten s menší plochou převisů (plochy dílu skloněné víc než 45° od svislice dolů, které neleží na
podložce), při podobné ploše větší kontakt s podložkou; kolem svislé osy se díl natočí delší stranou podél osy X. Natočení jsou
jen záměny os (přesné), souřadnice se jen posunou na střed desky 350 × 350 mm.
Projekt: nastavení ze stávajícího projektu OrcaSlicer pro Kobra S1 Max (web/app/tisk/emil/miska.3mf – tiskárna, tryska 0,4 mm,
PETG Anycubic, deska Textured PEI) se změnami podle předpokladů výpočtu hmotnosti (ram_rust.hmotnost_tisku) a pevnosti:
5 obvodů (0,45 mm → 2,25 mm), výplň 40 % gyroid, 6 horních a 6 dolních vrstev, podpěry stromové automaticky od 45°, brim automaticky.
Plátkování (G-code, čas a gramy ze sliceru) nástroj nedělá – v prostředí není slicer; projekt je potřeba ve sliceru rozřezat
a zkontrolovat podpěry v dosedacích plochách serv a v otvorech.
"""
import sys, json, re, hashlib, zipfile, io
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
UK = ROOT / 'zdroj/pevnost/ukoly'; TISK = ROOT / 'web/app/tisk/pevnost'; SABLONA = ROOT / 'web/app/tisk/emil/miska.3mf'
DESKA = 350.0
COS_PREVIS = np.cos(np.radians(45))
PROFIL = dict(wall_loops='5', sparse_infill_density='40%', sparse_infill_pattern='gyroid', top_shell_layers='6', bottom_shell_layers='6',
              top_shell_thickness='1.2', bottom_shell_thickness='1.2', enable_support='1', support_type='tree(auto)', support_threshold_angle='45',
              support_on_build_plate_only='0', brim_type='auto_brim', layer_height='0.2', initial_layer_print_height='0.2')
NAZVY = {0: 'Rám otáčení krku', 1: 'Rám předklonu hlavy', 2: 'Rám otočné kyčle', 3: 'Rám boční kyčle s vidlicí', 4: 'Stehenní rám', 5: 'Bércový rám',
         6: 'Rám kotníku', 7: 'Chodidlo', 8: 'Rám předozadního ramene', 9: 'Rám bočního ramene', 10: 'Rám předloktí'}
TRUP = {'korpus': 'Korpus skříně trupu', 'predni': 'Přední deska trupu', 'zadni': 'Zadní deska trupu'}

def osa_na_z(osa, smysl):
    """Matice natočení (jen záměna os), která osu 'x'|'y'|'z' se smyslem +1/−1 otočí do +Z."""
    M = {('z', 1): [[1, 0, 0], [0, 1, 0], [0, 0, 1]], ('z', -1): [[1, 0, 0], [0, -1, 0], [0, 0, -1]],
         ('y', 1): [[1, 0, 0], [0, 0, -1], [0, 1, 0]], ('y', -1): [[1, 0, 0], [0, 0, 1], [0, -1, 0]],
         ('x', 1): [[0, 0, -1], [0, 1, 0], [1, 0, 0]], ('x', -1): [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]}
    return np.array(M[(osa, smysl)], float)

def prvni_vrstva(v, f, z):
    """Plocha řezu dílem ve výšce z (mm²) – co leží v první vrstvě na podložce."""
    import trimesh
    try:
        sec = trimesh.Trimesh(v, f, process=False).section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
        if sec is None: return 0.0
        pl, _ = sec.to_2D(); return float(pl.area)
    except Exception: return 0.0

def rozbor(v, f):
    """Plocha první vrstvy na podložce (řez 0,1 mm nad nejnižším bodem), převisy (plochy dolů strmější než 45° od svislice, mimo
    podložku) a výška dílu v poloze se Z nahoru."""
    t = v[f]; n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); a = np.linalg.norm(n, axis=1) / 2; n = n / np.maximum(2 * a[:, None], 1e-30)
    z0 = v[:, 2].min(); zf = t[:, :, 2]
    previs = (n[:, 2] < -COS_PREVIS) & (zf.min(1) - z0 > 0.2)
    return dict(kontakt_mm2=prvni_vrstva(v, f, z0 + 0.1), previsy_mm2=float(a[previs].sum()), plocha_mm2=float(a.sum()),
                vyska_mm=float(np.ptp(v[:, 2])), nejvyssi_previs_mm=float(zf[previs].max() - z0) if previs.any() else 0.0)

def orientace(v, f, osa):
    """Vybere smysl osy tisku (menší převisy, při rozdílu do 2 % plochy větší kontakt) a natočení kolem Z (delší strana podél X)."""
    var = []
    for s in (1, -1):
        R = osa_na_z(osa, s); p = v @ R.T; r = rozbor(p, f if np.linalg.det(R) > 0 else f[:, ::-1]); var.append((s, R, p, r))
    a, b = var
    tol = 0.02 * a[3]['plocha_mm2']
    vyber = a if (a[3]['previsy_mm2'] < b[3]['previsy_mm2'] - tol or (abs(a[3]['previsy_mm2'] - b[3]['previsy_mm2']) <= tol and a[3]['kontakt_mm2'] >= b[3]['kontakt_mm2'])) else b
    s, R, p, r = vyber
    if np.ptp(p[:, 1]) > np.ptp(p[:, 0]):   # delší strana podél X: otočení o 90° kolem Z (přesně)
        Rz = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]], float); R = Rz @ R; p = p @ Rz.T
    lo, hi = p.min(0), p.max(0); posun = np.array([DESKA / 2 - (lo[0] + hi[0]) / 2, DESKA / 2 - (lo[1] + hi[1]) / 2, -lo[2]])
    druha = b if vyber is a else a
    return dict(smysl=s, R=R, posun=posun, body=p + posun, rozbor=r, druha_moznost=druha[3])

def sablona():
    with zipfile.ZipFile(SABLONA) as z:
        return json.loads(z.read('Metadata/project_settings.config'))

def projekt_3mf(cesta, nazev, popis, v, f, nastaveni, etapa=7):
    """Projekt 3MF ve formátu, který OrcaSlicer a Anycubic Slicer Next otevřou s nastavením (jako projekty Emila na vysavači)."""
    CORE = 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'; BBL = 'http://schemas.bambulab.com/package/2021'
    vs = ''.join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}" />' for x, y, z in v)
    ts = ''.join(f'<triangle v1="{a}" v2="{b}" v3="{c}" />' for a, b, c in f)
    model = (f'<?xml version="1.0" encoding="UTF-8"?>\n<model xmlns="{CORE}" xml:lang="cs-CZ" unit="millimeter" xmlns:BambuStudio="{BBL}">'
             f'<metadata name="Application">BambuStudio-01.09.00.06</metadata><metadata name="BambuStudio:3mfVersion">1</metadata>'
             f'<metadata name="Designer">Humanoid H22</metadata><metadata name="Title">{esc(nazev)}</metadata>'
             f'<metadata name="Description">{esc(popis)}</metadata><metadata name="BambuStudio:Generator">Humanoid H22 – pevnost etapa {etapa}</metadata>'
             f'<resources><object id="1" type="model" name="{esc(nazev)}"><mesh><vertices>{vs}</vertices><triangles>{ts}</triangles></mesh></object></resources>'
             f'<build><item objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1" /></build></model>')
    nast = (f'<?xml version="1.0" encoding="UTF-8"?>\n<config><object id="1"><metadata key="name" value="{esc(nazev)}" /><metadata key="extruder" value="1" />'
            f'<metadata face_count="{len(f)}" /><part id="1" subtype="normal_part"><metadata key="name" value="{esc(nazev)}" />'
            f'<metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1" /><metadata key="extruder" value="1" /></part></object>'
            f'<plate><metadata key="plater_id" value="1" /><metadata key="plater_name" value="{esc(nazev)}" /><metadata key="locked" value="false" />'
            f'<model_instance><metadata key="object_id" value="1" /><metadata key="instance_id" value="0" /><metadata key="identify_id" value="1" /></model_instance></plate>'
            f'<assemble><assemble_item object_id="1" instance_id="0" transform="1 0 0 0 1 0 0 0 1 0 0 0" offset="0 0 0" /></assemble></config>')
    typy = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />'
            '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml" />'
            '<Default Extension="config" ContentType="application/octet-stream" /></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" /></Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:   # pevné časy položek – stejný obsah dá stejný soubor
        for jm, data in (('[Content_Types].xml', typy), ('_rels/.rels', rels), ('3D/3dmodel.model', model), ('Metadata/model_settings.config', nast),
                         ('Metadata/project_settings.config', json.dumps(nastaveni, ensure_ascii=False, indent=1))):
            zi = zipfile.ZipInfo(jm, date_time=(2026, 12, 10, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED; z.writestr(zi, data.encode('utf-8'))
    cesta.write_bytes(buf.getvalue())

def esc(t):
    return str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')

def poradi_montaze(dily):
    """Pořadí montáže z kinematického stromu modelu: servo kloubu j sedí v rámu rodičovského článku PAR[j] (položky modelu
    s vlastníkem j na článku PAR[j]), rám článku L se nasadí na páku serva kloubu L. Podsestavy od trupu ven."""
    sys.path.insert(0, str(ROOT / 'kontrola'))
    import prepocet as P, tempo_schodu as T
    PAR, JN, OSY = P.PAR, P.JN, T.OSY
    dil = {}
    for d in dily: dil[(d['clanek'], (d['stl'].split('-')[2] if d['clanek'] == 22 else None))] = d['id']
    def ram(L, cast=None): return dil.get((L, cast), f'ram-{L:02d} (R16)')
    def jm(j): return JN[j].replace(' · L', '').replace(' · P', '')
    def serva(L): return [j for j in range(22) if PAR[j] == L]
    def popis_serv(js): return ', '.join(f'kloub {j} – {jm(j).lower()} ({OSY[j]}{", dvojice" if j in (3, 13) else ""})' for j in js)
    kroky = []
    def krok(sest, text, dily_=()): kroky.append(dict(podsestava=sest, krok=text, dily=list(dily_)))
    krok('Trup', 'Do nálitků korpusu zalisovat 10 matic M3 pro přední a zadní desku.', [ram(22, 'korpus')])
    krok('Trup', f'Do korpusu vložit a přišroubovat serva: {popis_serv(serva(22))}. Dosedací plochy po tisku očistit od podpěr a servo zkusit vložit nasucho.', [ram(22, 'korpus')])
    krok('Trup', 'Baterie na pružné podložce (R16) s páskem, řídicí deska, kabely všech serv vyvést okny skříně.', [])
    for strana, nz, o in (('L', 'Levá noha', 0), ('P', 'Pravá noha', 10)):
        for L in range(2 + o, 8 + o):
            js = serva(L); txt = f'{NAZVY[L - o]} na páku serva kloubu {L} ({jm(L).lower()}, servo v nulové poloze modelu)' + (f'; do rámu vložit {popis_serv(js)}.' if js else '.')
            if L in (4, 14): txt += ' Vnější stehenní kryt (R16) přichytit jako u R16.'
            if L in (5, 15): txt += ' Pružný návlek holeně (TPU, R16).'
            krok(nz, txt, [ram(L)])
    for strana, nz, o in (('L', 'Levá paže', 0), ('P', 'Pravá paže', 10)):
        for L in range(8 + o, 11 + o):
            js = serva(L); txt = f'{NAZVY[L - o]} na páku serva kloubu {L} ({jm(L).lower()}, servo v nulové poloze modelu)' + (f'; do rámu vložit {popis_serv(js)}.' if js else '.')
            if L in (10, 20): txt += f' Pohyblivý prst (R16) na páku kloubu {L + 1}, kulová opora dlaně (TPU, R16).'
            krok(nz, txt, [ram(L)])
    krok('Krk a hlava', f'{NAZVY[0]} na páku serva kloubu 0 (otáčení krku, servo v nulové poloze modelu); do rámu vložit {popis_serv(serva(0))}.', [ram(0)])
    krok('Krk a hlava', f'{NAZVY[1]} na páku serva kloubu 1 (předklon hlavy); čelní kryt, tmavý štítek a světelné linky (R16).', [ram(1)])
    krok('Uzavření trupu', 'Zapojit a vyzkoušet všechna serva (pohyb bez zatížení), pak přední a zadní desku přišroubovat 10 šrouby M3 do matic. '
         'Desky zavírají skříň na krut – bez nich trup nemá ověřenou tuhost a robot se nesmí zatěžovat.', [ram(22, 'predni'), ram(22, 'zadni')])
    return kroky

def main():
    import trimesh
    Ov = json.loads((UK / 'overeni.json').read_text())['clanky']; Rm = json.loads((UK / 'ramy.json').read_text())
    Ts = json.loads((UK / 'trup-skrin.json').read_text())
    S = sablona(); nast = dict(S); nast.update(PROFIL)
    platne = [l.strip() for l in (TISK / 'platne.txt').read_text().split() if l.strip().endswith('.stl')]
    dily = []
    for jm in platne:
        m = re.fullmatch(r'ram-(\d{2})(?:-([lp]))?(?:-([a-z]+))?-etapa(\d+)\.stl', jm)
        if not m: continue
        L, strana, cast, et = int(m.group(1)), m.group(2), m.group(3), int(m.group(4))
        if L == 22:
            osa = Ts['overeni']['smer_tisku']; nazev = TRUP[cast]; hm = Ts['hmotnost_g'][cast]; vzor = 22
        else:
            vzor = L - 10 if L >= 12 else L; osa = Ov[str(vzor)]['smer_tisku']; nazev = NAZVY[vzor] + (' · ' + ('levý' if strana == 'l' else 'pravý') if strana else '')
            hm = Rm[str(vzor)]['hmotnost_g']
        msh = trimesh.load(TISK / jm, process=True); v = np.asarray(msh.vertices, float); f = np.asarray(msh.faces, int)
        o = orientace(v, f, osa); r = o['rozbor']
        f_ = f if np.linalg.det(o['R']) > 0 else f[:, ::-1]
        p3 = jm[:-4] + '.3mf'
        popis = (f'Emil H22, pevnost etapa {et}: {nazev}. Anycubic Kobra S1 Max, tryska 0,4 mm, PETG, vrstva 0,2 mm, 5 obvodů, výplň 40 % gyroid. '
                 f'Směr vrstev daný pevnostním výpočtem – díl neotáčet.')
        projekt_3mf(TISK / p3, f'{jm[:-4]}', popis, o['body'], f_, nast)
        dims = np.ptp(o['body'], axis=0)
        d = dict(id=jm[:-4], nazev=nazev, clanek=L, strana={'l': 'L', 'p': 'P'}.get(strana), etapa=et, stl=jm, projekt=p3,
                 osa_tisku=osa, smysl_osy=int(o['smysl']), natoceni=o['R'].astype(int).tolist(), posun_mm=[round(float(x), 3) for x in o['posun']],
                 rozmery_mm=[round(float(x), 1) for x in dims], vejde_se=bool(dims.max() <= DESKA), objem_cm3=round(float(msh.volume) / 1000, 2),
                 vodotesny=bool(msh.is_watertight), kontakt_mm2=round(r['kontakt_mm2'], 0), previsy_mm2=round(r['previsy_mm2'], 0),
                 previsy_podil=round(r['previsy_mm2'] / r['plocha_mm2'], 4), nejvyssi_previs_mm=round(r['nejvyssi_previs_mm'], 1),
                 druha_moznost=dict(kontakt_mm2=round(o['druha_moznost']['kontakt_mm2'], 0), previsy_mm2=round(o['druha_moznost']['previsy_mm2'], 0)),
                 podpery=bool(r['previsy_mm2'] > 50.0), hmotnost_odhad_g=round(float(hm), 1),
                 sha256={jm: hashlib.sha256((TISK / jm).read_bytes()).hexdigest(), p3: hashlib.sha256((TISK / p3).read_bytes()).hexdigest()})
        dily.append(d)
        print(f'{jm:28s} osa {osa}{"+" if o["smysl"] > 0 else "−"} {d["rozmery_mm"]} mm, kontakt {d["kontakt_mm2"]:.0f} mm², převisy {d["previsy_mm2"]:.0f} mm² '
              f'(druhá možnost {d["druha_moznost"]["previsy_mm2"]:.0f}), {d["hmotnost_odhad_g"]} g', flush=True)
    K = dict(popis=__doc__.strip().splitlines()[0], tiskarna='Anycubic Kobra S1 Max (deska 350 × 350 × 350 mm), tryska 0,4 mm',
             material='PETG (Anycubic PETG @Anycubic Kobra S1 Max 0.4 nozzle)', deska='Textured PEI Plate',
             profil=dict(PROFIL, zaklad=S.get('print_settings_id'), tiskarna_profil=S.get('printer_settings_id'), filament_profil=S.get('filament_settings_id')),
             sablona='web/app/tisk/emil/miska.3mf (ověřený projekt OrcaSlicer pro Kobra S1 Max)', platkovano=False,
             dily=dily, celkem_g=round(sum(d['hmotnost_odhad_g'] for d in dily), 0), montaz=poradi_montaze(dily),
             zrusene_r16=['úchopové nástavce (10 dílů n-*: nosník, čelisti objímky, prst nástavce, pružné plošky) – etapa 2',
                          'kryty trupu (hrudní štít, zádový servisní kryt, 4 lamely, 2 žebra) – nahradily je nosné desky skříně (etapa 4)'],
             beze_zmeny_r16=['pohyblivé prsty (ram-11-l, ram-21-p)', 'kryty hlavy (čelní kryt, tmavý štítek, světelné linky) a vnější stehenní kryty',
                             'pružné díly TPU (podložka baterie, návleky holení, kulové opory dlaní)'])
    (UK / 'tisk-ramu.json').write_text(json.dumps(K, ensure_ascii=False, indent=1)); print('dílů', len(dily), 'odhad', K['celkem_g'], 'g')

if __name__ == '__main__': main()
