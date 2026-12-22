"""Stránka R17 – vydání pevnostních etap v simulátoru (etapa 8).

python3 -I zdroj/revize/stranka_r17.py [--vstup web/app/emil-h22.html] [--vystup web/app/emil-h22.html]

Na stránku R16 (aplikace 0.22) nanese:
 - pracovní sestavu R17: nové rámy článků 0–10 a 12–20 (pravé = zrcadlo levých, ověřeno shodou vrcholů) a skříň trupu
   (korpus + přední a zadní deska) z platných STL (web/app/tisk/pevnost/platne.txt), kryty trupu R16 pryč; sítě beze
   zjednodušení v bloku r17Data ve formátu readCAD (rozlišení 0,01 mm),
 - hmotnosti článků a výchozí pohyb přelezu R17 (doladěný přelez, zdroj/revize/R17/pohyb.json z oficiální kontroly),
 - statiku (zdroj/r15/statika.js), jmenovitou dynamiku po polohách (zdroj/revize/R17/dynamika.json), srovnávací mezery
   (vychozi*.json R17) a mračna bodů pro odhad mezer v prohlížeči z geometrie R17,
 - časování přelezu R17 (zdroj/revize/R17/tempo-schodu.json z kontrola/tempo_schodu.py --revize R17),
 - horní oddíl revize R17 (oddíl R16 uvnitř jako předchozí revize), texty a verzi aplikace.
Vstupy: zdroj/revize/revize_pevnost.py (data, kontrola), H22_DATA=zdroj/revize/R17/data python3 -I zdroj/r15/dynamika.py …,
kontrola/rozpis.py a kontrola/tempo_schodu.py. Nic nenasazuje; kontrola/data přepne na R17 příkaz --data (spolu se stránkou).
"""
import sys, os, re, json, gzip, html as H, argparse, subprocess, tempfile, datetime, shutil
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; TU = Path(__file__).resolve().parent
R16 = ROOT / 'zdroj/revize/R16/data'; D17 = ROOT / 'zdroj/revize/R17/data'; O17 = Path(os.environ.get('H22_R17_VYSLEDKY') or ROOT / 'zdroj/revize/R17')   # zkušební běh: jiná složka výsledků
TISK = ROOT / 'web/app/tisk/pevnost'; UK = ROOT / 'zdroj/pevnost/ukoly'; STRANKA = ROOT / 'web/app/emil-h22.html'
REV, PREV = 'R17', 'R16'
VERZE_NOVA = 'EMIL H22 / R17 · APLIKACE 0.23.0'
sys.path.insert(0, str(TU)); import nova_revize as NR   # get_block, set_block, sub1, cz, pct
cz, pct, get_block, set_block, sub1 = NR.cz, NR.pct, NR.get_block, NR.set_block, NR.sub1
# změny r14ui.js (zdroj/uprava-kloubu) nanesené i na hotovou stránku: skříň trupu se přetvoří jen o úpravu nad základ revize
R14UI = [('function r14RamObl(ef){const out=[];for(const key in ef){const j=+key,e=ef[key];if(!(j>=0&&j<22))continue;const d=e.d||[0,0,0],E=e.E||[0,0,0];', "// rám s příznakem zapeceno (R17: skříň trupu navržená kolem serv už posunutých o základ revize) se přetvoří jen o úpravu navíc,\n// oblasti z dílů serv posunutých o základ (stejně jako kontrola/ram.py rozdil a poloha_se_zakladem)\nfunction r14RamRozdil(ef){const out={},v=(e,k)=>k==='d'?(e.d||[0,0,0]):(e.E||(e.carry?(e.d||[0,0,0]):[0,0,0]));for(const k of new Set([...Object.keys(ef||{}),...Object.keys(r14Zaklad)])){const e=(ef||{})[k]||{},z=r14Zaklad[k]||{};\n const d=sub(v(e,'d'),v(z,'d')),E=sub(v(e,'E'),v(z,'E'));if(norm(d)>=.05||norm(E)>=.05)out[k]={d,E}}return out}\nfunction r14RamObl(ef,zak){const out=[];for(const key in ef){const j=+key,e=ef[key];if(!(j>=0&&j<22))continue;const d=e.d||[0,0,0],E=e.E||[0,0,0];"), ('  r9RenderItems.forEach((o,k)=>{if(o.owner!==j||!kde.includes(o.link)||o.frame)return;const b=r14ItemBox(k);if(!b)return;any=true;for(let a=0;a<3;a++){lo[a]=Math.min(lo[a],b[0][a]);hi[a]=Math.max(hi[a],b[1][a])}});', '  r9RenderItems.forEach((o,k)=>{if(o.owner!==j||!kde.includes(o.link)||o.frame)return;const b=r14ItemBox(k);if(!b)return;any=true;const z=zak&&zak[j],s=z?(o.link===j?sub(z.d||[0,0,0],z.E||[0,0,0]):(z.d||[0,0,0])):[0,0,0];for(let a=0;a<3;a++){lo[a]=Math.min(lo[a],b[0][a]+s[a]);hi[a]=Math.max(hi[a],b[1][a]+s[a])}});'), ('function r14RamDeform(obl){r9RenderItems.forEach((o,k)=>{if(!o.frame)return;const L=obl.filter(b=>b.link===o.link);', 'function r14RamDeform(obl,oblZ){r9RenderItems.forEach((o,k)=>{if(!o.frame)return;const L=(o.zapeceno?(oblZ||[]):obl).filter(b=>b.link===o.link);'), ("function r14RamPlan(ef,hned){if(!r14Ram)return;const obl=r14RamObl(ef),sig=JSON.stringify(obl);if(sig===r14RamSig&&!hned)return;clearTimeout(r14RamT);\n const run=()=>{r14RamSig=sig;r14RamDeform(obl);if(typeof render==='function')render()};if(hned||!obl.length)run();else r14RamT=setTimeout(run,180)}", "function r14RamPlan(ef,hned){if(!r14Ram)return;const obl=r14RamObl(ef),oblZ=r9RenderItems.some(o=>o.zapeceno)?r14RamObl(r14RamRozdil(ef),r14Zaklad):[],sig=JSON.stringify([obl,oblZ]);if(sig===r14RamSig&&!hned)return;clearTimeout(r14RamT);\n const run=()=>{r14RamSig=sig;r14RamDeform(obl,oblZ);if(typeof render==='function')render()};if(hned||!(obl.length||oblZ.length))run();else r14RamT=setTimeout(run,180)}")]
MASA = [("  const toolPair=typeof r11PickupToolItems==='function'?0.067840557:0;",
         "  const toolPair=typeof r11PickupToolItems==='function'&&r11PickupToolItems().length?0.067840557:0;"),
        ("    mode==='pickup'?fmt(bare+toolPair,3)+' kg s párem úchopových nástavců.':",
         "    mode==='pickup'?fmt(bare+toolPair,3)+(toolPair?' kg s párem úchopových nástavců.':' kg bez úchopových nástavců (ruka bere přímo).'):"),
        ("Hmotnosti upravených dílů vycházejí z objemu CAD a předpokládané hustoty materiálu. Vlastní výtisky je potřeba zvážit.",
         "Hmotnosti upravených dílů vycházejí z objemu CAD a předpokládané hustoty materiálu, u nových rámů R17 z odhadu tisku (5 obvodů, 40 % gyroid, PETG). Vlastní výtisky je potřeba zvážit.")]
