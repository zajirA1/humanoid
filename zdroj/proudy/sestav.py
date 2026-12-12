"""Vloží do stránky H22 model, panel a synchronní záznamy R16. Lze opakovat."""
import argparse
import base64
import gzip
import json
import re
import zlib
from pathlib import Path

TU = Path(__file__).resolve().parent
ROOT = TU.parents[1]


def vloz(text, pred, obsah, konec):
    zacatek = obsah.splitlines()[0]
    if zacatek in text:
        vzor = re.escape(zacatek) + r'.*?' + re.escape(konec)
        text, pocet = re.subn(vzor, lambda _: obsah, text, count=1, flags=re.S)
        if pocet != 1:
            raise ValueError(f'Chybí konec bloku {zacatek}')
        return text
    if text.count(pred) != 1:
        raise ValueError(f'Nejednoznačné místo pro vložení {pred}')
    return text.replace(pred, obsah + '\n' + pred)


def nahrad(text, stary, novy):
    if novy in text:
        return text
    if text.count(stary) != 1:
        raise ValueError(f'Neznámá verze přehrávače u {stary[:55]}')
    return text.replace(stary, novy)


def aplikuj(text, profily):
    if 'EMIL H22 / R16 · APLIKACE 0.9.2' in text:
        text = nahrad(text, 'EMIL H22 / R16 · APLIKACE 0.9.2', 'EMIL H22 / R16 · APLIKACE 0.10.0')
    bloky = []
    for klic, profil in profily.items():
        raw = json.dumps(profil, separators=(',', ':'), allow_nan=False).encode()
        comp = zlib.compressobj(9, wbits=-15)
        b64 = base64.b64encode(comp.compress(raw) + comp.flush()).decode()
        bloky.append(f'<script type="application/octet-stream" id="proudy-data-{klic}" data-length="{len(raw)}">{b64}</script>')
    styl = (TU/'panel.css').read_text(encoding='utf-8')
    casti = '\n'.join(bloky + [f'<style>{styl}</style>'])
    text = vloz(text, '</head>', '<!--H22-PROUDY-DATA-->\n' + casti + '\n<!--/H22-PROUDY-DATA-->', '<!--/H22-PROUDY-DATA-->')
    panel = (TU/'panel.html').read_text(encoding='utf-8')
    text = vloz(text, '<section id="gaitComparison"', '<!--H22-PROUDY-PANEL-->\n' + panel + '\n<!--/H22-PROUDY-PANEL-->', '<!--/H22-PROUDY-PANEL-->')
    kod = '\n'.join((TU/jmeno).read_text(encoding='utf-8') for jmeno in ['model.js','chuze.js','panel.js'])
    text = vloz(text, 'r14Ready=true;', '/* H22-PROUDY-ZACATEK */\n'+kod+'\n/* H22-PROUDY-KONEC */', '/* H22-PROUDY-KONEC */')
    text = nahrad(text, ' r10ServoPanel(a,load,o);', " r10ServoPanel(a,load,o);\n if(document.documentElement.dataset.ready==='true') obnovProudy();")
    text = nahrad(text, 'function r11FloorLoad(p,w){','function r11FloorLoad(p,w,snimek=idx){')
    text = nahrad(text, 'r11SeatContacts(w,idx):[]','r11SeatContacts(w,snimek):[]')
    # Generátor póz pro otočení a úchop musí fungovat i mimo aktivní snímek.
    start = text.index('function r10ReadPose(')
    end = text.index('function r10LoadFor(', start)
    fn = text[start:end]
    if 'snimek=idx' not in fn:
        fn = re.sub(r'\bidx\b', 'snimek', fn)
        fn = fn.replace('r10ReadPose()', 'r10ReadPose(snimek=idx)')
        text = text[:start] + fn + text[end:]
    return text


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('soubor', type=Path, nargs='?', default=ROOT/'web/app/emil-h22.html')
    parser.add_argument('--zaznam', type=Path, default=ROOT/'zdroj/revize/R16/synchronni-momenty.json.gz')
    args = parser.parse_args()
    opener = gzip.open if args.zaznam.suffix == '.gz' else open
    with opener(args.zaznam, 'rt', encoding='utf-8') as f:
        data = json.load(f)
    if data['revize'] != 'R16' or set(data['profily']) != {'vybrany','rychly_210','cil_10_s','reference'}:
        raise ValueError('Chybí profily R16')
    with args.soubor.open('r',encoding='utf-8') as f:
        stranka = aplikuj(f.read(), data['profily'])
    with args.soubor.open('w',encoding='utf-8',newline='\n') as f:
        f.write(stranka)
