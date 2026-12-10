"""Vloží do stránky H22 oddíl Pevnost (plán etap, kritéria, stav nosných dílů). Lze opakovat.

python3 -I zdroj/pevnost/sestav.py [stránka]     (výchozí web/app/emil-h22.html)
Data: zdroj/pevnost/etapy.json, zdroj/pevnost/audit-R16.json, kontrola/pevnost/kriteria.py.
"""
import sys, json, html as H, re
from pathlib import Path
TU = Path(__file__).resolve().parent; ROOT = TU.parents[1]
sys.path.insert(0, str(ROOT / 'kontrola' / 'pevnost')); import kriteria as K
VERZE = (('EMIL H22 / R16 · APLIKACE 0.22.0', 'EMIL H22 / R16 · APLIKACE 0.10.0', 'EMIL H22 / R16 · APLIKACE 0.11.0', 'EMIL H22 / R16 · APLIKACE 0.12.0', 'EMIL H22 / R16 · APLIKACE 0.13.0', 'EMIL H22 / R16 · APLIKACE 0.14.0', 'EMIL H22 / R16 · APLIKACE 0.15.0', 'EMIL H22 / R16 · APLIKACE 0.16.0', 'EMIL H22 / R16 · APLIKACE 0.17.0', 'EMIL H22 / R16 · APLIKACE 0.18.0', 'EMIL H22 / R16 · APLIKACE 0.19.0', 'EMIL H22 / R16 · APLIKACE 0.20.0', 'EMIL H22 / R16 · APLIKACE 0.21.0'), 'EMIL H22 / R17 · APLIKACE 0.23.0')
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
        mz = v.get('mezera_dilu_mm'); mez = '–' if mz is None else ('≥ 12 mm' if mz >= 11.99 else f'{cz(mz)} mm')   # kontrola počítá do 12 mm
        rows += (f'<tr><th scope="row">{H.escape(v["faze"])}</th><td>{H.escape(v["dotyky"])}</td><td>{uhly}</td>'
                 f'<td class="num">{round(v["vyuziti_statika"]*100)} %</td><td class="num">{round(v["vyuziti_mujoco"]*100)} %<br><small>{H.escape(v["kloub_mujoco"])}</small></td>'
                 f'<td class="num">{cz(v["naklon_po_usazeni_deg"])}°</td><td class="num">{mez}</td></tr>')
    return f"""<h4>Vstání po pádu (etapa 1b)</h4>
<p>Z lehu na břiše vstane robot přes čtyři opěrné polohy: odlepení hrudníku (lokty pokrčené), klik s nataženýma rukama, kolena pod boky a dřep s dlaněmi na zemi;
z dřepu se postaví stejně jako na konci zvedání ze země (kyčel 36 %). Každou polohu jsem vybral z mřížky úhlů tak, aby dlaně a holeně nebo chodidla ležely na podlaze
(do 3 mm), nic jiného podlahy nedosáhlo, statika simulátoru měla řešení a serva byla co nejméně vytížená. Pak jsem polohu usadil v MuJoCo se servy držícími úhly
a změřil vnitřní síly.</p>
<div class="pv-scroll"><table><thead><tr><th>Poloha</th><th>Opora</th><th>Úhly (levá strana, pravá zrcadlově)</th><th>Servo – statika</th><th>Servo – MuJoCo</th><th>Náklon po usazení</th><th>Nejmenší mezera dílů (i v přechodu)</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="muted"><b>Ověřené:</b> všechny čtyři polohy existují a serva je udrží; síly v kloubech jsou menší než při chůzi a přelezu, obálka zatížení se nezměnila
(nejvíc rameno 7 N, ohyb 0,3 N·m). <b>Odhad:</b> statika dělí váhu mezi opory optimálně, MuJoCo podle tuhosti serv; u dřepu s dlaněmi na zemi vychází v MuJoCo
rameno 86 %, protože pevně držené ruce a nohy se o zem přetlačují – v té fázi se mají ramenům snížit momentové meze (povolit). Přechody mezi polohami jsou pomalé,
setrvačnost jsem nepočítal. Vstání z lehu na zádech = převalení na břicho švihem paže a nohy; jen naplánované, nespočítané – zatížení je menší než u kliku.
<b>Oprava v etapě 4:</b> v původní poloze „kolena pod boky“ zasahovalo chodidlo do stehna (mezera 0 mm). Hledání poloh teď hlídá i srážky dílů – nesousední díly
aspoň 10 mm v poloze i v přechodu z předchozí polohy; nová poloha má kyčel −90°, koleno 110° a kotník 40°.</p>"""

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
přesahuje pevnost PETG napříč vrstvami už při běžném přelezu; rám předozadního ramene drží celou paži na dvou páscích 7 × 3,8 mm. Nové rámy všech článků a skříň trupu
jsou spočítané, ověřené pro celého robota (etapa 7) a od etapy 8 jsou v simulátoru jako revize R17. Než se podle nich postaví robot, ověř tisk zkouškami níže
(zkušební vzorky, vůle kapes serv, zatěžovací zkouška rámů).</p>
<h3>Etapy přepracování</h3>
<div class="pv-scroll"><table><thead><tr><th>#</th><th>Etapa</th><th>Obsah</th><th>Stav</th></tr></thead><tbody>{et}</tbody></table></div>
<p class="muted">Zadání: úkoly přelez schodu 21 cm, chůze po rovině, zvednutí předmětu ze země a vstání po pádu; břemeno tolik, kolik unesou stávající serva; ruka bere předměty přímo,
bez úchopových nástavců; materiál PETG.</p>
<h3>Kdy je díl hotový</h3>
<div class="pv-scroll"><table><thead><tr><th>Oblast</th><th>Zatížení</th><th>Mez</th></tr></thead><tbody>
<tr><th scope="row">Pevnost – provoz</th><td>{cz(K.FAKTOR_PROVOZ)}× špičky ze simulace všech úkolů</td><td>von Mises ≤ {cz(M['provoz_vm'])} MPa, tah napříč vrstvami ≤ {cz(M['provoz_z'])} MPa (rezerva {cz(K.REZERVA_PROVOZ,0)})</td></tr>
<tr><th scope="row">Pevnost – mezní stav</th><td>blokovací moment serva (asi {cz(K.FAKTOR_BLOKOVANI,0)}× jmenovitý) nebo pád</td><td>von Mises ≤ {cz(M['mezni_vm'])} MPa, tah napříč vrstvami ≤ {cz(M['mezni_z'])} MPa (rezerva {cz(K.REZERVA_MEZNI)})</td></tr>
<tr><th scope="row">Tuhost</th><td>provozní</td><td>posun osy dalšího kloubu ≤ {cz(M['posun_mm'])} mm a natočení ≤ {cz(M['natoceni_deg'])}° na díl; dlaň v celém řetězci ≤ {cz(M['retezec_mm'],0)} mm, chodidlo ≤ {cz(M['retezec_nohy_mm'],0)} mm s předkorekcí průhybu v pohybu; u nohou (rozhodnutí majitele 9. 12.) a paží (10. 12.) rozhoduje řetězec, tuhost dílu se jen vykazuje</td></tr>
<tr><th scope="row">Tisk</th><td>každý nosný díl</td><td>stěny ≥ {cz(M['stena_mm'],0)} mm, kolem šroubů ≥ {cz(M['kolem_sroubu_mm'],0)} mm, zaoblení koutů ≥ R {cz(M['zaobleni_mm'],0)} mm, nosné části bez podpěr, tah při ohybu ve vrstvách</td></tr>
<tr><th scope="row">Mezery</th><td>všechny pohyby stránky a klíčové polohy, obě strany</td><td>nový materiál ≥ 2 mm od dílů sousedních článků, ≥ 10 mm od nesousedních článků a krytů (návrh s rezervou 0,5 mm),
≥ 0,5 mm od vlastních serv a pák, ≥ 3 mm nad podlahou (při přelezu ≥ 3,5 mm od podlahy i schodu); přesná kontrola sítí: nesousední díly ≥ 9,5 mm jako R16, u sousedních kloubů nový rám nikde blíž než R16 a pod 2 mm</td></tr>
<tr><th scope="row">Funkce</th><td>celý robot</td><td>mezery a dynamika projdou kontrolou, serva v úkolech do jmenovitého momentu; hmotnost rozhodne simulace všech úkolů se stávajícími servy (rozhodnutí majitele 10. 12., do té doby strop +{int(M['narust_hmotnosti']*100)} %)</td></tr>
</tbody></table></div>
<p class="muted">PETG počítám konzervativně: {cz(K.PETG['pevnost_vrstvy_MPa'],0)} MPa ve vrstvách, {cz(K.PETG['pevnost_napric_MPa'],0)} MPa napříč vrstvami, modul {cz(K.PETG['modul_MPa']/1000)} GPa.</p>
{sekce_ukoly()}
{sekce_ruka()}
{sekce_paze()}
{sekce_trup()}
{sekce_nohy()}
{sekce_krk()}
{sekce_vule()}
{sekce_hmotnost(A)}
{sekce_celek()}
{sekce_vydani()}
{sekce_zkousky()}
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

NAZVY_RAMU = {0: 'Krk (rám natočení hlavy, drží servo předklonu)', 1: 'Hlava (rám předklonu, temeno)',
              8: 'Rám předozadního ramene (drží servo bočního zdvihu)', 9: 'Rám bočního ramene (drží servo lokte)',
              10: 'Rám předloktí (drží servo prstu, pevná čelist, dlaň)',
              2: 'Otočná kyčel (drží dvojici serv bočního náklonu)', 3: 'Vidlice kyčle (drží servo předozadní kyčle)', 4: 'Stehno (drží servo kolena)',
              5: 'Bérec (drží servo kotníku, opírá se návlekem o schod)', 6: 'Kotník (drží servo bočního náklonu kotníku)', 7: 'Chodidlo (opora o podlahu)'}
OSA_TISKU = {'x': 'tisk osou x článku svisle', 'y': 'tisk osou y článku svisle', 'z': 'tisk osou z článku svisle'}

def nacti(jm):
    f = ROOT / 'zdroj/pevnost/ukoly' / jm
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else None

def tab_ramu(Ls, tuhost_vykazat=False):
    """Řádky tabulky a náhledy nových rámů (ramy.json, ramy-nahledy.json): R16 na hrubé síti / nový na jemné síti."""
    R = nacti('ramy.json') or {}; N = nacti('ramy-nahledy.json') or {}; rows = ''; obr = ''; info = []
    for L in Ls:
        v = R.get(str(L))
        if not v or not v.get('overeni'): continue
        p = (v.get('r16') or v['kroky'][0])['hodnoty']; o = v['overeni']; n = o['hodnoty']; ns = N.get(str(L), {}); info.append((L, v, ns))
        ok = '<span class="pv-ok">vyhovuje</span>' if v['splneno'] else '<span class="pv-no">nevyhovuje</span>'
        nat = lambda h: f'{cz(h["natoceni_deg"], 2)}°' if h['natoceni_deg'] > 0 else 'natočení se nehodnotí'
        pr = lambda h: f'{cz(h["provoz_vm"])} / {cz(h["provoz_napric"])}' if h['provoz_vm'] > 0 else 'nehodnotí se'   # hlava: jen pád (mezní stav)
        tu = lambda h: f'{cz(h["posun_mm"], 2)} mm, {nat(h)}' if h['posun_mm'] > 0 else 'nehodnotí se'
        odkazy = ' · '.join(f'<a href="index.php?data=tisk-pevnost&amp;file={H.escape(s_)}" download>{"levý STL" if "-l-" in s_ else "pravý STL" if "-p-" in s_ else "STL"}</a>' for s_ in ns.get('soubory', []))
        kod = f'ram-{L:02d}' if L in (0, 1) else f'ram-{L:02d} / ram-{L + 10:02d}'
        rows += (f'<tr><th scope="row">{H.escape(NAZVY_RAMU.get(L, f"Rám článku {L}"))}<br><small>{kod}</small></th>'
                 f'<td class="num">{pr(p)}<br><b>{pr(n)}</b></td>'
                 f'<td class="num">{cz(p["mezni_vm"])} / {cz(p["mezni_napric"])}<br><b>{cz(n["mezni_vm"])} / {cz(n["mezni_napric"])}</b></td>'
                 f'<td class="num">{tu(p)}<br><b>{tu(n)}</b>' + ('<br><small>rozhoduje řetězec (oddíl Celý robot)</small>' if tuhost_vykazat else '') + '</td>'
                 f'<td class="num">{cz(v["objem_r16_cm3"], 0)} cm³ · {cz(v["hmotnost_r16_g"], 0)} g<br><b>{cz(v["objem_cm3"], 0)} cm³ · {cz(v["hmotnost_g"], 0)} g</b></td>'
                 f'<td>{ok}<br><small>{OSA_TISKU[o["smer_tisku"]]}, jemná síť {cz(o["prvku"] / 1000, 0)} tis. prvků</small><br>{odkazy}</td></tr>')
        if ns.get('nahled'):
            nz = H.escape(NAZVY_RAMU.get(L, f'Rám článku {L}'))
            obr += (f'<figure class="pv-fig"><img alt="{nz} – R16 červeně, nový modře" src="data:image/png;base64,{ns["nahled"]}" style="max-width:100%;height:auto">'
                    f'<figcaption class="muted">{nz}: R16 červeně, nový modře{"" if L in (0, 1) else " (levá strana)"}.</figcaption></figure>')
    M = K.MEZE
    hlav = (f'<div class="pv-scroll"><table><thead><tr><th>Rám (R16 / <b>nový</b>)</th><th>Provoz: von Mises / napříč vrstvami, MPa (mez {cz(M["provoz_vm"], 1)} / {cz(M["provoz_z"], 0)})</th>'
            f'<th>Mezní stav, MPa (mez {cz(M["mezni_vm"], 1)} / {cz(M["mezni_z"], 0)})</th><th>Tuhost: posun a natočení úchytu dalšího serva (mez {cz(M["posun_mm"], 1)} mm, {cz(M["natoceni_deg"], 1)}°)</th>'
            f'<th>Objem · hmotnost tisku</th><th>Výsledek</th></tr></thead><tbody>{rows}</tbody></table></div>')
    return hlav if rows else '', obr, info