NAZVY = ['krk', 'hlava', 'kyčel – otočný díl', 'kyčel – boční díl', 'stehno', 'holeň', 'kotník', 'chodidlo', 'rameno', 'paže', 'předloktí', 'ruka (čelisti)']

def log(*a): print('[R17 stránka]', *a, flush=True)

# ---------- sítě ----------
def zz(a): a = np.asarray(a, np.int64); return (a << 1) ^ (a >> 63)
def varint(vals, out):
    for z in vals:
        z = int(z)
        while True:
            b = z & 127; z >>= 7
            if z: out.append(b | 128)
            else: out.append(b); break
def morton(V, F):
    """pořadí vrcholů podle Mortonovy křivky (menší rozdíly mezi sousedy → menší blok), trojúhelníky od nejmenšího indexu (orientace zachována)"""
    V = np.asarray(V, float); F = np.asarray(F, np.int64).reshape(-1, 3)
    q = ((V - V.min(0)) / max(1e-9, float((V.max(0) - V.min(0)).max())) * 1023).astype(np.int64)
    def sp(x):
        x = (x | (x << 16)) & 0x030000FF; x = (x | (x << 8)) & 0x0300F00F; x = (x | (x << 4)) & 0x030C30C3; return (x | (x << 2)) & 0x09249249
    order = np.argsort(sp(q[:, 0]) | (sp(q[:, 1]) << 1) | (sp(q[:, 2]) << 2), kind='stable')
    inv = np.empty_like(order); inv[order] = np.arange(len(order)); V2 = V[order]; F2 = inv[F]
    r = np.argmin(F2, 1); F2 = np.stack([F2[np.arange(len(F2)), (r + k) % 3] for k in range(3)], 1)
    return V2, F2[np.lexsort((F2[:, 2], F2[:, 1], F2[:, 0]))]
def zakoduj(meshes, scale=100):
    """{klíč: (V, F)} → {span, packed, n, scaleMap} pro readCAD na stránce (zigzag varint po osách, indexy po rozdílech, raw DEFLATE, base64)"""
    import zlib, base64
    out = bytearray(); span = {}; sm = {}
    for k, (V, F) in meshes.items():
        off = len(out); Q = np.rint(np.asarray(V) * scale).astype(np.int64)
        for a in range(3): varint(zz(np.diff(np.r_[0, Q[:, a]])), out)
        f = np.asarray(F, np.int64).reshape(-1)
        if len(Q) >= 65536: raise ValueError(f'{k}: víc než 65535 vrcholů (stránka má 16bitové indexy)')
        varint(zz(np.diff(np.r_[0, f])), out); span[k] = [len(Q), len(f), off, len(out) - off]; sm[k] = scale
    c = zlib.compressobj(9, zlib.DEFLATED, -15); packed = c.compress(bytes(out)) + c.flush()
    return dict(span=span, packed=base64.b64encode(packed).decode('ascii'), n=len(out), scaleMap=sm)
def platne_stl():
    sys.path.insert(0, str(TU)); import revize_pevnost as RP
    return RP.platne_stl()
def site_r17():
    """sítě pro stránku: levé rámy 2–10, krk 0, hlava 1, korpus a desky trupu; ověří, že pravé STL jsou zrcadlem levých"""
    import trimesh
    S = platne_stl(); meshes = {}; ramy = {}; zdroje = {}
    def nacti(jm): m = trimesh.load(TISK / jm, process=True); return np.asarray(m.vertices, float), np.asarray(m.faces, np.int64)
    for L in (0, 1, *range(2, 11)):
        V, F = nacti(S[(L, None)]); k = f'r17_ram_{L:02d}'; meshes[k] = morton(V, F); zdroje[k] = S[(L, None)]; ramy[str(L)] = k
        if 2 <= L <= 10:
            Vp, Fp = nacti(S[(L + 10, None)]); a = np.round(V * [-1, 1, 1], 4); b = np.round(Vp, 4)
            if len(a) != len(b) or np.abs(a[np.lexsort(a.T[::-1])] - b[np.lexsort(b.T[::-1])]).max() > 1e-4:
                raise ValueError(f'{S[(L + 10, None)]} není zrcadlem {S[(L, None)]}')
            ramy[str(L + 10)] = k; zdroje[k + '_p'] = S[(L + 10, None)]
    for cast in ('korpus', 'predni', 'zadni'):
        V, F = nacti(S[(22, cast)]); k = f'r17_trup_{cast}'; meshes[k] = morton(V, F); zdroje[k] = S[(22, cast)]
    ramy['22'] = 'r17_trup_korpus'
    return meshes, ramy, zdroje

