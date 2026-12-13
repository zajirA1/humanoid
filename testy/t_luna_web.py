"""Místní průchod PHP a přehrávačem. Vyžaduje PHP, Playwright a Chromium.
Používá izolovanou dočasnou složku a jednorázovou relaci jen na loopbacku.
"""
import csv
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
from playwright.sync_api import sync_playwright, expect

WEB = Path(__file__).resolve().parents[1] / 'web'


def over(browser, url, heslo, slozka):
    page = browser.new_page(viewport={'width': 1360, 'height': 930}, accept_downloads=True)
    chyby = []
    page.on('pageerror', lambda e: chyby.append(str(e)))
    page.set_default_timeout(10000)
    page.goto(url + '?model=luna')
    assert page.locator('form').get_attribute('action') == './?model=luna'
    assert 'LunaModel' not in page.content()
    page.fill('#heslo', heslo)
    page.click('button[type=submit]')
    expect(page.locator('#robot-modely a[aria-current]')).to_have_text('Luna')
    expect(page.locator('#robot-modely a')).to_have_count(3)
    expect(page.locator('#hodnoty tr')).to_have_count(4)
    expect(page.locator('#hodnoty td')).to_have_count(20)
    l = page.locator
    if os.environ.get('LUNA_NAHLED'):
        page.screenshot(path=str(Path(os.environ['LUNA_NAHLED']) / 'desktop.png'),full_page=True)
    for w in (320,390,768,960,1360):
        page.set_viewport_size(dict(width=w, height=920))
        page.wait_for_timeout(120)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), w
        if w == 390 and os.environ.get('LUNA_NAHLED'):
            page.screenshot(path=str(Path(os.environ['LUNA_NAHLED']) / 'mobil.png'),full_page=True)
    puvodni = l('#posun').input_value()
    page.click('#start')
    page.wait_for_timeout(470)
    page.click('#start')
    assert 0 < int(l('#posun').input_value()) < int(puvodni)
    page.click('#bok')
    page.click('#sily')
    page.click('#stopa')
    page.click('#iso')
    page.click('#opory')
    page.click('#spicka')
    page.click('#maxima')
    assert l('#hodnoty tr.vybrane').count() == 1
    page.click('#nyni')
    page.click('#ulozit')
    puvodni = l('#maximum').inner_text()
    page.fill('#load', '250')
    page.press('#load', 'Enter')
    expect(l('#maximum')).not_to_have_text(puvodni)
    expect(l('#riziko')).to_contain_text('Nestabilita')
    page.click('#problem')
    expect(l('#faze')).to_have_class('chyba')
    page.click('#ulozit')
    page.locator('#pokusy button').first.click()
    expect(l('#load')).to_have_value('0')
    page.locator('#pokusy button').last.click()
    expect(l('.zaznam')).to_have_count(1)
    for scena in ('flat', 'threshold', 'book', 'step', 'stairs'):
        page.select_option('#teren', scena)
        page.click('#vpred')
        page.click('#zpet')
    page.fill('#height','210')
    page.press('#height','Enter')
    expect(l('#riziko')).to_contain_text('Mimo dosah')
    page.click('#srovnat')
    expect(l('#srovnat')).to_be_enabled(timeout=30000)
    assert l('#vysky button').count() >= 11
    l('#vysky button').first.click()
    expect(l('#height')).to_have_value('5')
    page.click('#karty button:nth-child(2)')
    page.fill('#mass','0.790')
    page.press('#mass','Enter')
    page.click('#karty button:nth-child(3)')
    page.fill('#limit','0.05')
    page.press('#limit','Enter')
    expect(l('#riziko')).to_contain_text('Přetížení')
    page.select_option('#vyber','3')
    page.click('#graf')
    with page.expect_download() as a:
        page.click('#export')
    a.value.save_as(slozka / 'kontrola.csv')
    with (slozka / 'kontrola.csv').open(encoding='utf-8-sig', newline='') as f:
        radky = list(csv.DictReader(f, delimiter=';'))
    assert len(radky) == int(l('#posun').get_attribute('max')) + 1
    assert len([k for k in radky[0] if k.endswith('_Nm') and k!='mez_Nm']) == 12
    assert all(r['mez_Nm']=='0,05' and r['hmotnost_kg']=='0,79' and r['vyska_mm']=='5' for r in radky)
    page.click('#reset')
    expect(l('#maximum')).to_have_text(puvodni)
    assert not chyby, chyby
    for model, popis in [('emil','Emil na vysavači'),('','Humanoid H22'),('luna','Luna')]:
        page.get_by_role('link', name=popis, exact=True).first.click()
        expect(l('#robot-modely a[aria-current]')).to_have_text(popis)
        assert page.url==url+('?model='+model if model else '')
    page.close()
    print('Luna v PHP • přihlášení a 3 záložky, 5 šířek, 5 tratí, animace, změny, porovnání a CSV v pořádku.')


def main():
    with tempfile.TemporaryDirectory() as work, sync_playwright() as pw:
        d=Path(work)
        for folder in ('soukrome','app'):
            (d / folder).mkdir()
        for f in ('index.php','modely.css','soukrome/jadro.php','app/luna.html','app/emil-h22.html','app/emil-eta.html'):
            shutil.copyfile(WEB / f, d / f)
        heslo=secrets.token_urlsafe(24)
        subprocess.run(['php','-r',
            '''file_put_contents("soukrome/tajne.php","<?php return ".var_export(["hash"=>password_hash(stream_get_contents(STDIN),PASSWORD_DEFAULT)],true).";");'''],
            input=heslo.encode(),cwd=d,check=True)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        host=f'127.0.0.1:{port}'
        server=subprocess.Popen(['php','-d','memory_limit=384M','-S',host],cwd=d,
                                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or shutil.which('chromium'))
            try:
                over(browser,'http://'+host+'/',heslo,d)
            finally:
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == '__main__':
    main()
