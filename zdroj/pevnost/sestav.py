"""Vloží do stránky H22 oddíl Pevnost (plán etap, kritéria, stav nosných dílů). Lze opakovat.

python3 -I zdroj/pevnost/sestav.py [stránka]     (výchozí web/app/emil-h22.html)
Data: zdroj/pevnost/etapy.json, zdroj/pevnost/audit-R16.json, kontrola/pevnost/kriteria.py.
"""
import sys, json, html as H, re
from pathlib import Path
TU = Path(__file__).resolve().parent; ROOT = TU.parents[1]
sys.path.insert(0, str(ROOT / 'kontrola' / 'pevnost')); import kriteria as K
VERZE = (('EMIL H22 / R16 · APLIKACE 0.10.0', 'EMIL H22 / R16 · APLIKACE 0.11.0', 'EMIL H22 / R16 · APLIKACE 0.12.0', 'EMIL H22 / R16 · APLIKACE 0.13.0', 'EMIL H22 / R16 · APLIKACE 0.14.0', 'EMIL H22 / R16 · APLIKACE 0.15.0'), 'EMIL H22 / R16 · APLIKACE 0.16.0')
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


UKOL_NAZEV = {'prelez': 'Přelez schodu 21 cm', 'chuze': 'Chůze po rovině (silnější kyčle)', 'otoceni': 'Otočení na místě o 90°', 'sed': 'Sed s oporou',
              'zved_0': 'Zvednutí ze země, bez břemene', 'zved_1500': 'Zvednutí ze země, 1,5 kg', 'zved_3000': 'Zvednutí ze země, 3 kg', 'zved_3500': 'Zvednutí ze země, 3,5 kg'}
