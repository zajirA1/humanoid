"""Etapa 4 – nový uzavřený trup: nosná skříň = korpus + přední a zadní deska na šrouby (návrh CSG, kontrola mezer, MKP).

python3 -I kontrola/pevnost/trup_skrin.py navrh            sestaví díly, ořízne je do volného prostoru, uloží do pracovní složky
python3 -I kontrola/pevnost/trup_skrin.py mkp [--kroky 6]  MKP (obě kyčle / jedna noha / pád), případný růst korpusu, ověření jemnou sítí, výstupy

Korpus = rám R16 (očištěný od průniků do baterie, řízení a serva krku) + boční stěny skříně (dole šikmé k úchytům kyčlí, nahoře svislé),
doplněné desky dna a stropu, bloky a zadní stěny úchytů ramenních serv, nálitky pro šrouby desek. Přední a zadní deska (2,5 mm s žebry)
se šroubují 10 šrouby M3 do nálitků (zalisované matice) a uzavírají skříň na krut. Souřadnice trupu, mm; robot hledí k −y.
V MKP drží desky s korpusem jen v nálitcích (1 mm mezera jinde) – bezpečná strana.
"""
import sys, json, argparse
from pathlib import Path
import numpy as np
from scipy import ndimage
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import r16
import prepocet as P, kriteria as K
import paze as PZ, prostor as PR, mkp as MK, ram_rust as RR
H = 0.5
PRAC = Path('/tmp/trup'); PRAC.mkdir(exist_ok=True)
# ---- parametry návrhu ----
Y0, Y1 = -44.5, 53.5                      # přední a zadní rovina korpusu
T_DESKA = 2.5                             # tloušťka přední a zadní desky
OBRYS = [(-68, 404), (68, 404), (68, 408), (47.0, 447), (47.0, 479.5), (-47.0, 479.5), (-47.0, 447), (-68, 408)]     # vnější obrys skříně (x, z)
STENA = 3.0
VNITREK = [(-64.87, 407.5), (64.87, 407.5), (44.0, 446.26), (44.0, 476), (-44.0, 476), (-44.0, 446.26)]             # vnitřní obrys (stěna 3 mm, dno a strop 3,5 mm)
DNO = 404.0                                                                                                        # spodní plocha dna skříně (z)
NALITKY = [(57.3, 411.3), (49.3, 430.0), (40.1, 452.0), (40.1, 472.1), (0.0, 472.1), (0.0, 411.4)]                  # (x, z) nálitků, zrcadlí se v x
D_NALITEK, L_NALITEK, D_MATICE, L_MATICE, D_SROUB = 8.5, 12.0, 4.0, 6.5, 3.4
BLOK = dict(x=(47.0, 59.5), y=(36.5, Y1), z=(452.0, 498.5))                                                          # blok úchytu ramene přes mezeru k servu
ZADNI_STENA = dict(x=(59.5, 97.0), y=(36.5, 40.5), z=(452.0, 498.5)); OKNO = dict(x=(66.0, 88.0), z=(474.0, 490.0)) # stěna za ramenním servem a okno pro kabely
POLICE = dict(x=(59.5, 96.5), y=(4.0, 36.5), z=(465.5, 469.3))                                                       # police pod ramenním servem
KANAL = dict(y=45.5, z=464.0, d=9.0, x=(40.0, 60.5))                                                                 # kabelový kanál z ramene do skříně
ZEBRA_SVISLA = (15.0,); ZEBRO_VODOROVNE = 441.0; ZEBRO_T, ZEBRO_V = 2.4, 4.0
PRUDUCHY = [(-32, 448, 468), (-24, 448, 468), (24, 448, 468), (32, 448, 468)]                                        # (x, z0, z1) svislé průduchy přední desky, šířka 3
VLASTNI_ODECIST = ('XL', 'ST', 'baterie_obalka', 'rizeni_obalka', 'podlozka_baterie', 'pasek_baterie')

def M3():
    import manifold3d; return manifold3d

def man(v, f):
    m3 = M3(); return m3.Manifold(m3.Mesh(np.asarray(v, np.float32), np.asarray(f, np.uint32)))

def tm(m):
    import trimesh
    o = m.to_mesh(); t = trimesh.Trimesh(np.asarray(o.vert_properties)[:, :3], np.asarray(o.tri_verts), process=True)
    return t

