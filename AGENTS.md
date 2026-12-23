# Humanoid – pokyny pro agenty (GPT / Codex)

Stejná pravidla jako `CLAUDE.md` (ten je hlavní; při rozdílu platí přísnější).

Soukromý simulátor humanoida Emil H22 (majitel Jiří, komunikuje česky; texty, komentáře a commity česky).
Hetzner Webhosting M bez SSH: na serveru jen statické soubory a PHP, všechny výpočty běží v prohlížeči.

## Pravidla, která platí vždy

- **Nic se nenasazuje bez výslovného pokynu majitele.** Nasazení je jen ruční workflow *Nasazení na Hetzner*,
  spouští ho majitel (v GitHubu, nebo v simulátoru: panel Úprava kloubů → Vydání; `api.php` pustí ostré nasazení jen po prošlé
  zkoušce téhož commitu, workflow pak web živě ověří); výchozí režim `zkouska` nic nenahrává. Tlačítko Nová revize u prošlého
  přepočtu v aplikaci je také pokyn majitele.
- **Hesla nikdy do Gitu.** `web/soukrome/tajne.php` vzniká až ve workflow ze secretu `ROBOT_HESLO`.
- Web je soukromý: heslo, `noindex`, `robots.txt` se zákazem. Tuto ochranu neoslabovat.
- Humanoid obsahem nesouvisí s Kliphausem ani Caribhausem. Nesahat na jejich složky, DNS ani kořenový `.htaccess`.
- `web/` = přesně stav serveru. Verze aplikace a revize robota se číslují zvlášť.
- U výsledků simulace vždy uvést, co je ověřené a co odhad (mezery ±2 mm, pohyb jen přizpůsobený, ne doladěný).

## Předávání GPT ↔ Claude (stejně jako u ostatních projektů)

Na projektu pracuje střídavě Claude i GPT. Platí společná pravidla `ai-projekty/_spolecne/GPT/2026-11-05/PRAVIDLA_PREDAVANI_v1.md`
(IDrive e2, bucket `ai-projekty`, region `Frankfurt-2`). Pro Humanoid:

- **e2 prefix `Humanoid/`** · platný přehled `Humanoid/AKTUALNI_STAV.md` · předání `Humanoid/K_PREVZETI/`
  (`RRRR-MM-DD_HHMM_Claude_<tema>_predani-pro-GPT.md`, `…_GPT_<tema>_predani-pro-Claude.md`, neměnná) ·
  větší výstupy `Humanoid/Claude/RRRR-MM-DD/`, `Humanoid/GPT/RRRR-MM-DD/` · revize robota `Humanoid/revize/H22/R<N>/` ·
  archiv souhrnu `Humanoid/archiv/AKTUALNI_STAV_v<N>_RRRR-MM-DD_HHMMSS_<autor>.md`.
- **Kód = tento repozitář**, větev `main`. ZIP na e2 je historický podklad, ne zdroj nasazení.
- **Začátek práce:** přečíst `AKTUALNI_STAV.md`, README na e2 a všechna nepřevzatá předání druhého autora; porovnat
  s GitHubem (HEAD, běhy Kontrola a Nasazení).
- **Konec práce:** commit + push, nové předání v osmi bodech (pravidla kap. 3) a aktualizace `AKTUALNI_STAV.md`
  (předchozí verzi nejdřív přesně uložit do `archiv/`), oboje po zápisu přečíst a ověřit.
- U nasazení vždy odděleně: kontrola kódu, zkouška, ostré nasazení, živé ověření (pravidla kap. 5).
- Do repozitáře, e2 ani chatu nepatří hesla, tokeny ani podepsané odkazy.

## Sestavení stránky

