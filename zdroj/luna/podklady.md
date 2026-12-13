# Luna • původ hodnot modelu

Stav k 13. 12. 2026. Výchozí předlohou je **XGO-lite2 s Raspberry Pi CM4 a chapadlem**. Program Luny uvádí profil `xgolite`. Shodu konkrétního robota včetně dodatečných čidel a jejich držáků je třeba ověřit měřením.

## Katalogové údaje

[Parametry ELECFREAKS pro CM4 XGO-lite2](https://wiki.elecfreaks.com/en/pico/cm4-xgo-robot-kit/product-parameters/xgo-lite-v2-product-parameters/) a [srovnání verzí](https://wiki.elecfreaks.com/en/pico/cm4-xgo-robot-kit/product-introduction/xgo2-specifications-per-model/) uvádějí hmotnost sestavy 575 g, standardní postoj 250 × 145 × 170 mm a servo s údajem 2,3 kgf·cm při 6 V. Převod dává 2,3 × 9,80665 × 0,01 = 0,225553 N·m. Simulátor začíná s porovnávací hodnotou 0,226 N·m. Katalog nedokládá trvalý pracovní moment ani časovou a teplotní rezervu při daném zatížení.

## Rozměry z CAD

[Dokumentace XGO2](https://wiki.elecfreaks.com/en/pico/cm4-xgo-robot-kit/xgo2-overview/) a [její zdroj v GitHubu](https://github.com/elecfreaks/learn.elecfreaks.com/blob/main/i18n/en/docusaurus-plugin-content-docs/current/pico/cm4-xgo-robot-kit/xgo2-overview.md) odkazují na [sestavu XGO-lite2](https://drive.google.com/drive/folders/1m7UkYkFK1r1mkiaNGKb9vu-NmsO1vhvu?usp=share_link). Soubor `XGO-lite2.STEP` ve formátu AP203 má v hlavičce datum 22. 12. 2022, velikost 83 004 498 bajtů a SHA-256 `c7afa4231ae7194a4712d0fd710c0da18b66ce4b616a9807b594c61b1dc039e6`. Při změně otisku je potřeba hodnoty přeměřit.

| Veličina | mm | Jak byla zjištěna |
|---|---:|---|
| Podélná rozteč kyčlí | 133,90 | Vzdálenost příčných os kývání přední a zadní nohy |
| Příčná rozteč os vyklopení | 45,00 | Rozdíl souřadnic podélných os pohonů na hrudi |
| Odsazení roviny jedné nohy | 28,55 | Od podélné osy vyklopení ke středu tlapky v základní póze |
| Délka stehna | 54,90 | Osa kývání k ose kolena |
| Délka holeně | 66,816 | Osa kolena ke středu dolního oblouku tlapky |
| Poloměr dotykového oblouku | 9,00 | Spodní kruhové hrany č. 120270 a 849616 v STEP |
| Výška os nad zemí | 88,83 | Póza uložená v STEP, v modelu zaokrouhleno na 89 |
| Poloha předku složených čelistí | 109,54 | Vpředu od středu trupu, asi 42,6 mm před přední osou |

### Opakování měření

1. Slož transformace `ITEM_DEFINED_TRANSFORMATION` po stromu sestavy od kořene č. 513402. Převeď souřadnice STEP v mm do os simulátoru s počátkem uprostřed mezi kyčlemi. Platí `x = 132.63824 − X` dopředu, `y = Z − 86.81436` doleva a `z = Y − 57.92922` nahoru.
2. V soustavě simulátoru odečti osy unašečů `0009-main-20210714` a jejich zrcadlené protějšky. V podélném řezu přední nohou leží kyčel v (66,950, 0), koleno v (23,688, −33,800) a střed kontaktního oblouku v (72,117, −79,833) mm. Euklidovské vzdálenosti v tomto řezu dávají délky článků. U zadního páru jsou body posunuty o 133,90 mm dozadu. Všechna kolena směřují dozadu.
3. Zkontroluj vůči triangulaci celé sestavy. Nezávislé načtení přes CadQuery a Open CASCADE dalo nejnižší povrch tlapek v z = −88,833 mm a obálku přibližně 232,0 × 142,9 × 171,9 mm v uložené póze. Velikost obálky se mění s polohou nohou a ramene.

## Meze výsledku

Geometrie pochází z referenční sestavy. Těžiště, poloha nákladu, opory a průběh chůze jsou modelové. Kvazistatický výpočet s předepsanými došlapy nezahrnuje nárazy, setrvačnost, smyk ani odezvu firmwaru. Čísla neurčují bezpečnou výšku schodu. Před porovnáním s reálnou Lunou ji zvaž i s elektronikou a zaznamenej na rovině trajektorie tlapek, polohu ramene a změnu zatížení jednotlivých nohou.

## Kontrola povrchu

Nominální neutrální postoj modelu staví tlapku přímo pod kyčel v podélném směru. V CAD je střed o 5,167 mm více vpředu. Příčné odsazení je 28,55 mm od osy vyklopení. Přídavná zátěž působí v soustavě těla 45 mm před přední osou a 60 mm nad ní. Model pohybuje tlapkami po jedné, střídá levou přední, pravou zadní, pravou přední a levou zadní. Rozkládá svislé reakce na tři nebo čtyři opory, při ztrátě stability používá mezní odhad na nejbližším okraji. Moment je velikost projekce vektorového součinu ramene a reakce podlahy na osu daného kloubu. Na odlehčené noze vyjde nulová složka od země, i když skutečné servo ještě hýbe nohou.

Kontrola používá svislý řez trupu a hlavy, nohu s obálkou tloušťky přibližně 8 mm a oblouk tlapky R9. Spojnice kolena a kotníku samotná u sestupné hrany nestačí. Dolní obrys je aproximovaný zalomením podle řezů ze STEP. Při nominální délce jsou body os lomené obálky ve směrech U podél holeně a V kolmo (8 / −18), (27,1 / −12,6) a (38,4 / −8,4) mm. Kontroly zahrnují polohy, kde referenční triangulace procházela koncem 20mm překážky. Nejde o přesné kolize všech sítí CAD. Nejsou ověřeny střety mezi nohama, vyčnívající příslušenství, nosnost podkladu ani dorazy a proudové limity pohonů. Zobrazené maximum vztáhni k celé požadované dráze včetně případných nedosažitelných poloh.
