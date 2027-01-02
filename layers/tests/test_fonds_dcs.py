"""Tests purs de l'outil des couches des theatres (aucun fichier du jeu ni tuile du jeu) :
python3 -B -m pytest layers/tests/test_fonds_dcs.py"""
import argparse
import dataclasses
import gzip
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
import ecrire            # noqa: E402
import export_couches    # noqa: E402
import fonds_dcs as F    # noqa: E402
import jeu as J          # noqa: E402
import raster            # noqa: E402
import theatres as T     # noqa: E402
import vecteur as V      # noqa: E402

RACINE = Path(__file__).resolve().parents[2]


def rvb(hexa):
    h = hexa.lstrip('#')
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def cls(hexa, theatre=T.SYRIA):
    return C.classer_pixel(*rvb(hexa), theatre.couleurs)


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


class TestCouleursCaucasus(unittest.TestCase):
    def verifie(self, classe, *couleurs):
        for c in couleurs:
            self.assertEqual(cls(c, T.CAUCASUS), classe, c)

    def test_bois(self):
        self.verifie(C.VEGETATION, '#5b8a5e', '#5b895d')

    def test_sol(self):
        self.verifie(C.AUTRE, '#659b6a', '#689c6b', '#eee2a6')

    def test_eau(self):
        self.verifie(C.EAU, '#7ebac6')

    def test_bati(self):
        self.verifie(C.BATI, '#c68202')

    def test_hors_classe_le_noir_et_le_trait_de_route(self):
        self.verifie(C.PARASITE, '#000000', '#964f1e')

    def test_blanc_des_sommets(self):
        self.verifie(C.AUTRE, '#ffffff', '#e0e0e0')

    def test_la_derniere_regle_qui_convient_l_emporte(self):
        regles = ((C.AUTRE, ('v', '>=', 0.5)), (C.EAU, ('v', '>=', 0.5)))
        self.assertEqual(C.classer_pixel(200, 200, 200, regles), C.EAU)


class TestCouleursGermany(unittest.TestCase):
    def verifie(self, classe, *couleurs):
        for c in couleurs:
            self.assertEqual(cls(c, T.GERMANY), classe, c)

    def test_bois(self):
        self.verifie(C.VEGETATION, '#2b5107', '#2d5108')

    def test_sol_et_gris_des_aerodromes(self):
        self.verifie(C.AUTRE, '#5ea365', '#60a467', '#999583')

    def test_eau(self):
        self.verifie(C.EAU, '#23828a')

    def test_bati(self):
        self.verifie(C.BATI, '#ffb95d')

    def test_hors_classe_le_blanc_des_noms_le_noir_et_la_croix_des_hopitaux(self):
        self.verifie(C.PARASITE, '#ffffff', '#000000', '#ef0000')


class GrilleSynthetique:
    def lonlat(self, x, y):
        return x / 3e4, y / 3e4


CARRE = {'ext': np.array([[0, 0], [1, 0], [1, 1], [0, 1]]), 'holes': []}


class TestDecimales(unittest.TestCase):
    """Les decimales des couches tirees des tuiles : 7 par defaut, 6 en Allemagne."""

    def ecrire(self, **options):
        with tempfile.TemporaryDirectory() as d:
            chemin = Path(d) / 'x.geojson.gz'
            ecrire.ecrire_polygones(chemin, GrilleSynthetique(), [CARRE], lambda p, i: {'id': i}, **options)
            return gzip.decompress(chemin.read_bytes()).decode('utf-8')

    def attendu(self, zero, un):
        anneau = f'[[{zero},{zero}],[{un},{zero}],[{un},{un}],[{zero},{un}],[{zero},{zero}]]'
        return ('{"type":"FeatureCollection","features":[{"type":"Feature","id":1,"properties":{"id":1},'
                f'"geometry":{{"type":"Polygon","coordinates":[{anneau}]}}}}]}}\n')

    def test_sept_par_defaut(self):
        self.assertEqual(self.ecrire(), self.attendu('0.0000000', '0.0000333'))

    def test_six(self):
        self.assertEqual(self.ecrire(decimales=6), self.attendu('0.000000', '0.000033'))

    def test_descripteurs(self):
        self.assertEqual([t.decimales_tuiles for t in (T.SYRIA, T.CAUCASUS, T.GERMANY)], [7, 7, 6])


