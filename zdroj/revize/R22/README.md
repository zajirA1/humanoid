# H22 R22 · měkčí PETG a přelezy F

[Samostatná chráněná záložka](https://robot.caribhaus.com/?model=r22) obsahuje dva 3D prohlížeče, 15 pohybů ve dvou odhadech poddajnosti, původní sadu 83 zkoušek, tři nové přelezy F, montážní dokumentaci a tři tiskové sady R22. Soubor R22-podklady.zip obsahuje zejména nezkrácené protokoly, měřicí šablony a modelové vstupy. Nedochází ke změně řídicích dat editoru R17.

## Sestavení

Vstup je místní výrobní složka H22-R22 po přepočtu a sestavení přehledu. Z kořene repozitáře spusťte

    python3 -I zdroj/revize/R22/sestav.py ../H22-R22
    python3 -I testy/t_h22_r22.py

Sestavené soubory v adresáři web/app jsou podkladem pro nasazování. Seznam platne.txt určuje povolené přílohy. Změnu verze ověřte v přihlášené i nepřihlášené relaci.

Dráha E je uchována pro porovnání po nalezení kontaktu 07/04. Pro další zkoušení se používá F. R22 je výpočtový prototyp. Pohyby a nosnost nejsou ověřené na skutečném robotu.
