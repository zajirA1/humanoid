"""Etapa 8 (vydání R17): doladění volných končetin v doladěném přelezu – stejný postup jako automatická kontrola
(kontrola/doladeni.py: úseky švihu se společnou změnou kloubů s náběhem, pak jednotlivé polohy s vyhlazením), ale mezery
počítá z vzdálenostních polí dílů R17 (mezery_pole.py) místo FCL, aby to netrvalo hodiny, a míří o 1 mm výš (rezerva na odhad).

python3 -I kontrola/pevnost/prelez_volne.py <ladeni.json> <pole.bin> <výstup.json> [--cil 10.5] [--cil-okoli 4.5]
    ladeni.json = uzly posunu pánve (prelez_tezsi.py ladeni), pole.bin = vzdálenostní pole dílů R17
    → výstup.json: {q, rt} přelezu 210 mm s doladěnými volnými končetinami a seznam zásahů; přesné mezery ověří FCL
      (zdroj/revize/revize_pevnost.py kontrola = automatická kontrola nad R17)
Opory a trup se nemění; končetina se mění jen tam, kde je celou dobu volná (kontrola/doladeni.py).
"""
import sys, json, argparse, struct, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / 'kontrola')); sys.path.insert(0, str(ROOT / 'kontrola/pevnost'))
import r16
import prepocet as P, prelez_tezsi as PT, tempo_schodu as T, doladeni, rozpis

class Pole:
    """vzdálenostní pole skupin dílů (stejný soubor jako mezery_pole.js)"""
    def __init__(self, cesta):
        from scipy.ndimage import map_coordinates
        self.mc = map_coordinates; b = Path(cesta).read_bytes(); nh = struct.unpack('<I', b[:4])[0]; H = json.loads(b[4:4 + nh]); z = 4 + nh; self.h = H['krok']; self.S = {}
        for g in H['skupiny']:
            n = g['bodu']; body = np.frombuffer(b, np.float32, n * 3, z + g['body_od']).reshape(-1, 3).astype(float)
            nx, ny, nz = g['rozmery']; pole = np.frombuffer(b, np.uint8, nx * ny * nz, z + g['pole_od']).reshape(nz, ny, nx).transpose(2, 1, 0).astype(np.float32) * 0.1
            self.S[(g['clanek'], g['druh'])] = dict(o=np.array(g['pocatek']), body=body, pole=pole, n=np.array([nx, ny, nz]))
    def _w(self, w):
        out = {}
        for k, g in self.S.items():
            R, t = w[k[0]]; pw = g['body'] @ np.asarray(R).T + t; out[k] = (pw, pw.min(0), pw.max(0), R, t)
        return out
    def _dotaz(self, A, WA, pwB, lim):
        R, t = WA[3], WA[4]; lo, hi = WA[1] - lim - 6, WA[2] + lim + 6
        sel = np.all((pwB >= lo) & (pwB <= hi), axis=1)
        if not sel.any(): return lim
        p = (pwB[sel] - t) @ np.asarray(R)   # R^T (p − t) po řádcích
        c = ((p - A['o']) / self.h).T
        v = self.mc(A['pole'], c, order=1, mode='constant', cval=25.5)
        return float(min(lim, v.min()))
    def min_koncetiny(self, G, mypairs, links, w, STEP, ex, cap, env_posun=0.0):
        """náhrada doladeni.min_koncetiny: nejmenší rezerva (mezera dílů, nebo odstup od schodu posunutý o env_posun)"""
        W = self._w(w); best = cap
        for a, b in mypairs:
            if a not in self.S or b not in self.S: continue
            A, B = W[a], W[b]
            gap = max(float(np.max(A[1] - B[2])), float(np.max(B[1] - A[2]))) - 6
            if gap >= best: continue
            best = min(best, self._dotaz(self.S[a], A, B[0], best), self._dotaz(self.S[b], B, A[0], best))
        for k, (pw, lo, hi, R, t) in W.items():
            if k[0] in links and k not in ex:
                if lo[2] - 6 > best and (lo[1] - 6 > best or lo[2] - 6 > STEP + best): continue
                best = min(best, doladeni._env(pw, STEP) + env_posun)
        return best
    def mezery(self, w, exbits, STEP, cap_d=14.0, cap_e=25.0, pairs=None):
        """celá poloha: (mezera dílů, dvojice, odstup, skupina) – obdoba prepocet.mezery"""
        W = self._w(w); best = cap_d; bp = None
        for a, b in pairs:
            A, B = W[a], W[b]
            gap = max(float(np.max(A[1] - B[2])), float(np.max(B[1] - A[2]))) - 6
            if gap >= best: continue
            d = min(self._dotaz(self.S[a], A, B[0], best), self._dotaz(self.S[b], B, A[0], best))
            if d < best: best, bp = d, (a, b)
        ex = set()
        if exbits & 1: ex.add((7, 'body'))
        if exbits & 2: ex.add((17, 'body'))
        if exbits & 4: ex.add((5, 'sleeve'))
        if exbits & 8: ex.add((15, 'sleeve'))
        env = cap_e; ek = None
        for k, (pw, lo, hi, R, t) in W.items():
            if k in ex: continue
            if lo[2] - 6 > env and (lo[1] - 6 > env or lo[2] - 6 > STEP + env): continue
            e = doladeni._env(pw, STEP)
            if e < env: env, ek = e, k
        return best, bp, env, ek

