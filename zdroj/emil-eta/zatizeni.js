// Vodorovná ramena a výšky od os kloubů v m, síly v N, momenty v N·m.
// Na části s konstantním průřezem integrujeme dvěma Gaussovými body.
function momentyPolohy(q, rychlost, zrychleni, hmotnosti, drzi) {
    const [, alfa, beta] = q.map(x => x * rg);
    const [omega, wa, wb] = rychlost;
    const [epsilon, aa, ab] = zrychleni;
    const prvni = [upper * .001 * Math.cos(alfa), upper * .001 * Math.sin(alfa)];
    const druhy = [lower * .001 * Math.cos(beta), lower * .001 * Math.sin(beta)];
    const soucet = [0, 0, 0];
    function pridejBod(kg, podilA, podilB, konec, zaLoktem) {
        if (!kg) return;
        const x1 = prvni[0] * podilA, y1 = prvni[1] * podilA;
        const x2 = druhy[0] * podilB, y2 = druhy[1] * podilB;
        const r = x1 + x2 + konec, y = y1 + y2;
        const dr = -y1 * wa - y2 * wb;
        const ddr = -x1 * wa * wa - y1 * aa - x2 * wb * wb - y2 * ab;
        const ddy = -y1 * wa * wa + x1 * aa - y2 * wb * wb + x2 * ab;
        const radialni = kg * (ddr - r * omega * omega);
        const svisla = kg * (9.80665 + ddy);
        const tecna = kg * (r * epsilon + 2 * dr * omega);
        soucet[0] += r * svisla - y * radialni;
        if (zaLoktem) soucet[1] += (x2 + konec) * svisla - y2 * radialni;
        soucet[2] += r * tecna;
    }
    for (const t of [.5 - Math.sqrt(3) / 6, .5 + Math.sqrt(3) / 6]) {
        pridejBod(hmotnosti.prvni / 2, t, 0, 0, false);
        pridejBod(hmotnosti.druhy / 2, 1, t, 0, true);
    }
    pridejBod(hmotnosti.cep, 1, 1, nose * .0005, true);
    if (drzi) pridejBod(hmotnosti.predmet, 1, 1, nose * .001, true);
    return soucet;
}

function projdiZatizeni(polohy, hmotnosti) {
    const maxima = [0, 0, 0].map(() => ({moment:0, cas:0}));
    let problem = '', pocet = 0, prenos = false;
    function vyhodnot(q, rychlost, zrychleni, cas, drzi) {
        prenos ||= drzi;
        pocet++;
        const momenty = momentyPolohy(q, rychlost, zrychleni, hmotnosti, drzi);
        momenty.forEach((value, i) => {
            if (Math.abs(value) > maxima[i].moment) maxima[i] = {moment:Math.abs(value), cas};
        });
    }
    const klid = [0, 0, 0];
    for (let i = 0; i < polohy.length; i++) {
        const a = polohy[i], b = polohy[i + 1], zacatek = keys(a);
        const stav = carried(polohy, a.t_s, zacatek);
        if (stav.issue) problem = stav.issue;
        if (i === 0 || a.event) vyhodnot(zacatek, klid, klid, a.t_s, stav.held);
        if (!b) continue;
        const dt = b.t_s - a.t_s;
        const kroku = Math.ceil(100 * dt - 1e-10);
        const rozdil = sub(keys(b), zacatek);
        for (let k = 1; k <= kroku; k++) {
            const u = k / kroku;
            const posun = u ** 3 * (10 - 15 * u + 6 * u * u);
            const rychlost = 30 * u ** 2 * (1 - u) ** 2 / dt;
            const zrychleni = 60 * u * (1 - u) * (1 - 2 * u) / (dt * dt);
            const q = add(zacatek, mul(rozdil, posun));
            if (stav.held && Math.abs(q[3] - 32) > 3.00001) {
                problem = 'Mezera čelistí neodpovídá drženému předmětu.';
            }
            vyhodnot(q, mul(rozdil, rychlost * rg), mul(rozdil, zrychleni * rg), a.t_s + u * dt, stav.held);
        }
    }
    return {maxima, problem, pocet, prenos};
}