def kvadr(x, y, z):
    return M3().Manifold.cube([x[1] - x[0], y[1] - y[0], z[1] - z[0]]).translate([x[0], y[0], z[0]])

def valec_y(x, z, d, y0, y1, n=48):
    return M3().Manifold.cylinder(y1 - y0, d / 2, d / 2, n).rotate([-90, 0, 0]).translate([x, y0, z])     # osa válce z → +y

def valec_x(y, z, d, x0, x1, n=48):
    return M3().Manifold.cylinder(x1 - x0, d / 2, d / 2, n).rotate([0, 90, 0]).translate([x0, y, z])      # osa válce z → +x

def hranol_y(obrys, y0, y1):
    """Hranol s průřezem (x, z) vytažený podél y."""
    m3 = M3(); cs = m3.CrossSection([np.asarray(obrys, np.float64)])
    return m3.Manifold.extrude(cs, y1 - y0).rotate([90, 0, 0]).translate([0, y1, 0])                       # (u, v, w) → (u, −w, v), pak posun

def zrcadli(m): return m + m.mirror([1, 0, 0])

def vlastni_telesa(items, zvetseni=0.25):
    """Vlastní díly trupu (serva, baterie, řízení) jako tělesa mírně zvětšená kolem středu – k odečtení od rámu."""
    import trimesh
    out = None
    for it in items:
        if it['link'] != 22 or it['frame'] or it['kind'] == 'cover' or not it['key'].startswith(VLASTNI_ODECIST): continue
        for c in trimesh.Trimesh(it['v'], it['f'], process=True).split(only_watertight=True):
            if c.volume < 0: c.invert()
            s = c.bounds.mean(0); e = np.maximum(c.extents, 1e-6); v = s + (c.vertices - s) * (1 + 2 * zvetseni / e)
            m = man(v, c.faces)
            if m.is_empty(): continue
            out = m if out is None else out + m
    return out

def srouby_pouzder(items, zvetseni=1.18):
    """Průchozí šrouby pouzder serv (vlastní díly trupu), zvětšené – přidaný materiál je nesmí zalít."""
    import trimesh
    out = None
    for it in items:
        if it['link'] != 22 or 'case_screw' not in it['key']: continue
        for c in trimesh.Trimesh(it['v'], it['f'], process=True).split(only_watertight=True):
            if c.volume < 0: c.invert()
            s = c.bounds.mean(0); m = man(s + (c.vertices - s) * zvetseni, c.faces)
            if not m.is_empty(): out = m if out is None else out + m
    return out

def okna_desek(r16, lo):
    """Otvory ve dnu a stropu R16 (průchody kabelů) jako kvádry, aby je nové desky nezakryly."""
    okna = []
    for z0, z1 in ((403.5, 408.0), (475.5, 480.0)):
        k = int(round((0.5 * (z0 + z1) - lo[2]) / H)); s = r16[:, :, k]; d = ndimage.binary_fill_holes(s) & ~s
        lab, n = ndimage.label(ndimage.binary_opening(d, iterations=1))
        for i in range(1, n + 1):
            ii, jj = np.where(lab == i)
            if len(ii) * H * H < 12: continue
            okna.append(kvadr((lo[0] + H * ii.min() - 0.25, lo[0] + H * ii.max() + 0.25), (lo[1] + H * jj.min() - 0.25, lo[1] + H * jj.max() + 0.25), (z0, z1)))
    return okna