def mezery_text():
    """Souhrn přesné kontroly mezer s novými rámy (zdroj/pevnost/ukoly/mezery-etapa4.json, kontrola/pevnost/mezery_nove.py)."""
    soubory = sorted((ROOT / 'zdroj/pevnost/ukoly').glob('mezery-etapa*.json'), key=lambda p: int(p.stem.split('etapa')[1]))   # nejnovější kontrola (všechny hotové rámy)
    Z = json.loads(soubory[-1].read_text(encoding='utf-8')) if soubory else None
    if not Z: return 'Přesnou kontrolu mezer s novými rámy jsem ještě nespustil.'
    jm = {0: ('krk', 'm'), 1: ('hlava', 'f'), 2: ('otočná kyčel', 'f'), 3: ('vidlice kyčle', 'f'), 4: ('stehno', 'n'), 5: ('bérec', 'm'), 6: ('kotník', 'm'),
          7: ('chodidlo', 'n'), 8: ('rameno', 'n'), 9: ('boční rameno', 'n'), 10: ('předloktí', 'n'), 11: ('prst', 'm'), 22: ('trup', 'm')}
    def dil(l):
        if l in (0, 1, 22): return jm[l][0]
        z, pr = (l - 10, True) if l >= 12 else (l, False); n, r = jm[z]
        return {'m': ('pravý ', 'levý '), 'f': ('pravá ', 'levá '), 'n': ('pravé ', 'levé ')}[r][0 if pr else 1] + n
    def pohyb_jm(n):
        n = n or ''
        if n.startswith('zved-rukama-'):
            _, _, h, g = n.split('-')[:4]; return f'zvedání rukama, úchop {h} mm' + (f', prst {g}°' if g != '0' else '')
        return {'prelez': 'přelez', 'vstavani': 'vstávání', 'chuze-power': 'silná chůze', 'tanec': 'tanec', 'sed': 'sed'}.get(n, n)
    def par(d): return f'{dil(d["a"][0])} × {dil(d["b"][0])}'
    t = []
    R16_MIN = 9.51   # nejmenší mezera R16 (oficiální kontrola přelezu): pravá otočná kyčel × pravé stehno, na dílech R16 (serva), nový materiál ji nemění
    for k, nz in (('prelez', 'přelez'), ('vse', 'všechny pohyby a klíčové polohy')):
        if k not in Z or not Z[k]['dvojice']: continue
        nove = set(Z[k].get('nove_ramy', [])); d = Z[k]['dvojice'][0]; jako_r16 = abs(d['mm'] - R16_MIN) < 0.02
        tx = f'{nz} ({Z[k]["poloh"]:,} poloh)'.replace(',', '\u00a0') + f': nejmenší mezera nesousedních dílů {cz(d["mm"], 2)} mm ({par(d)}' + (', stejně jako u R16 – místo na dílech R16' if jako_r16 or not {d['a'][0], d['b'][0]} & nove else '') + ')'
        dn = next((x for x in Z[k]['dvojice'] if {x['a'][0], x['b'][0]} & nove and not abs(x['mm'] - R16_MIN) < 0.02), None)
        if dn and dn is not d: tx += f', nejblíž jinde {cz(dn["mm"], 2)} mm ({par(dn)}, {pohyb_jm(dn.get("pohyb"))})'
        t.append(tx)
    if 'sousedni' in Z:
        por = [o for o in Z['sousedni'] if not o['ok']]
        t.append('sousední klouby v celém rozsahu pohybu: ' + ('žádný nový rám se nepřiblíží k sousednímu rámu ani dílům víc než R16 a pod 2 mm' if not por else
                 f'{len(por)} porušení (nejmenší {cz(min(o["nove_mm"] for o in por), 2)} mm)'))
    return '; '.join(t) + '.'

def sekce_paze():
    tab, obr, info = tab_ramu((8, 9, 10), tuhost_vykazat=True)
    if not tab: return ''
    pod3 = [ns.get('tloustka', {}).get('podil_pod_3mm', 0) for _, _, ns in info]; prv = [v['overeni']['prvku'] for _, v, _ in info]
    dv = sum(v['objem_cm3'] - v['objem_r16_cm3'] for _, v, _ in info); dm = sum(v['hmotnost_g'] - v['hmotnost_r16_g'] for _, v, _ in info)
    R_ = nacti('ramy.json') or {}
    k9 = ((R_.get('9') or {}).get('kroky') or [{}])[0].get('hodnoty') or {}
    meze = '; '.join(f'{NAZVY_RAMU[L_].split(" (")[0].lower()} {kr.split("(")[1].split(" – ")[0].replace(".", ",")}' for L_ in (8, 9)
                     for kr in [str((R_.get(str(L_)) or {}).get('kriterium', ''))] if '(' in kr)
    return f"""<h3>Paže (etapa 3, přepočítáno v etapě 4, dorostlé v etapě 7)</h3>
<p><b>Oprava:</b> rámy paží z etapy 3 porušovaly pravidlo projektu, že díly nesousedních článků mají mít mezi sebou aspoň 10 mm – při silné chůzi se předloktí
přiblížilo ke stehnu na 8,46 mm. Volný prostor jsem tehdy počítal s jediným odstupem 2 mm a jen v 1 284 polohách. V etapě 4 jsem pravidla zpřesnil a paže
spočítal znovu. V etapě 6 jsem je ještě upravil kvůli vůli k vlastním servům (oddíl Vůle k vlastním dílům níže); platné STL jsou v tabulce.
<b>Etapa 7:</b> po opravě výpočtu MKP a se zatížením těžšího robota (doladěný přelez víc zatíží pravou paži) rámy paží nesplňovaly tuhost dílu, dlaň se v provozu
prohnula o 4,0–4,1 mm místo 3 mm a rám bočního ramene by konečnou obálku neunesl (tah napříč vrstvami nad mezí 5 MPa).
Podle rozhodnutí majitele z 10. 12. paže dorostly do pevnosti a tak, aby dlaň splnila řetězec 3 mm; tuhost dílu se jen vykazuje, stejně jako u nohou. Meze dílu pro
dorůstání jsem odvodil z řetězce{(': ' + meze) if meze else ''}. Předloktí s konečnou obálkou pevnost splní beze změny. Nový materiál už neroste do 1,6 mm od úchytu
dalšího serva (body zatížení v MKP) – jinak by se úchyt rozšířil mimo skutečný styk se servem.</p>
<p>Nový materiál smí jen tam, kam v žádném pohybu nedosáhne nic jiného: aspoň 2 mm od dílů sousedních článků (rám, servo, páka), aspoň 10 mm od nesousedních článků
a krytů, obojí s rezervou 0,5 mm na vzorkování poloh a vyhlazení sítě, 0,5 mm od vlastních serv a pák, aspoň 3 mm nad podlahou (při přelezu 3,5 mm od podlahy i schodu)
a s volným přístupem šroubovákem ke šroubům. Polohy: všechny pohyby stránky (přelez, chůze, otočení, sed, tanec, zvedání) a klíčové polohy vstávání a zvedání rukama
s přechody mezi nimi, obě strany; sousední klouby se procházejí po 1°, ostatní po 2°. Čtyři staré pohyby (schody 150 a 180 mm, chůze R6 a R7) jsou vynechané – díly se
v nich srážejí už v R16 a stránka je nenabízí. Zatížení a postup MKP jako v etapě 3; nově v mezním stavu i ohyb od blokovacího momentu serv dál v řetězci (loket, prst).</p>
{tab}
{obr}
<p class="muted"><b>Ověřené výpočtem:</b> všechny tři rámy splní pevnost v provozu i mezním stavu na jemné síti z tiskových STL ({cz(min(prv) / 1000, 0)}–{cz(max(prv) / 1000, 0)} tisíc prvků),
tuhost rozhoduje řetězec k dlani (oddíl Celý robot);
tah napříč vrstvami platí pro uvedený směr tisku. Rám ke stažení je přesná síť R16 sjednocená s přidaným materiálem (vodotěsná). Mezery jsem ověřil na přesných sítích
stejnou metodou jako automatická kontrola (FCL): {mezery_text()}
<b>Cena:</b> rámy jedné paže jsou o {cz(dv, 0)} cm³ objemnější a při tisku s 5 obvody a 40 % výplní asi o {cz(dm, 0)} g těžší, obě paže o {cz(2 * dm, 0)} g.
<b>Odhad a omezení:</b> MKP počítá plný materiál a zatížení jen přes šrouby; povrch je z voxelů 0,5 mm vyhlazený, tvarem „organický“; místně zůstávají stěny pod 3 mm
({cz(max(pod3) * 100, 0)} % hřebene u nejhoršího rámu – kolem kapes serv, kam se pro pohyb přidat nesmí) – tisknout plně. Od vydání R17 (etapa 8) jsou nové rámy
v simulátoru a jeho 3D modelu a prošly s nimi oficiální kontrolou mezer a dynamiky (oddíl R17 u přehrávače). STL jsou v souřadnicích článku robota (mm), pravé jsou zrcadlené levé.
Podklady: <code>kontrola/pevnost/ram_rust.py</code>, <code>prostor.py</code>, <code>mezery_nove.py</code>, <code>zdroj/pevnost/ukoly/ramy.json</code>.</p>"""

def sekce_nohy():
    tab, obr, info = tab_ramu((2, 3, 4, 5, 6, 7), tuhost_vykazat=True)
    if not tab: return ''
    prv = [v['overeni']['prvku'] for _, v, _ in info]; pod3 = [ns.get('tloustka', {}).get('podil_pod_3mm', 0) for _, _, ns in info]
    dm = sum(v['hmotnost_g'] - v['hmotnost_r16_g'] for _, v, _ in info); hotove = len(info)
    nesp = [NAZVY_RAMU[L].split(' (')[0] for L, v, _ in info if not v['splneno']]
    return f"""<h3>Nohy (etapa 5, dorostlé v etapě 7)</h3>
<p>Rámy nohou dorůstají stejně jako paže (pravidla mezer, polohy, MKP, ověření jemnou sítí). Zatížení: nejhorší ze všech úkolů pro kloub, jehož servo rám nese,
provoz 1,5×, mezní stav blokovacím momentem serva v ose a jako ohyb od serv dál v řetězci; bérec navíc 30 N na návleku při opření o hranu schodu, chodidlo reakce
podlahy na celé spodní ploše. <b>Rozhodnutí majitele z 9. 12. 2026:</b> nohy dorůstají jen do splnění pevnosti (nepraskne s rezervou 3 v provozu a 1,5 v mezním stavu);
tuhost na díl se jen vykazuje a celkovou tuhost nohy posuzuje řetězec (chodidlo ≤ {cz(K.MEZE['retezec_nohy_mm'], 0)} mm v provozu – rozhodnutí majitele z 10. 12.,
průhyb se předkoriguje v pohybu). Důvod: tuhost 0,5 mm a 0,5° by stehno nedosáhlo ani po 14 krocích dorůstání a obě kyčle by spotřebovaly zbytek rozpočtu hmotnosti.
<b>Etapa 7:</b> po opravě výpočtu MKP (jednotková síla v ose kloubu) a se zatížením těžšího robota (síly v nohou o 20–25 % vyšší) pevnost nesplnily otočná kyčel,
vidlice kyčle, bérec, kotník a chodidlo – dorostly znovu (STL „etapa7“, bérec poprvé, dřív vyhověl beze změny); stehno vyhovělo. Vidlici jsem po dorůstání přesně
ořízl, aby zůstala 2 mm od dorostlé otočné kyčle v celém rozsahu kloubu. Tabulka ukazuje R16 a platný rám.</p>
{tab}
{obr}
<p class="muted"><b>Ověřené výpočtem:</b> {hotove} rámů nohy{(' – pevnost splní všechny' if not nesp else ' – pevnost nesplní: ' + ', '.join(nesp))} na jemné síti
({cz(min(prv) / 1000, 0)}–{cz(max(prv) / 1000, 0)} tisíc prvků); tah napříč vrstvami platí pro uvedený směr tisku. Mezery: {mezery_text()}
<b>Cena:</b> rámy jedné nohy asi o {cz(dm, 0)} g těžší, obě nohy o {cz(2 * dm, 0)} g. <b>Odhad a omezení:</b> plný materiál, zatížení přes šrouby a pouzdra serv;
tuhost jednotlivých rámů je ve sloupci tuhosti jen pro informaci – vyhodnotí ji řetězec v etapě 7; místně stěny pod 3 mm ({cz(max(pod3) * 100, 0)} % hřebene
u nejhoršího rámu, kolem kapes serv) – tisknout plně. V simulátoru jsou od R17. STL v souřadnicích článku (mm), pravé zrcadlené.
Podklady: <code>kontrola/pevnost/ram_rust.py</code> (<code>--jen-pevnost</code>), <code>zdroj/pevnost/ukoly/ramy.json</code>.</p>"""

def sekce_krk():
    tab, obr, info = tab_ramu((0, 1))
    if not tab: return ''
    prv = [v['overeni']['prvku'] for _, v, _ in info]; pod3 = [ns.get('tloustka', {}).get('podil_pod_3mm', 0) for _, _, ns in info]
    dm = sum(v['hmotnost_g'] - v['hmotnost_r16_g'] for _, v, _ in info)
    nesp = [NAZVY_RAMU[L].split(' (')[0] for L, v, _ in info if not v['splneno']]
    r = {L: v for L, v, _ in info}; h1 = r.get(1, {}).get('r16', {}).get('hodnoty') if 1 in r else None
    pad = (f' Rám hlavy R16 by pád na temeno neunesl: tah napříč vrstvami {cz(h1["mezni_napric"])} MPa proti mezi {cz(K.MEZE["mezni_z"], 0)} MPa.'
           if h1 and h1['mezni_napric'] > K.MEZE['mezni_z'] else '')
    k0 = (r.get(0) or {}).get('overeni', {}).get('hodnoty') or {}
    return f"""<h3>Krk a hlava (etapa 6, krk dorostlý v etapě 7)</h3>
<p>Krk a hlava mají každý jeden rám uprostřed robota (bez levé a pravé verze). Dorůstají stejně jako paže a nohy: nový materiál jen do volného prostoru podle pravidel mezer
ve všech pohybech a klíčových polohách, MKP po krocích, nakonec ověření jemnou sítí. <b>Krk</b> je rám, který otáčí servo natočení hlavy a který drží servo předklonu.
Nese hlavu (0,1 kg) s rázy při chůzi a vstávání (3× tíha), provoz 1,5×, mezní stav blokovacím momentem serva předklonu; hodnotí se pevnost i tuhost.
<b>Hlava</b> je rám, který naklání servo předklonu. V úkolech nenese skoro nic, rozhoduje <b>pád na temeno</b>: 30 N na horní plošku hlavy. Je to havarijní stav,
proto se počítá jen jako mezní stav (stejně jako pády u trupu) a provoz ani tuhost se pro něj nehodnotí.{pad}
<b>Etapa 7:</b> po opravě výpočtu MKP hlava vyhovuje; krk splnil pevnost, ale ne tuhost (natočení úchytu serva předklonu 1,04° místo 0,5°), proto dorostl{(f' – nyní {cz(k0["natoceni_deg"], 2)}° a posun {cz(k0["posun_mm"], 2)} mm' if k0.get('natoceni_deg') else '')}.</p>
{tab}
{obr}
<p class="muted"><b>Ověřené výpočtem:</b> {len(info)} rámy{(' – splní všechna kritéria' if not nesp else ' – nesplní: ' + ', '.join(nesp))} na jemné síti
({cz(min(prv) / 1000, 0)}–{cz(max(prv) / 1000, 0)} tisíc prvků); tah napříč vrstvami platí pro uvedený směr tisku. Mezery: {mezery_text()}
<b>Cena:</b> krk a hlava dohromady asi o {cz(dm, 0)} g těžší. <b>Odhad a omezení:</b> plný materiál, zatížení přes šrouby a pouzdra serv; pád na temeno jako síla 30 N
na plošku bez chrániče (skutečný náraz závisí na tom, jak robot padá a na co dopadne);
místně stěny pod 3 mm ({cz(max(pod3) * 100, 0)} % hřebene u horšího rámu) – tisknout plně. V simulátoru jsou od R17. STL v souřadnicích článku (mm).
Podklady: <code>kontrola/pevnost/ram_rust.py</code>, <code>zdroj/pevnost/ukoly/ramy.json</code>.</p>"""

