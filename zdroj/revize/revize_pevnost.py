"""Revize R17 z pevnostních etap 0–7: nové rámy, skříň trupu, hmotnosti a doladěný přelez do modelu automatické kontroly.

python3 -I zdroj/revize/revize_pevnost.py data [--cil zdroj/revize/R17/data] [--pohyb zdroj/pevnost/ukoly/prelez-r17-pohyb.json]
    → model.json R17: LINKS = hmotnosti.json LINKS_nove (rámy z tisku), výchozí pohyb = přelez 210 mm: s --pohyb hotový přelez R17
      (kontrola/pevnost/prelez_r17.py: doladěný přelez z etapy 7 + volné končetiny + posun pánve s podmínkou mezer a stropem statiky),
      bez něj z uzlů prelez-ladeni.json z etapy 7; schody 205 a 215 mm z něj kontrola přizpůsobí sama),
      revize a historie; ostatní (osy, serva, základ posunů ramen ±26,5 mm z R16) beze změny
    → geometrie.json.gz R17: rámy článků 0–10 a 12–20 = platná STL „etapa6/7“ (web/app/tisk/pevnost, souřadnice článku jako R16),
      trup = korpus skříně (klíč r12_trup_ram, příznak 'zapeceno' – skříň je navržená kolem serv ramen už posunutých o základ,
      kontrola/ram.py ji přetvoří jen o úpravu navíc) + přední a zadní deska; kryty trupu R16 zrušené (nahradily je desky)
python3 -I zdroj/revize/revize_pevnost.py kontrola [--cil …]
    → plná kontrola nad daty R17 (kontrola/prepocet.py --vychozi s H22_DATA = cílová složka): srovnávací hodnoty vychozi*.json
      do téže složky, protokol a výsledek do zdroj/revize/R17/

Vstupy jsou výsledky etap počítané nad R16 (zdroj/revize/R16/data); nic se nenasazuje a kontrola/data se nemění (to udělá až
vydání R17 spolu se stránkou).
"""
import sys, os, json, gzip, re, argparse, subprocess, datetime, tempfile, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
R16 = ROOT / 'zdroj/revize/R16/data'; CIL = ROOT / 'zdroj/revize/R17/data'; OUT = ROOT / 'zdroj/revize/R17'
UK = ROOT / 'zdroj/pevnost/ukoly'; TISK = ROOT / 'web/app/tisk/pevnost'
REV = 'R17'

def platne_stl():
    """{(článek, část): soubor} – nejvyšší etapa ze seznamu platných STL (část = korpus/predni/zadni u trupu, jinak None)"""
    pl = [l.strip() for l in (TISK / 'platne.txt').read_text().split() if l.strip().endswith('.stl')]; out = {}
    for jm in pl:
        m = re.fullmatch(r'ram-(\d{2})(?:-[lp])?(?:-([a-z]+))?-etapa(\d+)\.stl', jm)
        if not m: continue
        k = (int(m.group(1)), m.group(2)); e = int(m.group(3))
        if k not in out or e > out[k][0]: out[k] = (e, jm)
    return {k: v[1] for k, v in out.items()}

def sit(jm):
    import trimesh
    m = trimesh.load(TISK / jm, process=True)
    return [round(float(x), 5) for x in m.vertices.reshape(-1)], [int(x) for x in m.faces.reshape(-1)]