UKOL_NAZEV2 = dict(UKOL_NAZEV, vstavani='Vstání po pádu', zved_ruce='Zvednutí rukama bez nástavců')
def sekce_ukoly():
    D = ROOT / 'zdroj/pevnost/ukoly'
    if not D.exists(): return ''
    rows = ''
    for k in UKOL_NAZEV:
        f = D / f'{k}.json'
        if not f.exists(): continue
        r = json.loads(f.read_text(encoding='utf-8'))
        if r['uspech']: v = '<span class="pv-ok">doběhne</span>'
        elif (r.get('naklon_max_deg') or 99) < 8: v = '<span class="pv-run">nespadne, ujede</span>'
        else: v = '<span class="pv-no">spadne</span>'
        rows += (f'<tr><th scope="row">{H.escape(UKOL_NAZEV[k])}</th><td>{v}</td><td class="num">{round(r["moment_max"]*100)} %</td><td>{H.escape(r.get("moment_kloub") or "")}</td>'
                 f'<td class="num">{cz(r.get("odchylka_max_mm") or 0,0)} mm / {cz(r.get("naklon_max_deg") or 0)}°</td></tr>')
    env = json.loads((D / 'obalka.json').read_text(encoding='utf-8'))
    er = ''
    for j, v in env.items():
        if not j.endswith(' · L') and j not in ('Otáčení krku', 'Předklon hlavy'): continue
        er += (f'<tr><th scope="row">{H.escape(j.replace(" · L", ""))}</th><td class="num">{cz(v["F"])}</td><td class="num">{cz(v["Mb"],2)}</td><td class="num">{cz(v["tau"],2)}</td>'
               f'<td class="num">{cz(v["jmen"],2)}</td><td>{H.escape(UKOL_NAZEV2.get(v["Mbk"], v["Mbk"]))}</td></tr>')
    pad = json.loads((D / 'pad.json').read_text(encoding='utf-8')); pr = ''
    sm = {'dopredu': 'dopředu', 'dozadu': 'dozadu', 'vlevo': 'na levý bok', 'vpravo': 'na pravý bok'}
    for s_ in ('dopredu', 'dozadu', 'vlevo', 'vpravo'):
        a = [x for x in pad if x['smer'] == s_ and not x['solref_obal']][0]; b = [x for x in pad if x['smer'] == s_ and x['solref_obal']][0]
        ka = max(a['klouby'].items(), key=lambda kv: kv[1]['M']); kb = max(b['klouby'].items(), key=lambda kv: kv[1]['M'])
        pr += (f'<tr><th scope="row">{sm[s_]}</th><td class="num">{cz(a["sila_kontaktu_N"],0)}</td><td class="num">{cz(b["sila_kontaktu_N"],0)}</td>'
               f'<td>{H.escape(kb[0])}: {cz(kb[1]["F"],0)} N, {cz(kb[1]["M"],0)} N·m</td></tr>')
    return f"""<h3>Úkoly a zatížení (etapa 1)</h3>
<p>Pohyby přelezu, chůze, otočení, sedu a zvednutí ze země jsem přehrál v kontaktní simulaci MuJoCo s geometrií a hmotnostmi R16 (3,03 kg) a změřil vnitřní síly
a momenty v každém kloubu. Chůze, otočení, sed a zvedání jsou pohyby stránky přepočtené na R16, s dopředným momentem ze statiky simulátoru; robot v nich jde
bez zpětné vazby z IMU, proto chůze ujede o 48 mm od plánu, ale nespadne (náklon do 3,2°).</p>
<div class="pv-scroll"><table><thead><tr><th>Úkol</th><th>Simulace</th><th>Nejvíc vytížené servo</th><th>Kloub</th><th>Odchylka / náklon</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="muted"><b>Největší břemeno se stávajícími servy:</b> 3 kg oběma rukama ze země (nejvíc kyčel 86 % jmenovitého momentu); se 3,5 kg robot hned na začátku
přepadne dopředu. Tato čísla platí s nástavci; bez nich musí robot do hlubšího dřepu a mez je 1,5 kg (etapa 2 níže).</p>
<h4>Obálka zatížení kloubů (nejhorší ze všech úkolů, horší strana)</h4>
<div class="pv-scroll"><table><thead><tr><th>Kloub</th><th>Síla, N</th><th>Ohybový moment, N·m</th><th>Moment serva, N·m</th><th>Jmenovitý, N·m</th><th>Ohyb nejvíc při</th></tr></thead><tbody>{er}</tbody></table></div>
<p class="muted">Pro provozní stav se tato obálka násobí 1,5; pro mezní stav se moment v ose nahradí blokovacím momentem serva.</p>
<h4>Pád ze stoje</h4>
<div class="pv-scroll"><table><thead><tr><th>Pád</th><th>Špička dopadu, tvrdě, N</th><th>Přes chránič 15 mm, N</th><th>Nejvíc zatížený kloub s chráničem</th></tr></thead><tbody>{pr}</tbody></table></div>
<p class="muted">Při pádu na bok dopadne nejdřív paže a celý ráz jde přes ramenní servo (s chráničem 0,5 kN a 40 N·m, tvrdě 2 kN a 150 N·m). To žádný tištěný
úchyt ani převodovka serva nevydrží. Proto: chrániče ramen, hrudi a zad budou přišroubované k rámu trupu a dopadnou dřív než paže, takže ráz půjde do trupu;
při detekci pádu se serva povolí. Trup se dimenzuje na sílu chrániče (etapa 4). Simulace dopadu je hrubá (obálky článků jako kvádry), čísla jsou řádový odhad.</p>
{sekce_vstavani(D)}
<p class="muted">Podklady: <code>zdroj/pevnost/ukoly</code>, skripty <code>kontrola/pevnost/zatizeni_ukolu.py</code>, <code>pad.py</code>, <code>vstavani.py</code>,
<code>export_pohybu.py</code>.</p>"""