`python3 -I zdroj/r15/stranka_r15.py <vstupní R13.html> /tmp/r15.html` (pohyb, statika, dynamika a texty R15; obnoví i `zdroj/uprava-kloubu/r14page.json`),
pak `python3 -I zdroj/uprava-kloubu/build_r14.py /tmp/r15.html web/app/emil-h22.html`. Vstupní R13 je na e2 v `ai-projekty/Humanoid/revize/H22/R13/`.
Po změně výchozího pohybu: `python3 -I kontrola/prepocet.py <{}> <výstup> --vychozi`, `pohyb.json` z výstupu do `zdroj/r15/pohyb-R15.json`,
`python3 -I zdroj/r15/dynamika.py zdroj/r15/pohyb-R15.json zdroj/r15/dynamika-R15.json`, pak obě sestavení. Verze aplikace je v `stranka_r15.py` (`VERZE_APLIKACE`).
`build_r14.py` nanáší i opravy z auditu (`zdroj/uprava-kloubu/audit_upravy.py`: načítání, mobil, přiblížení dvěma prsty, výška schodu, karta Mezery,
export 3MF s úchyty) a vyjme data Konda do `web/app/kondo-data.json` (servíruje `index.php?data=kondo` po přihlášení; patří do nasazení).

## Aplikace 0.9 pro R16

Repozitář obsahuje sestavené `web/app/emil-h22.html`. Pro reprodukci vezmi vstupní stránku R16 z commitu `0a19b1c` a spusť `python3 -I zdroj/aplikace09/sestav.py /tmp/r16-08.html zdroj/revize/R16/tempo-schodu.json web/app/emil-h22.html`. Potom aplikuj inspektor příkazem `python3 -I zdroj/dily/patch.py web/app/emil-h22.html`. Povelové časy a záznam fyzikální simulace vznikají v `kontrola/tempo_schodu.py`. Měřítko přehrávače mění pouze rychlost prohlížení.

Tiskový katalog patří jen k výchozí geometrii R16. Sestavuje se z vydané stránky a modelu nástrojem `zdroj/tisk/generuj.py`; v produkci ho po přihlášení vydává `index.php`. Konkrétní meze kolizí, odchylky a dokončení jednotlivých profilů jsou v `zdroj/revize/R16/tempo-schodu.json`.

## Pevnost nosných dílů