def sekce_vule():
    """Vůle nových rámů k vlastním dílům (serva, šrouby, kryty a úchyty) – mezery_nove.py --vlastni, uloženo v mezery-etapa6.json."""
    soubory = sorted((ROOT / 'zdroj/pevnost/ukoly').glob('mezery-etapa*.json'), key=lambda p: int(p.stem.split('etapa')[1]))
    Z = json.loads(soubory[-1].read_text(encoding='utf-8')) if soubory else {}; V = Z.get('vlastni')
    if not V: return ''
    etapa_kontroly = soubory[-1].stem.split('etapa')[1]
    por = [o for o in V if not o['ok']]; vule_kryty = [o['nove_mm'] for o in V if o['druh'] == 'cover' and o['r16_mm'] > 0.05]
    uchyty = [o for o in V if o['druh'] == 'cover' and o['r16_mm'] <= 0.05]
    zmena_uchytu = max((o['prunik_novy_mm3'] - o['prunik_r16_mm3'] for o in uchyty), default=0.0)
    vysl = ('žádný nový rám nezasahuje do vlastních dílů víc než rám R16 a všude, kde měl R16 vůli, je od nich nový materiál aspoň 0,5 mm' if not por else
            f'{len(por)} porušení – ' + ', '.join(f'{H.escape(o["dil"])} na článku {o["clanek"]}' for o in por[:5]))
    return f"""<h3>Vůle k vlastním dílům a uchycení krytů (etapa 6)</h3>
<p>Při kontrole krku a hlavy jsem poprvé přesně porovnal každý nový rám s díly, které na něm sedí: pouzdra a páky serv, šrouby, kryty a jejich úchyty.
Dosavadní přesné kontroly hlídaly jen mezery k ostatním článkům v pohybu. Našel jsem zásahy, se kterými by robot nešel smontovat:</p>
<ul>
<li><b>Vidlice kyčle</b> – nový materiál dorostl 10,6 cm³ dovnitř pouzdra serva předozadní kyčle; <b>otočná kyčel</b> – 0,2 a 0,4 cm³ do pouzder serv bočního náklonu.
Příčina: vlastní díly se při hledání volného prostoru braly jen jako body povrchu a dutina velkého pouzdra serva (kvádr s dlouhými ploškami) se nevyplnila.</li>
<li><b>Krk, stehno, kotník, obě ramena a předloktí</b> – nový materiál se dotýkal pouzder serv nebo hlav šroubů (vyhlazený povrch přidaného materiálu vystoupil
až k nim); <b>hlava</b> – zasahovala o 4 mm³ do páky serva předklonu a o 3 mm³ víc než R16 do úchytu obličeje.</li>
<li><b>Trup</b> – kýl mezi kyčlemi zasahoval 3 mm do obou serv kyčlí (chyba rozměru) a podstavce zalévaly šrouby pouzder serv kyčlí.</li>
</ul>
<p><b>Oprava:</b> vlastní díly se nově berou plně. Z rámů jsem odebral nový materiál uvnitř dílů a blíž než 1,25 mm k nim (materiál R16 zůstal beze změny);
rámy, kterým tím klesla pevnost (kotník), a rámy, které z pouzder přišly o velký kus (obě kyčle), dorostly znovu do opraveného volného prostoru. Kýl trupu končí
u podstavců a šrouby pouzder mají v podstavcích otvory. Všechny dotčené rámy jsem znovu ověřil MKP na jemné síti a znovu prošel přesnou kontrolu mezer v pohybu.</p>
<p class="muted"><b>Ověřené výpočtem</b> (kontrola po etapě {etapa_kontroly}; FCL vzdálenost a objem průniku na mřížce 0,25 mm, {len(V)} dvojic rám × vlastní díl, levá strana – pravá je zrcadlová): {vysl}.
<b>Uchycení krytů:</b> kryty obličeje (štít, hledí, světla a úchyt obličeje) a kryt stehna s úchytem se přichytí stejně jako u R16 – nové rámy obsahují celé rámy R16
s jejich úchyty, styčné plochy krytů a úchytů s rámem zůstaly stejné ({'beze změny průniku zalisovaných úchytů' if zmena_uchytu <= 0.05 else f'průnik úchytů větší o {cz(zmena_uchytu, 1)} mm³'})
a tam, kde měl R16 ke krytu vůli, je nový materiál od krytů nejméně {cz(min(vule_kryty), 1) if vule_kryty else '–'} mm. Návlek holeně (TPU na záliscích M2) sedí
na bérci jako u R16 – dorostlý bérec z etapy 7 obsahuje celý bérec R16 i s úchyty návleku. Kryty trupu nahradily v etapě 4 nosné desky skříně přišroubované do nálitků se zálisky.
<b>Odhad a omezení:</b> vůle 0,5 mm je vůle modelu; skutečnou vůli tisku (tolerance tiskárny, smrštění PETG) ověří zkušební tisk v etapě 8. Kontrola: <code>mezery_nove.py --vlastni</code>,
ořez <code>orez_presny.py --vlastni</code>.</p>"""

NAZVY_UKOLU = {'prelez': 'Přelez schodu 210 mm', 'chuze': 'Chůze', 'otoceni': 'Otočení o 90°', 'zvedani': 'Zvedání s břemenem 1,5 kg (původní pohyb)', 'sed': 'Sed'}

def sekce_zved(Hm, Ob):
    """Etapa 7, část 4: zvednutí ze země rukama bez nástavců s konečnou hmotností (zved-rukama.json, kontrola/pevnost/zved_rukama.py)."""
    Z = nacti('zved-rukama.json')
    if not Z or not Z.get('vysledky'): return ''
    V = Z['vysledky']; zv = Z.get('zvladne', {}); Po = Z.get('pohyb', {}); Me = Z.get('mezery', {})
    KR = {'Kyčel · předozadní pohyb': 'kyčel', 'Koleno': 'koleno', 'Kotník · boční náklon': 'kotník bočně', 'Kotník · předozadní pohyb': 'kotník',
          'Kyčel · boční náklon': 'kyčel bočně', 'Rameno · předozadní pohyb': 'rameno', 'Rameno · boční zdvih': 'rameno bočně', 'Loket': 'loket'}
    def kratce(n): b = n.rsplit(' · ', 1)[0] if n.endswith((' · L', ' · P')) else n; return KR.get(b, b)
    def bunka(r):
        if not r: return '–'
        n, v = max(((n, v) for n, v in r['klouby'].items() if v['jmen'] > 0.2), key=lambda kv: kv[1]['tau95'] / kv[1]['jmen'])
        pct = f'<small>{H.escape(kratce(n))} {round(100 * v["tau95"] / v["jmen"])} %</small>'
        if r['uspech'] and r['naklon_max_deg'] < 5 and r['na_mezi'] <= 0.02: return f'<span class="pv-ok">✓</span> {pct}'
        if r.get('pad_s') is not None: return f'<span class="pv-no">pád</span><br><small>v {cz(r["pad_s"], 1)} s úseku</small>'
        return f'<span class="pv-run">na mezi {cz(100 * r["na_mezi"], 0)} % času</span><br>{pct}'
    BR = [0, 250, 500, 750, 1000, 1250]; rows = ''
    def kg(g): g = int(round(g)); return f'{g} g' if g < 1000 else f'{cz(g / 1000, 2 if g % 1000 else 0)} kg'
    for v in (40, 80):
        for ruce, sfx, nz in (('obe', '', 'obě ruce'), ('prava', '_P', 'pravá ruka')):
            bun = ''.join(f'<td>{bunka(V.get(f"{v}_{"lehke" if g <= 250 else "tezke"}_{g}{sfx}"))}</td>' for g in BR)
            if bun.count('<td>–</td>') == len(BR): continue
            rows += f'<tr><th scope="row">{v} mm · {nz}<br><small>zvládne {kg(zv.get(f"{v}_{ruce}", 0))}</small></th>{bun}</tr>'
    hl = ''.join(f'<th>{kg(g)}</th>' for g in BR)
    me = [m for m in Me.values()]; me_veta = (f' Mezery obou drah s novými rámy jsem ověřil přesnou kontrolou po 0,04 s: nesousední články nejméně {cz(min(m["minimum_mm"] for m in me), 1)} mm '
                                            f'(ve stoji, jako ve všech pohybech), nejnižší díl mimo chodidla {cz(min(m["podlaha_mm"] for m in me), 1)} mm nad podlahou.') if me else ''
    st1 = Po.get('40-tezke', {}).get('s_predmetem', {}).get('1000', {}).get('vyuziti'); st15 = Po.get('40', {}).get('s_predmetem', {}).get('1000', {}).get('vyuziti')
    zm = (Ob.get('zved_rukama') or {}).get('zvetsene_slozky') or []
    ZN = {'F': 'síla', 'Mb': 'ohyb', 'Mx': 'moment v ose'}
    gr = {}
    for s_ in zm: gr.setdefault(s_.rsplit(' ', 1)[1], []).append(kratce(s_.rsplit(' ', 1)[0]))
    zm_veta = ', '.join(f'{ZN[c]} ({", ".join(H.escape(j) for j in sorted(set(js)))})' for c, js in sorted(gr.items(), key=lambda kv: 'F Mb Mx'.split().index(kv[0])))
    z40, z80 = zv.get('40_obe', 0), zv.get('80_obe', 0); zp = min(zv.get('40_prava', 0), zv.get('80_prava', 0))
    return f"""<h4>Zvednutí ze země rukama bez nástavců (část 4)</h4>
<p>Etapa 2 našla polohy dřepu, ze kterých ruka dosáhne na madlo 40 a 80 mm nad zemí – madla stojí vedle chodidel (dvě tašky nebo košíky, nebo jeden předmět
jednou rukou) – a břemeno odhadla ze statiky mezipoloh lehčího robota R16. Teď je z nich celý pohyb (29 s): stoj → dřep s otevřenými čelistmi (5 s) →
sevření madla → vstávání s předmětem do nosné polohy u hrudi (6 s) → výdrž → spuštění → otevření čelistí → návrat do stoje. Chodidla stojí celou dobu
naplocho na stejném místě. Lineární průběh kloubů by v půli dřepu dostal těžiště prázdného robota 2 mm za paty, proto kyčle vedou ohyb a při narovnání
zaostávají. S těžkým předmětem je to naopak – břemeno vpředu drží těžiště nad chodidly a pozdě narovnané kyčle by přetížily jejich servo (statika s 1 kg:
{round(100 * st15) if st15 else '–'} % místo {round(100 * st1) if st1 else '–'} % jmenovitého momentu) – proto robot s předmětem nad 250 g vstává a spouští se lineárně.{me_veta}</p>
<div class="pv-scroll"><table><thead><tr><th>Madla nad zemí</th>{hl}</tr></thead><tbody>{rows}</tbody></table></div>
<p class="muted">MuJoCo s hmotnostmi nových rámů ({cz(Hm['hmotnost_nova_kg'], 2)} kg), serva omezená jmenovitým momentem; ✓ = projde (bez pádu, náklon do 5°, žádné servo na
mezi déle než 2 % času), u něj nejvytíženější servo (95. percentil proti jmenovitému momentu). Do 250 g celý cyklus s břemenem po celou dobu, těžší předmět jen
úsek s předmětem v rukou – bere se a pokládá v klidném dřepu a prázdné úseky jsou tytéž jako bez břemene. <b>Ověřené výpočtem:</b> robot s konečnou hmotností zvedne
ze země oběma rukama <b>{cz(z40 / 1000, 2)} kg za madla 40 mm nad zemí a {cz(z80 / 1000, 2)} kg za madla 80 mm</b>, jednou rukou {cz(zp / 1000, 2)} kg; víc nepovolí servo
kyčle (předozadní pohyb) na jmenovitém momentu. Etapa 2 počítala s 1 kg až do stoje – s o čtvrtinu těžším robotem je to u nízkých madel {cz(z40 / 1000, 2)} kg. Rámy jsou
navržené na břemeno 1,5 kg, mají tedy rezervu. Zatížení kloubů z těchto běhů jsem přidal do obálky{(": zvětšilo " + zm_veta + " – vše pod hodnotami, na které jsou rámy navržené od etapy 1, takže se žádný rám nemění") if zm_veta else ""}.
<b>Odhad:</b> břemeno je bod v čelistech (taška se houpe), tření madla v čelistech, chůze s předmětem není spočítaná. V simulátoru je od R17 v režimu Zvednutí (pracovní sestava R17:
madlo 40 nebo 80 mm, obě ruce nebo pravá, hmotnost předmětu); archivní sestavy ukazují původní pohyb pro nástavce. Podklady: <code>kontrola/pevnost/zved_rukama.py</code>, <code>zdroj/pevnost/ukoly/zved-rukama.json</code>,
pohyby <code>zdroj/pevnost/pohyby/zvedani-rukama-*.json.gz</code>.</p>"""

