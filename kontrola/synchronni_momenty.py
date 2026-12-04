"""Synchronní moment a rychlost všech 22 os při přelezu R16 pro odhad proudů.

python -I kontrola/synchronni_momenty.py zdroj/revize/R16/synchronni-momenty.json.gz
Vyžaduje MuJoCo 3.3.7, NumPy, SciPy a Node.js. Zápis nevyžaduje python-fcl.
"""
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepocet as P
import tempo_schodu as T


REVIZE = T.KONTROLA.parent / "zdroj/revize/R16"
KROK_S = 0.001
# Krok dynamiky 1 ms; do přehrávače ukládáme každý desátý krok.
DELITEL = 10


def otisk(cesta):
    return hashlib.sha256(cesta.read_bytes()).hexdigest()


def prubeh(data, geometrie, puvodni, rozvrh=None):
    casy, moment, omega = [], [], []

    def zapis(krok, cas, sila, rychlost):
        if krok % DELITEL == 0:
            casy.append(round(cas, 3))
            moment.append(np.round(sila, 4).tolist())
            omega.append(np.round(rychlost, 4).tolist())

    parametry = {}
    if rozvrh is not None:
        # Parametrizace se v archivním výpočtu nejprve aplikuje v plné
        # přesnosti a až při zápisu rozvrhu se zaokrouhlí na osm míst.
        parametry = dict(casy_s=rozvrh, pohon=T.POHON, hz_zaznamu=50)
    vysledek, _ = P.simuluj(
        data["frames"], data["P"], data["E"], data["links"], geometrie,
        data["dopredny_moment"], vzorek_pohonu=zapis, **parametry)
    # Kontaktní dynamika může být na dvou strojích mírně odlišná. Po prvním
    # pádu v novém běhu nebo archivním přehrávaném profilu data nezobrazujeme.
    pady = [v for v in (puvodni["pad_s"], vysledek["pad_s"]) if v is not None]
    konec = min(pady) if pady else casy[-1]
    n = np.searchsorted(casy, konec + 1e-8, side="right")
    if not n:
        raise ValueError("Chybí vzorky před ztrátou opory.")
    return dict(casy_s=casy[:n], moment=moment[:n], omega=omega[:n],
                pad_s=vysledek["pad_s"], archiv_pad_s=puvodni["pad_s"],
                odchylka_konec_mm=round(vysledek["odchylka_konec_mm"], 4),
                archiv_odchylka_konec_mm=round(puvodni["odchylka_konec_mm"], 4))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vystup", type=Path)
    cesta = parser.parse_args().vystup
    zdroj = REVIZE / "pohyb.json"
    tempo_cesta = REVIZE / "tempo-schodu.json"
    tempo = json.loads(tempo_cesta.read_text(encoding="utf-8"))
    pohyb = json.loads(zdroj.read_text(encoding="utf-8"))
    if (mujoco.__version__ != tempo["mujoco"] or P.M["revize"] != "R16" or
            otisk(zdroj) != tempo["kontrolni_soucet_pohybu"] or
            P.M["q"] != pohyb["q"] or P.M["rt"] != pohyb["rt"] or
            tempo["krok_dynamiky_s"] != KROK_S):
        raise ValueError("Změněná revize, plán, verze MuJoCo nebo krok integrace.")
    data = T.nacti_prizpusobeni((210,))[210]
    geometrie, _ = P.nacti_geometrii(data["edits"], pouze_vrcholy=True)
    T.DATA = {210: data}  # časování volí podle rychlosti změny konkrétní trajektorie
    profily = {}
    for klic, profil in [("vybrany", "běžný"), ("rychly_210", "rychlý 210 mm"),
                         ("cil_10_s", "10 s přenos opor")]:
        predloha = tempo[klic]
        rozvrh = T.casova_osa(predloha["delka_s"], profil)
        if not np.allclose(rozvrh, predloha["casy_s"], atol=5.1e-9, rtol=0):
            raise ValueError(f"Časování profilu {klic} neodpovídá přehrávači.")
        profily[klic] = prubeh(data, geometrie, predloha, rozvrh)
        print(klic, len(profily[klic]["moment"]), flush=True)

    # Historická reference vznikla skriptem zdroj/r15/dynamika.py. Zachovat
    # pevný pohyb, původní setrvačnosti a původní omezení momentu bez otáček.
    n = len(pohyb["q"])
    pevne = dict(q=pohyb["q"], rt=pohyb["rt"], drift=[0] * n, shift=[0] * n)
    reference = T.nacti_prizpusobeni((210,), pevne_polohy=pevne)[210]
    ref_geo, _ = P.nacti_geometrii({}, pouze_vrcholy=True)
    ref_vysledek = json.loads((REVIZE / "dynamika.json").read_text(encoding="utf-8"))
    profily["reference"] = prubeh(reference, ref_geo, ref_vysledek["souhrn"])
    print("reference", len(profily["reference"]["moment"]), flush=True)

    soubor = dict(
        revize="R16", mujoco=mujoco.__version__, jednotka="N·m", omega_jednotka="rad/s",
        krok_s=KROK_S, vzorkovani_hz=round(1 / KROK_S / DELITEL), osy=P.JN,
        pohyb_sha256=otisk(zdroj), tempo_sha256=otisk(tempo_cesta), profily=profily)
    obsah = json.dumps(soubor, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    cesta.write_bytes(gzip.compress(obsah.encode("utf-8"), compresslevel=9, mtime=0))


if __name__ == "__main__":
    main()