def sekce_vstavani(D):
    f = D / 'vstavani.json'
    if not f.exists(): return ''
    rows = ''
    for v in json.loads(f.read_text(encoding='utf-8')):
        if not v['mozna']:
            rows += f'<tr><th scope="row">{H.escape(v["faze"])}</th><td>{H.escape(v["dotyky"])}</td><td colspan="4"><span class="pv-no">poloha nenalezena</span></td></tr>'; continue
        p = v['parametry']
        uhly = f'rameno {p["sh"]}°, loket {p["el"]}°, kyčel {p["hip"]}°, koleno {p["knee"]}°, kotník {p["ank"]}°'
        rows += (f'<tr><th scope="row">{H.escape(v["faze"])}</th><td>{H.escape(v["dotyky"])}</td><td>{uhly}</td>'
                 f'<td class="num">{round(v["vyuziti_statika"]*100)} %</td><td class="num">{round(v["vyuziti_mujoco"]*100)} %<br><small>{H.escape(v["kloub_mujoco"])}</small></td>'
                 f'<td class="num">{cz(v["naklon_po_usazeni_deg"])}°</td></tr>')
    return f"""<h4>Vstání po pádu (etapa 1b)</h4>
<p>Z lehu na břiše vstane robot přes čtyři opěrné polohy: odlepení hrudníku (lokty pokrčené), klik s nataženýma rukama, kolena pod boky a dřep s dlaněmi na zemi;
z dřepu se postaví stejně jako na konci zvedání ze země (kyčel 36 %). Každou polohu jsem vybral z mřížky úhlů tak, aby dlaně a holeně nebo chodidla ležely na podlaze
(do 3 mm), nic jiného podlahy nedosáhlo, statika simulátoru měla řešení a serva byla co nejméně vytížená. Pak jsem polohu usadil v MuJoCo se servy držícími úhly
a změřil vnitřní síly.</p>
<div class="pv-scroll"><table><thead><tr><th>Poloha</th><th>Opora</th><th>Úhly (levá strana, pravá zrcadlově)</th><th>Servo – statika</th><th>Servo – MuJoCo</th><th>Náklon po usazení</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="muted"><b>Ověřené:</b> všechny čtyři polohy existují a serva je udrží; síly v kloubech jsou menší než při chůzi a přelezu, obálka zatížení se nezměnila
(nejvíc rameno 7 N, ohyb 0,3 N·m). <b>Odhad:</b> statika dělí váhu mezi opory optimálně, MuJoCo podle tuhosti serv; u dřepu s dlaněmi na zemi vychází v MuJoCo
rameno 86 %, protože pevně držené ruce a nohy se o zem přetlačují – v té fázi se mají ramenům snížit momentové meze (povolit). Přechody mezi polohami jsou pomalé,
setrvačnost jsem nepočítal. Vstání z lehu na zádech = převalení na břicho švihem paže a nohy; jen naplánované, nespočítané – zatížení je menší než u kliku.</p>"""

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
<h2 id="pevnost-title">Pevnost a příprava k tisku · etapa {E['etapa_hotova']} z 8 hotová</h2>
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
{sekce_ukoly()}
{sekce_ruka()}
{sekce_paze()}
{sekce_trup()}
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