def sekce_tisk():
    """Etapa 7, část 5: tiskový katalog nových rámů (projekty 3MF pro Kobra S1 Max) a pořadí montáže (tisk-ramu.json, kontrola/pevnost/tisk_ramu.py)."""
    K = nacti('tisk-ramu.json')
    if not K or not K.get('dily'): return ''
    OS = {'x': 'X (do strany)', 'y': 'Y (dopředu)', 'z': 'Z (svisle)'}
    def odk(f, t): return f'<a href="index.php?data=tisk-pevnost&amp;file={H.escape(f)}" download>{t}</a>'
    skup = {}
    for d in K['dily']:
        k = (d['clanek'] - 10 if d['clanek'] >= 12 and d['clanek'] != 22 else d['clanek'], d['stl'].split('-')[2] if d['clanek'] == 22 else '')
        skup.setdefault(k, []).append(d)
    rows = ''
    for k in sorted(skup, key=lambda k: (k[0] if k[0] != 22 else -1, k[1])):
        ds = skup[k]; d = ds[0]; nz = d['nazev'].split(' · ')[0]
        sb = ' · '.join(odk(x['projekt'], ('levý ' if x['strana'] == 'L' else 'pravý ' if x['strana'] == 'P' else '') + '3MF') for x in ds)
        sb += '<br><small>' + ' · '.join(odk(x['stl'], ('levý ' if x['strana'] == 'L' else 'pravý ' if x['strana'] == 'P' else '') + 'STL') for x in ds) + '</small>'
        pod = '<span class="pv-run">podpěry</span>' if d['podpery'] else '<span class="pv-ok">bez podpěr</span>'
        rows += (f'<tr><th scope="row">{H.escape(nz)}{" ×2" if len(ds) > 1 else ""}</th><td>{sb}</td><td>{OS[d["osa_tisku"]]}</td>'
                 f'<td class="num">{" × ".join(cz(x, 0) for x in d["rozmery_mm"])}</td><td class="num">{cz(d["kontakt_mm2"], 0)} mm²</td>'
                 f'<td>{pod}<br><small>převisy {cz(d["previsy_mm2"] / 100, 0)} cm²</small></td><td class="num">{cz(d["hmotnost_odhad_g"], 0)} g</td></tr>')
    pr = K['profil']; nep = [d for d in K['dily'] if d['kontakt_mm2'] < 20]
    pv = [d['previsy_mm2'] / 100 for d in K['dily'] if d['clanek'] != 22]; kor = next((d['previsy_mm2'] / 100 for d in K['dily'] if d['stl'].startswith('ram-22-korpus')), 0)
    mont = ''; sest = None
    for i, m in enumerate(K.get('montaz', []), 1):
        if m['podsestava'] != sest:
            if sest is not None: mont += '</ol>'
            sest = m['podsestava']; mont += f'<p><b>{H.escape(sest)}</b></p><ol start="{i}">'
        mont += f'<li>{H.escape(m["krok"])}</li>'
    if sest is not None: mont += '</ol>'
    return f"""<h4>Tiskový katalog nových rámů (část 5)</h4>
<p>Každý nový rám má projekt 3MF pro OrcaSlicer nebo Anycubic Slicer Next: díl je natočený a posazený doprostřed desky Kobra S1 Max (350 × 350 mm),
s nastavením tiskárny, trysky 0,4 mm a PETG převzatým z ověřeného projektu pro tuto tiskárnu (Emil na vysavači) a se změnami, se kterými počítá
odhad hmotnosti a pevnost: {pr['wall_loops']} obvodů (2,25 mm), výplň {pr['sparse_infill_density'].replace('%', ' %')} gyroid, {pr['top_shell_layers']} horních
a dolních vrstev, vrstva 0,2 mm, stromové podpěry automaticky od 45°. <b>Směr vrstev je daný pevnostním výpočtem</b> – MKP posuzovala tah napříč vrstvami
právě v tomto směru, díl se proto nesmí ve sliceru otočit jinak (ze dvou smyslů osy jsem vybral ten s menšími převisy).</p>
<div class="pv-scroll"><table><thead><tr><th>Díl</th><th>Soubory</th><th>Vrstvy kolmo k ose</th><th>Na desce, mm</th><th>První vrstva</th><th>Podpěry</th><th>Odhad hmotnosti</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="pv-warn"><b>Kritérium „nosné části bez podpěr“ nové rámy nesplňují.</b> Dorostlé rámy mají zaoblené tvary bez rovné základny: ve směru tisku, který
vyžaduje pevnost, leží {len(nep)} z {len(K['dily'])} dílů na podložce jen bodem (první vrstva pod 20 mm²) a všechny rámy mají převisy {cz(min(pv), 0)}–{cz(max(pv), 0)} cm², korpus trupu
{cz(kor, 0)} cm² (stropy a police uvnitř skříně). Tisknou se tedy na stromových podpěrách. Po tisku je potřeba očistit dosedací plochy serv a otvory a zkontrolovat,
že na podpěrách neleží stěny, které nesou zatížení. Aby šly rámy tisknout bez podpěr, musel by růst hlídat úhel převisu – to by změnilo tvary a vyžádalo
nové ověření pevnosti, řeším to až na pokyn.</p>
<p class="muted"><b>Ověřené výpočtem:</b> sítě jsou uzavřené a jejich objem odpovídá STL, díly se vejdou na desku, projekty načte knihovna lib3mf. <b>Odhad:</b> hmotnost
je odhad 5 obvodů + 40 % výplně (celkem {cz(K['celkem_g'], 0)} g za {len(K['dily'])} dílů). Projekty jsem nerozřezal – v tomto prostředí slicer není –
gramy, čas a skutečné podpěry ukáže až slicer. Pevnost i tuhost počítala MKP s plným materiálem; tisk s výplní je poddajnější a jeho skutečnou pevnost
ověří zatěžovací zkouška v etapě 8. Beze změny z katalogu R16 zůstávají {', '.join(K.get('beze_zmeny_r16', []))}; netisknout {'; '.join(K.get('zrusene_r16', []))}.</p>
<h4>Pořadí montáže</h4>
<p>Od trupu ven: servo kloubu sedí v rámu rodičovského článku a rám dalšího článku se nasadí na páku serva. Před nasazením rámu musí být servo v nulové
poloze modelu (poloha, ve které stojí robot na stránce v klidu), jinak nebudou souhlasit rozsahy kloubů ani mezery.</p>
{mont}
<p class="muted">Pořadí je sestavené z kinematického stromu modelu (kdo nese které servo). Šrouby pák a pouzder jsou stejné jako u R16 a přístup šroubovákem
k nim růst rámů nechal volný. Podklady: <code>kontrola/pevnost/tisk_ramu.py</code>, <code>zdroj/pevnost/ukoly/tisk-ramu.json</code>.</p>"""

