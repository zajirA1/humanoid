"""Zesílení nosného rámu do volného prostoru podle pravidel mezer projektu + MKP (paže, nohy, krk; etapy 3–6).

python3 -I kontrola/pevnost/ram_rust.py <článek> [--kroky 10] [--etapa 3] [--vystup zdroj/pevnost/ukoly/ramy.json] [--pracovni /tmp/ramy]

Postup pro rám levého článku L (pravý je zrcadlový):
 1. Přesná voxelizace rámu R16 (0,5 mm, střed voxelu uvnitř sítě).
 2. Volný prostor: hustý průchod všemi čistými pohyby (přelez, chůze, otočení, sed, tanec, zvedání, vstávání, zvednutí rukama; obě strany),
    nový materiál ≥ 2 mm od dílů sousedních článků, ≥ 10 mm od nesousedních článků a krytů (obojí s rezervou 0,5 mm na vzorkování),
    ≥ 0,5 mm od vlastních dílů článku, ≥ 3 mm od podlahy (při přelezu 3,5 mm od podlahy a schodu), volný přístup šroubovákem ke šroubům.
    Už hotové nové rámy se berou místo R16.
 3. Růst: MKP → vrstva 0,5–1,5 mm kolem nejvíc namáhané čtvrtiny prvků → znovu, dokud rám nesplní pevnost i tuhost (tuhost s rezervou na síť).
 4. Ověření jemnou sítí (objem prvku ≤ 1 mm³); když nevyhoví, roste se dál s větší rezervou.
 5. Výsledná síť = přesná síť R16 sjednocená s přidaným materiálem (styčné plochy a otvory R16 zůstávají přesné).
"""
import sys, json, argparse
from pathlib import Path
import numpy as np
from scipy import ndimage
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prepocet as P, kriteria as K
import paze as PZ, prostor as PR, mkp as MK
H = 0.5
STALL15 = 3 * 0.980665; STALL50 = 3 * 1.569064
FAK = dict(provoz=(1.5, 1.5), mezni=(1.5, 1.5))

def body(items, L, klic, owner=None, strana=1):
    p = [PZ.vzorky(it['v'], it['f'], 0.5) for it in items if it['link'] == L and klic in it['key'] and (owner is None or it['owner'] == owner)]
    return np.vstack(p) if p else np.zeros((0, 3))

def konfigurace(L, data, items):
    """Vetknutí, sady zatížení a zakázané oblasti růstu pro rám článku L."""
    Pm = np.array(data['P']); AX = np.array(P.AX, float)
    if L in (8, 9):
        Z = dict(PZ.ZATIZENI[L], stall=STALL15, Mb_mezni=MB_MEZNI[L]); n = PZ.ZATIZENI[L]['kloub']
        sady = {'úkoly': [dict(nazev=n, body=body(items, L, 'case_screw', L + 1), stred=Pm[L + 1], osa=AX[L + 1], Z=Z, fak=FAK)]}
        return [body(items, L, 'horn_screws', L)], sady, (n,), None
    if L == 10:
        ang = np.random.default_rng(0).normal(size=(2000, 3)); ang /= np.linalg.norm(ang, axis=1)[:, None]
        r1, r2 = np.random.default_rng(1), np.random.default_rng(2)
        pts = np.vstack([PZ.DLAN + 14 * ang, PZ.CELIST + np.c_[r1.uniform(-3, 3, (300, 1)), np.zeros((300, 1)), r2.uniform(-8, 8, (300, 1))]])
        Z = dict(F=PZ.ZATIZENI[10]['F'], Mb=0.0, Mx=0.0, stall=0.0)
        # u předloktí se hodnotí posun dlaně; natočení koncové plošky (kulová opora) na funkci nemá vliv
        sady = {'úkoly': [dict(nazev='dlaň a čelist', body=pts, stred=PZ.DLAN, osa=np.array([1.0, 0, 0]), Z=Z, fak=FAK, jen_sily=True, vzd=2.0, bez_natoceni=True)]}
        return [body(items, L, 'horn_screws', L)], sady, ('dlaň a čelist',), (lambda g: g[..., 2] < 228.0)   # spodek předloktí (dlaň, čelist) se nezvětšuje
    if L in NOHY:
        c = NOHY[L]; dalsi = L + 1
        fix = [vlastni_body(items, L, L)]
        if L == 7:   # chodidlo: reakce podlahy na spodní ploše chodidla
            ram = [it for it in items if it['frame'] and it['link'] == 7][0]; p = PZ.vzorky(ram['v'], ram['f'], 0.7); pts = p[p[:, 2] < 0.6]
            sady = {'úkoly': [dict(nazev=c['nazev'], body=pts, stred=Pm[7], osa=AX[7], Z=dict(c['Z']), fak=FAK, vzd=0.8)]}
            return fix, sady, (c['nazev'],), None
        sk = [dict(nazev=c['nazev'], body=vlastni_body(items, L, dalsi), stred=Pm[dalsi], osa=AX[dalsi], Z=dict(c['Z']), fak=FAK)]
        if L == 5:   # holeň se při přelezu opírá návlekem o hranu schodu
            nav = np.vstack([PZ.vzorky(it['v'], it['f'], 0.7) for it in items if it['link'] == 5 and it['kind'] == 'shin'])
            sk.append(dict(nazev='návlek holeně', body=nav, stred=nav.mean(0), osa=np.array([1.0, 0, 0]), Z=dict(F=30.0, Mb=0.0, Mx=0.0, stall=0.0), fak=FAK, jen_sily=True))
        return fix, {'úkoly': sk}, (c['nazev'],), None
    if L in (0, 1):
        c = KRK[L]
        if L == 0:
            sk = [dict(nazev=c['nazev'], body=vlastni_body(items, 0, 1), stred=Pm[1], osa=AX[1], Z=dict(c['Z']), fak=FAK)]
            return [vlastni_body(items, 0, 0)], {'úkoly': sk}, (c['nazev'],), None
        ram = [it for it in items if it['frame'] and it['link'] == 1][0]; p = PZ.vzorky(ram['v'], ram['f'], 0.7)
        horni = p[p[:, 2] > p[:, 2].max() - 6]   # pád na hlavu: temeno
        # pád na hlavu je havarijní stav: jen mezní stav při 1,0× síle (stejně jako pády u trupu), provoz a tuhost se pro něj nehodnotí
        sk = [dict(nazev=c['nazev'], body=horni, stred=horni.mean(0), osa=np.array([0, 0, 1.0]), Z=dict(c['Z']), fak=dict(provoz=(0.0, 0.0), mezni=(1.0, 0.0)), jen_sily=True, vzd=0.8, bez_natoceni=True)]
        return [vlastni_body(items, 1, 1)], {'úkoly': sk}, (c['nazev'],), None
    raise SystemExit(f'pro článek {L} není konfigurace')

