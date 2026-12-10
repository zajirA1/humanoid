// Doladění přelezu pro těžší robot (etapa 7, rozhodnutí majitele 10. 12. 2026: „doladit pomalejší přelez, serva zůstanou“).
// Pohyb se mění jen posunem pánve (dx, dy, dz ve světě) v uzlech po R snímcích s lineárním průběhem mezi nimi a vyhlazením;
// retarget jádra simulátoru přitom drží opory na místě (stejně jako prizpusob.js). Hledá se posun, který sníží nejvyšší poměr
// statického momentu k mezi serva při rozložení sil téměř bez tření (μ 0,02 – podle něj vzniká dopředný moment, se kterým
// simulace jede; s třením 0,5 statika vychází příznivěji, ale simulace takové rozložení sil nevytvoří).
// Podmínky: opory se nesmí posunout o víc než drift_max_mm (1 mm), těžiště musí zůstat v ploše opor s rezervou aspoň
// rezerva_min_mm (10 mm) nebo jako v původním pohybu, je-li větší (počítá se nejvýš rezerva_horni_mm = 15 mm), statika musí mít řešení.
// node prelez_ladeni.js <model.json> <zadani.json> <vystup.json>
// zadani: {"vysky_dh": [-5, 0, 5], "cil": 0.62, "rozestup": 10, "okna": [[a, b], …], "kroky": [8, 4, 2], "uzly": [[i, dx, dy, dz], …] (start)}
//   (stejné uzly pro všechny výšky schodu – robot výšku jen změří dotykem dlaní, cíl je součet přes výšky)
//   nebo  {"vysky_dh": [0], "uzly": [[i, dx, dy, dz], …], "jen_vyhodnot": true} – jen použije hotové uzly
// výstup: {uzly, posun, vysky: {"<dh>": {q, rt, drift, shift, J0, J, rez0, rez, md, me}}}
// Mezery (etapa 8, od 10. 12. 2026): s "mezery_pole" (kontrola/pevnost/mezery_pole.py) se do ceny přidá pokuta za mezeru dílů pod cil_dily
// a odstup od podlahy a schodu pod cil_okoli (odhad z vzdálenostních polí, mezery_pole.js; počítá se jen v polohách, kde je výchozí
// mezera do mezery_rezerva_dily (1,5 mm) / mezery_rezerva_okoli (2,5 mm) nad cílem, a ±12 snímků kolem nich); tato okna se přidají
// k laděným oknům (okna_mezer). S "j_strop" se statika J nad max(j_strop, výchozí J snímku) trestá vahou vaha_stropu (4e4) – v etapě 8
// zvedla ladění mezer J v 288–420 z 0,63 na 0,90 a robot v simulaci MuJoCo v 50–54 s padal (serva 85 %, hmotnost +10 %).
const fs=require('fs'),path=require('path'),eng=require(path.join(__dirname,'..','r14engine.js'));
const [,,mp,zp,out]=process.argv,M=JSON.parse(fs.readFileSync(mp)),Z=JSON.parse(fs.readFileSync(zp));
const mk=mu=>{const e=eng({par:M.PAR,axes:M.AX,P:M.P,links:M.LINKS,lim:M.LIM,mu,servoKg:M.servoKg});e.setEdits(e.mergeEdits(M.zaklad||{},{}));return e};
const EB=mk(0.5),E5=mk(0.5),E02=mk(0.02),N=M.q.length,R=+(Z.rozestup||10),CIL=+(Z.cil||0.62),DRIFT=+(Z.drift_max_mm||1),SIG=+(Z.vyhlazeni||3);
const MP=Z.mezery_pole?require(path.join(__dirname,'mezery_pole.js')).nacti(Z.mezery_pole,M.PAR):null,CD=+(Z.cil_dily??10.5),CO=+(Z.cil_okoli??4.5),WM=+(Z.vaha_mezer??20),STEP0=+(M.step_h||210);
const RD=+(Z.mezery_rezerva_dily??1.5),RO=+(Z.mezery_rezerva_okoli??2.5);
const JS=Z.j_strop!=null?+Z.j_strop:null,WJ=+(Z.vaha_stropu??4e4);   // strop statiky: J nad max(j_strop, výchozí J snímku) se trestá silně (pohyb nesmí přetížit serva kvůli mezerám)   // polohy do RD/RO nad cílem se hlídají (s okolím ±12 snímků)
let MREL=null;   // polohy, kde se mezery počítají (výchozí mezera do RD/RO nad cílem a ±12 snímků)
const MEZ={x:Z.meze_x||[-40,40],y:Z.meze_y||[-40,40],z:Z.meze_z||[-25,40]};
// přizpůsobení výšce schodu – shodně s prizpusob.js
const DHS=(Z.vysky_dh||[+(Z.vyska_dh||0)]).map(Number),OD=(M.vyska_od_s??30)*6,NAB=Math.max(1,(M.vyska_nabeh_s??2)*6);
function vyska(DH,i,w0,fl){if(!DH||i<OD)return [null,0];const lw=Math.min(1,(i-OD)/NAB);let on=0,tot=0;
 for(let k=0;k<fl.length;k+=4){const p=E5.pos(w0[fl[k]],[fl[k+1],fl[k+2],fl[k+3]]);tot++;if(p[2]>100)on++}
 return [[0,0,tot?DH*lw*on/tot:0],DH*lw]}