def navrh(items, r16_mesh, r16_vox, lo):
    """Sestaví tělesa: korpus (bez ořezu volným prostorem), přední a zadní deska, spojky pro MKP. Vrací dict."""
    m3 = M3(); R = man(r16_mesh.vertices, r16_mesh.faces); own = vlastni_telesa(items)
    Rc = R - own
    prstenec = hranol_y(OBRYS, Y0, Y1) - hranol_y(VNITREK, Y0 - 1, Y1 + 1)
    for o in okna_desek(r16_vox, lo): prstenec = prstenec - o
    blok = kvadr(**BLOK) - valec_x(KANAL['y'], KANAL['z'], KANAL['d'], *KANAL['x'])
    zadni = kvadr(**ZADNI_STENA) - kvadr(OKNO['x'], (ZADNI_STENA['y'][0] - 1, ZADNI_STENA['y'][1] + 1), OKNO['z'])
    ramena = zrcadli(blok + zadni + kvadr(**POLICE))
    kanal = zrcadli(valec_x(KANAL['y'], KANAL['z'], KANAL['d'], *KANAL['x']))
    nal = None; dir_n = None; spoj = None; dir_d = None
    for (x, z) in NALITKY:
        for sx in ((1, -1) if x else (1,)):
            for (ya, yb, ym, yd0, yd1, ys0, ys1) in ((Y0, Y0 + L_NALITEK, Y0, Y0 - T_DESKA - 2, Y0 + 1, Y0 - 1.0, Y0),
                                                    (Y1 - L_NALITEK, Y1, Y1 - L_MATICE, Y1 - 1, Y1 + T_DESKA + 2, Y1, Y1 + 1.0)):
                b = valec_y(sx * x, z, D_NALITEK, ya, yb); nal = b if nal is None else nal + b
                h = valec_y(sx * x, z, D_MATICE, ym if ya == Y0 else Y1 - L_MATICE, (Y0 + L_MATICE) if ya == Y0 else Y1 + 0.01) + valec_y(sx * x, z, 2.6, ya - 0.01, yb + 0.01)
                dir_n = h if dir_n is None else dir_n + h
                d = valec_y(sx * x, z, D_SROUB, yd0, yd1); dir_d = d if dir_d is None else dir_d + d
                s = valec_y(sx * x, z, D_NALITEK, ys0, ys1) - valec_y(sx * x, z, D_SROUB, ys0 - 1, ys1 + 1); spoj = s if spoj is None else spoj + s
    pridane = (prstenec + ramena + nal) - own - srouby_pouzder(items)
    korpus = (Rc + pridane) - dir_n - kanal - hranol_y(OBRYS, Y0 - 30, Y0) - hranol_y(OBRYS, Y1, Y1 + 30)   # uvnitř obrysu desek nic nepřesahuje roviny otvorů
    # desky: plná deska + žebra uvnitř otvoru (žebra se později oříznou podle korpusu)
    def deska(y_out, y_in, smer, pruduchy, port):
        d = hranol_y(OBRYS, min(y_out, y_in), max(y_out, y_in)) - dir_d
        zy = (y_in - smer * 0.2, y_in + smer * ZEBRO_V); zy = (min(zy), max(zy)); zeb = None
        for xr in ZEBRA_SVISLA:
            for sx in (1, -1):
                r = kvadr((sx * xr - ZEBRO_T / 2, sx * xr + ZEBRO_T / 2), zy, (409.0, 474.5)); zeb = r if zeb is None else zeb + r
        zeb = zeb + kvadr((-42.5, 42.5), zy, (ZEBRO_VODOROVNE - ZEBRO_T / 2, ZEBRO_VODOROVNE + ZEBRO_T / 2))
        for (x, z0, z1) in pruduchy: d = d - kvadr((x - 1.5, x + 1.5), (min(y_out, y_in) - 1, max(y_out, y_in) + 1), (z0, z1))
        if port: d = d - kvadr((-7, 7), (min(y_out, y_in) - 1, max(y_out, y_in) + 1), (421, 429))
        return d, zeb
    predni, zeb_p = deska(Y0 - T_DESKA, Y0, +1, PRUDUCHY, False)
    zadni_d, zeb_z = deska(Y1 + T_DESKA, Y1, -1, [], True)
    return dict(korpus=korpus, predni=predni, zadni=zadni_d, zebra_predni=zeb_p, zebra_zadni=zeb_z, spojky=spoj, r16_cisty=Rc, vlastni=own)

def orez(m, povoleno, lo, nazev=''):
    """Odřízne z tělesa m vše mimo povolený prostor (voxely); vrací (těleso, odříznutý objem cm³)."""
    t = tm(m); shape = np.array(povoleno.shape); v = PR.voxelizuj(t.vertices, t.faces, lo - PR.POSUN, shape, H); mimo = v & ~povoleno
    if not mimo.any(): return m, 0.0
    rez = RR.sit_z_voxelu(ndimage.binary_dilation(mimo, iterations=2), lo, plochy=30000)
    out = m
    for c in rez.split(only_watertight=True):
        if c.volume < 0: c.invert()
        out = out - man(c.vertices, c.faces)
    return out, float(mimo.sum()) * H ** 3 / 1000

