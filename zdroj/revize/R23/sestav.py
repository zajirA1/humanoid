"""Publikovatelný výstup ze složky rozbaleného místního předání H22 R23."""
from pathlib import Path
import sys, hashlib, shutil
Z=Path(sys.argv[1]).resolve()
A=Path(__file__).resolve().parents[3]/'web/app'
W=A/'r23'
W.mkdir(exist_ok=True)
otisky={k:v for v,k in (r.split('  ',1) for r in (Z/'SHA256-predani.txt').read_text(encoding='ascii').splitlines())}
soubory=['Klouby-R23.html','Pohyb-R23.html','Merka-R23.html','Pohyby-R23.csv','Prelezy-R23.csv','Tisk-R23.csv','Tuhost-R23.csv','R23-podklady.zip','H22-R23-01-merky.zip','H22-R23-02-prototypy.zip','H22-R23-03-vyztuhy.zip']
for n in soubory+['Revize-R23.html']:
    assert hashlib.sha256((Z/n).read_bytes()).hexdigest()==otisky[n],n
def web(n):
    h=(Z/n).read_text(encoding='utf-8-sig').replace('href="Revize-R23.html"','href="./?model=r23"')
    for f in soubory:h=h.replace('href="'+f+'"','href="./?data=r23&amp;file='+f+'"')
    return h
for n in soubory:
    if n.endswith('.html'):(W/n).write_text(web(n),encoding='utf-8',newline='\n')
    else:shutil.copyfile(Z/n,W/n)
(A/'h22-r23.html').write_text(web('Revize-R23.html'),encoding='utf-8',newline='\n')
(W/'platne.txt').write_text('\n'.join(soubory)+'\n',encoding='ascii',newline='\n')
