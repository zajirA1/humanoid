// Katalogové body, fyzických 24 serv na 22 osách a dvě různě napájené větve.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {estimateFrame} = require('../zdroj/proudy/model.js');

const nulove = () => Array(22).fill(0);
function shoda(hodnota, vzor, tolerance = 1e-8) {
  assert.ok(Number.isFinite(hodnota) && Math.abs(hodnota - vzor) <= tolerance,
    `Očekáváno ${vzor}, vypočteno ${hodnota}`);
}

const klid = estimateFrame(nulove(), nulove());
assert.equal(klid.motors.length, 24);
assert.deepEqual(klid.motors.map(m => m.model).reduce((pocty, typ) => {
  pocty[typ] = (pocty[typ] || 0) + 1;
  return pocty;
}, {}), {'STS3250-C002': 10, 'STS3215-C018': 10, 'XL330-M288-T': 4});
shoda(klid.feetechA, .54);
shoda(klid.xlA, .068);
shoda(klid.watts, 12 * .54 + 5 * .068);

// Kontrola interpolace na tabulkových bodech, samostatně pro každý pohon.
for (const [osa, moment, rychlost, proud] of [
  [4, 0, 75 * Math.PI / 30, .280], [4, 1.569064, 0, 1.4], [4, 4.903325, 0, 4.2],
  [2, 0, 45 * Math.PI / 30, .180], [2, .980665, 0, .9], [2, 2.941995, 0, 2.7],
  [0, .52, 0, 1.47]
]) {
  for (const smer of [-1, 1]) {
    const tau = nulove(), omega = nulove();
    tau[osa] = moment * smer;
    omega[osa] = rychlost * smer;
    const motor = estimateFrame(tau, omega).motors.find(m => m.joint === osa);
    shoda(motor.currentA, proud);
  }
}

for (const osa of [3, 13]) {
  const tau = nulove();
  tau[osa] = -2.0;
  for (const podil of [.5, .6, .7]) {
    const par = estimateFrame(tau, null, podil).motors.filter(m => m.joint === osa);
    assert.equal(par.length, 2);
    shoda(par[0].torqueNm, -2 * podil);
    shoda(par[0].torqueNm + par[1].torqueNm, tau[osa]);
  }
}

const blokace = estimateFrame(Array(22).fill(100));
assert.equal(blokace.saturatedCount, 24);
shoda(blokace.feetechA, 69);
shoda(blokace.xlA, 5.88);
shoda(blokace.watts, 857.4);
assert.equal(estimateFrame(null), null);
assert.equal(estimateFrame(Array(21).fill(0)), null);
for (const [osa, chybejici, druha, ocekavano] of [
  [3, 'feetechA', 'xlA', .068], [11, 'xlA', 'feetechA', .54]
]) {
  const tau = nulove();
  tau[osa] = null;
  const vysledek = estimateFrame(tau);
  assert.ok(vysledek.motors.filter(m => m.joint === osa).every(m => m.currentA === null));
  assert.equal(vysledek[chybejici], null);
  assert.equal(vysledek.watts, null);
  shoda(vysledek[druha], ocekavano);
}

// Hmotný bod 1 kg na 100mm páce. Podlaha podepírá základnu, pohon nese bod.
// Při zrychlení nahoru o 2 m/s² očekáváme místo 0,981 N·m hodnotu 1,181 N·m.
const podlaha = [[80,-20], [80,20], [120,20], [120,-20]]
  .map(([x,y]) => ({x, y, link: 1}));
const prostredi = {
  par: [1], axes: [[0, 1, 0]], P: [[0, 0, 0]], r10Gravity: 9.81,
  r10MassModels: {r9: {links: [[1, 100, 0, 500], [0, 0, 0, 0]]}},
  pos: (posun, bod) => bod.map((p, k) => posun[k] + p), dir: (_, v) => v,
  r10Ground: () => ({hull: podlaha, nodes: podlaha}),
  r10Pressures: (_, bod) => {
    shoda(bod[0], 100);
    shoda(bod[1], 0);
    return {weights: [.25, .25, .25, .25]};
  }
};
const zdrojChuze = fs.readFileSync(path.join(__dirname, '../zdroj/proudy/chuze.js'), 'utf8');
const dynamika = vm.runInNewContext(zdrojChuze + '\nproudyDynamikaChuze', prostredi);
const poloha = z => [[0, 0, z], [0, 0, 0]];
shoda(dynamika(poloha(0), poloha(0), poloha(0), .1, {})[0], -.981);
shoda(dynamika(poloha(10), poloha(0), poloha(10), .1, {})[0], -1.181);
assert.equal(dynamika(poloha(0), poloha(0), poloha(0), 0, {}), null);
console.log('Proudy pohonů: katalogové body, dynamika páky, sdílení momentu, chybějící údaje a součty v pořádku.');
