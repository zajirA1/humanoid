"""Převod offline balíčku H22-R22 na soubory vydávané po přihlášení."""
import re, json, zipfile, html, base64, hashlib, sys, posixpath, unicodedata
from pathlib import Path
zdroj=Path(sys.argv[1]).resolve()
cil=Path(__file__).resolve().parents[3]/'web/app'
vystup=cil/'r22'
vystup.mkdir(exist_ok=True)
hlavni='Revize-R22.html'
soubory=json.loads((zdroj/'obsah-webu.json').read_bytes())
assert soubory[0]==hlavni and all((zdroj/f).resolve().is_relative_to(zdroj) for f in soubory)
def ascii_jmeno(k):
    return unicodedata.normalize("NFKD",k).encode("ascii","ignore").decode().replace('/','-').replace('.md','.html')
jmena={k:ascii_jmeno(k) for k in soubory}
assert len(set(jmena.values()))==len(soubory)
def odkaz(k):
    return './?model=r22' if k==hlavni else './?data=r22&amp;file='+jmena[k]
def dokument(n):
    def obsah(radek):
        def link(m):
            k=posixpath.normpath(posixpath.join(posixpath.dirname(n),m[2]))
            if m[2]=='https://media.easycomposites.co.uk/datasheets/EC-TDS-Double-Sided-High-Strength-Carbon-Sheet.pdf':return '<a rel="noreferrer" href="'+m[2]+'">'+m[1]+'</a>'
            if k=='vzhled/podpory.png':return '<img alt="'+m[1]+'" src="data:image/png;base64,'+base64.b64encode((zdroj/k).read_bytes()).decode()+'">'
            if k in jmena:return '<a href="'+odkaz(k)+'">'+m[1]+'</a>'
            if k in ('kycle/rez-kycle.svg','kotniky/podešve/sablona-A4.svg','prelez/sablona-A4.svg') or (k.startswith('pevnost/vyztuhy/') and k.endswith('.svg') and (zdroj/k).is_file() and (zdroj/k).resolve().is_relative_to(zdroj)):return '<img alt="'+m[1]+'" src="data:image/svg+xml;base64,'+base64.b64encode((zdroj/k).read_bytes()).decode()+'">'
            if (zdroj/k).is_file() and k.endswith(('.svg','.stl','.json')):return m[1]+' <a href="'+odkaz('R22-podklady.zip')+'">[ZIP]</a>'
            return m[1]
        s=re.sub(r'!?\[([^\]]+)\]\(([^)]+)\)',link,html.escape(radek))
        return re.sub(r'\*\*(.*?)\*\*',r'<strong>\1</strong>',re.sub(r'`([^`]+)`',r'<code>\1</code>',s))
    out=['''<!doctype html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>H22 · R22</title><style>
    body{margin:0 auto;max-width:980px;padding:24px;font:16px/1.6 system-ui;color:#172e36;background:#f2f5f4;overflow-wrap:anywhere}h1,h2,h3{line-height:1.2;letter-spacing:-.03em}h2{margin-top:1.6em}a{color:#00685e}div{overflow:auto}table{background:white;border-collapse:collapse;font:14px/1.5 system-ui;min-width:80%}td,th{padding:9px 14px;text-align:left;border-bottom:1px solid #d4dfdc;min-width:75px}th{background:#12333d;color:white}img{max-width:100%}code{background:#e2eeed;padding:1px 3px}nav{padding-bottom:12px;margin-bottom:28px;border-bottom:1px solid #bfd4cf}nav a{font-weight:bold;font-size:15px}</style></head>
    <body><nav><a href="./?model=r22">← H22 R22</a> &nbsp; / &nbsp; <a href="./?model=r22#tisk">Podklady pro tisk</a></nav>''']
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
assert len(json.loads((zdroj/'Pohyby-R22.json').read_bytes()))==83
for k in soubory:
    f=zdroj/k
    if k==hlavni:dest=cil/'h22-r22.html'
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
print('R22',len(soubory),'souborů',sum(p.stat().st_size for p in vystup.iterdir()),'B')
