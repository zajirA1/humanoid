"""Dialog Mezery mezi díly v sestavě R17 – oprava dat po vydání R17 (audit 22. 12. 2026).

Vydání R17 (stranka_r17.py) přepsalo u přelezu jen nejmenší mezeru a počet poloh pod cílem. Zbytek dialogu zůstal z dřívější
geometrie a dřívějšího pohybu:
 - nejtěsnější dvojice a poloha („pravá kyčel ↔ pravé stehno, snímek 313“, 9,22 mm) i tabulka nejbližších dvojic,
   tlačítko „Ukázat nejmenší mezeru ve 3D“ skákalo na snímek, který v přelezu R17 nejtěsnější není,
 - řádky Okolí a předměty u přelezu (pohyb R16 se starými rámy),
 - pořadová čísla krytů ve všech pohybech: R17 přidalo dvě desky skříně a ubralo kryty trupu, takže zvýraznění ve 3D
   ukazovalo na jiný kryt (obličej → jeho úchyt) nebo na nic (kryty stehen),
 - osm druhů dílů (krk, obličej, ramena, chapadlo, šrouby, díly serv XL) dialog vypisoval jako klíče sítí.
Oprava: nejtěsnější dvojice přelezu z oficiální kontroly R17 (kontrola-vysledek.json, vychozi.json), nejbližší dvojice
z rozpisu po dílech R17 (rozpis.json, každá druhá poloha), řádky okolí přelezu pryč (souhrn odkazuje na přesný odstup od
schodu), pořadí krytů se v prohlížeči přečísluje podle skutečného seznamu dílů R17.

python3 -I zdroj/revize/mezery_r17.py [stránka]   – opraví hotovou stránku (výchozí web/app/emil-h22.html) a nastaví aplikaci 0.24.1;
opakované spuštění nic nemění. Pořadí sestavení: … → zdroj/audit/sestav.py (0.24.0) → tento skript. stranka_r17.py volá oprav() už při sestavení R17.
"""
import sys, re, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
O17 = ROOT / 'zdroj/revize/R17'
ZNACKA = '/*mezery-r17*/'
NAZVY = ['krk', 'hlava', 'levá kyčel (otočný díl)', 'levá kyčel', 'levé stehno', 'levá holeň', 'levý kotník', 'levé chodidlo', 'levé rameno', 'levá paže',
         'levé předloktí', 'levá ruka', 'pravá kyčel (otočný díl)', 'pravá kyčel', 'pravé stehno', 'pravá holeň', 'pravý kotník', 'pravé chodidlo', 'pravé rameno',
         'pravá paže', 'pravé předloktí', 'pravá ruka', 'trup']   # stejné jako kontrola/rozpis.py
HZ = 6

# přečíslování krytů v prohlížeči: na začátek a na konec funkce bloku R17 v hlavním skriptu (po přidání desek a odebrání krytů trupu)
JS_PRED = "const r17Old={len:r9RenderItems.length,cov:r9CoverItems.slice()};"
JS_ZA = ("\n// " + ZNACKA + " pořadí krytů v datech kontroly mezer (r12ClearanceData, r12SceneData) vzniklo bez desek skříně R17 a s kryty trupu R16 – přečíslovat"
         "\n(function(){const nove=i=>{if(!Number.isInteger(i)||i<r17Old.len)return i;const c=r17Old.cov[i-r17Old.len];if(!c)return i;const j=r9CoverItems.indexOf(c);return j<0?null:r9RenderItems.length+j};"
         "\n const uprav=x=>{if(Array.isArray(x)){x.forEach(uprav);return}if(!x||typeof x!=='object')return;"
         "for(const s of ['A','B']){const k='index'+s;if(Number.isInteger(x[k])){const n=nove(x[k]);if(n===null)delete x[k];else x[k]=n}}"
         "if(typeof x.instance==='string'){const m=/^(\\d+)_(.*)$/.exec(x.instance);if(m){const n=nove(+m[1]);if(n===null)delete x.instance;else x.instance=n+'_'+m[2]}}"
         "for(const k in x)uprav(x[k])};"
         "\n for(const id of ['r12ClearanceData','r12SceneData']){const el=document.getElementById(id);if(!el)continue;try{const d=JSON.parse(el.textContent);uprav(d);el.textContent=JSON.stringify(d)}catch(e){}}})();")
HOOK_START = "(function(){const ms=readCAD({cad:r17Data.cad});"
# názvy dílů, které dialog dosud vypisoval jako klíče sítí (krk, obličej, ramena, chapadlo, šrouby, díly serv XL)
PREKLAD_ZA = "const translations = [\n      "
PREKLAD = ("[/neck_yaw_ram/,'rám otáčení krku'],[/r8_face$/,'kryt obličeje'],[/shoulder_pitch_ram/,'rám předozadního pohybu ramene'],"
           "[/shoulder_roll_ram/,'rám bočního pohybu ramene'],[/grip_ram/,'rám chapadla'],[/XL_case_screw/,'šroub skříně serva XL'],"
           "[/horn_screws/,'šrouby páky serva'],[/^XL\\d+$/,'díl serva XL'],\n      ")
HOOK_KONEC = "for(let i=r9CoverItems.length-1;i>=0;i--)if(r9CoverItems[i].link===22)r9CoverItems.splice(i,1)})();"


def cz(x, d=2): return f'{x:.{d}f}'.replace('.', ',')


def get_block(s, bid):
    m = re.search(r'<script[^>]*id="' + re.escape(bid) + r'"[^>]*>', s); e = s.index('</script>', m.end()); return json.loads(s[m.end():e])


