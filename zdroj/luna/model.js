/* Vývojový model Luny. Polohy v mm, úhly v rad, síly v N, momenty v N·m.
   Tíha je soustředěná v těžišti sestavy. Podlaha přenáší svislé reakce.
   Jde o kvazistatiku předepsaného pohybu, bez setrvačnosti, tření a regulace.
   Výsledky nejsou příkazy servům ani změřené parametry konkrétního stroje. */
(() => {
  'use strict';
  const defaults = Object.freeze({
    scene:'step', height:20, depth:160, count:3, lift:34, stride:42,
    mass:0.575, load:0, offset:0, limit:0.226,
    bodyLength:133.9, bodyWidth:45, posture:89, upper:54.9, lower:66.816, shift:12
  });
  const G = 9.80665, TLA = 9, BOK = 28.55, EPS = 1e-7;
  const jmena = ['Levá přední','Pravá přední','Levá zadní','Pravá zadní'];
  const poradi = [0,3,1,2];
  const omez = (x,min,max) => Math.min(max,Math.max(min,x));
  const mezi = (a,b,u) => a+(b-a)*u;
  function hladce(u) {
    u = omez(u,0,1);
    return u*u*(3-2*u);
  }
  function ground(p,x) {
    if (p.scene==='flat' || x<0) return 0;
    if (p.scene==='step') return p.height;
    if (p.scene==='stairs') return p.height*Math.min(p.count,1+Math.floor(x/p.depth));
    return x<p.depth ? p.height : 0;
  }
  function hrany(p) {
    if (!p.height || p.scene==='flat') return [];
    if (p.scene==='step') return [0];
    if (p.scene==='stairs') return Array.from({length:p.count},(_,i) => i*p.depth);
    return [0,p.depth];
  }
  // Body společného podélného posunu pro čtyři po sobě jdoucí přenosy.
  // Cíle u hran vynecháváme. Pokud ani jedna posloupnost nestačí, ukážeme
  // požadovanou dráhu s příslušnou kolizí místo prodloužení povoleného kroku.
  function trasa(p,hr) {
    const L = p.bodyLength/2, odstup = L + p.stride;
    const delka = 2*odstup + (hr.at(-1) || 0);
    const n = Math.ceil(delka/2), dx = delka/n;
    const x = i => i*dx-odstup;
    const cena = Array(n+1).fill(Infinity), pred = [];
    cena[0] = 0;
    for (let i=1;i<=n;i++) {
      let pokuta = 0;
      for (const posun of [L,-L]) {
        const a = x(i)+posun;
        for (const h of hr) {
          const d = Math.abs(h-a);
          const vyse = ground(p,h+Math.sign(h-a)*0.01)>ground(p,a);
          if (d<(vyse ? TLA+1 : 7)-EPS) pokuta += 1000;
          // Holeň se nad tlapkou stáčí dozadu. U sestupné hrany
          // potřebujeme navíc místo pro tento přesah.
          if (a>h && vyse)
            pokuta += Math.max(0,0.82*p.height+5-d)*0.3;
        }
      }
      for (let j=i-1;j>=0 && (i-j)*dx<=p.stride+EPS;j--) {
        const c = cena[j]+1+Math.pow(1-(i-j)*dx/p.stride,2)+pokuta;
        if (c<cena[i]) { cena[i] = c; pred[i] = j; }
      }
    }
    const vys = [];
    for (let i=n;i>0;i=pred[i]) vys.push(x(i));
    vys.push(x(0));
    return vys.reverse();
  }
  // Trojúhelník podpory je v půdorysu. Chrání nás vzdálenost kolmého
  // průmětu těžiště od nejbližší hrany, bez ohledu na výšky kontaktů.
  function opora(stopy,vynech,c) {
    const idx = [0,2,3,1].filter(i => i!==vynech);
    let margin = Infinity, nej = Infinity, x=c[0], y=c[1];
    for (let i=0;i<idx.length;i++) {
      const a=stopy[idx[i]], b=stopy[idx[(i+1)%idx.length]];
      const dx=b[0]-a[0], dy=b[1]-a[1], l2=dx*dx+dy*dy;
      const vx=c[0]-a[0], vy=c[1]-a[1];
      margin = Math.min(margin,(dx*vy-dy*vx)/Math.sqrt(l2));
      const u = omez((vx*dx+vy*dy)/l2,0,1);
      const d = (vx-u*dx)**2 + (vy-u*dy)**2;
      if (d<nej) { nej=d; x=a[0]+u*dx; y=a[1]+u*dy; }
    }
    return {margin,x:margin<0 ? x : c[0], y:margin<0 ? y : c[1]};
  }
  // Pro trojici opor je rozdělení svislých sil jednoznačné. Ve výchozím
  // a koncovém postoji je levá a pravá strana stejně zatížená. Vně opory
  // jde jen o mezní reakci pod nejbližším bodem, rovnováha tam není.
  function podily(stopy,vynech,com,navrh) {
    const {x,y} = opora(stopy,vynech,com);
    const L = omez(0.5+y/(2*stopy[0][1]),0,1), P = 1-L;
    const a=stopy[0][0]-stopy[2][0], b=stopy[1][0]-stopy[3][0];
    const m=x-L*stopy[2][0]-P*stopy[3][0];
    let l,r;
    if (vynech===0 || vynech===2) {
      l = vynech===2 ? L : 0;
      r = (m-a*l)/b;
    } else if (vynech===1 || vynech===3) {
      r = vynech===3 ? P : 0;
      l = (m-b*r)/a;
    } else {
      // Nejbližší nezáporná dvojice předních reakcí se správným
      // momentem. I po nestabilní fázi se při získání plné opory
      // rovnováha obnoví, jakmile se těžiště vrátí do mnohoúhelníku.
      const l0=navrh ? navrh[0] : L/2, r0=navrh ? navrh[1] : P/2;
      l=omez(l0+a*(m-a*l0-b*r0)/(a*a+b*b),Math.max(0,(m-b*P)/a),Math.min(L,m/a));
      r=(m-a*l)/b;
    }
    l=omez(l,0,L); r=omez(r,0,P);
    return [l,r,L-l,P-r];
  }
  // Vyvážení posunem trupu od úhlopříčky dovnitř trojúhelníku.
  // Případná přídavná zátěž nebo nesouměrnost může tuto rezervu vyčerpat.
  function postoj(p,stopy,k,z) {
    const f=z[0]+z[1], r=z[2]+z[3];
    const pitch=Math.atan2((f-r)/2,p.bodyLength);
    let x,y;
    if (k<0) {
      x=(stopy[0][0]+stopy[2][0])/2; y=0;
    } else {
      const a=stopy[k^1], b=stopy[k^2], uvnitr=stopy[k^3];
      const dx=b[0]-a[0], dy=b[1]-a[1];
      const s=Math.sign(dx*(uvnitr[1]-a[1])-dy*(uvnitr[0]-a[0]))*p.shift/Math.hypot(dx,dy);
      x=(a[0]+b[0])/2-dy*s;
      y=(a[1]+b[1])/2+dx*s;
    }
    return {body:[x,y,p.posture+(f+r)/4],pitch};
  }
  // Úsečka s kruhovým obalem ve svislém řezu proti profilu.
  // Nejblíž je konec úsečky, průchod přes hranu nebo kolmý průmět rohu.
  function vule(p,hr,a,b,r) {
    const dx=b[0]-a[0], dz=b[2]-a[2];
    let min = Math.min(a[2]-ground(p,a[0]),b[2]-ground(p,b[0]));
    for (const x of hr) {
      if (x<Math.min(a[0],b[0])-r || x>Math.max(a[0],b[0])+r) continue;
      const h=Math.max(ground(p,x-0.01),ground(p,x+0.01));
      const v=Math.abs(dx)<EPS ? (dz<0?1:0) : omez((x-a[0])/dx,0,1);
      const vyska=a[2]+v*dz-h;
      if (vyska<=0) {
        const d=Math.abs(a[0]+v*dx-x);
        min=Math.min(min,d<EPS ? vyska : d);
      } else {
        const u=omez(((x-a[0])*dx+(h-a[2])*dz)/Math.max(EPS,dx*dx+dz*dz),0,1);
        min=Math.min(min,Math.hypot(a[0]+u*dx-x,a[2]+u*dz-h));
      }
    }
    return min-r;
  }
  function snimek(p,hr,stopy,post,swing,phase,podil,zdvih) {
    const {body,pitch}=post;
    const cp=Math.cos(pitch), sp=Math.sin(pitch);
    const bod = (x,y,z) => [body[0]+x*cp-z*sp,body[1]+y,body[2]+x*sp+z*cp];
    const L=p.bodyLength/2, m=p.mass+p.load/1000;
    const com=bod((p.mass*p.offset+p.load/1000*(L+45))/m,0,60*p.load/1000/m);
    const {margin}=opora(stopy,swing,com);
    const sily = podily(stopy,swing,com,podil);
    const issues = new Set();
    if (margin<=EPS) issues.add('Nestabilita');
    if (zdvih) issues.add('Malý zdvih');
    if (vule(p,hr,bod(-L-25.59,0,-13),bod(L+19.96,0,-13),0)<-EPS
        || vule(p,hr,bod(L+16.54,0,-21.77),bod(L+38.84,0,-21.77),0)<-EPS) issues.add('Kolize trupu');
    const cop=[0,0,0];
    const legs=stopy.map((foot,i) => {
      const strana=i%2 ? -1 : 1, predni=i<2 ? 1 : -1;
      const force=sily[i]*m*G;
      for (let j=0;j<3;j++) cop[j]+=sily[i]*foot[j];
      const pivot=bod(predni*L,strana*p.bodyWidth/2,0);
      const ankle=[foot[0],foot[1],foot[2]+TLA];
      const dx=ankle[0]-pivot[0], dy=ankle[1]-pivot[1], dz=ankle[2]-pivot[2];
      const u=dx*cp+dz*sp, w=-dx*sp+dz*cp;
      // Vyklonění okolo podélné osy. Mezi osami je nosník délky BOK.
      const d2=dy*dy+w*w-BOK*BOK, d=Math.sqrt(Math.max(0,d2));
      const alfa=Math.atan2(dy,-w)-Math.atan2(strana*BOK,d);
      if (Math.abs(alfa)>Math.PI/6+EPS) issues.add('Vybočení');
      const ca=Math.cos(alfa), sa=Math.sin(alfa);
      const osa=[-sp*sa,ca,cp*sa];
      const hip=pivot.map((v,j) => v+strana*BOK*osa[j]);
      // Dva články v rovině kolmé na osu ohybu, všechna kolena dozadu.
      const D=Math.hypot(u,d), A=p.upper, B=p.lower;
      if (d2<0 || D>A+B+EPS || D<Math.abs(A-B)-EPS || w>=0) issues.add('Mimo dosah');
      const beta=Math.atan2(u,d)-Math.acos(omez((A*A+D*D-B*B)/(2*A*Math.max(D,EPS)),-1,1));
      const gama=Math.acos(omez((D*D-A*A-B*B)/(2*A*B),-1,1));
      const sx=A*Math.sin(beta), down=A*Math.cos(beta);
      const knee=[hip[0]+sx*cp+down*sp*ca, hip[1]+down*sa, hip[2]+sx*sp-down*cp*ca];
      // Dolní článek je zalomený. Samotná spojnice koleno–kotník
      // přehlíží kontakt na sestupné hraně, např. u prahu 25 × 20 mm.
      // Přibližná obálka z řezu XGO-lite2.STEP v osách U = podél
      // holeně, V = U × osa kolene. Nominální délka 66,816 mm.
      const ax=ankle[0]-knee[0], ay=ankle[1]-knee[1], az=ankle[2]-knee[2];
      const vx=ay*osa[2]-az*osa[1], vy=az*osa[0]-ax*osa[2], vz=ax*osa[1]-ay*osa[0];
      const ohyb=(s,v) => [knee[0]+(s*ax+v*vx)/66.816, knee[1]+(s*ay+v*vy)/66.816,
                           knee[2]+(s*az+v*vz)/66.816];
      const shin=[ohyb(8,-18),ohyb(27.1,-12.6),ohyb(38.4,-8.4)];
      const r=4*B/66.816;
      const mezera=Math.min(vule(p,hr,hip,knee,4),vule(p,hr,knee,ankle,r),
        vule(p,hr,knee,shin[0],r),vule(p,hr,shin[0],shin[1],r),
        vule(p,hr,shin[1],shin[2],r),vule(p,hr,shin[2],ankle,r));
      if (mezera<-EPS) issues.add('Kolize nohy');
      let vyska = foot[2]-ground(p,foot[0]);
      // Kruhová obálka chodidla proti svislým stěnám a jejich rohům.
      for (const x of hr) {
        const h=Math.max(ground(p,x-0.01),ground(p,x+0.01));
        if (swing!==i && Math.abs(x-foot[0])<7-EPS) issues.add('Došlap na hraně');
        vyska=Math.min(vyska,Math.hypot(x-ankle[0],Math.max(0,ankle[2]-h))-TLA);
      }
      if (vyska < -EPS) issues.add('Kolize tlapky');
      // Moment = absolutní projekce (r × F) na příslušnou osu.
      const moment=(q,ax,ay) => Math.abs((foot[1]-q[1])*ax-(foot[0]-q[0])*ay)*force/1000;
      const tau=[moment(pivot,cp,0),moment(hip,osa[0],osa[1]),moment(knee,osa[0],osa[1])];
      if (Math.max(...tau)>p.limit+EPS) issues.add('Přetížení');
      return {pivot,hip,knee,shin,ankle,foot,force,tau,clearance:mezera,stance:i!==swing,angles:[alfa,beta,gama]};
    });
    return {body,pitch,com,cop,legs,margin,phase,swing,issues:[...issues]};
  }
  function simulate(vstup={}) {
    const p={...defaults,...vstup};
    if (!['flat','book','threshold','step','stairs'].includes(p.scene)) throw new RangeError('Neznámý profil');
    for (const k in defaults) {
      if (k==='scene') continue;
      if (!Number.isFinite(p[k]) || Math.abs(p[k])>10000) throw new RangeError('Neplatná hodnota '+k);
    }
    if (p.stride<5 || p.stride>=p.bodyLength || p.count<1 || p.count>10 || !Number.isInteger(p.count)
      || p.depth<1 || p.depth*p.count>6000 || p.bodyWidth<1 || p.mass<=0 || p.load<0 || p.limit<=0
      || p.upper<1 || p.lower<1 || p.height<0 || p.lift<0 || p.shift<0 || p.posture<1)
      throw new RangeError('Parametr mimo rozsah modelu');
    const hr=hrany(p), kroky=trasa(p,hr), frames=[];
    const poloha = (x,k) => {
      const a=x+(k<2 ? 1 : -1)*p.bodyLength/2;
      return [a,(k%2 ? -1 : 1)*(p.bodyWidth/2+BOK),ground(p,a)];
    };
    const stopy=jmena.map((_,k) => poloha(kroky[0],k));
    const n = kroky.length-1, ns = omez(Math.floor(500/n),8,16), np = n>50 ? 3 : 5;
    let poz=postoj(p,stopy,-1,stopy.map(f=>f[2]));
    const prvni=snimek(p,hr,stopy,poz,-1,'Výchozí postoj');
    frames.push(prvni);
    let sily=podily(stopy,-1,prvni.com);
    // Při přenosu stojí všechny čtyři nohy. Reakce se mění stejně
    // plynule jako průmět těžiště. Na hranicích fází je už noha odlehčená.
    function presun(k) {
      const cil=postoj(p,stopy,k,stopy.map(f=>f[2]));
      const f=snimek(p,hr,stopy,cil,k,'');
      const konec=podily(stopy,k,f.com);
      for (let j=1;j<=np;j++) {
        const u=hladce(j/np);
        const telo={body:cil.body.map((v,i)=>mezi(poz.body[i],v,u)),pitch:cil.pitch};
        const podil=sily.map((v,i)=>mezi(v,konec[i],u));
        const faze=k>=0 ? 'Přenos váhy' : (j===np ? 'Konečný postoj' : 'Vyrovnání');
        frames.push(snimek(p,hr,stopy,telo,-1,faze,podil));
      }
      poz=cil;
      sily=konec;
    }
    for (let i=1;i<=n;i++) {
      for (const k of poradi) {
        presun(k);
        const a=stopy[k], b=poloha(kroky[i],k);
        const maxZ=Math.max(a[2],b[2],Math.min(a[2],b[2])+p.lift);
        let prekazka=Math.max(a[2],b[2]);
        for (const h of hr) {
          if (h>a[0] && h<b[0])
            prekazka=Math.max(prekazka,ground(p,h+0.01),ground(p,h-0.01));
        }
        const malo=prekazka-Math.min(a[2],b[2])>=p.lift-EPS;
        const z=stopy.map(f=>f[2]);
        for (let j=1;j<=ns;j++) {
          const u=j/ns, v=hladce((u-0.2)/0.6);
          const zTlapky=mezi(mezi(a[2],maxZ,hladce(u*3)),b[2],hladce(u*3-2));
          stopy[k]=[mezi(a[0],b[0],v),a[1],zTlapky];
          z[k]=mezi(a[2],b[2],v);
          poz=postoj(p,stopy,k,z);
          const faze=jmena[k]+(u<1/3 ? ' · zdvih' : u>2/3 ? ' · došlap' : ' · švih');
          const f=snimek(p,hr,stopy,poz,k,faze,null,malo);
          frames.push(f);
          if (j===ns) sily=podily(stopy,k,f.com);
        }
        stopy[k]=b;
      }
    }
    presun(-1);
    frames.forEach((f,i) => { f.t=i/(frames.length-1); });
    return {frames};
  }
  const api=Object.freeze({defaults,ground,simulate});
  globalThis.LunaModel=api;
  if (typeof module!=='undefined' && module.exports) module.exports=api;
})();