// rezerva těžiště v ploše opor (konvexní obal bodů opor v půdorysu, kladná uvnitř)
function obal(P){P=P.slice().sort((a,b)=>a[0]-b[0]||a[1]-b[1]);const cr=(o,a,b)=>(a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0]),L=[],U=[];
 for(const p of P){while(L.length>=2&&cr(L[L.length-2],L[L.length-1],p)<=1e-9)L.pop();L.push(p)}
 for(let i=P.length-1;i>=0;i--){const p=P[i];while(U.length>=2&&cr(U[U.length-2],U[U.length-1],p)<=1e-9)U.pop();U.push(p)}
 L.pop();U.pop();return L.concat(U)}
function rezerva(c,pts){const H=obal(pts);if(H.length<3){let d=1e9;for(let i=0;i<H.length;i++){const a=H[i],b=H[(i+1)%H.length],ab=[b[0]-a[0],b[1]-a[1]],t=Math.max(0,Math.min(1,((c[0]-a[0])*ab[0]+(c[1]-a[1])*ab[1])/Math.max(1e-9,ab[0]*ab[0]+ab[1]*ab[1])));d=Math.min(d,Math.hypot(c[0]-a[0]-t*ab[0],c[1]-a[1]-t*ab[1]))}return H.length?-d:-1e9}
 let m=1e9;for(let i=0;i<H.length;i++){const a=H[i],b=H[(i+1)%H.length],l=Math.hypot(b[0]-a[0],b[1]-a[1]);if(l<1e-9)continue;m=Math.min(m,((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/l)}return m}
const FH=DHS.map(DH=>{const F=[];for(let i=0;i<N;i++){const q0=M.q[i],rt0=M.rt[i],fl=M.contacts[i],w0=EB.fk(q0,rt0),[vo,vl]=vyska(DH,i,w0,fl);F.push({q0,rt0,fl,w0,vo,vl})}return F});
// Retarget drží pánev jen měkkým cílem a klouby táhne k výchozí poloze, takže při větším posunu ujedou opory. Proto se opakuje
// (PRUCHODY×) z dosažené polohy se zbytkem posunu – cíle opor zůstávají z původního pohybu, opory se dorovnají.
const PRUCHODY=+(Z.pruchody_retargetu||2),PELV=[0,1,324];
function vyhodnot(h,i,o){const f=FH[h][i],zero=!o||Math.abs(o[0])+Math.abs(o[1])+Math.abs(o[2])<1e-9;
 const cil=zero?(f.vo||undefined):[(f.vo?f.vo[0]:0)+o[0],(f.vo?f.vo[1]:0)+o[1],(f.vo?f.vo[2]:0)+o[2]];
 let a=E5.retarget(f.q0,f.rt0,f.w0,f.fl,cil,undefined,f.vl);
 if(!zero&&PRUCHODY>1){const p0=E5.pos(f.rt0,PELV);for(let k=1;k<PRUCHODY;k++){const pc=E5.pos(a.root,PELV);
   a=E5.retarget(a.q,a.root,f.w0,f.fl,[cil[0]-(pc[0]-p0[0]),cil[1]-(pc[1]-p0[1]),cil[2]-(pc[2]-p0[2])],undefined,f.vl)}
  const pk=E5.pos(a.root,PELV);a.shift=Math.hypot(pk[0]-p0[0],pk[1]-p0[1],pk[2]-p0[2])}
 const w=E5.fk(a.q,a.root),s=E02.statics(w,f.fl),pts=[];
 for(let k=0;k<f.fl.length;k+=4){const p=E5.pos(w[f.fl[k]],[f.fl[k+1],f.fl[k+2],f.fl[k+3]]);pts.push([p[0],p[1]])}
 let md=Infinity,me=Infinity;if(MP&&(!MREL||MREL[i])){const r=MP.mezery(w,M.ex[i],STEP0+DHS[h],{dily:CD+3,okoli:CO+4});md=r.dily;me=r.okoli}
 return {a,w,s,J:s?s.s:9,rez:s?rezerva(s.com,pts):-1e9,drift:a.drift,md,me}}
// výchozí stav
const t0=Date.now(),V0=FH.map((F,h)=>F.map((f,i)=>vyhodnot(h,i,null))),REZ_DOLNI=+(Z.rezerva_min_mm??10),REZ_HORNI=+(Z.rezerva_horni_mm??15),REZMIN=V0.map(V=>V.map(v=>Math.min(Math.max(v.rez,REZ_DOLNI),REZ_HORNI))),D0=V0.map(V=>V.map(v=>v.drift));
// uzly
// uzly: pravidelně po R snímcích, navíc zadané snímky (dalsi_uzly – např. hned za odlehčením opory, kde se má pánev rychle posunout)
// a snímky uzlů ze startu (uzly); posun mezi uzly lineárně
const UP=[...new Set([...Array.from({length:Math.ceil((N-1)/R)+1},(_,k)=>Math.min(N-1,k*R)),...(Z.dalsi_uzly||[]),...(Z.uzly||[]).map(u=>u[0])].filter(i=>i>=0&&i<N))].sort((a,b)=>a-b);
const K=UP.length,C=[];for(let k=0;k<K;k++)C.push([0,0,0]);
for(const [i,dx,dy,dz] of Z.uzly||[]){const k=UP.indexOf(i);if(k>=0)C[k]=[dx,dy,dz]}
// průběh posunu: lineárně mezi uzly, pak Gaussovo vyhlazení (σ snímků)
let kk=0;const usek=i=>{let lo=0,hi=K-2;while(lo<hi){const m=(lo+hi+1)>>1;if(UP[m]<=i)lo=m;else hi=m-1}return lo};
function prubeh(Cc,od,do_){const o=[],W=Math.ceil(3*SIG);const a=Math.max(0,od-W-1),b=Math.min(N-1,do_+W+1),raw=[];
 for(let i=a;i<=b;i++){const k=usek(i),u=(i-UP[k])/Math.max(1,UP[k+1]-UP[k]);raw.push([0,1,2].map(j=>Cc[k][j]*(1-u)+Cc[k+1][j]*u))}
 for(let i=od;i<=do_;i++){let s=[0,0,0],ws=0;for(let d=-Math.ceil(3*SIG);d<=Math.ceil(3*SIG);d++){const j=i+d;if(j<a||j>b)continue;const w=SIG>0?Math.exp(-0.5*d*d/(SIG*SIG)):(d===0?1:0);ws+=w;const r=raw[j-a];s[0]+=w*r[0];s[1]+=w*r[1];s[2]+=w*r[2]}o.push(s.map(v=>v/ws))}return o}
// mezery: výchozí stav s uzly ze startu (ne původní pohyb) – kde je mezera do RD (díly) / RO (schod) nad cílem, tam se počítá a ladí
const OKNA_M=[];
if(MP){const o0=prubeh(C,0,N-1),tes=new Uint8Array(N);for(let h=0;h<DHS.length;h++)for(let i=0;i<N;i++){const v=vyhodnot(h,i,o0[i]);if(v.md<CD+RD||v.me<CO+RO)tes[i]=1}
 MREL=new Uint8Array(N);for(let i=0;i<N;i++)if(tes[i])for(let d=-12;d<=12;d++){const j=i+d;if(j>=0&&j<N)MREL[j]=1}
 if(Z.okna_mezer!==false){let a=-1;for(let i=0;i<=N;i++){const on=i<N&&MREL[i];if(on&&a<0)a=i;if(!on&&a>=0){OKNA_M.push([a,i-1]);a=-1}}}}
const aktivni=new Set();for(const [a,b] of [...(Z.okna||[]),...OKNA_M])UP.forEach((u,k)=>{if(k>0&&k<K-1&&UP[k+1]>=a&&UP[k-1]<=b)aktivni.add(k)});
const pokuta=(v,h,i)=>{let p=0;if(v.drift>Math.max(DRIFT,D0[h][i]+0.5))p+=100+100*(v.drift-DRIFT);if(v.rez<REZMIN[h][i])p+=5*(REZMIN[h][i]-v.rez);return p};
const phi=(v,h,i)=>{const e=Math.max(0,v.J-CIL),dm=Math.max(0,CD-v.md),de=Math.max(0,CO-v.me),js=JS==null?0:Math.max(0,v.J-Math.max(JS,V0[h][i].J));return 100*e*e+0.02*v.J+pokuta(v,h,i)+WM*(dm*dm+de*de)+WJ*js*js};
const hodnota=(od,do_,Cc)=>{const o=prubeh(Cc,od,do_);let s=0;for(let h=0;h<DHS.length;h++)for(let i=od;i<=do_;i++){const v=vyhodnot(h,i,o[i-od]);s+=phi(v,h,i)}return [s]};
const HL=+(Z.hladkost??0.002),reg=c=>1e-4*(c[0]*c[0]+c[1]*c[1]+c[2]*c[2]);
// hladkost: rozdíly sousedních uzlů (mm²) – posun pánve se nesmí měnit skokem
const skok=(Cc,k)=>{let s=0;for(const j of [k-1,k+1]){if(j<0||j>=K)continue;const w=R/Math.max(1,Math.abs(UP[k]-UP[j]));for(let a=0;a<3;a++){const d=(Cc[k][a]-Cc[j][a])*w;s+=d*d*Math.min(1,1/w)}}return HL*s};
let kol=0;
if(!Z.jen_vyhodnot){const kroky=Z.kroky||[8,4,2],seznam=[...aktivni].sort((a,b)=>a-b);
 for(let sweep=0;sweep<(Z.pruchody||3);sweep++){let zlepseni=0;
  for(const k of seznam){const od=Math.max(0,UP[k-1]-Math.ceil(3*SIG)),do_=Math.min(N-1,UP[k+1]+Math.ceil(3*SIG));
   let [best]=hodnota(od,do_,C);best+=reg(C[k])+skok(C,k);if(Z.prubeh!==false&&seznam.indexOf(k)%10===0)console.error(`[ladění] průchod ${sweep+1}, uzel ${seznam.indexOf(k)+1}/${seznam.length} (snímek ${UP[k]}), ${Math.round((Date.now()-t0)/1000)} s`);
   for(const st of kroky){let lepsi=true,it=0;while(lepsi&&it<8){lepsi=false;it++;
     for(let ax=0;ax<3;ax++)for(const sg of [-1,1]){const c=C[k].slice();c[ax]+=sg*st;const mz=MEZ['xyz'[ax]];if(c[ax]<mz[0]||c[ax]>mz[1])continue;
      const Cc=C.slice();Cc[k]=c;let [h]=hodnota(od,do_,Cc);h+=reg(c)+skok(Cc,k);kol++;if(h<best-1e-6){best=h;C[k]=c;lepsi=true;zlepseni++}}}}}
  if(Z.prubeh!==false)console.error(`[ladění] průchod ${sweep+1}: zlepšení ${zlepseni}, uzlů ${seznam.length}, ${Math.round((Date.now()-t0)/1000)} s`);
  if(!zlepseni)break}}
// výsledek po snímcích
const o=prubeh(C,0,N-1),res={uzly:[],posun:o.map(v=>v.map(x=>Math.round(x*1e3)/1e3)),vysky:{},ms:0,vyhodnoceni:kol};
C.forEach((c,k)=>{if(c.some(v=>v!==0))res.uzly.push([UP[k],...c])});
DHS.forEach((DH,h)=>{const r={q:[],rt:[],drift:[],shift:[],J0:V0[h].map(v=>v.J),J:[],rez0:V0[h].map(v=>v.rez),rez:[],md:[],me:[]};
 for(let i=0;i<N;i++){const v=vyhodnot(h,i,o[i]);r.q.push(v.a.q.map(x=>Math.round(x*1e6)/1e6));r.rt.push(v.a.root.map(x=>Math.round(x*1e9)/1e9));r.drift.push(v.a.drift);r.shift.push(v.a.shift);r.J.push(v.J);r.rez.push(v.rez)
  r.md.push(Number.isFinite(v.md)?Math.round(v.md*100)/100:null);r.me.push(Number.isFinite(v.me)?Math.round(v.me*100)/100:null)}
 res.vysky[String(DH)]=r});
res.okna_mezer=OKNA_M;res.ms=Date.now()-t0;fs.writeFileSync(out,JSON.stringify(res));
