"""Vyexportuje pohyby ze sestavené stránky (pracovní sestava R16) do zdroj/pevnost/pohyby/*.json.gz.

python3 -I kontrola/pevnost/export_pohybu.py [stránka]
Do dočasné kopie stránky vloží háček window.__h22 (choose, info, row, setIdx) a přečte polohy {q, rt} každého snímku
tak, jak je stránka kreslí (stará pohybová data přepočtená na geometrii R16 funkcemi r14Walk/r14Fix/r14Legacy).
Potřebuje playwright a Chrome (/usr/bin/google-chrome).
"""
import sys, json, gzip, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
HACEK_ZA = "r10Setup();setupComparison();new ResizeObserver(()=>render()).observe($('stage'));choose('climb');"
HACEK = "window.__h22={choose,info,row:()=>row(),setIdx:v=>{idx=v},mode:()=>mode};"
POHYBY = {   # název: (režim, nastavení prvků stránky)
    'chuze': ('walk', {}),
    'otoceni': ('turn', {'r10TurnAngle': '90', 'r10Direction': 'left'}),
    'zvedani': ('pickup', {'r10Object': 'box', 'r10Hands': 'both', 'r10Surface': 'floor', 'r10Mass': '0', 'r10Ballast': '0'}),
    'sed': ('sit', {}),
}
def varianty():
    """Všechny pohyby stránky ve všech volbách – jen polohy kloubů, pro výpočet volného prostoru kolem rámů."""
    V = [('tanec', 'dance', {}, None), ('sed', 'sit', {}, None), ('vychozi', 'home', {}, None)]
    V += [(f'schody-{h}', 'stairs', {'height': h}, None) for h in ('150', '180')]
    V += [(f'otoceni-{a}-{d}', 'turn', {'r10TurnAngle': a, 'r10Direction': d}, None) for a in ('45', '90', '180', '360') for d in ('left', 'right')]
    V += [(f'chuze-{g}', 'walk', {}, g) for g in ('r7', 'r6', 'power')]
    V += [(f'zvedani-{o}-{h}-{p}', 'pickup', {'r10Object': o, 'r10Hands': h, 'r10Surface': p, 'r10Mass': '0', 'r10Ballast': '0'}, None)
          for o in ('mug', 'sock', 'box') for h in ('right', 'left', 'both') for p in ('table', 'floor')]
    return V

def export_vsech(pg, out, krok=1):
    nazvy = []; Q = []; RT = []
    for nazev, rezim, nast, chuze in varianty():
        for k, v in nast.items():
            pg.evaluate("([k,v])=>{const e=document.getElementById(k);e.value=v;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}", [k, v])
        pg.evaluate("(m)=>window.__h22.choose(m)", rezim)
        if chuze: pg.evaluate("(g)=>document.querySelector('[data-gait=\"'+g+'\"]').click()", chuze)
        d = pg.evaluate("""(krok)=>{const H=window.__h22,n=H.info().frames,q=[],rt=[];
            for(let i=0;i<n;i+=krok){H.setIdx(i);const a=H.row();q.push(Array.from(a.q).map(v=>Math.round(v*10)/10));
              rt.push(Array.from(a.rt).map((v,k)=>k<9?Math.round(v*1e5)/1e5:Math.round(v*100)/100))}return {q,rt}}""", krok)
        nazvy.append([nazev, len(d['q'])]); Q += d['q']; RT += d['rt']; print(nazev, len(d['q']), 'poloh')
    with gzip.open(out / 'vsechny-polohy.json.gz', 'wt', encoding='utf-8') as f: json.dump(dict(nazvy=nazvy, krok=krok, q=Q, rt=RT), f, separators=(',', ':'))
    print('celkem', len(Q), 'poloh')

def main():
    from playwright.sync_api import sync_playwright
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'web/app/emil-h22.html'
    s = src.read_text(encoding='utf-8')
    if s.count(HACEK_ZA) != 1: raise SystemExit('chybí místo pro háček')
    tmp = Path(tempfile.mkdtemp()) / 'h22.html'; tmp.write_text(s.replace(HACEK_ZA, HACEK_ZA + HACEK), encoding='utf-8')
    out = ROOT / 'zdroj/pevnost/pohyby'; out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
        pg = b.new_page(); err = []; pg.on('pageerror', lambda e: err.append(str(e)))
        pg.goto(tmp.as_uri(), wait_until='load', timeout=180000); pg.wait_for_timeout(4000)
        if err: raise SystemExit(f'chyba stránky: {err[:2]}')
        for nazev, (rezim, nast) in POHYBY.items():
            for k, v in nast.items():
                pg.evaluate("([k,v])=>{const e=document.getElementById(k);e.value=v;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}", [k, v])
            d = pg.evaluate("""(m)=>{const H=window.__h22;H.choose(m);const I=H.info(),n=I.frames,q=[],rt=[],ph=[];
                for(let i=0;i<n;i++){H.setIdx(i);const a=H.row();q.push(Array.from(a.q));rt.push(Array.from(a.rt));ph.push(a.phase??null)}
                return {hz:I.hz,q,rt,faze:ph}}""", rezim)
            d.update(nazev=nazev, rezim=rezim, nastaveni=nast, zdroj=str(src.relative_to(ROOT)) if src.is_relative_to(ROOT) else str(src))
            with gzip.open(out / f'{nazev}.json.gz', 'wt', encoding='utf-8') as f: json.dump(d, f, separators=(',', ':'))
            print(nazev, rezim, len(d['q']), 'snímků', d['hz'], 'Hz')
        export_vsech(pg, out)
        b.close()
if __name__ == '__main__': main()
