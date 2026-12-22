# H22 R23 · Kyčle, stehna a vůle trupu

[Soukromá záložka R23](https://robot.caribhaus.com/?model=r23) obsahuje 83 zkoušek, tři upravené přelezy F za 44 sekund, výsledek dodatečného přelezu 190 s, 15 přehratelných pohybů ve dvou odhadech poddajnosti, prohlížeč rámů, nástroj k vyhodnocení ohybových měrek a tiskové projekty. R17 v původním simulátoru zůstává beze změny. Tato revize je určená pro měření. Před nasazením na skutečném stroji je nutné ověřit tuhost, tření, toleranci a vůli při zatížení.

## Sestavení

Rozbalte místní R23-predani.zip vedle repozitáře do složky H22-R23. Ze složky repozitáře spusťte

    python3 -I zdroj/revize/R23/sestav.py ../H22-R23
    python3 -I testy/t_h22_r23.py

Skript ověří místní otisky a sestaví soubory s odkazy přes přihlášenou relaci. Kontrola příloh pracuje se seznamem web/app/r23/platne.txt. Podrobná metodika, vstupy, úpravy trajektorií a výstupy měření jsou v R23-podklady.zip. Pro přepočet je nutný celý pracovní strom včetně starších revizí a knihoven.