// Řez stojanem 55 mm nad talířem podle nosny-talir.scad.
// Dvě části žeber se v šířce 7 mm přidávají k desce 46 × 8 mm.
function stanovZatizeniStojanu() {
    const casti = [{b:46, h:8, x:-82}, {b:14, h:9, x:-73.5}];
    const plocha = casti.reduce((sum,c) => sum + c.b * c.h, 0);
    const teziste = casti.reduce((sum,c) => sum + c.b * c.h * c.x, 0) / plocha;
    const setrvacnost = casti.reduce((sum,c) =>
        sum + c.b * c.h ** 3 / 12 + c.b * c.h * (c.x - teziste) ** 2, 0);
    const prurez = setrvacnost / Math.max(teziste + 86, -69 - teziste);
    const tablet = .571, sila = tablet * 9.80665;
    const moment = sila * Math.abs(hardware.tablet.center_mm[0] - teziste);
    const napeti = sila / plocha + moment / prurez;
    const tisk = (250.63 + 249.21 + 22.42 + 8.77 + 33.69 + 46.50) / 1000;
    const spocitano = tisk + tablet;
    $('mountResult').textContent =
        'Šest osazených tiskových sad včetně misky a samotný tablet mají podle podkladů ' +
        numberCs(spocitano, 3) + ' kg. Na víko působí svisle nejméně ' + numberCs(spocitano * 9.80665, 2) +
        ' N podle těchto odhadů. Rameno, kamery, kabely, šrouby a náklad se přičítají zvlášť. ' +
        'Samotný tablet zatíží stojan 55 mm nad talířem momentem ' + numberCs(moment * .001, 3) +
        ' N·m. Nominální napětí v plném řezu je ' + numberCs(napeti, 3) +
        ' MPa (F/A + M/W, A = ' + numberCs(plocha) + ' mm², W = ' + numberCs(prurez) +
        ' mm³). Vliv vrstev, výplně a vrubů zde není zahrnut.';
}

function zobrazZatizeni() {
    const vstupy = ['massUpper', 'massLower', 'massHand'];
    const hodnoty = vstupy.map(id => $(id).valueAsNumber);
    if (!$('massForm').checkValidity()) {
        $('loadRows').replaceChildren();
        $('loadInfo').textContent = 'Zkontroluj zadané hmotnosti.';
        return;
    }
    const [prvni, druhy, cep] = hodnoty.map(v => Number.isFinite(v) ? v * .001 : 0);
    const hmotnosti = {prvni, druhy, cep, predmet:$('massPayload').valueAsNumber * .001};
    $('loadInfo').textContent = hodnoty.some(v => !Number.isFinite(v))
        ? 'Dílčí výpočet. Prázdné hmotnosti se vynechávají. Výchozích 7,4 g odpovídá výtisku koule podle sliceru.'
        : 'Výpočet pro zadané hmotnosti. Ověření převodů serv a mechanických mezí vyžaduje zkoušku.';
    const programy = {...presets};
    if (own.length) programy.own = {name:'Vlastní polohy', frames:own};
    const radky = Object.entries(programy).map(([id, program]) => {
        const vysledek = projdiZatizeni(program.frames, hmotnosti);
        const box = document.createElement('article');
        const nadpis = document.createElement('h3');
        nadpis.textContent = program.name;
        const stav = document.createElement('p');
        stav.textContent = vysledek.problem ||
            (vysledek.prenos ? 'Přenos předmětu' : 'Bez uchopeného předmětu') +
            ' · ' + numberCs(vysledek.pocet) + ' vyhodnocení';
        box.append(nadpis, stav);
        const pocitano = prvni + druhy + cep + (vysledek.prenos ? hmotnosti.predmet : 0);
        if (!pocitano || vysledek.problem) {
            stav.textContent += vysledek.problem ? ' Oprav události programu.' : '. Pro výpočet doplň hmotnosti ramene.';
            return box;
        }
        vysledek.maxima.forEach(({moment,cas}, osa) => {
            const skok = document.createElement('button');
            const popis = document.createElement('span');
            popis.textContent = ['Rameno', 'Loket', 'Otáčení'][osa];
            const hodnota = document.createElement('strong');
            hodnota.textContent = numberCs(moment * 1000, 2) + ' mN·m';
            const casText = document.createElement('span');
            casText.textContent = numberCs(cas, 2) + ' s';
            skok.append(popis, hodnota, casText);
            skok.title = 'Zobrazit polohu v simulátoru';
            skok.onclick = () => {
                otevriKartu('pohyb', true);
                pickSeq(id);
                moveTo(cas);
                $('play').focus({preventScroll:true});
            };
            box.append(skok);
        });
        return box;
    });
    $('loadRows').replaceChildren(...radky);
}
$('massForm').addEventListener('submit', event => {
    event.preventDefault();
    zobrazZatizeni();
});
$('massForm').addEventListener('input', () => {
    $('loadRows').replaceChildren();
    $('loadInfo').textContent = 'Hmotnosti se změnily. Přepočítej zatížení.';
});
stanovZatizeniStojanu();
