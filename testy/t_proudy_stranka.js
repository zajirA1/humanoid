// Spuštění: node testy/t_proudy_stranka.js [stranka.html] [cesta/k/chromiu]
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {inflateRawSync} = require('node:zlib');
const {chromium} = require('playwright');
const {estimateFrame} = require('../zdroj/proudy/model.js');

async function proverStranku() {
  const soubor = process.argv[2] || path.join(__dirname, '../web/app/emil-h22.html');
  const browser = await chromium.launch({
    executablePath: process.argv[3] || undefined,
    args: ['--disable-dev-shm-usage', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']
  });
  try {
    const page = await browser.newPage({viewport: {width: 1280, height: 900}});
    const chyby = [];
    page.on('pageerror', e => chyby.push(String(e)));
    await page.goto(pathToFileURL(path.resolve(soubor)).href, {timeout: 90000});
    await page.waitForSelector('html.h-ready[data-ready="true"]');
    const slider = page.locator('#slider');

    async function rezim(hodnota) {
      await page.locator(`[data-mode="${hodnota}"]`).evaluate(el => el.click());
    }
    async function snimek(index) {
      await slider.evaluate((el, i) => {
        el.value = i;
        el.dispatchEvent(new Event('input', {bubbles: true}));
      }, index);
    }
    async function proudy() {
      return page.locator('#proudy-serv').evaluate(panel => {
        function cislo(el, atribut) {
          return el.hasAttribute(atribut) ? Number(el.getAttribute(atribut)) : null;
        }
        return {
          ft: cislo(panel.querySelector('#proudy-feetech'), 'data-value'),
          xl: cislo(panel.querySelector('#proudy-xl'), 'data-value'),
          w: cislo(panel.querySelector('#proudy-vykon'), 'data-value'),
          metoda: panel.querySelector('#proudy-metoda').textContent.trim(),
          radky: [...panel.querySelectorAll('#proudy-serva tbody tr')].map(tr => ({
            model: tr.dataset.model, osa: Number(tr.dataset.joint), proud: cislo(tr, 'data-current')
          }))
        };
      });
    }
    function overSoucet(v) {
      assert.equal(v.radky.length, 24);
      assert.equal(v.radky.filter(r => r.osa === 3).length, 2);
      assert.equal(v.radky.filter(r => r.osa === 13).length, 2);
      const soucty = {ft: 0, xl: 0};
      for (const r of v.radky) {
        assert.ok(Number.isInteger(r.osa) && r.osa >= 0 && r.osa < 22);
        assert.ok(Number.isFinite(r.proud) && r.proud >= 0, JSON.stringify(r));
        soucty[r.model === 'XL330-M288-T' ? 'xl' : 'ft'] += r.proud;
      }
      assert.ok(Math.abs(soucty.ft - v.ft) < .02);
      assert.ok(Math.abs(soucty.xl - v.xl) < .01);
      assert.ok(Math.abs(12 * v.ft + 5 * v.xl - v.w) < .12);
      assert.ok(v.metoda.length);
    }
    for (const rez of ['home', 'walk', 'stairs', 'climb', 'sit', 'dance', 'turn', 'pickup']) {
      await rezim(rez);
      const konec = Number(await slider.getAttribute('max'));
      const prostredni = Math.floor(konec * .43);
      await snimek(prostredni);
      const v = await proudy();
      if (rez === 'stairs') {
        assert.deepEqual([v.ft,v.xl,v.w],[null,null,null], 'Staré průběhy proudu se nesmějí vydávat za údaje pro R17');
        continue;
      }
      overSoucet(v);
      const souhrn = page.locator('#proudy-spicka[data-value]');
      await souhrn.waitFor({state: 'attached', timeout: 90000});
      assert.ok(Number(await souhrn.getAttribute('data-value')) >= v.ft - .000001);
      console.log(`${rez} · snímek ${prostredni}/${konec} · Feetech ${v.ft.toFixed(2)} A, XL ${v.xl.toFixed(2)} A, ${v.w.toFixed(2)} W. ${await souhrn.textContent()}`);
    }

    await rezim('climb');
    const tempo = page.locator('#h22Tempo');
    await tempo.evaluate(el=>el.closest('details').open=true);
    await tempo.selectOption('vybrany');
    await snimek(250);
    const rychlost1 = await proudy();
    overSoucet(rychlost1);
    await page.locator('#speed').selectOption('10');
    await snimek(250);
    assert.deepEqual(await proudy(), rychlost1, 'Rychlost prohlížení mění výsledky téhož povelu');
    await tempo.selectOption('reference');
    await snimek(250);
    const pomalejsi = await proudy();
    overSoucet(pomalejsi);
    assert.notEqual(pomalejsi.ft, rychlost1.ft, 'Dvě různá fyzická tempa mají totožný výsledek');
    await snimek(1140);
    overSoucet(await proudy()); // 190 s, poslední synchronní vzorek.
    await tempo.selectOption('vybrany');
    await snimek(250);
    overSoucet(await proudy());
    // Každý řádek dynamického záznamu vznikl v jediném časovém kroku. Čas a
    // hodnotu špičky získáme přímo ze vzorků, bez použití agregace přehrávače.
    const data = await page.locator('#proudy-data-vybrany').textContent();
    const zaznam = JSON.parse(inflateRawSync(Buffer.from(data.trim(), 'base64')));
    let spicka = -Infinity, cas = null, maxKycelL = 0, maxKrk = 0;
    for (let i = 0; i < zaznam.casy_s.length; i++) {
      const vzorek = estimateFrame(zaznam.moment[i], zaznam.omega[i]);
      const proud = vzorek.feetechA;
      const proudKycelL = vzorek.motors.filter(m => [2, 3, 4].includes(m.joint))
        .reduce((a, m) => a + m.currentA, 0);
      maxKycelL = Math.max(maxKycelL, proudKycelL);
      maxKrk = Math.max(maxKrk, vzorek.motors[0].currentA);
      if (proud > spicka) {
        spicka = proud;
        cas = zaznam.casy_s[i];
      }
    }
    const vysledek = page.locator('#proudy-spicka[data-value]');
    await vysledek.waitFor({state: 'attached', timeout: 90000});
    assert.ok(Math.abs(Number(await vysledek.getAttribute('data-value')) - spicka) < .000001);
    assert.ok(Math.abs(Number(await vysledek.getAttribute('data-time')) - cas) < .000001);
    await page.locator('#h-primary-tab-1').click();
    const kanal = page.locator('#proudy-kanal');
    assert.equal(await kanal.locator('option').count(), 32); // 2 napětí + 6 větví + 24 jednotlivých serv
    const cary = new Set();
    for (const [klic, maximum] of [['0', spicka], ['3', maxKycelL], ['9', maxKrk]]) {
      await kanal.selectOption(klic);
      const info = await page.locator('#proudy-kanal-info').textContent();
      const ampery = Number(info.match(/maximum\s+([0-9.,]+)\s*A/)[1].replace(',', '.'));
      assert.ok(Math.abs(ampery - maximum) <= .005001, info);
      cary.add(await page.locator('#proudy-graf .proudy-krivka').getAttribute('d'));
    }
    assert.equal(cary.size, 3, 'Přepínání grafu musí změnit kresbu');
    assert.ok(await page.locator('#serva #proudy-serv').isVisible());
    await page.locator('#h-profile').selectOption('schody-150');
    assert.match(await page.locator('#serva .h-audit').innerText(),/123[,.]38/);
    await page.locator('#h-profile').selectOption('prelez-40');
    assert.equal(await page.locator('#serva .h-row').count(),22);
    await page.locator('#serva .h-shortcuts button').first().click();
    assert.equal(await page.locator('#h-loadcase').inputValue(),'prelez-40');
    await page.locator('#pevnost-dilu .h-find').fill('stehenní');
    assert.equal(await page.locator('#pevnost-dilu .h-audit > div:last-child .h-row').count(),2);
    await page.locator('#h-primary-tab-1').click();
    await page.setViewportSize({width: 390, height: 844});
    await page.locator('#proudy-detail summary').click();
    await page.locator('#proudy-podil').selectOption('0.5');
    const stejne = await proudy();
    overSoucet(stejne);
    for (const osa of [3, 13]) {
      const par = stejne.radky.filter(r => r.osa === osa);
      assert.equal(par[0].proud, par[1].proud);
    }
    const sirka = await page.locator('#proudy-serv').evaluate(el => ({
      panel: el.getBoundingClientRect().width, okno: document.documentElement.clientWidth
    }));
    assert.ok(sirka.panel <= sirka.okno + 1, JSON.stringify(sirka));
    assert.equal(await page.locator('#proudy-graf').count(), 1);
    assert.equal(await page.locator('#proudy-spicka').count(), 1);
    for (const width of [360, 768, 1210]) {
      await page.setViewportSize({width,height:840});
      for(let i=0;i<5;i++){
        await page.locator('#h-primary-tab-'+i).click();
        const sizes=await page.evaluate(()=>[document.documentElement.clientWidth,document.documentElement.scrollWidth]);
        assert.ok(sizes[1]<=sizes[0]+1, 'Přetečení záložky '+i+' při šířce '+width+' · '+sizes.join('/'));
        assert.equal(await page.locator('.h-page:visible').count(),1);
      }
    }
    await page.locator('#h-primary-tab-3').click();
    await page.locator('#tisk .h-find').fill('steh');
    assert.ok(await page.locator('#tisk tbody tr:visible').count()>0);
    const lokalni=await page.locator('#tisk a[href*="tisk/pevnost"]').evaluateAll(links=>links.map(a=>a.href));
    assert.ok(lokalni.length>=58,lokalni.length);
    for(const url of lokalni) assert.ok(require('node:fs').existsSync(new URL(url)),url);
    await page.locator('#h-primary-tab-0').click();
    await rezim('pickup');
    const change=async(key,value)=>page.locator('#'+key).evaluate((el,val)=>{
      el.value=val;
      el.dispatchEvent(new Event('input',{bubbles:true}));
      el.dispatchEvent(new Event('change',{bubbles:true}));
    },value);
    await change('r17ZvVyska','40');
    await change('r10Mass','250');
    await change('r17ZvRuce','right');
    assert.match(await page.locator('#r10Result').textContent(),/106[,.]1 %/);
    await page.locator('#simulace').getByText('Výpočet pro tento úkon',{exact:true}).click();
    assert.equal(await page.locator('#h-profile').inputValue(),'zvedani-40-250-prava');
    assert.match(await page.locator('#serva .h-audit').innerText(),/přetížení/);
    await page.locator('#h-primary-tab-0').click();
    await change('r17ZvRuce','both');
    await change('r10Mass','225');
    assert.match(await page.locator('#r10Result').textContent(),/chybí přesná/);
    await page.locator('#simulace').getByText('Výpočet pro tento úkon',{exact:true}).click();
    assert.match(await page.locator('#serva .h-audit').innerText(),/nemá vlastní výpočet/);
    await page.locator('#h-primary-tab-0').click();
    await rezim('climb');
    await snimek(0);
    await page.locator('#speed').selectOption('1');
    await page.locator('#play').click();
    await page.waitForFunction(()=>Number(document.getElementById('slider').value)>0,null,{timeout:5000});
    await page.locator('#h-primary-tab-2').click();
    assert.equal(await page.locator('#play').textContent(),'Přehrát');
    await page.locator('#h-primary-tab-0').click();
    await page.locator('#r16PartCatalog').click();
    assert.ok(await page.locator('#r16PartDialog').isVisible());
    await page.keyboard.press('Escape');
    console.log('Záložky, tiskové soubory, úchop, přehrávání a katalog dílů v pořádku.');
    assert.deepEqual(chyby, []);
  } finally {
    await browser.close();
  }
}
proverStranku().catch(e => { console.error(e); process.exitCode = 1; });
