"""Vloží do stránky H22 oddíl Pevnost (plán etap, kritéria, stav nosných dílů). Lze opakovat.

python3 -I zdroj/pevnost/sestav.py [stránka]     (výchozí web/app/emil-h22.html)
Data: zdroj/pevnost/etapy.json, zdroj/pevnost/audit-R16.json, kontrola/pevnost/kriteria.py.
"""
import sys, json, html as H, re
from pathlib import Path
TU = Path(__file__).resolve().parent; ROOT = TU.parents[1]
sys.path.insert(0, str(ROOT / 'kontrola' / 'pevnost')); import kriteria as K
VERZE = ('EMIL H22 / R16 · APLIKACE 0.10.0', 'EMIL H22 / R16 · APLIKACE 0.11.0')
ZAC, KON = '<!--H22-PEVNOST-->', '<!--/H22-PEVNOST-->'
PRED = '<section id="revR16"'
def cz(x, d=1): return f'{x:.{d}f}'.replace('.', ',')
CSS = """<style>#pevnost{border:1px solid #b5c8c0;border-radius:13px;background:#fffdf6;padding:18px 20px;margin:18px 0}
#pevnost h3{font:600 16px/1.3 system-ui;margin:18px 0 6px}#pevnost table{border-collapse:collapse;width:100%;font-size:14px;margin:6px 0}
#pevnost th,#pevnost td{border-bottom:1px solid #d7e1d9;padding:5px 7px;text-align:left;vertical-align:top}#pevnost td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
#pevnost .pv-warn{border-left:4px solid #a33d26;background:#fbefea;padding:9px 13px;margin:10px 0;max-width:100ch}
#pevnost .pv-no{color:#9b2c1f;font-weight:600}#pevnost .pv-ok{color:#1d6a4c;font-weight:600}#pevnost .pv-run{color:#8a5a12;font-weight:600}
#pevnost .pv-scroll{overflow-x:auto}#pevnost svg text{font-family:system-ui,sans-serif}#pevnost .muted{max-width:100ch}
@media(max-width:620px){#pevnost{padding:13px 12px}#pevnost table{font-size:13px}}</style>"""

def graf(dily):
    rows = sorted(dily, key=lambda d: -d['mpa']); x0, w, y0, rh, vmax = 250, 420, 58, 30, 100
    sx = lambda v: x0 + min(v, vmax) / vmax * w
    H_ = y0 + len(rows) * rh + 34
    o = [f'<svg viewBox="0 0 760 {H_}" role="img" aria-label="Napětí v nejslabším místě nosných rámů R16" style="max-width:760px;width:100%">']
    for v, lab, yy in ((15, '15 MPa napříč vrstvami', y0 - 36), (40, '40 MPa ve vrstvách', y0 - 20)):
        o.append(f'<line x1="{sx(v):.0f}" x2="{sx(v):.0f}" y1="{yy+4}" y2="{y0+len(rows)*rh-8}" stroke="#8e9c94" stroke-dasharray="4 3"/>'
                 f'<text x="{sx(v)+4:.0f}" y="{yy}" font-size="12" fill="#4c655a">{lab}</text>')
    for i, d in enumerate(rows):
        y = y0 + i * rh; ww = max(1, sx(d['mpa']) - x0)
        col = '#245949' if 'ram-08' in d['kod'] else '#b8c3bb'
        o.append(f'<text x="{x0-8}" y="{y+5}" text-anchor="end" font-size="13" fill="#193733">{H.escape(d["nazev"])}</text>'
                 f'<rect x="{x0}" y="{y-7}" width="{ww:.0f}" height="15" rx="2" fill="{col}"><title>{H.escape(d["nazev"])}: {cz(d["mpa"])} MPa</title></rect>'
                 f'<text x="{x0+ww+6:.0f}" y="{y+5}" font-size="12" fill="#193733">{"< 1" if d["mpa"] < 1 else cz(d["mpa"])}</text>')
    for v in (0, 25, 50, 75, 100):
        o.append(f'<text x="{sx(v):.0f}" y="{y0+len(rows)*rh+10}" text-anchor="middle" font-size="11" fill="#4c655a">{v}</text>')
    o.append(f'<text x="{x0+w}" y="{y0+len(rows)*rh+28}" text-anchor="end" font-size="11" fill="#4c655a">von Mises, MPa (horní odhad, plný materiál)</text></svg>')
    return ''.join(o)

