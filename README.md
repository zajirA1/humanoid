# Humanoid – simulátor robota Emil H22

Soukromý prohlížeč a simulátor humanoida Emil H22. Přehrávání a interaktivní odhady běží v prohlížeči. Výsledky fyzikálních rozborů jsou předpočítané. Server po přihlášení
vydá jeden soubor. Běží na Hetzner Webhostingu (bez SSH), cílová adresa `robot.caribhaus.com`.

Číslování: **aplikace** a **revize robota** zvlášť. Aktuálně aplikace **0.24.1 · H22 R17** (opravy z auditu 22. 12. 2026: dialog Mezery dílů u přelezu R17, české názvy dílů, opakované otevírání podstránek R21–R23 bez nového stahování; `zdroj/revize/mezery_r17.py`) a model ETA V3.1. Výsledky revizí R21–R23 jsou samostatné záložky (`?model=r21|r22|r23`). [Audit serv, výtisků a zkušební úpravy R18](zdroj/audit/README.md) zahrnují výsledky, omezení a postup sestavení. Geometrie R17 a návrhy R18 čekají na ověření prototypem.

Historie aplikace 0.10.0 · robot H22 R16 (R15 + ramena předozadně posunutá o 26,5 mm dovnitř k trupu). 0.8: **rám se sám přizpůsobí posunu serva** (`kontrola/ram.py`, v prohlížeči `r14RamDeform`, i v kontrole a exportu 3MF) – u R16 tím zmizel průnik serva do rámu trupu. 0.7: rozpis mezer po dílech a kontrola posunutých serv vůči vlastnímu rámu (`kontrola/rozpis.py`, jen varování), směr posunu ven/dovnitř v panelu, export 3MF s posunutými servy a visícími díly, seznam přepočtů i z GitHubu; 0.6 = R16; 0.5 (audit: výška schodu v modelu, historie revizí, zpět/vpřed a uložení úprav, oznámení, úchyty v 3MF, lehčí stránka – data Konda až při otevření, mobil); dříve 0.4 (stránka převedená na R15, číslo verze v záhlaví), 0.3 (přepočet úpravy v GitHubu), 0.2 · robot H22 R15 (přelez schodu 21 cm s vyrovnanějšími oporami a přizpůsobením výšce; vychází z R13) + R14 (úprava kloubů v modelu).

| Složka | Co v ní je |
|---|---|
| `web/` | soubory pro nasazení: přihlášení (`index.php`), simulátor (`app/emil-h22.html`), zákazy |
| `zdroj/uprava-kloubu/` | zdroj úpravy kloubů (R14): výpočetní jádro, ovládání, data a skript, který je vloží do stránky |
| `zdroj/r15/` | převod stránky na R15: hotový pohyb, statika, dynamika, oddíl R15 a texty |
| `zdroj/revize/` | nástroj Nová revize (`nova_revize.py`) a podklady revizí vzniklých z úprav kloubů (`R16/`, …) |
| `vypocty/` | Python skripty, kterými vznikl přelez R13 (hledání pohybu, statika, mezery, dynamika, testy) |
| `testy/` | kontrola výpočtu sil proti referenci a testy stránky v prohlížeči |
| `kontrola/` | automatická kontrola úpravy kloubů (data, přizpůsobení v Node, statika, mezery FCL, dynamika MuJoCo) |
| `upravy/` | uložené úpravy kloubů ke kontrole |
| `docs/NASAZENI.md` | jak se nasazuje, co nastavit na Hetzneru a v DNS, token pro přepočet |

Velké soubory (3MF, výsledky simulací, mezivýsledky) jsou na IDrive e2 v `ai-projekty/Humanoid/`.

## Předávání mezi Claudem a GPT

Pravidla v `CLAUDE.md` / `AGENTS.md`. Platný stav projektu: e2 `ai-projekty/Humanoid/AKTUALNI_STAV.md`, předání v `Humanoid/K_PREVZETI/`.

## Nasazení

