"""Zvednutí rukama bez nástavců v pracovní sestavě R17 (etapa 8 pevnosti).

python3 -I zdroj/revize/zved_r17.py [--stranka web/app/emil-h22.html]

Pohyb Zvednutí na stránce byl pro úchopové nástavce, které etapa 2 zrušila (ruka nedosáhla na předmět). V pracovní sestavě R17
ho nahradí pohyby z etapy 7 (kontrola/pevnost/zved_rukama.py): dřep k předmětu, sevření madla čelistmi, vstávání s předmětem,
výdrž, spouštění a návrat; madlo 40 nebo 80 mm nad podlahou, kyčle vedou ohyb (pohyb pro předmět nad 250 g je lineární,
jinak se přetíží kyčel). Data zdroj/pevnost/pohyby/zvedani-rukama-<40|80>[-tezke].json.gz (50 Hz, na stránce 25 Hz) a výsledky
MuJoCo s konečnou hmotností robota (zdroj/pevnost/ukoly/zved-rukama.json). Statika na stránce je výpočet simulátoru (r10Loads)
s předmětem v čelistech. Archivní sestavy (R8 a starší) mají dál původní zvedání. Opakované spuštění blok nahradí.
"""
import sys, re, json, gzip, argparse
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; STRANKA = ROOT / 'web/app/emil-h22.html'
POHYBY = ROOT / 'zdroj/pevnost/pohyby'; UK = ROOT / 'zdroj/pevnost/ukoly'
sys.path.insert(0, str(ROOT / 'kontrola/pevnost'))
ZAC, KON = '/* R17-ZVED-ZACATEK */', '/* R17-ZVED-KONEC */'