def set_block(s, bid, obj):
    m = re.search(r'<script[^>]*id="' + re.escape(bid) + r'"[^>]*>', s); assert m, bid
    e = s.index('</script>', m.end()); body = json.dumps(obj, separators=(',', ':'), ensure_ascii=False).replace('</', '<\\/')
    return s[:m.end()] + body + s[e:]


def link_z(nazev):
    """'L2 body' → 2 (označení skupin dílů v kontrola/prepocet.py)"""
    m = re.match(r'L(\d+)', str(nazev)); return int(m.group(1)) if m else None


def oprav(s, R=None, V=None, RZ=None, rev='R17'):
    """vrátí opravenou stránku; R = kontrola-vysledek.json, V = vychozi.json, RZ = rozpis.json revize"""
    R = R or json.loads((O17 / 'kontrola-vysledek.json').read_text())
    V = V or json.loads((O17 / 'data/vychozi.json').read_text())
    RZ = RZ if RZ is not None else (json.loads((O17 / 'rozpis.json').read_text()) if (O17 / 'rozpis.json').exists() else {'dvojice': []})
    mz = R['mezery']; n = len(V['self'])
    smin = min(range(n), key=lambda i: V['self'][i]); emin = min(range(n), key=lambda i: V['env'][i])
    ramy = get_block(s, 'r17Data')['ramy']
    la, lb = (link_z(x) for x in mz['dily_par'])
    near = sum(v < 10 for v in V['self'])
    worst = dict(frame=smin, mm=round(V['self'][smin], 4), linkA=la, linkB=lb, partA=ramy.get(str(la), ''), partB=ramy.get(str(lb), ''),
                 labelA=NAZVY[la], labelB=NAZVY[lb], relation='independent', nearFrames=near, hitFrames=0, revize=rev)
    pary = [worst]
    for d in sorted(RZ.get('dvojice', []), key=lambda d: d['mm']):
        if {d['a'], d['b']} == {NAZVY[la], NAZVY[lb]} or len(pary) >= 10:
            continue
        pary.append(dict(frame=int(round(d['cas_s'] * HZ)), mm=d['mm'], labelA=d['a'], labelB=d['b'], revize=rev))
    Cl = get_block(s, 'r12ClearanceData')
    for c in Cl['cases']:
        if c['name'] == 'climb':
            c.update(minMm=round(V['self'][smin], 4), nearFrames=near, hitFrames=0, worst=worst, pairs=pary, revize=rev)
    zbytek = Cl['summaryCs'][Cl['summaryCs'].index('R13 nahrazuje'):] if 'R13 nahrazuje' in Cl['summaryCs'] else ''
    Cl['summaryCs'] = (f'{rev}: přelez schodu 21 cm s novými rámy má nejmenší mezeru mezi díly {cz(V["self"][smin])} mm ({NAZVY[la]} × {NAZVY[lb]}, '
                       f'{cz(smin / HZ, 1)} s) a odstup od schodu {cz(V["env"][emin])} mm ({NAZVY[link_z(mz.get("schod_dil")) or 0] if mz.get("schod_dil") else "díl"}, '
                       f'{cz(emin / HZ, 1)} s) – přesný výpočet ze sítí v automatické kontrole. Nejbližší dvojice přelezu jsou z rozpisu po dílech {rev} '
                       f'(každá druhá poloha, oddíl {rev} nahoře); okolí a předměty se u přelezu {rev} po dílech nerozepisují. '
                       f'Ostatní pohyby v dialogu jsou z R13 se starými rámy: ' + zbytek)
    s = set_block(s, 'r12ClearanceData', Cl)
    Sc = get_block(s, 'r12SceneData')
    if Sc.get('cases', {}).pop('climb', None) is not None:
        Sc['climbNote'] = f'Řádky okolí přelezu byly z pohybu R16 se starými rámy; {rev} má přesný odstup od schodu v souhrnu a v oddílu {rev}.'
    s = set_block(s, 'r12SceneData', Sc)
    if PREKLAD not in s:
        assert s.count(PREKLAD_ZA) == 1, 'tabulka názvů dílů v dialogu nenalezena'
        s = s.replace(PREKLAD_ZA, PREKLAD_ZA + PREKLAD, 1)
    if ZNACKA not in s:
        assert s.count(HOOK_START) == 1 and s.count(HOOK_KONEC) == 1, 'blok R17 v hlavním skriptu nenalezen'
        s = s.replace(HOOK_START, HOOK_START + JS_PRED, 1).replace(HOOK_KONEC, HOOK_KONEC[:-len('})();')] + ';' + JS_ZA + '})();', 1)
    return s


VERZE = [('APLIKACE 0.24.0', 'APLIKACE 0.24.1'), ("brand.textContent = 'R17  /  0.24.0'", "brand.textContent = 'R17  /  0.24.1'")]


def verze(s):
    """aplikace 0.24.1 = 0.24.0 (zdroj/audit/sestav.py) + tato oprava"""
    for a, b in VERZE:
        s = s.replace(a, b)
    return s


if __name__ == '__main__':
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'web/app/emil-h22.html'
    s0 = p.read_text(encoding='utf-8'); s = verze(oprav(s0))
    if s != s0:
        p.write_text(s, encoding='utf-8'); print('opraveno:', p)
    else:
        print('beze změny (už opraveno):', p)
    Cl = get_block(s, 'r12ClearanceData'); c = [c for c in Cl['cases'] if c['name'] == 'climb'][0]
    print('přelez: nejmenší', c['minMm'], 'mm, snímek', c['worst']['frame'] + 1, c['worst']['labelA'], '×', c['worst']['labelB'], '| dvojic', len(c['pairs']))
