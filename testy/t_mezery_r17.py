"""Dialog Mezery mezi díly v hlavním simulátoru odpovídá oficiální kontrole R17 (audit 22. 12. 2026).
Nejtěsnější dvojice přelezu = nejmenší mezera z kontroly a stejný snímek, okolí přelezu bez řádků pohybu R16,
přečíslování krytů a české názvy dílů na stránce; oprava zdroj/revize/mezery_r17.py stránku už nemění."""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'zdroj/revize'))
import mezery_r17 as M

s = (ROOT / 'web/app/emil-h22.html').read_text(encoding='utf-8')
V = json.loads((ROOT / 'zdroj/revize/R17/data/vychozi.json').read_text())
R = json.loads((ROOT / 'zdroj/revize/R17/kontrola-vysledek.json').read_text())
n = len(V['self']); smin = min(range(n), key=lambda i: V['self'][i])
C = M.get_block(s, 'r12ClearanceData'); c = [c for c in C['cases'] if c['name'] == 'climb'][0]
assert abs(c['minMm'] - R['mezery']['dily_mm']) < 1e-3 and abs(c['worst']['mm'] - c['minMm']) < 1e-3, (c['minMm'], c['worst']['mm'])
assert c['worst']['frame'] == smin and abs(smin / 6 - R['mezery']['dily_s']) < 0.2, (c['worst']['frame'], R['mezery']['dily_s'])
assert c['pairs'][0] == c['worst'] and all(p['mm'] >= c['minMm'] - 1e-6 for p in c['pairs'])
assert c['worst']['labelA'] and c['worst']['partA'].startswith('r17_') and c['nearFrames'] == sum(v < 10 for v in V['self'])
assert 'climb' not in M.get_block(s, 'r12SceneData')['cases']
assert M.ZNACKA in s and M.PREKLAD in s and 'const r17Old=' in s
assert M.verze(M.oprav(s)) == s, 'stránka neodpovídá zdroj/revize/mezery_r17.py – spusť ho'
print(f"Mezery R17 OK: přelez {c['minMm']} mm, snímek {smin + 1}, {c['worst']['labelA']} × {c['worst']['labelB']}, {len(c['pairs'])} dvojic.")