class TestCompteDesElements(unittest.TestCase):
    """Le compte au fil du fichier egale le compte par lecture entiere."""

    def verifie(self, chemin, n):
        self.assertEqual(F.compter_elements(chemin), len(F.lire_geojson_gz(chemin)['features']))
        self.assertEqual(F.compter_elements(chemin), n)

    def test_vide_un_et_trois_elements(self):
        for n in (0, 1, 3):
            lignes = [{'props': {'id': i}, 'type': 'LineString', 'coords': [(42.0, 43.0), (42.5, 43.5)]}
                      for i in range(1, n + 1)]
            with tempfile.TemporaryDirectory() as d:
                chemin = Path(d) / 'x.geojson.gz'
                export_couches.ecrire_gz(chemin, export_couches.serialiser(lignes, lambda p: p))
                self.verifie(chemin, n)
                ecrire.ecrire_polygones(chemin, GrilleSynthetique(), [CARRE] * n, lambda p, i: {'id': i})
                self.verifie(chemin, n)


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
        out = C.combler_parasites(C.ouvrir(lab, C.EAU, 1), 3)
        self.assertFalse((out[:15, 10:12] == C.EAU).any())
        self.assertTrue((out[22:36, 22:36] == C.EAU).all())


class TestOuvertureVegetation(unittest.TestCase):
    """Un trait vert de 2 px et un aplat de 20 px dans un sol."""

    def classer(self, theatre):
        lab = np.full((60, 60), C.AUTRE, np.uint8)
        lab[:, 10:12] = C.VEGETATION
        lab[20:40, 30:50] = C.VEGETATION
        return raster.classer_region(lab, theatre.reste_au_plus_proche, theatre.ouvrir_vegetation)

    def test_au_caucase_le_trait_disparait_et_l_aplat_reste(self):
        out = self.classer(T.CAUCASUS)
        self.assertTrue((out[:, 10:12] == C.AUTRE).all())
        self.assertTrue((out[20:40, 30:50] == C.VEGETATION).all())
        self.assertEqual(int((out == C.VEGETATION).sum()), 20 * 20)

    def test_en_syria_le_trait_reste(self):
        out = self.classer(T.SYRIA)
        self.assertTrue((out[:, 10:12] == C.VEGETATION).all())
        self.assertTrue((out[20:40, 30:50] == C.VEGETATION).all())


class TestCroixHorsClasse(unittest.TestCase):
    """Une croix hors classe de 40 px (bras de 10 px : son centre n'a aucun pixel classe a 3 px) dans un aplat."""

    def croix(self, aplat):
        lab = np.full((80, 80), aplat, np.uint8)
        lab[20:60, 35:45] = C.PARASITE
        lab[35:45, 20:60] = C.PARASITE
        return lab

    def test_au_caucase_la_classe_la_plus_proche(self):
        for aplat in (C.VEGETATION, C.EAU, C.BATI):
            out = raster.classer_region(self.croix(aplat), T.CAUCASUS.reste_au_plus_proche)
            self.assertTrue((out == aplat).all(), aplat)

    def test_en_syria_autre(self):
        out = raster.classer_region(self.croix(C.VEGETATION), T.SYRIA.reste_au_plus_proche)
        self.assertEqual(out[40, 40], C.AUTRE)
        self.assertEqual(out[20, 35], C.VEGETATION)
        self.assertFalse((out == C.PARASITE).any())

    def test_le_plus_proche_ignore_le_hors_jeu(self):
        lab = np.full((60, 60), C.HORS_JEU, np.uint8)
        lab[:, 20:40] = C.PARASITE
        lab[:, 40:] = C.VEGETATION
        out = C.combler_parasites(lab, 3, au_plus_proche=True)
        self.assertTrue((out[:, 20:] == C.VEGETATION).all())
        self.assertTrue((out[:, :20] == C.HORS_JEU).all())

    def test_sans_aucun_pixel_classe_autre(self):
        lab = np.full((20, 20), C.PARASITE, np.uint8)
        self.assertTrue((C.combler_parasites(lab, 3, au_plus_proche=True) == C.AUTRE).all())


