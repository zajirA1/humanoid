// Odhad odběru pohonů R16 z momentů na osách, při katalogových 12 V a 5 V.
const R16Proudy = (() => {
  const big = 'STS3250-C002';
  const small = 'STS3215-C018';
  const xl = 'XL330-M288-T';
  const servos = {
    [big]: {
      volts: 12, idleA: .024, noLoadA: .280, noLoadRpm: 75,
      workingNm: 1.569064, ratedNm: 1.569064, ratedA: 1.4,
      stallNm: 4.903325, stallA: 4.2,
      source: 'https://evelta.com/content/datasheets/501-STS3250.pdf#page=3'
    },
    [small]: {
      volts: 12, idleA: .030, noLoadA: .180, noLoadRpm: 45,
      workingNm: .980665, ratedNm: .980665, ratedA: .9,
      stallNm: 2.941995, stallA: 2.7,
      source: 'https://akizukidenshi.com/goodsaffix/STS3215-C018.pdf#page=3'
    },
    [xl]: {
      volts: 5, idleA: .017, noLoadA: null, noLoadRpm: 103,
      workingNm: .104, ratedNm: null, ratedA: null,
      stallNm: .52, stallA: 1.47,
      source: 'https://emanual.robotis.com/docs/en/dxl/x/xl330-m288/#specifications'
    }
  };

  // Pořadí odpovídá JN v kontrola/data/model.json. Boční kyčel má dva motory.
  const limbs = [
    ['Kyčel · otočení', small], ['Kyčel · boční náklon', big],
    ['Kyčel · předozadní pohyb', big], ['Koleno', big],
    ['Kotník · předozadní pohyb', big], ['Kotník · boční náklon', small],
    ['Rameno · předozadní pohyb', small], ['Rameno · boční zdvih', small],
    ['Loket', small], ['Chapadlo', xl]
  ];
  const joints = [
    ['Otáčení krku', xl], ['Předklon hlavy', xl],
    ...['L', 'P'].flatMap(side => limbs.map(([name, model]) => [name + ' · ' + side, model]))
  ];

  function motorCurrent(spec, torque, omega) {
    // Odběr naprázdno mezi klidem a katalogovou rychlostí aproximujeme přímkou.
    // XL330 má v tabulce pouze klidový proud. Chybějící rychlost má stejný základ.
    let unloaded = spec.idleA;
    if (spec.noLoadA !== null && Number.isFinite(omega)) {
      const noLoadRadPerSec = spec.noLoadRpm * Math.PI / 30;
      const speedFraction = Math.min(1, Math.abs(omega) / noLoadRadPerSec);
      unloaded += (spec.noLoadA - spec.idleA) * speedFraction;
    }
    const demand = Math.min(Math.abs(torque), spec.stallNm);
    if (spec.ratedNm === null) {
      return unloaded + (spec.stallA - unloaded) * demand / spec.stallNm;
    }
    if (demand <= spec.ratedNm) {
      return unloaded + (spec.ratedA - unloaded) * demand / spec.ratedNm;
    }
    const fraction = (demand - spec.ratedNm) / (spec.stallNm - spec.ratedNm);
    return spec.ratedA + (spec.stallA - spec.ratedA) * fraction;
  }

  function estimateFrame(tau, omega = null, hipShare = .6) {
    if ((!Array.isArray(tau) && !ArrayBuffer.isView(tau)) ||
        tau.length !== joints.length || !Number.isFinite(hipShare) ||
        hipShare < .5 || hipShare > 1) return null;
    const motors = [];
    let feetechA = 0, xlA = 0, saturatedCount = 0;
    for (const [joint, [axisName, model]] of joints.entries()) {
      const paired = joint === 3 || joint === 13;
      const spec = servos[model];
      const shares = paired ? [hipShare, 1 - hipShare] : [1];
      for (const [index, share] of shares.entries()) {
        const name = paired ? axisName + (index === 0 ? ' · A' : ' · B') : axisName;
        // Znaménko je ve směru společné osy. Strana, která nese větší díl, se může vyměnit.
        const torqueNm = Number.isFinite(tau[joint]) ? tau[joint] * share : null;
        const known = torqueNm !== null;
        const loadRatio = known ? Math.abs(torqueNm) / spec.stallNm : null;
        const workingRatio = known ? Math.abs(torqueNm) / spec.workingNm : null;
        const currentA = known ? motorCurrent(spec, torqueNm, omega?.[joint]) : null;
        const saturated = known ? loadRatio >= 1 : null;
        if (saturated) saturatedCount++;
        if (model === xl) {
          xlA = known && xlA !== null ? xlA + currentA : null;
        } else {
          feetechA = known && feetechA !== null ? feetechA + currentA : null;
        }
        motors.push({joint, name, model, share, torqueNm, loadRatio, workingRatio, currentA, saturated});
      }
    }
    const watts = feetechA === null || xlA === null ? null : 12 * feetechA + 5 * xlA;
    return {motors, feetechA, xlA, watts, saturatedCount};
  }

  return {estimateFrame, servos};
})();
if (typeof window !== 'undefined') window.R16Proudy = R16Proudy;
if (typeof module !== 'undefined' && module.exports) module.exports = R16Proudy;