def sekce():
    E = json.loads((TU / 'etapy.json').read_text(encoding='utf-8')); A = json.loads((TU / 'audit-R16.json').read_text(encoding='utf-8')); M = K.MEZE
    st = {'nasazeno': ('pv-ok', 'nasazeno'), 'probíhá': ('pv-run', 'probíhá'), 'čeká': ('', 'čeká')}
    et = ''.join(f'<tr><td class="num">{e["n"]}</td><th scope="row">{H.escape(e["nazev"])}</th><td>{H.escape(e["obsah"])}</td>'
                 f'<td class="{st[e["stav"]][0]}">{st[e["stav"]][1]}</td></tr>' for e in E['etapy'])
    dl = ''
    for d in sorted(A['dily'], key=lambda d: -d['mpa']):
        h = K.hodnot(d['mpa'], d['sz'])
        verdikt = '<span class="pv-ok">vyhovuje</span>' if h['provoz'] and h['mezni'] else '<span class="pv-no">nevyhovuje</span>'
        dl += (f'<tr><th scope="row">{H.escape(d["nazev"])}<br><small>{H.escape(d["kod"])}</small></th><td>{H.escape(d["nese"])}</td><td>{H.escape(d["misto"])}</td>'
               f'<td class="num">{cz(d["sz"])}</td><td class="num">{cz(h["provoz_z"])}</td><td>{verdikt}{(" · " + H.escape(d["pozn"])) if d["pozn"] else ""}</td></tr>')
    kl = ''.join(f'<tr><th scope="row">{H.escape(k["kloub"])}</th><td class="num">{cz(k["sila_N"])}</td><td class="num">{cz(k["ohyb_Nm"],2)}</td>'
                 f'<td class="num">{cz(k["servo_Nm"],2)}</td><td class="num">{cz(k["mez_Nm"],2)}</td><td class="num">{k["vyuziti"]} %</td></tr>' for k in A['klouby'])
    nesp = ''.join(f'<li>{H.escape(t)}</li>' for t in A['nespocitano'])
    return f"""{ZAC}
{CSS}
<section id="pevnost" aria-labelledby="pevnost-title">
<h2 id="pevnost-title">Pevnost a příprava k tisku · etapa {E['etapa_hotova']} z 8</h2>
<p class="pv-warn"><b>Vytištěné nosné rámy R16 neunesou zatížení robota.</b> Používej je jen na zkoušku, jestli díly do sebe pasují. Šest z osmi spočítaných dvojic rámů
přesahuje pevnost PETG napříč vrstvami už při běžném přelezu; rám předozadního ramene drží celou paži na dvou páscích 7 × 3,8 mm. Rámy se přepracují po etapách níže.</p>
<h3>Etapy přepracování</h3>
<div class="pv-scroll"><table><thead><tr><th>#</th><th>Etapa</th><th>Obsah</th><th>Stav</th></tr></thead><tbody>{et}</tbody></table></div>
<p class="muted">Zadání: úkoly přelez schodu 21 cm, chůze po rovině, zvednutí předmětu ze země a vstání po pádu; břemeno tolik, kolik unesou stávající serva; ruka bere předměty přímo,
bez úchopových nástavců; materiál PETG.</p>
<h3>Kdy je díl hotový</h3>
<div class="pv-scroll"><table><thead><tr><th>Oblast</th><th>Zatížení</th><th>Mez</th></tr></thead><tbody>
<tr><th scope="row">Pevnost – provoz</th><td>{cz(K.FAKTOR_PROVOZ)}× špičky ze simulace všech úkolů</td><td>von Mises ≤ {cz(M['provoz_vm'])} MPa, tah napříč vrstvami ≤ {cz(M['provoz_z'])} MPa (rezerva {cz(K.REZERVA_PROVOZ,0)})</td></tr>
<tr><th scope="row">Pevnost – mezní stav</th><td>blokovací moment serva (asi {cz(K.FAKTOR_BLOKOVANI,0)}× jmenovitý) nebo pád</td><td>von Mises ≤ {cz(M['mezni_vm'])} MPa, tah napříč vrstvami ≤ {cz(M['mezni_z'])} MPa (rezerva {cz(K.REZERVA_MEZNI)})</td></tr>
<tr><th scope="row">Tuhost</th><td>provozní</td><td>posun osy dalšího kloubu ≤ {cz(M['posun_mm'])} mm a natočení ≤ {cz(M['natoceni_deg'])}° na díl; dlaň a chodidlo v celém řetězci ≤ {cz(M['retezec_mm'],0)} mm</td></tr>
<tr><th scope="row">Tisk</th><td>každý nosný díl</td><td>stěny ≥ {cz(M['stena_mm'],0)} mm, kolem šroubů ≥ {cz(M['kolem_sroubu_mm'],0)} mm, zaoblení koutů ≥ R {cz(M['zaobleni_mm'],0)} mm, nosné části bez podpěr, tah při ohybu ve vrstvách</td></tr>
<tr><th scope="row">Funkce</th><td>celý robot</td><td>mezery a dynamika projdou kontrolou, serva v úkolech do jmenovitého momentu, hmotnost +{int(M['narust_hmotnosti']*100)} % nejvýš</td></tr>
</tbody></table></div>
<p class="muted">PETG počítám konzervativně: {cz(K.PETG['pevnost_vrstvy_MPa'],0)} MPa ve vrstvách, {cz(K.PETG['pevnost_napric_MPa'],0)} MPa napříč vrstvami, modul {cz(K.PETG['modul_MPa']/1000)} GPa.</p>
<h3>Stav nosných rámů R16 (audit 7. 12. 2026)</h3>
{graf(A['dily'])}
<div class="pv-scroll"><table><thead><tr><th>Rám</th><th>Nese</th><th>Slabé místo</th><th>Tah napříč vrstvami při přelezu, MPa</th><th>Provozní stav ({cz(K.FAKTOR_PROVOZ)}×), MPa</th><th>Hodnocení</th></tr></thead><tbody>{dl}</tbody></table></div>
<p class="muted">Nespočítáno: </p><ul class="muted">{nesp}</ul>
<h3>Zatížení kloubů při přelezu (R16, běžné tempo, horší strana)</h3>
<div class="pv-scroll"><table><thead><tr><th>Kloub</th><th>Síla v kloubu, N</th><th>Ohybový moment, N·m</th><th>Moment serva, N·m</th><th>Jmenovitý moment, N·m</th><th>Využití</th></tr></thead><tbody>{kl}</tbody></table></div>
<p class="muted">Robot váží {cz(A['hmotnost_kg'],2)} kg. Ruce při přelezu nesou až 60 % jeho váhy (opora o dlaně). Ohybový moment je část momentu, kterou servo neotáčí a nese ji rám,
pouzdro serva a ložisko. Metoda: lineární MKP tiskových STL (tetraedry, pevné uložení u páky vlastního kloubu, zatížení přes pouzdro serva dalšího kloubu, nejhorší z 1 500 směrů),
zatížení z dynamiky MuJoCo. Je to horní odhad: díl je počítaný jako plný (tisk má 25% výplň), bez nárazů a únavy. Podklady: <code>vypocty/pevnost-2026-12-07</code>.</p>
<p class="muted">Oprava v této etapě: automatické přizpůsobení rámu posunu serva už nestlačí stěnu pod polovinu (přechod nejméně 3× posun). Do prosince stlačovalo stěny trupu u ramen až na desetinu.
Tištěný katalog R16 je historický podklad; nový katalog vznikne v etapě 7.</p>
</section>
{KON}"""

def aplikuj(s):
    if VERZE[1] not in s:
        if s.count(VERZE[0]) != 1: raise ValueError('neznámá verze stránky')
        s = s.replace(VERZE[0], VERZE[1])
    blok = sekce()
    if ZAC in s:
        s = re.sub(re.escape(ZAC) + r'.*?' + re.escape(KON), lambda _: blok, s, count=1, flags=re.S)
    else:
        if s.count(PRED) != 1: raise ValueError('chybí místo pro oddíl')
        s = s.replace(PRED, blok + '\n' + PRED)
    return s

if __name__ == '__main__':
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'web' / 'app' / 'emil-h22.html'
    s = p.read_text(encoding='utf-8'); s = aplikuj(s); p.write_text(s, encoding='utf-8'); print('oddíl Pevnost vložen')
