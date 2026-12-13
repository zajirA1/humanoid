/* Luna • projekce klíčových bodů z výpočtu. Vše v mm, x dopředu, y vlevo, z nahoru.
   Obal, chapadlo a šrouby jsou ilustrativní. Klouby a opory se berou přímo z modelu. */
(() => {
  'use strict';
  const dvaPi = 2 * Math.PI;
  const tyrkys = '#53e6d3', oranz = '#ffae62';
  const mez = (x, a, b) => Math.max(a, Math.min(b, x));
  const posun = (v, x, y, z) => [v[0] + x, v[1] + y, v[2] + z];
  const stred = (v, w, t = .5) => v.map((s, i) => s + (w[i] - s) * t);
  const skalar = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
  const kruh = Array.from({length: 24}, (_, i) => [Math.cos(dvaPi*i/24), Math.sin(dvaPi*i/24)]);

  globalThis.LunaView = function LunaView(canvas) {
    const g = canvas.getContext('2d');
    const body = new Map();
    const uhel = .57, vyska = .285;
    let a = uhel, e = vyska, zoom = 1, profil = false;
    let posledni = null, cekam = 0, sirka = 0, vys = 0, pozadi;
    canvas.style.touchAction = 'none';
    canvas.style.cursor = 'grab';
    function obnovit() {
      if (!cekam && posledni) cekam = requestAnimationFrame(() => { cekam = 0; kresli(...posledni); });
    }
    function pohled(bok) {
      profil = bok;
      a = bok ? 0 : uhel;
      e = bok ? 0 : vyska;
      zoom = 1;
      obnovit();
    }
    canvas.addEventListener('pointerdown', ev => {
      if (ev.button !== 0) return;
      canvas.setPointerCapture(ev.pointerId);
      body.set(ev.pointerId, [ev.clientX, ev.clientY]);
      canvas.style.cursor = 'grabbing';
    });
    function pust(ev) {
      body.delete(ev.pointerId);
      if (!body.size) canvas.style.cursor = 'grab';
    }
    for (const k of ['pointerup', 'pointercancel', 'lostpointercapture']) canvas.addEventListener(k, pust);
    canvas.addEventListener('pointermove', ev => {
      const od = body.get(ev.pointerId);
      if (!od) return;
      const x = ev.clientX, y = ev.clientY;
      if (body.size > 1) {
        const [u,v] = [...body.entries()].find(([id]) => id !== ev.pointerId)[1];
        const d = Math.hypot(u - od[0], v - od[1]);
        if (d > 2) zoom = mez(zoom*Math.hypot(u-x, v-y)/d, .54, 2.8);
      } else {
        profil = false;
        a += (x - od[0])*.009;
        e = mez(e + (y - od[1])*.007, .025, 1.37);
      }
      body.set(ev.pointerId, [x, y]);
      obnovit();
    });
    canvas.addEventListener('wheel', ev => {
      ev.preventDefault();
      zoom = mez(zoom*Math.exp(-ev.deltaY*(ev.deltaMode ? .032 : .0013)), .54, 2.8);
      obnovit();
    }, { passive: false });
    canvas.addEventListener('dblclick', () => pohled(false));
    const velikost = new ResizeObserver(obnovit);
    velikost.observe(canvas);

    function kresli(p, f, o = {}) {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (!w || !h) return;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const sx = Math.round(w*dpr), sy = Math.round(h*dpr);
      if (sirka !== sx || vys !== sy) {
        canvas.width = sirka = sx;
        canvas.height = vys = sy;
        g.setTransform(sx/w, 0, 0, sy/h, 0, 0);
        pozadi = g.createRadialGradient(w*.52, h*.46, 0, w*.5, h*.6, Math.hypot(w*.53,h*.8));
        pozadi.addColorStop(0, '#1b3249');
        pozadi.addColorStop(.7, '#0f1f30');
        pozadi.addColorStop(1, '#0c1725');
      }
      g.fillStyle = pozadi;
      g.fillRect(0,0,w,h);
      g.lineJoin = g.lineCap = 'round';
      const delka = p.bodyLength/2, polo = p.bodyWidth/2, pul = polo + 5.665;
      const {legs, com, body: telo} = f;
      const yaw = Math.sin(a), cy = Math.cos(a), se = Math.sin(e), ce = Math.cos(e);
      const oko = [yaw*ce,-cy*ce,se], pravo = [cy,yaw,0], nahoru = [-yaw*se,cy*se,ce];
      const cp = Math.cos(f.pitch), sp = Math.sin(f.pitch);
      const teloBod = ([x,y,z]) => posun(telo, cp*x-sp*z, y, cp*z+sp*x);
      const stredZ = telo[2] - p.posture*.23;
      const osa = [telo[0] + (profil ? 26 : 20), telo[1]*.35, stredZ];
      const meritko = zoom*Math.min(w/(p.bodyLength+184), (h-35)/(p.posture+130+(profil ? -13 : 26)));
      const vzd = bod => skalar(oko,bod)-skalar(oko,osa);
      function bod3D(bod) {
        const z = vzd(bod);
        const s = meritko*(profil ? 1 : 1100/Math.max(180,1100-z));
        return [w*.5+s*(skalar(pravo,bod)-skalar(pravo,osa)),
                h*.51+18-s*(skalar(nahoru,bod)-skalar(nahoru,osa)), s];
      }
      function cesta(body2D,zavri = false) {
        g.beginPath();
        g.moveTo(body2D[0][0],body2D[0][1]);
        for (let i=1;i<body2D.length;i++) g.lineTo(body2D[i][0],body2D[i][1]);
        if (zavri) g.closePath();
      }
      function carou(barva,sila) {
        g.strokeStyle = barva;
        g.lineWidth = sila;
        g.stroke();
      }
      function cara(body2D,barva,sila=1) {
        cesta(body2D);
        carou(barva,sila);
      }
      function usecka(A,B,barva,sila=1) { cara([bod3D(A),bod3D(B)],barva,sila); }
      function plocha(body3D,barva,linka,sila=1) {
        cesta(body3D.map(bod3D),true);
        g.fillStyle = barva;
        g.fill();
        if (linka) carou(linka,sila);
      }
      function terc([x,y],r,barva,linka,sila=1) {
        g.beginPath(); g.arc(x,y,r,0,dvaPi);
        g.fillStyle = barva; g.fill();
        if (linka) carou(linka,sila);
      }
      function prechod(x,y,u,v,barvy) {
        const gradient = g.createLinearGradient(x,y,u,v);
        barvy.forEach((b,i) => gradient.addColorStop(i/(barvy.length-1),b));
        return gradient;
      }
      function elipsa([x,y,z],rx,ry) {
        return kruh.map(([c,s]) => [x+c*rx,y+s*ry,z]);
      }
      function naZemi(x) { return globalThis.LunaModel.ground(p,x); }

      // Pochozí plochy jsou přesné v podélném směru. Šířka je pro náhled.
      const schody = p.scene === 'stairs', kniha = p.scene === 'book';
      const dale = schody || p.scene === 'step';
      const kolik = p.scene === 'flat' || p.height<=0 ? 0 : (schody ? p.count : 1);
      const kraj = kniha ? Math.max(86,polo+42) : Math.max(105,polo+72);
      const x1 = Math.floor((osa[0]-850)/50)*50, x2 = Math.ceil((osa[0]+850)/50)*50;
      const rohy = (z,l,r,b) => [[l,-b,z],[r,-b,z],[r,b,z],[l,b,z]];
      function stin(x,y,z,rx,ry,alfa) {
        const [u,v,s] = bod3D([x,y,z]);
        const pomer = (profil ? .025 : Math.max(.035,se));
        const M = g.createRadialGradient(0,0,0,0,0,1);
        M.addColorStop(0,'rgba(1,7,15,'+alfa+')');
        M.addColorStop(1,'rgba(1,7,15,0)');
        g.save();
        g.translate(u,v);
        g.transform(s*cy*rx, s*yaw*pomer*rx, s*yaw*ry, -s*cy*pomer*ry, 0,0);
        g.fillStyle = M;
        g.fillRect(-1,-1,2,2);
        g.restore();
      }
      function stiny(z,hrany) {
        g.save();
        if (hrany) { cesta(hrany.map(bod3D),true); g.clip(); }
        stin(telo[0]+3,telo[1],z,delka+65,polo+45,.67);
        for (const noha of legs) {
          const [x,y,h] = noha.foot;
          if (h-z < -1) continue;
          const nad = mez(h-z,0,56);
          stin(x,y,z,24+nad*.33,17+nad*.33,.75-.011*nad);
          if (nad<3) stin(x,y,z,11,8,.95);
        }
        g.restore();
      }
      const krokMrizky = meritko<.83 ? 50 : 25;
      if (profil) {
        const br = bod3D([0,0,0])[1];
        g.fillStyle = '#132639';
        g.fillRect(0,br,w,h);
        for(let z=0;z<300;z+=25) usecka([x1,0,z],[x2,0,z],z===0?'#46617a':'#99bddd11');
        for(let x=x1;x<=x2;x+=25) usecka([x,0,0],[x,0,300],'#99bddd11');
      } else {
        for(let x=x1;x<=x2;x+=krokMrizky)
          usecka([x,-775,0],[x,775,0],x%100 ? '#82b3d51a' : '#82b3d52c',.85);
        for(let y=-800;y<=800;y+=krokMrizky)
          usecka([x1,y,0],[x2,y,0],y%100 ? '#82b3d51a' : '#82b3d52c',.85);
      }
      stiny(0);
      const hrany = [];
      for(let i=0;i<kolik;i++) {
        const l = p.depth*i;
        const r = i===kolik-1 && dale ? Math.max(l+380,x2) : l+p.depth;
        const z = naZemi(l+.05), z0 = naZemi(l-.05);
        hrany.push({l,r,z,z0});
      }
      const strana = cy>=0 ? -1 : 1;
      function stupen({l,r,z,z0}) {
        const y=kraj*strana, A=bod3D([l,y,z]), B=bod3D([l,y,0]);
        const lice = (x,h) => [[x,-kraj,h],[x,kraj,h],[x,kraj,z],[x,-kraj,z]];
        const tmavy = prechod(A[0],A[1],B[0],B[1],kniha?
          ['#304e78','#9cafbc','#74899a','#2e4e74']:['#294360','#14263c']);
        if(!profil && yaw<=0) plocha(lice(l,z0),tmavy,'#465f78');
        if(!profil && yaw>0 && !dale) plocha(lice(r,0),tmavy,'#465f78');
        plocha([[l,y,0],[r,y,0],[r,y,z],[l,y,z]],tmavy,'#527087',.8);
        if(kniha) {
          for (const k of [.25,.42,.55,.73]) usecka([l,y,z*k],[r,y,z*k],'#37495d88',.55);
        }
        const vrch = rohy(z,l,r,kraj);
        if(!profil) {
          plocha(vrch,kniha?'#2a5b93':'#233e55','#557288');
          if(kniha) {
            plocha(rohy(z,l+4,r-4,kraj-5),'#d0e6ff07','#96cef180',.8);
            usecka([l+7,-kraj+11,z],[l+7,kraj-11,z],'#96cef156');
          } else {
            for(let x=Math.ceil(l/krokMrizky)*krokMrizky; x<r; x+=krokMrizky)
              usecka([x,-kraj,z],[x,kraj,z],'#99c9dc26',.8);
            for(let y=Math.ceil(-kraj/krokMrizky)*krokMrizky;y<kraj;y+=krokMrizky)
              usecka([l,y,z],[r,y,z],'#99c9dc26',.8);
          }
          stiny(z,vrch);
          usecka([l,-kraj,z],[l,kraj,z],'#60e2da',1.45);
          if (!dale) usecka([r,-kraj,z],[r,kraj,z],'#70c6cd',1.1);
        }
        usecka([l,y,z],[r,y,z],'#689bb4',1);
        usecka([l,y,z],[l,y,z0],'#65e4d7',1.8);
      }
      for(const hrana of yaw>=0 ? hrany : [...hrany].reverse()) stupen(hrana);

      // Body opory a stopa jsou z každého snímku, nikoli odvozené z otáčení serv.
      const odstin = f.margin<0 ? oranz : tyrkys;
      const svisle = [com[0],com[1],naZemi(com[0])];
      if(o.support) {
        const s = [0,1,3,2].filter(i => legs[i].stance).map(i => legs[i].foot);
        if(s.length>=3) plocha(s,odstin+'17',odstin+'a6',1.15);
        for(const v of s) plocha(elipsa(v,10,10),odstin+'24',odstin,1);
      }
      if(o.trail && o.frames?.length) {
        const bodyTrasy = o.frames.map(x => x.legs[o.selected].foot)
          .filter(v => Math.abs(v[0]-osa[0]) < 520).map(bod3D);
        if(bodyTrasy.length>1) {
          g.setLineDash([3,3]);
          cara(bodyTrasy,'#8ff5efab',1.6);
          g.setLineDash([]);
        }
      }
      // Mechanika. Každý díl se řadí podle vzdálenosti od kamery.
      const dily = [];
      const vloz = (d,fn) => dily.push({d,fn});
      const stribro = ['#e9f4f9','#bacbdc','#869fb9','#4f627d'];
      const cerna = ['#45596f','#263a50','#172435','#111d2a'];
      const modra = ['#6cbdff','#237ec4','#175988','#123756'];
      const skrin = (x,y,z,dx,dy,dz,barvy,hrana=2) => {
        const d = Math.min(hrana,dx*.4,dy*.4);
        const X=x+dx, Y=y+dy, Z=z+dz;
        const obrys = [[x+d,y],[X-d,y],[X,y+d],[X,Y-d],[X-d,Y],[x+d,Y],[x,Y-d],[x,y+d]];
        const spodni = obrys.map(([u,v]) => teloBod([u,v,z]));
        const horni = obrys.map(([u,v]) => teloBod([u,v,Z]));
        const ox = oko[0]*cp+oko[2]*sp, oy = oko[1];
        for(let i=0;i<8;i++) {
          const j=(i+1)%8;
          const nx=obrys[j][1]-obrys[i][1], ny=obrys[i][0]-obrys[j][0];
          if (nx*ox+ny*oy < 0) continue;
          const koef=(nx*.42-ny*.8)/Math.hypot(nx,ny);
          const A=bod3D(horni[i]), B=bod3D(spodni[i]);
          const barva=prechod(A[0],A[1],B[0],B[1],koef>.5?
            [barvy[1],barvy[2]] : [barvy[2],barvy[3]]);
          plocha([horni[i],horni[j],spodni[j],spodni[i]],barva,barva,.65);
          usecka(spodni[i],spodni[j],'#030a1660',.7);
        }
        if(oko[2]*cp-oko[0]*sp>=0) {
          const A=bod3D(horni[0]), B=bod3D(horni[4]);
          plocha(horni,prechod(A[0],A[1],B[0],B[1],[barvy[1],barvy[0],barvy[1]]),'#d0eafb50',.8);
        } else plocha(spodni,barvy[3]);
      };
      function valec(A,B,sirka,odstiny,svetlo=false) {
        const [u,v,s1]=bod3D(A), [x,y,s2]=bod3D(B);
        const d=Math.hypot(u-x,v-y)||1;
        const r=sirka*(s1+s2)*.25;
        const k=(y-v)/d*r, m=(u-x)/d*r;
        const pruh=prechod(u-k,v-m,u+k,v+m,odstiny);
        cesta([[u,v],[x,y]]);
        carou('#091421',r*2+Math.min(1.6,s1));
        carou(pruh,r*2);
        if(svetlo) {
          const barva=svetlo===true?'#f2fcffad':svetlo;
          const A=stred([u,v],[x,y],.18), B=stred([u,v],[x,y],.82);
          cara([A,B],barva,Math.max(1,r*.27));
        }
      }
      const kov = ['#3b516c','#91aabe','#edf6fc','#c3d6e7','#697e98'];
      const grafit = ['#081322','#1d3148','#3d5067','#172638','#0c1826'];
      function kloub(M,r,n,s,barva) {
        const [x,y,k]=bod3D(M);
        const velikost=k*r;
        terc([x,y],velikost,prechod(x,y-velikost,x,y+velikost,['#51677f','#172334','#080f19']),'#091324',1.25);
        if (oko[1]*s<-.1) return;
        const q=posun(M,0,s*r*.33,0);
        const obvod=(r) => kruh.map(([c,t])=>posun(q,c*r,0,t*r));
        plocha(obvod(r*.84),'#121f2e',barva||'#69829a',Math.max(.7,k*.94));
        plocha(obvod(r*.53),'#31465d','#607792',.7);
        plocha(obvod(r*.32),barva||'#91a8ba');
        plocha(obvod(r*.15),'#142638');
        if(velikost>9 && n) {
          for(const j of [3,9,15,21]) {
            const [dx,dz] = kruh[j];
            terc(bod3D(posun(q,dx*r*.69,0,dz*r*.69)),Math.max(.5,k*.63),'#b2c8da');
          }
        }
      }
      function noha(L,i) {
        const {hip,knee,stance,tau,foot} = L;
        const kotnik=L.ankle||posun(foot,0,0,9);
        const s=i%2 ? -1 : 1;
        const vyber=o.selected===i;
        const barva=j=> Math.abs(tau[j])>p.limit ? oranz : vyber ? tyrkys : null;
        const M=L.pivot||posun(hip,0,-13*s,0);
        const pasky=vyber ? '#2ad3cd' : '#2685d1';
        // Černé pouzdro serva a kovová vidlice od základny ke kolenu.
        valec(M,hip,21,grafit);
        valec(hip,knee,16.3,grafit);
        valec(posun(stred(hip,knee,.16),0,s*5,0),posun(stred(hip,knee,.82),0,s*5,0),11.8,kov,pasky);
        // Zalomení spodní části odpovídá obálce použité při kontrole hran.
        const [pata,ohyb,spoj]=L.shin;
        const hrana=L.clearance<0 ? oranz : pasky;
        plocha([knee,pata,ohyb,spoj,kotnik],'#24384f','#3e5874');
        valec(knee,kotnik,5.5,kov);
        valec(knee,pata,8,grafit);
        valec(pata,spoj,8.2,grafit,hrana);
        valec(spoj,kotnik,7.8,grafit,hrana);
        const [px,py,pr]=bod3D(pata);
        terc([px,py],pr*3.7,'#40556e',hrana,1);
        terc([px,py],pr*1.7,'#a8bbce');
        const [u,v,k]=bod3D(kotnik);
        terc([u,v],k*(kotnik[2]-foot[2]),prechod(u-3*k,v-6*k,u+2*k,v+7*k,['#52667b','#172636','#07101b']),'#101e2c',1);
        terc([u,v],k*5.2,'#192d43','#708ca8',k*.77);
        terc([u,v],k*3.6,'#354861');
        kloub(knee,8.6,true,s,barva(2));
        kloub(hip,12.4,true,s,barva(1)||barva(0));
        if(!stance) terc(bod3D(foot),1.9,vyber?tyrkys:'#b2d8ff');
      }
      for(let i=0;i<4;i++) {
        const L=legs[i];
        // Při obvyklém šikmém pohledu jsou boční kryty u kamery před trupem.
        const hloubka=vzd(L.hip)-.54*(L.hip[0]-telo[0])*oko[0]*Math.abs(cy);
        vloz(hloubka,() => noha(L,i));
      }

      // Dvoudílné šasi, světlé bočnice a mřížka větrání.
      const b = delka+19.96, zadek = -delka-25.59, cela = b-zadek;
      const stranaBod=(x,z) => teloBod([x,strana*(pul+1),z]);
      vloz(vzd(telo),() => {
        skrin(zadek,-pul,-13,cela,2*pul,10,cerna,6);
        skrin(zadek,-pul,-3,cela,2*pul,17,stribro,5);
        skrin(zadek+4,-pul+4,14,cela-8,2*pul-8,2,cerna,5);
        skrin(zadek+9,-pul+8,16,cela-18,2*pul-16,2.82,stribro,4);
        usecka(stranaBod(-b+6,-4),stranaBod(b-6,-4),'#3195d8',meritko*1.6);
        usecka(stranaBod(-b+8,13),stranaBod(b-8,13),'#dcebf7',meritko);
        if(Math.abs(cy)>.12) {
          for(let x=-b+42;x< -b*.34;x+=4.5)
            usecka(stranaBod(x,1),stranaBod(x+4,11),'#334961',meritko*1.9);
          for(let x=b*.39;x<b-43;x+=4.5)
            usecka(stranaBod(x,1),stranaBod(x+4,11),'#334961',meritko*1.9);
          const [u,v] = bod3D(stranaBod(0,5));
          const D=bod3D(stranaBod(-strana*10,5)), E=bod3D(stranaBod(0,-5));
          g.save();
          g.setTransform(g.getTransform().translate(u,v).multiply(new DOMMatrix([
            (D[0]-u)/10,(D[1]-v)/10,(E[0]-u)/10,(E[1]-v)/10,0,0])));
          g.textAlign='center';g.textBaseline='middle';
          g.font='900 11px system-ui, sans-serif';g.fillStyle='#192e47';g.fillText('L U N A',0,0);
          g.restore();
        }
        for(const x of [-b+16,b-16]) for(const y of [-pul+13,pul-13])
          terc(bod3D(teloBod([x,y,18.82])),1.55*meritko,'#1c344b','#eefaff',.6);
        skrin(-b+14,-pul+12,18.82,delka*.48,2*pul-24,3,cerna,3);
        for(let x=-b+18;x< -b+delka*.48+10;x+=4)
          usecka(teloBod([x,14-pul,21.82]),teloBod([x,pul-14,21.82]),'#0d1926',.92*meritko);
      });
      // Čelní displej s optikou.
      const sir = 32;
      vloz(vzd(teloBod([b+6,0,7])),() => {
        skrin(b-3.42,-sir,-21.77,22.3,2*sir,56.46,cerna,3);
        skrin(b+7,-sir,-21.77,4,2*sir,56.46,modra,1);
        if(Math.abs(cy)>.16) {
          for(const k of [-12,22]) terc(bod3D(teloBod([b+2,strana*sir,k])),1.8*meritko,'#101e2d','#66859f',.68);
        }
        const blizko = oko[0]*cp+oko[2]*sp;
        if(blizko<=.03 && !profil) return;
        const panel = (u,v) => teloBod([b+18.9,u,v]);
        const okno = (rx,d,h) => [panel(-rx,d),panel(-rx,h),panel(rx,h),panel(rx,d)];
        if(blizko>.03) {
          plocha(okno(sir-2,-19,32),'#111b27','#c0d3df',1);
          plocha(okno(25.9,-14.61,21.39),'#04101b','#415769',.85);
          const k=meritko;
          for(const s of [-1,1]) {
            const y=s*sir*.4;
            const oko = [panel(y,2), panel(y,10)];
            usecka(...oko,'#00cbdb30',10*k);
            usecka(...oko,'#4ef1ed',5*k);
            usecka(...oko,'#a8fff8',1.5*k);
            usecka(panel(y-4,-4),panel(y+4,-4),'#427ca6',1.5*k);
          }
          terc(bod3D(panel(0,25)),3.45*k,'#050d15','#627893',1);
          terc(bod3D(panel(0,25)),1.8*k,'#3596cf');
          terc(bod3D(panel(-.7,26)),.7*k,'#b3ecff');
        }
      });
      // Rameno s dvojicí čelistí nad displejem, zátěž v místě podle modelu.
      const A=teloBod([5.15,0,33.06]), B=teloBod([delka-1.93,0,35.19]);
      const C=teloBod([delka+6.42,0,61.67]);
      vloz(vzd(A)+11,() => {
        skrin(-9,-14,18.82,28,28,15,cerna,3);
        valec(A,B,15,grafit);
        for(const s of [-strana,strana]) {
          const spoj = teloBod([delka-1.93,9*s,35.19]);
          valec(teloBod([5.15,9*s,33.06]),spoj,7.5,kov);
          kloub(spoj,8,false,s);
        }
        kloub(teloBod([5.15,strana*13,33.06]),9,true,strana);
      });
      vloz(vzd(C)+3,()=>{
        skrin(3,-9,45.2,delka-4,18,8,cerna,2);
        valec(A,teloBod([11,0,49]),9,grafit);
        valec(B,C,13,grafit);
        for(const s of [-strana,strana]) {
          const horni=teloBod([delka+6.42,s*9,61.67]);
          valec(teloBod([delka-1.93,9*s,35.19]),horni,6.5,kov);
          kloub(horni,7,false,s);
        }
        skrin(delka-21,-11,52,30,22,25,cerna);
        skrin(delka-5,-13,52,7,26,25,modra);
        skrin(delka+5,-20,51,5,40,22,cerna);
        const d=mez(12+Math.cbrt(p.load)*1.6,14,29);
        const celist = s => {
          const bod=(x,z) => teloBod([delka+x,s*(p.load?d*.5+1.5:17.6),60+z]);
          const mrizka = [[10,-11],[20,-8],[39,-8],[42.59,-4],[42.59,6],[39,10],[20,10],[10,14],[10,-11]];
          const obrys=mrizka.map(([x,z])=>bod3D(bod(x,z)));
          cara(obrys,'#091625',3*meritko);
          cara(obrys,'#a7c7da',1.8*meritko);
          plocha([bod(10,-11),bod(18,-7),bod(18,9),bod(10,14)],'#7996ad');
          for(const z of [-4,6]) usecka(bod(13,z),bod(42,z),'#b6d5e7',1.65*meritko);
          for(const z of [-8,6]) usecka(bod(30,z),bod(30,z+4),'#87a8c0',1.65*meritko);
          for(const z of [-5,7]) terc(bod3D(bod(14,z)),meritko*1.35,'#0e1e32','#c0d8e6',.55);
        };
        celist(-strana);
        if(p.load>0) skrin(delka+45-d*.5,-d*.5,60-d*.5,d,d,d,
          ['#ffe3bd','#ffb764','#bd6728','#844b24']);
        celist(strana);
      });
      dily.sort((m,n) => m.d-n.d);
      for(const dil of dily) dil.fn();

      if(o.support) {
        const [u,v] = bod3D(com);
        g.setLineDash([3,3]);
        usecka(com,svisle,'#ffdea6cc',1.45);
        g.setLineDash([]);
        terc(bod3D(svisle),3.7,'#102233',odstin,1.55);
        terc([u,v],7.4,'#0e1c2aaf',oranz,1.5);
        terc([u,v],3.7,oranz);
        for(const s of [-1,1]) {
          cara([[u+s*5,v],[u+s*10,v]],oranz,1.4);
          cara([[u,v+s*5],[u,v+s*10]],oranz,1.4);
        }
      }
      if (legs[o.selected]) {
        const L=legs[o.selected], kotnik=L.ankle||posun(L.foot,0,0,9);
        const K=bod3D(kotnik);
        terc(K,(kotnik[2]-L.foot[2])*K[2]+2,'#56e4d31a',tyrkys,1.5);
      }
      if(o.forces) {
        for(const L of legs) {
          if(!L.stance || !(L.force>0)) continue;
          const dolu=bod3D(L.foot);
          const nahore=bod3D(posun(L.foot,0,0,L.force*17));
          const u=nahore[0],v=nahore[1];
          const sir=mez((dolu[1]-v)*.19,1,5);
          cara([dolu,nahore],'#0c1826',4);
          cara([dolu,nahore],'#94efb5',1.8);
          cara([[u-sir,v+sir*1.5],[u,v],[u+sir,v+sir*1.5]],'#94efb5',2);
        }
      }

      // Kóta u viditelné hrany nejbližší k přední dvojici tlapek.
      if(hrany.length) {
        const cil=telo[0]+delka;
        const poradi=hrany.slice().sort((i,j)=>Math.abs(i.l-cil)-Math.abs(j.l-cil));
        for(const {l,z,z0} of poradi) {
          let yKota=strana*kraj;
          // Je-li čelo mimo okno, posunout kótu po hraně do viditelné části.
          while(Math.abs(yKota)>kraj*.44 && bod3D([l,yKota,z0])[1]>h-8) yKota-=strana*4;
          const A=bod3D([l,yKota,z]), B=bod3D([l,yKota,z0]);
          if (A[0]<-4 || A[0]>w+4 || B[1]<52 || A[1]>h-16) continue;
          const smer=(A[0]<w/2? -1 : 1);
          const x=mez(A[0]+smer*24,15,w-15);
          const y=mez((A[1]+B[1])*.5,58,h-19);
          const znak=String(Math.round((z-z0)*10)/10).replace('.',',')+' mm';
          g.font='600 11px system-ui, sans-serif';
          const r=g.measureText(znak).width*.5+7;
          const u=mez(x+(r+8)*smer,r+6,w-r-6);
          g.setLineDash([3,2]);
          cara([A,[x,A[1]]],'#7adfd1b0');
          cara([B,[x,B[1]]],'#7adfd1b0');
          g.setLineDash([]);
          cara([[x,A[1]],[x,B[1]]],tyrkys,1.15);
          for(const d of [A[1],B[1]]) cara([[x-3.5,d],[x+3.5,d]],tyrkys,1.4);
          g.beginPath();
          g.roundRect(u-r,y-10,r*2,20,5);
          g.fillStyle='#0a1c29f0'; g.fill(); carou('#368481',1);
          g.textAlign='center';g.textBaseline='middle';g.fillStyle='#85f1d9';
          g.fillText(znak,u,y+.4);
          break;
        }
      }
    }
    return {
      draw(p,f,o){ posledni=[p,f,o]; kresli(p,f,o); },
      side(){ pohled(true); },
      iso(){ pohled(false); },
      reset(){ pohled(false); }
    };
  };
})();
