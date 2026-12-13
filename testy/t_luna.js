/* Spuštění z kořene repozitáře: node testy/t_luna.js
   Ověření rovnic a hraničních případů bez prohlížeče a bez spojení s robotem. */
'use strict';
const assert = require('node:assert/strict');
const {defaults,ground,simulate} = require('../zdroj/luna/model.js');
const G = 9.80665;
const norma = (a,b) => Math.hypot(...a.map((v,i)=>v-b[i]));
const blizko = (a,b) => assert.ok(Math.abs(a-b)<1e-7, a+' ≠ '+b);
const chyby = p => new Set(simulate(p).frames.flatMap(f=>f.issues));
const stropy = frames => Math.max(...frames.map(f=>Math.max(...f.legs.flatMap(l=>l.tau))));

function over(vstup,bezChyb=true) {
  const p={...defaults,...vstup};
  const {frames}=simulate(p);
  assert.ok(frames.length>10);
  const celkem=(p.mass+p.load/1000)*G;
  const posledni=frames[0].legs.map(l=>l.foot[0]);
  const vPohybu=new Set();
  for (let i=0;i<frames.length;i++) {
    const f=frames[i];
    if (bezChyb) assert.deepEqual(f.issues,[]);
    blizko(f.t,i/(frames.length-1));
    assert.equal(f.legs.length,4);
    assert.ok([...f.com,...f.body,...f.cop,f.margin,f.pitch].every(Number.isFinite));
    const s=[0,0,0];
    f.legs.forEach((l,k) => {
      assert.equal(l.stance,k!==f.swing);
      assert.ok(l.force>=-1e-8);
      assert.equal(l.tau.length,3);
      assert.ok(l.tau.every(v=>Number.isFinite(v) && v>=0));
      if (l.stance) {
        blizko(l.foot[2],ground(p,l.foot[0]));
        const krok=l.foot[0]-posledni[k];
        assert.ok(krok>=-1e-7 && krok<=p.stride+1e-7);
        posledni[k]=l.foot[0];
      } else {
        vPohybu.add(k);
        blizko(l.force,0);
        l.tau.forEach(v=>blizko(v,0));
      }
      assert.ok(l.shin.length===3 && l.shin.flat().every(Number.isFinite));
      assert.ok(Number.isFinite(l.clearance));
      if (l.clearance < -1e-7) assert.ok(f.issues.includes('Kolize nohy'));
      blizko(norma(l.pivot,l.hip),28.55);
      blizko(norma(l.hip,l.knee),p.upper);
      if (!f.issues.includes('Mimo dosah')) blizko(norma(l.knee,l.ankle),p.lower);
      blizko(norma(l.ankle,l.foot),9);
      s[0]+=l.force;
      s[1]+=l.force*(l.foot[0]-f.com[0]);
      s[2]+=l.force*(l.foot[1]-f.com[1]);
    });
    blizko(s[0],celkem);
    // Mimo polygon je COP jen nejbližší dosažitelný bod, rovnováha tam není.
    if (f.margin>0) {
      blizko(s[1],0); blizko(s[2],0);
      blizko(f.cop[0],f.com[0]); blizko(f.cop[1],f.com[1]);
    } else assert.ok(f.issues.includes('Nestabilita'));
  }
  assert.equal(vPohybu.size,4);
  const zac=frames[0],kon=frames[frames.length-1];
  assert.ok(zac.legs.every(l=>l.stance && l.foot[0]<0));
  const vyska = p.scene==='step' ? p.height : p.scene==='stairs' ? p.count*p.height : 0;
  blizko(kon.body[2],p.posture+vyska);
  assert.ok(kon.legs.every(l=>l.stance && l.foot[0]>0));
  return frames;
}

const schod=over({});
blizko(Math.min(...schod.map(f=>f.margin)),defaults.shift);
const rovina=over({scene:'flat'});
const vaha=defaults.mass*G/4;
for (const l of rovina[0].legs) {
  blizko(l.force,vaha);
  blizko(l.tau[0],vaha*28.55/1000);
  blizko(l.tau[1],0);
  // Nezávislá kontrola ramene kolena Pythagorovou větou.
  const h=defaults.posture-9;
  const svisle=(h*h+defaults.upper**2-defaults.lower**2)/(2*h);
  const rameno=Math.sqrt(defaults.upper**2-svisle**2);
  blizko(l.tau[2],vaha*rameno/1000);
  assert.ok(l.knee[0]<l.hip[0]);
}
const dvakrat=over({scene:'flat',mass:2*defaults.mass,limit:2*defaults.limit});
blizko(stropy(dvakrat),2*stropy(rovina));
const schody=over({scene:'stairs'});
assert.ok(schody.some(f=>f.legs.some(l=>l.stance && l.foot[2]===2*defaults.height)));
const blok=over({scene:'book',depth:220,height:8});
assert.ok(blok.some(f=>f.legs.every(l=>l.stance && l.foot[2]===8)));
over({scene:'threshold',depth:25,height:8});
// Regrese vůči vrcholům triangulace XGO-lite2.STEP. V uvedených
// okamžicích zasahuje šroub LP do horní plochy překážky. Přímá
// úsečka od kolena k tlapce dříve nehlásila ani jednu z těchto kolizí.
// Porovnáváme výskyt dotyku, nikoli hloubku průniku obálky se sítí.
for (const [scene,depth,t] of [
  ['threshold',15,0.282127], ['threshold',25,0.325464], ['book',220,0.605133]
]) {
  const zaznam=over({scene,depth,height:20},false);
  const snimek=zaznam[Math.round(t*(zaznam.length-1))];
  assert.ok(snimek.legs[0].clearance<0);
  assert.ok(snimek.issues.includes('Kolize nohy'));
}
assert.ok(chyby({scene:'book',depth:160,height:20}).has('Kolize nohy'));
over({load:250},false);
over({offset:-35,bodyLength:151,bodyWidth:70,upper:60,lower:69},false);
const p={...defaults,scene:'stairs'};
assert.deepEqual([-.01,0,159,160,319,320,1000].map(x=>ground(p,x)),[0,20,20,40,40,60,60]);
assert.ok(chyby({height:210}).has('Mimo dosah'));
assert.ok(chyby({height:210}).has('Kolize trupu'));
assert.ok(chyby({height:20,lift:12}).has('Malý zdvih'));
assert.ok(chyby({scene:'threshold',depth:10,stride:24}).has('Došlap na hraně'));
assert.ok(chyby({limit:0.03}).has('Přetížení'));
assert.ok(chyby({shift:0}).has('Nestabilita'));
assert.ok(chyby({load:250}).has('Nestabilita'));
assert.throws(()=>simulate({stride:0}),RangeError);
assert.throws(()=>simulate({height:NaN}),RangeError);
assert.throws(()=>simulate({depth:0}),RangeError);
assert.throws(()=>simulate({scene:'xyz'}),RangeError);
console.log('Luna OK • 5 profilů, 12 momentů, rovnováha, délky, přenosy a mezní případy.');
