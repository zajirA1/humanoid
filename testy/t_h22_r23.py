"""Kontrola soukromé záložky a balíčků H22 R23. Spouští PHP jen na místní smyčce."""
import os, http.client, socket, re, secrets, subprocess, tempfile, time, shutil, urllib.parse, zipfile, io
from pathlib import Path
src=Path(__file__).resolve().parents[1]/'web'
def kontrola():
    files=(src/'app/r23/platne.txt').read_text(encoding="utf-8").splitlines()
    assert len(files)==len(set(files))
    html=(src/'app/h22-r23.html').read_text(encoding="utf-8")
    assert html.count('"vysledek":')==83 and 'DATA_ZKOUSKY' not in html
    assert 'DATA_PRELEZ' not in html and 'MALAREZERVA' not in html and '7,22' in html and '%%GRAMY%%' not in html
    assert len((src/'app/r23/Pohyby-R23.csv').read_text(encoding='utf-8-sig').splitlines())==84
    for vlastni in [html]+[(src/'app/r23'/k).read_text(encoding='utf-8') for k in files if k.endswith('.html')]:
        for link in re.findall('href="([^"]+)"',vlastni):
            assert link.startswith('#') or link in ('https://cdn.shopify.com/s/files/1/0625/4185/6821/files/CarbonX_CF_PETG_TDS_v3.pdf?v=1723942765','https://home.engineering.iastate.edu/~shermanp/STAT447/STAT%20Articles/Beam_Deflection_Formulae.pdf') or link in ('./?model=r23','./?model=r23#tisk') or (link.startswith('./?data=r23&amp;file=') and link.split('file=')[1] in files),link
    from hashlib import sha256
    with zipfile.ZipFile(src/'app/r23/R23-podklady.zip') as z:
        assert z.testzip() is None
        assert sha256(z.read('pevnost/prelezy.json')).hexdigest()=='90121500823778feaf984ac26046941fc7e79f11ea9caea55c7338db786be399'
        assert len(z.read('Prelezy-R23.csv').splitlines())==4
        assert len(z.read('trup/vysledky.csv').splitlines())==427
        import json
        profily=json.loads(z.read('Pohyby-R23.json'))
        hotovo=[x for x in profily if x['dokoncil']=='ano']
        assert len(profily)==83 and len(hotovo)==41
        assert len([p for p in profily if p['kontakt']])==71
        assert max(p['noha_mm'] for p in hotovo)<10
        assert max(p['ruka_mm'] for p in hotovo if p['skupina']=='Přelezy F')<3
        assert z.read('Pohyby-R23.csv')==(src/'app/r23/Pohyby-R23.csv').read_bytes()
        for k in ['Tisk-R23.csv','Tuhost-R23.csv','Prelezy-R23.csv']:
            assert z.read(k)==(src/'app/r23'/k).read_bytes()
    pocitadlo=set()
    for poradi,pocet in enumerate([14,26,2],1):
        soubor,=[k for k in files if k.startswith('H22-R23-0'+str(poradi)) and k.endswith('.zip')]
        with zipfile.ZipFile(src/'app/r23'/soubor) as z:
            assert z.testzip() is None
            projekty=[k for k in z.namelist() if k.endswith('.3mf')]
            assert len(projekty)==pocet
            assert not any('.gcode' in k.lower() for k in z.namelist())
            pocitadlo.update(sha256(z.read(k)).digest() for k in projekty)
            for k in projekty:
                with zipfile.ZipFile(io.BytesIO(z.read(k))) as dil:assert dil.testzip() is None
    assert len(pocitadlo)==40
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp);(d/'soukrome').mkdir();(d/'app').mkdir()
        for k in ['index.php','soukrome/jadro.php','app/h22-r23.html']:shutil.copyfile(src/k,d/k)
        shutil.copytree(src/'app/r23',d/'app/r23')
        heslo=secrets.token_urlsafe(34)
        (d/'soukrome/tajne.php').write_text("<?php return ['hash'=>password_hash(getenv('TEST_R23'),PASSWORD_DEFAULT)];",encoding='ascii')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        p=subprocess.Popen(['php','-S','127.0.0.1:'+str(port),'-t',str(d),'index.php'],cwd=d,env={**os.environ,'TEST_R23':heslo},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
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
                try:first,c=req('?model=r23');break
                except OSError:time.sleep(.1)
            else:raise RuntimeError('Místní PHP se nespustilo')
            assert b'Pohyb-R23' not in first and b'action="./?model=r23"' in first
            req('?data=r23&file=Klouby-R23.html',403)
            csrf=re.search(b'name="csrf" value="([^"]+)"',first)[1].decode()
            _,c=req('?model=r23',302,c,{'csrf':csrf,'heslo':heslo})
            text=req('?model=r23',200,c)[0]
            assert b'?model=r23" aria-current="page"' in text and b'Pohyb-R23.html' in text
            for name in ['../emil-h22.html','platne.txt','mimo.html','../soukrome/tajne.php']:
                req('?data=r23&file='+urllib.parse.quote(name),404,c)
            for k in files:
                assert req('?data=r23&file='+k,200,c)[0]==(src/'app/r23'/k).read_bytes(),k
        finally:
            p.terminate();p.wait(timeout=10)
    print("R23 OK. Přihlášení, ochrana souborů, odkazy, 83 zkoušek, podklady, tři tiskové sady, 40 různých projektů a dvě opakované měrky.")
if __name__=='__main__':kontrola()