Ručně z GitHubu: **Actions → Nasazení na Hetzner → Run workflow**, nejdřív `zkouska`, pak `nasazeni`.
Nic se nenasazuje samo. Podrobně v [docs/NASAZENI.md](docs/NASAZENI.md).

## Přepočet úpravy kloubů

`python3 -I kontrola/prepocet.py upravy/<soubor>.json <výstup> [--rychle]` – totéž běží ve workflow *Přepočet úpravy*.
Knihovny: `numpy scipy python-fcl mujoco`, Node 18+.

## Nová revize z úpravy

V simulátoru úprava → *Odeslat k přepočtu* → když plná kontrola projde: **Actions → Nová revize → Run workflow** s označením přepočtu.
Vznikne commit s novou revizí (posunutá serva, dokreslené úchyty, verze aplikace +0,1). Na server až přes *Nasazení na Hetzner*.

## Proudy pohonů R16

Panel pod přehrávačem přepočítává synchronní momenty na proud 24 motorů. U chůze dopočítává zrychlení těžišť a reakce podlahy, u samostatného schodu přehrává záznam MuJoCo při 100 Hz. Pro reprodukci po sestavení přehrávače a inspektoru spusť `python3 -I zdroj/proudy/sestav.py`. Záznamy jsou v `zdroj/revize/R16/synchronni-momenty.json.gz`. Vytváří je `python3 -I kontrola/synchronni_momenty.py zdroj/revize/R16/synchronni-momenty.json.gz` se stejnou verzí MuJoCo jako původní přelez. Převod momentu a práci s chybějící oporou ověřuje `node testy/t_proudy.js`. Prohlížečový test spustíš příkazem `node testy/t_proudy_stranka.js` s nainstalovaným Playwrightem a Chromiem.

## Kontrola

```
bash .github/kontrola.sh     hesla v repozitáři, PHP, výpočet sil proti referenci (1141 poloh)
```

## Známá omezení

- Simulátor je soubor HTML o 11,6 MB (zabalený 3,4 MB) + `web/app/kondo-data.json` (3,7 MB, stahuje se přes `index.php?data=kondo` až při otevření prohlížeče Konda). Sestavuje se ze stránky R13 dvěma skripty (`zdroj/r15/stranka_r15.py`,
  `zdroj/uprava-kloubu/build_r14.py`, postup v `CLAUDE.md`); rozdělení na kód a data zatím není hotové.
- Rozpis mezer po jednotlivých dílech (dialog Mezery dílů) a podrobná zpráva R13 jsou z R13; R15 se liší jen ve fázi 3 a souhrnné hodnoty R15 jsou v oddílu R15.
- Skripty ve `vypocty/` (původní hledání pohybu R13) mají cesty natvrdo (`/home/claude/sim`, `/home/claude/work`) a potřebují data
  vytěžená z původní stránky a mezivýsledky z e2. Jsou uložené kvůli dohledatelnosti, ne jako hotový nástroj.

## Luna • chůze a momenty

Za stejným přihlášením je vedle H22 a ETA třetí volba [Luna](https://robot.caribhaus.com/?model=luna). Má vlastní číslování 1.0, revize H22 a ETA se nemění. Obsahuje pět profilů terénu, přenos váhy, 12 momentů, graf, porovnání výšek a export CSV. [Geometrie, kalibrace a zdroje](zdroj/luna/podklady.md) odlišují referenční CAD a katalogové parametry od veličin konkrétního stroje. Jde o offline kvazistatiku. Simulace nepředává povely do Luny.

Zdroj je v `zdroj/luna/`. Po změně spusť `python3 -I zdroj/luna/sestav.py` a ulož i výsledný `web/app/luna.html`. Součástí `bash .github/kontrola.sh` je kontrola shody sestavení a `node testy/t_luna.js`. Interaktivní zkoušku v dočasné kopii spouští `python3 -I testy/t_luna_web.py` s PHP, Playwright a Chromium (cesta přes proměnnou `CHROMIUM`). Test používá dočasnou relaci bez produkčních údajů. Při vydání se porovnávají všechny tři přihlášené stránky i zamítnutí přímého přístupu k souboru Luny.