def sekce_celek():
    """Etapa 7: celý robot s novými rámy – oprava MKP a zatížení těžšího robota, dorostlé rámy, hmotnosti, úkoly, doladěný přelez,
    průhyb řetězců a poddajné rámy v simulaci (hmotnosti.json, overeni.json, obalka-etapa7.json, prelez-ladeni.json, retezec.json, poddajne.json)."""
    Hm = nacti('hmotnosti.json'); Ov = nacti('overeni.json') or {}; Ob = nacti('obalka-etapa7.json') or {}; Pl = nacti('prelez-ladeni.json') or {}
    Rt = nacti('retezec.json'); Pdj = nacti('poddajne.json') or {}; Dy = nacti('dynamika-etapa7.json') or {}; R = nacti('ramy.json') or {}; O1 = nacti('obalka.json') or {}
    if not Hm: return ''
    M = K.MEZE; ok_ = '<span class="pv-ok">vyhovuje</span>'; no_ = '<span class="pv-no">nevyhovuje</span>'
    NZ = {0: 'krk', 1: 'hlava', 2: 'otočná kyčel', 3: 'vidlice kyčle', 4: 'stehno', 5: 'bérec', 6: 'kotník', 7: 'chodidlo', 8: 'rameno', 9: 'boční rameno', 10: 'předloktí'}
    # --- oprava MKP a nové zatížení: tabulka rámů ---
    J1 = Ov.get('jen_oprava_jednotek', {}); PD_ = Ov.get('pred_dorustanim', {}); FIN = Ov.get('clanky', {})
    def hod(v, k): return v.get('hodnoty', {}).get(k) if v else None
    def pv(v):
        if not v or not v.get('hodnoty'): return '–'
        h = v['hodnoty']
        return f'{cz(h["provoz_vm"])} / {cz(h["provoz_napric"])}' if h['provoz_vm'] > 0 else f'mezní {cz(h["mezni_vm"])} / {cz(h["mezni_napric"])}'
    rows = ''
    for L in (2, 3, 4, 5, 6, 7, 8, 9, 10, 0, 1):
        a = J1.get(str(L)); b = PD_.get(str(L)) or FIN.get(str(L)); c = FIN.get(str(L))
        if not (a or b or c): continue
        drive = (a or {}).get('drive') or (b or {}).get('drive') or (c or {}).get('drive') or {}; dh = drive.get('hodnoty') or {}
        d0 = f'{cz(dh["provoz_vm"])} / {cz(dh["provoz_napric"])}' if dh.get('provoz_vm') else ('–' if not dh else f'mezní {cz(dh["mezni_vm"])} / {cz(dh["mezni_napric"])}')
        dor = R.get(str(L), {}); dorostl = bool(c and b and c.get('stl') != b.get('stl'))
        kon = c or b
        if kon and kon.get('splneno'): verd = ok_
        elif kon and not [k for k, v in kon.get('kriteria', {}).items() if not v and k not in ('posun', 'natoceni')]: verd = '<span class="pv-run">pevnost vyhovuje, tuhost dílu ne</span>'
        else: verd = no_
        pozn = []
        if dorostl: pozn.append(f'dorostl na {cz(dor.get("objem_cm3", 0), 0)} cm³, tisk {cz(dor.get("hmotnost_g", 0), 0)} g')
        if kon and kon.get('tuhost_hodnoti_se') and kon.get('hodnoty') and kon['hodnoty']['posun_mm'] > 0:
            h = kon['hodnoty']; pozn.append(f'tuhost {cz(h["posun_mm"], 2)} mm' + (f', {cz(h["natoceni_deg"], 2)}°' if h['natoceni_deg'] > 0 else ''))
        rows += (f'<tr><th scope="row">{NZ[L]}</th><td class="num">{d0}</td><td class="num">{pv(a)}</td><td class="num">{pv(b)}</td>'
                 f'<td class="num"><b>{pv(c) if c else pv(b)}</b></td><td>{verd}<br><small>{"; ".join(pozn)}</small></td></tr>')
    # síť ověření: přímo z STL, z STL s přesně zjemněným povrchem, nebo nouzově přes voxely (overeni.py)
    NZ2 = {0: 'krku', 1: 'hlavy', 2: 'otočné kyčle', 3: 'vidlice kyčle', 4: 'stehna', 5: 'bérce', 6: 'kotníku', 7: 'chodidla', 8: 'ramene', 9: 'bočního ramene', 10: 'předloktí'}
    def vyjm(ls): ls = [NZ2[int(L)] for L in sorted(ls, key=int)]; return ', '.join(ls[:-1]) + ' a ' + ls[-1] if len(ls) > 1 else ls[0]
    vx = [L for L, v in FIN.items() if v.get('sit') and not str(v['sit']).startswith('STL')]; mf = [L for L, v in FIN.items() if str(v.get('sit', '')).startswith('STL (')]
    sit_veta = ('Jemná síť z tiskových STL vyčištěných přes manifold3d (téměř shodné vrcholy po sjednocení s R16; tvar se změní nejvýš o 0,05 mm, objem ne)'
                + (f'; {" a ".join(NZ[int(L_)] for L_ in sorted(vx, key=int))} se z STL síťovat {"nedá" if len(vx) == 1 else "nedají"} – samoprůniky má už těleso R16 – proto přes voxely 0,5 mm s vyhlazeným povrchem (u kotníku dala voxelová síť '
                   '11,0 MPa a STL 9,0 MPa, u jiných rámů naopak STL víc – voxely nejsou soustavně na bezpečné ani nebezpečné straně)' if vx else '') + '.')
    tab_oprava = (f'<div class="pv-scroll"><table><thead><tr><th>Rám</th><th>Dříve (etapy 3–6)</th><th>Jen oprava výpočtu</th><th>+ zatížení robota 3,67 kg</th>'
                  f'<th>Nyní</th><th>Výsledek</th></tr></thead><tbody>{rows}</tbody></table></div>'
                  f'<p class="muted">Ve sloupcích provozní stav: von Mises / tah napříč vrstvami v MPa (mez {cz(M["provoz_vm"])} / {cz(M["provoz_z"], 0)} MPa); u hlavy jen pád na temeno '
                  f'(mezní stav). „Nyní“: všechny rámy na konečnou obálku. {sit_veta} U nohou (rozhodnutí majitele 9. 12.) a paží (10. 12.) rozhoduje o tuhosti řetězec, '
                  f'u krku platí tuhost dílu {cz(M["posun_mm"], 1)} mm a {cz(M["natoceni_deg"], 1)}°.</p>') if rows else ''
    # --- obálka zatížení ---
    obr = ''
    if Ob.get('obalka') and O1:
        def hor(D_, j):
            vs = [D_[j + s] for s in (' · L', ' · P') if j + s in D_]
            return {k: max(v[k] for v in vs) for k in ('F', 'Mb')} if vs else None
        U7 = {'chuze': 'chůze', 'otoceni': 'otočení', 'sed': 'sed', 'zved_0': 'zvedání', 'zved_1500': 'zvedání s 1,5 kg', 'prelez': 'přelez'}
        for j in ('Kyčel · boční náklon', 'Kyčel · předozadní pohyb', 'Koleno', 'Kotník · předozadní pohyb', 'Kotník · boční náklon', 'Rameno · předozadní pohyb', 'Rameno · boční zdvih', 'Loket'):
            a, b = hor(O1, j), hor(Ob['obalka'], j)
            if not a or not b: continue
            kde = Ob['obalka'].get(j + ' · L', {}).get('Fk', '')
            obr += (f'<tr><th scope="row">{H.escape(j)}</th><td class="num">{cz(a["F"])} / {cz(a["Mb"], 2)}</td><td class="num"><b>{cz(b["F"])} / {cz(b["Mb"], 2)}</b></td>'
                    f'<td class="num">{"+" if b["F"] >= a["F"] else ""}{round(100 * (b["F"] / a["F"] - 1))} %</td><td>{H.escape(U7.get(kde, kde))}</td></tr>')
    tab_obalka = (f'<div class="pv-scroll"><table><thead><tr><th>Kloub</th><th>Etapa 1 (R16): síla N / ohyb N·m</th><th>Etapa 7 (nové rámy)</th><th>Síla</th><th>Nejvíc při</th></tr></thead>'
                  f'<tbody>{obr}</tbody></table></div>') if obr else ''
    # --- úkoly ---
    U_ = {k: v for k, v in Ob.get('ukoly', {}).items() if not k.startswith('zved_rukama_')}; uk = ''   # zvednutí rukama má vlastní tabulku
    NU = {'chuze': 'chůze', 'otoceni': 'otočení', 'sed': 'sed', 'zved_0': 'zvedání – původní pohyb pro nástavce', 'zved_1500': 'totéž s břemenem 1,5 kg', 'prelez': 'přelez (doladěný)'}
    def bunka(r):
        if not r: return '–'
        n, v = max(r['klouby'].items(), key=lambda kv: kv[1]['tau95'] / kv[1]['jmen'])
        st = '<span class="pv-ok">doběhne</span>' if r['uspech'] else ('<span class="pv-no">pád v ' + cz(r['pad_s'], 1) + ' s</span>' if r.get('pad_s') else '<span class="pv-run">ujede ' + cz(r['odchylka_konec_mm'], 0) + ' mm</span>')
        return f'{st}<br><small>{H.escape(n)} {round(100 * v["tau95"] / v["jmen"])} %' + (f', na mezi {cz(100 * r["na_mezi"], 1)} % času' if not r.get('pad_s') else '') + '</small>'
    for u, r in U_.items():
        r16 = (Dy.get({'zved_0': 'zvedani', 'zved_1500': None}.get(u, u)) or {}).get('r16') if u != 'zved_1500' else None
        uk += f'<tr><th scope="row">{H.escape(NU.get(u, u))}{(" · " + cz(r.get("tempo_s", 0), 0) + " s") if u == "prelez" else ""}</th><td>{bunka(r16)}</td><td>{bunka(r)}</td></tr>'
    tab_ukoly = (f'<div class="pv-scroll"><table><thead><tr><th>Úkol</th><th>R16</th><th>S novými rámy</th></tr></thead><tbody>{uk}</tbody></table></div>'
                 '<p class="muted">Ve sloupcích: zda simulace doběhne (chůze bez IMU ujede i u R16 – nespadne), nejvytíženější servo (95. percentil momentu proti jmenovitému) a podíl '
                 'času, kdy je některé servo na mezi síly.</p>') if uk else ''
    # --- doladěný přelez ---
    prelez = ''
    if Pl.get('simulace'):
        S = Pl['simulace']; VAR = ['nominál', 'schod 205 mm', 'schod 215 mm', 'tření 0,35', 'hmotnost +10 %', 'serva 85 %', 'o 5 mm blíž']
        tempa = sorted(S, key=lambda k: float(k.split()[0]))
        hl = ''.join(f'<th>{H.escape(v)}</th>' for v in VAR)
        def b2(r):
            if not r: return '–'
            if r['dokoncil']: return f'<span class="pv-ok">✓</span> <small>{cz(100 * r["na_mezi"], 1)} %</small>'
            if r.get('pad_s'): return f'<span class="pv-no">pád {cz(r["pad_s"], 0)} s</span>'
            return f'<span class="pv-run">povel {cz(r["rychlost_povelu_pomer"], 2)}</span>' if r['rychlost_povelu_pomer'] > 1 else '<span class="pv-run">nedokončí</span>'
        tr = ''.join(f'<tr><th scope="row">{H.escape(t)}{" (zvoleno)" if abs(float(t.split()[0]) - Pl.get("vybrane_tempo_s", 0)) < 0.01 else ""}</th>' + ''.join(f'<td>{b2(S[t].get(v))}</td>' for v in VAR) + '</tr>' for t in tempa)
        def tempo_txt(t):
            rr = S.get(t) or {}; nedok = [v for v in VAR if rr.get(v) and not rr[v]['dokoncil']]
            return nedok, max((rr[v]['na_mezi'] for v in VAR if rr.get(v)), default=0)
        tv = f'{Pl.get("vybrane_tempo_s", 0):g} s'
        nd, nm = tempo_txt(tv)
        tempo_veta = ((f'všech sedm variant dokončí, serva nejvýš {cz(100 * nm, 1)} % času na mezi.' if not nd else f'nedokončí {", ".join(nd)}.')
                      + ''.join(f' V tempu {t}: nedokončí {", ".join(n_)}.' for t in tempa if float(t.split()[0]) < Pl.get('vybrane_tempo_s', 0) for n_, _ in [tempo_txt(t)] if n_))
        st7 = Pl.get('statika', {}).get('210', []); nz_okna = {80: 'stoj na pravé noze, dlaně na schodu', 205: 'levé koleno na schod, přendání dlaní', 288: 'zvednutí pravé nohy, opora koleno + dlaně',
                                                                460: 'pravé koleno na schod, přendání dlaní', 705: 'vstávání na schodu', 798: 'přenesení váhy na nohy', 990: 'postavení'}
        so = ''.join(f'<tr><th scope="row">{H.escape(nz_okna.get(w["od"], str(w["od"])))}<br><small>snímky {w["od"]}–{w["do"]}</small></th><td class="num">{round(100 * w["J0"])} % → <b>{round(100 * w["J"])} %</b></td>'
                     f'<td class="num">{cz(w["rezerva0_mm"], 1)} → <b>{cz(w["rezerva_mm"], 1)} mm</b></td></tr>' for w in st7 if w['od'] > 0)
        prelez = f"""<h4>Doladěný přelez (rozhodnutí majitele 10. 12.: pomalejší přelez, serva zůstanou)</h4>
<p>Přelez přizpůsobený jen novým hmotnostem padal ve fázi, kdy robot klečí levým kolenem na schodu, opírá se o obě dlaně a zvedá pravou nohu. Diagnostika v MuJoCo
ukázala proč: hned po zvednutí nohy se pravé rameno dostane na mez síly (statika bez tření 97 % meze) a těžiště je jen 7 mm od hrany plochy opor, takže se odlehčí levá
dlaň. Pouhé zpomalení nepomohlo – pomalejší přelez naopak padal dřív, protože robot stál v nestabilní poloze déle. Pohyb jsem proto doladil: v uzlech po 10 snímcích
(a hned za odlehčením opor) se posouvá jen pánev, opory zůstávají na místě (retarget jádra simulátoru). Posun hledá optimalizace společně pro schod 205, 210 a 215 mm
tak, aby klesl nejvyšší poměr statického momentu serva k mezi a těžiště mělo v ploše opor rezervu aspoň 12 mm; opory se smějí posunout nejvýš o 1 mm. Pánev se
nejvíc posouvá o {cz(Pl.get('posun_max_mm', 0), 0)} mm – po zvednutí pravé nohy se zvedne asi o 30 mm, ruka je pak natažená a rameno nenese páku.</p>
<div class="pv-scroll"><table><thead><tr><th>Fáze (schod 210 mm)</th><th>Nejvyšší servo ve statice (bez tření)</th><th>Rezerva těžiště v ploše opor</th></tr></thead><tbody>{so}</tbody></table></div>
<p>Simulace MuJoCo s hmotnostmi nových rámů, stejnými kritérii dokončení jako výběr tempa R16 (odchylka trupu pod 25 mm a 8°, obě chodidla na schodu, povel pod otáčkami
naprázdno) a sedmi variantami zatížení:</p>
<div class="pv-scroll"><table><thead><tr><th>Doba přelezu</th>{hl}</tr></thead><tbody>{tr}</tbody></table></div>
<p class="muted">✓ = dokončí, číslo = podíl času, kdy je některé servo na mezi síly; „povel“ = povel rychlejší než otáčky serva naprázdno. Zvolené tempo
{cz(Pl.get('vybrane_tempo_s', 0), 0)} s (R16 33 s): {tempo_veta} Simulace jsou s hmotností {cz(Ob.get('pomer_hmotnosti', 0) * Hm['hmotnost_r16_kg'], 2)} kg
(posun pánve se ladil na 3,67 kg). Od R17 je doladěný pohyb – upravený pro mezery nových rámů (etapa 8) – výchozím přelezem simulátoru.</p>"""
    # --- řetězce ---
    ret = ''
    if Rt and Rt.get('souhrn'):
        jm = {'noha L': 'Levá noha – chodidlo', 'noha P': 'Pravá noha – chodidlo', 'ruka L': 'Levá paže – dlaň', 'ruka P': 'Pravá paže – dlaň'}
        rr = ''
        for r, v in Rt['souhrn'].items():
            pr = Rt['ukoly'][v['ukol']][r]['prispevky_mm']; hl_ = sorted(pr.items(), key=lambda kv: -kv[1])[:2]
            hl_t = ', '.join(f'{NZ[int(L_) - 10 if int(L_) >= 12 else int(L_)]} {cz(x, 1)} mm' for L_, x in hl_)
            mez = v.get('mez_mm', Rt['mez_mm']); okr = v['provoz_mm'] <= mez
            rr += (f'<tr><th scope="row">{jm[r]}</th><td class="num">{cz(v["sim_mm"], 1)} mm<br><small>{H.escape(NAZVY_UKOLU.get(v["ukol"], v["ukol"]))}</small></td>'
                   f'<td class="num"><b>{cz(v["provoz_mm"], 1)} mm</b></td><td class="num">{cz(mez, 0)} mm</td>'
                   f'<td>{ok_ if okr else no_}<br><small>nejvíc: {hl_t}</small></td></tr>')
        TO = Rt.get('trup_horni_odhad_mm') or {}; sv = Rt['souhrn']
        if any('s_trupem_provoz_mm' in v for v in sv.values()):   # poddajnost skříně trupu z MKP (retezec.poddajnost_trupu)
            cast = []
            for r, v in sv.items():
                if 's_trupem_provoz_mm' not in v: continue
                mez = v.get('mez_mm', Rt['mez_mm']); okr = v['s_trupem_provoz_mm'] <= mez
                cast.append(f'{jm[r].split(" – ")[0].lower()} <b>{cz(v["s_trupem_provoz_mm"], 1)} mm</b> ({"vyhovuje" if okr else "nevyhovuje"} mezi {cz(mez, 0)} mm; trup sám nejvýš {cz(K.FAKTOR_PROVOZ * v.get("trup_max_sim_mm", 0), 1)} mm)')
            trup_ret = ('<p><b>S poddajností skříně trupu</b> (MKP s opravenými jednotkovými stavy; u nohy jen ve švihu – kyčel méně zatížené nohy vůči vetknuté stojné kyčli, '
                        'u paže úchyt ramene vůči oběma kyčlím; v provozu 1,5×): ' + ', '.join(cast) + '.</p>')
        else:
            trup_ret = (f'<p class="muted"><b>Trup zatím jen horním odhadem</b> (skříň ve stoji na jedné noze z etapy 4, posun a natočení úchytu × vzdálenost ke konci končetiny, MKP před opravou): '
                        + ', '.join(f'{jm[r].split(" – ")[0].lower()} +{cz(x, 1)} mm (celkem až {cz(sv[r]["s_trupem_horni_mm"], 1)} mm)' for r, x in TO.items() if r in sv)
                        + '. S ním by pravá noha mez 10 mm překročila – přesný podíl trupu v řetězci s opravenou MKP spočítá další část etapy 7.</p>') if TO else ''
        ret = f"""<h4>Průhyb řetězců – dlaň a chodidlo</h4>
<p>Poddajnost každého rámu z MKP na jemné síti (s opravenými jednotkovými stavy) jsem v každém okamžiku úkolu vynásobil silami v kloubech z MuJoCo a sečetl s rameny až k
chodidlu nebo dlani. Úchyt končetiny na trupu je pevný bod. Mez: dlaň {cz(M['retezec_mm'], 0)} mm, chodidlo {cz(M['retezec_nohy_mm'], 0)} mm v provozu ({cz(Rt['faktor_provoz'], 1)}× simulace) –
u nohou podle rozhodnutí majitele z 10. 12. (mez zvednout, průhyb předkorigovat v pohybu).</p>
<div class="pv-scroll"><table><thead><tr><th>Řetězec</th><th>Největší průhyb v úkolech (simulace)</th><th>Provoz ({cz(Rt['faktor_provoz'], 1)}×)</th><th>Mez</th><th>Výsledek</th></tr></thead><tbody>{rr}</tbody></table></div>{trup_ret}"""
    # --- poddajné rámy v simulaci ---
    podd = ''
    if Pdj.get('ukoly'):
        pr_ = ''
        for u, r in Pdj['ukoly'].items():
            V_ = r['vysledky']; op = r.get('odchylka_od_planu') or {}
            def st_(x): return '<span class="pv-ok">doběhne</span>' if x['uspech'] else ('<span class="pv-no">pád</span>' if x.get('pad_s') else f'<span class="pv-run">ujede {cz(x["odchylka_konec_mm"], 0)} mm</span>')
            def bb(k):
                x = V_[k]; o = op.get(k)
                return (f'{st_(x)}<br><small>trup nejvýš {cz(x["odchylka_max_mm"], 0)} mm od plánu' + (f'; chodidla vůči trupu od plánu p95 {cz(o["p95_mm"], 1)} mm, nejvýš {cz(o["max_mm"], 1)} mm' if o else '') + '</small>')
            pr_ += (f'<tr><th scope="row">{H.escape(NAZVY_UKOLU.get(u, u))}</th><td>{bb("tuhý")}</td><td>{bb("poddajný")}</td>'
                    f'<td>{bb("poddajný s korekcí")}<br><small>korekce nejvýš {cz(r["korekce_max_deg"], 1)}°</small></td></tr>')
        def p95(u, k): return ((Pdj['ukoly'].get(u) or {}).get('odchylka_od_planu') or {}).get(k, {}).get('p95_mm')
        def vy(u, k): return ((Pdj['ukoly'].get(u) or {}).get('vysledky') or {}).get(k) or {}
        pady = [k for u in Pdj['ukoly'] for k in ('tuhý', 'poddajný', 'poddajný s korekcí') if vy(u, k).get('pad_s')]
        t_ = [p95(u, 'tuhý') for u in ('chuze', 'otoceni') if p95(u, 'tuhý')]
        zaver_podd = ('robot s poddajnými rámy ' + ('nepadá. ' if not pady else 'v některých variantách padá. ')
                      + (f'Chodidla se od plánu odchylují i u tuhých rámů – to je poddajnost polohově řízených serv (95. percentil {cz(min(t_), 1)}–{cz(max(t_), 1)} mm); ' if t_ else '')
                      + ''.join(f'v {nz} přidají poddajné rámy {cz(p95(u, "poddajný") - p95(u, "tuhý"), 1)} mm a s předkorekcí zbude {cz(p95(u, "poddajný s korekcí") - p95(u, "tuhý"), 1)} mm; '
                                for u, nz in (('chuze', 'chůzi'), ('otoceni', 'otočení')) if p95(u, 'tuhý') and p95(u, 'poddajný') and p95(u, 'poddajný s korekcí'))
                      + (f'trup v chůzi ujede tuhý {cz(vy("chuze", "tuhý").get("odchylka_konec_mm", 0), 0)} mm, poddajný {cz(vy("chuze", "poddajný").get("odchylka_konec_mm", 0), 0)} mm '
                         f'a s předkorekcí {cz(vy("chuze", "poddajný s korekcí").get("odchylka_konec_mm", 0), 0)} mm (chůze bez IMU ujede i u R16). ' if vy('chuze', 'tuhý') else '')
                      + 'V chůzi zůstává část odchylky z rázů při došlapu, které předkorekce z principu nepokryje. Mez řetězce 10 mm u nohou je tedy v řádu chyb, které dělají sama serva.')
        podd = f"""<h4>Poddajné rámy v simulaci a předkorekce průhybu (rozhodnutí majitele 10. 12.)</h4>
<p>Pro ověření jsem do MuJoCo vložil mezi úchyt serva a úchyt dalšího článku pružné klouby s tuhostmi z poddajnosti MKP – v hlavních poddajných směrech rámů otočné
kyčle, vidlice, stehna a bérce, které dávají přes 90 % průhybu chodidla (kotník, chodidlo a velmi tuhé směry, dohromady do 0,4 mm, zůstaly tuhé, jinak by model
numericky kmital). Předkorekce: z tuhé simulace úkolu se spočítá, o kolik průhyb rámů posune a natočí chodidlo vůči pánvi (vyhlazeno na 0,1 s – rázy při došlapu
dopředu odhadnout nejdou), a úhly kloubů nohy se v povelu upraví tak, aby prohnutá noha postavila chodidlo tam, kam ho plán dává (−J⁺ · průhyb).</p>
<div class="pv-scroll"><table><thead><tr><th>Úkol</th><th>Tuhé rámy</th><th>Poddajné rámy</th><th>Poddajné rámy s předkorekcí</th></tr></thead><tbody>{pr_}</tbody></table></div>
<p>Co z toho plyne: {zaver_podd}</p>
<p class="muted">Pružné klouby zanedbávají vazbu posunu s natočením (podíl vypisuje <code>poddajne.py</code>), útlum je 20 % kritického kvůli numerice – skutečný PETG
tlumí méně; krok simulace 0,5 ms. Předkorekce počítá s úplnou poddajností všech rámů nohy, model v simulaci jen s hlavní částí (rozdíl do 0,4 mm).</p>"""
    narust = Hm['narust_kg'] / Hm['hmotnost_r16_kg']
    k0 = FIN.get('0') or PD_.get('0'); k4 = FIN.get('4') or PD_.get('4')
    vyhov = [n for L_, n in ((4, 'Stehno'), (1, 'hlava'), (10, 'předloktí')) if (FIN.get(str(L_)) or PD_.get(str(L_)) or {}).get('splneno')]
    krk_veta = (' a '.join([', '.join(vyhov[:-1]), vyhov[-1]] if len(vyhov) > 1 else vyhov) + (' vyhověly' if len(vyhov) > 1 else ' vyhovělo') + ' beze změny. ') if vyhov else ''
    tesne = sorted(((FIN[str(L_)]['hodnoty']['provoz_napric'], NZ[L_]) for L_ in (2, 3, 4, 5, 6, 7) if FIN.get(str(L_), {}).get('hodnoty')), reverse=True)
    tesne = [(v, n) for v, n in tesne if v > 0.85 * M['provoz_z']]
    TSj = nacti('trup-skrin.json') or {}; trB = (((TSj.get('overeni') or {}).get('hodnoty') or {}).get('stavy') or {}).get('B') or {}
    trup_novy = any('D' in t for t in (trB.get('tuhost') or {}).values())
    if trup_novy:
        st_t = TSj['overeni']['hodnoty']['stavy']; rez_t = min(min(M['provoz_vm'] / max(v['provoz_vm'], 1e-9), M['provoz_z'] / max(v['provoz_napric'], 1e-9),
                                                                 M['mezni_vm'] / max(v['mezni_vm'], 1e-9), M['mezni_z'] / max(v['mezni_napric'], 1e-9)) for v in st_t.values())
        trup_uvod = (f'Trup je přepočítaný s opravenou MKP a zatížením těžšího robota: pevnost má proti mezím rezervu nejméně {cz(rez_t, 1)}×, tuhost úchytů ramen '
                     'a kyčle posuzují řetězce (oddíl Trup).')
    else:
        trup_uvod = 'Trup se po opravě přepočítá v další části (rezerva pevnosti trupu je pětinásobná, změna jednotkových stavů ji nepřekročí, přesná čísla ale zatím nemám).'
    zpresneni = ('<h4>Zpřesnění výpočtu v části 3 (10. 12.)</h4><p class="pv-warn">Při ověřování dorostlého bočního ramene vyšlo tuhé natočení úchytu 42–87°, '
                 'přitom napětí bylo v pořádku. Příčiny byly dvě a obě jsem opravil pro všechny rámy: <b>(1)</b> sjednocení s rámem R16 nechává ve STL desítky tisíc '
                 'téměř shodných vrcholů (blíž než 0,01 mm), které se v síti MKP chovají jako trhliny a volné shluky – STL se proto před síťováním vždy vyčistí přes '
                 'manifold3d (tvar se změní nejvýš o 0,005 mm, objem ne); <b>(2)</b> tuhý pohyb úchytu se počítal se stejnou vahou každého uzlu, takže ho určovaly husté shluky '
                 'malých prvků u ostrých hran – nově je vážený objemem materiálu. Na téže síti dala oprava (2) natočení 1,0° místo 4,0°. Všechny rámy jsem ověřil znovu; '
                 'síť navíc musí projít kontrolou kvality (pymeshfix umí díru zalepit vějířem prvků). Stehno se z STL síťovat nedá – samoprůniky má už těleso R16 – '
                 'proto je jako dřív ověřené na síti z voxelů (u kotníku dala voxelová síť 11,0 MPa a vyčištěné STL 9,0 MPa, voxely tedy nejsou soustavně na nebezpečné straně).</p>')
    napric_veta = ('nejtěsněji ' + ', '.join(f'{n} {cz(v, 1)} MPa' for v, n in tesne) + f' tahem napříč vrstvami proti mezi {cz(M["provoz_z"], 0)} MPa.') if tesne else ''
    return f"""<h3>Celý robot (etapa 7) · oprava výpočtu, zatížení, úkoly a tuhost řetězců</h3>
<p>Robot s novými rámy váží <b>{cz(Hm['hmotnost_nova_kg'], 2)} kg</b> místo {cz(Hm['hmotnost_r16_kg'], 2)} kg (+{cz(1000 * Hm['narust_kg'], 0)} g, +{cz(100 * narust, 1)} %{
        '; strop hmotnosti nahradila 10. 12. podmínka, že všechny úkoly projdou simulací se stávajícími servy' if not M.get('hmotnost_strop', True) else (', rozpočet 20 % je překročen' if narust > M['narust_hmotnosti'] else '')}). Nové rámy jsou od R17 v simulátoru.</p>
<h4>Oprava výpočtu MKP a zatížení těžšího robota (10. 12.)</h4>
<p class="pv-warn"><b>Při kontrole poddajnosti rámů jsem našel chybu ve výpočtu MKP, který používaly etapy 0–6.</b> Jednotková síla se do úchytu dalšího serva kladla do těžiště
jeho šroubů, ne do osy kloubu, a jednotkový moment nesl navíc vedlejší sílu. Šrouby pouzdra leží 12–31 mm od osy kloubu, takže síla v ose dělala ve skutečnosti
i ohyb, který výpočet vynechal (a naopak přidával jiný). U stehna vycházelo natočení od momentu dokonce opačně, než působil – to mě na chybu upozornilo. Opravil jsem
to a všechny rámy přepočítal. Zároveň jsem jim dal zatížení těžšího robota: obálku sil v kloubech z úkolů s hmotnostmi nových rámů, doladěným přelezem a břemenem
1,5 kg (dřív zatížení robota R16, 3,03 kg).</p>
{tab_oprava}
<p>Bérec, kotník, chodidlo, vidlice a otočná kyčel po opravě a se zatížením robota 3,67 kg pevnost nesplnily, proto dorostly (stejným postupem jako v etapě 5,
jen do pevnosti; volný prostor podle pravidel mezer, vlastní serva a šrouby plně) a ověřil jsem je MKP přímo na tiskových STL. Vidlici a chodidlo jsem potom přesně
ořízl, aby zůstaly 2 mm od sousedních rámů a 10 mm od ostatních článků ve všech pohybech. {krk_veta}V části 3 dorostly rameno a boční rameno (rozhodnutí majitele
10. 12.: paže do pevnosti a do řetězce dlaně 3 mm, tuhost dílu se jen vykazuje) a krk (do tuhosti dílu). Kontrola mezer s nimi: vlastní díly i sousední klouby bez
porušení, nesousední články ve všech pohybech nejméně 11,5 mm.</p>
{zpresneni}
<p><b>Konečná hmotnost {cz(Hm['hmotnost_nova_kg'], 2)} kg.</b> Obálka sil (tabulka níže) je z úkolů s touto hmotností, sloučená s předchozím během (3,76 kg): špičky
dopadů v chůzi se mezi běhy liší až o pětinu, proto se bere větší hodnota. Všechny rámy jsou ve sloupci „Nyní“ ověřené na tuto obálku a pevnost splní; {napric_veta}</p>
{tab_obalka}
<h4>Úkoly s novými rámy</h4>
{tab_ukoly}
{sekce_zved(Hm, Ob)}
{prelez}
{ret}
{podd}
<p class="muted"><b>Odhad a omezení:</b> průhyb z lineární MKP plného materiálu (tisk s výplní je poddajnější), bez vůlí serv a ložisek; chůze a otočení jsou exportované
pohyby stránky bez IMU; přelez je doladěný ve statice a ověřený v MuJoCo, ne na skutečném robotu. {trup_uvod} Podklady: <code>kontrola/pevnost/overeni.py</code>, <code>obalka.py</code>,
<code>prelez_ladeni.js</code>, <code>prelez_tezsi.py</code>, <code>retezec.py</code>, <code>poddajne.py</code>, data v <code>zdroj/pevnost/ukoly</code>.</p>
{sekce_tisk()}"""