Plán přepracování po etapách (0–8) je v oddílu Pevnost na stránce (`zdroj/pevnost/sestav.py`, data `zdroj/pevnost/etapy.json`, `audit-R16.json`)
a kritéria v `kontrola/pevnost/kriteria.py` (PETG 40/15 MPa; provoz 1,5× simulace s rezervou 3, mezní stav blokovací moment s rezervou 1,5;
tuhost 0,5 mm / 0,5°; tisk stěny ≥ 3 mm). Audit R16: `vypocty/pevnost-2026-12-07`. Tištěné rámy R16 nevyhovují – jen na zkoušku sestavení.
Úchopové nástavce se ruší (ruka bere přímo). Po každé etapě nasadit (pokyn majitele 8. 12. 2026).
Pravidla mezer pro nové rámy (od etapy 4): nový materiál ≥ 2 mm od dílů sousedních článků, ≥ 10 mm od nesousedních článků a krytů
(návrh s rezervou 0,5 mm, `prostor.ODSTUP_BLIZKE/ODSTUP_DALEKE`), ≥ 0,5 mm od vlastních dílů, ≥ 3 mm nad podlahou (přelez 3,5 mm od podlahy i schodu);
polohy = všechny čisté pohyby stránky + klíčové polohy vstávání a zvedání rukama (bez `schody-150/180`, `chuze-r6/r7`, ty kolidují už v R16).
Přesná kontrola sítí: `kontrola/pevnost/mezery_nove.py` (`--pohyb prelez|vse`, `--sousedni`, `--vlastni` = vůle a průnik s vlastními servy,
šrouby a kryty – FCL vzdálenost dotyk od průniku nerozliší, proto i objem průniku). Ořez `orez_presny.py <článek> [--sousedni|--vlastni]`.
Vlastní díly se do volného prostoru berou plně (`prostor.vlastni_plne`), ne jen body povrchu – jinak rám doroste dovnitř serva (etapa 6).
Rámy roste `kontrola/pevnost/ram_rust.py <článek>` (STL `web/app/tisk/pevnost/ram-LL-l|p-etapaN.stl`, krk a hlava `ram-00|01-etapaN.stl` bez
zrcadla; výsledky `zdroj/pevnost/ukoly/ramy.json`), trup `trup_skrin.py navrh|mkp` + `trup_skrin_vystup.py`
(uzavřená skříň: korpus + 2 desky). Dlouhé výpočty jsou navazovatelné (`--pokracuj`). Hmotnost: strop +20 % (8. 12.) nahradilo rozhodnutí majitele 10. 12. 2026 – rozhodne simulace všech úkolů
se stávajícími servy, hmotnost se jen vykazuje (`kriteria.MEZE['hmotnost_strop'] = False`).
Celý robot (etapa 7): `kontrola/pevnost/hmotnosti.py` (LINKS + rozdíl tisku rámů → `zdroj/pevnost/ukoly/hmotnosti.json`), `obalka.py` (úkoly těžšího
robota v MuJoCo vč. doladěného přelezu a břemene 1,5 kg → `obalka-etapa7.json`; `ram_rust.zatizeni_etapa7()` ji při importu promítne do zatížení rámů, každá
složka nejméně jako v etapě 1), `overeni.py` (MKP všech rámů z tiskových STL, jemná síť → `overeni.json`, poddajnost D do `poddajnost.json`, `--ramy` i do `ramy.json`; když tetgen
STL nesíťuje, vyčistí ho manifold3d `simplify`, teprve pak nouzově voxely – ty v ostrých koutech napětí podceňují; tetgen `-Y` dává slivery, nepoužívat), `retezec.py
dynamika|pruhyb` (průhyb dlaně a chodidla z poddajnosti × sil v kloubech), `poddajne.py` (MuJoCo s pružnými rámy nohou, předkorekce průhybu −J⁺·průhyb).
**Od 10. 12. 2026 `mkp.Uloha.prave_strany` klade jednotkovou sílu do bodu `stred` (osa dalšího kloubu) a moment čistý** – dřív síla působila v těžišti uzlů
úchytu a moment nesl vedlejší sílu (zkreslené napětí i poddajnost); rámy etap 3–6 jsou v etapě 7 přepočítané a nevyhovující dorostlé (STL „etapa7“).
Přelez těžšího robota: `prelez_tezsi.py ladeni|simulace|puvodni` + `prelez_ladeni.js` (posun pánve v uzlech, opory drží retarget, společně schod 205/210/215 mm;
uzly, statika a simulace v `prelez-ladeni.json`, zvolené tempo 40 s). Mez řetězce v provozu (1,5× simulace): dlaň 3 mm, chodidlo 10 mm (nohy – rozhodnutí
majitele 10. 12.: mez zvednout a průhyb předkorigovat v pohybu). Paže (rozhodnutí majitele 10. 12.): dorůst do pevnosti a do řetězce dlaně 3 mm,
tuhost dílu jen vykazovat – `ram_rust.py --mez-posun/--mez-natoceni` dává meze dílu odvozené z řetězce, `--od-stl` začne z platného STL.
Růst nedává nový materiál do 1,6 mm od bodů zatížení (úchyt dalšího článku; `--do-uchytu` = dřívější chování). Tuhost úchytu v MKP
(posun, natočení, D) je od 10. 12. tuhý pohyb vážený objemem uzlů (`mkp.vyhodnot`) – se stejnými vahami ji určovaly husté shluky malých prvků.
Trup v etapě 7: `trup_overeni.py` (hotová skříň z STL, opravená MKP, zatížení z obálky etapy 7 přes `trup_skrin_mkp.zat_etapa7()` → `trup-skrin.json`
'overeni', dřívější v 'overeni_etapa6'; stavy nesou poddajnost D). `retezec.py pruhyb` z ní přičte podíl trupu: noha jen ve švihu (vůči vetknuté
stojné kyčli), paže vůči oběma kyčlím. `obalka.py --slouc <předchozí json>` bere větší hodnotu z obou běhů (špičky dopadů v chůzi se liší o desítky %).
Výpočet trupu potřebuje přes 4,5 GB paměti – nespouštět souběžně s jiným velkým výpočtem (kontrola mezer, MKP rámu), jinak ho zabije OOM;
`trup_overeni.py --pokracuj` převezme hotové stavy z mezivýsledků v /tmp/trup.
Zvednutí rukama bez nástavců (etapa 7, část 4): `zved_rukama.py pohyb|simulace|obalka|mezery` – pohyby `zdroj/pevnost/pohyby/zvedani-rukama-<40|80>[-tezke].json.gz`
z klíčových poloh etapy 2 (kyčle vedou ohyb, aby těžiště prázdného robota zůstalo nad chodidly; s předmětem nad 250 g lineárně, jinak se přetíží kyčel),
MuJoCo s konečnými hmotnostmi (`zved-rukama.json`; projde = bez pádu, náklon pod 5°, serva na mezi nejvýš 2 % času), úspěšné běhy do obálky
(`obalka`), přesná kontrola mezer obou drah (`mezery` = `mezery_nove.py --pohyb <název>`, i výška dílů nad podlahou). Do simulátoru ho dá R17.
Tiskový katalog nových rámů (část 5): `tisk_ramu.py` → projekty 3MF vedle STL ve `web/app/tisk/pevnost/` (OrcaSlicer / Anycubic Slicer Next, Kobra S1 Max,
nastavení z `web/app/tisk/emil/miska.3mf` + 5 obvodů, 40 % gyroid, podpěry stromové) a `tisk-ramu.json` (orientace, podpěry, pořadí montáže).
Směr vrstev = `smer_tisku` z MKP (díl ve sliceru neotáčet); `index.php?data=tisk-pevnost` vydává STL i 3MF podle `platne.txt`. Plátkování tu není (chybí slicer).