def sekce_paze():
    f = ROOT / 'zdroj/pevnost/ukoly/paze-vystup.json'
    if not f.exists(): return ''
    D = json.loads(f.read_text(encoding='utf-8')); M = K.MEZE
    osa = {'x': 'osa x článku (do strany) svisle', 'y': 'osa y článku (dopředu) svisle', 'z': 'osa z článku (nahoru) svisle'}
    rows = ''; obr = ''; dv = 0
    for L, v in sorted(D.items(), key=lambda kv: int(kv[0])):
        p, n = v['puvodni'], v['nove']; dv += v['objem_cm3'] - p['objem_cm3']
        ok = '<span class="pv-ok">vyhovuje</span>' if v['splneno'] else '<span class="pv-no">nevyhovuje</span>'
        odkazy = ' · '.join(f'<a href="index.php?data=tisk-pevnost&amp;file={H.escape(s_)}" download>{"levý" if "-l-" in s_ else "pravý"} STL</a>' for s_ in v['soubory'])
        rows += (f'<tr><th scope="row">{H.escape(v["nazev"])}<br><small>ram-{int(L):02d} / ram-{int(L) + 10:02d}</small></th>'
                 f'<td class="num">{cz(p["provoz"]["vm_995"])} / {cz(p["provoz"]["s_napric"])}<br><b>{cz(n["provoz"]["vm_995"])} / {cz(n["provoz"]["s_napric"])}</b></td>'
                 f'<td class="num">{cz(p["mezni"]["vm_995"])} / {cz(p["mezni"]["s_napric"])}<br><b>{cz(n["mezni"]["vm_995"])} / {cz(n["mezni"]["s_napric"])}</b></td>'
                 f'<td class="num">{cz(p["posun_mm"],2)} mm, {cz(p["natoceni_deg"],2)}°<br><b>{cz(n["posun_mm"],2)} mm, {cz(n["natoceni_deg"],2)}°</b>'
                 + (f'<br><small>jemná síť: {cz(v["jemna_sit"]["posun_mm"],2)} mm, {cz(v["jemna_sit"]["natoceni_deg"],2)}°</small>' if v.get('jemna_sit') else '') + '</td>'
                 f'<td class="num">{cz(p["objem_cm3"],0)}<br><b>{cz(v["objem_cm3"],0)}</b></td><td>{ok}<br><small>{osa[n["smer_tisku"]]}</small><br>{odkazy}</td></tr>')
        obr += (f'<figure class="pv-fig"><img alt="{H.escape(v["nazev"])} – R16 červeně, nový modře" src="data:image/png;base64,{v["nahled"]}" '
                f'style="max-width:100%;height:auto"><figcaption class="muted">{H.escape(v["nazev"])}: R16 červeně, zesílený modře (levá strana).</figcaption></figure>')
    t10 = D.get('10', {}).get('tloustka', {})
    return f"""<h3>Paže (etapa 3)</h3>
<p>Nosné rámy paží jsem zesílil tam, kde jsou namáhané, a jen do prostoru, kam nesahá nic jiného. Volný prostor jsem spočítal v souřadnicích každého rámu:
všechny ostatní díly robota ve 1 284 polohách (přelez, chůze, otočení, sed, zvedání, vstání, zvednutí rukama, obě strany, mřížka rozsahů sousedních kloubů)
s odstupem 2 mm, 0,5 mm od vlastních serv a pák, volný přístup šroubovákem v osách šroubů pák a pouzder. Pak opakovaně: MKP → přidat vrstvu 0,5–1,5 mm kolem
nejvíc namáhaných míst → znovu MKP, dokud rám nesplní všechna kritéria. Zatížení: nejhorší ze všech úkolů (přelez, kdy ruce nesou až 60 % váhy), provoz 1,5×,
mezní stav s blokovacím momentem serva; zatížení se vnáší průchozím šroubem pouzdra dalšího serva, vetknutí v šroubech pák. U předloktí síla na dlani a čelisti.</p>
<div class="pv-scroll"><table><thead><tr><th>Rám (R16 / <b>nový</b>)</th><th>Provoz: von Mises / napříč vrstvami, MPa (mez {cz(M['provoz_vm'],1)} / {cz(M['provoz_z'],0)})</th>
<th>Mezní stav, MPa (mez {cz(M['mezni_vm'],1)} / {cz(M['mezni_z'],0)})</th><th>Tuhost: posun a natočení (mez {cz(M['posun_mm'],1)} mm, {cz(M['natoceni_deg'],1)}°)</th>
<th>Objem, cm³</th><th>Výsledek, tisk</th></tr></thead><tbody>{rows}</tbody></table></div>
{obr}
<p class="muted"><b>Ověřené výpočtem:</b> všechny tři rámy splní pevnost v provozu i v mezním stavu a tuhost; tah napříč vrstvami platí pro uvedený směr tisku.
Dodatečně ověřeno sítí s 370–450 tisíci prvky (v etapě 4 jsem zjistil, že se velikost prvků dosud neomezovala): předloktí tam vyšlo na 0,52 mm, proto jsem ho zesílil
o další 7 cm³ (0,44 mm na jemné síti); ostatní rámy vyhověly beze změny.
Rámy R16 ve stejném výpočtu nevyhovují (posun pouzdra serva 2,9–5,1 mm). Odstup 2 mm od ostatních dílů platí ve všech 1 284 polohách.
<b>Cena:</b> rámy jedné paže jsou o {cz(dv,0)} cm³ objemnější – při tisku s 5 obvody a 40 % výplní asi o {cz(dv*1.27*0.7,0)} g, obě paže asi {cz(2*dv*1.27*0.7,0)} g
(robot 3,03 kg, rezerva na celé přepracování 10 %). Těžší předloktí přidá servu ramene při předpažení asi 0,1 N·m – ověří etapa 7.
<b>Odhad a omezení:</b> MKP počítá plný materiál a zatížení jen přes šrouby (dosednutí pouzdra serva by pomohlo); povrch je z voxelů 0,5 mm vyhlazený, tvarem
„organický“; místně zůstávají stěny pod 3 mm (u předloktí {cz(t10.get('podil_pod_3mm',0)*100,0)} % hřebene, kolem kapsy serva prstu, kam se pro pohyb prstu nesmí přidat) –
tisknout plně. Do simulátoru a jeho 3D modelu nové rámy zatím nejsou (zobrazuje se R16); oficiální kontrola mezer, hmotnosti a dynamiky s nimi proběhne v etapě 7
spolu s novým katalogem. STL jsou v souřadnicích článku robota (mm), pravé jsou zrcadlené levé. Podklady: <code>kontrola/pevnost/paze.py</code>,
<code>paze_vystup.py</code>, <code>zdroj/pevnost/ukoly/paze.json</code>.</p>"""