def pevnost_s(h, rez=1.0):
    """Splnění jen pevnostních kritérií (provoz a mezní stav) s rezervou rez proti mezím (rez < 1 = přísněji)."""
    M = K.MEZE
    return dict(provoz_vm=h['provoz_vm'] <= rez * M['provoz_vm'], provoz_napric=h['provoz_napric'] <= rez * M['provoz_z'],
                mezni_vm=h['mezni_vm'] <= rez * M['mezni_vm'], mezni_napric=h['mezni_napric'] <= rez * M['mezni_z'])

def vlastni_body(items, L, owner):
    """Body dílů na článku L patřících kloubu `owner` (pouzdro a šrouby serva, páky, náboje) – úchyt rámu."""
    p = [PZ.vzorky(it['v'], it['f'], 0.5) for it in items if it['link'] == L and not it['frame'] and it['kind'] == 'cad' and it['owner'] == owner and 'index' not in it['key']]
    return np.vstack(p)

# nejhorší ze všech úkolů (zdroj/pevnost/ukoly/obalka.json, horší strana): F N, Mb N·m, Mx N·m; stall = blokovací moment serva v ose kloubu
# Mb_mezni = největší blokovací moment serv dál v řetězci, jejichž osa není s osou zatěžujícího kloubu rovnoběžná (jde úchytem jako ohyb)
NOHY = {
    2: dict(nazev='Kyčel · boční náklon', Z=dict(F=40.12, Mb=1.472, Mx=1.933, stall=3 * 2.24152, Mb_mezni=STALL50)),   # předozadní kyčel, koleno
    3: dict(nazev='Kyčel · předozadní pohyb', Z=dict(F=43.76, Mb=1.786, Mx=1.600, stall=STALL50, Mb_mezni=STALL15)),   # boční kotník
    4: dict(nazev='Koleno', Z=dict(F=48.56, Mb=1.830, Mx=1.569, stall=STALL50, Mb_mezni=STALL15)),
    5: dict(nazev='Kotník · předozadní pohyb', Z=dict(F=53.01, Mb=2.203, Mx=1.604, stall=STALL50, Mb_mezni=STALL15)),
    6: dict(nazev='Kotník · boční náklon', Z=dict(F=56.26, Mb=2.983, Mx=2.021, stall=STALL15)),
    7: dict(nazev='chodidlo na podlaze', Z=dict(F=56.26, Mb=2.983, Mx=2.021, stall=STALL15)),
}
MB_MEZNI = {8: STALL15, 9: 3 * 0.104 * 5 / 3}   # rám 8: blokovací moment lokte; rám 9: servo prstu XL330 (0,52 N·m při 5 V)
KRK = {
    0: dict(nazev='Předklon hlavy', Z=dict(F=1.96 * 3, Mb=0.046 * 3, Mx=0.082 * 3, stall=3 * 0.104)),   # hlava 0,1 kg; úkoly ×3 (ráz při chůzi a vstávání)
    1: dict(nazev='temeno hlavy (pád)', Z=dict(F=30.0, Mb=0.0, Mx=0.0, stall=0.0)),
}

