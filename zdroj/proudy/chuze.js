// Inverzní dynamika chůze po vodorovné podlaze. Souřadnice jsou v mm, dt v s.
// Každý článek zastupuje hmota v těžišti. Vlastní rotační setrvačnost článků,
// nárazy mimo vzorky dráhy, poddajnost a zásahy regulátorů tu nejsou modelovány.
function proudyDynamikaChuze(prev, world, next, dt, contacts, centerForAcceleration = world) {
  const links = r10MassModels.r9.links;
  if (!Number.isFinite(dt) || dt <= 0 || !contacts ||
      [prev, world, next, centerForAcceleration].some(w => w?.length !== links.length)) return null;
  const ground = r10Ground(world, contacts, null);
  if (ground.hull.length < 3) return null;

  const requiredForce = [0, 0, 0], requiredMoment = [0, 0, 0];
  const tau = Array(par.length).fill(0);
  const pivots = P.map((p, joint) => pos(world[par[joint]], p));
  const directions = axes.map((axis, joint) => dir(world[par[joint]], axis));

  function momentAt(point, force) {
    return [point[1]*force[2] - point[2]*force[1],
            point[2]*force[0] - point[0]*force[2],
            point[0]*force[1] - point[1]*force[0]];
  }
  function addToJoints(link, point, force) {
    for (let joint = link; joint < par.length; joint = par[joint]) {
      const lever = point.map((p, k) => p - pivots[joint][k]);
      const moment = momentAt(lever, force);
      const axis = directions[joint];
      tau[joint] += .001 * (moment[0]*axis[0] + moment[1]*axis[1] + moment[2]*axis[2]);
    }
  }
  const accelerationFactor = .001 / (dt * dt);
  for (const [link, [mass, ...center]] of links.entries()) {
    const before = pos(prev[link], center), now = pos(world[link], center);
    const after = pos(next[link], center);
    // Na krajích známé dráhy je diference jednostranná. Rameno síly i kontakt
    // zůstávají z aktuální polohy, i když prostřední vzorek diference je vedlejší.
    const middle = centerForAcceleration === world ? now : pos(centerForAcceleration[link], center);
    const force = middle.map((p, k) => mass * accelerationFactor * (after[k] - 2*p + before[k]));
    force[2] += mass * r10Gravity;
    const moment = momentAt(now, force);
    for (let k = 0; k < 3; k++) {
      requiredForce[k] += force[k];
      requiredMoment[k] += moment[k];
    }
    addToJoints(link, now, force);
  }

  // Reakce podlahy mají nést váhu i zrychlení. Jejich působiště v rovině
  // z=0 musí reprodukovat oba klopné momenty celého těla (N·mm).
  const [fx, fy, fz] = requiredForce;
  if (!(fz > 0) || !requiredMoment.every(Number.isFinite)) return null;
  const cop = [-requiredMoment[1] / fz, requiredMoment[0] / fz];
  const {weights} = r10Pressures(ground, cop);
  if (!weights || weights.some(v => !Number.isFinite(v) || v < -1e-8)) return null;
  const w = weights.map(v => Math.max(0, v));
  const norm = w.reduce((sum, p) => sum + p, 0);
  let cx = 0, cy = 0, spread = 0;
  for (const [i, node] of ground.nodes.entries()) {
    w[i] /= norm;
    cx += w[i] * node.x;
    cy += w[i] * node.y;
  }
  for (const [i, node] of ground.nodes.entries()) {
    spread += w[i] * ((node.x-cx)**2 + (node.y-cy)**2);
  }
  // Tangenciální korekce kolem středu tlaků vytvoří zbývající otáčivý moment
  // bez změny výslednice. Slabá bodová opora takový moment neunese.
  const yaw = requiredMoment[2] - (cx*fy - cy*fx);
  if (spread < 1e-8 && Math.abs(yaw) > 1e-6) return null;
  const twist = spread < 1e-8 ? 0 : yaw / spread;
  for (const [i, node] of ground.nodes.entries()) {
    if (w[i] === 0) continue;
    const horizontalX = fx - twist * (node.y - cy);
    const horizontalY = fy + twist * (node.x - cx);
    // Chůze R16 předpokládá tření 0,50. Neprojde-li zvolené rozdělení
    // reakcí, proud v této poloze z pohybových dat neurčujeme.
    if (Math.hypot(horizontalX, horizontalY) > .5*fz + 1e-8) return null;
    addToJoints(node.link, [node.x, node.y, 0],
                [-w[i]*horizontalX, -w[i]*horizontalY, -w[i]*fz]);
  }
  return tau.every(Number.isFinite) ? tau : null;
}
