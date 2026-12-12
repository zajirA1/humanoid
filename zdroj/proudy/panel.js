// Ve stejném uzávěru jako přehrávač. Výpočty celé trasy nemění aktivní snímek.
function vytvorPanelProudu() {
  $('play').closest('.playbar').after($('proudy-serv'));
  const rail = $('proudy-feetech'), xl = $('proudy-xl'), power = $('proudy-vykon');
  const battery = $('proudy-baterie'), summary = $('proudy-spicka');
  const plot = $('proudy-graf'), tbody = $('proudy-serva').tBodies[0];
  const jump = $('proudy-skok'), split = $('proudy-podil');
  const decoded = new Map(), missing = Array(22).fill(null), packFactor = 10.8 * .90;
  const channel = $('proudy-kanal'), motorList = R16Proudy.estimateFrame(missing).motors;
  // Stejné větve jako pojistky silového rozvodu obou končetin.
  const branches = [[2,3,4],[5,6,7],[12,13,14],[15,16,17],[8,9,10],[18,19,20]];
  const branchNames = ['Levá kyčel','Levé koleno a kotník','Pravá kyčel','Pravé koleno a kotník','Levá paže','Pravá paže'];
  const outputs = branches.map(joints => motorList.flatMap((m,i) => joints.includes(m.joint) ? [i] : []));
  channel.add(new Option('Všechna Feetech · 12 V', 0));
  channel.add(new Option('Všechna XL330 · 5 V', 1));
  branchNames.forEach((name,i) => channel.add(new Option('Větev · ' + name, 3+i)));
  motorList.forEach((m,i) => channel.add(new Option(m.name + ' · ' + m.model, 9+i)));
  const textNum = (n, digits) => Number.isFinite(n) ? fmt(n, digits) : '—';
  let active, timer, lastTable = '';

  function dynamicProfile(key) {
    if (decoded.has(key)) return decoded.get(key);
    const node = $('proudy-data-' + key);
    if (!node || (node.dataset.revize || 'R16') !== r14Rev) return null;
    const bytes = inflate(bin(node.textContent.trim()), Number(node.dataset.length));
    const record = JSON.parse(new TextDecoder().decode(bytes));
    decoded.set(key, record);
    return record;
  }
  function profileIndex(times, t) {
    let a = 0, b = times.length - 1;
    while (a < b) {
      const m = Math.ceil((a + b) / 2);
      if (times[m] <= t + 1e-8) a = m;
      else b = m - 1;
    }
    return a;
  }
  function prepare() {
    const motion = info(), schedule = currentSchedule(), share = Number(split.value);
    const climb = mode === 'climb', walking = mode === 'walk', stairs = mode === 'stairs';
    const unavailable = !r9IsActive() || !['R16', 'R17'].includes(r14Rev) || r14View || r14Has();
    const scene = {motion, schedule, share, values: [], peaks: Array(24).fill(null)};
    if (unavailable || (stairs && r14Rev === 'R17') || (stairs && !r9Loads.legacy['s' + height]?.statics)) {
      scene.note = 'Pro tuto sestavu a pohyb chybí odpovídající časový průběh momentů.';
      return scene;
    }
    const gate = climb ? r11StairGateStatus() : null;
    let end = motion.frames - 1;
    if (gate?.fault) end = Math.min(end, gate.limit);
    if (walking && r11WearBlocked()) end = 0;
    const profile = climb && !r14Dh ? dynamicProfile(tempoMenu.value) : null;
    if (climb && !r14Dh && !profile) {
      scene.note = 'Pro toto časování zatím chybí synchronní dynamický záznam.';
      return scene;
    }
    if (profile) {
      const times = profile.casy_s;
      const last = Math.min(times.at(-1), frameTime(end, motion, schedule));
      scene.count = profileIndex(times, last) + 1;
      scene.time = i => times[i];
      scene.raw = i => [profile.moment[i], profile.omega[i]];
      scene.lookup = t => t > times[scene.count - 1] + 1e-6 ? -1 : profileIndex(times, t);
      scene.note = 'Přelez · synchronní momenty a rychlosti 22 os v MuJoCo, odečtené 100× za sekundu. Jde o moment, který pohon v modelu skutečně vyvinul při omezení pracovní mezí. Rychlé profily navíc snižují dostupný moment s otáčkami. Zaseknutý fyzický motor může odebírat víc. Přepnutí obrazu na povely ponechá v grafu výsledek simulace.';
      const falls = [profile.pad_s, profile.archiv_pad_s].filter(Number.isFinite);
      if (falls.length) scene.note += ' Výpočet končí při první ztrátě opory v ' + fmt(Math.min(...falls), 2) + ' s.';
      if (tempoMenu.value === 'reference') scene.note += ' Referenční běh používá původní omezení momentu.';
    } else {
      const poses = new Map(), worlds = new Map();
      function poseAt(i) {
        if (poses.has(i)) return poses.get(i);
        let p;
        if (walking) { p = walkData.poses[i]; r14Walk(p); }
        else if (climb) { r14Climb(i); p = climbData.poses[i]; }
        else if (r10IsMotion()) p = r14Fix(r10ReadPose(i));
        else {
          const item = motion.poses[i]; r14Legacy(item);
          p = {q:item[0],rt:item[1].map((v,k) => v / (k < 9 ? 12000 : 16)),flags:item[2]};
        }
        poses.set(i, p);
        return p;
      }
      function worldAt(i) {
        if (!worlds.has(i)) { const p = poseAt(i); worlds.set(i, fk(p.q, p.rt)); }
        return worlds.get(i);
      }
      scene.count = end + 1;
      scene.time = i => frameTime(i, motion, schedule);
      scene.lookup = () => idx <= end ? idx : -1;
      scene.raw = i => {
        const p = poseAt(i), a = Math.max(0, i - 1), b = Math.min(motion.frames - 1, i + 1);
        const dt = scene.time(b) - scene.time(a);
        const omega = dt > 0 ? poseAt(b).q.map((v,j) => (v - poseAt(a).q[j]) * Math.PI / (180 * dt)) : Array(22).fill(0);
        let tau;
        if (walking) {
          const mid = Math.max(1, Math.min(motion.frames - 2, i));
          tau = proudyDynamikaChuze(worldAt(mid - 1), worldAt(i), worldAt(mid + 1), 1 / motion.hz, p.contacts, worldAt(mid));
        } else if (stairs) {
          const load = motion.statics[i];
          tau = load?.movingTau;
        } else if (climb) {
          const load = climbData.loads[i];
          if (Number.isFinite(load?.ratio)) tau = load.tau;
        } else if (r10IsMotion()) tau = r10LoadFor(p, worldAt(i)).tau;
        else tau = r11FloorLoad(p, worldAt(i), i).tau;
        return [tau || missing, omega];
      };
      scene.note = walking ? 'Chůze · dynamický odhad z pohybu těžišť článků, zrychlení a reakcí pod chodidly při tření 0,50. Vlastní rotační setrvačnost článků a náraz při došlapu nejsou zahrnuty. Pokud nevyjde opora, graf má mezeru.'
        : stairs ? 'Schody se zábradlím · odhad z uložených současných momentů všech os při pohybu pro zvolenou výšku schodu.'
        : climb ? 'Změněná výška schodu · kvazistatický odhad z přepočtených momentů jednotlivých poloh.'
        : 'Kvazistatický odhad z tíhy a opěrných reakcí v každé poloze. Převod na proud zohledňuje rychlost kloubů. U této úlohy chybí synchronní dynamické momenty.';
    }
    if (mode === 'pickup' && r14Rev === 'R17') scene.note += ' Při nesení je zahrnut i odhad sevření třením při μ = 0,5 a rameni 45 mm. Překročení pracovní meze znamená riziko prokluzu.';
    if (gate?.fault || (walking && r11WearBlocked())) scene.note += ' Rozsah je omezen blokací pohybu.';
    if (mode === 'pickup' && r14Rev !== 'R17' && r11PickupGateStatus().blocked) scene.note += ' Zdvih je zablokovaný. Výpočet zachycuje pokus o úchop bez převzetí váhy předmětu.';
    return scene;
  }

  function meter(el, value, unit, digits) {
    const label = Number.isFinite(value) ? fmt(value, digits) + ' ' + unit : '—';
    if (el.textContent !== label) el.textContent = label;
    if (Number.isFinite(value)) el.dataset.value = value;
    else delete el.dataset.value;
  }
  function estimate(scene, i) {
    if (!scene.count || i < 0 || i >= scene.count) return R16Proudy.estimateFrame(missing);
    return R16Proudy.estimateFrame(...scene.raw(i), scene.share);
  }
  function showFrame() {
    const s = active, t = frameTime(idx, s.motion, s.schedule);
    const i = s.count ? s.lookup(t) : -1;
    const f = estimate(s, i);
    meter(rail, f.feetechA, 'A', 2); meter(xl, f.xlA, 'A', 2);
    meter(power, f.watts, 'W', 1); meter(battery, f.watts === null ? null : f.watts / packFactor, 'A', 2);
    const x = 43 + 585 * Math.min(1, t / (s.duration || 1));
    const cursor = plot.querySelector('.proudy-kurzor');
    cursor.setAttribute('x1', x); cursor.setAttribute('x2', x);
    cursor.style.visibility = i < 0 ? 'hidden' : 'visible';
    const tableKey = [s.key, i, !!s.done].join(';');
    if (lastTable === tableKey) return;
    lastTable = tableKey;
    tbody.innerHTML = f.motors.map((m,j) => {
      const val = m.currentA === null ? '' : ' data-current="' + m.currentA + '"';
      return '<tr data-joint="' + m.joint + '" data-model="' + m.model + '"' + val + (m.saturated ? ' data-saturace="ano"' : '') + '><th scope="row">' + m.name + '</th><td>' + m.model + '</td><td>' + textNum(m.torqueNm === null ? null : Math.abs(m.torqueNm),3) + '</td><td>' + textNum(m.workingRatio === null ? null : 100*m.workingRatio,0) + '</td><td>' + textNum(m.loadRatio === null ? null : 100*m.loadRatio,0) + '</td><td>' + textNum(m.currentA,2) + '</td><td>' + textNum(s.done ? s.peaks[j] : null,2) + '</td></tr>';
    }).join('');
  }
  function stats(s, col) {
    let peak = null, at = 0, sum = 0, duration = 0, count = 0;
    for (let i=0; i<s.values.length; i++) {
      const v = s.values[i][col];
      if (!Number.isFinite(v)) continue;
      count++;
      if (peak === null || v > peak) { peak = v; at = i; }
      const prev = s.values[i-1]?.[col];
      if (Number.isFinite(prev)) {
        const dt = s.time(i) - s.time(i-1);
        sum += dt * (prev + v)/2; duration += dt;
      }
    }
    return {peak, at, count, mean:duration > 0 ? sum/duration : (s.count === 1 ? peak : null)};
  }
  function drawChart(s, peak) {
    const col = Number(channel.value);
    const yMax = Math.max(1, Math.ceil(peak || 0));
    const x = i => 43 + 585 * s.time(i) / (s.duration || 1);
    const y = v => 116 - 105 * v / yMax;
    const grid = plot.querySelector('.proudy-mrizka');
    grid.innerHTML = [0,.5,1].map(k => '<line x1="43" x2="628" y1="'+y(yMax*k)+'" y2="'+y(yMax*k)+'"/><text x="36" y="'+(y(yMax*k)+4)+'" text-anchor="end">'+fmt(yMax*k,1)+'</text>').join('') +
      '<text x="43" y="138">0 s</text><text x="628" y="138" text-anchor="end">'+fmt(s.duration || 0,1)+' s</text>';
    // V každém zobrazeném pixelu podržíme minimum i maximum ve skutečném časovém pořadí.
    let path='', group=[], pixel=-1, pen=false;
    function flush() {
      if (!group.length) return;
      const min=group.reduce((a,b)=>a.v<b.v?a:b), max=group.reduce((a,b)=>a.v>b.v?a:b);
      for (const p of [...new Set([group[0],min,max,group.at(-1)])].sort((a,b)=>a.i-b.i)) {
        path += (pen?'L':'M') + x(p.i).toFixed(2) + ' ' + y(p.v).toFixed(2);
        pen=true;
      }
      group=[];
    }
    for (let i=0;i<s.values.length;i++) {
      const v=s.values[i][col];
      if (v === null) { flush(); pen=false; continue; }
      const next=Math.floor(x(i));
      if (next!==pixel) {flush(); pixel=next;}
      group.push({i,v});
    }
    flush();
    if (s.count===1 && peak!==null) path += 'h2';
    plot.querySelector('.proudy-krivka').setAttribute('d',path);
  }
  function drawSelection(s) {
    const stat = stats(s, Number(channel.value));
    drawChart(s, stat.peak);
    plot.setAttribute('aria-label', channel.selectedOptions[0].textContent + ' · proud v čase');
    $('proudy-kanal-info').textContent = stat.peak === null ? 'Chybí platné vzorky.' :
      'Vybraný průběh · maximum ' + fmt(stat.peak,2) + ' A v ' + fmt(s.time(stat.at),2) + ' s, průměr ' + textNum(stat.mean,2) + ' A.';
  }
  function finish(s) {
    s.done=true;
    const ft=stats(s,0), small=stats(s,1), watts=stats(s,2);
    drawSelection(s);
    if (ft.peak!==null) {
      s.peakTime=s.time(ft.at); summary.dataset.value=ft.peak; summary.dataset.time=s.peakTime;
      jump.hidden=s.count<2;
    }
    const coverage='Platné vzorky Feetech '+ft.count+' z '+s.count+'.';
    summary.textContent='Feetech · špička '+textNum(ft.peak,2)+' A'+(ft.peak===null?'':' v '+fmt(s.peakTime,2)+' s')+', průměr '+textNum(ft.mean,2)+' A. XL330 · špička '+textNum(small.peak,2)+' A. Společný příkon · špička '+textNum(watts.peak,1)+' W ('+textNum(watts.peak===null?null:watts.peak/packFactor,2)+' A z baterie). '+coverage;
    showFrame();
  }
  function collect(s) {
    if (active !== s) return;
    const until=performance.now()+12;
    do {
      const f=estimate(s,s.values.length);
      const currents = f.motors.map(m=>m.currentA);
      const branchValues = outputs.map(indices => indices.every(i=>currents[i]!==null) ? indices.reduce((sum,i)=>sum+currents[i],0) : null);
      s.values.push([f.feetechA,f.xlA,f.watts,...branchValues,...currents]);
      f.motors.forEach((m,j)=>{if(m.currentA!==null) s.peaks[j]=Math.max(s.peaks[j]??0,m.currentA);});
    } while (s.values.length<s.count && performance.now()<until);
    if (s.values.length===s.count) finish(s);
    else timer=setTimeout(()=>collect(s),0);
  }
  function update() {
    if (document.documentElement.dataset.ready !== 'true') return;
    const controls=['r8Assembly','r10Ballast','r10Direction','r10TurnAngle','r10Object','r10Hands','r10Surface','r10Mass','r11GripError','r11StairGap','r11LegWear'];
    const key=[mode,gaitKey,height,tempoMenu.value,r14Ver,r14Dh,r14View?.rev,split.value,
      $('r11GripSignal').checked,$('r11StairFault').checked,$('r17ZvVyska')?.value,$('r17ZvRuce')?.value,...controls.map(id=>$(id).value)].join('|');
    if (active?.key!==key) {
      clearTimeout(timer);
      active=prepare(); active.key=key;
      active.duration=frameTime(active.motion.frames-1,active.motion,active.schedule);
      $('proudy-metoda').textContent=active.note;
      summary.textContent=active.count?'Počítám průběh z jednotlivých poloh…':'Pro tuto volbu chybí časový průběh.';
      delete summary.dataset.value; delete summary.dataset.time;
      $('proudy-kanal-info').textContent='';
      jump.hidden=true; drawChart(active,null);
      if(active.count) { const s=active;timer=setTimeout(()=>collect(s),0); }
    }
    showFrame();
  }
  jump.onclick=()=>{
    if (!Number.isFinite(active?.peakTime)) return;
    stop();
    const time=active.peakTime, m=active.motion, plan=active.schedule;
    const earlier=findFrame(time,m,plan), later=Math.min(earlier+1,m.frames-1);
    idx=Math.abs(frameTime(earlier,m,plan)-time)<=Math.abs(frameTime(later,m,plan)-time) ? earlier : later;
    render();
  };
  split.onchange=update;
  channel.onchange=()=>{if(active?.done) drawSelection(active);};
  return update;
}
const obnovProudy = vytvorPanelProudu();