OBALKA7 = ROOT / 'zdroj/pevnost/ukoly/obalka-etapa7.json'
ZATIZENI_ZDROJ = 'etapa 1 (obalka.json, robot R16 3,03 kg)'

def zatizeni_etapa7():
    """Etapa 7: zatížení rámů z úkolů těžšího robota (obalka-etapa7.json – hmotnosti nových rámů, doladěný přelez, břemeno 1,5 kg).
    Každá složka (F, Mb, Mx) je větší z hodnoty etapy 1 a nové obálky na horší straně; blokovací momenty se nemění. Volá se při
    importu, bez souboru zůstávají hodnoty etapy 1."""
    global ZATIZENI_ZDROJ
    if not OBALKA7.exists(): return
    ob = json.loads(OBALKA7.read_text()).get('obalka') or {}
    if not ob: return
    def env(j):   # horší strana
        vs = [ob[j + s] for s in (' · L', ' · P') if j + s in ob] or ([ob[j]] if j in ob else [])
        return {k: max(v[k] for v in vs) for k in ('F', 'Mb', 'Mx')} if vs else None
    def zvys(Z, e, nasobek=1.0):
        if e is None: return
        for k in ('F', 'Mb', 'Mx'): Z[k] = max(Z[k], nasobek * e[k])
    for L, c in NOHY.items(): zvys(c['Z'], env('Kotník · boční náklon' if L == 7 else c['nazev']))
    zvys(KRK[0]['Z'], env('Předklon hlavy'), 3.0)   # hlava ×3 (ráz při chůzi a vstávání) jako v etapě 6
    for L, j in ((8, 'Rameno · boční zdvih'), (9, 'Loket')): zvys(PZ.ZATIZENI[L], env(j))
    e10 = env('Loket')
    if e10: PZ.ZATIZENI[10]['F'] = max(PZ.ZATIZENI[10]['F'], e10['F'])
    ZATIZENI_ZDROJ = 'etapa 7 (obalka-etapa7.json, robot s novými rámy; složky nejméně jako v etapě 1)'

zatizeni_etapa7()

def pristup(items, L, lo, shape, delka=30.0, r=3.0):
    """Volný přístup šroubovákem: válce v ose šroubů pák vlastního kloubu a šroubů pouzder serv nesených rámem, za oba konce."""
    import trimesh
    zak = np.zeros(shape, bool)
    g = np.stack(np.meshgrid(*[lo[i] + H * np.arange(shape[i]) for i in range(3)], indexing='ij'), -1).astype(np.float32)
    for it in items:
        if it['link'] != L or it['frame'] or it['kind'] != 'cad' or 'screw' not in it['key']: continue
        for c in trimesh.Trimesh(it['v'], it['f'], process=True).split(only_watertight=False):
            v = c.vertices; m_ = v.mean(0); u = np.linalg.svd(v - m_)[2][0]; t = (v - m_) @ u; a_, b_ = t.min(), t.max()
            d = g - m_.astype(np.float32); tt = d @ u.astype(np.float32); rr = np.linalg.norm(d - tt[..., None] * u.astype(np.float32), axis=-1)
            for s0, s1 in ((b_, b_ + delka), (a_ - delka, a_)): zak |= (tt >= s0) & (tt <= s1) & (rr <= r)
    return zak

def sit_z_voxelu(vox, lo, sigma=0.7, plochy=None, taubin=6):
    import trimesh
    from skimage import measure
    ii = np.argwhere(vox.any((1, 2))).ravel(); jj = np.argwhere(vox.any((0, 2))).ravel(); kk = np.argwhere(vox.any((0, 1))).ravel()   # jen obálka tělesa (paměť)
    vox = vox[ii[0]:ii[-1] + 1, jj[0]:jj[-1] + 1, kk[0]:kk[-1] + 1]; lo = np.asarray(lo, float) + H * np.array([ii[0], jj[0], kk[0]])
    pad = ndimage.gaussian_filter(np.pad(vox, 2).astype(np.float32), sigma)
    v, f, *_ = measure.marching_cubes(pad, 0.5, spacing=(H, H, H)); v = v + lo - 2 * H
    m = trimesh.Trimesh(v, f[:, ::-1], process=True); trimesh.smoothing.filter_taubin(m, iterations=taubin)
    if plochy and len(m.faces) > plochy:
        m = m.simplify_quadric_decimation(face_count=plochy)
        if not m.is_watertight:   # decimace občas poruší uzavřenost – opravit
            import pymeshfix
            mf = pymeshfix.MeshFix(np.asarray(m.vertices), np.asarray(m.faces)); mf.repair(); m = trimesh.Trimesh(mf.points, mf.faces, process=True)
    if m.body_count > 1:
        parts = m.split(only_watertight=False); vmax = max(abs(p.volume) for p in parts)
        parts = [p for p in parts if abs(p.volume) > 0.002 * vmax]; m = trimesh.util.concatenate(parts) if len(parts) > 1 else parts[0]
    if m.volume < 0: m.invert()
    return m