XT, YT = 5051, 3010          # une tuile z13 vers 43 N, 42 E


def poser_tuile(racine, dossier, image):
    chemin = Path(racine) / dossier / '13' / str(XT)
    chemin.mkdir(parents=True, exist_ok=True)
    image.save(chemin / f'{YT}.png')


def tuile_rgba(*bandes):
    """Bandes verticales (colonne de debut, colonne de fin, '#rrggbb', alpha) sur une tuile 256 x 256."""
    from PIL import Image
    a = np.zeros((256, 256, 4), np.uint8)
    for c0, c1, hexa, alpha in bandes:
        a[:, c0:c1] = (*rvb(hexa), alpha)
    return Image.fromarray(a, 'RGBA')


class TestPixelTransparent(unittest.TestCase):
    def lire(self, image, theatre):
        with tempfile.TemporaryDirectory() as d:
            poser_tuile(d, theatre.tuiles, image)
            lab, _ = V.lire_tuile(d, theatre.tuiles, 13, XT, YT, lambda r: C.classer_rgb(r, theatre.couleurs),
                                  theatre.transparent_hors_jeu)
        return lab

    def test_hors_du_jeu_au_caucase_sous_le_seuil(self):
        lab = self.lire(tuile_rgba((0, 100, '#5b8a5e', 255), (100, 150, '#5b8a5e', 128), (150, 200, '#5b8a5e', 127),
                                   (200, 256, '#5b8a5e', 0)), T.CAUCASUS)
        self.assertTrue((lab[:, :150] == C.VEGETATION).all())
        self.assertTrue((lab[:, 150:] == C.HORS_JEU).all())

    def test_tuile_en_palette(self):
        from PIL import Image
        im = Image.new('P', (256, 256), 0)
        im.putpalette([*rvb('#5b8a5e')] * 3)
        im.paste(1, (50, 0, 100, 256))
        im.paste(2, (100, 0, 256, 256))
        im.info['transparency'] = bytes((255, 128, 127))
        lab = self.lire(im, T.CAUCASUS)
        self.assertTrue((lab[:, :100] == C.VEGETATION).all())
        self.assertTrue((lab[:, 100:] == C.HORS_JEU).all())

    def test_en_syria_la_couleur_du_pixel_compte_comme_avant(self):
        lab = self.lire(tuile_rgba((0, 100, '#877019', 255), (100, 256, '#877019', 0)), T.SYRIA)
        self.assertTrue((lab == C.VEGETATION).all())

    def test_ni_rempli_ni_sous_un_polygone(self):
        with tempfile.TemporaryDirectory() as d:
            poser_tuile(d, 'alt-caucasus', tuile_rgba((0, 100, '#5b8a5e', 255), (100, 104, '#000000', 255),
                                                      (104, 256, '#5b8a5e', 0)))
            _, finis, pixels = raster.traiter(d, T.CAUCASUS, 13, 8, log=lambda *a: None, verbose_every=0)
        self.assertEqual(pixels['hors_jeu'], 152 * 256)
        self.assertEqual(pixels['hors_classe'], 4 * 256)
        p, = finis['vegetation']
        self.assertEqual((int(p['ext'][:, 0].min()), int(p['ext'][:, 0].max())), (0, 104))


