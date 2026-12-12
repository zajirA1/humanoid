"""Ověření uzavřeného trupu s opravenou MKP a zatížením těžšího robota (etapa 7, 10. 12. 2026) – bez změny geometrie.

python3 -I kontrola/pevnost/trup_overeni.py [--stavy A,B,C] [--pokracuj]

Model jako v etapě 4/6 (trup_skrin_mkp.model_voxely: korpus + přední a zadní deska odsazené 1 mm, spojené jen v nálitcích), korpus
ale z hotového STL (web/app/tisk/pevnost/ram-22-korpus-etapa*.stl – i s odečtenými servy a šrouby z etapy 6), desky z jejich STL.
Jemná síť jako při ověření v etapě 4 (70 000 ploch, maxvol 1,5 mm³). Zatížení z obálky etapy 7 (trup_skrin_mkp.zat_etapa7).
Výsledek: zdroj/pevnost/ukoly/trup-skrin.json – 'overeni' nahradí nový výsledek (dosavadní zůstane v 'overeni_etapa6'); stavy obsahují
i poddajnost D (retezec.py ji použije pro podíl trupu v řetězci k chodidlu a dlani).
"""
import sys, json, time, argparse, shutil, re, pickle
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
UK = ROOT / 'zdroj/pevnost/ukoly'; TISK = ROOT / 'web/app/tisk/pevnost'

def stl(dil):
    return max((int(m.group(1)), p) for p in TISK.glob(f'ram-22-{dil}-etapa*.stl') for m in [re.fullmatch(rf'ram-22-{dil}-etapa(\d+)\.stl', p.name)] if m)[1]

def main():
    a = argparse.ArgumentParser(); a.add_argument('--stavy', default='A,B')
    a.add_argument('--pokracuj', action='store_true', help='převzít hotové stavy z mezivýsledků v pracovní složce (stejná síť)'); x = a.parse_args(); stavy = x.stavy.split(',')
    import trimesh, mkp as MK, prostor as PR, trup_skrin as TS, trup_skrin_mkp as T
    t0 = time.time(); D = TS.priprav(); lo, shape = D['lo'], D['shape']
    for dil in ('predni', 'zadni'): shutil.copy(stl(dil), TS.PRAC / f'{dil}.stl')   # model_voxely bere desky z pracovní složky
    km = trimesh.load(stl('korpus')); korpus = PR.voxelizuj(km.vertices, km.faces, lo - PR.POSUN, shape, T.H)
    model, korpus, ostatni = T.model_voxely(lo, shape, korpus=korpus)
    print(f'model {model.sum() * T.H ** 3 / 1000:.1f} cm³ (korpus {korpus.sum() * T.H ** 3 / 1000:.1f}), zatížení {T.ZAT_ZDROJ}', flush=True)
    fixL, fixP, zatA, kyc = T.skupiny(D); c1, c2, c3 = T.plosky_padu()
    SADY = dict(A=({'A': zatA, 'C hruď': c1, 'C záda': c2, 'C rameno': c3} if 'C' in stavy else {'A': zatA}, [fixL, fixP], ('rameno L', 'rameno P')),
                B=({'B': zatA + [kyc]}, [fixL], ('rameno L', 'rameno P', 'kyčel P')))
    r = None
    for var in (dict(), dict(sigma=1.0, taubin=10), dict(sigma=0.85, taubin=3)):
        m = T.RR.sit_z_voxelu(model, lo, plochy=70000, **var); nodes, elems = MK.sit_tet(m, maxvol=1.5, presne=True)
        if nodes is None: continue
        print(f'  síť: {len(m.faces)} ploch povrchu, {len(elems)} prvků', flush=True); r = {}; its = []
        for k in ('A', 'B'):
            if k not in stavy and not (k == 'A' and 'C' in stavy): continue
            # R18 změnila moment krku i blokování. Dřívější případy nelze znovu použít.
            mezi = TS.PRAC / f'overeni-r18-{k}-{"".join(stavy)}-{len(elems)}.pkl'
            if x.pokracuj and mezi.exists():
                z = pickle.loads(mezi.read_bytes()); rr, it_ = z['rr'], z['its']; print(f'  stav {k}: mezivýsledek {mezi.name}', flush=True)
            else:
                sady, fix, tuh = SADY[k]
                U = MK.Uloha(nodes, elems, fix, log=print, rtol=1e-7, iteracni_od=250000); rr = MK.vyhodnot(U, sady, tuhost=tuh)
                if 'chyba' in rr: print('  ', rr['chyba']); r = None; break
                it_ = getattr(U, 'iterace', None) or []; del U
                mezi.write_bytes(pickle.dumps(dict(rr=rr, its=it_))); print(f'  stav {k} hotov za {time.time() - t0:.0f} s', flush=True)
            r.update(rr); its += it_
        if r: break
    if not r: raise SystemExit('MKP trupu se nepodařilo spočítat')
    T.TUHOST_STAVY = ('A',)   # rozhodnutí majitele 9. 12.: stoj na jedné noze (B) posoudí řetězec
    sj, s2, h2 = T.zhodnot(r)
    overeni = dict(prvku=int(r['A']['prvku']) if 'A' in r else None, smer_tisku=sj, hodnoty=h2, splneno=bool(all(s2.values())), kriteria=s2,
                   zatizeni_zdroj=T.ZAT_ZDROJ, zatizeni=dict(T.ZAT), jednotkove_stavy='opravené 10. 12. 2026 (síla v bodě stred, čistý moment; tuhost vážená objemem)',
                   iterace_cg=dict(nejvys=int(max(i for i, _ in its)), nedokonvergovalo=int(sum(1 for _, c in its if c))) if its else None,
                   cas_s=round(time.time() - t0), geometrie='hotová STL etapy 6 (beze změny)')
    f = UK / 'trup-skrin.json'; J = json.loads(f.read_text())
    if 'overeni_etapa6' not in J: J['overeni_etapa6'] = J.get('overeni')
    J['overeni'] = overeni; J['splneno'] = overeni['splneno']; J['tuhost_stavy'] = ['A']
    f.write_text(json.dumps(J, ensure_ascii=False, indent=1))
    st = h2['stavy']
    print('trup:', 'SPLNĚNO' if overeni['splneno'] else [k for k, v in s2.items() if not v], {k: (round(v['provoz_vm'], 1), round(v['provoz_napric'], 1), round(v['mezni_vm'], 1), round(v['mezni_napric'], 1)) for k, v in st.items()},
          {k: {n: (round(t['posun_mm'], 2), round(t['natoceni_deg'], 2)) for n, t in v['tuhost'].items()} for k, v in st.items() if v.get('tuhost')}, f'{overeni["cas_s"]} s', flush=True)

if __name__ == '__main__': main()