def sekce_vydani():
    """Etapa 8: vydání R17 – co je v simulátoru, oprava doladěného přelezu (podmínka mezer), oficiální kontrola a tempo."""
    R17 = ROOT / 'zdroj' / 'revize' / 'R17'
    def js(p): return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None
    R = js(R17 / 'kontrola-vysledek.json'); T = js(R17 / 'tempo-schodu.json'); PR = nacti('prelez-r17-pohyb.json'); O7 = js(R17 / 'mezery-etapa7.json')
    if not R: return ''
    M17 = json.loads((R17 / 'data' / 'model.json').read_text()); m17 = sum(l[0] for l in M17['LINKS'])
    kon = ''.join(f'<tr><th scope="row">{H.escape(k["nazev"])}</th><td class="{"pv-ok" if k["ok"] else "pv-no"}">{H.escape(k["hodnota"])}</td></tr>' for k in R['kontroly'])
    dyn = ', '.join(f'{H.escape(k)} {"doběhne" if v.get("uspech") else "pád"}' for k, v in R['dynamika'].items())
    st7 = ''
    if O7:
        st7 = (f'<p class="pv-warn"><b>Doladěný přelez z etapy 7 s novými rámy kontrolou neprošel.</b> Přesný výpočet ze sítí (FCL): {H.escape(O7["shrnuti"])} '
               'S přelezem R16 nové rámy mezery splňují – problém byl v posunu pánve, kterým etapa 7 ulevila servům těžšího robota: volná noha se posunula s pánví '
               'proti schodu a opřené končetiny se přizpůsobily jinými úhly. MuJoCo to nemohl odhalit, do schodu v něm narážejí jen chodidla, návleky holení a dlaně.</p>')
    lad = ''
    if PR:
        zs = PR['volne']['zasahy']; dq = max((max(abs(v) for v in z['zmena']) for z in zs), default=0)
        okna = '; '.join(' a '.join(f'{cz(o[0] / 6, 1)}–{cz(o[1] / 6, 1)} s' for o in pr['okna']) for pr in PR['pruchody'])
        jo = [w for pr in PR['pruchody'] for w in pr['J_okna']]
        lad = (f'<p><b>Oprava</b> (<code>kontrola/pevnost/prelez_r17.py</code>): nejdřív volné končetiny stejným postupem jako automatická kontrola ({len(zs)} úseků, klouby nejvýš '
               f'o {cz(dq, 1)}°), pak posun pánve jen v oknech, kde mezera zůstala pod cílem ({okna}). Mezery se při ladění odhadují ze vzdálenostních polí dílů R17 '
               f'(mřížka 1 mm, 1 000 bodů povrchu na skupinu, <code>mezery_pole.py</code>, <code>mezery_pole.js</code>; proti přesnému FCL −0,6 až +0,7 mm u dílů a 0 až +1,1 mm od schodu, '
               f'proto cíle {cz(min(p_["cil_dily"] for p_ in PR["pruchody"]), 1)}–{cz(max(p_["cil_dily"] for p_ in PR["pruchody"]), 1)} mm a {cz(PR["pruchody"][0]["cil_okoli"], 1)} mm). '
               f'Statika (téměř bez tření, μ 0,02) má strop {cz(100 * PR["pruchody"][0]["j_strop"], 0)} % meze serva (nebo hodnota etapy 7, je-li vyšší): v oknech nejvýš '
               + ', '.join(f'{cz(100 * w[3], 0)} %' for w in jo) + ' (předtím ' + ', '.join(f'{cz(100 * w[2], 0)} %' for w in jo) + '). '
               'První pokus bez stropu – ladění pánve přes všechna okna s mezerami – zvedl statiku v 48–70 s na 90 % a robot v MuJoCo při zvedání zadní nohy padal.</p>')
    tempo = ''
    if T:
        v = T['vybrany']; zk = next(z['varianty'] for z in T['zkousky'] if z['delka_s'] == v['delka_s'] and z['profil'] == 'běžný')
        tempo = (f'<p><b>Tempo:</b> kontaktní simulace MuJoCo vybrala nejkratší prověřenou délku, při které dokončí všech 7 zkoušek (nominál, schod 205 a 215 mm, tření 0,35, '
                 f'hmotnost +10 %, serva 85 %, o 5 mm blíž): <b>{cz(v["delka_s"], 0)} s</b>. {H.escape(v.get("popis_ui", ""))}</p>')
    prosla = R.get('proslo')
    return f"""<h4>Etapa 8 – vydání R17</h4>
<p>R17 dává výsledky etap 0–7 do simulátoru: nové rámy článků a uzavřená skříň trupu v pracovní sestavě (přesné tiskové sítě), hmotnosti z tisku rámů
({cz(m17, 2)} kg), přelez doladěný pro těžšího robota a zvednutí předmětu rukama bez nástavců. Serva, osy a posun serv ramen zůstávají z R16.
Revize má vlastní oddíl R17 u přehrávače (graf, rámy a hmotnosti, kontroly, tempo).</p>
{st7}{lad}
<p><b>Oficiální kontrola R17</b> (kontrola/prepocet.py, stejná jako u úprav kloubů, sítě nových rámů): {"<span class='pv-ok'>prošlo</span>" if prosla else "<span class='pv-no'>neprošlo</span>"}.</p>
<div class="pv-scroll"><table><thead><tr><th>Kontrola</th><th>R17</th></tr></thead><tbody>{kon}</tbody></table></div>
<p class="muted">Dynamika v původní časové ose 190 s: {dyn}.</p>
{tempo}
<p class="muted"><b>Ověřené výpočtem:</b> mezery přesně ze sítí (FCL) v polohách pohybu, statika, dynamika MuJoCo se zjednodušenými kontakty a tuhými rámy.
<b>Odhad:</b> průhyb rámů v pohybu (etapa 7: chodidlo do 10 mm, dlaň do 3 mm v provozu), mezery mezi polohami a nejistota geometrie asi ±2 mm. Fyzicky neověřeno.</p>"""

