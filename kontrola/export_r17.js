// Vývoz skutečných drah ovládacích prvků R17. Spuštění: node kontrola/export_r17.js trasy.json [chromium]
const fs = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');

function trasy() {
  const H = window.exportR17;
  const data = {};
  function odeber(name, mode, options = {}, gait) {
    for (const [id, value] of Object.entries(options)) {
      const field = document.getElementById(id);
      field.value = value;
      field.dispatchEvent(new Event('input'));
      field.dispatchEvent(new Event('change'));
    }
    H.choose(mode);
    if (gait) document.querySelector('[data-gait="' + gait + '"]').click();
    const {hz, frames} = H.info();
    const rows = Array.from({length: frames}, (_, i) => H.read(i));
    data[name] = {
      hz, q: rows.map(r => r.q), rt: rows.map(r => r.rt), flags: rows.map(r => r.flags),
      contacts: rows.map(r => r.contacts), faze: rows.map(r => r.phase), statics: H.statics()
    };
  }
  odeber('vychozi', 'home');
  odeber('tanec', 'dance');
  odeber('sed', 'sit');
  for (const h of [150, 180]) odeber('schody-' + h, 'stairs', {height: h});
  for (const angle of [45, 90, 180, 360]) {
    for (const dir of ['left', 'right']) {
      odeber('otoceni-' + angle + '-' + dir, 'turn', {r10TurnAngle: angle, r10Direction: dir, r10Ballast: 0});
    }
  }
  for (const g of ['r7','r6','power']) odeber('chuze-' + g, 'walk', {}, g);
  return JSON.stringify(data);
}

async function main() {
  const [out, executablePath] = process.argv.slice(2);
  if (!out) throw Error('Chybí cesta k výstupnímu JSON.');
  const html = await fs.readFile(path.join(__dirname, '../web/app/emil-h22.html'), 'utf8');
  const marker = "document.documentElement.dataset.ready='true';render();";
  if (html.split(marker).length !== 2) throw Error('Neznámý přehrávač.');
  const hook = "window.exportR17={choose,info,read(i){idx=i;const a=row();return {q:Array.from(a.q),rt:Array.from(a.rt),flags:a.flags,contacts:a.contacts,phase:a.phase}},statics:()=>mode==='stairs'?r9Loads.legacy['s'+height].statics:null};";
  const browser = await chromium.launch({executablePath, args:['--enable-unsafe-swiftshader']});
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'h22-export-'));
  try {
    const file = path.join(dir,'trasy.html');
    await fs.writeFile(file, html.replace(marker, hook + marker));
    const page = await browser.newPage();
    await page.goto(pathToFileURL(file).href, {timeout: 120000});
    await fs.writeFile(out, await page.evaluate(trasy));
  } finally {
    await browser.close();
    await fs.rm(dir, {recursive:true, force:true});
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
