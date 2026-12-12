// Ovládací prvky pouze přesouváme. Původní přehrávač i editor uchovávají jejich stav.
(function pracovniPlocha() {
  const id = key => document.getElementById(key);
  const main = document.querySelector('main');
  const find = sel => main.querySelector(sel);
  const make = (tag, cls, value) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (value !== undefined) el.textContent = value;
    return el;
  };
  function button(label, fn) {
    const b = make('button', '', label);
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  }
  function fold(title, nodes, open = false) {
    const box = make('details', 'h-fold');
    box.append(make('summary', '', title), ...nodes);
    box.open = open;
    return box;
  }
  function tabs(labels, panels, caption, prefix, onChange) {
    const nav = make('div', 'h-tabs ' + prefix);
    nav.setAttribute('role','tablist');
    nav.setAttribute('aria-label',caption);
    const buttons = labels.map((label,i) => {
      const b = button(label, () => show(i));
      b.id = prefix + '-tab-' + i;
      b.setAttribute('role','tab');
      const panel = panels[i];
      if (!panel.id) panel.id = prefix + '-panel-' + i;
      b.setAttribute('aria-controls',panel.id);
      panel.setAttribute('aria-labelledby',b.id);
      panel.setAttribute('role','tabpanel');
      nav.append(b);
      return b;
    });
    function show(i) {
      buttons.forEach((b,k) => {
        b.setAttribute('aria-selected', String(i === k));
        b.tabIndex = i === k ? 0 : -1;
        panels[k].hidden = i !== k;
      });
      if (onChange) onChange(i);
    }
    nav.addEventListener('keydown', e => {
      const i = buttons.indexOf(e.target);
      if (i < 0) return;
      const n = buttons.length;
      const j = {ArrowLeft:(i+n-1)%n, ArrowRight:(i+1)%n, Home:0, End:n-1}[e.key];
      if (j === undefined) return;
      e.preventDefault();
      show(j);
      buttons[j].focus();
    });
    show(0);
    return {nav, show};
  }
  const header = find('header');
  const tools = find('header .row');
  const title = find('header h1');
  title.textContent = 'Emil H22';
  const brand = find('header .brand');
  brand.textContent = 'R17  /  0.24.0';
  title.after(brand);
  const logo = make('span','h-logo');
  logo.setAttribute('aria-hidden','true');
  title.before(logo);
  const assembly = find('.assemblybar');
  const modes = find('nav.bar');
  const layout = find('.layout');
  const side = layout.querySelector('aside');
  const scene = layout.querySelector('section');
  const blocks = [...side.querySelectorAll(':scope > .block')];
  const pages = ['simulace','serva','pevnost-dilu','tisk','dokumentace'].map(key=>{
    const panel = make('div','h-page');
    panel.id = key;
    main.append(panel);
    return panel;
  });
  const [sim, motors, parts, print, history] = pages;
  const pageTabs = tabs(['Simulace','Serva a proudy','Pevnost','Tisk a montáž','Dokumentace'], pages, 'Pracovní plocha', 'h-primary', i=>{
    if (i !== 0 && id('play').textContent !== 'Přehrát' && !id('play').disabled) id('play').click();
    if (i !== 0 && id('r14').classList.contains('open')) id('r14Toggle').click();
    id('r14').hidden = i !== 0;
    if (!i) requestAnimationFrame(() => window.dispatchEvent(new Event('resize')));
  });
  header.insertBefore(pageTabs.nav, tools);
  const downloads = fold('Export', [id('cad'), id('save'), tools.querySelector('[role=status]')]);
  downloads.className = 'h-download';
  tools.append(downloads);
  document.addEventListener('click', e => {
    if (!downloads.contains(e.target) || e.target.closest('button')) downloads.open = false;
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') downloads.open = false;
  });
  const shortcuts = make('div','h-shortcuts');
  shortcuts.append(id('r11Review'), id('r12ShoulderOpen'), id('h22ReportAnchor'));
  const report = id('revR17');
  const notes = find('details.notes');
  const intro = (page, heading, desc) => {
    const box = make('div','h-intro');
    box.append(make('h2','',heading),make('p','',desc));
    page.append(box);
  };
  intro(history,'Dokumentace a revize','Vývoj konstrukce, přehled výpočtů a původní srovnávací sestavy.');
  history.append(shortcuts, report, notes);
  for (const chart of history.querySelectorAll('svg[id$="Chart"]')) {
    chart.addEventListener('click', () => pageTabs.show(0), true);
  }
  const play = id('play');
  new MutationObserver(() => play.classList.toggle('h-playing',play.textContent !== 'Přehrát')).observe(play,{childList:true});
  const views = find('.views');
  const gap = id('r12ReviewPanel');
  const dims = fold('Mezery mezi díly a odstup od schodu', [gap]);
  const currents = id('proudy-serv');
  const action = id('r12Open');
  action.addEventListener('click',()=> { dims.open = true; }, true);
  const toggle = id('r14Toggle');
  const edit = button('Upravit klouby',()=>toggle.click());
  const viewButtons = make('div','h-options');
  viewButtons.append(action, edit);

  sim.append(modes,layout);
  const help = views.nextElementSibling;
  const extras = fold('Nastavení sestavy a ovládání modelu',[assembly,help,id('r8Specs')]);
  const camera = make('div','h-camera');
  camera.append(views);
  const graph = make('div','h-scene');
  id('stage').before(graph);
  graph.append(id('stage'),find('.playbar'),camera);
  const inspector = tabs(['Pohyb','Kloub','Zobrazení'], blocks,'Detail simulace','h-inspector');
  side.prepend(inspector.nav);
  const info = id('climbPanel').querySelector(':scope > p');
  const sensing = id('r11StairSense');
  const setup = fold('Příprava a snímače dlaní',[info,sensing]);
  const events = id('climbMetrics');
  const details = fold('Podrobnosti výstupu',[events]);
  blocks[0].append(setup,details);
  const getMode = () => modes.querySelector('[aria-pressed=true]')?.dataset.mode;
  const joint = id('joint');
  const live = make('div','h-live');
  const label = make('span','','Vybraný pohon');
  const motorName = make('strong');
  const motorLoad = make('span','h-reading');
  const meter = make('div','h-gauge');
  const fill = make('i');
  meter.append(fill);
  live.append(label,motorName,motorLoad,meter,button('Detail pohonu',()=>inspector.show(1)));
  blocks[0].insertBefore(live,id('metrics'));
  const index = make('div','h-actionbar');
  const stageTools = make('div','h-actions');
  stageTools.append(id('r16PartToggle'),id('r16PartCatalog'),id('region'),id('r12WitnessDetail'),id('r10GripView'));
  index.append(stageTools,viewButtons);
  graph.after(index);
  const tempo = id('h22TempoControls');
  blocks[1].prepend(make('p','h-risk h-old','Starý výpočet zatížení je pro R17 neplatný. Výsledek pro levý loket otevři v záložce Serva a proudy.'));
  const timing = fold('Časování a přesnost simulace',[tempo]);
  index.after(timing,dims,extras);
  const risks = make('p','h-risk');
  id('description').after(risks);
  function refreshMode() {
    const mode = getMode();
    const climb = mode === 'climb';
    setup.hidden = details.hidden = timing.hidden = !climb;
    const standard = id('r8Assembly').value === 'r9';
    sim.classList.toggle('h-stairs',standard && mode==='stairs');
    risks.hidden = !standard || !['climb','stairs','pickup','walk','turn'].includes(mode);
    if (mode === 'walk') risks.textContent = 'Chůze se silnějšími kyčlemi míjí cíl o 35 mm. Starší R6 a R7 ztrácejí oporu. V části Serva a proudy najdeš přepočtené varianty.';
    if (mode === 'turn') risks.textContent = 'Při otáčení dosahují serva pracovní meze. Celá otočka o 360° nesplnila cíl ani v jednom směru. Vpravo navíc vychází průhyb nohy těsně nad 10 mm.';
    if (climb && id('r14Height').value !== '210') risks.textContent = 'Změněná výška schodu. Přesný výsledek pro 210 mm již neplatí.';
    else if (climb && id('h22Tempo').value === 'reference') risks.textContent = 'Původní přelez za 190 s. V záložce Serva a proudy najdeš omezení pohonů při tomto tempu.';
    else if (climb) risks.textContent = 'Přelez 210 mm za 40 s má v simulaci odstup 1,6 mm při nejistotě ±2 mm. Kontakt se schodem nelze vyloučit.';
    if (mode === 'stairs') risks.textContent = 'Pouze k rozboru. Při výšce 15 i 18 cm je levý loket přetížen už ve statických polohách. Nepřenášet na robota.';
    if (mode === 'pickup') risks.textContent = 'Výpočet předpokládá uchycení za madlo. Skutečnou sílu sevření je třeba změřit.';
  }
  function reading() {
    const value = id('r10MotorReading').dataset;
    const ratio = parseFloat(value.ratio);
    const torque = parseFloat(value.torque);
    motorName.textContent = joint.selectedOptions[0]?.textContent || 'Vyber kloub';
    motorLoad.textContent = Number.isFinite(ratio) && Number.isFinite(torque)
      ? Math.abs(torque).toLocaleString('cs-CZ',{maximumFractionDigits:3})+' N·m  /  '+Math.round(ratio*100)+' % pracovní meze'
      : 'Moment není dostupný';
    fill.style.width = Number.isFinite(ratio) ? Math.min(100,Math.abs(ratio)*100)+'%' : '0';
    fill.className = ratio >= 1 ? 'h-high' : ratio >= .85 ? 'h-warn' : '';
  }
  new MutationObserver(reading).observe(id('r10MotorReading'),{attributes:true,attributeFilter:['data-ratio','data-torque','data-motor']});
  new MutationObserver(refreshMode).observe(modes,{subtree:true,attributes:true,attributeFilter:['aria-pressed']});
  modes.addEventListener('click',()=>inspector.show(0));
  id('r8Assembly').addEventListener('change',refreshMode);
  for (const key of ['r14Height','h22Tempo']) id(key).addEventListener('change',refreshMode);
  const mobile = picker('Pohyb', [...modes.querySelectorAll('[data-mode]')].map(b=>({id:b.dataset.mode,name:b.textContent})),key=>modes.querySelector('[data-mode="'+key+'"]').click());
  mobile.label.classList.add('h-mobile');
  modes.before(mobile.label);
  mobile.select.value=getMode();
  new MutationObserver(()=>{mobile.select.value=getMode()}).observe(modes,{subtree:true,attributes:true,attributeFilter:['aria-pressed']});
  joint.addEventListener('change',reading);
  refreshMode();
  reading();
  // Zachování vnořených zpráv včetně všech tiskových odkazů a obrázků.
  const source = id('pevnost');
  const printBox = make('div','h-reports');
  const designBox = make('div','h-reports');
  const archive = make('div','h-reports');
  const sections = [];
  let section;
  for (const node of [...source.children]) {
    if (node.matches('h3,h4')) {
      section = {title:node.textContent.trim(), nodes:[]};
      sections.push(section);
    } else if (section) section.nodes.push(node);
  }
  for (const item of sections) {
    const isPrint = /^(Tiskový katalog|Pořadí montáže|Zkoušky skutečného)/.test(item.title);
    const old = /etapa 1|etapa 2|^Pád ze stoje|^Obálka|^Zvednutí ze země přímo|^Stav nosných|^Zatížení kloubů|^Etapy přepracování/.test(item.title);
    const dest = isPrint ? printBox : old ? archive : designBox;
    dest.append(fold(item.title,item.nodes,/^Tiskový katalog/.test(item.title)));
  }
  source.replaceChildren(designBox);
  history.append(fold('Archiv výpočtů a původní rámy R16',[archive]));
  intro(print,'Tisk a montáž','Katalog rámů R17, vzorky pro zkoušky PETG a pořadí montáže.');
  const findParts = make('input','h-find');
  findParts.type = 'search';
  findParts.placeholder = 'Hledat díl nebo soubor…';
  findParts.setAttribute('aria-label','Hledat v tiskovém katalogu');
  const hits = make('span','h-count');
  hits.setAttribute('aria-live','polite');
  if(location.protocol==='file:') {
    for(const a of printBox.querySelectorAll('a[href^="index.php?data=tisk-pevnost&file="]')) {
      const file=new URL(a.href).searchParams.get('file');
      if(file && /^[a-zA-Z0-9._-]+$/.test(file)) a.href='./tisk/pevnost/'+file;
    }
  }
  const files = printBox.querySelector('table');
  if (files) {
    const rows = [...files.tBodies[0].rows];
    const filter = () => {
      let count = 0;
      for (const row of rows) {
        const words = row.textContent + ' ' + [...row.querySelectorAll('a')].map(a=>a.href).join(' ');
        row.hidden = !normalize(words).includes(normalize(findParts.value));
        if (!row.hidden) count++;
      }
      hits.textContent = count + ' z ' + rows.length + ' položek';
    };
    findParts.addEventListener('input',filter);
    filter();
    files.parentElement.before(findParts,hits);
  }
  print.append(make('p','h-risk','Katalog obsahuje původní geometrii R17. U dílů s překročenou mezí nejprve prověř navrženou úpravu v záložce Pevnost. R16 je pouze ke zkoušce sestavení.'),printBox);
  const fingers = make('section','h-audit');
  fingers.append(make('h3','','Nové tiskové projekty · prsty R18'),make('p','','Podélná orientace v rovině vrstev. Pro odhad blokování XL330 vychází využití 60,3 % proti 160,8 % při svislém tisku. Před nasazením zkontroluj v náhledu sliceru vrstvy a otvory, potom vyzkoušej pevnost a sevření samostatně.'));
  const links=make('div','h-shortcuts');
  for(const [key,side] of [['11-l','Levý'],['21-p','Pravý']]){
    const link=make('a','h-file',side+' prst · 3MF');
    const file='ram-'+key+'-etapa9.3mf';
    link.href=(location.protocol==='file:'?'./tisk/pevnost/':'index.php?data=tisk-pevnost&file=')+file;
    link.download=file;
    links.append(link);
  }
  fingers.append(links);
  printBox.before(fingers);
  intro(motors,'Zatížení serv','Výchozí sestava R17 · 3,80 kg · 22 os a 24 serv. Vyber úkon a rozbal pohon pro podrobnosti.');
  intro(parts,'Pevnost dílů','Porovnání výpočtu s návrhovými mezemi. Pevnost vytištěného PETG a vůle ve spojích vyžadují měření.');
  const audit = JSON.parse(id('h-audit-data').textContent);
  function normalize(value) {
    return String(value).normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase();
  }
  function num(v,d=2) {
    return Number.isFinite(v) ? v.toLocaleString('cs-CZ',{maximumFractionDigits:d}) : '—';
  }
  function fields(pairs) {
    const grid = make('dl','h-grid');
    for (const [k,v] of pairs) {
      const cell = make('div');
      cell.append(make('dt','',k),make('dd','',v));
      grid.append(cell);
    }
    return grid;
  }
  function chartRow(name, note, ratio, extra, status) {
    const row = make('details','h-row');
    const summary = make('summary');
    const title = make('span');
    title.append(make('strong','',name),make('small','',note));
    const graph = make('span','h-track');
    const bar = make('i',ratio >= 100 ? 'h-high' : ratio >= 85 ? 'h-warn' : '');
    if (Number.isFinite(ratio)) bar.style.width = Math.min(100,Math.max(0,ratio))+'%';
    else bar.style.width='0';
    graph.append(bar);
    summary.append(title,graph,make('b','',Number.isFinite(ratio)?num(ratio,1)+' %':'—'),make('span','h-state',status));
    row.append(summary,extra);
    return row;
  }
  function list(texts) {
    const ul = make('ul');
    for (const text of texts) ul.append(make('li','',text));
    return ul;
  }
  function picker(caption, items, change) {
    const label = make('label','h-picker',caption);
    const select = make('select');
    const groups = new Map();
    items.forEach(item=>{
      if(!item.group) return select.add(new Option(item.name,item.id));
      if(!groups.has(item.group)){
        const group = make('optgroup');
        group.label = item.group;
        select.append(group);
        groups.set(item.group, group);
      }
      groups.get(item.group).append(new Option(item.name,item.id));
    });
    select.addEventListener('change',()=>change(select.value));
    label.append(select);
    return {label,select};
  }
  function download(name, data) {
    const link = make('a');
    link.download = name;
    link.href = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  }
  // H22-VYSLEDKY
  parts.append(make('h3','','Původní výpočty a postup ověření'),make('p','h-risk','Zprávy z dřívějších etap zachycují tehdejší předpoklady. Využití výplně a opravená zatížení najdeš ve výpočtu výše.'),source);
  const clock = make('div','h-summary');
  const jump = button('Zpět k přehrávání',()=>pageTabs.show(0));
  const subtitle = make('p');
  const updateSource = () => {
    subtitle.textContent = 'Proud podle přehrávače, nezávisle na výběru výše · ' + (modes.querySelector('[aria-pressed=true]')?.textContent || '') + ' · ' + id('time').textContent;
  };
  new MutationObserver(updateSource).observe(id('time'),{childList:true,subtree:true,characterData:true});
  updateSource();
  clock.append(subtitle,jump);
  motors.append(clock,currents);
  id('proudy-skok').addEventListener('click',()=>pageTabs.show(0));
  function fromHash() {
    const key = location.hash.slice(1);
    if (!key) return;
    const target = id(key);
    const i = pages.findIndex(page=>page===target || page.contains(target));
    if (i < 0) return;
    pageTabs.show(i);
    for (let p = target.parentElement; p && p!==main; p=p.parentElement) {
      if (p.tagName==='DETAILS') p.open=true;
    }
    target.scrollIntoView();
  }
  window.addEventListener('hashchange',fromHash);
  fromHash();
  document.documentElement.classList.add('h-ready');
})();
