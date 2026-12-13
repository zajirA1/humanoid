"""Sestavení samostatné simulace bez závislostí na síti."""
from pathlib import Path
import argparse

ZDROJ = Path(__file__).resolve().parent
CIL = ZDROJ.parents[1] / 'web' / 'app' / 'luna.html'


def sestav():
    html = (ZDROJ / 'stranka.html').read_text(encoding='utf-8')
    for soubor in ('styl.css', 'model.js', 'scena.js', 'rozhrani.js'):
        data = (ZDROJ / soubor).read_text(encoding='utf-8')
        znacka = '{{' + soubor + '}}'
        if html.count(znacka) != 1 or '</script' in data.lower() or '</style' in data.lower():
            raise ValueError('Chyba při vkládání ' + soubor)
        html = html.replace(znacka, data)
    return html.encode('utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kontrola', action='store_true')
    if parser.parse_args().kontrola:
        if sestav() != CIL.read_bytes():
            raise SystemExit('Sestavte znovu stránku příkazem python3 -I zdroj/luna/sestav.py')
    else:
        CIL.write_bytes(sestav())