def sekce_trup():
    f = ROOT / 'zdroj/pevnost/ukoly/trup.json'; fv = ROOT / 'zdroj/pevnost/ukoly/trup-vystup.json'
    if not f.exists() or not fv.exists(): return ''
    T = json.loads(f.read_text(encoding='utf-8')); V = json.loads(fv.read_text(encoding='utf-8')); M = K.MEZE
    r0 = T['varianty'][0]; rp = [r for r in T['varianty'] if r['krok'] == T['vybrano_pevnost']][0]; fj = T['overeni_jemnou_siti']
    rmax = T['varianty'][-1]; kr = T['kryty']
    def tuh(r):
        t = [x for x in r['tuhost'].values()]; return max(x['posun_mm'] for x in t), max(x['natoceni_deg'] for x in t)
    ix = 'xyz'.index(rp['smer_tisku'])
    def radek(nazev, A, B, C, objem, pozn=''):
        tp, tn = tuh(B)
        c = f'{cz(C["mezni"]["vm_995"])} / {cz(C["mezni"]["sz_995_xyz"][ix])}' if C else '–'
        return (f'<tr><th scope="row">{nazev}</th><td class="num">{cz(A["provoz"]["vm_995"])}</td>'
                f'<td class="num">{cz(B["provoz"]["vm_995"])} / {cz(B["provoz"]["sz_995_xyz"][ix])}</td><td class="num">{cz(B["mezni"]["vm_995"])} / {cz(B["mezni"]["sz_995_xyz"][ix])}</td>'
                f'<td class="num">{c}</td><td class="num">{cz(tp, 1)} mm, {cz(tn, 1)}°</td><td class="num">{cz(objem, 0)}</td><td>{pozn}</td></tr>')
    rows = (radek('R16', r0['A'], r0['B'], r0['C'], r0['objem_cm3'], '<span class="pv-no">nevyhovuje</span>')
            + radek('Pevnostní varianta', rp['A'], rp['B'], rp['C'], rp['objem_cm3'], '<span class="pv-ok">pevnost ano</span>, <span class="pv-no">tuhost ne</span>')
            + radek('totéž, jemnější síť', fj['A'], fj['B'], None, rp['objem_cm3'], 'ověření')
            + radek(f'dorůstání dál (krok {rmax["krok"]})', rmax['A'], rmax['B'], rmax['C'], rmax['objem_cm3'], '<span class="pv-no">tuhost pořád ne</span>'))
    k0 = kr['varianty'][0]; k3 = kr['varianty'][-1]; kf = kr['overeni_k3']
    tp, tn = tuh(fj['B']); tk, tkn = tuh(kf['B']); tk0, _ = tuh(k0['B'])
    dv = rp['objem_cm3'] - r0['objem_cm3']
    fpz = ROOT / 'zdroj/pevnost/ukoly/paze-vystup.json'
    dpaze = sum(v['objem_cm3'] - v['puvodni']['objem_cm3'] for v in json.loads(fpz.read_text(encoding='utf-8')).values()) if fpz.exists() else 0
    return f"""<h3>Trup (etapa 4) · rozpracováno</h3>
<p>Rám trupu nese obě ramenní serva, obě serva kyčlí, servo krku, baterii a řízení. Spočítal jsem ho stejným postupem jako paže: volný prostor v {T['poloh']} polohách
(odstup 2 mm), vlastní díly trupu 0,5 mm, přístup ke šroubům pouzder. Úchyt serva je průchozí šroub a dosedací plochy pouzdra v kapse rámu. Nejdřív jsem z rámu odebral
{cz(T['odebrano_kolize_cm3'], 1)} cm³ materiálu, který dnes zasahuje do vlastních dílů – zbytek přetvoření rámu posunem ramenních serv (to bylo 8 varování rozpisu mezer).
Zatížení: <b>A</b> opora v obou kyčlích (ramena, krk, baterie), <b>B</b> stoj na jedné noze (vetknutí stojné kyčle, druhá kyčel nese švihovou nohu, ramena, krk, baterie),
<b>C</b> pád přes chránič na bok, předek a záda (podíl síly chrániče, který musí projít trupem do nohou).</p>
<div class="pv-scroll"><table><thead><tr><th>Rám</th><th>A provoz, MPa</th><th>B provoz: von Mises / napříč</th><th>B mezní</th><th>C pád (mezní)</th>
<th>Tuhost B: úchyt ramene proti stojné kyčli</th><th>Objem, cm³</th><th>Výsledek</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="muted">Meze: provoz {cz(M['provoz_vm'],1)} / {cz(M['provoz_z'],0)} MPa, mezní stav {cz(M['mezni_vm'],1)} / {cz(M['mezni_z'],0)} MPa (napříč vrstvami pro tisk osou {rp['smer_tisku']} svisle),
tuhost {cz(M['posun_mm'],1)} mm a {cz(M['natoceni_deg'],1)}°.</p>
<figure class="pv-fig"><img alt="Trup – R16 červeně, pevnostní varianta modře" src="data:image/png;base64,{V['nahled']}" style="max-width:100%;height:auto">
<figcaption class="muted">Trup: R16 červeně, pevnostní varianta modře.</figcaption></figure>
<p><b>Výsledek:</b> rám trupu R16 je v pevnosti i tuhosti nejslabší díl robota – ve stoji na jedné noze se úchyt ramene vychýlí o desítky milimetrů a napětí je čtyřnásobek meze.
Dorůstáním do volného prostoru vznikla <b>pevnostní varianta</b>, která unese provoz, mezní stav i pád přes chránič, ale <b>tuhost nesplní</b>: úchyt ramene se ve stoji na jedné noze
vychýlí o {cz(tp, 1)} mm a {cz(tn, 1)}° místo 0,5 mm a 0,5°. Je o {cz(dv, 0)} cm³ objemnější (asi {cz(dv * 1.27 * 0.7, 0)} g tiskem) – s pažemi už robot přibral asi
{cz(dv * 1.27 * 0.7 + 2 * dpaze * 1.27 * 0.7, 0)} g, víc než rezerva 10 % (asi 300 g). Dalším dorůstáním tuhost nedosáhnu: při {cz(rmax['objem_cm3'], 0)} cm³ (3,3× R16) je pořád nad mezí.</p>
<p><b>Uzavřená skříň:</b> když jsem hrudní a zádový kryt počítal jako nosné (přišroubované k rámu), kleslo ve stoji na jedné noze napětí z {cz(r0['B']['provoz']['vm_995'], 0)}
na {cz(k0['B']['provoz']['vm_995'], 0)} MPa a výchylka z {cz(tuh(r0['B'])[0], 0)} na {cz(tk0, 0)} mm, aniž přibyl materiál (hrubá síť). Správná cesta k tuhému a lehkému trupu je tedy
skříň: rám a kryty jako jeden nosný celek. Dorůstání ji ale navrhnout neumí (po dorůstání na {cz(k3['objem_cm3'], 0)} cm³ vyhoví pevnost jen těsně a výchylka je {cz(tk, 1)} mm) –
potřebuje nový návrh v CAD. <b>Jak dál, rozhodne majitel</b> (skříň, nebo přijmout pevnostní variantu a uvolnit tuhost trupu).</p>
<p class="muted"><b>Ověřené:</b> čísla v tabulce z MKP (tetgen + scikit-fem); pevnostní variantu jsem přepočítal na 3,5× jemnější síti – napětí vzrostlo o 14 %, výchylka o 20 %, pevnost
pořád vyhovuje. <b>Oprava metody:</b> při tom jsem zjistil, že omezení velikosti prvků v síťovači se dosud neuplatňovalo (o hustotě sítě rozhodovala jen kvalita prvků);
od teď se ověřuje i jemnou sítí. <b>Odhad:</b> plný materiál, chrániče zatím jen jako síla na plošku rámu, mezery s novým trupem ověří až oficiální kontrola v etapě 7.
STL pevnostní varianty (<a href="index.php?data=tisk-pevnost&amp;file={H.escape(V['soubor'])}" download>{H.escape(V['soubor'])}</a>, souřadnice trupu, mm) je jen na zkoušku
sestavení – na ostrý tisk čeká rozhodnutí. Podklady: <code>kontrola/pevnost/trup.py</code>, <code>trup_vystup.py</code>, <code>zdroj/pevnost/ukoly/trup.json</code>.</p>"""