def main():
    a = argparse.ArgumentParser(); a.add_argument('ladeni'); a.add_argument('pole'); a.add_argument('vystup')
    a.add_argument('--cil', type=float, default=10.5); a.add_argument('--cil-okoli', type=float, default=4.5)
    a.add_argument('--maxp', type=float, default=10.0, help='největší změna kloubu volné končetiny v jedné poloze, ° (kontrola má 10°)'); x = a.parse_args()
    t0 = time.time(); log = lambda *s: print(f'[{time.time() - t0:6.0f} s]', *s, flush=True)
    L = json.loads(Path(x.ladeni).read_text()); LN = json.loads((ROOT / 'zdroj/pevnost/ukoly/hmotnosti.json').read_text())['LINKS_nove']
    td, info = PT.priprav_doladene(LN, L['uzly'], {k: L['nastaveni'][k] for k in ('rozestup', 'vyhlazeni', 'pruchody_retargetu', 'dalsi_uzly')}, vysky=(210,))
    F = [dict(f) for f in T.DATA[210]['frames']]; td.cleanup(); M = P.M; n = len(F)
    pole = Pole(x.pole); keys = sorted(pole.S, key=lambda k: (k[0], {'body': 0, 'cover': 1, 'sleeve': 2}[k[1]]))
    adj = lambda a_, b_: (a_ < 22 and P.PAR[a_] == b_) or (b_ < 22 and P.PAR[b_] == a_)
    pairs = [(keys[i], keys[j]) for i in range(len(keys)) for j in range(i + 1, len(keys))
             if keys[i][0] != keys[j][0] and not (adj(keys[i][0], keys[j][0]) and keys[i][1] != 'cover' and keys[j][1] != 'cover')]
    Pp, Ee = rozpis.pe(M, M.get('zaklad') or {}); STEP = P.STEP
    doladeni.min_koncetiny = pole.min_koncetiny   # odhad z polí místo FCL (stejné rozhraní)
    G = {k: {} for k in keys}
    def projdi():
        sd, en = [], []
        for i in range(n):
            w = P.fk(F[i]['q'], F[i]['rt'], Pp, Ee); d, bp, e, ek = pole.mezery(w, M['ex'][i], STEP, pairs=pairs); sd.append((d, i, bp)); en.append((e, i, ek))
        return sd, en
    selfd, envd = projdi(); log('odhad mezer před doladěním', round(min(s[0] for s in selfd), 2), round(min(e[0] for e in envd), 2))
    zasahy = []
    for kolo in range(3):
        if min(s[0] for s in selfd) >= x.cil and min(e[0] for e in envd) >= x.cil_okoli: break
        z = doladeni.dolad(F, M, Pp, Ee, G, pairs, P.fk, selfd, x.cil, STEP, log=log, cil_env=x.cil_okoli, envd=envd)
        if not z: break
        zasahy += z; selfd, envd = projdi(); log('kolo', kolo + 1, 'odhad', round(min(s[0] for s in selfd), 2), round(min(e[0] for e in envd), 2))
    for kolo in range(2):
        if min(s[0] for s in selfd) >= x.cil and min(e[0] for e in envd) >= x.cil_okoli: break
        z = doladeni.dolad_po_polohach(F, M, Pp, Ee, G, pairs, P.fk, selfd, envd, x.cil, STEP, log=log, cil_env=x.cil_okoli, MAXP=x.maxp)
        if not z: break
        zasahy += z; selfd, envd = projdi(); log('po polohách', kolo + 1, 'odhad', round(min(s[0] for s in selfd), 2), round(min(e[0] for e in envd), 2))
    out = dict(popis=__doc__.strip().splitlines()[0], ladeni=str(x.ladeni), cil_dily=x.cil, cil_okoli=x.cil_okoli, maxp=x.maxp,
               odhad_po=dict(dily_mm=round(min(s[0] for s in selfd), 2), okoli_mm=round(min(e[0] for e in envd), 2)),
               zasahy=zasahy, q=[[round(float(v), 6) for v in f['q']] for f in F], rt=[[round(float(v), 9) for v in f['rt']] for f in F])
    Path(x.vystup).write_text(json.dumps(out, ensure_ascii=False)); log('zásahů', len(zasahy), '→', x.vystup)
    for s in sorted(selfd)[:5]: print('  díly', round(s[0], 2), round(s[1] / 6, 1), 's', s[2])
    for e in sorted(envd, key=lambda e: e[0])[:5]: print('  okolí', round(e[0], 2), round(e[1] / 6, 1), 's', e[2])

if __name__ == '__main__': main()