def nacti_prostor(data, items):
    lo = np.floor(np.array([-112., -78., 300.])) + PR.POSUN; hi = np.array([112., 70., 526.]); f = PRAC / 'prostor.npz'
    if f.exists():
        z = np.load(f)
        if np.allclose(z['lo'], lo) and np.allclose(z['hi'], hi): return lo, hi, z['vl'], z['blizke'], z['daleke']
    vl, bl, da, _ = PR.prekazky2(data, items, 22, lo, hi, H, PR.vsechny_polohy(data), vlastni=lambda it: it['kind'] != 'cover', log=None)
    np.savez_compressed(f, vl=vl, blizke=bl, daleke=da, lo=lo, hi=hi); return lo, hi, vl, bl, da

def priprav():
    data, items = PZ.nacti()
    ram = [it for it in items if it['frame'] and it['link'] == 22][0]; r16_mesh = PR.hlavni_telesa(ram['v'], ram['f'])[0]
    nove = PR.nove_ramy(items, vynech=(22,))
    for it in items:   # staré kryty trupu nahrazují nosné desky
        if it['link'] == 22 and it['kind'] == 'cover': it['zruseno'] = True
    lo, hi, vl, bl, da = nacti_prostor(data, [it for it in items if not it.get('zruseno')]); shape = PR.mrizka(lo, hi, H)
    vl = vl | PR.vlastni_plne(items, 22, lo, shape, H, vyber=lambda it: it['kind'] != 'cover')   # serva a šrouby plně (etapa 6)
    r16 = PR.voxelizuj(r16_mesh.vertices, r16_mesh.faces, lo - PR.POSUN, shape, H)
    return dict(data=data, items=items, r16_mesh=r16_mesh, r16=r16, lo=lo, hi=hi, shape=shape, vl=vl, bl=bl, da=da, nove=nove)

def zesileni(D, volno, t=3.0, g=0.25, prepazky=False):
    """Navržené zesílení pod skříní a u ramen (voxely, jen do volného prostoru `volno`):
    podstavce serv kyčlí – stěny t kolem horních 8 mm serva a nad ním až do dna skříně, deska na horní stěně serva (servo je k ní
    staženo šroubem pouzdra); kýl mezi podstavci – přední a zadní stěna a dno, s dnem skříně uzavřený nosník mezi kyčlemi;
    žlab serva ramene – horní deska, přední stěna a police prodloužená pod celé servo (s policí a zadní stěnou objímá servo);
    příčné přepážky v horní části skříně před servy ramen a za nimi – spojí úchyty obou ramen napříč skříní."""
    items, lo, shape = D['items'], D['lo'], D['shape']
    X, Y, Z = (lo[i] + H * np.arange(shape[i]) for i in range(3))
    def kv(x0, x1, y0, y1, z0, z1): return ((X >= x0) & (X <= x1))[:, None, None] & ((Y >= y0) & (Y <= y1))[None, :, None] & ((Z >= z0) & (Z <= z1))[None, None, :]
    def bb(owner):
        v = np.vstack([it['v'] for it in items if it['link'] == 22 and not it['frame'] and it['owner'] == owner and it['kind'] == 'cad' and 'screw' not in it['key']])
        return v.min(0), v.max(0)
    out = np.zeros(shape, bool)
    for o in (2, 12):   # podstavce kyčlí
        a, b = bb(o)
        out |= kv(a[0] - g - t, b[0] + g + t, a[1] - g - t, b[1] + g + t, b[2] - 8.0, DNO + 2.0) & ~kv(a[0] - g, b[0] + g, a[1] - g, b[1] + g, b[2] - 9.0, b[2] + g) \
               & ~kv(a[0] - g, b[0] + g, a[1] - g, b[1] + g, b[2] + g + t, DNO - 1.0)
    # kýl jen mezi servy: od vnitřní stěny levého podstavce k vnitřní stěně pravého (do 0.17.0 sahal o t dovnitř obou serv – oprava etapy 6)
    a2, b2 = bb(2); a1, b1 = bb(12); y0, y1 = max(a2[1], a1[1]), min(b2[1], b1[1]); z0 = min(b2[2], b1[2]) - 8.0; xa, xb = b1[0] + g, a2[0] - g
    out |= kv(xa, xb, y0 - g - t, y0 - g, z0, DNO + 2.0) | kv(xa, xb, y1 + g, y1 + g + t, z0, DNO + 2.0) | kv(xa, xb, y0 - g - t, y1 + g + t, z0, z0 + t)   # kýl
    for o in (8, 18):   # žlaby ramen
        a, b = bb(o); vnitrni, vnejsi = (BLOK['x'][0], b[0] - 2.0) if a[0] > 0 else (a[0] + 2.0, -BLOK['x'][0])
        out |= kv(vnitrni, vnejsi, a[1] - g - t, b[1] + g + t + 2.0, b[2] + g, b[2] + g + t) | kv(vnitrni, vnejsi, a[1] - g - t, a[1] - g, a[2] - g - t - 0.5, b[2] + g + t) \
               | kv(vnitrni, vnejsi, a[1] - g - t, b[1] + g, a[2] - g - t - 0.5, a[2] - g)
    if prepazky:
        from matplotlib.path import Path as MP
        XX, ZZ = np.meshgrid(X, Z, indexing='ij'); uvnitr = MP(np.array(VNITREK)).contains_points(np.c_[XX.ravel(), ZZ.ravel()]).reshape(XX.shape)
        a, b = bb(8); pr = np.zeros(shape, bool)
        for yy in (a[1] - g - t, b[1] + g): pr |= kv(-60.0, 60.0, yy, yy + t, 447.0, 482.0)
        out |= pr & uvnitr[:, None, :]
    return out & volno

