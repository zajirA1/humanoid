  // Vypočtené případy jsou neměnné. Volby v přehrávači je nepřepisují.
  const s = audit.serva, p = audit.plasty;
  const pct = value => Number.isFinite(value) ? num(value,2)+' %' : '—';
  const unit = (value,suffix,d=2) => Number.isFinite(value) ? num(value,d)+' '+suffix : '—';
  const impacts = s.profily.filter(x=>x.typ==='ráz').map(x=>({id:x.id,name:x.nazev}));
  const states = [...p.profiles,...impacts.filter(x=>!p.profiles.some(y=>y.id===x.id))];
  const caseNames = new Map(states.map(v=>[v.id,v.name]));
  const readable = v=>caseNames.get(v) || s.profily.find(x=>x.id===v)?.nazev || v;
  const sorted = rows=>rows.sort((a,b)=>(b.ratio??-1)-(a.ratio??-1));
  const openTab = i=>{pageTabs.show(i);main.scrollIntoView()};
  const controls = make('div','h-filters');
  const results = make('div');
  const card = make('section','h-audit');
  function groupName(key){
    if(key.startsWith('e7-')) return 'Archiv · etapa 7';
    if(key.startsWith('zvedani-')) return 'Zvedání · '+key.split('-')[1]+' mm';
    return ({prelez:'Přelez',statika:'Statika přelezu',vstavani:'Vstávání',vstat:'Vstávání',otoceni:'Otočení',pad:'Ráz při pádu',chuze:'Chůze',schody:'Schody s opěrami'})[key.split('-')[0]]||'Ostatní';
  }
  const options = s.profily.map(v=>({id:v.id,name:v.nazev,group:groupName(v.id)}));
  const order=new Intl.Collator('cs',{numeric:true});
  const groups=[...new Set(options.map(x=>x.group))];
  options.sort((a,b)=>groups.indexOf(a.group)-groups.indexOf(b.group)||order.compare(a.name,b.name));
  const profile = picker('Úkon pro výpočet',options,showMotors);
  profile.select.value='prelez-40';
  profile.select.id = 'h-profile';
  const modeKey = () => {
    const key = getMode();
    const val = name => id(name).value;
    if(val('r8Assembly')!=='r9' || window.h22Odchylka?.() || (['pickup','turn'].includes(key) && Number(val('r10Ballast')))) return '';
    if(key==='climb'){
      const tempo=val('h22Tempo')==='vybrany'?40:190;
      return 'prelez-'+tempo+(val('r14Height')==='210'?'':'-'+val('r14Height'));
    }
    if(key==='walk') return 'chuze-'+find('[data-gait][aria-pressed=true]')?.dataset.gait;
    if(key==='stairs') return 'schody-'+val('height');
    if(key==='turn') return 'otoceni-'+val('r10TurnAngle')+'-'+val('r10Direction');
    if(key==='pickup') return 'zvedani-'+val('r17ZvVyska')+'-'+val('r10Mass')+'-'+(val('r17ZvRuce')==='both'?'obe':'prava');
    return {dance:'tanec',sit:'sed',home:'vychozi'}[key];
  };
  function chooseProfile(key) {
    if (!s.profily.some(v=>v.id===key)) return false;
    profile.select.value=key;
    showMotors();
    return true;
  }
  const msg = make('p','h-risk');
  msg.hidden=true;
  msg.setAttribute('role','status');
  controls.append(profile.label,button('Podle simulace',()=>{
    if (!chooseProfile(modeKey())) {
      msg.textContent='Pro toto nastavení chybí přesný výpočet. Níže zůstává dříve vybraný úkon.';
      msg.hidden=false;
    }
  }),button('Stáhnout data serv',()=>download('emil-r17-serva.json',s)));
  const references = make('ul');
  s.zdroje.forEach(item=>{
    const a=make('a','',item.nazev);
    a.href=item.url; a.target='_blank'; a.rel='noreferrer';
    const li=make('li'); li.append(a); references.append(li);
  });
  const how = fold('Postup výpočtu, omezení a zdroje',[list(s.metoda),list(s.omezeni),references]);
  const actions = make('div','h-shortcuts');
  function showMotors() {
    msg.hidden=true;
    const c=s.profily.find(v=>v.id===profile.select.value);
    const axes=c.osy||[];
    const cells=[['Výsledek',c.stav],['Nejvyšší využití osy',pct(c.maximum_pct)],['Kritická osa',c.kriticka_osa||'—'],['Výpočet',c.typ+' · '+num(c.vzorky,0)+' vzorků']];
    if(Number.isFinite(c.na_mezi_pct)) cells.push(['Čas na mezi',pct(c.na_mezi_pct)]);
    if(Number.isFinite(c.uchop_pct)) cells.push(['Sevření třením',pct(c.uchop_pct)]);
    if(Number.isFinite(c.odchylka_mm)) cells.push(['Odchylka',unit(c.odchylka_mm,'mm')]);
    if(Number.isFinite(c.pad_s)) cells.push([c.pad_s<0?'Odchylka před startem':'Ztráta opory',unit(Math.abs(c.pad_s),'s')]);
    const note=make('p',c.stav==='v mezi modelu'||c.dokoncil?'':'h-risk',c.poznamka);
    results.replaceChildren(fields(cells),note);
    if(c.na_mezi_pct>0) results.append(make('p','h-risk','Při dosažení meze regulátor omezí moment. Pohon v takové chvíli nemá rezervu pro přesné sledování dráhy.'));
    if(c.navrh_opory) results.append(make('h3','','Návrh opory · pouze statika'),fields([['Posun k lokti',unit(c.navrh_opory.posun_mm,'mm')],['Původní maximum',pct(c.maximum_pct)],['S posunutou oporou',pct(c.navrh_opory.maximum_pct)],['Počet poloh',num(c.navrh_opory.poloh)]]));
    const flex=p.chains[c.id]?.filter(x=>x.ratio>1);
    if(flex?.length) results.append(make('p','h-risk','Průhyb nad mezí · '+flex.map(x=>x.name+' '+unit(x.mm,'mm',3)+' z '+unit(x.limitMm,'mm')).join(', ')+'.'));
    if(!axes.length) results.append(make('p','h-risk','Pohyb neposkytl použitelný záznam os. Nelze z něj určit rezervu motorů.'));
    if(/^schody-(150|180)$/.test(c.id)) results.append(make('p','h-risk','Pouze k rozboru. Pracovní mez je překročena i bez zrychlení. Je potřeba změnit oporu ruky a rozložení váhy.'));
    actions.replaceChildren();
    if(caseNames.has(c.id)) actions.append(button('Namáhání dílů při úkonu',()=>{loadCase.select.value=c.id; scope.select.value='all'; search.value=''; showParts(); openTab(2)}));
    actions.append(button('Proud v přehrávači ↓',()=>currents.scrollIntoView()));
    results.append(actions);
    if(axes.length) results.append(make('h3','','Využití pracovní meze'));
    for (const axis of [...axes].sort((a,b)=>b.vyuziti_pct-a.vyuziti_pct)) {
      const body=make('div');
      const pairs=[['Špička',unit(axis.spicka_Nm,'N·m',4)],['Pracovní mez',unit(axis.limit_Nm,'N·m',4)],['Efektivní moment',unit(axis.rms_Nm,'N·m',4)],['Čas maxima využití',unit(axis.cas_s,'s',3)]];
      if(Number.isFinite(axis.pozadavek_PD_Nm)) pairs.push(['Požadavek regulátoru',unit(axis.pozadavek_PD_Nm,'N·m',3)],['Čas omezení',pct(axis.omezeni_pct)]);
      body.append(fields(pairs));
      if(axis.pocet===2) body.append(make('p','','Dvojice serv s uvažovaným rozdělením zatížení 70 ku 30.'));
      results.append(chartRow(axis.nazev,axis.pocet+' × '+axis.servo,axis.vyuziti_pct,body,axis.stav));
    }
  }
  card.append(controls,msg,results);
  motors.append(card,how);
  if(audit.korekce?.profily?.length){
    const c=audit.korekce;
    const tests=make('div');
    tests.append(make('p','h-risk',c.upozorneni));
    for(const trial of c.profily){
      const x=s.profily.find(v=>v.id===trial.id);
      if(!x) continue;
      const base=s.profily.find(v=>v.id===trial.zdroj);
      tests.append(make('h4','',x.nazev),fields([['Původní odchylka',unit(base?.odchylka_mm,'mm')],['Po úpravě',unit(x.odchylka_mm,'mm')],['Čas na mezi',pct(x.na_mezi_pct)],['Výsledek',x.stav]]),
        button('Zobrazit pohony',()=>{chooseProfile(x.id);openTab(1)}));
    }
    tests.append(make('p','','Výchozí přehrávač používá původní pohyby R17.'),button('Stáhnout varianty pro simulaci',()=>download('emil-r18-korekce.json',c)));
    motors.insertBefore(fold('Návrhy R18 · upravená chůze a otočení',[tests]),card);
  }
  const grip=make('div');
  const sliders=make('div','h-sliders');
  const gripOut=make('div');
  function gripSlider(title,min,max,step,value) {
    const label=make('label','h-picker',title), output=make('output');
    const slider=make('input');
    slider.type='range'; slider.min=min; slider.max=max; slider.step=step; slider.value=value;
    slider.setAttribute('aria-label',title);
    const update=()=>{output.value=num(+slider.value)};
    update(); slider.addEventListener('input',()=>{update(); calcGrip()});
    label.append(output,slider); sliders.append(label); return slider;
  }
  const mass=gripSlider('Břemeno (g)',0,1000,5,250);
  const mu=gripSlider('Součinitel tření',.1,1,.05,.5);
  const reserve=gripSlider('Součinitel bezpečnosti',1,3,.1,1.5);
  function calcGrip(){
    const maxG=2*mu.value*.104*1000/(.045*9.80665*reserve.value);
    gripOut.replaceChildren(fields([['Jedna ruka',unit(maxG,'g',1)],['Obě ruce',unit(maxG*2,'g',1)],['Využití jedné ruky',pct(100*mass.value/maxG)],['Využití obou rukou',pct(50*mass.value/maxG)]]));
    gripOut.append(make('p',mass.value>2*maxG?'h-risk':'','Výpočet samotného sevření se dvěma třecími plochami na ruku, ramenem 45 mm a mezí 0,104 N·m. Nezahrnuje pohyb, pevnost prstů ani rovnováhu. Výsledky úkonů výše se nemění.'));
  }
  calcGrip();
  grip.append(sliders,gripOut);
  motors.append(fold('Kalkulačka úchopu pro jednu a obě ruce',[grip]));
  const strength=make('section','h-audit');
  const query=make('div','h-filters');
  const loadCase=picker('Zatěžovací stav',[{id:'all',name:'Nejhorší případ bez pádu'},...states.map(x=>({...x,group:groupName(x.id)}))],showParts);
  loadCase.select.id='h-loadcase';
  const search=make('input','h-find');
  search.setAttribute('aria-label','Hledat konstrukční díl');
  search.type='search'; search.placeholder='Hledat díl, materiál nebo stranu…';
  search.addEventListener('input',showParts);
  const scope=picker('Zobrazit',[{id:'all',name:'Všechny díly'},{id:'fail',name:'Překročení'},{id:'missing',name:'Bez podkladů'}],showParts);
  query.append(loadCase.label,search,scope.label);
  const partRows=make('div');
  const impactWarning=make('p','h-risk','Rázový výpočet používá zjednodušený model a vzorkování 100 Hz. Skutečná špička může být vyšší. Pády jsou mimo běžnou obálku.');
  const chainBox=make('div');
  const warning=make('p','h-risk','Překročení výpočtové meze vyžaduje úpravu nebo další ověření. Obálka může sčítat maxima z různých okamžiků. Chybějící údaje nejsou nulové zatížení.');
  strength.append(query,warning,impactWarning,partRows);
  const scopeNote = make('p','h-risk','U skříně trupu vyšlo natočení levého ramene 0,785° při mezi 0,5°. Před zatížením ověř spoj desek a tuhost úchytu. Uváděné využití materiálu tento úhel nezahrnuje.');
  parts.append(scopeNote);
  function showParts(){
    const key=loadCase.select.value;
    impactWarning.hidden=!key.startsWith('pad-');
    warning.hidden=!impactWarning.hidden;
    const cases=sorted(p.parts.map(part=>{
      const v=key==='all'?part:part.loads?.find(item=>item.id===key) || part.impacts?.find(item=>item.id===key);
      const side=part.side && !/· (levý|pravý)/i.test(part.name)?' · '+part.side:'';
      return {part,name:part.name+side,v,ratio:v?.ratio??null};
    }));
    const failed=cases.filter(x=>x.ratio>1).length;
    const missing=cases.filter(x=>x.ratio===null).length;
    const selected=cases.filter(x=>{
      if(scope.select.value==='fail' && !(x.ratio>1)) return false;
      if(scope.select.value==='missing' && x.ratio!==null) return false;
      return normalize([x.name,x.part.id,x.part.material].join(' ')).includes(normalize(search.value));
    });
    partRows.replaceChildren(fields([['Nad mezí',num(failed)],['V mezi odhadu',num(cases.length-failed-missing)],['Bez podkladů',num(missing)],['Ve výběru',num(selected.length)+' / '+num(cases.length)]]));
    const links=make('div','h-shortcuts');
    if(s.profily.some(x=>x.id===key)) links.append(button('Serva při tomto úkonu',()=>{chooseProfile(key);openTab(1)}));
    links.append(button('Stáhnout data dílů',()=>download('emil-r17-plasty.json',p)));
    partRows.append(links,make('h3','','Využití meze materiálu'));
    if(!selected.length) partRows.append(make('p','','Žádný díl neodpovídá filtru.'));
    for(const {part,name,v,ratio} of selected){
      const body=make('div');
      const label=ratio===null?'bez podkladů':ratio>1?'nad mezí':'odhad v mezi';
      const load=key==='all'?part.loads?.find(x=>x.id===part.profile):v;
      const title=ratio===null?'Chybí výpočet':readable(key==='all'?part.profile:key)+(Number.isFinite(v.simultaneousRatio)?(key==='all'?' · nejhorší dostupný souběh ':' · souběh ')+pct(100*v.simultaneousRatio):'');
      const specs=[['Materiál',part.material||'—'],['Napětí',unit(v?.peakMpa,'MPa',3)],['Mez',unit(v?.limitMpa,'MPa',3)]];
      for(const [key,caption,suffix] of [['forceN','Síla','N'],['torqueNm','Moment','N·m'],['zMm','Poloha řezu','mm'],['sectionMm2','Plocha','mm²'],['modulusMm3','Průřezový modul','mm³']]){
        if(Number.isFinite(load?.[key])) specs.push([caption,unit(load[key],suffix,3)]);
      }
      body.append(fields(specs),make('p','',part.note||''));
      if(Number.isFinite(v?.simultaneousRatio)){
        body.append(make('h4','',key==='all'?'Nejhorší souběh z dostupných časových průběhů':'Souběžné síly ve stejném okamžiku'),fields([['Pohyb',readable(v.simultaneousProfile || key)],['Napětí',unit(v.simultaneousMpa,'MPa',3)],['Využití',pct(100*v.simultaneousRatio)],['Čas',unit(v.timeS,'s')],['Poloha řezu',unit(v.simultaneousZMm,'mm')]]));
      }
      const r=part.reinforcement;
      if(r) body.append(make('h4','','Zkušební zesílení · '+readable(r.profile)),fields([['Začátek',unit(r.fromZmm,'mm')],['Konec',unit(r.toZmm,'mm')],['Původní napětí',unit(r.oldMpa,'MPa')],['Nové napětí',unit(r.newMpa,'MPa')],['Nárůst hmotnosti',unit(r.addedG,'g')],['Využití po úpravě',pct(100*r.ratio)]]));
      partRows.append(chartRow(name,title,ratio===null?null:ratio*100,body,label));
    }
    const chains=p.chains[key];
    chainBox.replaceChildren();
    chainBox.hidden=!chains;
    if(chains) chainBox.append(fold('Odhad průhybu končetin',chains.map(x=>chartRow(x.name,unit(x.mm,'mm')+' z '+unit(x.limitMm,'mm'),x.ratio*100,fields([['Čas',unit(x.timeS,'s')]]),x.ratio>1?'nad mezí':'odhad v mezi')),true));
  }
  strength.insertBefore(chainBox,partRows);
  parts.append(strength,fold('Jak číst výsledky pevnosti',[make('p','',p.method),list(p.limits)]));
  showMotors();
  showParts();
  const toAudit=button('Výpočet pro tento úkon',()=>{
    if(!chooseProfile(modeKey())){
      msg.textContent='Tato konfigurace nemá vlastní výpočet. Pro srovnání vyber úkon ze seznamu.';
      msg.hidden=false;
    }
    openTab(1);
  });
  risks.after(toAudit);