## Vydání R17 (etapa 8 pevnosti)

`kontrola/data` je od vydání R17 revize R17 (nové rámy z `web/app/tisk/pevnost/platne.txt`, skříň trupu = korpus s příznakem `zapeceno` + desky,
hmotnosti `zdroj/pevnost/ukoly/hmotnosti.json`, výchozí pohyb = doladěný přelez). R16 je archivovaná v `zdroj/revize/R16/data`; pevnostní nástroje
(`kontrola/pevnost/*`) počítají dál nad R16 (`import r16` nastaví `H22_DATA`, stejně jako `prepocet.py`, `tempo_schodu.py`, `rozpis.py` a `zdroj/r15/dynamika.py`).
Rám se `zapeceno` přetvoří jen o úpravu nad základ revize (`kontrola/ram.py`, v prohlížeči `r14RamRozdil` v `r14ui.js`).
Postup: `kontrola/pevnost/prelez_r17.py` (přelez R17, viz níže) → `zdroj/revize/revize_pevnost.py data --pohyb zdroj/pevnost/ukoly/prelez-r17-pohyb.json`
(geometrie a model R17 do `zdroj/revize/R17/data`) → `revize_pevnost.py kontrola` (plná kontrola,
srovnávací hodnoty) → `H22_DATA=zdroj/revize/R17/data python3 -I zdroj/r15/dynamika.py zdroj/revize/R17/pohyb.json zdroj/revize/R17/dynamika.json`,
`H22_DATA=… python3 -I kontrola/rozpis.py zdroj/revize/R17/rozpis.json --krok 2`, `H22_DATA=… python3 -I kontrola/tempo_schodu.py zdroj/revize/R17/tempo-schodu.json --revize R17 --procesy 2`
→ stránka: `zdroj/revize/stranka_r17.py` (na stránku R16 0.22: sítě R17 v bloku `r17Data` ve formátu readCAD, hmotnosti i `r10MassModels.r9`, přelez, statika,
mračna bodů, časování, oddíl `revR17` s R16 uvnitř) → `zdroj/revize/zved_r17.py` (pohyb Zvednutí v sestavě R17 = zvednutí rukama z etapy 7) →
`zdroj/pevnost/sestav.py` → `stranka_r17.py --data` (zkopíruje R17 do `kontrola/data`); aplikaci 0.24 nanáší `zdroj/audit/sestav.py` a opravy z auditu
22. 12. 2026 (aplikace 0.24.1) `zdroj/revize/mezery_r17.py` – dialog Mezery dílů u přelezu R17 (nejtěsnější dvojice z kontroly, nejbližší z `rozpis.json`,
okolí přelezu bez řádků pohybu R16), přečíslování krytů v datech dialogu po přidání desek skříně a české názvy dílů; `stranka_r17.py` ho volá sám. Katalog R16 (ověřené projekty a G-code) se ve workflow
Nasazení sestavuje proti `zdroj/revize/R16/data/model.json`.
Doladěný přelez z etapy 7 s novými rámy procházel schodem (FCL: holeň −12,9 mm, díly 1,2 mm – `zdroj/revize/R17/mezery-etapa7.json`); MuJoCo to nevidí
(kontaktní tvary jen chodidla, návleky a dlaně). Doladění pánve proto hlídá i mezery: `kontrola/pevnost/mezery_pole.py` (vzdálenostní pole skupin dílů,
mřížka 1 mm, 1000 bodů povrchu; proti FCL −0,6…+0,7 mm u dílů, 0…+1,1 mm od schodu; `H22_DATA=zdroj/revize/R17/data python3 -I kontrola/pevnost/mezery_pole.py <bin>`).
Přelez R17 = `kontrola/pevnost/prelez_r17.py` → `zdroj/pevnost/ukoly/prelez-r17-pohyb.json`: z uzlů etapy 7 nejdřív volné končetiny (`prelez_volne.py` –
postup automatické kontroly `kontrola/doladeni.py`, mezery z polí, cíl 10,5/4,5 mm, změna nejvýš 20°), pak posun pánve v oknech s mezerou pod cílem
(`prelez_ladeni.js` s `mezery_pole`, `cil_dily`, `cil_okoli` a **stropem statiky `j_strop` 0,70** – J nad max(0,70; výchozí J snímku) se silně trestá;
bez stropu ladění mezer zvedlo J v 288–420 na 0,90 a robot v MuJoCo padal při zvedání zadní nohy v 50–54 s). Okna a cíle jsou v `PRUCHODY` skriptu.
Celé ladění pánve přes všechna okna s mezerami (`prelez_tezsi.py ladeni --pole …`) se neosvědčilo (J 1,07, hodinu výpočtu).
Zkoušky skutečného tisku: `kontrola/pevnost/zkousky.py` → vzorky `web/app/tisk/pevnost/vzorek-*.stl|3mf` (ohyb XY a Z, kapsy serv) a `zkousky.json`
(zkušební závaží rámů a předpověď posunu z poddajnosti MKP); `index.php?data=tisk-pevnost` vydává i `vzorek-*` podle `platne.txt`.

