"""Pevnostní etapy 0–7 počítají s modelem a geometrií R16 (zdroj/revize/R16/data), i když je vydaná novější revize.

Skripty oddílu Pevnost tento modul importují dřív než prepocet / tempo_schodu: nastaví H22_DATA (složku s model.json,
geometrie.json.gz a vychozi*.json), pokud ji nenastavil volající. Výsledky etap tak zůstanou opakovatelné i po vydání R17,
které do kontrola/data dá nové rámy, hmotnosti a doladěný přelez (jejich úpravu by etapy jinak započítaly podruhé).
"""
import os
from pathlib import Path
DATA = Path(__file__).resolve().parents[2] / 'zdroj' / 'revize' / 'R16' / 'data'
os.environ.setdefault('H22_DATA', str(DATA))
