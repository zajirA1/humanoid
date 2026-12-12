# H22 R18 · namáhání výtisků

Výpočet je podklad pro zkoušku prototypu. Neprokazuje nosnost hotového robota. Vychází z geometrie R17 a dvou nových tiskových projektů prstů z původního CAD. Zbývající rámy se geometricky nemění.

## Reprodukce

Z kořene repozitáře s prostředím podle `kontrola/audit_serv.py`, NumPy a Shapely 2.1 nebo novějším. Pro porovnatelnost použít čistý pracovní adresář mimo sledované soubory. Časové řady různých běhů nelze míchat.

```
node kontrola/export_r17.js trasy.json
python -X utf8 kontrola/audit_serv.py trasy.json --sily sily
python -X utf8 kontrola/audit_plastu.py --sily sily --prsty
python -X utf8 testy/t_audit_plastu.py
```

Poslední výpočet načte `zdroj/audit/serva.json`, ověří maxima reakcí v jednotlivých souborech NPZ a zapíše `zdroj/audit/plasty.json`. Přepínač `--prsty` navíc obnoví 3MF obou prstů. Bez `--sily` schází souběhy i průhyb a soubor nelze použít jako úplný výsledek pro vydání.

## Jak číst výsledky

- Podklady zahrnují 62 nových provozních profilů se silami, 24 starších úkolů a 4 polohy vstávání přepočtené poměrem hmotností. Ve třech scénářích zvedání simulace neprošla ani prvním vzorkem. U statických úloh bez vektorů reakcí nelze odvodit namáhání z pouhého momentu pohonu.
- Obálka složek v `ratio` kombinuje největší sílu, ohyb a moment ve směru osy. Směry i časy se volí nezávisle. Překročení proto vyžaduje kontrolu skutečného souběhu. Jsou v ní i historické profily a neúspěšné pokusy jen do okamžiku ztráty opory. Bez platného prvního vzorku nevzniká zatěžovací případ.
- U vybraných pohybů má každý díl i `simultaneousRatio`. Každých 10 ms se společná síla a moment přenesou k těžišti řezu ve vlastních osách dílu. `stallRatio` vedle toho nahrazuje moment připojeného pohonu fyzickým blokovacím momentem v horším směru. Zatížení při současném zablokování několika os není tímto případem pokryto.
- U dlaně obálka nahrazuje sílu lokte bodovou silou v opoře dlaně, zatímco souběh přenáší reakci lokte k řezu. Tyto odhady nemají totožnou okrajovou podmínku. Ve výpočtu průhybu se k vnější síle dlaně při zvedání doplňuje hmotnost předmětu v místě stisku. Vyšší klouby ji již nesou v simulaci. Stisk s třením 0,5 a klidovou tíhou je omezen pracovním momentem XL330. `gripExceeded` značí, že sevření nemusí předmět udržet.
- `chains` obsahuje průhyb od matice poddajnosti R17 se samostatnou reakcí každého úchytu na trupu. Původní matice nezahrnuje moment krku. Pohyby pracují s předpokladem plného materiálu převzatým z MKP, skutečná tuhost výtisku může být nižší. Posun se vztahuje k úchytu končetiny, natočení k příslušnému úchytu na skříni.
- `impacts` jsou mimořádné případy pádů. Náhradní kvádry článků, model tvrdosti kontaktu i vzorkování 100 Hz jsou hrubé. Přesná špička může ležet mezi vzorky. Nejde o zkoušku odolnosti při pádu.

## Rozsah a omezení

Vydané STL prošly kontrolou otisků SHA-256. V každém z 738 vodorovných řezů 22 článků se z hranic a otvorů počítá účinná plocha, těžiště a plný tenzor druhých momentů. Plášť 1,2 mm a homogenní jádro 40 % přibližují profil pěti obvodů a šesti krycích vrstev. U členitých tvarů výpočet předpokládá společný ohyb větví a ověřuje pouze normálové napětí. Nehodnotí rozdělení sil mezi větve, smyk, vruby, krut, rozhraní kovu s výtiskem, lokální kontakty, dotvarování ani životnost. Okolí serv a šroubů je z řezů vynecháno.

Pro 20 rámů a společnou skříň ze tří dílů doplňují průřezy původní výsledky MKP. Jsou to 99,5. percentily mimo bezprostřední okolí úchytů, spočtené se starými zatíženími. Vstupy pro příští MKP jsou opravené, jemná síť zatím nebyla přepočtena. U 11 krytů a pružných dílů nejsou podklady pro samostatné posouzení. Pevnost PETG 40 MPa v rovině a 15 MPa napříč vrstvami je předpoklad projektu. Před nasazením ověřit na vytištěných vzorcích ze stejného materiálu a stejným postupem.

## Rozhodnutí pro prototyp

- Prsty `ram-11-l-etapa9.3mf` a `ram-21-p-etapa9.3mf` leží podélně ve vrstvách. Na podložce je původní rovina XZ. Mezní poměr při 0,52 N·m je 60,3 % proti 160,8 % hypotetického tisku nastojato. Pracovní mez je nadále 0,104 N·m. Projekty nemají G-code. Před tiskem ověřit podpěry a otvory ve sliceru. U pravého odrazu byly opraveny obrácené normály.
- Nezávislá obálka překračuje mez u obou stehen (343 % vlevo, 335 % vpravo) a pravého předloktí (190 %). Poslední hodnota patří k neúspěšnému pokusu s 1 kg v pravé ruce při výšce madla 80 mm, ukončenému již po 0,019 s. Tuto zátěž nepoužívat. U 14 pohybů se záznamy souběžných sil a momentů dosáhlo vypočtené normálové napětí nejvýše 87,3 % na pravém stehně. Pokus s 1 kg v jedné ruce mezi nimi nebyl. Zesílení na 80 % v pásu širokém 20 mm by přidalo asi 6,52 g na každé stehno a 1,40 g na předloktí. Samotné by obálku nesplnilo, proto nebylo zavedeno. Zbývá měření opory dlaně a ohybu u stehenních úchytů.
- Při otočení 360° doprava je odhad průhybu pravé nohy 10,018 mm oproti mezi 10 mm. Rozdíl je menší než nejistota modelu. Pohyb proto nelze označit za ověřený. Pro další zkoušku lze porovnat otočení doleva s průhybem 9,719 mm, ale požadovaná přesnost pohybu tím není zaručena.
- Ve statické obálce skříně překračuje levé rameno ve stavu A mez 0,5° při odhadu 0,785°. Před zátěží zkontrolovat spoj obou desek a natočení úchytů. Odhady rázu ukazují zvýšené riziko zejména u předklonu hlavy a obou stehen.
