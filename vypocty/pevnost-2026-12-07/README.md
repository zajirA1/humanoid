# Pevnostní audit nosných rámů R16 (2026-12-07, Claude)

Podnět: majitel – díl, který drží celou ruku, se ulomil už při odlamování podpěr. Zpráva: Claude Docs „Emil H22 R16 – pevnostní audit nosných dílů“.

**Závěr:** rámy R16 nejsou dimenzované na pevnost (vznikly jako obrysy kolem serv v R11/R12, kontroly nikdy nepočítaly napětí).
6 z 8 spočítaných dvojic rámů přesahuje pevnost PETG napříč vrstvami (~15 MPa) už při běžném přelezu. Rám předozadního ramene
(`ram-08/18`) drží servo bočního zdvihu jen na dvou páscích 7,0 × 3,8 mm; v kořeni tah napříč vrstvami ~30–40 MPa.
Přetvoření rámu z aplikace 0.8 (`kontrola/ram.py`) ztenčilo stěny trupu u ramen až na 0,11× (smoothstep má spád 1,5/R, ne 1/K).

## Postup (opakovatelný)
1. `zatizeni.py` – přelez 210 mm, běžné tempo, MuJoCo `cfrc_int` → vnitřní síly a momenty v kloubech (`vysledky/maxima.json`; MuJoCo 4.0.1, ne 3.3.7 jako archivní tempo).
2. `reg2.py` – zarovnání tiskových STL (`zdroj/revize/R16/tisk-overeny.zip`) na články modelu (`vysledky/reg.json`).
3. `fem.py <díl>` – lineární MKP (tetgen + scikit-fem, E 1800 MPa, ν 0,38), vetknutí u páky vlastního kloubu, zatížení přes pouzdro serva dalšího kloubu,
   nejhorší z 1500 kombinací směrů. `hot.py` – shluky přetížených prvků. `def_tl.py` – ztenčení stěn trupu přetvořením. `obr.py` – obrázek napětí.
Odhad: plný materiál (tisk má 25 % gyroid), bez nárazů, únavy, tepla; `ram-05/15` a `ram-02` se nepodařilo spolehlivě síťovat (hrubé sítě u `ram-04/14`, `ram-12`).