def katalog_r17(zdroje):
    """pro panel dílů: které karty katalogu R16 R17 nahradila (→ platná STL z katalogu pevnosti), které zrušila, a názvy nových dílů v modelu"""
    sys.path.insert(0, str(ROOT / 'kontrola/pevnost')); import tisk_ramu as TR
    S = platne_stl(); nahr = {}; dily = {}
    for L in (0, 1, *range(2, 11), *range(12, 21)):
        idk = f'ram-{L:02d}' + ('' if L in (0, 1) else ('-l' if L < 12 else '-p')); nahr[idk] = [S[(L, None)]]
    nahr['ram-22'] = [S[(22, c)] for c in ('korpus', 'predni', 'zadni')]
    for k, f in zdroje.items():
        if k.endswith('_p'): continue
        if k.startswith('r17_ram_'):
            L = int(k[-2:]); dily[k] = dict(nazev=TR.NAZVY[L], stl=[f], stl_p=zdroje.get(k + '_p'))
        else: dily[k] = dict(nazev=TR.TRUP[k.split('_')[-1]], stl=[f])
    zrus = ['r12-r8-chest', 'r12-r8-back', 'r8-vent-l0-l', 'r8-vent-l1-l', 'r8-rear-rib-l-l', 'r8-vent-r0-p', 'r8-vent-r1-p', 'r8-rear-rib-r-p']
    return dict(nahrazeno=nahr, zruseno=zrus, dily=dily)

# ---------- mračna bodů pro odhad mezer v prohlížeči (r14engine.clearance) ----------
def mracna(items, PAR, n=240):
    """240 bodů na skupinu (článek, druh) nejvzdálenějším výběrem z vrcholů; tag = vlastník dílu serva (posune ho úprava), jinak −1"""
    G = {}
    for it in items:
        kind = 'sleeve' if it['key'] == 'r11_climb_TPU' else ('cover' if it['kind'] == 'cover' else 'body')
        v = np.asarray(it['v'], float).reshape(-1, 3); j = it['owner']
        tag = j if (isinstance(j, int) and j < 22 and it['kind'] == 'cad' and not it['frame']) else -1
        G.setdefault((it['link'], kind), []).append((v, tag))
    order = {'body': 0, 'cover': 1, 'sleeve': 2}; keys = sorted(G, key=lambda k: (k[0], order[k[1]])); out = []
    for k in keys:
        V = np.vstack([v for v, _ in G[k]]); T = np.concatenate([np.full(len(v), t) for v, t in G[k]])
        V, iu = np.unique(np.round(V, 3), axis=0, return_index=True); T = T[iu]
        sel = [int(np.argmin(V[:, 2] + V[:, 1] * 1e-3 + V[:, 0] * 1e-6))]; d = np.linalg.norm(V - V[sel[0]], axis=1)
        for _ in range(min(n, len(V)) - 1):
            i = int(np.argmax(d)); sel.append(i); d = np.minimum(d, np.linalg.norm(V - V[i], axis=1))
        out.append(dict(link=k[0], kind=k[1], p=[round(float(x), 3) for x in V[sel].reshape(-1)], tag=[int(T[i]) for i in sel]))
    adj = lambda a, b: (a < 22 and PAR[a] == b) or (b < 22 and PAR[b] == a); pairs = []
    for i in range(len(out)):
        for j in range(i + 1, len(out)):
            a, b = out[i], out[j]
            if a['link'] == b['link']: continue
            if adj(a['link'], b['link']) and a['kind'] != 'cover' and b['kind'] != 'cover': continue
            pairs.append([i, j])
    return out, pairs

# ---------- stránka ----------
HOOK_ZA = '}).map(r12Cover);\nfunction shinRunner(radius, halfLength) {'
HOOK = '''}).map(r12Cover);
// R17 (etapa 8 pevnosti): nové rámy a uzavřená skříň trupu v pracovní sestavě; sítě z platných STL (zdroj/revize/stranka_r17.py)
const r17Data=JSON.parse($('r17Data').textContent);window.r17Data=r17Data;
(function(){const ms=readCAD({cad:r17Data.cad});for(const k in ms)sourceMeshes[k]=ms[k];
 const jed=[1,0,0,0,1,0,0,0,1,0,0,0],zrc=[-1,0,0,0,1,0,0,0,1,0,0,0];
 for(const o of r9RenderItems){if(!o.frame)continue;const n=r17Data.ramy[o.link];if(!n)continue;o.key=n;o.t=(o.link>=12&&o.link<=21?zrc:jed).slice();o.r17=1;if(o.link===22)o.zapeceno=1}
 for(const k of r17Data.desky)r9RenderItems.push({key:k,t:jed.slice(),owner:22,link:22,frame:false,minor:false,color:'frame',r17:1});
 for(let i=r9CoverItems.length-1;i>=0;i--)if(r9CoverItems[i].link===22)r9CoverItems.splice(i,1)})();
function shinRunner(radius, halfLength) {'''

