// Rychlý odhad mezer z vzdálenostních polí dílů (kontrola/pevnost/mezery_pole.py) – pro doladění přelezu (etapa 8).
// const MP=require('./mezery_pole.js').nacti(cesta,PAR);  MP.mezery(w,exbits,stepH,meze) → {dily,par,okoli,skupina}
// w = fk jádra simulátoru (matice 12 čísel na článek: sloupce 3×3, pak posun). Dvojice skupin jako automatická kontrola
// (různé články; sousední jen s krytem). Mezera dvojice = menší z (body B v poli A, body A v poli B), bez znaménka.
// Odstup od podlahy a schodu z bodů povrchu se znaménkem (stejný vzorec jako prepocet.mezery). Odhad – přesnou hodnotu dává FCL.
'use strict';
const fs=require('fs');
function nacti(cesta,PAR){
 const buf=fs.readFileSync(cesta),nh=buf.readUInt32LE(0),H=JSON.parse(buf.slice(4,4+nh).toString('utf8')),zac=4+nh,h=H.krok;
 const S=H.skupiny.map(g=>{const nb=g.bodu,b=new Float32Array(nb*3);for(let i=0;i<nb*3;i++)b[i]=buf.readFloatLE(zac+g.body_od+4*i);
  const [nx,ny,nz]=g.rozmery,pole=new Uint8Array(buf.buffer,buf.byteOffset+zac+g.pole_od,nx*ny*nz);
  let c=[0,0,0];for(let i=0;i<nb;i++)for(let a=0;a<3;a++)c[a]+=b[3*i+a]/nb;let r=0;for(let i=0;i<nb;i++)r=Math.max(r,Math.hypot(b[3*i]-c[0],b[3*i+1]-c[1],b[3*i+2]-c[2]));
  return {link:g.clanek,kind:g.druh,o:g.pocatek,n:[nx,ny,nz],b,pole,c,r,bw:new Float64Array(nb*3),cw:[0,0,0]}});
 const adj=(a,b)=>(a<22&&PAR[a]===b)||(b<22&&PAR[b]===a),pary=[];
 for(let i=0;i<S.length;i++)for(let j=i+1;j<S.length;j++){const A=S[i],B=S[j];if(A.link===B.link)continue;if(adj(A.link,B.link)&&A.kind!=='cover'&&B.kind!=='cover')continue;pary.push([i,j])}
 // hodnota pole v bodě p (souřadnice článku skupiny), trilineárně; mimo mřížku = okraj (dál než okraj pole)
 function hodnota(g,x,y,z){const fx=(x-g.o[0])/h,fy=(y-g.o[1])/h,fz=(z-g.o[2])/h,[nx,ny,nz]=g.n;
  if(fx<0||fy<0||fz<0||fx>nx-1.001||fy>ny-1.001||fz>nz-1.001)return 25.5;
  const ix=fx|0,iy=fy|0,iz=fz|0,tx=fx-ix,ty=fy-iy,tz=fz-iz,k=ix+nx*(iy+ny*iz),P=g.pole,sx=1,sy=nx,sz=nx*ny;
  const c00=P[k]*(1-tx)+P[k+sx]*tx,c10=P[k+sy]*(1-tx)+P[k+sy+sx]*tx,c01=P[k+sz]*(1-tx)+P[k+sz+sx]*tx,c11=P[k+sz+sy]*(1-tx)+P[k+sz+sy+sx]*tx;
  return 0.1*((c00*(1-ty)+c10*ty)*(1-tz)+(c01*(1-ty)+c11*ty)*tz)}
 // body skupiny B (svět) do souřadnic článku A: p_A = R_A^T (p − t_A)
 function dotaz(A,B,lim,w){const t=w[A.link];let m=lim;const bw=B.bw,n=bw.length/3,e=lim+6,x0=A.lo[0]-e,y0=A.lo[1]-e,z0=A.lo[2]-e,x1=A.hi[0]+e,y1=A.hi[1]+e,z1=A.hi[2]+e;
  for(let i=0;i<n;i++){const X=bw[3*i],Y=bw[3*i+1],Z=bw[3*i+2];if(X<x0||X>x1||Y<y0||Y>y1||Z<z0||Z>z1)continue;   // bod daleko od obálky A
   const dx=X-t[9],dy=Y-t[10],dz=Z-t[11];
   const x=t[0]*dx+t[1]*dy+t[2]*dz,y=t[3]*dx+t[4]*dy+t[5]*dz,z=t[6]*dx+t[7]*dy+t[8]*dz;   // R^T: sloupce matice jsou osy
   const v=hodnota(A,x,y,z);if(v<m)m=v}return m}
 function mezery(w,exbits,stepH=210,meze={dily:14,okoli:25}){
  for(const g of S){const t=w[g.link],b=g.b,o=g.bw,n=b.length/3;let x0=1e9,y0=1e9,z0=1e9,x1=-1e9,y1=-1e9,z1=-1e9;
   for(let i=0;i<n;i++){const x=b[3*i],y=b[3*i+1],z=b[3*i+2],X=t[0]*x+t[3]*y+t[6]*z+t[9],Y=t[1]*x+t[4]*y+t[7]*z+t[10],Z=t[2]*x+t[5]*y+t[8]*z+t[11];o[3*i]=X;o[3*i+1]=Y;o[3*i+2]=Z;
    if(X<x0)x0=X;if(X>x1)x1=X;if(Y<y0)y0=Y;if(Y>y1)y1=Y;if(Z<z0)z0=Z;if(Z>z1)z1=Z}
   g.lo=[x0,y0,z0];g.hi=[x1,y1,z1];g.cw=[t[0]*g.c[0]+t[3]*g.c[1]+t[6]*g.c[2]+t[9],t[1]*g.c[0]+t[4]*g.c[1]+t[7]*g.c[2]+t[10],t[2]*g.c[0]+t[5]*g.c[1]+t[8]*g.c[2]+t[11]]}
  let best=meze.dily,bp=null;const kand=[];
  // obálky z bodů povrchu (body jsou na povrchu, mezi nimi může povrch vystoupit nejvýš o rozestup – rezerva 6 mm); nejbližší napřed
  for(const [i,j] of pary){const A=S[i],B=S[j];
   const g=Math.max(A.lo[0]-B.hi[0],B.lo[0]-A.hi[0],A.lo[1]-B.hi[1],B.lo[1]-A.hi[1],A.lo[2]-B.hi[2],B.lo[2]-A.hi[2])-6;if(g<best)kand.push([g,i,j])}
  kand.sort((p,q)=>p[0]-q[0]);
  for(const [g,i,j] of kand){if(g>=best)break;const A=S[i],B=S[j];
   const d=Math.min(dotaz(A,B,best,w),dotaz(B,A,best,w));if(d<best){best=d;bp=[A.link,A.kind,B.link,B.kind]}}
  let env=meze.okoli,ek=null;
  for(const g of S){if((exbits&1&&g.link===7&&g.kind==='body')||(exbits&2&&g.link===17&&g.kind==='body')||(exbits&4&&g.link===5&&g.kind==='sleeve')||(exbits&8&&g.link===15&&g.kind==='sleeve'))continue;
   if(g.lo[2]-6>env&&(g.lo[1]-6>env||g.lo[2]-6>stepH+env))continue;
   const o=g.bw,n=o.length/3;
   for(let i=0;i<n;i++){const x=o[3*i],y=o[3*i+1],z=o[3*i+2];let d=z;
    const dx=Math.max(Math.abs(x)-330,0),dy=Math.max(y,-280-y,0),dz=Math.max(z-stepH,0);
    const s=(dx||dy||dz)?Math.hypot(dx,dy,dz):-Math.min(-y,y+280,stepH-z);if(s<d)d=s;if(d<env){env=d;ek=[g.link,g.kind]}}}
  return {dily:best,par:bp,okoli:env,skupina:ek}}
 return {mezery,skupin:S.length,dvojic:pary.length,revize:H.revize}}
module.exports={nacti};