def cmd_data(x):
    cil = Path(x.cil); cil.mkdir(parents=True, exist_ok=True)
    M = json.loads((R16 / 'model.json').read_text())
    if M.get('revize') != 'R16': sys.exit(f'výchozí model není R16 ({M.get("revize")})')
    # ---- geometrie ----
    items = json.load(gzip.open(R16 / 'geometrie.json.gz', 'rt')); S = platne_stl(); nove = []; out = []
    ram22 = next(it for it in items if it['link'] == 22 and it['frame'])
    for it in items:
        L = it['link']
        if L == 22 and (it['kind'] == 'cover' or it['frame']): continue      # rám a kryty trupu R16 nahradí skříň
        if it['frame'] and (L, None) in S:
            v, f = sit(S[(L, None)]); it = dict(it, v=v, f=f, zdroj=S[(L, None)]); nove.append(L)
        out.append(it)
    for cast, klic in (('korpus', 'r12_trup_ram'), ('predni', 'r17_trup_predni'), ('zadni', 'r17_trup_zadni')):
        v, f = sit(S[(22, cast)])
        out.append(dict(key=klic, link=22, kind='cad', owner=ram22['owner'], frame=(cast == 'korpus'), v=v, f=f, zdroj=S[(22, cast)], zapeceno=True))
    with gzip.open(cil / 'geometrie.json.gz', 'wt', encoding='utf-8') as g: json.dump(out, g, separators=(',', ':'))
    print('geometrie R17:', len(out), 'položek; nové rámy článků', sorted(set(nove)), '+ skříň trupu (korpus, desky)', flush=True)
    # ---- hmotnosti a doladěný přelez ----
    LN = json.loads((UK / 'hmotnosti.json').read_text())['LINKS_nove']
    zdroj_ladeni = 'prelez-ladeni-r17.json' if (UK / 'prelez-ladeni-r17.json').exists() else 'prelez-ladeni.json'   # etapa 8: doladění hlídá i mezery
    Ld = json.loads((UK / zdroj_ladeni).read_text())
    os.environ['H22_DATA'] = str(R16)   # doladění se počítalo nad R16
    sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost'))
    import r16, prelez_tezsi as PT, tempo_schodu as T
    nast = {k: Ld['nastaveni'][k] for k in ('rozestup', 'vyhlazeni', 'pruchody_retargetu', 'dalsi_uzly')}
    M2 = dict(M); M2['LINKS'] = [[round(float(v), 9) for v in l] for l in LN]
    if x.pohyb:   # etapa 8: hotový přelez R17 (uzly pánve + volné končetiny + doladění pánve s podmínkou mezer, prelez-r17-pohyb.json)
        Pm = json.loads(Path(x.pohyb).read_text())
        if len(Pm['q']) != len(M['q']): sys.exit(f'přelez má {len(Pm["q"])} snímků, model {len(M["q"])}')
        M2['q'] = [[round(float(v), 6) for v in f] for f in Pm['q']]; M2['rt'] = [[round(float(v), 9) for v in f] for f in Pm['rt']]; zdroj_ladeni = Path(x.pohyb).name
    else:
        td, info = PT.priprav_doladene(LN, Ld['uzly'], nast, vysky=(210,))
        try:
            F = T.DATA[210]['frames']
            if len(F) != len(M['q']): sys.exit(f'doladěný přelez má {len(F)} snímků, model {len(M["q"])}')
            M2['q'] = [[round(float(v), 6) for v in f['q']] for f in F]; M2['rt'] = [[round(float(v), 9) for v in f['rt']] for f in F]
        finally: td.cleanup()
    M2['revize'] = REV
    M2['revize_popis'] = ('R16 + pevnostní etapy 0–7: nové rámy článků (STL etapa 6/7), uzavřená skříň trupu s deskami, hmotnosti z tisku rámů '
                          f'({sum(l[0] for l in LN):.2f} kg), doladěný přelez ' + ('z etapy 7 upravený pro rámy R17 (volné končetiny a posun pánve s podmínkou mezer dílů, odstupu od schodu a stropem statiky)'
                          if x.pohyb else '(posun pánve' + (', hlídá i mezery dílů a odstup od schodu' if 'mezery_pole' in Ld.get('nastaveni', {}) else '') + ')')
                          + ', bez úchopových nástavců')
    M2['historie'] = (M.get('historie') or []) + [dict(revize=REV, z='R16', zdroj='pevnostní etapy 0–7 (zdroj/pevnost)', datum=datetime.date.today().isoformat(),
                                                      ramy={str(k[0]) + ('-' + k[1] if k[1] else ''): v for k, v in sorted(S.items(), key=lambda kv: (kv[0][0], kv[0][1] or ''))},
                                                      hmotnost_kg=round(sum(l[0] for l in LN), 4), doladeni=zdroj_ladeni,
                                                      zaklad_z=M.get('zaklad') or {})]   # posun serv ramen beze změny proti R16 (rozpis.py nesrovnává posunutá serva)
    (cil / 'model.json').write_text(json.dumps(M2, separators=(',', ':')))
    print('model R17: hmotnost', round(sum(l[0] for l in LN), 3), 'kg, snímků', len(M2['q']), flush=True)

