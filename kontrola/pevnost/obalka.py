"""Obálka zatížení kloubů těžšího robota (etapa 7): úkoly v MuJoCo s hmotnostmi nových rámů → zdroj/pevnost/ukoly/obalka-etapa7.json.

python3 -I kontrola/pevnost/obalka.py [úkoly…]     (výchozí chuze otoceni sed zved_0 zved_1500 prelez)

Úkoly jsou stejné jako v etapě 1 (zatizeni_ukolu.py: cfrc_int v kloubech, dopředný moment ze statiky s novými hmotnostmi), jen
s hmotnostmi z hmotnosti.json; přelez je doladěný pohyb z prelez-ladeni.json ve zvoleném tempu (výběr v prelez-ladeni.json
'vybrane_tempo_s', jinak 40 s). Obálka = největší síla, ohybový moment a moment v ose každého kloubu ze všech úkolů, horší strana
se vybírá až při použití (ram_rust.zatizeni_etapa7). Vstání po pádu a pády se nepřepočítávají: v etapě 1 vyšly nižší než chůze
a přelez a rostou s hmotností – v obálce jsou zahrnuty poměrem hmotností (pole 'vstavani_odhad').
"""
import sys, json, argparse, tempfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
UK = ROOT / 'zdroj/pevnost/ukoly'; VYSTUP = UK / 'obalka-etapa7.json'
# časové řady sil a poloh pro průhyb řetězců (retezec.py pruhyb čte /tmp/retezec/zz-<úkol>.npz)
ZAZNAM = {'chuze': '/tmp/retezec/zz-chuze.npz', 'otoceni': '/tmp/retezec/zz-otoceni.npz', 'sed': '/tmp/retezec/zz-sed.npz',
          'zved_1500': '/tmp/retezec/zz-zvedani.npz', 'prelez': '/tmp/retezec/zz-prelez.npz'}
UKOLY = {'chuze': ('chuze', 0.0), 'otoceni': ('otoceni', 0.0), 'sed': ('sed', 0.0), 'zved_0': ('zvedani', 0.0), 'zved_1500': ('zvedani', 1500.0), 'prelez': ('prelez', 0.0)}

def prelez_doladeny(LN):
    """Podstrčí zatizeni_ukolu.nacti doladěný přelez (prelez-ladeni.json) ve zvoleném tempu."""
    import zatizeni_ukolu as ZU, tempo_schodu as T, prelez_tezsi as PT, prepocet as P
    L_ = json.loads((UK / 'prelez-ladeni.json').read_text()); tempo = float(L_.get('vybrane_tempo_s', 40.0))
    td, info = PT.priprav_doladene(LN, L_['uzly'], {k: L_['nastaveni'][k] for k in ('rozestup', 'vyhlazeni', 'pruchody_retargetu', 'dalsi_uzly')}, vysky=(210,))
    data = T.DATA[210]; casy = T.casova_osa(tempo, 'běžný')
    puvodni = ZU.nacti
    def nacti(pohyb):
        if pohyb != 'prelez': return puvodni(pohyb)
        return data, data['frames'], casy, data['dopredny_moment'], P.STEP
    return td, puvodni, nacti, tempo

def main():
    a = argparse.ArgumentParser(); a.add_argument('ukoly', nargs='*'); a.add_argument('--hmotnosti', default=str(UK / 'hmotnosti.json'))
    a.add_argument('--slouc', help='předchozí obalka-etapa7.json: obálka = větší z obou běhů po složkách (špičky dopadů v chůzi se mezi běhy liší o desítky procent)'); x = a.parse_args()
    import zatizeni_ukolu as ZU
    LN = json.loads(Path(x.hmotnosti).read_text())['LINKS_nove']
    out = json.loads(VYSTUP.read_text()) if VYSTUP.exists() else {}
    out.setdefault('popis', __doc__.strip().splitlines()[0]); out.setdefault('ukoly', {})
    for u in (x.ukoly or list(UKOLY)):
        pohyb, brem = UKOLY[u]; td = None
        if pohyb == 'prelez':
            td, puvodni, nacti, tempo = prelez_doladeny(LN); ZU.nacti = nacti
            # data přelezu už mají nové hmotnosti i dopředné momenty – bez dalšího přizpůsobení
            try: r = ZU.simuluj('prelez', brem_g=brem, links_nove=LN, prizpusobit=False, zaznam=ZAZNAM.get(u))
            finally: ZU.nacti = puvodni; td.cleanup()
            r['tempo_s'] = tempo
        else:
            r = ZU.simuluj(pohyb, brem_g=brem, links_nove=LN, zaznam=ZAZNAM.get(u))
        out['ukoly'][u] = r; VYSTUP.write_text(json.dumps(out, ensure_ascii=False, indent=1))
        print(u, 'úspěch', r['uspech'], 'pád', r.get('pad_s'), f'nejvíc {r["moment_kloub"]} {100 * r["moment_max"]:.0f} %', flush=True)
    # obálka (kloub po kloubu, jen úkoly, které doběhly nebo neupadly – po pádu jde o zápas s podlahou)
    ob = {}
    for u, r in out['ukoly'].items():
        if r.get('pad_s') is not None: continue
        for j, v in r['klouby'].items():
            o = ob.setdefault(j, dict(F=0.0, Fk='', Mb=0.0, Mbk='', Mx=0.0, tau=0.0, jmen=v['jmen']))
            if v['F'] > o['F']: o['F'], o['Fk'] = v['F'], u
            if v['Mb'] > o['Mb']: o['Mb'], o['Mbk'] = v['Mb'], u
            o['Mx'] = max(o['Mx'], v['Mx']); o['tau'] = max(o['tau'], v['tau'])
    if x.slouc:   # obálka nesmí klesnout jen kvůli šumu simulace dopadů – bere se větší hodnota z předchozího běhu (zapíše se, odkud je)
        pr = json.loads(Path(x.slouc).read_text()).get('obalka', {}); n_ = 0
        for j, o in ob.items():
            q = pr.get(j)
            if not q: continue
            for v_, kk in (('F', 'Fk'), ('Mb', 'Mbk')):
                if q[v_] > o[v_]: o[v_], o[kk] = q[v_], (q[kk] + ' (předchozí běh)'); n_ += 1
            o['Mx'] = max(o['Mx'], q['Mx']); o['tau'] = max(o['tau'], q['tau'])
        out['slouceno'] = f'větší z tohoto a předchozího běhu (pomer_hmotnosti předchozího {json.loads(Path(x.slouc).read_text()).get("pomer_hmotnosti", 0):.3f}); z předchozího {n_} složek'
    H = json.loads((UK / 'hmotnosti.json').read_text()); k = H['hmotnost_nova_kg'] / H['hmotnost_r16_kg']
    out['obalka'] = ob; out['pomer_hmotnosti'] = k
    out['vstavani_odhad'] = 'vstání po pádu: síly z etapy 1b × poměr hmotností (nejvíc rameno 7 N × {:.2f}) – pod obálkou chůze a přelezu'.format(k)
    VYSTUP.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for j, o in ob.items():
        if j.endswith(' · L') or j in ('Otáčení krku', 'Předklon hlavy'): print(f'{j:32s} F {o["F"]:6.2f} ({o["Fk"]}) Mb {o["Mb"]:5.2f} ({o["Mbk"]}) Mx {o["Mx"]:5.2f}')

if __name__ == '__main__': main()