class TestBati(unittest.TestCase):
    """Le bati des tuiles s'ecrit dans agglomerations.geojson.gz, a la teinte mediane ; en Syria l'outil ne l'ecrit pas."""

    def test_agglomerations_depuis_les_tuiles(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            poser_tuile(d, 'alt-caucasus', tuile_rgba((0, 100, '#c68202', 255), (100, 200, '#7ebac6', 255),
                                                      (200, 256, '#5b8a5e', 255)))
            theatre = dataclasses.replace(T.CAUCASUS, mers=())    # la tuile est loin du point de mer du Caucase
            _, pixels, comptes = F.vegetation_et_eau(theatre, d, 8, d, lambda *a: None, str(RACINE))
            feats = F.lire_geojson_gz(d / 'agglomerations.geojson.gz')['features']
        self.assertEqual(comptes, {'forets': 1, 'eau': 1, 'agglomerations': 1})
        self.assertEqual([f['properties'] for f in feats], [{'id': 1, 'couleur': '#c68202'}])
        self.assertEqual(pixels['bati'], 100 * 256)


class TestTriRoutesRail(unittest.TestCase):
    def ecrire(self, chemin, feats, cles):
        lignes = [{'props': {'id': i, **dict(zip(cles, f))}, 'type': 'LineString',
                   'coords': [(42.0 + i / 10, 43.1234567), (42.5, 43.0)]} for i, f in enumerate(feats, 1)]
        export_couches.ecrire_gz(chemin, export_couches.serialiser(lignes, lambda p: p))

    def fichiers(self, d):
        self.ecrire(d / 'routes.geojson.gz', [('5', 'inconnue', 10), ('8', 'inconnue', 11), ('5', 'inconnue', 12),
                                              ('8', 'inconnue', 14)], ('couleur', 'classe', 'bloc'))
        self.ecrire(d / 'rail.geojson.gz', [('11', 13)], ('couleur', 'bloc'))

    def test_les_couleurs_de_rail_passent_au_rail(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.fichiers(d)
            avant = F.lire_geojson_gz(d / 'routes.geojson.gz')['features']
            F.trier_rail(d, ('8',))
            routes = F.lire_geojson_gz(d / 'routes.geojson.gz')['features']
            rail = F.lire_geojson_gz(d / 'rail.geojson.gz')['features']
            texte = gzip.decompress((d / 'rail.geojson.gz').read_bytes()).decode('utf-8')
        self.assertEqual([f['properties'] for f in routes],
                         [{'id': 1, 'couleur': '5', 'classe': 'inconnue', 'bloc': 10},
                          {'id': 2, 'couleur': '5', 'classe': 'inconnue', 'bloc': 12}])
        self.assertEqual([f['properties'] for f in rail],
                         [{'id': 1, 'couleur': '8', 'bloc': 11}, {'id': 2, 'couleur': '11', 'bloc': 13},
                          {'id': 3, 'couleur': '8', 'bloc': 14}])
        self.assertEqual([f['id'] for f in routes], [1, 2])
        self.assertEqual([f['id'] for f in rail], [1, 2, 3])
        self.assertEqual(routes[1]['geometry'], avant[2]['geometry'])
        self.assertIn('43.1234567', texte)

    def test_sans_couleur_de_rail_rien_n_est_reecrit(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.fichiers(d)
            avant = [(d / f).read_bytes() for f in ('routes.geojson.gz', 'rail.geojson.gz')]
            F.trier_rail(d, T.SYRIA.couleurs_rail)
            self.assertEqual([(d / f).read_bytes() for f in ('routes.geojson.gz', 'rail.geojson.gz')], avant)


class TestFrontieres(unittest.TestCase):
    ecrire = TestTriRoutesRail.ecrire

    def fichiers(self, d):
        self.ecrire(d / 'routes.geojson.gz', [('5', 'inconnue', 10), ('12', 'inconnue', 11), ('5', 'inconnue', 14)],
                    ('couleur', 'classe', 'bloc'))
        self.ecrire(d / 'autres_Undef.geojson.gz', [('13', 9), ('4', 12), ('13', 20)], ('couleur', 'bloc'))

    def test_un_bloc_sans_couche(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.fichiers(d)
            routes = (d / 'routes.geojson.gz').read_bytes()
            F.ecrire_frontieres(d, d, T.CAUCASUS.frontieres)
            feats = F.lire_geojson_gz(d / 'frontieres.geojson.gz')['features']
            self.assertEqual((d / 'routes.geojson.gz').read_bytes(), routes)
        self.assertEqual([f['properties'] for f in feats],
                         [{'id': 1, 'couleur': '13', 'bloc': 9}, {'id': 2, 'couleur': '13', 'bloc': 20}])

    def test_un_couple_road_sort_des_routes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.fichiers(d)
            F.ecrire_frontieres(d, d, (('Road', '12'), ('Undef', '13')))
            routes = F.lire_geojson_gz(d / 'routes.geojson.gz')['features']
            feats = F.lire_geojson_gz(d / 'frontieres.geojson.gz')['features']
        self.assertEqual([f['properties'] for f in routes],
                         [{'id': 1, 'couleur': '5', 'classe': 'inconnue', 'bloc': 10},
                          {'id': 2, 'couleur': '5', 'classe': 'inconnue', 'bloc': 14}])
        self.assertEqual([(f['properties']['id'], f['properties']['bloc']) for f in feats], [(1, 9), (2, 11), (3, 20)])

    def test_sans_couple_aucun_fichier(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            F.ecrire_frontieres(d, d, T.SYRIA.frontieres)
            self.assertEqual(list(d.iterdir()), [])

    def test_au_manifeste_apres_les_agglomerations_et_seulement_la(self):
        noms = ['routes', 'rail', 'cours_eau', 'agglomerations', 'frontieres', 'eau', 'forets', 'pistes']
        jeu = str(RACINE / 'render' / 'data' / 'game' / 'Caucasus.json')
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for nom in noms:
                export_couches.ecrire_gz(d / f'{nom}.geojson.gz', export_couches.serialiser([], lambda p: p))
            for nom in ('noms.csv', 'aerodromes.csv'):
                (d / nom).write_text('a\n', encoding='utf-8')
            vide = d / 'noms.csv'
            a = argparse.Namespace(jeu=jeu, sup5=vide, gn4=vide, towns=vide, bilan=vide)
            for theatre, attendus in ((T.CAUCASUS, noms), (T.SYRIA, [n for n in noms if n != 'frontieres'])):
                m = F.manifeste(a, theatre, d, 'x', {'dcs_version': 'x'}, {'routes': [], 'cours_eau': []}, {},
                                {'release': 'x'}, str(RACINE), '0' * 40)
                self.assertEqual([f['nom'] for f in m['fichiers']],
                                 [f'{n}.geojson.gz' for n in attendus] + ['noms.csv', 'aerodromes.csv'])


class TestTheatres(unittest.TestCase):
    def test_theatre_inconnu_refuse_en_une_phrase(self):
        with self.assertRaises(SystemExit) as cm:
            F.main(['--theatre', 'Nevada', '--sup5', 'a', '--gn4', 'b', '--towns', 'c', '--tuiles', 'd', '--sortie', 'e'])
        message = str(cm.exception)
        self.assertNotIn('\n', message)
        for nom in ('Nevada', 'Syria', 'Caucasus'):
            self.assertIn(nom, message)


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
        return ['--theatre', 'Syria', '--sup5', 'a', '--gn4', 'b', '--towns', 'c', '--tuiles', 'd', '--sortie', str(sortie), '--bilan', str(bilan)]

    def test_arbre_modifie_aucun_manifeste(self):
        (self.racine / 'layers' / 'outil.py').write_text('x = 2\n', encoding='utf-8')
        sortie = self.racine.parent / (self.racine.name + '_sortie')
        self.addCleanup(shutil.rmtree, sortie, True)
        with mock.patch.object(F, 'RACINE', self.racine):
            with self.assertRaises(SystemExit):
                F.main(self._argv(sortie))
        self.assertFalse((sortie / 'MANIFESTE.json').exists())

    def test_arbre_modifie_pendant_le_traitement_aucun_manifeste(self):
        sortie = self.racine.parent / (self.racine.name + '_sortie')
        self.addCleanup(shutil.rmtree, sortie, True)

        def modifie(*a, **k):
            (self.racine / 'layers' / 'outil.py').write_text('x = 3\n', encoding='utf-8')
            return {'routes': [], 'cours_eau': []}

        with mock.patch.object(F, 'RACINE', self.racine), \
                mock.patch.object(F, 'couches_du_sup5', modifie), \
                mock.patch.object(F, 'vegetation_et_eau', lambda *a, **k: (None, {}, {})), \
                mock.patch.object(F, 'pistes_et_aerodromes', lambda *a, **k: ({'dcs_version': 'x'}, 0, 0, {})):
            with self.assertRaises(SystemExit):
                F.main(self._argv(sortie))
        self.assertFalse((sortie / 'MANIFESTE.json').exists())


class TestClasses(unittest.TestCase):
    def test_toutes_les_classes_sont_inconnue(self):
        import sup5
        self.assertEqual(sup5.CLASSES, {'routes': {}, 'cours_eau': {}})


class TestEau(unittest.TestCase):
    """Le bord de la carte et la mer : polygones synthetiques en metres DCS (le `vers_xz` est l'identite)."""

    (X0, X1), (Z0, Z1) = T.SYRIA.cadre_f10

    @staticmethod
    def rect(x0, x1, z0, z1):
        return {'ext': np.array([[x0, z0], [x1, z0], [x1, z1], [x0, z1]], float), 'holes': []}

    def trier(self, polys):
        return F.trier_eau(polys, lambda r: np.asarray(r, float), T.SYRIA.cadre_f10)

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

    def test_sans_cadre_rien_n_est_retire(self):
        p = self.rect(self.X0 + 500, self.X0 + 5000, self.Z0 + 100, self.Z1 - 100)
        gardes, _, retires = F.trier_eau([p], lambda r: np.asarray(r, float), T.CAUCASUS.cadre_f10)
        self.assertEqual((len(gardes), retires), (1, 0))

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

    def trier_mers(self, polys, mers):
        return F.trier_eau(polys, lambda r: np.asarray(r, float), None, mers)

    def test_la_piece_designee_est_mer_quelle_que_soit_son_aire(self):
        a = self.rect(0, 1000, 0, 2000)
        b = self.rect(5000, 6000, 0, 2000)
        _, types, _ = self.trier_mers([a, b], [(500.0, 1000.0)])
        self.assertEqual((types[id(a)], types[id(b)]), ('mer', 'lac'))

    def test_sans_point_rien_ne_change(self):
        a = self.rect(0, 1000, 0, 2000)
        self.assertEqual(self.trier_mers([a], [])[1], {id(a): 'lac'})

    def test_point_hors_de_l_eau_refuse(self):
        with self.assertRaisesRegex(SystemExit, 'aucune piece'):
            self.trier_mers([self.rect(0, 1000, 0, 2000)], [(3000.0, 1000.0)])

    def test_point_dans_un_trou_refuse(self):
        p = self.rect(0, 1000, 0, 2000)
        p['holes'] = [self.rect(200, 800, 500, 1500)['ext']]
        with self.assertRaisesRegex(SystemExit, 'dans un trou'):
            self.trier_mers([p], [(500.0, 1000.0)])

    def test_point_de_karkinit_au_descripteur_du_seul_caucase(self):
        self.assertEqual([t.mers for t in (T.SYRIA, T.CAUCASUS, T.GERMANY)], [(), ((33.0, 45.8),), ()])

    def test_la_production_place_le_point_du_theatre_sur_la_carte(self):
        # une tuile d'eau vers 43 N, 42 E : petite piece, `lac` sans point, `mer` avec un point dedans, refusee a cote
        lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (YT + 0.5) / 2 ** 13))))
        lon = (XT + 0.5) / 2 ** 13 * 360 - 180
        for mers, attendu in (((), 'lac'), (((lon, lat),), 'mer'), (((lon + 1.0, lat),), None)):
            theatre = dataclasses.replace(T.CAUCASUS, mers=mers)
            with tempfile.TemporaryDirectory() as d:
                d = Path(d)
                poser_tuile(d, 'alt-caucasus', tuile_rgba((0, 256, '#7ebac6', 255)))

                def produire():
                    F.vegetation_et_eau(theatre, d, 8, d, lambda *a: None, str(RACINE))

                if attendu is None:
                    with self.assertRaises(SystemExit):
                        produire()
                    continue
                produire()
                feats = F.lire_geojson_gz(d / 'eau.geojson.gz')['features']
            self.assertEqual([f['properties']['type'] for f in feats], [attendu])


if __name__ == '__main__':
    unittest.main()