def popisky(t):
    """prepocet.py píše srovnání „výchozí <revize modelu>“ – tady jsou srovnávací hodnoty z R16 (kontrola prázdné úpravy nad R17)"""
    t = t.replace('# Kontrola úpravy kloubů –', f'# Plná kontrola revize {REV} –').replace('## Úprava\n\n\n', f'## Úprava\n\nŽádná – výchozí pohyb a geometrie {REV}.\n\n')
    t = t.replace(f'## Srovnání s výchozím {REV}', '## Srovnání s R16').replace(f'| | {REV} | Po úpravě |', f'| | R16 | {REV} |')
    return t.replace(f'(výchozí {REV} ', '(R16 ').replace(f'Největší posun trupu oproti {REV}', f'Největší posun trupu oproti výchozímu pohybu {REV}')

def cmd_kontrola(x):
    cil = Path(x.cil); OUT.mkdir(parents=True, exist_ok=True)
    for f in ('vychozi.json', 'vychozi-robustnost.json', 'vychozi-dynamika.json'):   # srovnání vždy proti R16; kontrola je pak přepíše hodnotami R17
        shutil.copy(R16 / f, cil / f)
    env = dict(os.environ, H22_DATA=str(cil))
    with tempfile.TemporaryDirectory() as d:
        u = Path(d) / 'nula.json'; u.write_text('{}'); o = Path(d) / 'vystup'; o.mkdir()
        p = subprocess.run([sys.executable, '-I', str(ROOT / 'kontrola/prepocet.py'), str(u), str(o), '--vychozi'], env=env, capture_output=True, text=True)
        (OUT / 'kontrola-log.txt').write_text(popisky(p.stdout + p.stderr))
        for f in ('protokol.md', 'vysledek.json', 'pohyb.json'):
            if (o / f).exists(): shutil.copy(o / f, OUT / ('kontrola-' + f if f != 'pohyb.json' else 'pohyb.json'))
        if (OUT / 'kontrola-protokol.md').exists(): (OUT / 'kontrola-protokol.md').write_text(popisky((OUT / 'kontrola-protokol.md').read_text()))
    if p.returncode != 0: sys.exit('kontrola skončila chybou – viz zdroj/revize/R17/kontrola-log.txt')
    R = json.loads((OUT / 'kontrola-vysledek.json').read_text())
    print('prošlo' if R.get('proslo') else 'NEPROŠLO', [(k['nazev'], k['hodnota'], k['ok']) for k in R.get('kontroly', [])])
    print('dynamika', {k: v.get('uspech') for k, v in R.get('dynamika', {}).items()})

def main():
    a = argparse.ArgumentParser(); a.add_argument('prikaz', choices=('data', 'kontrola')); a.add_argument('--cil', default=str(CIL))
    a.add_argument('--pohyb', default='', help='hotový přelez R17 {q, rt} (zdroj/pevnost/ukoly/prelez-r17-pohyb.json) místo přepočtu z uzlů'); x = a.parse_args()
    cmd_data(x) if x.prikaz == 'data' else cmd_kontrola(x)

if __name__ == '__main__': main()
