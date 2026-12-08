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
        b.close()
if __name__ == '__main__': main()