## Nová revize z úpravy kloubů

Workflow *Nová revize* (`.github/workflows/nova-revize.yml`, vstup = označení prošlého plného přepočtu) spustí
`zdroj/revize/nova_revize.py`: posuny serv zapeče do `kontrola/data/model.json` (`zaklad`: d = posun osy a serva, E = posun visících dílů),
převezme přizpůsobený pohyb (`pohyb.json` z přepočtu), spustí plnou kontrolu s `--vychozi`, přestaví `web/app/emil-h22.html`
(posunutá serva, rám přizpůsobený posunu, oddíl revize nahoře, verze aplikace +0,1) a commitne do `main`. Podklady revize jsou
v `zdroj/revize/R<N>/` (vč. `rozpis.json`; do stránky ho vkládá `zdroj/revize/rozpis_stranka.py`). Po commitu spustí workflow Kontrola. Nic nenasazuje; kopii stránky na e2 `revize/H22/R<N>/` a předání dělá Claude/GPT. Smí ho spustit Claude/GPT
na pokyn majitele. Úpravy v panelu se k zapečeným posunům přičítají (`r14engine.mergeEdits`, `prizpusob.js`). **Rám se posunu serva přizpůsobí sám** – okolí pouzdra, páky a vidlice se posune se servem a plynule přejde do zbytku rámu; stejný výpočet v kontrole (`kontrola/ram.py`, volá ho `nacti_geometrii` i `rozpis.py`) a v prohlížeči (`r14ui.js` `r14RamDeform`, i export 3MF). Konstanty R0/R_MIN/K musí být v obou stejné (od 0.11 K = 3: stěna se stlačí nejvýš na polovinu). Odhad mezer v prohlížeči (mračna bodů) přetvoření rámu nezná. Stránka R15 se staví
ze zmrazených dat `zdroj/r15/data/`; další revize se nanášejí na hotovou stránku.

