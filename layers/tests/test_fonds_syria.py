"""Tests purs de l'outil des couches de Syria (aucun fichier du jeu ni tuile) : python3 -B -m pytest layers/tests/test_fonds_syria.py"""
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import classif as C   # noqa: E402
import fonds_syria as F   # noqa: E402
import jeu as J       # noqa: E402
import vecteur as V   # noqa: E402


def cls(hexa):
    h = hexa.lstrip('#')
    return C.classer_pixel(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


class TestClassification(unittest.TestCase):
    def test_vegetation_claire_et_ombree(self):
        for c in ('#939546', '#8e8f41', '#877019', '#665d13', '#655c13', '#4c4908', '#57520c', '#6c702b'):
            self.assertEqual(cls(c), C.VEGETATION, c)

    def test_ocre_du_relief_n_est_pas_vegetation(self):
        for c in ('#ae7e37', '#af7f37', '#b07f37', '#b48139', '#c0a562', '#e3c277'):
            self.assertEqual(cls(c), C.AUTRE, c)

    def test_eau(self):
        for c in ('#23828a', '#228189', '#1f7e86'):
            self.assertEqual(cls(c), C.EAU, c)

    def test_urbain_et_champs(self):
        self.assertEqual(cls('#f0a644'), C.AUTRE)
        for c in ('#ffe694', '#fcde8d'):
            self.assertEqual(cls(c), C.AUTRE, c)

    def test_parasites(self):
        for c in ('#b13910', '#000000', '#ffffff', '#0000f5', '#35295b'):
            self.assertEqual(cls(c), C.PARASITE, c)


class TestParasites(unittest.TestCase):
    def test_trait_de_2_px_a_travers_une_foret(self):
        lab = np.full((40, 40), C.VEGETATION, np.uint8)
        lab[:, 19:21] = C.PARASITE
        out = C.combler_parasites(lab, 3)
        self.assertTrue((out == C.VEGETATION).all())

    def test_trait_entre_deux_classes_prend_la_majorite(self):
        lab = np.full((30, 30), C.AUTRE, np.uint8)
        lab[:, :20] = C.VEGETATION
        lab[10, :] = C.PARASITE
        out = C.combler_parasites(lab, 3)
        self.assertTrue(((out == C.VEGETATION) | (out == C.AUTRE)).all())
        self.assertEqual(out[10, 2], C.VEGETATION)
        self.assertEqual(out[10, 28], C.AUTRE)

    def test_hors_jeu_ne_vote_pas(self):
        lab = np.zeros((20, 20), np.uint8)
        lab[5, 5] = C.PARASITE
        out = C.combler_parasites(lab, 3)
        self.assertEqual(out[0, 0], C.HORS_JEU)
        self.assertEqual(out[5, 5], C.AUTRE)

    def test_ouverture_de_l_eau_retire_un_cours_d_eau_etroit(self):
        lab = np.full((40, 40), C.AUTRE, np.uint8)
        lab[:, 10:12] = C.EAU            # riviere de 2 px
        lab[20:38, 20:38] = C.EAU        # lac
        out = C.combler_parasites(C.ouvrir_eau(lab, 1), 3)
        self.assertFalse((out[:15, 10:12] == C.EAU).any())
        self.assertTrue((out[22:36, 22:36] == C.EAU).all())


class TestVecteur(unittest.TestCase):
    def grille(self):
        return V.Grille(13, 4900, 4910, 3230, 3240)          # ~ 35,5 N

    def test_surface_d_un_pixel(self):
        a = float(self.grille().aire_pixel_m2(0))
        self.assertTrue(220 < a < 260, a)

    def test_trou_de_moins_d_un_ha_comble(self):
        g = self.grille()
        m = np.zeros((100, 100), bool)
        m[10:90, 10:90] = True
        m[40:43, 40:43] = False            # 9 px = ~0,2 ha
        m[60:80, 20:40] = False            # 400 px = ~9,5 ha
        p, = V.polygoniser_bloc(m, 0, 100)
        self.assertEqual(len(p['holes']), 2)
        q = V.combler_et_filtrer(g, p)
        self.assertEqual(len(q['holes']), 1)
        self.assertEqual(len(q['holes'][0]), 4)

    def test_polygone_de_moins_d_un_ha_tombe(self):
        g = self.grille()
        m = np.zeros((100, 100), bool)
        m[10:16, 10:16] = True             # 36 px = 0,87 ha
        m[40:60, 40:60] = True             # 400 px
        ps = V.polygoniser_bloc(m, 0, 100)
        garde = [V.combler_et_filtrer(g, p) for p in ps]
        self.assertEqual(sum(1 for x in garde if x is None), 1)
        self.assertEqual(sum(1 for x in garde if x is not None), 1)

    def test_contour_aux_bords_de_pixels(self):
        m = np.zeros((6, 6), bool)
        m[1:3, 2:5] = True
        p, = V.polygoniser_bloc(m, 10, 20)
        pts = {tuple(int(t) for t in r) for r in p['ext']}
        self.assertEqual(pts, {(12, 21), (15, 21), (15, 23), (12, 23)})

    def test_seuls_les_sommets_colineaires_se_retirent(self):
        ring = np.array([(0, 0), (1, 0), (2, 0), (3, 0), (3, 1), (3, 2), (2, 2), (2, 3), (0, 3), (0, 2), (0, 1)])
        out = V.retirer_colineaires(ring)
        self.assertEqual({tuple(t) for t in out}, {(0, 0), (3, 0), (3, 2), (2, 2), (2, 3), (0, 3)})

    def test_polygone_coupe_entre_deux_blocs_se_recoud(self):
        m = np.zeros((20, 40), bool)
        m[5:15, 5:35] = True
        a = V.polygoniser_bloc(m[:, :20], 0, 0)
        b = V.polygoniser_bloc(m[:, 20:], 20, 0)
        self.assertEqual(len(a) + len(b), 2)
        r = V.recoudre(a + b)
        self.assertEqual(len(r), 1)
        self.assertEqual({tuple(int(t) for t in x) for x in r[0]['ext']}, {(5, 5), (35, 5), (35, 15), (5, 15)})
        self.assertEqual(r[0]['n'], 300)

    def test_lonlat_aller_retour(self):
        g = self.grille()
        lon, lat = g.lonlat(1234.0, 567.0)
        u, v = g.pixel(lon, lat)
        self.assertAlmostEqual(float(u), 1234.0, 5)
        self.assertAlmostEqual(float(v), 567.0, 5)


class TestPistes(unittest.TestCase):
    def test_rectangle_d_une_piste(self):
        # Abu al-Duhur 27 : x 76048.96, z 111344.92, course 1.50366 rad, 2660.83 x 60 m
        x, z, c, L, W = 76048.9609375, 111344.921875, 1.5036579370499, 2660.8304895587, 60
        p0, p1, coins = J.rectangle_xz(x, z, c, L, W)
        # construction independante (runways_from_declared) : d = (cos c, -sin c)
        d = (math.cos(c), -math.sin(c))
        att0 = (x - d[0] * L / 2, z - d[1] * L / 2)
        att1 = (x + d[0] * L / 2, z + d[1] * L / 2)
        self.assertLess(math.dist(p0, att0), 0.01)
        self.assertLess(math.dist(p1, att1), 0.01)
        self.assertAlmostEqual(math.dist(p0, p1), L, 6)
        self.assertAlmostEqual(math.dist(coins[0], coins[3]), W, 6)
        self.assertAlmostEqual(math.dist(coins[0], coins[1]), L, 6)
        cx = sum(k[0] for k in coins) / 4
        cz = sum(k[1] for k in coins) / 4
        self.assertLess(math.dist((cx, cz), (x, z)), 1e-6)

    def test_la_geometrie_k_prend_le_nom_de_la_piste_k(self):
        class Proj:
            def to_latlon(self, x, z):
                return x, z

        g = {'name': '5', 'x': 0.0, 'z': 0.0, 'course': 0.0, 'length': 1000.0, 'width': 40.0}
        paires = [{'name': '05L-23R', 'start': '05L', 'end': '23R'}, {'name': '05R-23L', 'start': '05R', 'end': '23L'}]
        a = {'name': 'A', 'runways': paires, 'runway_geometry': [dict(g), dict(g, z=300.0)]}
        self.assertEqual([p['piste'] for p in J.pistes({'airdromes': [a]}, Proj())], ['05L-23R', '05R-23L'])
        a['runway_geometry'].pop()
        with self.assertRaisesRegex(ValueError, '^A : '):
            J.pistes({'airdromes': [a]}, Proj())

    def test_oaci_un_code_par_aerodrome_un_aerodrome_par_code(self):
        import json, tempfile
        jeu = {'airdromes': [
            {'id': 1, 'name': 'A', 'runway_geometry': [{}]}, {'id': 2, 'name': 'B', 'runway_geometry': [{}]},
            {'id': 3, 'name': 'C', 'runway_geometry': [{}]}, {'id': 4, 'name': 'H', 'runway_geometry': []}]}
        nav = {'airdromes': [{'airdromeId': 1, 'name': 'A', 'icao': 'LTAF'}, {'airdromeId': 2, 'name': 'B', 'icao': 'LTAF'},
                             {'airdromeId': 3, 'name': 'C', 'icao': 'OSDI'}, {'airdromeId': 4, 'name': 'H', 'icao': 'OSAP'}]}
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as fh:
            json.dump(nav, fh)
        res, bilan = J.oaci_navaids(fh.name, jeu)
        self.assertEqual(res, {3: 'OSDI'})
        self.assertEqual(bilan['ambigus'], [('LTAF', ['A', 'B'])])
        self.assertEqual(bilan['sans_piste_ecartes'], 1)


JEU_REL = 'render/data/game/Syria.json'


@unittest.skipUnless(shutil.which('git'), 'git absent')
class TestCommitDuDepot(unittest.TestCase):
    """Le manifeste cite le commit du depot ; un arbre modifie le refuse (depot git jetable, aucun fichier du jeu)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self.tmp.name).resolve()
        (self.racine / 'layers').mkdir()
        (self.racine / 'layers' / 'outil.py').write_text('x = 1\n', encoding='utf-8')
        (self.racine / 'README.md').write_text('a\n', encoding='utf-8')
        (self.racine / JEU_REL).parent.mkdir(parents=True)
        (self.racine / JEU_REL).write_text('{}\n', encoding='utf-8')
        self.git('init', '-q')
        self.git('add', '-A')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@example.org', '-c', 'commit.gpgsign=false', 'commit', '-q', '-m', 'base')
        self.jeu = self.racine / JEU_REL

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.racine), *args], capture_output=True, text=True, check=True).stdout.strip()

    def test_arbre_propre_rend_le_commit(self):
        c = F.commit_du_depot(self.racine, self.jeu)
        self.assertEqual(c, self.git('rev-parse', 'HEAD'))
        self.assertRegex(c, r'^[0-9a-f]{40}$')

    def test_fichier_modifie_sous_layers_refuse(self):
        (self.racine / 'layers' / 'outil.py').write_text('x = 2\n', encoding='utf-8')
        with self.assertRaises(SystemExit) as cm:
            F.commit_du_depot(self.racine, self.jeu)
        self.assertIn('arbre modifie', str(cm.exception))

    def test_fichier_non_suivi_sous_layers_refuse(self):
        (self.racine / 'layers' / 'autre.py').write_text('y = 1\n', encoding='utf-8')
        with self.assertRaises(SystemExit):
            F.commit_du_depot(self.racine, self.jeu)

    def test_releve_du_jeu_modifie_refuse(self):
        self.jeu.write_text('{"x": 1}\n', encoding='utf-8')
        with self.assertRaises(SystemExit):
            F.commit_du_depot(self.racine, self.jeu)

    def test_modification_hors_layers_et_hors_releve_acceptee(self):
        (self.racine / 'README.md').write_text('b\n', encoding='utf-8')
        self.assertEqual(F.commit_du_depot(self.racine, self.jeu), self.git('rev-parse', 'HEAD'))

    def test_releve_hors_du_depot_refuse(self):
        with tempfile.TemporaryDirectory() as autre:
            hors = Path(autre) / 'Syria.json'
            hors.write_text('{}\n', encoding='utf-8')
            with self.assertRaises(SystemExit):
                F.commit_du_depot(self.racine, hors)

    def test_dossier_hors_depot_git_refuse(self):
        with tempfile.TemporaryDirectory() as nu:
            with self.assertRaises(SystemExit):
                F.commit_du_depot(nu, Path(nu) / 'Syria.json')

    def _argv(self, sortie):
        bilan = self.racine.parent / (self.racine.name + '_bilan.json')
        bilan.write_text(json.dumps({'release': 'x'}), encoding='utf-8')
        self.addCleanup(bilan.unlink)
        return ['--sup5', 'a', '--gn4', 'b', '--towns', 'c', '--tuiles', 'd', '--sortie', str(sortie), '--bilan', str(bilan)]

    def test_arbre_modifie_aucun_manifeste(self):
        (self.racine / 'layers' / 'outil.py').write_text('x = 2\n', encoding='utf-8')
        sortie = self.racine.parent / (self.racine.name + '_sortie')
        self.addCleanup(shutil.rmtree, sortie, True)
        with mock.patch.object(F, 'RACINE', self.racine), mock.patch.object(F, 'JEU_DEFAUT', self.jeu):
            with self.assertRaises(SystemExit):
                F.main(self._argv(sortie))
        self.assertFalse((sortie / 'MANIFESTE.json').exists())

    def test_arbre_modifie_pendant_le_traitement_aucun_manifeste(self):
        sortie = self.racine.parent / (self.racine.name + '_sortie')
        self.addCleanup(shutil.rmtree, sortie, True)

        def modifie(*a, **k):
            (self.racine / 'layers' / 'outil.py').write_text('x = 3\n', encoding='utf-8')
            return {'routes': [], 'cours_eau': []}

        with mock.patch.object(F, 'RACINE', self.racine), mock.patch.object(F, 'JEU_DEFAUT', self.jeu), \
                mock.patch.object(F, 'couches_du_sup5', modifie), \
                mock.patch.object(F, 'vegetation_et_eau', lambda *a, **k: (None, {}, {})), \
                mock.patch.object(F, 'pistes_et_aerodromes', lambda *a, **k: ({'dcs_version': 'x'}, 0, 0, {}, 0)):
            with self.assertRaises(SystemExit):
                F.main(self._argv(sortie))
        self.assertFalse((sortie / 'MANIFESTE.json').exists())


class TestClasses(unittest.TestCase):
    def test_toutes_les_classes_sont_inconnue(self):
        import sup5
        self.assertEqual(sup5.CLASSES, {'routes': {}, 'cours_eau': {}})


class TestEau(unittest.TestCase):
    """Le bord de la carte et la mer : polygones synthetiques en metres DCS (le `vers_xz` est l'identite)."""

    X0, X1 = F.CADRE_F10_X
    Z0, Z1 = F.CADRE_F10_Z

    @staticmethod
    def rect(x0, x1, z0, z1):
        return {'ext': np.array([[x0, z0], [x1, z0], [x1, z1], [x0, z1]], float), 'holes': []}

    def trier(self, polys):
        return F.trier_eau(polys, lambda r: np.asarray(r, float))

    def test_mince_dans_la_bande_est_retire(self):
        p = self.rect(self.X0 + 500, self.X0 + 5000, self.Z0 + 100, self.Z1 - 100)
        gardes, types, retires = self.trier([p])
        self.assertEqual((gardes, types, retires), ([], {}, 1))

    def test_qui_sort_de_la_bande_est_garde(self):
        # il touche le bord, mais un sommet est a plus de BANDE_BORD_M du cadre
        p = self.rect(self.X0, self.X0 + F.BANDE_BORD_M + 1000, self.Z0 + 100, self.Z0 + 30000)
        gardes, types, retires = self.trier([p])
        self.assertEqual((len(gardes), retires), (1, 0))
        self.assertEqual(types[id(p)], 'lac')

    def test_le_cote_le_plus_proche_compte(self):
        # sommets a 5 000 m du cote nord, ou du cote est : tous dans la bande
        p = {'ext': np.array([[self.X1 - 5000, 0.0], [self.X1 - 100, 0.0], [self.X1 - 100, 20000.0]], float), 'holes': []}
        self.assertEqual(self.trier([p])[2], 1)

    def test_grande_aire_mer_petite_aire_lac(self):
        mer = self.rect(0, 100_000, 0, 100_000)    # 10 000 km2
        lac = self.rect(0, 99_000, 200_000, 300_000)    # 9 900 km2
        gardes, types, retires = self.trier([mer, lac])
        self.assertEqual(retires, 0)
        self.assertEqual((types[id(mer)], types[id(lac)]), ('mer', 'lac'))

    def test_les_trous_sont_deduits(self):
        p = self.rect(0, 120_000, 0, 100_000)    # 12 000 km2
        p['holes'] = [self.rect(10_000, 40_000, 10_000, 40_000)['ext']]    # 900 km2 : encore 11 100
        self.assertEqual(self.trier([p])[1][id(p)], 'mer')
        p['holes'] = [self.rect(0, 30_000, 0, 100_000)['ext'], self.rect(40_000, 80_000, 0, 100_000)['ext']]    # 7 000 km2 retires
        self.assertEqual(self.trier([p])[1][id(p)], 'lac')

    def test_aire_independante_du_sens_de_l_anneau(self):
        r = self.rect(0, 1000, 0, 2000)['ext']
        self.assertAlmostEqual(F.aire_m2(r, []), 2e6)
        self.assertAlmostEqual(F.aire_m2(r[::-1], []), 2e6)

    def test_les_id_restent_consecutifs_sur_les_gardes(self):
        import gzip
        import ecrire
        bord = self.rect(self.X0 + 100, self.X0 + 4000, self.Z0 + 100, self.Z1 - 100)
        a = self.rect(1000, 2000, 1000, 2000)
        b = self.rect(5000, 6000, 1000, 2000)
        gardes, types, _ = self.trier([a, bord, b])

        class Grille:
            def lonlat(self, x, y):
                return x / 1e5, y / 1e5

        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / 'eau.geojson.gz'
            n, _ = ecrire.ecrire_polygones(chemin, Grille(), gardes, lambda p, i: {'id': i, 'type': types[id(p)]})
            feats = json.loads(gzip.open(chemin).read().decode('utf-8'))['features']
        self.assertEqual(n, 2)
        self.assertEqual([f['properties']['id'] for f in feats], [1, 2])
        self.assertEqual([f['id'] for f in feats], [1, 2])


if __name__ == '__main__':
    unittest.main()