def sekce_zkousky():
    """Etapa 8: zkoušky skutečného tisku – vzorky, vůle kapes serv, zatěžovací zkouška rámů a robota (zkousky.json, kontrola/pevnost/zkousky.py)."""
    Z = nacti('zkousky.json')
    if not Z: return ''
    def odk(f, t): return f'<a href="index.php?data=tisk-pevnost&amp;file={H.escape(f)}" download>{t}</a>'
    vz = ''.join(f'<tr><th scope="row">{H.escape(v["nazev"])}</th><td>{odk(v["projekt"], "3MF")} · {odk(v["stl"], "STL")}</td>'
                 f'<td class="num">{cz(v["pevnost_predpoklad_mpa"], 0)} MPa</td><td class="num">{cz(v["lom_predpoklad_kg"], 1)} kg</td></tr>' for v in Z['vzorky'])
    ka = ''.join(f'<tr><th scope="row">{H.escape(v["nazev"])}</th><td>{odk(v["projekt"], "3MF")} · {odk(v["stl"], "STL")}</td>'
                 f'<td class="num">{" × ".join(cz(x, 0) for x in v["rozmery_mm"])} mm</td><td>{"podpěry" if v["podpery"] else "bez podpěr"}</td></tr>' for v in Z['kapsy'])
    NZ = {0: 'krk', 1: 'hlava', 2: 'otočná kyčel', 3: 'vidlice kyčle', 4: 'stehno', 5: 'bérec', 6: 'kotník', 7: 'chodidlo', 8: 'předozadní rameno', 9: 'boční rameno', 10: 'předloktí'}
    ra = ''
    for r in Z['ramy']:
        mez = 'pád' in r['skupina'] or 'podlaze' in r['skupina']
        o = {x['osa']: x for x in r['osy']}
        ra += (f'<tr><th scope="row">{H.escape(NZ.get(r["clanek"], str(r["clanek"])))}</th><td>{H.escape(r["skupina"])}</td>'
               f'<td class="num">{cz(r["zkusebni_kg"], 1)} kg{" *" if mez else ""}</td>'
               + ''.join(f'<td class="num">{cz(o[a]["posun_mm"], 2)} mm / {cz(o[a]["natoceni_deg"], 2)}°</td>' for a in 'xyz') + '</tr>')
    kr = ''.join(f'<li>{H.escape(t)}</li>' for t in Z['kriteria_prijeti']); zr = ''.join(f'<li>{H.escape(t)}</li>' for t in Z['zkousky_robota'])
    v0 = Z['vzorky'][0]
    return f"""<h4>Zkoušky skutečného tisku (etapa 8)</h4>
<p>Pevnost i tuhost rámů jsou spočítané s konzervativní pevností PETG (40 MPa ve vrstvách, 15 MPa napříč) a s plným materiálem. Než se podle R17 postaví celý robot,
ověří tyto zkoušky skutečný tisk na Kobře S1 Max – stejný profil jako rámy (5 obvodů, 40 % gyroid, PETG).</p>
<p><b>1. Ohybové vzorky.</b> Tyčinka {cz(v0["b_mm"], 0)} × {cz(v0["h_mm"], 0)} × 90 mm: {cz(v0["upnuti_mm"], 0)} mm upnout svěrkou k desce stolu (zářez zespodu značí hranu upnutí, zářezy dolů),
na provázku v drážce {cz(v0["a_mm"], 0)} mm od hrany zavěsit kbelík a po 0,5 kg přidávat vodu nebo závaží až do lomu. Napětí v hraně upnutí σ = F·a / W
(W = {cz(v0["W_mm3"], 0)} mm³). Vzorek XY se tiskne naplocho (napětí podél vrstev), Z nastojato (napětí napříč vrstvami – soudržnost vrstev, nejslabší místo tisku).</p>
<div class="pv-scroll"><table><thead><tr><th>Vzorek</th><th>Soubory</th><th>Předpoklad pevnosti</th><th>Očekávaný lom</th></tr></thead><tbody>{vz}</tbody></table></div>
<p><b>2. Vůle kapes serv.</b> Výřez rámu R17 kolem pouzdra serva (stejný směr vrstev jako rám) – servo musí vklouznout rukou bez násilí a bez viklání, šrouby pouzdra
dotáhnout bez praskání stěny. Model počítá s vůlí 0,5 mm.</p>
<div class="pv-scroll"><table><thead><tr><th>Výřez</th><th>Soubory</th><th>Velikost</th><th>Tisk</th></tr></thead><tbody>{ka}</tbody></table></div>
<p><b>3. Zatěžovací zkouška rámu.</b> Rám s vlastním servem upnout za pouzdro serva (jako okrajová podmínka MKP), do osy dalšího kloubu (šroub páky) zavěsit
zkušební závaží 60 s. Zkušební hmotnost = provozní síla obálky (1,5× špička simulace) / g. Předpověď posunu a natočení úchytu dalšího kloubu z poddajnosti MKP
pro závaží ve směru x, y, z článku (měřený posun obsahuje i vůli serva a upnutí):</p>
<div class="pv-scroll"><table><thead><tr><th>Rám</th><th>Kde působí (osa dalšího kloubu)</th><th>Závaží</th><th>Směr x: posun / natočení</th><th>Směr y</th><th>Směr z</th></tr></thead><tbody>{ra}</tbody></table></div>
<p class="muted">* Mezní nebo nárazový stav (pád, došlap) – nezkoušet celou hodnotou, stačí polovina; plnou hodnotu ověří až zkoušky robota.</p>
<p><b>Kritéria přijetí:</b></p><ul>{kr}</ul>
<p><b>4. Zkoušky robota</b> (po sestavení, s jištěním lankem nad robotem):</p><ol>{zr}</ol>
<p class="muted">Výsledky zkoušek zapiš do předání (e2 Humanoid/K_PREVZETI) – podle naměřené pevnosti se upraví kritéria (kontrola/pevnost/kriteria.py) a případně rámy.
Podklady: <code>kontrola/pevnost/zkousky.py</code>, <code>zdroj/pevnost/ukoly/zkousky.json</code>.</p>"""

