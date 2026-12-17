"""Kontrola soukromé záložky a balíčků H22 R21. Spouští PHP jen na místní smyčce."""
import os, http.client, socket, re, secrets, subprocess, tempfile, time, shutil, urllib.parse, zipfile, io
from pathlib import Path
src=Path(__file__).resolve().parents[1]/'web'
def kontrola():
    files=(src/'app/r21/platne.txt').read_text(encoding="utf-8").splitlines()
    assert len(files)==len(set(files))
    html=(src/'app/h22-r21.html').read_text(encoding="utf-8")
    assert html.count('"vysledek":')==83 and 'DATA_ZKOUSKY' not in html
    assert html.count('"spicka_B": {')==15  # 16. pohyb je samostatná chůze +11 %
    assert '1,772 mm' in html and '1,919 mm' in html
    assert len((src/'app/r21/Spicky-R21.csv').read_text(encoding="utf-8-sig").splitlines())==17
    for vlastni in [html]+[(src/'app/r21'/k).read_text(encoding='utf-8') for k in files if k.endswith('.html')]:
        for link in re.findall('href="([^"]+)"',vlastni):
            assert link.startswith('#') or link in ('./?model=r21','./?model=r21#tisk') or (link.startswith('./?data=r21&amp;file=') and link.split('file=')[1] in files),link
    for poradi,pocet in enumerate([9,25,30],1):
        soubor,=[k for k in files if k.startswith('H22-R21-0'+str(poradi)) and k.endswith('.zip')]
        with zipfile.ZipFile(src/'app/r21'/soubor) as z:
            assert z.testzip() is None
            projekty=[k for k in z.namelist() if k.endswith('.3mf')]
            assert len(projekty)==pocet
            assert not any('.gcode' in k.lower() for k in z.namelist())
            for k in projekty:
                with zipfile.ZipFile(io.BytesIO(z.read(k))) as dil:assert dil.testzip() is None
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp);(d/'soukrome').mkdir();(d/'app').mkdir()
        for k in ['index.php','soukrome/jadro.php','app/h22-r21.html']:shutil.copyfile(src/k,d/k)
        shutil.copytree(src/'app/r21',d/'app/r21')
        heslo=secrets.token_urlsafe(34)
        (d/'soukrome/tajne.php').write_text("<?php return ['hash'=>password_hash(getenv('TEST_R21'),PASSWORD_DEFAULT)];",encoding='ascii')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        p=subprocess.Popen(['php','-S','127.0.0.1:'+str(port),'-t',str(d),'index.php'],cwd=d,env={**os.environ,'TEST_R21':heslo},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            def req(path,code=200,cookie='',data=None):
                client=http.client.HTTPConnection('127.0.0.1',port,timeout=45)
                head={'Cookie':cookie}
                if data:head['Content-Type']='application/x-www-form-urlencoded'
                client.request('POST' if data else 'GET','/'+path,urllib.parse.urlencode(data) if data else None,head)
                resp=client.getresponse();v=resp.read();client.close()
                assert resp.status==code,(path,resp.status)
                assert 'noindex' in resp.getheader('X-Robots-Tag','')
                return v,resp.getheader('Set-Cookie','').split(';')[0]
            for i in range(100):
                try:first,c=req('?model=r21');break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('Místní PHP se nespustilo')
            assert b'Pohyb-R21' not in first and b'action="./?model=r21"' in first
            req('?data=r21&file=Klouby-R21.html',403)
            csrf=re.search(b'name="csrf" value="([^"]+)"',first)[1].decode()
            _,c=req('?model=r21',302,c,{'csrf':csrf,'heslo':heslo})
            text=req('?model=r21',200,c)[0]
            assert b'?model=r21" aria-current="page"' in text and b'Pohyb-R21.html' in text
            for name in ['../emil-h22.html','platne.txt','mimo.html','../soukrome/tajne.php']:
                req('?data=r21&file='+urllib.parse.quote(name),404,c)
            for k in files:
                assert req('?data=r21&file='+k,200,c)[0]==(src/'app/r21'/k).read_bytes(),k
        finally:
            p.terminate();p.wait(timeout=10)
    print("R21 OK. Přihlášení, ochrana souborů, odkazy, 83 zkoušek, tři ZIP a všech 64 projektů.")
if __name__=='__main__':kontrola()
