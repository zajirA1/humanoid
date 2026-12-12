"""Regresní zkoušky výpočtů R18. Spustit s NumPy a Shapely >= 2.1 přes python testy/t_audit_plastu.py."""
import json
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'kontrola'))
import audit_plastu as A


class PevnostR18(unittest.TestCase):
    def test_blokovani(self):
        self.assertAlmostEqual(A.K.STALL_DVOJICE, 9.80665)
        self.assertAlmostEqual(A.K.STALL_3250, 4.903325)
        self.assertAlmostEqual(A.K.STALL_XL330, 0.52)

    def test_prurez(self):
        # Obdélník mimo počátek a asymetrický otvor.
        tvar = sh.box(5, 12, 15, 32)
        r = A.prurez(tvar, 18, 1)
        np.testing.assert_allclose(r['stred'], [10, 22, 18])
        self.assertAlmostEqual(r['A'], 200)
        # 0,1 Nm kolem X; W = 10*20²/6 mm³. Zatížení působí v těžišti.
        stav = dict(id='test', mez=1, sily=[0, 0, .1])
        v = A.vyhodnot([r], r['stred'], np.array([1., 0, 0]), [stav])[0]
        self.assertAlmostEqual(v['peakMpa'], .15)
        u = tvar.difference(sh.box(6, 13, 14, 30))
        m = A.momenty(u)
        self.assertAlmostEqual(m[0], u.area)
        np.testing.assert_allclose(m[1:3]/m[0], sh.get_coordinates(u.centroid)[0])

    def test_momenty_se_nesectou_v_ruzny_cas(self):
        # Ve dvou časech působí čistý ohyb, vždy jen jeden směr.
        r = A.prurez(sh.box(-5, -10, 5, 10), 0, 1)
        d = dict(t=np.array([0., 1.]), mat=np.tile(np.eye(3), (2, 1, 1, 1)), pos=np.zeros((2, 1, 3)),
                 c=np.zeros((2, 3)), int=np.zeros((2, 1, 6)))
        d['int'][0, 0, 0] = .1
        d['int'][1, 0, 1] = .1
        v = A.soubezne([r], 0, 0, {'test': d}, 1)['test']
        self.assertAlmostEqual(v['simultaneousMpa'], .3*A.K.FAKTOR_PROVOZ)
        self.assertAlmostEqual(v['timeS'], 1.)

    def test_reakce_trupu(self):
        # Každá řádka má jiné zatížení i jinou poddajnost. Záměna stran nebo
        # opakování téže reakce pro všechna místa změní součet.
        radky = [('rameno L', 0, [80, 0, 0]), ('rameno P', 0, [-80, 0, 0]),
                 ('krk', 0, [0, 0, 0]), ('kyčel P', 0, [-40, 0, 0]),
                 ('baterie', 2, [0, 0, 0])]
        D = np.zeros((5, 6))
        D[:, 0] = [1, 2, 3, 4, 5]
        w = np.zeros((3, 23, 6))
        w[:, [8, 18, 0, 12], 3] = [1, 2, 3, 4]
        p = np.zeros((3, 3))
        v = A.R.prispevek(D, np.zeros(3), radky, np.tile(np.eye(3), (3, 1, 1)), p, w,
                          np.arange(3.), p, p)
        np.testing.assert_allclose(v[:, 0], -30 - 5*.45*9.81)
        np.testing.assert_allclose(v[:, 1:], 0)

    def test_bremeno_a_stisk(self):
        p = dict(bremeno_g=500, ruce=2)
        b = A.bremena(p)
        self.assertAlmostEqual(b[10][0], .25)
        self.assertAlmostEqual(b[20][1][0], -160)
        # 250 g na každé ruce překročí pracovní mez přítlaku XL330.
        osy = [{'F': 0, 'Mb': 0, 'Mx': 0}]*22
        _, z = A.zateze(11, {'test': ('test', osy, 'R17')}, None, 1, 2, {'test': b})
        self.assertGreater(z[0]['requiredGripNm'], .104)
        self.assertAlmostEqual(z[0]['gripNm'], .104)
        fr = A.R.sila_hmoty(.25, np.zeros((3, 3)), np.arange(3.))
        np.testing.assert_allclose(fr[:, 2], -.25*9.81)

    def test_prsty_3mf(self):
        for j in ('11-l', '21-p'):
            with zipfile.ZipFile(A.TISK / f'ram-{j}-etapa9.3mf') as z:
                m = ET.fromstring(z.read('3D/3dmodel.model'))
                p = json.loads(z.read('Metadata/project_settings.config'))
                self.assertEqual(p['sparse_infill_density'], '40%')
                self.assertEqual(p['wall_loops'], '5')
                v = np.array([[float(n.get(k)) for k in 'xyz'] for n in m.iterfind('.//{*}vertex')])
                f = np.array([[int(n.get(k)) for k in ('v1', 'v2', 'v3')] for n in m.iterfind('.//{*}triangle')])
                np.testing.assert_allclose(np.ptp(v, axis=0), [62.5, 24., 14.5])
                self.assertAlmostEqual(v[:, 2].min(), 0)
                t = v[f]
                objem = np.einsum('ij,ij->', t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6
                self.assertAlmostEqual(objem, 3668.375025, places=4)

    def test_data(self):
        p = json.loads((A.AUDIT/'plasty.json').read_bytes())
        s = json.loads((A.AUDIT/'serva.json').read_bytes())
        profily = {k['id'] for k in p['profiles']}
        self.assertTrue(set(A.profily(s)) <= profily)
        self.assertTrue(set(p['chains']) <= profily)
        pady = {k['id'] for k in p['impactProfiles']}
        self.assertFalse(pady & profily)
        for part in p['parts']:
            self.assertTrue({v['id'] for v in part.get('impacts', [])} <= pady)
            self.assertTrue({v['id'] for v in part['loads']} <= profily)
            if 'print' in part:
                self.assertLess(part['ratio'], 1)
                self.assertGreater(part['verticalRisk']['ratio'], 1)
            if part['status'] != 'neovereno':
                self.assertEqual(part['ratio'], max(v['ratio'] for v in part['loads']))


if __name__ == '__main__':
    unittest.main()