def cmd_navrh(x):
    D = priprav(); lo, shape = D['lo'], D['shape']; print('nové rámy jako překážky:', D['nove'], flush=True)
    volno = PR.volno2(D['vl'], D['bl'], D['da'], H, lo, odstup_vlastni=0.2)   # navržené dosedací plochy mají k vlastním dílům vůli 0,25 mm (odečtené zvětšené díly)
    N = navrh(D['items'], D['r16_mesh'], D['r16'], lo)
    rc = tm(N['r16_cisty']); povoleno = volno | PR.voxelizuj(rc.vertices, rc.faces, lo - PR.POSUN, shape, H)   # materiál R16 zůstává, nové jen do volného prostoru
    out = {}
    korpus, odr = orez(N['korpus'], povoleno, lo); tk = tm(korpus); kv = PR.voxelizuj(tk.vertices, tk.faces, lo - PR.POSUN, shape, H)
    okoli = ndimage.binary_dilation(kv, iterations=2)   # žebra desek aspoň 1 mm od korpusu
    dily = dict(korpus=(korpus, odr))
    for n in ('predni', 'zadni'):
        d, o1 = orez(N[n], volno, lo); z, o2 = orez(N['zebra_' + n], volno & ~okoli, lo); dily[n] = (d + z, o1 + o2)
    for n, (m, odr) in dily.items():
        t = tm(m); out[n] = dict(objem_cm3=float(m.volume() / 1000), odriznuto_cm3=odr, vodotesny=bool(t.is_watertight), ploch=int(len(t.faces)))
        t.export(PRAC / f'{n}.stl'); print(n, out[n], flush=True)
    out['prunik_mm3'] = dict(predni=float((dily['korpus'][0] ^ dily['predni'][0]).volume()), zadni=float((dily['korpus'][0] ^ dily['zadni'][0]).volume())); print('průniky desek s korpusem', out['prunik_mm3'])
    tm(N['spojky']).export(PRAC / 'spojky.stl'); tm(N['r16_cisty']).export(PRAC / 'r16_cisty.stl')
    out['r16_cm3'] = float(D['r16_mesh'].volume / 1000); out['r16_cisty_cm3'] = float(N['r16_cisty'].volume() / 1000)
    (PRAC / 'navrh.json').write_text(json.dumps(out, ensure_ascii=False, indent=1)); print(out['r16_cm3'], out['r16_cisty_cm3'])

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('prikaz', choices=['navrh', 'mkp']); a.add_argument('--kroky', type=int, default=6); a.add_argument('--pokracuj', action='store_true'); a.add_argument('--bez-rustu', action='store_true', help='jen ověření jemnou sítí, tuhost jen na obou nohou'); x = a.parse_args()
    if x.prikaz == 'navrh': cmd_navrh(x)
    else:
        import trup_skrin_mkp; trup_skrin_mkp.main(x)
