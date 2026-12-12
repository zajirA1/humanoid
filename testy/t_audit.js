// Rychlá kontrola vazeb mezi přehrávačem, profily a tiskovými soubory.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const root = path.join(__dirname,'..');
const read = file=>fs.readFileSync(path.join(root,file),'utf8');
const html = read('web/app/emil-h22.html');
const block = /id="h-audit-data">([^<]+)<\/script>/.exec(html);
assert.ok(block, 'Chybí výpočty R17');
const data = JSON.parse(block[1]);
for (const name of ['serva','plasty','korekce']) {
  assert.deepEqual(data[name],JSON.parse(read('zdroj/audit/'+name+'.json')),name);
}
const {serva,plasty,korekce} = data;
const model = read('kontrola/data/model.json').replace(/\r\n/g,'\n');
assert.equal(createHash('sha256').update(model).digest('hex'),serva.model_sha256);
assert.equal(serva.revize,'R17');
const profiles = new Map(serva.profily.map(x=>[x.id,x]));
assert.equal(profiles.size,serva.profily.length);
for(const id of ['prelez-40','prelez-190','chuze-power','chuze-r6','chuze-r7','tanec','sed','vychozi','schody-150','schody-180']) assert.ok(profiles.has(id),id);
for(const angle of [45,90,180,360]) for(const dir of ['left','right']) assert.ok(profiles.has('otoceni-'+angle+'-'+dir));
assert.equal(serva.profily.filter(x=>x.id.startsWith('zvedani-')).length,32);
for(const p of profiles.values()){
  if(!p.osy.length){
    assert.notEqual(p.stav,'v mezi modelu');
    assert.equal(p.maximum_pct,null);
    continue;
  }
  assert.equal(new Set(p.osy.map(a=>a.id)).size,22,p.id);
  assert.equal(p.osy.reduce((a,x)=>a+x.pocet,0),24,p.id);
  if(p.uchop_pct>100 || p.dokoncil===false) assert.notEqual(p.stav,'v mezi modelu',p.id);
}
assert.ok(profiles.get('schody-150').maximum_pct>120);
assert.ok(profiles.get('schody-180').maximum_pct>110);
for(const k of korekce.profily){
  assert.ok(profiles.get(k.id).odchylka_mm<profiles.get(k.zdroj).odchylka_mm);
  assert.equal(k.povel_deg.length,k.casy_s.length);
  assert.ok(k.povel_deg.every(v=>v.length===22 && v.every(Number.isFinite)));
}
assert.equal(plasty.parts.length,new Set(plasty.parts.map(x=>x.id)).size);
const loads = new Set(plasty.profiles.map(x=>x.id));
for(const p of plasty.parts){
  if(p.ratio==null) assert.equal(p.status,'neovereno');
  else {
    assert.ok(loads.has(p.profile),p.name);
    assert.ok(Math.abs(Math.max(...p.loads.map(x=>x.ratio))-p.ratio)<.001,p.name);
  }
  for(const x of p.loads) assert.ok(loads.has(x.id),x.id);
}
const catalog = 'web/app/tisk/pevnost/';
const names = read(catalog+'platne.txt').trim().split(/\r?\n/);
assert.equal(names.length,new Set(names).size);
for(const name of names) {
  assert.match(name,/^(ram-[0-9]{2}(-[lp])?(-[a-z]+)?-etapa[0-9]+|vzorek-[a-z0-9]+(-[a-z0-9]+)*)\.(stl|3mf)$/);
  assert.ok(fs.statSync(path.join(root,catalog,name)).size);
}
for(const name of ['ram-11-l-etapa9.3mf','ram-21-p-etapa9.3mf']) assert.ok(names.includes(name));
console.log('Audit R17 · '+profiles.size+' profilů pohybu, '+plasty.parts.length+' dílů, '+names.length+' souborů pro tisk.');