PLOCHY_PRIDANO = 40000   # síť přidaného materiálu před sjednocením; víc ploch = menší odchylka zjednodušení od voxelů

def sjednot(telesa, vox, r16, lo, plochy=None):
    """Přesná tělesa R16 ∪ přidaný materiál (voxely); vrací trimesh. Když sjednocení selže, vrátí síť z voxelů."""
    import trimesh, manifold3d as M3
    pridano = vox & ~r16
    try:
        man = None
        casti = list(telesa)
        if pridano.any(): casti.append(sit_z_voxelu(pridano | (r16 & ndimage.binary_dilation(pridano, iterations=3)), lo, plochy=plochy or PLOCHY_PRIDANO))
        for t in casti:
            for c in (t.split(only_watertight=True) if t.body_count > 1 else [t]):
                mm = M3.Manifold(M3.Mesh(np.asarray(c.vertices, np.float32), np.asarray(c.faces, np.uint32)))
                if mm.is_empty(): continue
                man = mm if man is None else man + mm
        o = man.to_mesh(); m = trimesh.Trimesh(np.asarray(o.vert_properties)[:, :3], np.asarray(o.tri_verts), process=True)
        if m.is_watertight and abs(m.volume / 1000 - vox.sum() * H ** 3 / 1000) < 0.06 * vox.sum() * H ** 3 / 1000: return m, 'sjednoceno s přesnou sítí R16'
    except Exception as e: print('  sjednocení selhalo:', e)
    return sit_z_voxelu(vox, lo), 'síť z voxelů'

def mkp_voxely(vox, lo, fix, sady, tuhost, plochy=12000, maxvol=None, pole=True, log=print, presne=False):
    # presne: jemná síť pro ověření – když tetgen jemnou síť nesestaví, zkusí se jiné vyhlazení povrchu, nikdy hrubší síť (ta by dala nižší napětí)
    for var in (dict(), dict(sigma=1.0, taubin=10), dict(sigma=0.85, taubin=3)):
        m = sit_z_voxelu(vox, lo, plochy=plochy, **var); nodes, elems = MK.sit_tet(m, maxvol=maxvol, presne=presne)
        if nodes is None: continue
        U = MK.Uloha(nodes, elems, fix, log=log); r = MK.vyhodnot(U, sady, tuhost=tuhost, pole=pole)
        if 'chyba' not in r: return m, r
        log('  ', r['chyba'])
    return None, dict(chyba='síť MKP se nepodařilo vytvořit')

def hmotnost_tisku(vox, obvody_mm=2.25, vypln=0.4, ro=1.27e-3):
    """Odhad hmotnosti výtisku: plná slupka 5 obvodů (2,25 mm) + 40 % výplň uvnitř, PETG 1,27 g/cm³."""
    d = ndimage.distance_transform_edt(vox) * H; slupka = vox & (d <= obvody_mm); jadro = vox & ~slupka
    return float((slupka.sum() + vypln * jadro.sum()) * H ** 3 * ro)

STRED = (0, 1)   # středové články (krk, hlava): jeden rám bez strany, nezrcadlí se (zrcadlo by dostalo číslo cizího článku L+10)

def zapis_stl(vysledna, L, etapa):
    PR.TISK.mkdir(parents=True, exist_ok=True)
    if L in STRED:
        vysledna.export(PR.TISK / f'ram-{L:02d}-etapa{etapa}.stl'); return
    vysledna.export(PR.TISK / f'ram-{L:02d}-l-etapa{etapa}.stl')
    pr = vysledna.copy(); pr.apply_transform(np.diag([-1.0, 1, 1, 1]))
    if pr.volume < 0: pr.invert()
    pr.export(PR.TISK / f'ram-{L + 10:02d}-p-etapa{etapa}.stl')

