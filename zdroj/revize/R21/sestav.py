"""Převod offline balíčku H22-R21 na soubory vydávané po přihlášení."""
import re, json, zipfile, html, base64, hashlib, sys, posixpath, unicodedata
from pathlib import Path
zdroj=Path(sys.argv[1]).resolve()
cil=Path(__file__).resolve().parents[3]/'web/app'
vystup=cil/'r21'
vystup.mkdir(exist_ok=True)
hlavni='Revize-R21.html'
soubory=[hlavni,'Klouby-R21.html','Pohyb-R21.html','H22-R21-01-merky.zip','H22-R21-02-prototypy.zip','H22-R21-03-tuhost.zip',
    'JEMNA.md','Spicky-R21.csv','Varianty-R21.csv','CTI-ME.md','CHUZE.md','CITLIVOST.md','PRELEZ.md','MADLA.md','VSTAVANI.md','kotniky/overeni-R21.md','kycle/README.md','pevnost/NOSNOST.md',
    'tisk/README.md','tisk/01-merky/CTI-ME.md','tisk/02-prototypy/CTI-ME.md','tisk/03-tuhost/CTI-ME.md',
    'Pohyby-R21.csv','tisk/tisk.csv','tisk/03-tuhost/zkousky.csv','kycle/B/prechody.csv','kycle/B/pul-srouby.csv','kycle/mereni-prazdne.csv',
    'pevnost/vstavani/pohyby.csv','pevnost/vstavani/řezy.csv','pevnost/vstavani/osy.csv','pevnost/vstavani/rámy.csv','pevnost/vstavani/B/chodidla.csv','pevnost/otocky.csv','pevnost/chuze-1ms.csv','pevnost/pruhyby-1ms.csv','pevnost/paze-1ms.csv','pevnost/sily-chodidel.csv','pevnost/uchop.csv']
def ascii_jmeno(k):
    return unicodedata.normalize("NFKD",k).encode("ascii","ignore").decode().replace('/','-').replace('.md','.html')
jmena={k:ascii_jmeno(k) for k in soubory}
assert len(set(jmena.values()))==len(soubory)
def odkaz(k):
    return './?model=r21' if k==hlavni else './?data=r21&amp;file='+jmena[k]
def dokument(n):
    def obsah(radek):
        def link(m):
            k=posixpath.normpath(posixpath.join(posixpath.dirname(n),m[2]))
            if k in jmena:return '<a href="'+odkaz(k)+'">'+m[1]+'</a>'
            if k=='kycle/rez-kycle.svg':return '<img alt="'+m[1]+'" src="data:image/svg+xml;base64,'+base64.b64encode((zdroj/k).read_bytes()).decode()+'">'
            return m[1]
        s=re.sub(r'!?\[([^\]]+)\]\(([^)]+)\)',link,html.escape(radek))
        return re.sub(r'\*\*(.*?)\*\*',r'<strong>\1</strong>',re.sub(r'`([^`]+)`',r'<code>\1</code>',s))
    out=['''<!doctype html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>H22 · R21</title><style>
    body{margin:0 auto;max-width:980px;padding:24px;font:16px/1.6 system-ui;color:#172e36;background:#f2f5f4;overflow-wrap:anywhere}h1,h2,h3{line-height:1.2;letter-spacing:-.03em}h2{margin-top:1.6em}a{color:#00685e}div{overflow:auto}table{background:white;border-collapse:collapse;font:14px/1.5 system-ui;min-width:80%}td,th{padding:9px 14px;text-align:left;border-bottom:1px solid #d4dfdc;min-width:75px}th{background:#12333d;color:white}img{max-width:100%}code{background:#e2eeed;padding:1px 3px}nav{padding-bottom:12px;margin-bottom:28px;border-bottom:1px solid #bfd4cf}nav a{font-weight:bold;font-size:15px}</style></head>
    <body><nav><a href="./?model=r21">← H22 R21</a> &nbsp; / &nbsp; <a href="./?model=r21#tisk">Podklady pro tisk</a></nav>''']
    tab=False
    for radek in (zdroj/n).read_text(encoding="utf-8-sig").splitlines()+['']:
        s=radek.strip()
        if s.startswith('|') and s.endswith('|'):
            if not s.strip('| :-'):continue
            if not tab:out.append('<div><table>')
            typ='td' if tab else 'th'
            out.append('<tr>'+''.join('<'+typ+'>'+obsah(c.strip())+'</'+typ+'>' for c in s[1:-1].split('|'))+'</tr>')
            tab=True
            continue
        if tab:out.append('</table></div>');tab=False
        if not s:continue
        h=len(s)-len(s.lstrip('#'))
        typ='h'+str(h) if h else 'p'
        out.append('<'+typ+'>'+obsah(s[h:].strip())+'</'+typ+'>')
    return '\n'.join(out)+'</body></html>\n'
assert len(json.loads((zdroj/'Pohyby-R21.json').read_bytes()))==83
for k in soubory:
    f=zdroj/k
    if k==hlavni:dest=cil/'h22-r21.html'
    else:dest=vystup/jmena[k]
    if f.suffix=='.zip':
        with zipfile.ZipFile(f) as z:assert z.testzip() is None
        dest.write_bytes(f.read_bytes())
    elif f.suffix=='.csv':dest.write_bytes(f.read_bytes())
    else:
        if f.suffix=='.html':
            def prepis(m):
                return m[0] if m[1].startswith('#') else 'href="'+odkaz(m[1])+'"'
            s=re.sub(r'href="([^"]+)"',prepis,f.read_text(encoding='utf-8'))
        else:s=dokument(k)
        dest.write_bytes(s.replace('\r\n','\n').encode('utf-8'))
(vystup/'platne.txt').write_bytes(('\n'.join(sorted(jmena[k] for k in soubory if k!=hlavni))+'\n').encode())
print('R21',len(soubory),'souborů',sum(p.stat().st_size for p in vystup.iterdir()),'B')