## Přepočet úpravy

Workflow *Přepočet úpravy* smí Claude/GPT spustit kdykoli (nic nenasazuje). Kontrola navíc dělá rozpis mezer po dílech a hlásí jako **varování** dotyky posunutého serva s vlastním rámem a sousedními články proti předchozí revizi (`kontrola/rozpis.py`, po jednotlivých dílech; meze verdiktu nemění). Meze verdiktu jsou v `kontrola/prepocet.py`
(`MEZE`, povinné varianty dynamiky `POVINNE` = nominál a schod 205/215 mm, `ROBUST`); měnit je jen na pokyn majitele.
Po změně výchozího pohybu (`kontrola/data/model.json`) přepočítat `vychozi*.json` (srovnávací hodnoty: `python3 -I kontrola/prepocet.py <prázdná úprava> <výstup> --vychozi`). `kontrola/r14engine.js` musí být shodný se `zdroj/uprava-kloubu/r14engine.js`.
Po změně `zdroj/uprava-kloubu/*` znovu sestavit `web/app/emil-h22.html`.

## Příkazy

```
bash .github/kontrola.sh      kontrola před commitem (stejná běží v GitHubu)
python3 -I kontrola/prepocet.py <úprava.json> <výstup> [--rychle]   plná kontrola úpravy kloubů
node testy/t_engine.js        výpočet sil v JS proti referenci z Pythonu (1141 poloh, shoda do 1e-4)
```

## Emil na vysavači ETA

Webová sekce je `https://robot.caribhaus.com/?model=emil`. Při každé nové verzi aktualizuj zdroj v `zdroj/emil-eta/`, přegeneruj stránku a dotčené soubory v tiskovém katalogu. Pro změnu geometrie prověř STL, projekt 3MF a souřadnice simulace. Převezmi vždy poslední vydanou geometrii z této větve.

Po ověření zdrojů ulož revizi do GitHubu, proveď zkoušku a nasazení na Hetzner postupem výše. Ověř stažení po přihlášení a shodu souborů s daným commitem. Kopii a předání pro GPT i Claude ulož do projektového e2 podle pravidel výše a v projektu Emil udrž odkaz na stejnou revizi. Do předání zaznamenej ověřené cíle a případné chybějící kroky.

## Úsporný režim pro Codex a Claude

- Při vývoji ověřuj změny průběžně lokálně. Malé související opravy pošli společně, až projdou cílené testy. Nespojuj nesouvisející nebo urgentní opravy.
- Před spuštěním Actions ověř stav pro konkrétní commit a událost. Pokud odpovídající kontrola běží, počkej. Úspěšnou kontrolu stejného rozsahu neopakuj ručně. Po chybě infrastruktury opakuj jen neúspěšné úlohy. Chybu kódu nejdřív oprav.
- Před sloučením zkontroluj poslední verzi, před vydáním vyžaduj úplné kontroly finálního commitu. Přeskočená nebo zrušená úloha nenahrazuje povinný test. Nepoužívej značky pro přeskočení CI kvůli úspoře minut.
- Seskup drobné změny do jednoho vydání. Zachovej výslovný souhlas s nasazením, zkoušku a kontrolu výsledku. Zkouška patří ke konkrétnímu commitu a cíli. Po změně je potřeba nová. Probíhající nasazení nikdy neruš kvůli novější kontrole.
- Kontrola se spouští pro PR a při pushi do `main`. Samostatnou pracovní větev ověř lokálně. Po automatickém commitu Nové revize vyčkej na její ručně vyvolanou Kontrolu, další nezadávej.
- Před commitem spusť `bash .github/kontrola.sh`. Zachovej kontrolu nové revize, zkoušku téhož commitu a následné ověření. Před opakováním náročného výpočtu porovnej vstupy, revizi a parametry. Nespouštěj duplicitní výpočty a neruš rozpracovanou revizi ani přepočet.