def zprava(*, M16, M17, R, V, V16, ROB, ROB16, ratios, rprev, ST, T17, T16, RZ, HZ, slozky):
    """horní oddíl R17 (HTML) + data grafu"""
    n = len(ratios); k = max(range(n), key=lambda i: ratios[i]); emin = min(range(n), key=lambda i: V['env'][i]); smin = min(range(n), key=lambda i: V['self'][i])
    m16 = sum(l[0] for l in M16['LINKS']); m17 = sum(l[0] for l in M17['LINKS'])
    slab = lambda L: sum(1 for o in L if o['marg'] < 15 or o['fnez'] < 5)
    pid = 'rev' + REV; prosla = bool(R.get('proslo'))
    W, Hh, ml, mr, mt, mb = 980, 260, 46, 14, 20, 30; Tt = (n - 1) / HZ
    X = lambda i: ml + (W - ml - mr) * (i / HZ) / Tt; Y = lambda v: mt + (Hh - mt - mb) * (1 - min(v, 1.0))
    g = []
    for v in (0, .25, .5, .75, 1): g.append(f'<line x1="{ml}" x2="{W - mr}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#dbe4dc"/><text x="{ml - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" font-size="11" fill="#5d6f67">{int(v * 100)} %</text>')
    for t in range(0, int(Tt) + 1, 20): g.append(f'<text x="{ml + (W - ml - mr) * t / Tt:.1f}" y="{Hh - mb + 18}" text-anchor="middle" font-size="11" fill="#5d6f67">{t} s</text>')
    path = lambda arr: 'M' + ' L'.join(f'{X(i):.1f} {Y(v):.1f}' for i, v in enumerate(arr))
    svg = (f'<svg id="{pid}Chart" viewBox="0 0 {W} {Hh}" role="img" aria-label="Využití nejzatíženějšího serva při přelezu, {PREV} a {REV}" style="width:100%;height:auto;display:block">' + ''.join(g) +
           f'<path d="{path(rprev)}" fill="none" stroke="#c2571a" stroke-width="2" stroke-linejoin="round"/><path d="{path(ratios)}" fill="none" stroke="#2a78d6" stroke-width="2" stroke-linejoin="round"/>'
           f'<circle cx="{X(k):.1f}" cy="{Y(ratios[k]):.1f}" r="4.5" fill="#2a78d6" stroke="#fcfcfb" stroke-width="2"/><text x="{X(k) - 8:.1f}" y="{Y(ratios[k]) - 8:.1f}" text-anchor="end" font-size="12" fill="#193733">{REV} · {pct(ratios[k])}</text>'
           f'<line id="{pid}Cross" x1="0" x2="0" y1="{mt}" y2="{Hh - mb}" stroke="#193733" visibility="hidden"/><rect id="{pid}Hit" x="{ml}" y="{mt}" width="{W - ml - mr}" height="{Hh - mt - mb}" fill="transparent" style="cursor:pointer"/></svg>')
    D = dict(n=[round(v, 4) for v in ratios], b=[round(v, 4) for v in rprev], hz=HZ, W=W, ml=ml, mr=mr, T=Tt, rev=REV, prev=PREV)
    # tabulky
    rows_k = ''.join(f'<tr><th scope="row">{H.escape(x["nazev"])}</th><td class="{"r13-ok" if x["ok"] else "r13-no"}">{H.escape(x["hodnota"])}</td></tr>' for x in R['kontroly'])
    d16 = json.loads((R16 / 'vychozi-dynamika.json').read_text())
    rows_d = ''.join(f'<tr><th scope="row">{H.escape(kk)}</th><td class="{"r13-ok" if d16.get(kk) else "r13-no"}">{"doběhne" if d16.get(kk) else ("pád" if kk in d16 else "–")}</td>'
                     f'<td class="{"r13-ok" if v.get("uspech") else "r13-no"}">{"doběhne" if v.get("uspech") else "pád"} · {cz(v.get("odchylka_konec_mm", 0), 1)} mm</td></tr>' for kk, v in R['dynamika'].items())
    vyb = T17['vybrany']; zk = next(z['varianty'] for z in T17['zkousky'] if z['delka_s'] == vyb['delka_s'] and z['profil'] == 'běžný')
    rows_t = ''.join(f'<tr><th scope="row">{H.escape(kk)}</th><td class="{"r13-ok" if v["dokoncil"] else "r13-no"}">{"dokončí" if v["dokoncil"] else ("pád v " + cz(v["pad_s"], 1) + " s" if v.get("pad_s") is not None else "nedokončí")}</td>'
                     f'<td>{pct(v["na_mezi"], 1)}</td><td>{cz(v["odchylka_pri_dokonceni_mm"], 0)} mm</td><td>{cz(v["naklon_max_deg"], 1)}°</td></tr>' for kk, v in zk.items())
    zk_jine = ''.join(f'<li>{cz(z["delka_s"], 0)} s: ' + ('všech 7 zkoušek dokončí' if all(v['dokoncil'] for v in z['varianty'].values()) else
                      'nedokončí ' + ', '.join(kk for kk, v in z['varianty'].items() if not v['dokoncil'])) + (f' (prověřeno {len(z["varianty"])} z 7)' if len(z['varianty']) < 7 else '') + '</li>'
                      for z in sorted(T17['zkousky'], key=lambda z: z['delka_s']) if z['delka_s'] != vyb['delka_s'])
    mz = vyb.get('mezery_skutecne_simulace', {})
    rows_m = ''
    for L in range(23):
        if L in (11, 21): continue
        jm = 'trup – skříň' if L == 22 else ((NAZVY[L] if L < 12 else NAZVY[L - 10]) + ('' if L in (0, 1) else (' · L' if L < 12 else ' · P')))
        a, b = M16['LINKS'][L][0], M17['LINKS'][L][0]
        rows_m += f'<tr><th scope="row">{H.escape(jm)}</th><td>{H.escape(slozky.get(L, "–"))}</td><td>{cz(a * 1000, 0)} g</td><td>{cz(b * 1000, 0)} g</td></tr>'
    rz = ''
    if RZ:
        rows_rz = ''.join(f'<tr><th scope="row">{H.escape(d["a"])} × {H.escape(d["b"])}</th><td>{cz(d["mm"], 2)} mm</td><td>{cz(d["cas_s"], 1)} s</td></tr>' for d in RZ.get('dvojice', [])[:12])
        rz = (f'<details><summary>Mezery po dílech {REV}</summary><p>Nejbližší dvojice nezávislých dílů ve výchozím pohybu {REV} ({RZ.get("poloh")} poloh, přesný výpočet ze sítí dílů jako v automatické kontrole):</p>'
              f'<div class="r13-scroll"><table><thead><tr><th>Dvojice dílů</th><th>Minimum</th><th>Čas</th></tr></thead><tbody>{rows_rz}</tbody></table></div>'
              f'<p class="muted">{H.escape(RZ.get("poznamka", ""))} Posun serv ramen je stejný jako v {PREV} a skříň trupu je navržená kolem už posunutých serv, proto rozpis posunutých serv proti vlastnímu rámu tu odpadá '
              '(vůli nových rámů k vlastním dílům ověřila etapa 6 a 7: ≥ 0,5 mm).</p></details>')
    oprava = ''
    E7 = json.loads((O17 / 'mezery-etapa7.json').read_text()) if (O17 / 'mezery-etapa7.json').exists() else None
    PR = json.loads((ROOT / 'zdroj/pevnost/ukoly/prelez-r17-pohyb.json').read_text()) if (ROOT / 'zdroj/pevnost/ukoly/prelez-r17-pohyb.json').exists() else None
    if E7:
        po = (f'Po opravě: nejmenší mezera mezi díly {cz(V["self"][smin], 2)} mm a odstup od schodu {cz(V["env"][emin], 2)} mm (přesně, automatická kontrola výše).')
        upr = ''
        if PR:
            zs = PR['volne']['zasahy']; dq = max((max(abs(v) for v in z['zmena']) for z in zs), default=0)
            okna = lambda pr: ' a '.join(f'{cz(o[0] / 6, 1)}–{cz(o[1] / 6, 1)} s' for o in pr['okna'])
            prub = '; '.join(f'{okna(pr)} (cíl {cz(pr["cil_dily"], 1)} mm mezi díly, {cz(pr["cil_okoli"], 1)} mm od schodu)' for pr in PR['pruchody'])
            jo = [w for pr in PR['pruchody'] for w in pr['J_okna']]
            upr = (f'<p>Oprava (kontrola/pevnost/prelez_r17.py): <b>1.</b> volné končetiny stejným postupem jako automatická kontrola, jen s mezerami z polí – {len(zs)} úseků, '
                   f'klouby pootočené nejvýš o {cz(dq, 1)}°; <b>2.</b> posun pánve jen tam, kde mezera zůstala pod cílem: {prub}. Mezery se při ladění odhadují ze vzdálenostních '
                   f'polí dílů R17 (proti přesnému FCL do 1 mm, proto cíle nad mezí). Statika má strop: poměr momentu k mezi serva (téměř bez tření, μ 0,02) nesmí kvůli mezerám stoupnout nad '
                   f'{cz(100 * PR["pruchody"][0]["j_strop"], 0)} % (nebo nad hodnotu z etapy 7, je-li vyšší); v oknech je nejvýš '
                   + ', '.join(f'{cz(100 * w[3], 0)} %' for w in jo) + ' (předtím ' + ', '.join(f'{cz(100 * w[2], 0)} %' for w in jo) + '). '
                   'Bez stropu se v 48–70 s zvedl na 90 % a robot v MuJoCo při zvedání zadní nohy padal (serva 85 %, hmotnost +10 %).</p>')
        oprava = (f'<details open><summary>Oprava doladěného přelezu – mezery dílů a odstup od schodu</summary>'
                  f'<p>Doladěný přelez z etapy 7 (posun pánve, aby těžší robot nepřetížil serva) s novými rámy neprošel přesnou kontrolou mezer: {H.escape(E7["shrnuti"])}</p>'
                  f'<p>S přelezem {PREV} nové rámy mezery splňují – chyba byla v posunu pánve: volná noha se s pánví posunula proti schodu a opřené končetiny se přizpůsobily jinými úhly. '
                  f'MuJoCo to neodhalí, do schodu v něm narážejí jen chodidla, návleky holení a dlaně.</p>{upr}<p>{po}</p></details>')
    stav = (f'R17 prošlo plnou kontrolou: statika ve všech {n} polohách, přesné mezery ze sítí nových rámů a dynamika {sum(bool(v.get("uspech")) for v in R["dynamika"].values())}/{len(R["dynamika"])} variant.'
            if prosla else 'R17 v plné kontrole NEPROŠLO – podrobnosti v tabulce kontrol níže. Revize se vydává jen k prohlédnutí, stavět podle ní zatím nelze.')
    sec = f'''<section id="{pid}" class="rev-sec" data-revize="{REV}" aria-labelledby="{pid}Title">
<div class="brand">{REV} · SIMULACE A VÝPOČET, FYZICKY ZATÍM NEOVĚŘENO</div>
<h2 id="{pid}Title">Nové rámy a skříň trupu z pevnostních etap</h2>
<p class="r13-lead">{REV} vychází z {PREV} a z pevnostních etap 0–7. Nosné rámy všech článků kromě čelistí jsou nové – dorostlé do pevnosti, ověřené MKP a připravené k tisku (oddíl Pevnost);
trup je uzavřená skříň (korpus s přední a zadní deskou), kryty trupu a úchopové nástavce odpadly. Robot je těžší ({cz(m17, 2)} kg proti {cz(m16, 2)} kg), proto má doladěný přelez
(posun pánve v uzlech) a pomalejší tempo {cz(vyb["delka_s"], 0)} s. Serva, jejich osy a posun serv ramen zůstávají z {PREV}.</p>
<p class="r13-lead">{stav}</p>
<div class="r13-kpis"><div class="r13-kpi"><span>Nejvyšší využití serva</span><b>{pct(ratios[k])}</b><small>{PREV}: {pct(max(rprev))} · statika, tření 0,50</small></div>
<div class="r13-kpi"><span>Mezera mezi díly</span><b>{cz(V["self"][smin], 1)} mm</b><small>{PREV}: {cz(min(V16["self"]), 1)} mm · mez 9 mm</small></div>
<div class="r13-kpi"><span>Odstup dílů od schodu</span><b>{cz(V["env"][emin], 1)} mm</b><small>{PREV}: {cz(min(V16["env"]), 1)} mm · mez 3 mm</small></div>
<div class="r13-kpi"><span>Hmotnost robota</span><b>{cz(m17, 2)} kg</b><small>{PREV}: {cz(m16, 2)} kg</small></div>
<div class="r13-kpi"><span>Tempo přelezu</span><b>{cz(vyb["delka_s"], 0)} s</b><small>{PREV}: {cz(T16["vybrany"]["delka_s"], 0)} s · 7/7 kontaktních zkoušek</small></div>
<div class="r13-kpi"><span>Slabá místa rovnováhy</span><b>{slab(ROB)} poloh</b><small>{PREV}: {slab(ROB16)}</small></div></div>
<details class="rev-more"><summary>Celá zpráva {REV} – graf, rámy a hmotnosti, kontroly, dynamika, tempo a předchozí revize</summary>
<div class="r13-chartwrap"><div class="r13-legend"><span><i style="background:#c2571a"></i>{PREV}</span><span><i style="background:#2a78d6"></i>{REV}</span><span style="color:#5d6f67">Využití nejzatíženějšího serva během přelezu (statika, původní časová osa 190 s), 100 % = pracovní moment.</span></div>{svg}<div id="{pid}Tip" class="rev-tip"></div></div>
<details open><summary>Rámy a hmotnosti článků</summary><div class="r13-scroll"><table><thead><tr><th>Článek</th><th>Rám {REV} (STL k tisku)</th><th>{PREV}</th><th>{REV}</th></tr></thead><tbody>{rows_m}</tbody></table></div>
<p>Hmotnost článku = serva, šrouby a elektronika jako v {PREV} + rám podle tisku (5 obvodů, 40 % gyroid, PETG). Čelisti (ruka) zůstávají z {PREV}. Pravé rámy jsou zrcadlem levých.
Model zobrazuje přesné tiskové sítě (bez zjednodušení); k tisku slouží projekty 3MF v oddílu Pevnost.</p></details>
<details><summary>Plná kontrola {REV}</summary><div class="r13-scroll"><table><thead><tr><th>Kontrola</th><th>{REV}</th></tr></thead><tbody>{rows_k}</tbody></table></div>
<p class="muted">Stejná automatická kontrola jako u úprav kloubů (kontrola/prepocet.py) nad geometrií R17: přesné mezery ze sítí nových rámů, statika s novými hmotnostmi, dynamika v původní časové ose 190 s.</p></details>
<details><summary>Dynamická simulace v původní časové ose ({PREV} → {REV})</summary><div class="r13-scroll"><table><thead><tr><th>Varianta</th><th>{PREV}</th><th>{REV}</th></tr></thead><tbody>{rows_d}</tbody></table></div></details>
<details open><summary>Tempo přelezu {cz(vyb["delka_s"], 0)} s – kontaktní simulace</summary><div class="r13-scroll"><table><thead><tr><th>Zkouška</th><th>Výsledek</th><th>Serva na mezi</th><th>Odchylka trupu</th><th>Největší náklon</th></tr></thead><tbody>{rows_t}</tbody></table></div>
<p>{H.escape(vyb.get("popis_ui", ""))}</p><p>Další prověřené délky (stejný profil a kritéria): </p><ul>{zk_jine}</ul>
<p class="muted">Na stránce se tempo vybírá u přehrávače (Časování schodu). Záznam simulace ukazuje skutečný pohyb robota v MuJoCo, povelové polohy jsou plán.</p></details>
{oprava}{rz}
<details><summary>Co tato revize neověřuje</summary><ul>
<li>Rámy jsou v dynamice i v kontrole mezer tuhé. Průhyb rámů pod zatížením spočítala etapa 7 zvlášť (chodidlo do 10 mm, dlaň do 3 mm v provozu 1,5× simulace); předkorekce průhybu nohou v povelech zatím v pohybu {REV} není.</li>
<li>Zvednutí předmětu rukama bez nástavců (režim Zvednutí v sestavě R17) je pohyb z etapy 7; statika na stránce je výpočet simulátoru, dynamiku ověřil MuJoCo v etapě 7 s předmětem jako bodem v čelistech.</li>
<li>Ostatní pohyby (chůze, sed, tanec, schody) jsou z dřívějších revizí a nové hmotnosti v nich nejsou ověřené dynamikou.</li>
<li>Mezery z prohlížeče (odhad z mračen bodů) přetvoření rámu neznají; přesné hodnoty počítá automatická kontrola. Nejistota geometrie asi ±2 mm.</li>
<li>Fyzicky nic neověřeno – tisk, sestavení a zatěžovací zkouška jsou poslední krok etapy 8.</li></ul></details>
<details class="r15-hist"><summary>Předchozí revize {PREV}</summary>'''
    return sec, D

