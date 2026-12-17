# H22 R21 B

Samostatné vydání výpočtové studie na [záložce H22 · R21](https://robot.caribhaus.com/?model=r21). Editor kloubů, jeho výchozí data R17, Emil ETA i Luna zůstávají samostatné. Záložka obsahuje prohlížeč sítí, 15 pohybů se změnou poddajnosti, 83 výsledků, montážní omezení, tabulky a 3 sady pro tisk prototypů. Sestava není uvolněna do provozu.

## Sestavení

Vstupem je rozbalená složka H22-R21 z předání projektu. Oficiální vstup pro GitHub Actions je již sestavený obsah web/app. Při místním obnovení spusťte z kořene repozitáře následující příkazy.

    python3 -I zdroj/revize/R21/sestav.py ../H22-R21
    bash .github/kontrola.sh

Sestavení vychází z místního přehledu, tabulek, dokumentace a ZIP. Soubory obsluhuje web/index.php jen po přihlášení. Web/app/r21/platne.txt je výslovný seznam. Lokální test testy/t_h22_r21.py používá dočasnou kopii a smyčku 127.0.0.1. Skutečná ochrana adresáře app je součástí ověření po nasazení. Při změně přepínače nebo obsahu záložky upravte zároveň kontrolu v .github/over_web.py.

## Výpočetní základ

65 dynamických, 10 statických a 8 rázových zkoušek. Vstávání zahrnuje opravu znaménka normály a roviny opěr. Dynamika používá cílové hmotnosti modelu A. U vydaných bot B se přepočítaly řezy a kritické vůle při stejných reakcích. Vůle šroubů a bot s vyšší tuhostí nohou platí pro 27 průběhů. U 16 z těchto průběhů má přednost jemné vyhodnocení po 1 ms (467 432 vzorků). Ověření materiálu, montáže a skutečného kontaktu zůstává otevřené. Závěry jsou dostupné v přehledu a v přílohách.