def data():
    import ruka, zved_rukama as Z
    V = {}; faze = None; hz0 = None
    for klic in ('40', '80', '40-tezke', '80-tezke'):
        D = json.load(gzip.open(POHYBY / f'zvedani-rukama-{klic}.json.gz', 'rt')); hz0 = D['hz']; krok = max(1, hz0 // 25)
        if faze is None:
            faze = []; t = 0.0; celkem = sum(u['trvani_s'] for u in D['useky'])
            for u in D['useky']: faze.append([round(t / celkem, 5), u['faze']]); t += u['trvani_s']
        jm = [f[1] for f in faze]; idx = list(range(0, len(D['q']), krok))
        if idx[-1] != len(D['q']) - 1: idx.append(len(D['q']) - 1)
        V[klic] = dict(q=[[round(float(x), 2) for x in D['q'][i]] for i in idx],
                       rt=[[round(float(x), 5) for x in D['rt'][i][:9]] + [round(float(x), 2) for x in D['rt'][i][9:]] for i in idx],
                       nese=[1 if D['nese'][i] else 0 for i in idx], faze=[jm.index(D['faze'][i]) for i in idx])
    n = len(V['40']['q']); assert all(len(v['q']) == n for v in V.values())
    R = json.loads((UK / 'zved-rukama.json').read_text())
    vys = [[k.split('_')[0], 'right' if v.get('ruce') == 'pravá' else 'both', int(round(v['brem_g'])), bool(v['uspech']), round(float(v['na_mezi']), 4),
            round(float(v['naklon_max_deg']), 2), v['pad_s'], v.get('cast', '')] for k, v in R['vysledky'].items()]
    return dict(hz=hz0 // max(1, hz0 // 25), n=n, varianty=V, faze=faze, celist={'10': ruka.CELIST[10], '20': ruka.CELIST[20]},
                lehke_do_g=Z.LEHKE_DO_G, vysledky=vys, zvladne=R.get('zvladne', {}), meze=dict(naklon_deg=5.0, na_mezi=0.02))

JS = r"""
// R17 (etapa 8 pevnosti): zvednutí rukama bez nástavců – pohyby a výsledky MuJoCo z etapy 7 (zdroj/revize/zved_r17.py)
const r17Zved=JSON.parse($('r17ZvedData').textContent);window.r17Zved=r17Zved;
function r17ZvVolba(){const v=$('r17ZvVyska')?.value||'80',r=$('r17ZvRuce')?.value||'both',g=Number($('r10Mass').value)||0;return {v,r,g,klic:v+(g>r17Zved.lehke_do_g?'-tezke':'')}}
function r17ZvedInfo(){return {frames:r17Zved.n,hz:r17Zved.hz}}
function r17ZvedFaze(){return r17Zved.faze}
function r17ZvCelist(w,j){return pos(w[j],r17Zved.celist[String(j)])}
function r17ZvStred(w,ruce){const ps=ruce.map(j=>r17ZvCelist(w,j));return [0,1,2].map(a=>ps.reduce((s,p)=>s+p[a],0)/ps.length)}
const r17ZvCache=new Map();
function r17ZvMadlo(o){   // madlo v okamžiku sevření a po puštění (předmět stojí na podlaze), výška předmětu = výška madla při sevření
 const key=o.klic+'|'+o.r;if(r17ZvCache.has(key))return r17ZvCache.get(key);
 const V=r17Zved.varianty[o.klic],ruce=o.r==='both'?[10,20]:[20],a=V.nese.indexOf(1),b=V.nese.lastIndexOf(1);
 const f=k=>{const w=fk(V.q[k],V.rt[k]);return {m:r17ZvStred(w,ruce),p:ruce.map(j=>r17ZvCelist(w,j))}},A=f(a),B=f(b);
 const r={pred:A,po:B,vyska:A.m[2],ruce};r17ZvCache.set(key,r);return r}
function r17ZvedPose(time){const o=r17ZvVolba(),V=r17Zved.varianty[o.klic],n=r17Zved.n,i=Math.max(0,Math.min(n-1,Math.round(time*(n-1))));
 const q=V.q[i].slice(),rt=V.rt[i].slice(),nese=!!V.nese[i],w=fk(q,rt),M=r17ZvMadlo(o),H=M.vyska,ruce=M.ruce;
 const ted=nese?{m:r17ZvStred(w,ruce),p:ruce.map(j=>r17ZvCelist(w,j))}:(i<V.nese.indexOf(1)?M.pred:M.po);
 const bottom=[ted.m[0],ted.m[1],ted.m[2]-H],center=[ted.m[0],ted.m[1],ted.m[2]-0.6*H];
 const contacts={L:null,R:null},shares={L:0,R:0};
 if(nese)ruce.forEach((j,k)=>{const s=j===10?'L':'R';contacts[s]=ted.p[k];shares[s]=1/ruce.length});
 const fi=V.faze[i];
 return {q,rt,flags:3,phase:fi,tag:r17Zved.faze[fi][1],stage:0,r17:true,
  payload:{bottom,center,transform:[1,0,0,0,1,0,0,0,1,...bottom],contacts,shares,carried:nese?1:0,uchopy:ted.p,vyska:H,ruce:o.r},
  pickup:{surface:'floor',support:[bottom[0],bottom[1],0],hand:o.r,blocked:false,reason:'',gate:{blocked:false,reason:'',assessed:false,peak:0}}}}
function r17ZvKresli(cmd,a){   // krabice s madlem pro každou ruku: tělo pod úchyty, madlo v místě čelistí
 const p=a.payload,u=p.uchopy,H=p.vyska,top=Math.max(10,H-22),b=p.bottom,col=hex('#b8743e'),hcol=hex('#5d4a3a');
 const xs=u.map(c=>c[0]),x0=Math.min(...xs),x1=Math.max(...xs),wx=Math.max(70,x1-x0-20),cx=(x0+x1)/2;
 cmd.push(form('box',at(cx,b[1]-15,b[2]+top/2,wx,60,top),col));   // tělo krabice o 15 mm před madly (y − je dopředu), aby nezasahovalo do trupu
 for(const c of u){const s=c[0]<cx?-1:1,post=Math.max(4,c[2]-(b[2]+top));
  cmd.push(form('box',at(c[0],c[1],c[2],10,30,8),hcol));
  cmd.push(form('box',at(c[0],c[1]-12,b[2]+top+post/2,8,6,post),hcol),form('box',at(c[0],c[1]+12,b[2]+top+post/2,8,6,post),hcol));
  if(Math.abs(c[0]-cx)>wx/2)cmd.push(form('box',at((c[0]+cx+s*wx/2)/2,c[1]-15,b[2]+top-3,Math.abs(c[0]-cx)-wx/2+8,20,6),col))}}
function r17ZvVerdikt(o) {
  const zaznam = r17Zved.vysledky.find(r => r[0] === o.v && r[1] === o.r && r[2] === o.g);
  if (+$('r10Ballast').value || r14Has() || r14View) {
    return {text:'Změněná sestava nebo zátěž na zádech. Chybí dynamická zkouška.', zle:true};
  }
  if (!zaznam) return {text:'Pro tuto hmotnost a úchop chybí přesná dynamická zkouška.', zle:true};
  const [, , , dokoncil, podil, naklon, pad, usek] = zaznam;
  const meze = r17Zved.meze;
  if (!dokoncil) return {text:'Pád v čase ' + fmt(pad, 1) + ' s', zle:true};
  const vady = [];
  if (podil > meze.na_mezi) vady.push('serva na mezi ' + fmt(100 * podil, 1) + ' % času');
  if (naklon >= meze.naklon_deg) vady.push('náklon ' + fmt(naklon, 1) + '°');
  const stav = vady.length ? 'Mimo meze · ' + vady.join(', ') : 'V mezích simulace';
  return {text:stav + ' · ' + usek + '. Úchop vyžaduje samostatnou zkoušku.', zle:vady.length > 0};
}
function r17ZvPanel(out,a){const o=r17ZvVolba(),v=r17ZvVerdikt(o);
 r10Metric(out,'Úchop','Čelisti bez nástavců, '+(o.r==='both'?'každá ruka za své madlo':'pravá ruka za madlo')+' ve výšce '+fmt(a.payload.vyska,0)+' mm');
 const pocet = o.r === 'both' ? 2 : 1;
 const moment = o.g / 1000 * 9.80665 * .045 / (2 * .5 * pocet);
 const zatizeni = moment / .104;
 r10Metric(out,'Sevření třením',fmt(moment,3)+' N·m na čelist · '+fmt(100*zatizeni,1)+' % pracovní meze XL330 při μ = 0,5 a rameni 45 mm. '+(zatizeni>1?'Překročeno. Sniž hmotnost nebo použij tvarové zachycení.':'Statický odhad bez rezervy na zrychlení.'),zatizeni>1);
 r10Metric(out,'Dynamika těla · etapa 7',v.text,v.zle);
 r10Metric(out,'Pohyb',(o.g>r17Zved.lehke_do_g?'pro předmět nad '+r17Zved.lehke_do_g+' g (lineární ohyb)':'pro lehký předmět (kyčle vedou ohyb, těžiště nad chodidly)'))}
function r17ZvUI(){const on=mode==='pickup'&&r9IsActive(),m=$('r10Mass');
 for(const id of ['r10Object','r10Hands','r11GripError','r11GripSignal']){const l=$(id)?.closest('label');if(l&&l.hidden!==on)l.hidden=on}
 const s=$('r10SurfaceLabel');if(s&&s.hidden!==on)s.hidden=on;
 for(const id of ['r17ZvVyskaL','r17ZvRuceL']){const l=$(id);if(l&&l.hidden===on)l.hidden=!on}
 const mx=on?'1500':'600';if(m.max!==mx){m.max=mx;m.step=on?'25':'5';if(+m.value>+mx)m.value=mx;$('r10MassValue').textContent=fmt(+m.value,0)+' g'}}
for(const id of ['r17ZvVyska','r17ZvRuce'])$(id).onchange=()=>{stop();acc=0;r10RefreshSequence();fillPhases();$('slider').max=info().frames-1;idx=Math.min(idx,info().frames-1);render()};
"""
UI = ('<label id="r17ZvVyskaL" hidden>Madlo nad podlahou<select id="r17ZvVyska"><option value="80">80 mm</option><option value="40">40 mm</option></select></label>'
      '<label id="r17ZvRuceL" hidden>Ruce<select id="r17ZvRuce"><option value="both">Oběma rukama</option><option value="right">Pravou rukou</option></select></label>')
OPRAVY = [
    ("function r10PickupPose(time,opt) {\n", "function r10PickupPose(time,opt) {\n if(r9IsActive()&&window.r17Zved)return r17ZvedPose(time,opt);\n"),
    ("  if(mode==='pickup')return r10PickupInfo;\n  return r10Turn;", "  if(mode==='pickup')return r9IsActive()&&window.r17Zved?r17ZvedInfo():r10PickupInfo;\n  return r10Turn;"),
    ("phaseLists.pickup=r10PickupPhases.map(([loc,name])=>({frame:Math.round(loc*(r10PickupInfo.frames-1)),name,description:''}));",
     "phaseLists.pickup=(r9IsActive()&&window.r17Zved?r17ZvedFaze():r10PickupPhases).map(([loc,name])=>({frame:Math.round(loc*(r10Sequence().frames-1)),name,description:''}));"),
    ("const key=[snimek,$('r8Assembly').value,$('r10Object').value,", "const key=[snimek,$('r8Assembly').value,$('r17ZvVyska')?.value,$('r17ZvRuce')?.value,$('r10Object').value,"),
    ("r10PickupPose(snimek/(r10PickupInfo.frames-1),", "r10PickupPose(snimek/(r10Sequence().frames-1),"),
    ("  if(mode==='pickup')r10DrawObjects(cmd,a.payload,a.pickup.support);", "  if(mode==='pickup'){if(a.r17)r17ZvKresli(cmd,a);else r10DrawObjects(cmd,a.payload,a.pickup.support);}"),
    ("  if(mode==='pickup'){\n    const g=a.pickup.gate;\n    r10Metric(out,'Nástavce','2 × 32 g · demontovatelné');\n    r10Metric(out,'Úchop',a.payload.kind==='mug'?'Přídavný třmen nad hrnkem':a.payload.kind==='box'?'Nosná poutka na krabici':'Ponožka se třemi přišitými textilními poutky');\n    r10Metric(out,'Předpoklad manipulace','Poloha předmětu zaměřena. Pro skutečný zdvih nutno průběžně potvrdit oba dotyky a přítlak.');",
     "  r17ZvUI();\n  if(mode==='pickup'){\n    const g=a.r17?null:a.pickup.gate;\n    if(a.r17)r17ZvPanel(out,a);else{\n    r10Metric(out,'Nástavce','2 × 32 g · demontovatelné');\n    r10Metric(out,'Úchop',a.payload.kind==='mug'?'Přídavný třmen nad hrnkem':a.payload.kind==='box'?'Nosná poutka na krabici':'Ponožka se třemi přišitými textilními poutky');\n    r10Metric(out,'Předpoklad manipulace','Poloha předmětu zaměřena. Pro skutečný zdvih nutno průběžně potvrdit oba dotyky a přítlak.');}"),
    ("    if(carried>.001 && $('r10Hands').value==='both'){", "    if(carried>.001 && (a.r17?a.payload.ruce==='both':$('r10Hands').value==='both')){"),
    ("  $('r10GripView').hidden=!pickup;\n", "  $('r10GripView').hidden=!pickup;r17ZvUI();\n"),
]

def aplikuj(s):
    D = data(); blok = '<script type="application/json" id="r17ZvedData">' + json.dumps(D, separators=(',', ':'), ensure_ascii=False) + '</script>'
    if 'id="r17ZvedData"' in s: s = re.sub(r'<script type="application/json" id="r17ZvedData">.*?</script>', lambda _: blok, s, count=1, flags=re.S)
    else:
        m = re.search(r'<script type="application/json" id="r17Data">', s); e = s.index('</script>', m.end()) + len('</script>'); s = s[:e] + blok + s[e:]
    if 'id="r17ZvVyskaL"' not in s:
        a = '<label id="r10SurfaceLabel">Zvednout z<select id="r10Surface"><option value="table">Podstavce</option><option value="floor">Podlahy</option></select></label>'
        if s.count(a) != 1: sys.exit('nenalezeno místo pro ovládání R17')
        s = s.replace(a, a + UI)
    jsblok = ZAC + JS + KON + '\n'
    if ZAC in s: s = re.sub(re.escape(ZAC) + r'.*?' + re.escape(KON) + r'\n', lambda _: jsblok, s, count=1, flags=re.S)
    else:
        a = 'function r10PickupPose(time,opt) {'
        if s.count(a) != 1: sys.exit('nenalezen r10PickupPose')
        s = s.replace(a, jsblok + a)
    for a, b in OPRAVY:
        if b in s: continue
        if s.count(a) != 1: sys.exit('nesouhlasí místo úpravy: ' + a[:80])
        s = s.replace(a, b)
    return s, D

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--stranka', default=str(STRANKA)); x = a.parse_args()
    p = Path(x.stranka); s, D = aplikuj(p.read_text(encoding='utf-8')); p.write_text(s, encoding='utf-8')
    print('zvednutí rukama R17:', D['n'], 'snímků po', D['hz'], 'Hz,', len(D['vysledky']), 'výsledků MuJoCo')
