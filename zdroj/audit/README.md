# Emil H22 · audit 0.24.0 z 12. prosince 2026

Základem je vydaná geometrie R17 z commitu `314707cf9512828459d13e753064951a83457186`. Hmotnost modelu je 3,804 kg. R18 v datech označuje zkušební úpravy. Výchozí přehrávač i rámy v katalogu zůstávají na R17. Všechny výsledky jsou výpočty bez měření na skutečném stroji.

## Rozhodnutí před zkouškou

| Úkon | Co ukázal přepočet | Úprava nebo omezení |
|---|---|---|
| Zdvih ze 40 mm oběma rukama | Při 250 g vychází nejvyšší využití osy 77,96 % a třecího úchopu 53 %. Pravá ruka samotná vyžaduje 106,1 % jen na sevření. | Výchozí volbou je obouruční pokus s 250 g. Přesnou konfiguraci bez zkoušky už přehrávač nezaokrouhluje na vyšší testovanou hmotnost. |
| Chůze | Odchylka na konci původní chůze se silnějšími kyčlemi je 35 mm. Starší verze R6 a R7 ztrácejí oporu. | Předkorekce +8 % snížila odchylku na 15,7 mm a +12 % na 4 mm. U první zůstaly pohony na mezi 14,98 % času, u druhé 15,67 %. Nejprve ověřit kolize a teplotu. |
| Otočení | Otočka 180° doprava míjí cíl o 30,3 mm. Obě celé otočky o 360° nesplnily cíl. Vpravo vychází průhyb nohy 10,018 mm proti mezi 10 mm. | U 180° doprava zvýšení tempa na 110 % snížilo odchylku na 19,1 mm. Pořád zbývá 25,09 % času na mezi. Složená otočka nebyla testována. |
| Schody s opěrami | Levý loket vyžaduje 123,38 % při 150 mm a 115,33 % při 180 mm už bez dynamiky. | Původní dráhy jen k rozboru. Posun bodu opory o 40 mm k loktům snižuje statické maximum na 84,30 % a 84,65 %. Je nutná nová opěrka, úprava zábradlí a kontrola dosahu, kolizí a dynamiky. |
| Přelez přes koleno | Statické maximum při 210 mm je 74,6 %. Za 40 s dosahuje regulátor meze alespoň jedné osy po 1,39 % času. | Nejmenší odstup při přehrání R17 je 1,64 mm při nejistotě ±2 mm. Při 205 mm byl v původní kontrole zjištěn průnik 1,32 mm. Dokončení pohybu nedokládá volný průchod. |
| Sed, tanec, vstávání a pád | Ve zkoušeném sedu a tanci jsou pohony v mezi modelu. U vstávání jsou k dispozici jen čtyři polohy. Rázy při pádu vycházejí rizikově pro stehna a předklon hlavy. | Vyzkoušet přechody, únavu a kontakty. Pro pády je zapotřebí jemnější model a měření. |

### Co znamená hmotnost břemene

Zkoušky s přidanou hmotností na paži ověřují tělo. Pro sevření bez tvarového zachycení se počítá moment jedné čelisti jako `m × g × 0,045 / (2 × μ × počet rukou)`. Při μ = 0,5 a pracovní mezi XL330 0,104 N·m je statický odhad 236 g na jednu nebo 471 g na obě ruce před rezervou. Při součiniteli bezpečnosti 1,5 jde o 157 a 314 g. Tato čísla nezahrnují vyklouznutí při rázu, pružnost, nesouměrné rozdělení mezi ruce ani oteplení. Vyšší hmotnosti vyžadují ověřené tvarové zachycení a samostatnou kontrolu těla. U tří neúspěšných těžkých zdvihů se tělo vychýlilo ještě před začátkem pohybu.

### Co znamená využití materiálu

U obou stehen a pravého předloktí překročila mez konzervativní obálka nezávislých maxim. U 14 průběhů s časově souběžnými silami vyšlo nejvýše 87,27 % na pravém stehně. Tyto průběhy nepokrývají všechny pokusy. Zvýšení výplně v pásu kolem kritického řezu na 80 % nestačilo pro obálku stehen. Výchozí rámy proto zůstávají bez této úpravy. Ověřit zkouškou se skutečnými vrstvami, šrouby, vložkami a oporami. Zkontrolovat zejména předloktí při jednostranném zdvihu. U 11 dalších plastových součástí chybí podklady k ověření. Podrobnosti jsou v [rozboru pevnosti](PEVNOST.md).

Pro oba prsty vznikly nové projekty 3MF pro podélný tisk v rovině vrstev. Blokovací moment 0,52 N·m dává v tomto směru 60,3 % meze proti 160,8 % u rizikové svislé varianty. Archivní orientace nebyla potvrzena. Před zkouškou na robotu prověřit orientaci v náhledu vrstev, uložení os a zatížit vytištěný vzorek mimo stroj.

## Reprodukce

Příkazy se spouštějí v kořeni repozitáře. Pro sestavení z uložených dat stačí Python 3. Pro nový výpočet je potřeba Node.js s Playwrightem a Chromiem, MuJoCo 4.0.1, NumPy, SciPy a Shapely 2.1 nebo novější. Pracovní soubory ukládat mimo repozitář.

```sh
node kontrola/export_r17.js /tmp/trasy.json
python -X utf8 kontrola/audit_serv.py /tmp/trasy.json --sily /tmp/sily-r17
python -X utf8 kontrola/audit_plastu.py --sily /tmp/sily-r17 --prsty
python -I zdroj/audit/sestav.py
python -I zdroj/emil-eta/sestav.py
node testy/t_audit.js
python -X utf8 testy/t_audit_plastu.py
node testy/t_proudy_stranka.js
bash .github/kontrola.sh
```

Oba prohlížečové skripty přijímají po cestě k souboru také cestu k místnímu Chromiu. Při změně geometrie nebo výchozího pohybu je nutné zopakovat přepočet. Samostatný historický generátor proudů pracuje s R16. Pro R17 používat sestavení z této složky.

- `serva.json` obsahuje 83 případů, z toho 32 zdvihů. Zdrojové listy a omezení jsou součástí dat. Moment po omezení regulátorem je skutečně dodaný moment v modelu. Požadavek regulátoru před omezením může být vyšší.
- `synchronni-momenty.json.gz` obsahuje dynamické záznamy 40 a 190 s v krocích 10 ms. Přepočet pohonů používá krok 1 ms. Proudy jsou odhady. Graf pod výsledky náleží právě zvolenému pohybu v přehrávači, výběr případu v tabulce slouží ke srovnání.
- `korekce.json` obsahuje pokusné povely pro simulaci. Neposílat přímo do serv.
- `plasty.json` odděluje mezní obálku, souběžné reakce, průhyby a mimořádné rázy. Nad mezí je výpočet, ze kterého nelze sám o sobě usoudit na skutečný lom.
- U modelu ETA V3.1 lze v záložce Zatížení ověřit příspěvek nesené koule k momentu a přejít na kritickou polohu. Pro celkovou nosnost chybějí hmotnosti ramen, převody táhel a měření spojů.