NASTAVCE_ZAP = "function r11PickupToolItems(pose){\n  if(!r11Pieces){"
NASTAVCE_VYP = "function r11PickupToolItems(pose){\n  if(window.H22_BEZ_NASTAVCU!==false)return [];   // etapa 2 pevnosti: úchopové nástavce zrušeny, ruka bere přímo\n  if(!r11Pieces){"

def sekce_ruka():
    f = ROOT / 'zdroj/pevnost/ukoly/ruka.json'
    if not f.exists(): return ''
    r = json.loads(f.read_text(encoding='utf-8')); c = r['celisti']; S = r['sila']
    sir = ''.join(f'<tr><td class="num">{x["q"]}°</td><td class="num">{cz(x["sirka_210"]) if x["sirka_210"] is not None else "–"}</td>'
                  f'<td class="num">{cz(x["sirka_220"]) if x["sirka_220"] is not None else "–"}</td></tr>' for x in c['sirky'] if x['q'] >= -20 and x['sirka_220'] is not None)
    nazvy = {'jmenovity': 'jmenovitý (trvale)', 'polovina_blokovaciho': 'polovina blokovacího (krátce)', 'blokovaci': 'blokovací (jen rázem)'}
    sl = ''.join(f'<tr><th scope="row">{nazvy[k]}</th><td class="num">{cz(v["tau_Nm"],3)}</td><td class="num">{cz(v["N_N"])}</td>'
                 f'<td class="num">{cz(v["drzi_jedna_ruka_kg"]*1000,0)} g</td><td class="num">{cz(v["drzi_obe_kg"]*1000,0)} g</td></tr>' for k, v in S['urovne'].items())
    zv = ''
    for z in r['zved']:
        if not z['mozne']: zv += f'<tr><th scope="row">{z["vyska_mm"]} mm</th><td colspan="5"><span class="pv-no">poloha nenalezena</span></td></tr>'; continue
        p = z['parametry']; b0 = [b for b in z['brema'] if b['brem_g'] == 0][0]
        zv += (f'<tr><th scope="row">{z["vyska_mm"]} mm</th><td>kyčel {p["hip"]}°, koleno {p["knee"]}°, kotník {p["ank"]}°, rameno {p["sh"]}°</td>'
               f'<td class="num">{round(b0["vyuziti"]*100)} %</td><td class="num">{cz(z["mez_serv_g"]/1000,2)} kg</td><td class="num">{cz(z["postaveni_brem_g"]/1000,1)} kg</td>'
               f'<td class="num">{round(max(x["vyuziti"] for x in z["postaveni"])*100)} %</td></tr>')
    j = S['urovne']['jmenovity']; pb = S['urovne']['polovina_blokovaciho']
    return f"""<h3>Ruka bez nástavců (etapa 2)</h3>
<p>Úchopové nástavce (nosník, svorky, táhla, prodloužený prst) jsou zrušené a na stránce se už nezobrazují. Předmět bere přímo ruka: pohyblivý prst na servu XL330
se sevře proti pevné čelisti rámu předloktí. Čelisti jsem změřil na skutečných sítích R16, sílu z momentu serva a ramene {cz(S['rameno_mm'],0)} mm od osy k místu dotyku.</p>
<div class="pv-scroll"><table><thead><tr><th>Natočení prstu</th><th>Šířka u špičky (z 210), mm</th><th>Šířka výš (z 220), mm</th></tr></thead><tbody>{sir}</tbody></table></div>
<p class="muted">Čelisti se dotknou při −20°, nejvíc se rozevřou na {cz(c['nejvetsi_sirka_mm'],0)} mm. Pevná čelist je dlouhá jen {cz(c['delka_pevne_celisti_mm'],0)} mm – ruka
bere předměty do šířky asi 45 mm za hranu, ucho, madlo nebo okraj krabice, ne celé krabice.</p>
<div class="pv-scroll"><table><thead><tr><th>Moment XL330</th><th>N·m</th><th>Síla čelistí, N</th><th>Udrží třením 1 ruka</th><th>2 ruce</th></tr></thead><tbody>{sl}</tbody></table></div>
<p class="muted">Tření pružných plošek μ = {cz(S['mu'],1)} (TPU o papír a plast, opatrně). <b>Úchopem třením drží ruka trvale jen asi {cz(j['drzi_jedna_ruka_kg']*1000,0)} g</b>
(obě {cz(j['drzi_obe_kg']*1000,0)} g), krátce s proudem na polovinu blokovacího momentu {cz(pb['drzi_obe_kg'],1)} kg oběma. Těžší předmět se musí vzít za madlo nebo
okraj tak, aby váha ležela na pevné čelisti jako na háku – pak ji nese rám, ne servo prstu, a prst jen brání vyklouznutí.</p>
<h4>Zvednutí ze země přímo rukama</h4>
<p>Bez nástavců musí robot do hlubokého dřepu. Polohu jsem hledal v mřížce úhlů: chodidla celou plochou na zemi, čelisti ve výšce úchopu před špičkami, nic jiného
pod podlahou, těžiště i s břemenem nejméně 12 mm uvnitř chodidel, nejmenší vytížení serv ze statiky s břemenem 1,5 kg. Pak MuJoCo polohu usadil se servy držícími úhly
a břemenem v čelistech, a nakonec jsem ověřil pomalé postavení (8 mezipoloh) až do stoje s předmětem u hrudi.</p>
<div class="pv-scroll"><table><thead><tr><th>Úchop nad zemí</th><th>Dřep</th><th>Serva bez břemene</th><th>Udrží v dřepu</th><th>Postaví se s</th><th>Serva při postavení</th></tr></thead><tbody>{zv}</tbody></table></div>
<p class="muted"><b>Ověřené výpočtem:</b> robot ze země zvedne a postaví se s 1 kg oběma rukama; v dřepu udrží 1,25–1,5 kg, víc nepovolí kyčel (STS3250 na jmenovitém momentu).
S nástavci to byly 3 kg, protože nemusel tak hluboko. <b>Nový návrhový náklad je proto 1,5 kg oběma rukama (0,75 kg na ruku)</b>, za madlo nebo okraj; třením jen do 0,5 kg.
<b>Odhad:</b> tření plošek, krátkodobé přetížení XL330 bez ověření ohřevu, pomalé přechody bez setrvačnosti. Pohyb Zvednutí na stránce je zatím ten původní pro nástavce
(ruce nedosáhnou na předmět); nový pohyb bez nástavců přepíše etapa 7. Tištěný katalog R16 nástavce ještě obsahuje – netisknout. Podklady: <code>kontrola/pevnost/ruka.py</code>,
<code>zdroj/pevnost/ukoly/ruka.json</code>.</p>"""

def aplikuj(s):
    if NASTAVCE_VYP not in s:
        if s.count(NASTAVCE_ZAP) != 1: raise ValueError('nenalezena funkce nástavců')
        s = s.replace(NASTAVCE_ZAP, NASTAVCE_VYP)
    if VERZE[1] not in s:
        for stara in VERZE[0]:
            if stara in s: s = s.replace(stara, VERZE[1]); break
        else: raise ValueError('neznámá verze stránky')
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