def main():
    a = argparse.ArgumentParser(); a.add_argument('--vstup', default=str(STRANKA)); a.add_argument('--vystup', default=str(STRANKA)); x = a.parse_args()
    s = Path(x.vstup).read_text(encoding='utf-8')
    P14 = get_block(s, 'r14Data')
    if P14.get('revize') != PREV: sys.exit(f'stránka je {P14.get("revize")}, čekám {PREV}')
    M16 = json.loads((R16 / 'model.json').read_text()); M17 = json.loads((D17 / 'model.json').read_text())
    R = json.loads((O17 / 'kontrola-vysledek.json').read_text()); V = json.loads((D17 / 'vychozi.json').read_text()); ROB = json.loads((D17 / 'vychozi-robustnost.json').read_text())
    V16 = json.loads((R16 / 'vychozi.json').read_text()); ROB16 = json.loads((R16 / 'vychozi-robustnost.json').read_text())
    Q = json.loads((O17 / 'pohyb.json').read_text()); DYN = json.loads((O17 / 'dynamika.json').read_text()); T17 = json.loads((O17 / 'tempo-schodu.json').read_text())
    RZ = json.loads((O17 / 'rozpis.json').read_text()) if (O17 / 'rozpis.json').exists() else None
    T16 = get_block(s, 'h22TempoData'); HZ = M17['hz']; JN = M17['JN']; n = len(Q['q'])
    if T17.get('revize') != REV: sys.exit('časování není R17')
    if not np.allclose(Q['q'], M17['q'], atol=1e-5): sys.exit('pohyb z kontroly neodpovídá modelu R17')
    with tempfile.TemporaryDirectory() as d:
        o = Path(d) / 's.json'; subprocess.run(['node', str(ROOT / 'zdroj/r15/statika.js'), str(D17 / 'model.json'), str(O17 / 'pohyb.json'), str(o)], check=True, capture_output=True)
        ST = json.loads(o.read_text())
    if not all(ST): sys.exit('statika: poloha bez rovnováhy')
    log('statika', n, 'poloh, max', round(max(x['s'] for x in ST), 4))
    # ---- sítě a mračna ----
    meshes, ramy, zdroje = site_r17(); cad = zakoduj(meshes)
    log('sítě R17:', len(meshes), 'blok', round(len(cad['packed']) / 1e6, 2), 'MB')
    items = json.load(gzip.open(D17 / 'geometrie.json.gz', 'rt')); CL, PAIRS = mracna(items, M17['PAR'])
    log('mračna', len(CL), 'skupin, dvojic', len(PAIRS))
    r17 = dict(revize=REV, cad=cad, ramy=ramy, desky=['r17_trup_predni', 'r17_trup_zadni'], zdroje=zdroje, katalog=katalog_r17(zdroje))
    m = re.search(r'<script id="data" type="application/json">', s); e = s.index('</script>', m.end()) + len('</script>')
    s = s[:e] + '<script type="application/json" id="r17Data">' + json.dumps(r17, separators=(',', ':'), ensure_ascii=False) + '</script>' + s[e:]
    s = sub1(s, re.escape(HOOK_ZA), HOOK)
    for a_, b_ in R14UI:
        if b_ not in s:
            if s.count(a_) != 1: sys.exit('r14ui na stránce nesouhlasí: ' + a_[:70])
            s = s.replace(a_, b_)
    # ---- přelez: polohy a zatížení ----
    C = get_block(s, 'r9ClimbData'); stare_q = [p['q'] for p in C['poses']]
    for i, p in enumerate(C['poses']): p['q'] = [round(float(v), 6) for v in Q['q'][i]]; p['rt'] = [round(float(v), 9) for v in Q['rt'][i]]
    s = set_block(s, 'r9ClimbData', C)
    Lold = get_block(s, 'r9LoadsData'); rprev = [l['ratio'] for l in Lold['climb']['loads']]; loads = []
    for i, xx in enumerate(ST):
        F = {int(k): v for k, v in xx['F'].items()}; lN, rN = F.get(10, 0.0), F.get(20, 0.0)
        loads.append(dict(tau=xx['tau'], ratio=xx['s'], cm=xx['com'], joint=JN[xx['j']], palmN=round(max(lN, rN), 3), rightN=round(rN, 3), leftN=round(lN, 3),
                          margin=round(ROB[i]['marg'], 3), kneeN=[round(F.get(5, 0.0), 2), round(F.get(15, 0.0), 2)], footN=[round(F.get(7, 0.0), 2), round(F.get(17, 0.0), 2)],
                          moving=DYN['pomer'][i], movingTau=DYN['moment'][i]))
    ratios = [l['ratio'] for l in loads]; k = max(range(n), key=lambda i: ratios[i]); by = {}
    for ph in sorted(set(p['phase'] for p in C['poses'])):
        idx = [i for i, p in enumerate(C['poses']) if p['phase'] == ph]; kk = max(idx, key=lambda i: ratios[i])
        by[str(ph)] = dict(peak=[ratios[kk], kk, loads[kk]['joint']], failed=[], over=0, evaluated=len(idx))
    Lold['climb'] = dict(loads=loads, check=dict(peak=[ratios[k], k, loads[k]['joint']], failed=[], over=sum(r > 1 for r in ratios), evaluated=n), byPhase=by)
    Lold['climbSummary'] = f'{REV} · {n} / {n} poloh s rovnováhou · maximum {pct(ratios[k])} při součiniteli tření 0,50.'
    if 'massKg' in Lold: Lold['massKg'] = round(sum(l[0] for l in M17['LINKS']), 4)
    s = set_block(s, 'r9LoadsData', Lold)
    emin = min(range(n), key=lambda i: V['env'][i]); smin = min(range(n), key=lambda i: V['self'][i])
    Gd = get_block(s, 'r9GeometryData'); Gd['climb']['minima']['environment'].update(mm=round(V['env'][emin], 3), frame=emin); s = set_block(s, 'r9GeometryData', Gd)
    Cl = get_block(s, 'r12ClearanceData')
    for c in Cl['cases']:
        if c['name'] == 'climb': c['minMm'] = round(V['self'][smin], 4); c['nearFrames'] = sum(v < 10 for v in V['self'])
    Cl['summaryCs'] = re.sub(r'^R\d+: .*?(?=R13 nahrazuje)', '', Cl['summaryCs'])
    Cl['summaryCs'] = (f'{REV}: přelez schodu 21 cm s novými rámy má nejmenší mezeru mezi díly {cz(V["self"][smin], 2)} mm a odstup od schodu {cz(V["env"][emin], 2)} mm '
                       f'(přesný výpočet ze sítí v automatické kontrole). Rozpis přelezu po dílech je v oddílu {REV} nahoře; dialog níže (ostatní pohyby) je z R13 – se starými rámy. ' + Cl['summaryCs'])
    s = set_block(s, 'r12ClearanceData', Cl)
    # ---- časování přelezu ----
    for key in ('vybrany',):
        tt = T17[key]['casy_s']
        if len(tt) != n or tt[0] != 0 or any(b <= a_ for a_, b in zip(tt, tt[1:])): sys.exit('neplatná časová osa R17')
        if len(T17[key].get('moment', [])) != n or not T17[key].get('zaznam'): sys.exit('neúplné časování R17')
    s = set_block(s, 'h22TempoData', T17)
    s = sub1(s, re.escape('Pro rychlý kontrolovaný profil obnov výchozí R16.'), "Pro ověřené časování obnov výchozí '+tempoData.revize+'.")
    # ---- model pro úpravy kloubů ----
    HIST = P14.get('historie') or []
    for h in HIST:
        if h.get('aktualni'): h['aktualni'] = False; h['popis'] += ' (rámy R16 – v R17 se archivní pohyb nenačítá)'
    vyb = T17['vybrany']
    HIST.append(dict(rev=REV, datum=datetime.date.today().isoformat(), popis=f'Nové rámy a skříň trupu z pevnostních etap, {cz(sum(l[0] for l in M17["LINKS"]), 2)} kg, doladěný přelez (tempo {cz(vyb["delka_s"], 0)} s).',
                     max=round(ratios[k], 4), self=round(V['self'][smin], 2), env=round(V['env'][emin], 2),
                     dyn=f"{sum(bool(v.get('uspech')) for v in R['dynamika'].values())}/{len(R['dynamika'])} variant doběhne", zaklad=M17.get('zaklad', {}), aktualni=True))
    P14.update(links=[[float(v) for v in l] for l in M17['LINKS']], ref=ratios, selfBase=[round(v, 3) for v in V['self']], envBase=[round(v, 3) for v in V['env']],
               revize=REV, historie=HIST, zaklad=M17.get('zaklad', {}), hz=HZ, clouds=CL, pairs=PAIRS)
    s = set_block(s, 'r14Data', P14)
    # hmotnosti pro statiku ostatních pohybů a jádro úprav kloubů v prohlížeči (r10MassModels.r9 = pracovní sestava)
    i = s.index('r10MassModels = {'); j = s.index(';', i); MM = json.loads(s[i + len('r10MassModels = '):j])
    MM['r9']['links'] = [[float(v) for v in l] for l in M17['LINKS']]
    s = s[:i] + 'r10MassModels = ' + json.dumps(MM, separators=(',', ':')) + s[j:]
    for a_, b_ in MASA:
        if b_ not in s:
            if s.count(a_) != 1: sys.exit('popis hmotnosti nesouhlasí: ' + a_[:60])
            s = s.replace(a_, b_)
    # ---- texty ----
    s = sub1(s, r'<title>Emil H22 R\d+ · [^<]*</title>', f'<title>Emil H22 {REV} · nové rámy a skříň trupu, přelez schodu 21 cm</title>')
    s = sub1(s, r'<div class="brand">EMIL H22 / R\d+ · APLIKACE [\d.]+</div>', f'<div class="brand">{VERZE_NOVA}</div>')
    s = sub1(s, r'<option value="r9" selected>R\d+ · pracovní sestava \(přelez 21 cm\)</option>', f'<option value="r9" selected>{REV} · pracovní sestava (přelez 21 cm)</option>')
    s = sub1(s, r'<option value="r9">Emil H22 R\d+</option>', f'<option value="r9">Emil H22 {REV}</option>')
    s = sub1(s, r'"R\d+ · Rovnováha vyšla ve všech[^"]*"', json.dumps(f'{REV} · Rovnováha vyšla ve všech {n} polohách, nejvyšší statické využití pohonu je {pct(ratios[k])}. '
             f'Díly, které se schodu dotýkat nemají, od něj drží nejméně {cz(V["env"][emin], 1)} mm. Nové rámy a skříň trupu z pevnostních etap, hmotnost {cz(sum(l[0] for l in M17["LINKS"]), 2)} kg. '
             'Jde o simulaci, fyzický přelez potvrzený není.', ensure_ascii=False))
    s = sub1(s, r"'R\d+ · statický moment při nejvýhodnějším rozdělení sil mezi opory", f"'{REV} · statický moment při nejvýhodnějším rozdělení sil mezi opory")
    s = sub1(s, r"vk\('Dynamická simulace R\d+ · špička momentu serva'", f"vk('Dynamická simulace {REV} · špička momentu serva'")
    s = sub1(s, r"link\.download='Emil-H22-R\d+-prelez-21cm\.html'", f"link.download='Emil-H22-{REV}-prelez-21cm.html'")
    s = sub1(s, r'zvolte pracovní sestavu R\d+ \(konstrukce R12[^)]*\)', f'zvolte pracovní sestavu {REV} (nové rámy a skříň trupu z pevnostních etap, pohyb přelezu {REV})')
    s = sub1(s, r'vybere pracovní sestavu R\d+\.', f'vybere pracovní sestavu {REV}.')
    s = sub1(s, re.escape("$('revR16')"), "$('revR17')"); s = sub1(s, re.escape("jump.href='#revR16'"), "jump.href='#revR17'")
    s = sub1(s, re.escape("textContent='Zpráva o konstrukci R16'"), "textContent='Zpráva o konstrukci R17'")
    # ---- horní oddíl R17 (R16 uvnitř jako předchozí revize) ----
    slozky = {}
    for L in range(23):
        if str(L) in ramy:
            if L == 22: slozky[L] = ', '.join(zdroje[f'r17_trup_{c}'] for c in ('korpus', 'predni', 'zadni'))
            else: slozky[L] = zdroje[ramy[str(L)] + ('_p' if 12 <= L <= 21 else '')]
    sec, D = zprava(M16=M16, M17=M17, R=R, V=V, V16=V16, ROB=ROB, ROB16=ROB16, ratios=ratios, rprev=rprev, ST=ST, T17=T17, T16=T16, RZ=RZ, HZ=HZ, slozky=slozky)
    i0 = s.index('<section id="revR16" class="rev-sec"'); depth = 0
    for mm in re.finditer(r'<section\b|</section>', s[i0:]):
        depth += 1 if mm.group(0) != '</section>' else -1
        if depth == 0: pos = i0 + mm.end(); break
    pid = 'rev' + REV
    s = s[:i0] + sec + s[i0:pos] + '</details></details></section>' + f'<script type="application/json" id="{pid}Data">' + json.dumps(D, separators=(',', ':')) + '</script>' + s[pos:]
    JS = ("(function(){const D=JSON.parse($('" + pid + "Data').textContent),svg=$('" + pid + "Chart'),tip=$('" + pid + "Tip'),cross=$('" + pid + "Cross'),hit=$('" + pid + "Hit'),wrap=svg.parentElement;const pc=v=>(100*v).toFixed(0)+' %';"
          "function at(e){const r=svg.getBoundingClientRect(),vx=(e.clientX-r.left)/r.width*D.W,t=Math.max(0,Math.min(D.T,(vx-D.ml)/(D.W-D.ml-D.mr)*D.T));return {t,vx}}"
          "hit.addEventListener('pointermove',e=>{const {t,vx}=at(e),i=Math.round(t*D.hz),w=wrap.getBoundingClientRect();cross.setAttribute('x1',vx);cross.setAttribute('x2',vx);cross.setAttribute('visibility','visible');"
          "tip.replaceChildren(...[t.toFixed(0)+' s',D.rev+' · '+pc(D.n[i]),D.prev+' · '+pc(D.b[i])].map(x=>{const d=document.createElement('div');d.textContent=x;return d}));tip.style.left=Math.max(80,Math.min(w.width-80,e.clientX-w.left))+'px';tip.style.top=(e.clientY-w.top)+'px';tip.style.visibility='visible'});"
          "hit.addEventListener('pointerleave',()=>{tip.style.visibility='hidden';cross.setAttribute('visibility','hidden')});"
          "hit.addEventListener('click',e=>{if(mode!=='climb'){for(const b of document.querySelectorAll('button[data-mode]'))if(b.dataset.mode==='climb'){b.click();break}}stop();idx=Math.max(0,Math.min(Math.round(at(e).t*D.hz),climbData.poses.length-1));render();$('stage').scrollIntoView({behavior:'smooth',block:'center'})});})();")
    s = sub1(s, r"choose\('climb'\);", "choose('climb');" + JS)
    import mezery_r17   # dialog Mezery mezi díly: nejtěsnější dvojice a pořadí krytů R17 (audit 22. 12. 2026)
    s = mezery_r17.oprav(s, R=R, V=V, RZ=RZ, rev=REV)
    Path(x.vystup).write_text(s, encoding='utf-8')
    log('hotovo:', x.vystup, round(len(s.encode()) / 1e6, 2), 'MB')

def prepni_data():
    """kontrola/data ← R17 (model, geometrie, srovnávací hodnoty); R16 zůstává v zdroj/revize/R16/data"""
    for f in ('model.json', 'geometrie.json.gz', 'vychozi.json', 'vychozi-robustnost.json', 'vychozi-dynamika.json'):
        shutil.copy(D17 / f, ROOT / 'kontrola/data' / f)
    log('kontrola/data = R17')

if __name__ == '__main__':
    if '--data' in sys.argv: prepni_data()
    else: main()
