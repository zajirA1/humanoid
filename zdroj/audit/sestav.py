"""Sestavení aplikace 0.24 nad vydáním R17. Při opakovaném běhu nahradí vlastní bloky."""
import gzip
import json
import re
import sys
from pathlib import Path

TU = Path(__file__).resolve().parent
ROOT = TU.parents[1]
sys.path.insert(0, str(TU.parent))
from proudy.sestav import aplikuj as proudy
from revize.zved_r17 import JS, ZAC, KON

def blok(s, tag, obsah):
    a, b = '<!--' + tag + '-->', '<!--/' + tag + '-->'
    if a in s:
        s = s[:s.index(a)] + s[s.index(b) + len(b):]
    return s.replace('</head>', a + obsah + b + '</head>', 1)

def sestav(s, data, zaznam):
    if 'id="revR17"' not in s or 'id="revR18"' in s:
        raise ValueError('Audit je vázaný na geometrii R17.')
    if zaznam.get('revize') != 'R17' or set(zaznam['profily']) != {'vybrany','reference'}:
        raise ValueError('Očekávám oba synchronní záznamy R17.')
    s = s.replace('APLIKACE 0.23.0', 'APLIKACE 0.24.0')
    s = s.replace('Načítám simulátor Emil H22 (12 MB)', 'Načítám simulátor Emil H22')
    s = s.replace('Odhad hmotnosti s oběma návleky činí 3,03 kg.', 'Výpočet R17 s návleky používá hmotnost 3,80 kg.')
    s = s.replace('hmotnost 3,03 kg s návleky', 'hmotnost 3,80 kg s návleky')
    s = s.replace('gl.clearColor(.89,.92,.89,1)', 'gl.clearColor(.854,.902,.93,1)')
    s = s.replace('float l=.76+.21*dot(no,normalize(vec3(-.25,-.65,.8)))+.09*dot(no,vec3(.8,.3,.2));color=col*l;',
                  'float l=.82+.29*dot(no,normalize(vec3(-.25,-.65,.8)))+.11*dot(no,vec3(.8,.3,.2));color=col*l+vec3(.038,.06,.085)*(1.-abs(dot(no,look)));')
    s = s.replace('R12 • dvě STS3250-C001 na každé boční kyčli.', 'R17 · dvě STS3250-C002 na každé boční kyčli.')
    s = s.replace('id="r10Mass" min="0" max="600" step="5" value="180"', 'id="r10Mass" min="0" max="600" step="5" value="250"')
    s = s.replace('for="r10Mass">180 g</output>', 'for="r10Mass">250 g</output>')
    s = s.replace('hidden>Madlo nad podlahou<select id="r17ZvVyska"><option value="80">80 mm</option><option value="40">', 'hidden>Jmenovitá výška madla<select id="r17ZvVyska"><option value="80">80 mm</option><option value="40" selected>')
    if 'window.h22Odchylka=' not in s:
        s = s.replace("r14Ready=true;", "window.h22Odchylka=()=>r14Has()||r14View; r14Ready=true;", 1)
    s = s.replace("return 'STS3250-C001';", "return 'STS3250-C002';")
    # Stisk patří k momentu čelisti před hledáním maxima, v detailu kloubu i v proudu.
    if '/* R17-STISK */' not in s:
        marker = '    if(options.kind)for(const [side,j] of [[0,11],[1,21]]){'
        if s.count(marker) != 1:
            raise ValueError('Nenalezeno místo pro výpočet stisku R17.')
        s = s.replace(marker, """    /* R17-STISK */
    if(modelKey==='r9' && options.uchopy && payloadKg>0){
      for(const [side,j] of [[0,11],[1,21]]){
        const pressure=payloadKg*fractions[side]*9.80665*.045/(2*.5);
        if(pressure>0) tau[j]=Math.abs(r11JawSelf[side])+pressure;
      }
    }
""" + marker)
        s = s.replace("  r10LoadExtra.textContent=detail;", """  if(grip && a.r17 && a.payload?.carried && a.payload.shares[side===11?'L':'R']>0)
    detail+=' Včetně přítlaku čelisti při tření 0,5 a rameni 45 mm.';
  r10LoadExtra.textContent=detail;""")
    # Zvedání používá původní datový blok a opravené ovládání R17.
    s = s[:s.index(ZAC)+len(ZAC)] + '\n' + JS.strip() + '\n' + s[s.index(KON):]
    s = proudy(s, zaznam['profily'])
    s = s.replace('type="application/octet-stream" id="proudy-data-', 'type="application/octet-stream" data-revize="R17" id="proudy-data-')
    styl = (TU/'styl.css').read_text(encoding='utf-8')
    js = (TU/'rozhrani.js').read_text(encoding='utf-8')
    vysledky = (TU/'vysledky.js').read_text(encoding='utf-8')
    js = js.replace('// H22-VYSLEDKY', vysledky.strip())
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',',':')).replace('</','<\\/')
    obsah = '<style>' + styl + '</style><script type="application/json" id="h-audit-data">' + payload + '</script>'
    # Listener z přehrávače před DOMContentLoaded vytvoří inspektor mezer.
    obsah += '<script>document.addEventListener("DOMContentLoaded",()=>queueMicrotask(()=>setTimeout(()=>{\n' + js + '\n},0)),{once:true});</script>'
    s = blok(s, 'H22-AUDIT', obsah)
    return s

if __name__ == '__main__':
    target = ROOT/'web/app/emil-h22.html'
    data = {k:json.loads((TU/(k+'.json')).read_text(encoding='utf-8')) for k in ('serva','plasty','korekce')}
    with gzip.open(TU/'synchronni-momenty.json.gz', 'rt', encoding='utf-8') as f:
        zaznam = json.load(f)
    html = sestav(target.read_text(encoding='utf-8'), data, zaznam)
    target.write_text(html, encoding='utf-8', newline='\n')
