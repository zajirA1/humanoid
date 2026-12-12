"""Pevnostní kritéria pro nosné díly Emila (plán přepracování, etapa 0).

Materiál PETG, tisk FDM. Meze jsou konzervativní, dokud je nenahradí zkoušky skutečného tisku (etapa 8).
Provozní stav = 1,5× špičky ze simulace všech úkolů; mezní stav = blokovací moment poháněcího serva nebo pád.
"""
PETG = dict(
    pevnost_vrstvy_MPa=40.0,      # tah v rovině vrstev (obvody)
    pevnost_napric_MPa=15.0,      # tah kolmo na vrstvy (spoj vrstev)
    modul_MPa=1800.0,
    poisson=0.38,
)
REZERVA_PROVOZ = 3.0
REZERVA_MEZNI = 1.5
FAKTOR_PROVOZ = 1.5               # na špičky ze simulace
FAKTOR_BLOKOVANI = 3.0            # historický odhad R16 pro hodnot(), pouze STS3215
# Pro zatížení úchytu rozhoduje fyzický moment, nikoli limit regulátoru
# ani jmenovitá zatížitelnost dvojice při nerovnoměrném dělení momentu.
STALL_3215 = 30 * 0.0980665       # 12 V, N·m
STALL_3250 = 50 * 0.0980665       # C002, 12 V, N·m
STALL_XL330 = 0.52                # M288, 5 V, N·m
STALL_DVOJICE = 2 * STALL_3250    # souběžné zablokování, bez omezení proudu

MEZE = dict(
    provoz_vm=PETG['pevnost_vrstvy_MPa'] / REZERVA_PROVOZ,     # 13,3 MPa
    provoz_z=PETG['pevnost_napric_MPa'] / REZERVA_PROVOZ,      # 5 MPa
    mezni_vm=PETG['pevnost_vrstvy_MPa'] / REZERVA_MEZNI,       # 26,7 MPa
    mezni_z=PETG['pevnost_napric_MPa'] / REZERVA_MEZNI,        # 10 MPa
    posun_mm=0.5, natoceni_deg=0.5, retezec_mm=3.0,
    retezec_nohy_mm=10.0,     # rozhodnutí majitele 10. 12. 2026: u nohou mez řetězce 10 mm, průhyb se předkoriguje v pohybu (poddajne.py)
    stena_mm=3.0, kolem_sroubu_mm=3.0, zaobleni_mm=2.0,
    narust_hmotnosti=0.20,    # rozhodnutí majitele 8. 12. 2026 (dříve 10 %) – od 10. 12. už ne strop, jen srovnání:
    hmotnost_strop=False,     # rozhodnutí majitele 10. 12. 2026: hmotnost rozhodne simulace všech úkolů se stávajícími servy
)


def hodnot(vm_sim, z_sim):
    """Napětí ze simulace (MPa, horní odhad) → splnění provozního a mezního stavu."""
    pv, pz = FAKTOR_PROVOZ * vm_sim, FAKTOR_PROVOZ * z_sim
    mv, mz = FAKTOR_BLOKOVANI * vm_sim, FAKTOR_BLOKOVANI * z_sim
    provoz = pv <= MEZE['provoz_vm'] and pz <= MEZE['provoz_z']
    mezni = mv <= MEZE['mezni_vm'] and mz <= MEZE['mezni_z']
    return dict(provoz=provoz, mezni=mezni, provoz_vm=pv, provoz_z=pz, mezni_vm=mv, mezni_z=mz,
                rezerva_z=(MEZE['provoz_z'] / pz) if pz > 0 else None)