def main():
    a = argparse.ArgumentParser(); a.add_argument('clanek', type=int); a.add_argument('--kroky', type=int, default=10); a.add_argument('--etapa', type=int, default=3)
    a.add_argument('--vystup', default=str(ROOT / 'zdroj/pevnost/ukoly/ramy.json')); a.add_argument('--pracovni', default='/tmp/ramy'); a.add_argument('--bez-zapisu', action='store_true')
    a.add_argument('--jen-vystup', action='store_true', help='jen znovu sestaví výslednou síť z uložených voxelů'); a.add_argument('--pokracuj', action='store_true')
    a.add_argument('--jen-overeni', action='store_true', help='jen znovu ověří uložený výsledek jemnou sítí')
    a.add_argument('--od-vysledku', action='store_true', help='začne z uloženého výsledku oříznutého do dnešního volného prostoru')
    a.add_argument('--jen-r16', action='store_true', help='jen MKP rámu R16 pro srovnání (zapíše ramy.json[L].r16)')
    a.add_argument('--rezerva', type=float, default=0.9, help='kroky na hrubé síti musí splnit meze × rezerva (jemná síť pak 1,0); menší = s větší rezervou')
    a.add_argument('--jen-pevnost', action='store_true', help='dorůstat jen do splnění pevnosti (tuhost se jen vykáže; nohy – rozhodnutí majitele 9. 12.)')
    a.add_argument('--mez-posun', type=float, help='mez posunu osy dalšího kloubu na díl (mm) jen pro tento růst – paže: tuhost tak, aby dlaň splnila řetězec 3 mm (rozhodnutí majitele 10. 12.)')
    a.add_argument('--mez-natoceni', type=float, help='mez natočení na díl (°) jen pro tento růst')
    a.add_argument('--od-stl', action='store_true', help='začne z platného STL rámu (voxely) oříznutého do dnešního volného prostoru – když uložený výsledek chybí')
    a.add_argument('--do-uchytu', action='store_true', help='dovolit nový materiál i do 1,6 mm od bodů zatížení (úchytů dalšího článku) – chování do 10. 12. 2026')
    a.add_argument('--odstup-blizke', type=float, default=PR.ODSTUP_BLIZKE, help='odstup nového materiálu od sousedních článků při návrhu (mm); větší, když přesná kontrola najde méně než 2 mm')
    a.add_argument('--odstup-daleke', type=float, default=PR.ODSTUP_DALEKE, help='odstup od nesousedních článků a krytů při návrhu (mm); u dlouhých řetězců (noha × paže) dává kvantování úhlů chybu několika mm')
    x = a.parse_args(); L = x.clanek; prac = Path(x.pracovni); prac.mkdir(parents=True, exist_ok=True)
    import trimesh
    if x.mez_posun: K.MEZE['posun_mm'] = x.mez_posun          # kriteria.MEZE je společný slovník – platí i pro mkp.kriteria v tomto běhu
    if x.mez_natoceni: K.MEZE['natoceni_deg'] = x.mez_natoceni
    data, items = PZ.nacti()
    ram = [it for it in items if it['frame'] and it['link'] == L][0]; telesa = PR.hlavni_telesa(ram['v'], ram['f'], min_objem=0.5)
    drobne = [t for t in PR.hlavni_telesa(ram['v'], ram['f'], min_objem=1e-4) if abs(t.volume) <= 0.5]
    if x.jen_vystup:
        z = np.load(prac / f'ram-{L}.npz'); vysledna, jak = sjednot(telesa + drobne, z['new'], z['r16'], z['lo'])
        f = Path(x.vystup); R = json.loads(f.read_text()); R[str(L)].update(objem_cm3=float(vysledna.volume / 1000), sit=jak, vodotesny=bool(vysledna.is_watertight), ploch=int(len(vysledna.faces)))
        f.write_text(json.dumps(R, ensure_ascii=False, indent=1)); zapis_stl(vysledna, L, x.etapa); print(L, jak, round(vysledna.volume / 1000, 1), 'cm³', len(vysledna.faces), 'ploch', vysledna.is_watertight); return
    if x.jen_r16:   # stejné MKP pro rám R16 (srovnání na stránce); hrubá síť jako kroky dorůstání
        z = np.load(prac / f'ram-{L}.npz'); fix, sady, tuhost, _ = konfigurace(L, data, items)
        m0, r0 = mkp_voxely(z['r16'], z['lo'], fix, sady, tuhost, pole=False)
        if 'chyba' in r0: raise SystemExit(f'{L}: {r0}')
        s0, k0, h0 = MK.kriteria(list(r0.values())); f = Path(x.vystup); R = json.loads(f.read_text())
        R[str(L)]['r16'] = dict(smer_tisku=s0, hodnoty=h0, prvku=next(iter(r0.values()))['prvku']); f.write_text(json.dumps(R, ensure_ascii=False, indent=1))
        print(L, 'R16', s0, {k: round(v, 3) for k, v in h0.items()}, flush=True); return
    if x.jen_overeni:   # znovu ověří hotový rám jemnou sítí (např. po zpřesnění zatížení); geometrii nemění
        z = np.load(prac / f'ram-{L}.npz'); fix, sady, tuhost, _ = konfigurace(L, data, items)
        mj, rj = mkp_voxely(z['new'], z['lo'], fix, sady, tuhost, plochy=40000, maxvol=1.0, pole=False, presne=True)
        if 'chyba' in rj: raise SystemExit(f'{L}: jemná síť selhala {rj}')
        sj, s2, h2 = MK.kriteria(list(rj.values())); f = Path(x.vystup); R = json.loads(f.read_text())
        if x.jen_pevnost: s2 = pevnost_s(h2, 1.0)
        R[str(L)]['overeni'] = dict(krok=R[str(L)]['overeni']['krok'] if R[str(L)].get('overeni') else None, prvku=next(iter(rj.values()))['prvku'], smer_tisku=sj, hodnoty=h2, splneno=bool(all(s2.values())), kriteria=s2)
        R[str(L)]['splneno'] = bool(all(s2.values()))
        stl = sorted(PR.TISK.glob(f'ram-{L:02d}-l-etapa*.stl' if L not in STRED else f'ram-{L:02d}-etapa*.stl'))
        if stl:   # objem a hmotnost podle aktuální sítě (po přesném ořezu orez_presny.py)
            import trimesh
            R[str(L)]['objem_cm3'] = float(trimesh.load(stl[-1]).volume / 1000); R[str(L)]['hmotnost_g'] = hmotnost_tisku(z['new'])
        R[str(L)]['zatizeni'] = {g['nazev']: {kk: vv for kk, vv in g['Z'].items()} for sada in sady.values() for g in sada}
        f.write_text(json.dumps(R, ensure_ascii=False, indent=1))
        print(L, 'ověření jemnou sítí', R[str(L)]['overeni']['prvku'], f'provoz {h2["provoz_vm"]:.1f}/{h2["provoz_napric"]:.1f} mezní {h2["mezni_vm"]:.1f}/{h2["mezni_napric"]:.1f} posun {h2["posun_mm"]:.3f} nat {h2["natoceni_deg"]:.3f}',
              'tisk', sj, 'SPLNĚNO' if R[str(L)]['splneno'] else [n for n, v in s2.items() if not v], flush=True); return
    nove = PR.nove_ramy(items, vynech=(L,) if L in STRED else (L, L + 10)); print(f'rám {L} ({ram["key"]}): těles {len(telesa)} + {len(drobne)} drobných, jiné nové rámy {nove}', flush=True)
    lo = np.floor(ram['v'].min(0) - 12) + PR.POSUN; hi = ram['v'].max(0) + 12; shape = PR.mrizka(lo, hi, H)
    cache = prac / f'prostor-{L}.npz'
    # překážky závisí na ostatních nových rámech – podpis jejich souborů hlídá platnost uložených překážek
    podpis = ';'.join(f'{p.name}:{p.stat().st_size}' for p in sorted(PR.TISK.glob('ram-*.stl')) if not p.name.startswith((f'ram-{L:02d}-',) + (() if L in STRED else (f'ram-{L + 10:02d}-',))))
    z = np.load(cache) if cache.exists() else None
    if z is not None and np.allclose(z['lo'], lo) and 'podpis' in z and str(z['podpis']) == podpis: vl, bl, da = z['vl'], z['blizke'], z['daleke']
    else:
        vl, bl, da, _ = PR.prekazky2(data, items, L, lo, hi, H, PR.vsechny_polohy(data), log=None); np.savez_compressed(cache, vl=vl, blizke=bl, daleke=da, lo=lo, podpis=podpis)
    vl = vl | PR.vlastni_plne(items, L, lo, shape, H)   # vlastní díly plně (etapa 6: z bodů povrchu se pouzdro serva nevyplnilo a rám dorostl dovnitř)
    V = np.vstack([t.vertices for t in telesa + drobne]); o = np.cumsum([0] + [len(t.vertices) for t in (telesa + drobne)[:-1]])
    F_ = np.vstack([t.faces + k for t, k in zip(telesa + drobne, o)]); r16 = PR.voxelizuj(V, F_, lo - PR.POSUN, shape, H)
    fix, sady, tuhost, zakaz = konfigurace(L, data, items); cm3 = lambda v: float(v.sum()) * H ** 3 / 1000
    volno = PR.volno2(vl, bl, da, H, lo, odstup_blizke=x.odstup_blizke, odstup_daleke=x.odstup_daleke) & ~pristup(items, L, lo, shape)
    if zakaz is not None:
        g = np.stack(np.meshgrid(*[lo[i] + H * np.arange(shape[i]) for i in range(3)], indexing='ij'), -1); volno &= ~zakaz(g)
    if not x.do_uchytu:   # úchyty dalšího článku (body zatížení) bez nového materiálu: MKP bere jako úchyt uzly do 'vzd' od nich, nový materiál by úchyt
        from scipy.spatial import cKDTree   # rozšířil mimo skutečný styk a zkreslil poddajnost (boční rameno 10. 12. 2026: záporná poddajnost, natočení 42°)
        for sada_ in sady.values():
            for G in sada_:
                idx = np.argwhere(volno & ~r16); mez_ = G.get('vzd', 1.3) + 0.3
                if not len(idx): continue
                d_, _ = cKDTree(np.asarray(G['body'], float)).query(lo + H * idx, distance_upper_bound=mez_ + 1)
                volno[tuple(idx[d_ < mez_].T)] = False; print(f'  u úchytu {G["nazev"]} zakázáno {int((d_ < mez_).sum()) * H ** 3 / 1000:.2f} cm³', flush=True)
    fz = prac / f'zakaz-{L}.npz'   # oblasti odebrané přesným ořezem (orez_presny.py) – znovu do nich nerůst
    if fz.exists():
        zk = np.load(fz)['zakaz']
        if zk.shape == volno.shape: volno &= ~zk; print(f'  zakázané oblasti z přesného ořezu {cm3(zk):.2f} cm³', flush=True)
    kand = np.argwhere(volno & (ndimage.distance_transform_edt(~r16) * H <= 9))   # podlaha a schod: nový materiál aspoň 3 mm (při přelezu 3,5 mm) od nich
    u_zeme = PR.u_podlahy_a_schodu(data, L, lo + H * kand); volno[tuple(kand[u_zeme].T)] = False
    print(f'  u podlahy či schodu zakázáno {len(kand[u_zeme]) * H ** 3 / 1000:.1f} cm³', flush=True)
    print(f'  R16 {cm3(r16):.1f} cm³, volný prostor do 6 mm od rámu {cm3(volno & (ndimage.distance_transform_edt(~r16) * H <= 6)):.1f} cm³', flush=True)
    new = r16.copy(); rows = []; rez = x.rezerva; rez_p = x.rezerva; k = 0; overeni = None; prubeh = prac / f'prubeh-{L}.npz'
    if x.od_stl:   # platné STL rámu → voxely (stejná mřížka) jako dřívější výsledek
        stl = sorted(PR.TISK.glob(f'ram-{L:02d}-l-etapa*.stl' if L not in STRED else f'ram-{L:02d}-etapa*.stl'), key=lambda p_: int(p_.stem.split('etapa')[1]))[-1]
        ms_ = trimesh.load(stl); stare = PR.voxelizuj(ms_.vertices, ms_.faces, lo - PR.POSUN, shape, H) > 0
        new = r16 | (stare & volno); lab, n = ndimage.label(new); new = lab == lab[tuple(np.argwhere(r16)[0])]
        print(f'  ze {stl.name}: {cm3(stare):.1f} cm³, zůstává {cm3(new):.1f} cm³ (oříznuto {cm3(stare & ~new):.2f} cm³)', flush=True)
    elif x.od_vysledku and (prac / f'ram-{L}.npz').exists():   # vyjít z dřívějšího výsledku oříznutého do dnešního volného prostoru (zpřísněná pravidla, nové sousední rámy)
        z = np.load(prac / f'ram-{L}.npz'); assert np.allclose(z['lo'], lo) and z['new'].shape == r16.shape
        stare = z['new']; new = r16 | (stare & volno); lab, n = ndimage.label(new); new = lab == lab[tuple(np.argwhere(r16)[0])]
        print(f'  z dřívějšího výsledku {cm3(stare):.1f} cm³ zůstává {cm3(new):.1f} cm³ (oříznuto {cm3(stare & ~new):.2f} cm³)', flush=True)
    if x.pokracuj and prubeh.exists():   # navázat na přerušený růst
        z = np.load(prubeh, allow_pickle=True); new = z['new']; k = int(z['k']); rows = json.loads(str(z['rows'])); rez = float(z['rez']); print(f'  pokračuji od kroku {k}', flush=True)
    while True:
        np.savez_compressed(prubeh, new=new, k=k, rows=json.dumps(rows), rez=rez)
        m, r = mkp_voxely(new, lo, fix, sady, tuhost)
        if 'chyba' in r: rows.append(dict(krok=k, **r)); print(L, 'krok', k, r); break
        pole = [v.pop('_pole') for v in r.values()]; smer, s, h = MK.kriteria(list(r.values()), rezerva_tuhosti=rez)
        if x.jen_pevnost: s = pevnost_s(h, rez_p)   # rozhodnutí majitele 9. 12. (nohy): jen pevnost, tuhost posoudí řetězec v etapě 7
        row = dict(krok=k, objem_cm3=cm3(new), hmotnost_g=hmotnost_tisku(new), smer_tisku=smer, hodnoty=h, splneno=bool(all(s.values())), kriteria=s, prvku=next(iter(r.values()))['prvku'])
        rows.append(row)
        print(L, 'krok', k, f'objem {row["objem_cm3"]:.1f} tisk {smer} provoz {h["provoz_vm"]:.1f}/{h["provoz_napric"]:.1f} mezní {h["mezni_vm"]:.1f}/{h["mezni_napric"]:.1f} '
              f'posun {h["posun_mm"]:.3f} nat {h["natoceni_deg"]:.3f}', 'OK' if row['splneno'] else [n for n, v in s.items() if not v], flush=True)
        if row['splneno']:
            mj, rj = mkp_voxely(new, lo, fix, sady, tuhost, plochy=40000, maxvol=1.0, pole=False, presne=True)
            if 'chyba' not in rj:
                sj, s2, h2 = MK.kriteria(list(rj.values()))
                if x.jen_pevnost: s2 = pevnost_s(h2, 1.0)
                overeni = dict(krok=k, prvku=next(iter(rj.values()))['prvku'], smer_tisku=sj, hodnoty=h2, splneno=bool(all(s2.values())), kriteria=s2)
                print(L, '  jemná síť', overeni['prvku'], f'provoz {h2["provoz_vm"]:.1f}/{h2["provoz_napric"]:.1f} mezní {h2["mezni_vm"]:.1f}/{h2["mezni_napric"]:.1f} posun {h2["posun_mm"]:.3f} nat {h2["natoceni_deg"]:.3f}',
                      'OK' if overeni['splneno'] else [n for n, v in s2.items() if not v], flush=True)
                if overeni['splneno']: break
                rez *= 0.9; rez_p *= 0.9
            else: print(L, '  jemná síť selhala', rj); break
        if k >= x.kroky: break
        cen = np.vstack([p[0] for p in pole]); vyuz = np.concatenate([p[1] for p in pole])
        if x.jen_pevnost: blizko_cile = all(pevnost_s(h, 1.5).values())
        else: blizko_cile = all(v for n, v in s.items() if n not in ('posun', 'natoceni')) and h['posun_mm'] <= 1.5 * K.MEZE['posun_mm'] and h['natoceni_deg'] <= 1.5 * K.MEZE['natoceni_deg']
        vr = 0.5 if blizko_cile else 1.5
        hv = ndimage.binary_dilation(PR.do_mrizky(cen[vyuz >= np.quantile(vyuz, 0.75)], lo, shape, H), iterations=4)
        d = ndimage.distance_transform_edt(~new) * H
        add = (d <= vr) & volno & ndimage.binary_dilation(hv & new, iterations=int(round((vr + 1.0) / H)))
        if not add.any(): print(L, 'není kam růst'); break
        new = new | add; lab, n = ndimage.label(new); new = lab == lab[tuple(np.argwhere(r16)[0])]; k += 1
    np.savez_compressed(prac / f'ram-{L}.npz', new=new, r16=r16, lo=lo)
    vysledna, jak = sjednot(telesa + drobne, new, r16, lo)
    hotovo = bool(overeni and overeni['splneno'])
    out = dict(ram=ram['key'], objem_r16_cm3=cm3(r16), hmotnost_r16_g=hmotnost_tisku(r16), objem_cm3=float(vysledna.volume / 1000), hmotnost_g=hmotnost_tisku(new),
               kroky=rows, overeni=overeni, splneno=hotovo, sit=jak, vodotesny=bool(vysledna.is_watertight), kriterium='pevnost' if x.jen_pevnost else ('pevnost a tuhost' + (f' (posun ≤ {K.MEZE["posun_mm"]:g} mm, natočení ≤ {K.MEZE["natoceni_deg"]:g}° – řetězec dlaně)' if x.mez_posun or x.mez_natoceni else '')),
               zatizeni={n: {kk: (vv if not isinstance(vv, np.ndarray) else vv.tolist()) for kk, vv in g['Z'].items()} for sada in sady.values() for g in sada for n in [g['nazev']]})
    print(L, 'výsledek:', jak, f'{out["objem_cm3"]:.1f} cm³ (R16 {out["objem_r16_cm3"]:.1f}), tisk {out["hmotnost_g"]:.0f} g (R16 {out["hmotnost_r16_g"]:.0f} g)', 'SPLNĚNO' if hotovo else 'NESPLNĚNO', flush=True)
    vysledna.export(prac / f'ram-{L:02d}.stl')
    out['ploch'] = int(len(vysledna.faces))
    if not x.bez_zapisu:
        zapis_stl(vysledna, L, x.etapa)
        f = Path(x.vystup); R = json.loads(f.read_text()) if f.exists() else {}
        if 'r16' in R.get(str(L), {}): out['r16'] = R[str(L)]['r16']   # srovnání s R16 (--jen-r16) růst nepřepisuje
        R[str(L)] = out; f.write_text(json.dumps(R, ensure_ascii=False, indent=1))

if __name__ == '__main__': main()
