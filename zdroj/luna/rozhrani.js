/* Všechny výsledky pocházejí ze stejné posloupnosti poloh. Přehrávač pouze
   vybírá snímek, nikdy neškáluje vypočtený moment podle rychlosti videa. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const el = (typ, rodic, text, trida) => {
    const n = document.createElement(typ);
    if (text !== undefined) n.textContent = text;
    if (trida) n.className = trida;
    rodic.append(n);
    return n;
  };
  function tlacitko(rodic,text,fn,vybrane) {
    const b = el('button',rodic,text);
    b.onclick = fn;
    if (vybrane !== undefined) b.setAttribute('aria-pressed',String(vybrane));
    return b;
  }
  const cislo = (x,n=0) => x.toFixed(n).replace('.',',');
  const omez = (x,a,b) => Math.max(a,Math.min(x,b));
  const nohy = ['Levá přední','Pravá přední','Levá zadní','Pravá zadní'];
  const osy = ['vybočení','kyčel','koleno'];
  const barvy = ['#55e1c4','#8ebaff','#ffb36b'];
  const povrchy = {flat:'Rovina',threshold:'Práh',book:'Kniha na zemi',step:'Jeden schod',stairs:'Schodiště'};
  const predvolby = {flat:[0,160],threshold:[12,35],book:[20,220],step:[20,160],stairs:[20,160]};
  const pole = {
    height:['Výška překážky',0,210,1], depth:['Hloubka',15,320,1], count:['Počet stupňů',2,5,1,'ks'],
    lift:['Zdvih tlapky',10,70,1], stride:['Nejdelší krok',24,65,1], load:['Zátěž v chapadle',0,500,5,'g'],
    mass:['Hmotnost těla',0.3,1.5,0.001,'kg'], posture:['Výška kyčlí',60,115,1],
    bodyLength:['Rozteč kyčlí podélně',100,180,0.1],bodyWidth:['Rozteč os příčně',30,95,0.1],
    upper:['Stehno',40,90,0.1],lower:['Bérec',40,95,0.001],
    offset:['Posun těžiště vpřed',-50,50,1],shift:['Přenos váhy',0,25,1],
    limit:['Srovnávací moment',0.025,0.8,0.001,'N·m']
  };
  const karty=['Trať','Robot','Zatížení'],vychozi=LunaModel.defaults;
  const pohled=LunaView($('pes'));
  let p={...vychozi}, karta=0, noha=0, index=0, snimky=[], souhrn;
  let ukazka=true,prehravani=false, posledni=0, pozice=0, zmena=0, animace=0, prehled=false;
  const pokusy=[];
  function vypln(e) {
    e.style.setProperty('--v',(100*(+e.value-e.min)/(e.max-e.min))+'%');
  }
  function ovladac(id) {
    const [popis,min,max,krok,jednotka='mm']=pole[id];
    const kontejner=el('div',$('nastaveni'),undefined,'pole');
    const radek=el('div',kontejner,undefined,'radek');
    const jmeno=(id==='height' && p.scene==='stairs')?'Výška stupně':popis;
    const label=el('label',radek,jmeno);
    const hodnota=el('div',radek,undefined,'hodnota');
    const vstup=el('input',hodnota);
    const jezdec=el('input',kontejner);
    el('span',hodnota,jednotka);
    label.htmlFor=id;
    for (const [e,typ] of [[vstup,'number'],[jezdec,'range']]) {
      Object.assign(e,{id:id+(e===vstup?'':'-range'),type:typ,min,max,step:krok,value:p[id]});
      e.setAttribute('aria-label',jmeno+' ('+jednotka+')');
    }
    function nastav(c) {
      p[id]=+omez(min+Math.round((c-min)/krok)*krok,min,max).toFixed(3);
      jezdec.value=p[id];
      vypln(jezdec);
      naplanuj();
    }
    jezdec.oninput=()=>{nastav(+jezdec.value);vstup.value=p[id];};
    vstup.oninput=()=>{if(vstup.value && vstup.validity.valid)nastav(+vstup.value);};
    vstup.onchange=()=>{
      if(vstup.value && Number.isFinite(+vstup.value))nastav(+vstup.value);
      vstup.value=p[id];
    };
    vstup.onblur=()=>{vstup.value=p[id];};
    vstup.onkeydown=e=>{if(e.key==='Enter')vstup.blur();};
    vypln(jezdec);
  }
  function ovladani() {
    $('karty').replaceChildren();
    karty.forEach((s,i)=>tlacitko($('karty'),s,()=>{karta=i;ovladani();$('karty').children[i].focus({preventScroll:true});},i===karta));
    const box=$('nastaveni');
    box.replaceChildren();
    const popis=txt=>el('p',box,txt,'popis');
    if(karta===0){
      const pop=el('label',box,'Terén');
      const volba=el('select',pop);
      volba.id='teren';
      for(const [k,v] of Object.entries(povrchy)) volba.add(new Option(v,k));
      volba.value=p.scene;
      volba.onchange=()=>{
        p.scene=volba.value;
        [p.height,p.depth]=predvolby[p.scene];
        p.count=vychozi.count;
        ovladani();prepocet(true);
        $('teren').focus({preventScroll:true});
      };
      if(p.scene!=='flat')ovladac('height');
      if(['book','stairs','threshold'].includes(p.scene))ovladac('depth');
      if(p.scene==='stairs')ovladac('count');
      ['lift','stride','load'].forEach(ovladac);
      if(p.scene==='book')popis('Kniha se v modelu neposune ani neotevře. Ve skutečnosti může pod tlapkou ujet.');
      if(p.scene==='step'||p.scene==='flat')popis('Zdvih se měří od nižší plochy. Při změně nastavení se celá trasa přepočítá.');
      if(p.scene==='stairs')popis('Poslední stupeň pokračuje rovnou plochou.');
    } else if(karta===1){
      ['mass','posture','bodyLength','bodyWidth','upper','lower'].forEach(ovladac);
      popis('Hmotnost zahrnuje celou Lunu bez neseného předmětu. Výchozí rozměry jsou odvozené z CAD.');
    } else {
      ['limit','load','shift','offset'].forEach(ovladac);
      popis('Výrobce uvádí 2,3 kgf·cm při 6 V. Pro trvalou zátěž zadej vlastní ověřenou mez. Posun těžiště se týká těla bez nákladu.');
      popis('Záporný posun znamená těžiště blíž k zadním nohám. Přenos váhy řídí přesun těla při zvednutí jedné nohy.');
    }
  }
  function spocitej(frames){
    let vrchol=0, k=0, i=0, j=0, d=0;
    const chyby=new Map(),nej=nohy.map(()=>[0,0,0,0]);
    frames.forEach((f,t)=>{
      if(f.margin<frames[d].margin)d=t;
      for(const chyba of f.issues)if(!chyby.has(chyba))chyby.set(chyba,t);
      f.legs.forEach((n,a)=>{
        nej[a][3]=Math.max(nej[a][3],n.force);
        n.tau.forEach((x,b)=>{
          nej[a][b]=Math.max(nej[a][b],x);
          if(x>vrchol){vrchol=x;k=t;i=a;j=b;}
        });
      });
    });
    return {vrchol,k,i,j,d,rezerva:frames[d].margin,chyby,nej};
  }
  function naplanuj(){
    pauza();
    cancelAnimationFrame(zmena);
    zmena=requestAnimationFrame(()=>prepocet(false));
  }
  let beh=0;
  function prepocet(novy,ponechat=false){
    if(!ponechat) {
      beh++;
      $('vysky').replaceChildren();
      $('srovnat').disabled=false;
      $('srovnat').textContent='Porovnat výšky';
    }
    $('serie').hidden=p.scene==='flat';
    pauza();cancelAnimationFrame(zmena);zmena=0;
    const progress=novy ? null : snimky[index]?.t;
    snimky=LunaModel.simulate(p).frames;
    souhrn=spocitej(snimky);
    const {vrchol,k,i,j,d,rezerva,chyby}=souhrn;
    $('posun').max=snimky.length-1;
    $('maximum').textContent=cislo(vrchol,3)+' N·m';
    $('maximum').className=vrchol>p.limit?'chyba':'';
    $('minimum').textContent=cislo(rezerva,1)+' mm';
    $('minimum').className=rezerva<=0?'chyba':'';
    $('verdikt').className=chyby.size?'chyba':'ok';
    $('verdikt').textContent=chyby.size?'Prověřit':'Bez nálezu';
    $('problem').textContent=chyby.size?chyby.keys().next().value:'V rámci modelu';
    $('problem').disabled=!chyby.size;
    $('problem').onclick=()=>skok(chyby.values().next().value);
    $('nejmene').onclick=()=>skok(d);
    $('spicka').textContent=nohy[i]+' · '+osy[j];
    $('spicka').onclick=()=>{vybrat(i);skok(k);};
    $('reference').textContent=cislo(p.limit,3)+' N·m';
    $('riziko').replaceChildren();
    if(chyby.size){
      el('strong',$('riziko'),'První výskyt v trase');
      for(const [s,t] of chyby)tlacitko($('riziko'),s+' · '+cislo(snimky[t].t*100)+' %',()=>skok(t));
    }
    if(novy){
      ukazka=true;
      pohled.reset();
      // První přední tlapka při překročení první hrany, případně prostředek dráhy.
      const klic=snimky.findIndex(f=>f.swing===1 && f.legs[1].foot[0]>=-3 && f.legs[1].foot[2]>0);
      index=klic<0 ? Math.round(snimky.length*.44) : klic;
    } else index=Math.round((progress||0)*(snimky.length-1));
    zobraz(index);
  }
  function skok(t) {
    pauza();ukazka=false;zobraz(t);
    if($('pes').getBoundingClientRect().top < -20)$('pes').scrollIntoView({block:'start'});
  }
  function vybrat(i) {noha=i;$('vyber').value=i;zobraz(index);}
  const radky = nohy.map((n,i)=>{
    const tr=el('tr',$('hodnoty'));
    tlacitko(el('td',tr),n,()=>vybrat(i));
    $('vyber').add(new Option(n,i));
    return {tr,bunky:Array.from({length:4},()=>el('td',tr))};
  });
  function tabulka(f){
    radky.forEach(({tr,bunky},i)=>{
      tr.classList.toggle('vybrane',i===noha);
      tr.querySelector('button').setAttribute('aria-pressed',String(i===noha));
      const l=f.legs[i],data=prehled?souhrn.nej[i]:[...l.tau,l.force];
      bunky.forEach((td,j)=>{
        td.textContent=cislo(data[j],j===3?2:3);
        td.classList.toggle('mez',j<3 && data[j]>p.limit);
      });
    });
    $('popisTab').textContent=prehled?'Maxima každé osy v N·m a sil v N mohou nastat v různých polohách.':
      'Momenty v N·m, síla v N. Rezerva opory teď '+cislo(f.margin,1)+' mm.';
  }
  function zobraz(t) {
    index=omez(Math.round(t),0,snimky.length-1);
    const f=snimky[index];
    $('posun').value=index;vypln($('posun'));
    $('procent').textContent=cislo(f.t*100)+' %';
    $('faze').textContent=f.phase;
    $('faze').className=f.issues.length?'chyba':'';
    $('kontakt').textContent=(f.swing<0?'4':'3')+' opory';
    $('zpet').disabled=index===0;
    $('vpred').disabled=index===snimky.length-1;
    pohled.draw(p,f,{selected:noha,support:$('opory').checked,forces:$('sily').checked,trail:$('stopa').checked,frames:snimky,index});
    tabulka(f);graf();
  }
  function krok(smer){
    let t=index;
    if(smer<0 && t>0)t--;
    const faze=snimky[t].phase;
    if(smer>0){while(t<snimky.length-1 && snimky[t].phase===faze)t++;}
    else {while(t>0 && snimky[t-1].phase===faze)t--;}
    skok(t);
  }
  const hrat=$('start').innerHTML;
  function pauza(){
    cancelAnimationFrame(animace);
    if(prehravani)$('start').innerHTML=hrat;
    prehravani=false;
  }
  function tiktak(cas){
    if(!prehravani)return;
    pozice+=Math.min(100,cas-posledni)*Number($('rychlost').value)/24;
    posledni=cas;
    if(Math.round(pozice)!==index)zobraz(pozice);
    if(index>=snimky.length-1)pauza();
    else animace=requestAnimationFrame(tiktak);
  }
  $('start').onclick=()=>{
    if(prehravani)return pauza();
    if(zmena)prepocet(false);
    if(ukazka || index===snimky.length-1)zobraz(0);
    ukazka=false;
    pozice=index;prehravani=true;posledni=performance.now();
    $('start').innerHTML='<svg viewBox="0 0 24 24"><path stroke-width="4" d="M8 5v14m8-14v14"/></svg>Pauza';
    animace=requestAnimationFrame(tiktak);
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden)pauza();});
  $('posun').oninput=e=>{pauza();ukazka=false;zobraz(+e.target.value);};
  $('zpet').onclick=()=>krok(-1);$('vpred').onclick=()=>krok(1);
  $('bok').onclick=()=>pohled.side();$('iso').onclick=()=>pohled.iso();
  for(const id of ['sily','opory','stopa'])$(id).onchange=()=>zobraz(index);
  $('vyber').onchange=e=>vybrat(+e.target.value);
  function modTabulky(max){
    prehled=max;
    $('nyni').setAttribute('aria-pressed',String(!max));
    $('maxima').setAttribute('aria-pressed',String(max));
    tabulka(snimky[index]);
  }
  $('nyni').onclick=()=>modTabulky(false);
  $('maxima').onclick=()=>modTabulky(true);
  const platno=$('graf'),g=platno.getContext('2d');
  const leva=45,prava=14;
  function graf(){
    if(!snimky.length)return;
    const w=platno.clientWidth,h=platno.clientHeight,dpr=Math.min(2,devicePixelRatio||1);
    const sirka=w-leva-prava, vyska=h-33;
    if(sirka<30||vyska<=0)return;
    if(platno.width!==Math.round(w*dpr)||platno.height!==Math.round(h*dpr)){
      platno.width=Math.round(w*dpr);platno.height=Math.round(h*dpr);
    }
    const maximum=Math.ceil(Math.max(p.limit,souhrn.vrchol)*1.06*20)/20;
    const x=i=>leva+i/(snimky.length-1)*sirka,y=m=>11+vyska*(1-m/maximum);
    g.setTransform(dpr,0,0,dpr,0,0);g.clearRect(0,0,w,h);
    g.font='11px system-ui';g.fillStyle='#a5b7cd';g.textAlign='right';
    g.textBaseline='middle';g.lineWidth=1;
    const usecka=(a,b,c,d,barva)=>{
      g.strokeStyle=barva;g.beginPath();g.moveTo(a,b);g.lineTo(c,d);g.stroke();
    };
    for(let i=0;i<=4;i++){
      const m=i/4*maximum;
      usecka(leva,y(m),w-prava,y(m),'#2c3c4f');
      g.fillText(cislo(m,3),leva-8,y(m));
    }
    for(let i=0;i<=4;i++){
      g.textAlign=i===4?'right':i===0?'left':'center';
      g.fillText(i*25+' %',leva+i*sirka/4,h-7);
    }
    g.setLineDash([5,4]);usecka(leva,y(p.limit),w-prava,y(p.limit),'#ff8c96');g.setLineDash([]);
    for(let k=0;k<3;k++){
      g.beginPath();
      g.strokeStyle=barvy[k];g.lineWidth=1.6;
      for(let i=0;i<snimky.length;i++)g.lineTo(x(i),y(snimky[i].legs[noha].tau[k]));
      g.stroke();
    }
    g.lineWidth=1;
    usecka(x(index),9,x(index),y(0),'#ffffffbc');
    snimky[index].legs[noha].tau.forEach((v,i)=>{
      g.fillStyle=barvy[i];g.beginPath();g.arc(x(index),y(v),3.6,0,2*Math.PI);g.fill();
    });
  }
  function vGrafu(e) {
    const rect=platno.getBoundingClientRect();
    pauza();ukazka=false;zobraz((e.clientX-rect.left-leva)/(rect.width-leva-prava)*(snimky.length-1));
  }
  platno.onpointerdown=e=>{platno.setPointerCapture(e.pointerId);vGrafu(e);};
  platno.onpointermove=e=>{if(platno.hasPointerCapture(e.pointerId))vGrafu(e);};
  new ResizeObserver(graf).observe(platno);
  function nacti(parametry) {
    p={...parametry};karta=0;noha=0;$('vyber').value='0';
    ovladani();prepocet(true);modTabulky(false);
  }
  $('reset').onclick=()=>{
    $('opory').checked=true;$('sily').checked=$('stopa').checked=false;
    $('rychlost').value='1';nacti(vychozi);
  };
  function seznam() {
    const listina=$('pokusy');
    listina.replaceChildren();
    $('poznamka').textContent=pokusy.length?'Pokusy jsou dostupné do zavření nebo obnovení stránky.':'Ulož nastavení a vyzkoušej třeba jinou výšku kroku.';
    pokusy.forEach((v,i)=>{
      const r=el('div',listina,undefined,'zaznam');
      const s=v.parametry;
      const rozmer=s.scene==='flat'?'':(s.scene==='stairs'?' '+s.count+'×':' ')+s.height+' mm';
      el('span',r,(i+1)+'. '+povrchy[s.scene]+rozmer+' · zdvih '+s.lift+' mm · náklad '+s.load+' g');
      el('span',r,cislo(v.vrchol,3)+' N·m · opora '+cislo(v.rezerva,1)+' mm');
      el('b',r,v.problem||'Bez nálezu',v.problem?'chyba':'ok');
      const a=el('div',r,undefined,'skupina');
      tlacitko(a,'Načíst',()=>{nacti(s);$('pes').scrollIntoView({block:'start'});});
      tlacitko(a,'Smazat',()=>{pokusy.splice(i,1);seznam();});
    });
  }
  $('ulozit').onclick=()=>{
    if(zmena)prepocet(false);
    pokusy.push({parametry:{...p},vrchol:souhrn.vrchol,rezerva:souhrn.rezerva,problem:souhrn.chyby.keys().next().value});
    seznam();
  };
  $('export').onclick=()=>{
    if(zmena)prepocet(false);
    const hlavicka=['snimek','postup_pct','faze','problemy','rezerva_mm','sklon_stupne','teziste_x_mm','teziste_y_mm','teziste_z_mm'];
    for(const k of ['LP','PP','LZ','PZ'])for(const j of ['opora','sila_N','vyboceni_Nm','kycel_Nm','koleno_Nm','x_mm','y_mm','z_mm'])hlavicka.push(k+'_'+j);
    const vstupy={teren:povrchy[p.scene],vyska_mm:p.height,hloubka_mm:p.depth,pocet:p.count,zdvih_mm:p.lift,krok_mm:p.stride,hmotnost_kg:p.mass,naklad_g:p.load,teziste_posun_mm:p.offset,mez_Nm:p.limit,rozvor_mm:p.bodyLength,roztec_mm:p.bodyWidth,postoj_mm:p.posture,stehno_mm:p.upper,berec_mm:p.lower,presun_mm:p.shift};
    hlavicka.push(...Object.keys(vstupy));
    const format=v=>typeof v==='number'?String(+v.toFixed(7)).replace('.',','):v;
    const csv=[hlavicka.join(';')];
    snimky.forEach((f,i)=>{
      const line=[i,f.t*100,f.phase,f.issues.join(' | '),f.margin,f.pitch*180/Math.PI,...f.com];
      f.legs.forEach(l=>line.push(+l.stance,l.force,...l.tau,...l.foot));
      csv.push(line.concat(Object.values(vstupy)).map(format).join(';'));
    });
    const blob=new Blob(['\uFEFF',csv.join('\r\n')],{type:'text/csv;charset=utf-8'});
    const odkaz=document.createElement('a');
    odkaz.href=URL.createObjectURL(blob);
    odkaz.download='Luna_'+p.scene+'_'+p.height+'mm_'+p.load+'g.csv';
    odkaz.click();setTimeout(()=>URL.revokeObjectURL(odkaz.href),10000);
  };
  // Výšková série počítá samostatné trasy, bez předpokladu monotónní průchodnosti.
  $('srovnat').onclick=async()=>{
    if(zmena)prepocet(false);
    pauza();
    const ted=++beh;
    const zadani={...p};
    const vysky=[...new Set([5,10,15,20,25,30,40,50,80,150,210,p.height])].sort((a,b)=>a-b);
    const vystup=$('vysky');
    vystup.replaceChildren();
    $('srovnat').disabled=true;
    for(const h of vysky){
      $('srovnat').textContent='Počítám '+h+' mm';
      await new Promise(r=>requestAnimationFrame(r));
      if(ted!==beh)return;
      const vzorek=spocitej(LunaModel.simulate({...zadani,height:h}).frames);
      const tl=tlacitko(vystup,'',()=>{
        p={...zadani,height:h};karta=0;ovladani();prepocet(true,true);
        const kde=souhrn.chyby.values().next().value;
        if(kde!==undefined)skok(kde);
        for(const b of vystup.children)b.setAttribute('aria-pressed',String(b===tl));
        $('pes').scrollIntoView({block:'start'});
      },h===p.height);
      el('b',tl,h+' mm');
      el('span',tl,cislo(vzorek.vrchol,3)+' N·m');
      el('span',tl,vzorek.chyby.keys().next().value||'Bez nálezu',vzorek.chyby.size?'chyba':'ok');
    }
    $('srovnat').disabled=false;
    $('srovnat').textContent='Porovnat výšky';
  };
  nacti(vychozi);
})();
