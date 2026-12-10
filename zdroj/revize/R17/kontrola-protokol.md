# Plná kontrola revize R17 – PROŠLO

Úprava `44136fa355b3` · 1141 poloh přelezu 21 cm · 542 s výpočtu

## Úprava

Žádná – výchozí pohyb a geometrie R17.

## Kontroly

| Kontrola | Výsledek | Hodnota |
|---|---|---|
| Rovnováha ve všech polohách (tření 0,5 / 0,4 / 0,3) | ✅ | bez rovnováhy 0 / 0 / 0 z 1141 |
| Nejvyšší využití serva ≤ 85 % | ✅ | 74.6 % (Kyčel · předozadní pohyb · P, 166.2 s) |
| Mezera mezi díly ≥ 9 mm | ✅ | 9.58 mm (49.5 s) |
| Odstup od podlahy a schodu ≥ 3 mm | ✅ | 3.10 mm (77.8 s) |
| Opory zůstávají na místě (≤ 0.5 mm) | ✅ | 0.000 mm |
| Dynamická simulace doběhne (nominální) | ✅ | odchylka na konci 7.7 mm |
| Schod o ±5 mm jiný (205 a 215 mm) – dynamika doběhne | ✅ | 205 mm: OK, 215 mm: OK |

## Srovnání s R16

| | R16 | R17 |
|---|---|---|
| Nejvyšší využití serva (tření 0,5) | 70.3 % | 74.6 % |
| Nejmenší mezera mezi díly | 9.51 mm | 9.58 mm |
| Polohy s mezerou pod 10 mm | 7 | 19 |
| Nejmenší odstup od schodu | 3.40 mm | 3.10 mm |
| Největší posun trupu oproti výchozímu pohybu R17 | 0 mm | 0.0 mm |

## Doladění volných končetin

Nebylo potřeba.

## Dynamická simulace

| Varianta | Doběhne | Odchylka na konci | Špička momentu |
|---|---|---|---|
| nominal | ✅ | 7.7 mm | 100 % (Rameno · předozadní pohyb · P), na mezi 0.3 % času |
| schod 205 mm | ✅ | 9.6 mm | 100 % (Rameno · předozadní pohyb · P), na mezi 1.1 % času |
| schod 215 mm | ✅ | 10.6 mm | 100 % (Rameno · předozadní pohyb · P), na mezi 0.6 % času |
| tření 0,35 | ✅ | 7.2 mm | 100 % (Rameno · předozadní pohyb · P), na mezi 0.4 % času |
| hmotnost +10 % | ✅ | 8.0 mm | 100 % (Rameno · předozadní pohyb · P), na mezi 1.3 % času |
| o 5 mm blíž | ✅ | 11.8 mm | 100 % (Rameno · předozadní pohyb · P), na mezi 0.3 % času |
| serva 85 % | ✅ | 7.8 mm | 100 % (Loket · P), na mezi 2.2 % času |
| schod 202 mm | ✅ | 15.6 mm | 100 % (Rameno · předozadní pohyb · L), na mezi 3.0 % času |
| schod 218 mm | ✅ | 4.9 mm | 100 % (Loket · P), na mezi 1.3 % času |

## Robustnost (rezerva těžiště a předzatížení opor)

Slabé místo = rezerva těžiště pod 15 mm nebo opora, bez které by robot nestál, nese méně než 5 N.

| | R16 | R17 |
|---|---|---|
| Slabých poloh | 211 | 129 |
| Nejmenší rezerva těžiště | 5.6 mm | 7.6 mm |
| Nejmenší zatížení nezbytné opory | 0.8 N | 1.5 N |

- 23.0–25.0 s: rezerva 24.0 mm, nejslabší nezbytná opora P dlaň 3.1 N
- 35.3–39.8 s: rezerva 22.3 mm, nejslabší nezbytná opora P dlaň 2.9 N
- 41.5–44.2 s: rezerva 14.2 mm, nejslabší nezbytná opora L dlaň 1.5 N
- 49.0–54.3 s: rezerva 7.6 mm, nejslabší nezbytná opora L dlaň 2.9 N
- 82.3–86.8 s: rezerva 8.8 mm, nejslabší nezbytná opora P dlaň 2.7 N
- 91.2–92.2 s: rezerva 8.5 mm, nejslabší nezbytná opora L dlaň 3.7 N
- 95.8–98.3 s: rezerva 14.8 mm, nejslabší nezbytná opora P dlaň 3.4 N

## Nejbližší dvojice dílů (každá 3. poloha)

| Dvojice | Minimum | Čas |
|---|---|---|
| levá kyčel (otočný díl) × levé stehno | 9.58 mm | 49.5 s |
| pravé chodidlo × pravá holeň – návlek | 9.69 mm | 131.5 s |
| trup × pravé stehno | 9.89 mm | 168.0 s |
| levé chodidlo × levá holeň – návlek | 9.92 mm | 134.0 s |
| levá holeň × levé stehno – kryt | 10.07 mm | 166.5 s |
| trup × levé stehno | 10.16 mm | 156.0 s |
| levá kyčel (otočný díl) × pravá kyčel (otočný díl) | 10.22 mm | 52.5 s |
| pravé chodidlo × pravá kyčel | 10.39 mm | 117.0 s |
| pravá holeň × pravé stehno – kryt | 10.41 mm | 166.5 s |
| levé stehno × levé chodidlo | 10.55 mm | 34.0 s |

## Posunutá serva × vlastní rám a sousední články

Srovnání s geometrií výchozí R17 po jednotlivých dílech. Dotyk nebo přiblížení pod 2 mm, které předtím nebylo, je varování.

| Díl | Proti | Kde | Teď | Předtím | Stav |
|---|---|---|---|---|---|

Mezery v simulovaném pohybu: díly 9.7 mm, schod -1.3 mm (informativní).

## Co tato kontrola nedělá

- Pohyb se přizpůsobí nové geometrii a doladí se jen švih volných končetin; trup ani rozložení sil se znovu neoptimalizují.
- Rámy a vidlice v modelu se nepřekreslují – posouvá se servo a osa. Střet posunutého serva s vlastním rámem a sousedními články se jen hlásí jako varování; dokreslené úchyty v sítích dílů nejsou.
- Chůze, sed a další pohyby se v této kontrole nepočítají (přepočítá je simulátor v prohlížeči).
- Dynamika je předkorigovaná podle statiky (jako u R13); bez předkorekce přelez nedoběhne. Krátké špičky na mezi serva má i výchozí R17.
- Zkoušky jiné výšky schodu počítají s tím, že robot výšku změří přesně a od 30. s přelez přizpůsobí (chyba měření ±2 mm toleranci zužuje; doladění švihu se u nich neopakuje).
- Robot se v simulaci řídí jen předem spočítanými povely bez zpětné vazby (bez IMU); skutečný robot s vyvažováním bude robustnější, bez něj méně.
- Fyzicky nic neověřeno.
