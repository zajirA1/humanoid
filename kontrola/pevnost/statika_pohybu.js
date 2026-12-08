// Statika libovolného pohybu (stejné jádro jako simulátor): node statika_pohybu.js <model.json> <vstup.json> <výstup.json>
// vstup: {frames:[{q,rt,fl:[link,x,y,z,...]}]} – fl = body dotyku v souřadnicích článku; výstup: ff (mu 0,02) a tau (mu 0,5) na snímek
const fs=require('fs'),eng=require('../r14engine.js');
const [,,mp,vp,out]=process.argv,M=JSON.parse(fs.readFileSync(mp)),V=JSON.parse(fs.readFileSync(vp));
const mk=mu=>{const e=eng({par:M.PAR,axes:M.AX,P:M.P,links:M.LINKS,lim:M.LIM,mu,servoKg:M.servoKg});e.setEdits(e.mergeEdits(M.zaklad||{},{}));return e};
const E5=mk(0.5),E02=mk(0.02),r=x=>x===null?null:Math.round(x*1e5)/1e5,res={frames:[]};
for(const f of V.frames){const w=E5.fk(f.q,f.rt),s5=E5.statics(w,f.fl),s02=E02.statics(w,f.fl);
 res.frames.push({ff:s02?s02.tau.map(r):null,tau:s5?s5.tau.map(r):null,s50:s5?r(s5.s):null})}
fs.writeFileSync(out,JSON.stringify(res));console.log('statika',V.frames.length,'snímků');