def sekce_trup():
    T = nacti('trup-skrin.json')
    if not T or not T.get('overeni'): return ''
    o = T['overeni']; h = o['hodnoty']; st = h['stavy']; M = K.MEZE; p = T['parametry']; ob = T['objem_cm3']; hm = T['hmotnost_g']
    Z = nacti('trup-skrin-rust.json') or {}; zk = Z.get('kroky', [])
    nazvy = {'A': 'A · opora v obou kyčlích', 'B': 'B · stoj na jedné noze', 'C hruď': 'C · pád na hruď', 'C záda': 'C · pád na záda', 'C rameno': 'C · pád zezadu na rameno'}
    ok = lambda b: '<span class="pv-ok">vyhovuje</span>' if b else '<span class="pv-no">nevyhovuje</span>'
    rows = ''
    for k, nz in nazvy.items():
        if k not in st: continue
        v = st[k]; t = v.get('tuhost') or {}
        if t:
            tp = max(x['posun_mm'] for x in t.values()); tn = max(x['natoceni_deg'] for x in t.values())
            tu = f'{cz(tp, 2)} mm, {cz(tn, 2)}°<br>' + (ok(tp <= M['posun_mm'] and tn <= M['natoceni_deg']) if k in T.get('tuhost_stavy', ['A', 'B'])
                                                        else '<small>rozhoduje řetězec (oddíl Celý robot)</small>')
        else: tu = '–'
        pr = f'{cz(v["provoz_vm"])} / {cz(v["provoz_napric"])}' if v['provoz_vm'] > 0 else '–'
        rows += f'<tr><th scope="row">{nz}</th><td class="num">{pr}</td><td class="num">{cz(v["mezni_vm"])} / {cz(v["mezni_napric"])}</td><td class="num">{tu}</td></tr>'
    mn = hm['korpus'] + hm['predni'] + hm['zadni']
    jmena = {'korpus': 'korpus', 'predni': 'přední deska', 'zadni': 'zadní deska'}
    odkazy = ' · '.join(f'<a href="index.php?data=tisk-pevnost&amp;file={H.escape(s_)}" download>{jmena.get(n, n)}</a>' for n, s_ in T['soubory'].items())
    rust = (f' Zkusil jsem i dorůstání do volného prostoru (hrubá síť): za jeden krok klesla výchylka z {cz(zk[0]["hodnoty"]["posun_mm"], 2)} na {cz(zk[1]["hodnoty"]["posun_mm"], 2)} mm '
            f'a natočení z {cz(zk[0]["hodnoty"]["natoceni_deg"], 2)} na {cz(zk[1]["hodnoty"]["natoceni_deg"], 2)}°, ale korpus přibral {cz(zk[1]["objem_korpusu_cm3"] - zk[0]["objem_korpusu_cm3"], 0)} cm³ '
            f'(asi {cz((zk[1]["objem_korpusu_cm3"] - zk[0]["objem_korpusu_cm3"]) * 1.27, 0)} g).') if len(zk) >= 2 else ''
    b = st.get('B', {}).get('tuhost', {}); bp = max(x['posun_mm'] for x in b.values()) if b else 0; bn = max(x['natoceni_deg'] for x in b.values()) if b else 0
    bk = max(b, key=lambda k_: b[k_]['posun_mm']) if b else ''
    hr = (f' Hrubá síť při návrhu dávala ve stoji na jedné noze {cz(zk[0]["hodnoty"]["posun_mm"], 2)} mm a {cz(zk[0]["hodnoty"]["natoceni_deg"], 2)}°; jemná síť zachytí víc dosedacích '
          f'ploch serv, a tak vyšla tužší – výsledek tuhosti tedy závisí na tom, jak pevně serva v podstavcích a žlabech dosednou. Skutečnou tuhost ověří zkouška tisku v etapě 8.') if zk else ''
    e7 = ''
    if o.get('jednotkove_stavy'):   # ověření etapy 7 (trup_overeni.py): opravená MKP a zatížení těžšího robota, geometrie beze změny
        z_ = o.get('zatizeni') or {}; s6 = ((T.get('overeni_etapa6') or {}).get('hodnoty') or {}).get('stavy') or {}
        b6 = (s6.get('B') or {}).get('tuhost') or {}
        dr = (f' (v etapě 6 před opravou {cz(max(x["posun_mm"] for x in b6.values()), 2)} mm a {cz(max(x["natoceni_deg"] for x in b6.values()), 2)}°)' if b6 else '')
        e7 = (f'<p><b>Etapa 7 (10. 12.):</b> skříň jsem přepočítal s opravenou MKP (jednotkové stavy v ose kloubu, tuhost úchytu vážená objemem) a se zatížením těžšího robota '
              f'– rameno {cz(z_.get("rameno", {}).get("F", 0), 1)} N a ohyb {cz(z_.get("rameno", {}).get("Mb", 0), 2)} N·m, švihová kyčel {cz(z_.get("kycel_svih", {}).get("F", 0), 1)} N '
              f'a {cz(z_.get("kycel_svih", {}).get("Mb", 0), 2)} N·m (z obálky etapy 7 a hmotnosti švihové nohy, každá složka nejméně jako v etapě 4); geometrie je beze změny. Tabulka ukazuje přepočtené hodnoty: ve stoji '
              f'na jedné noze se nejhorší úchyt posune o {cz(bp, 2)} mm a natočí o {cz(bn, 2)}°{dr}. Poddajnost úchytu švihové kyčle a ramen vstupuje do řetězce k chodidlu a dlani '
              f'(oddíl Celý robot).</p>')
    if o.get('jednotkove_stavy'):   # etapa 7: tuhost úchytů ramen a švihové kyčle posuzují řetězce k dlani a chodidlu (rozhodnutí majitele 9. a 10. 12.)
        a_ = st.get('A', {}).get('tuhost') or {}; ap = max((x['posun_mm'] for x in a_.values()), default=0); an = max((x['natoceni_deg'] for x in a_.values()), default=0)
        a6 = (((T.get('overeni_etapa6') or {}).get('hodnoty') or {}).get('stavy') or {}).get('A', {}).get('tuhost') or {}
        Rt = nacti('retezec.json') or {}; sv = Rt.get('souhrn') or {}
        def ret(pre):
            x = [(v['s_trupem_provoz_mm'], v.get('mez_mm', Rt.get('mez_mm', 3.0))) for r, v in sv.items() if r.startswith(pre) and 's_trupem_provoz_mm' in v]
            return max(x) if x else None
        rd, rn = ret('ruka'), ret('noha'); pv_ = max(v['provoz_vm'] for v in st.values()); pz_ = max(v['provoz_napric'] for v in st.values())
        a_ok = ap <= M['posun_mm'] and an <= M['natoceni_deg']
        vysledek = (f'<p><b>Výsledek (etapa 7):</b> skříň unese provoz, mezní stav i pád přes chránič s velkou rezervou (provoz nejvýš {cz(pv_, 1)} / {cz(pz_, 1)} MPa). '
                    + ('Ve stoji na obou nohou splní tuhost dílu. ' if a_ok else
                       f'Úchyty ramen jsou po opravě MKP poddajnější, než ukazovala etapa 4: ve stoji na obou nohou se nejhorší natočí o <b>{cz(an, 2)}°</b> a posune o {cz(ap, 2)} mm '
                       f'(mez dílu {cz(M["posun_mm"], 1)} mm a {cz(M["natoceni_deg"], 1)}°{", v etapě 6 před opravou " + cz(max(x["natoceni_deg"] for x in a6.values()), 2) + "°" if a6 else ""}). '
                       'Úchyt ramene je článek řetězce paže a u paží podle rozhodnutí majitele z 10. 12. rozhoduje řetězec k dlani'
                       + (f': s poddajností skříně vychází dlaň v provozu <b>{cz(rd[0], 1)} mm</b> (mez {cz(rd[1], 0)} mm) – ' + ('vyhovuje. ' if rd[0] <= rd[1] else '<b>nevyhovuje</b>. ') if rd else '. '))
                    + f'Ve stoji na jedné noze se nejhorší úchyt posune o {cz(bp, 2)} mm a natočí o {cz(bn, 2)}°; podle rozhodnutí majitele z 9. 12. (skříň bez dalšího dorůstání) to posuzuje '
                    + (f'řetězec k chodidlu: s poddajností skříně {cz(rn[0], 1)} mm v provozu (mez {cz(rn[1], 0)} mm) – ' + ('vyhovuje.' if rn[0] <= rn[1] else '<b>nevyhovuje</b>.') if rn else 'řetězec k chodidlu.')
                    + '</p>')
    else:
        vysledek = f"""<p><b>Výsledek:</b> skříň unese provoz, mezní stav i pád přes chránič s velkou rezervou a ve stoji na obou nohou splní tuhost. <b>Ve stoji na jedné noze</b> splní
natočení ({cz(bn, 2)}°{' ≤ 0,5°' if bn <= M['natoceni_deg'] else ' – nad mezí'}){(', ale <b>ne posun</b>: v nejhorší kombinaci se ' + ('úchyt pravého ramene' if bk == 'rameno P' else 'úchyt ' + H.escape(bk)) + ' posune o ' + cz(bp, 2) + ' mm (mez 0,5 mm)') if bp > M['posun_mm'] else (' i posun (' + cz(bp, 2) + ' mm)')}. Mez posunu je udělaná pro krátké díly; od stojné kyčle k protějšímu rameni je asi 170 mm, takže tam odpovídá natočení 0,17° – třikrát
přísněji než mez natočení. Nejhorší kombinace navíc bere špičky všech úkolů najednou a v nejhorších směrech; při běžném svislém zatížení vychází posun úchytů 0,1–0,3 mm.{hr}{rust}
<b>Rozhodnutí majitele z 9. 12. 2026:</b> skříň bez dalšího dorůstání; tuhost ve stoji na jedné noze posoudí etapa 7 v celém řetězci (dlaň a chodidlo ≤ {cz(M['retezec_mm'], 0)} mm)
a trup se zesílí až tehdy, když tam bude vadit.</p>"""
    return f"""<h3>Trup (etapa 4, přepočítaný v etapě 7) · uzavřená skříň</h3>
<p>Rám trupu R16 je „stůl“ ze dvou desek 3,5 mm na čtyřech sloupcích. Ve stoji na jedné noze se v něm úchyt ramene vychýlil o 82 mm a napětí bylo 58,9 MPa;
pevnostní varianta z dorůstání (527 cm³) tuhost nesplnila (verze 0.16.0). Podle rozhodnutí majitele z 8. 12. 2026 je trup nově <b>uzavřená skříň</b>:
korpus a přední a zadní deska {cz(p['deska_mm'], 1)} mm přišroubované do {p['nalitku_na_desku']} nálitků ({p['nalitek']}, zálisky {p['zalisky']}).</p>
<ul>
<li><b>Korpus:</b> rám R16 a kolem něj obvodová stěna (boky, ramena, dno), žebra, blok úchytu ramene a zadní stěna za servem ramene, police elektroniky, kanál kabelů Ø9 mm
a průduchy. Z rámu R16 jsem odebral {cz(T['navrh']['r16_cm3'] - T['navrh']['r16_cisty_cm3'], 1)} cm³, které dnes zasahují do serva krku, baterie a elektroniky.</li>
<li><b>Desky:</b> rovné {cz(p['deska_mm'], 1)} mm s žebry na vnitřní straně, otvory pro kabely a průduchy.</li>
<li><b>Zesílení pod skříní a u ramen ({cz(T['zesileni_cm3'], 0)} cm³):</b> samotná skříň nestačila – slabé místo bylo pod ní. Serva kyčlí visí na tenkých závěsech R16 a ve stoji
na jedné noze se trup vůči stojné kyčli vychýlil o desítky milimetrů. Přibyly <b>podstavce serv kyčlí</b> (stěny 3 mm kolem horní části serva až do dna skříně),
<b>kýl</b> mezi kyčlemi (přední a zadní stěna a dno – s dnem skříně uzavřený nosník) a <b>žlaby serv ramen</b> (horní deska, přední stěna a police pod celým servem).</li>
<li>Všechno dodržuje stejná pravidla mezer jako paže (nový materiál 2,5 mm od sousedních a 10,5 mm od nesousedních článků ve všech pohybech) a přístup ke šroubům serv.
<b>Oprava v etapě 6:</b> kýl zasahoval 3 mm do obou serv kyčlí a podstavce zalévaly šrouby pouzder serv kyčlí – kýl teď končí u podstavců a šrouby mají v podstavcích otvory.</li>
</ul>
<p>Zatížení: <b>A</b> opora v obou kyčlích (ramena, krk, baterie); <b>B</b> stoj na jedné noze – vetknutá stojná kyčel, druhá kyčel nese švihovou nohu (0,76 kg, dynamika 1,5×),
k tomu ramena, krk a baterie; špičky kloubu kyčle z chůze vznikají ve stojné fázi, tedy na vetknuté kyčli. Přetlačování nohou ve stoji na obou nohou kryje mezní stav
(blokovací momenty serv kyčle). <b>C</b> pád přes chránič na hruď, na záda a zezadu na rameno (jen mezní stav). Provoz 1,5× simulace, ramena nejhorší zatížení ze všech úkolů
v nejhorších směrech. MKP spojuje desky s korpusem jen v nálitcích (šroub a zálisek), dosednutí po obvodu nepočítá – to je na straně bezpečnosti.</p>
<div class="pv-scroll"><table><thead><tr><th>Stav</th><th>Provoz: von Mises / napříč vrstvami, MPa (mez {cz(M['provoz_vm'], 1)} / {cz(M['provoz_z'], 0)})</th>
<th>Mezní stav, MPa (mez {cz(M['mezni_vm'], 1)} / {cz(M['mezni_z'], 0)})</th><th>Tuhost: nejhorší úchyt (ramena, druhá kyčel), mez {cz(M['posun_mm'], 1)} mm a {cz(M['natoceni_deg'], 1)}°</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p class="muted">Hodnoty z ověření jemnou sítí ({cz(o['prvku'] / 1000, 0)} tisíc prvků), napříč vrstvami pro tisk korpusu osou {o['smer_tisku']} svisle.</p>{e7}
<figure class="pv-fig"><img alt="Trup – R16 červeně, uzavřená skříň modře" src="data:image/png;base64,{T['nahled']}" style="max-width:100%;height:auto">
<figcaption class="muted">Trup: R16 červeně, uzavřená skříň (korpus se zesílením a obě desky) modře.</figcaption></figure>
{vysledek}
<p class="muted"><b>Ověřené výpočtem:</b> {'pevnost ve všech stavech (tuhost úchytů posuzují řetězce, viz výše)' if o.get('jednotkove_stavy') else 'pevnost ve všech stavech, tuhost ve stoji na obou nohou, natočení ve stoji na jedné noze'}; desky ani korpus nezasahují do dílů ostatních
článků v žádném pohybu ani do vlastních serv, šroubů, baterie a elektroniky (přesná kontrola etapy 6).{(' Po ověření MKP jsem odebral ' + cz(T['orez_po_mkp_mm3'] / 1000, 2) + ' cm³ zesílení na dosedacích plochách kapes serv (vůle teď asi 0,5 mm); MKP proběhla na modelu před tímto ořezem – je to 0,1 % objemu korpusu a vetknutí v kyčlích bere uzly do 1,3 mm od serva, takže zůstává stejné.') if T.get('orez_po_mkp_mm3') else ''} <b>Cena:</b> korpus {cz(ob['korpus'], 0)} cm³
a desky {cz(ob['predni'] + ob['zadni'], 0)} cm³ (R16 {cz(ob['r16'], 0)} cm³), tisk asi {cz(mn, 0)} g místo {cz(hm['r16'], 0)} g. <b>Odhad a omezení:</b> plný materiál, chrániče zatím jen
jako síla na plošku desky, zálisky a šrouby jako tuhé spojky, servo kyčle jako tuhé těleso spojené s podstavcem (ve skutečnosti stažené šroubem pouzdra a opřené o stěny);
povrch zesílení je z voxelů 0,5 mm vyhlazený. Desky tisknout naplocho, korpus osou {o['smer_tisku']} svisle (projekty 3MF a podpěry v tiskovém katalogu, oddíl Celý robot). V simulátoru je skříň
od R17. STL v souřadnicích trupu (mm): {odkazy}. Podklady: <code>kontrola/pevnost/trup_skrin.py</code>, <code>trup_skrin_mkp.py</code>,
<code>zdroj/pevnost/ukoly/trup-skrin.json</code>.</p>"""

def sekce_hmotnost(A):
    """Rozpočet hmotnosti: robot R16 a nárůst z nových rámů (stejný odhad tisku pro R16 i nové díly)."""
    R = nacti('ramy.json') or {}; T = nacti('trup-skrin.json'); M = K.MEZE; roz = M['narust_hmotnosti'] * A['hmotnost_kg'] * 1000
    def d(Ls, obe=True):
        v = [R[str(L)] for L in Ls if str(L) in R and R[str(L)].get('splneno')]
        return (sum(x['hmotnost_r16_g'] for x in v) * (2 if obe else 1), sum(x['hmotnost_g'] for x in v) * (2 if obe else 1)) if v else None
    radky = [('Paže (obě, 3 rámy na paži)', d((8, 9, 10)), 3), ('Trup (korpus a dvě desky)', (T['hmotnost_g']['r16'], T['hmotnost_g']['korpus'] + T['hmotnost_g']['predni'] + T['hmotnost_g']['zadni']) if T else None, 4),
             ('Nohy (obě, 6 rámů na nohu)', d((2, 3, 4, 5, 6, 7)), 5), ('Krk a hlava', d((0, 1), False), 6)]
    rows = ''; cel = 0.0
    for nz, v, e in radky:
        if v: cel += v[1] - v[0]; rows += f'<tr><th scope="row">{nz}</th><td class="num">{cz(v[0], 0)} g</td><td class="num">{cz(v[1], 0)} g</td><td class="num">+{cz(v[1] - v[0], 0)} g</td></tr>'
        else: rows += f'<tr><th scope="row">{nz}</th><td colspan="3" class="muted">etapa {e} – zatím R16</td></tr>'
    return f"""<h3>Hmotnost</h3>
<p>Robot R16 váží {cz(A['hmotnost_kg'], 2)} kg. Zatím přibylo <b>{cz(cel, 0)} g</b>, tedy {cz(cel / A['hmotnost_kg'] / 10, 1)} % hmotnosti robota. {(
'Strop přírůstku hmotnosti (+' + str(int(M['narust_hmotnosti'] * 100)) + ' %, tedy asi ' + cz(roz, 0) + ' g, rozhodnutí majitele z 8. 12.) nahradil majitel 10. 12. podmínkou, že všechny úkoly projdou simulací '
'se stávajícími servy – hmotnost proto jen vykazuji a ověřuje ji simulace úkolů v oddílu Celý robot.') if not M.get('hmotnost_strop', True) else (f'Přepracování smí přidat nejvýš {int(M["narust_hmotnosti"] * 100)} %, tedy asi {cz(roz, 0)} g – ' + (f'zbývá {cz(roz - cel, 0)} g.' if cel <= roz else f'rozpočet je překročen o {cz(cel - roz, 0)} g.'))}</p>
<div class="pv-scroll"><table><thead><tr><th>Díly</th><th>R16</th><th>Nové</th><th>Rozdíl</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="muted">Odhad tisku pro R16 i nové díly stejně: plná slupka 5 obvodů (2,25 mm) a 40 % výplň, PETG 1,27 g/cm³. Chrániče, šrouby a zálisky nejsou započtené.
Jak těžší rámy zatíží serva v úkolech, ukazuje oddíl Celý robot níže.</p>"""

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
<b>Odhad:</b> tření plošek, krátkodobé přetížení XL330 bez ověření ohřevu, pomalé přechody bez setrvačnosti. Nový pohyb bez nástavců je spočítaný a ověřený s konečnou
hmotností v etapě 7 (oddíl Celý robot) a od R17 ho ukazuje režim Zvednutí pracovní sestavy; archivní sestavy mají původní pohyb pro nástavce. Tištěný katalog R16 nástavce ještě obsahuje – netisknout. Podklady: <code>kontrola/pevnost/ruka.py</code>,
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
    d = ROOT / 'web' / 'app' / 'tisk' / 'pevnost'   # seznam platných STL a projektů 3MF – index.php starší soubory (na serveru zůstávají) nevydá
    if d.is_dir():
        pl = (sorted(d.glob('ram-*.stl')) + sorted(x for x in d.glob('ram-*.3mf') if x.with_suffix('.stl').exists())
              + sorted(d.glob('vzorek-*.stl')) + sorted(x for x in d.glob('vzorek-*.3mf') if x.with_suffix('.stl').exists()))   # etapa 8: zkušební vzorky
        (d / 'platne.txt').write_text(''.join(x.name + '\n' for x in pl), encoding='utf-8'); print('platné STL a 3MF:', len(pl))
