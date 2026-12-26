"""Reperes H1, H2... aux jonctions voie-piste (render/reperes.py) : la regle sur un inventaire factice, puis sur les echantillons
(DCS_CHARTS_SAMPLES) ; les etiquettes d'acces de la 10-9 et leur absence de la 10-8 et des bases qui ont des noms."""
import json
import math
import re
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import LineString, Polygon
from shapely.geometry import box as sbox

from render import analysis, compose, dcsdata, reperes
from render.svgdoc import Doc
import sorties

LAYER_TEXT = re.compile(r'<text\b[^>]*>([^<]*)</text>')


# ---------- un inventaire factice : des pistes du jeu (sorties.RW) et des sorties a la main ----------
def piste(nom, cap_deg, x=0.0, z=0.0, longueur=3000.0, largeur=45.0):
    """Une piste du jeu a `cap_deg` (0 = nord, 90 = est), centree en (x, z)."""
    rw = sorties.RW({'name': nom, 'x': x, 'z': z, 'course': -math.radians(cap_deg), 'length': longueur, 'width': largeur}, 0)
    rw.name = nom
    return rw


def sortie(sid, rw, s, t, statut='certaine', axe=True, cote=None):
    """Une sortie de la piste `rw` a l'abscisse `s` (le long du cap) et a `t` de l'axe (t > 0 : a droite du cap). Avec `axe`, un axe de
    100 m qui part du point de contact et s'eloigne de la piste."""
    x, z = rw.to_xz(s, t)
    pts = []
    if axe:
        sgn = -1.0 if t < 0 else 1.0
        pts = [list(rw.to_xz(s, t + sgn * k * 10.0)) for k in range(11)]
    return {'id': sid, 'piste': rw.name, 'cote': cote or ('D' if t > 0 else 'G'), 'x': x, 'z': z, 'axe': pts, 'statut': statut}


def inventaire(rws, sorties_):
    return SimpleNamespace(doc={'sorties': sorties_}, rws=list(rws))


def noms(res):
    return [(r.nom, r.piste, r.sorties) for r in res]


def test_constants_have_the_framed_values():
    assert reperes.REPERE_FUSION_M == 90.0 and reperes.ENTREE_LONGUEUR_M == compose.ENTREE_LONGUEUR_M == 120.0
    assert (reperes.CONGE_M, reperes.LARGEUR_CENTILE, reperes.BANDE_M, reperes.TUBE_TOL_M) == (50.0, 10, 20.0, 2.0)
    assert (reperes.CUL_DE_SAC_M, reperes.ATTENTE_M) == (100.0, 30.0)
    assert (compose.ACCES_SECOURS_RAYON_MM, compose.ACCES_SECOURS_TRAIT_MAX_MM) == (30.0, 20.0)
    assert (compose.ACCES_RECOURS_RAYON_MM, compose.ACCES_RECOURS_TRAIT_MAX_MM) == (45.0, 30.0)


# ---------- P5 : la fusion ----------
def test_two_exits_90_m_apart_are_one_mark_and_90_1_m_apart_are_two():
    rw = piste('09/27', 90.0)                                   # cap est : x = 0 sur l'axe, s = z exactement
    a = inventaire([rw], [sortie('S1', rw, -500.0, -30.0), sortie('S2', rw, -410.0, 30.0)])
    assert noms(reperes.reperes_de_inventaire(a)) == [('H1', '09/27', ['S1', 'S2'])]
    b = inventaire([rw], [sortie('S1', rw, -500.0, -30.0), sortie('S2', rw, -409.9, 30.0)])
    assert noms(reperes.reperes_de_inventaire(b)) == [('H1', '09/27', ['S1']), ('H2', '09/27', ['S2'])]


def test_the_gap_is_measured_from_the_last_exit_of_the_group():
    rw = piste('09/27', 90.0)
    ex = [sortie('S1', rw, 0.0, 30.0), sortie('S2', rw, 80.0, -30.0), sortie('S3', rw, 160.0, 30.0), sortie('S4', rw, 260.0, 30.0)]
    assert noms(reperes.reperes_de_inventaire(inventaire([rw], ex))) == [('H1', '09/27', ['S1', 'S2', 'S3']), ('H2', '09/27', ['S4'])]


def test_the_mark_is_the_mean_of_its_exits_and_its_sides_are_sorted():
    rw = piste('09/27', 90.0)
    r = reperes.reperes_de_inventaire(inventaire([rw], [sortie('S1', rw, 100.0, 30.0, cote='SE'), sortie('S2', rw, 150.0, -30.0, cote='NE')]))[0]
    x1, z1 = rw.to_xz(100.0, 30.0)
    x2, z2 = rw.to_xz(150.0, -30.0)
    assert (r.x, r.z) == ((x1 + x2) / 2, (z1 + z2) / 2) and r.cotes == ['NE', 'SE']


def test_only_the_certain_and_rn5_only_exits_make_marks():
    rw = piste('09/27', 90.0)
    ex = [sortie('S1', rw, 0.0, 30.0, statut='candidate'), sortie('S2', rw, 500.0, 30.0, statut='rn5_seule', axe=False),
          sortie('S3', rw, 1000.0, 30.0, statut='autre'), sortie('S4', rw, 1500.0, 30.0)]
    assert noms(reperes.reperes_de_inventaire(inventaire([rw], ex))) == [('H1', '09/27', ['S2']), ('H2', '09/27', ['S4'])]


def test_an_inventory_without_a_useful_exit_gives_no_mark():
    rw = piste('09/27', 90.0)
    assert reperes.reperes_de_inventaire(inventaire([rw], [])) == []
    assert reperes.reperes_de_inventaire(inventaire([rw], [sortie('S1', rw, 0.0, 30.0, statut='candidate')])) == []


# ---------- P5 : le sens de la numerotation ----------
def test_numbering_starts_at_the_threshold_with_the_lowest_heading_on_a_runway_either_way_round():
    for cap in (90.0, 270.0):                                    # '09/27' dans le sens du cap 090, puis du cap 270
        rw = piste('09/27', cap)
        ex = [sortie(f'S{i}', rw, s, 30.0) for i, s in enumerate((-1000.0, -200.0, 600.0), 1)]      # s dans l'ordre du cap
        res = reperes.reperes_de_inventaire(inventaire([rw], ex))
        zs = [r.z for r in res]                                  # l'est croit avec la numerotation depuis le seuil 09 (a l'ouest)
        assert [r.nom for r in res] == ['H1', 'H2', 'H3'] and zs == sorted(zs), cap


def test_numbering_follows_the_low_end_when_the_name_lists_the_high_end_first():
    rw = piste('25R/07L', 250.0)                                 # le cap de la piste est celui de 25R ; le seuil au plus petit cap est 07L, a l'est
    ex = [sortie('S1', rw, -800.0, 30.0), sortie('S2', rw, 0.0, 30.0), sortie('S3', rw, 700.0, 30.0)]
    res = reperes.reperes_de_inventaire(inventaire([rw], ex))
    assert [r.sorties for r in res] == [['S3'], ['S2'], ['S1']]


def test_the_lowest_end_of_a_name_is_the_lowest_number():
    assert reperes.extremite_min('25R/07L') == '07L' and reperes.extremite_min('01L/19R') == '01L' and reperes.extremite_min('09/27') == '09'
    assert reperes.extremite_min('33/15') == '15'


# ---------- P5 : la numerotation continue sur deux pistes ----------
def test_numbering_is_continuous_over_two_runways_in_the_order_of_their_lowest_end():
    a = piste('11/29', 110.0, x=0.0, z=0.0)
    b = piste('09/27', 90.0, x=2000.0, z=0.0)                    # '09' < '11' : b d'abord, bien qu'il soit le deuxieme de la liste
    ex = [sortie('A1', a, -400.0, 30.0), sortie('A2', a, 300.0, 30.0), sortie('B1', b, -100.0, 30.0), sortie('B2', b, 500.0, 30.0)]
    res = reperes.reperes_de_inventaire(inventaire([a, b], ex))
    assert noms(res) == [('H1', '09/27', ['B1']), ('H2', '09/27', ['B2']), ('H3', '11/29', ['A1']), ('H4', '11/29', ['A2'])]


def test_runway_names_are_compared_as_text():
    a = piste('01L/19R', 10.0, x=0.0)
    b = piste('01R/19L', 10.0, x=500.0)
    ex = [sortie('B1', b, 0.0, 30.0), sortie('A1', a, 0.0, 30.0)]
    assert [r.piste for r in reperes.reperes_de_inventaire(inventaire([b, a], ex))] == ['01L/19R', '01R/19L']


# ---------- P5 : la ligne d'un groupe (`ligne_du_groupe`) et celle d'un acces (400 m) ----------
def test_the_perpendicular_line_of_a_group_without_axis_goes_away_from_the_runway_on_its_side():
    rw = piste('09/27', 90.0)                                    # cap est : la droite du cap est le sud (x decroit), la gauche le nord
    for t, sens in ((40.0, -1.0), (-40.0, 1.0)):
        ligne, source = reperes.ligne_du_groupe(rw, [sortie('S1', rw, 100.0, t, statut='rn5_seule', axe=False)])
        assert source == 'perpendiculaire' and ligne.shape == (2, 2)
        x0, z0 = rw.to_xz(100.0, t)
        assert tuple(ligne[0]) == (x0, z0)
        assert ligne[1][0] - x0 == pytest.approx(sens * 120.0, abs=1e-6) and ligne[1][1] - z0 == pytest.approx(0.0, abs=1e-6)


def test_the_perpendicular_line_starts_at_the_first_exit_of_the_group():
    rw = piste('09/27', 90.0)
    ex = [sortie('S1', rw, 100.0, 40.0, statut='rn5_seule', axe=False), sortie('S2', rw, 150.0, -40.0, statut='rn5_seule', axe=False)]
    assert tuple(reperes.ligne_du_groupe(rw, ex)[0][0]) == rw.to_xz(100.0, 40.0)


def test_the_axis_line_is_the_longest_axis_of_the_group_oriented_from_the_runway_and_cut_at_the_length():
    rw = piste('09/27', 90.0)
    court = sortie('S1', rw, 100.0, 30.0)                        # axe de 100 m
    long_ = sortie('S2', rw, 150.0, -30.0)
    long_['axe'] = [list(rw.to_xz(150.0, -30.0 - 10.0 * k)) for k in range(21)][::-1]     # 200 m, donne du bout lointain vers la piste
    ligne, source = reperes.ligne_du_groupe(rw, [court, long_])
    assert source == 'axe'
    assert tuple(ligne[0]) == pytest.approx(rw.to_xz(150.0, -230.0 + 200.0)) and abs(rw.to_st(*ligne[0])[1]) < abs(rw.to_st(*ligne[-1])[1])
    assert sum(math.dist(a, b) for a, b in zip(ligne[:-1], ligne[1:])) == pytest.approx(120.0)
    assert len(reperes.ligne_du_groupe(rw, [court, long_], 400.0)[0]) == 21          # 400 m : l'axe entier


def test_a_short_axis_is_kept_whole_and_a_tie_keeps_the_first_exit():
    rw = piste('09/27', 90.0)
    a, b = sortie('S1', rw, 100.0, 30.0), sortie('S2', rw, 150.0, 30.0)
    a['axe'] = [[-30.0, 100.0], [-130.0, 100.0]]                 # deux axes de 100 m exactement
    b['axe'] = [[-30.0, 150.0], [-130.0, 150.0]]
    assert reperes.ligne_du_groupe(rw, [a, b])[0].tolist() == [[-30.0, 100.0], [-130.0, 100.0]]


def test_a_group_with_a_rn5_only_exit_and_an_axis_uses_the_axis():
    rw = piste('09/27', 90.0)
    ligne, source = reperes.ligne_du_groupe(rw, [sortie('S1', rw, 100.0, 30.0, statut='rn5_seule', axe=False), sortie('S2', rw, 120.0, -30.0)])
    assert source == 'axe' and tuple(ligne[0]) == rw.to_xz(120.0, -30.0)


# ---------- P5 : les acces (R1250) ----------
def acces_de(res):
    return [(a.nom, a.sorties, a.bretelle) for r in res for a in r.acces]


def test_a_crossing_junction_has_two_accesses_one_per_side():
    rw = piste('09/27', 90.0)
    res = reperes.reperes_de_inventaire(inventaire([rw], [sortie('S1', rw, 100.0, 30.0), sortie('S2', rw, 150.0, -30.0)]))
    assert len(res) == 1 and acces_de(res) == [('H1', ['S1'], False), ('H1', ['S2'], False)]          # dans l'ordre des noms de cote : D (t > 0), puis G
    assert [len(a.ancres) for a in res[0].acces] == [1, 1]


def test_a_junction_on_one_side_has_one_access_with_the_exits_of_its_side():
    rw = piste('09/27', 90.0)
    res = reperes.reperes_de_inventaire(inventaire([rw], [sortie('S1', rw, 100.0, 30.0), sortie('S2', rw, 150.0, 30.0)]))
    assert acces_de(res) == [('H1', ['S1', 'S2'], False)]


def test_a_linked_taxiway_is_one_access_with_two_holding_points_counted_at_the_first_junction():
    a, b, ex = deux_pistes(3, 3)
    res = reperes.reperes_de_inventaire(inventaire([a, b], ex), [lien('A1', 'B1', [[0, 0], [1, 1]])])
    bretelles = [(r.sorties, ac.sorties, len(ac.ancres)) for r in res for ac in r.acces if ac.bretelle]
    assert bretelles == [(['A1'], ['A1', 'B1'], 2)]                                                      # a la premiere jonction, pas a la seconde
    assert acces_de(res) == [('H1', ['A0'], False), ('H2', ['A1', 'B1'], True), ('H3', ['A2'], False), ('H4', ['B0'], False), ('H5', ['B2'], False)]
    assert next(ac.ligne for r in res for ac in r.acces if ac.bretelle).tolist() == [[0.0, 0.0], [1.0, 1.0]]            # la ligne : la voie du lien


def test_a_side_with_a_link_belongs_to_the_link_and_the_other_side_is_a_simple_access():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    ex = [sortie('A0', a, 0.0, 30.0), sortie('A1', a, 40.0, -30.0), sortie('B0', b, 0.0, -30.0)]
    res = reperes.reperes_de_inventaire(inventaire([a, b], ex), [lien('A0', 'B0', [[0, 0], [1, 1]])])
    assert acces_de(res) == [('H1', ['A0', 'B0'], True), ('H1', ['A1'], False)]          # D (le lien), puis G


def test_the_holding_point_is_where_the_line_reaches_half_the_runway_width_plus_4_plus_30_m_interpolated():
    rw = piste('09/27', 90.0, largeur=45.0)
    seuil = 22.5 + 4.0 + 30.0
    ligne = [list(rw.to_xz(100.0, 30.0 + 10.0 * k)) for k in range(11)]                              # t de 30 a 130 m, des points tous les 10 m
    x, z = reperes.point_attente(rw, ligne)
    assert rw.to_st(x, z)[1] == pytest.approx(seuil, abs=1e-9) and rw.to_st(x, z)[0] == pytest.approx(100.0, abs=1e-9)
    gauche = [list(rw.to_xz(100.0, -30.0 - 10.0 * k)) for k in range(11)]
    assert rw.to_st(*reperes.point_attente(rw, gauche))[1] == pytest.approx(-seuil, abs=1e-9)           # |t| : les deux cotes
    res = reperes.reperes_de_inventaire(inventaire([rw], [sortie('S1', rw, 100.0, 30.0)]))
    assert abs(rw.to_st(*res[0].acces[0].ancres[0])[1]) == pytest.approx(seuil, abs=1e-6)


def test_the_holding_point_is_the_last_point_of_a_line_that_stays_closer_and_the_first_of_one_that_starts_beyond():
    rw = piste('09/27', 90.0, largeur=45.0)
    courte = [list(rw.to_xz(100.0, 30.0 + 5.0 * k)) for k in range(4)]                                # t de 30 a 45 m : n'arrive pas a 56,5 m
    assert reperes.point_attente(rw, courte) == tuple(courte[-1])
    loin = [list(rw.to_xz(100.0, 80.0 + 5.0 * k)) for k in range(4)]
    assert reperes.point_attente(rw, loin) == tuple(loin[0])


def test_a_bretelle_has_a_holding_point_on_the_line_of_each_exit_on_its_own_runway():
    a, b, ex = deux_pistes(1, 1)
    res = reperes.reperes_de_inventaire(inventaire([a, b], ex), [lien('A0', 'B0', [[0, 0], [1, 1]])])
    ac = res[0].acces[0]
    assert ac.bretelle and ac.sorties == ['A0', 'B0'] and len(ac.ancres) == 2
    assert abs(a.to_st(*ac.ancres[0])[1]) == pytest.approx(56.5, abs=1e-6) and abs(b.to_st(*ac.ancres[1])[1]) == pytest.approx(56.5, abs=1e-6)


# ---------- le journal et les cas sans repere ----------
def cfg_of(tmp_path):
    return SimpleNamespace(terrains=tmp_path)


def test_the_rn5_path_is_none_when_the_file_is_missing_and_found_whatever_the_case(tmp_path):
    d = tmp_path / 'Syria' / 'AirfieldsTaxiways'
    d.mkdir(parents=True)
    assert reperes.rn5_path(cfg_of(tmp_path), 'Syria', 'Konya') is None
    (d / 'konya.rn5').write_bytes(b'')
    assert reperes.rn5_path(cfg_of(tmp_path), 'Syria', 'Konya') == d / 'konya.rn5'


def test_a_base_without_rn5_is_inventoried_without_it_and_logged(tmp_path, monkeypatch):
    rw = piste('09/27', 90.0)
    seen, lines = [], []

    def fake(theatre, base, folder, r):
        seen.append(r)
        return inventaire([rw], [sortie('S1', rw, 0.0, 30.0)])
    monkeypatch.setattr(sorties, 'inventaire_base', fake)
    res = reperes.reperes_base(cfg_of(tmp_path), 'Syria', 'Konya', tmp_path, log=lines.append)
    assert seen == [None] and [r.nom for r in res] == ['H1']
    assert lines[-1] == 'reperes : 1 jonctions, 1 identifiants (H1-H1)' and any(ln.startswith('inventaire des sorties : aucun .rn5') for ln in lines)


def test_the_log_line_says_why_there_is_no_mark(tmp_path, monkeypatch):
    rw = piste('09/27', 90.0)
    cases = [(SimpleNamespace(doc={'ecartee': 'aucune piste du jeu', 'sorties': []}, rws=[]), "reperes : aucun (base ecartee par l'inventaire : aucune piste du jeu)"),
             (SimpleNamespace(doc={'sorties': []}, rws=[]), 'reperes : aucun (aucune piste)'),
             (inventaire([rw], []), 'reperes : aucun (aucune sortie certaine ni rn5_seule)')]
    for inv, expected in cases:
        monkeypatch.setattr(sorties, 'inventaire_base', lambda *a, inv=inv: inv)
        lines = []
        assert reperes.reperes_base(cfg_of(tmp_path), 'Syria', 'Konya', tmp_path, log=lines.append) == []
        assert lines[-1] == expected


def test_a_failing_inventory_gives_no_mark_and_a_log_line(tmp_path, monkeypatch):
    def boom(*a):
        raise RuntimeError('capture illisible')
    monkeypatch.setattr(sorties, 'inventaire_base', boom)
    lines = []
    assert reperes.reperes_base(cfg_of(tmp_path), 'Syria', 'Konya', tmp_path, log=lines.append) == []
    assert lines[-1].startswith('reperes : aucun (inventaire des sorties en erreur') and 'capture illisible' in lines[-1]


# ---------- la 10-9 pose les etiquettes d'acces, la 10-8 non ----------
FRAME = (10.0, 10.0, 100.0, 150.0)
CORNERS = ((0, 0, 1, 1), (0, 0, 1, 1))


class View:
    """Le plan factice : 0,1 mm par metre, x vers le haut de la page, z vers la droite ; le terrain (x, z) de 0 a 1000 m."""
    s = 0.1

    def pts(self, xz):
        a = np.asarray(xz, float)
        return np.stack([a[:, 1] * 0.1 + 10.0, 160.0 - a[:, 0] * 0.1], axis=1)

    def pt(self, x, z):
        return (z * 0.1 + 10.0, 160.0 - x * 0.1)

    def ground(self, X, Y):
        return (160.0 - np.asarray(Y, float)) / 0.1, (np.asarray(X, float) - 10.0) / 0.1


def fake_page_data(marks, pav=None):
    rw = SimpleNamespace(p0=(500.0, 100.0), p1=(500.0, 800.0), width=45.0)
    masque = np.zeros((1000, 1000), bool) if pav is None else pav
    return SimpleNamespace(osm_ways=[], osm_kept=[], runways=[rw], reperes=marks, georef=SimpleNamespace(x_top=1000.0, z_left=0.0, mpp=1.0),
                           masks={'pav': masque})


def mark(nom, z, sorties=('S1',), bretelle=False, x_att=440.0):
    """Une jonction sur la piste factice (x = 500, de z = 100 a 800) : un acces dont la ligne s'eloigne vers le sud (x decroit) jusqu'a x_att."""
    ligne = np.array([[500.0, z], [x_att, z]])
    return reperes.Repere(nom, '09/27', list(sorties), ['S'], 500.0, z, [reperes.Acces(nom, list(sorties), ligne, [(x_att, z)], bretelle)])


def labels(doc):
    return [e.split('>')[1].split('<')[0] for e in doc.layers.get('Taxiway labels', []) if e.startswith('<text')]


def place(marks, forbidden=(), pav=None, d=None, avec=True):
    d, lines = d or Doc(), []
    res = compose.taxiway_labels(d, fake_page_data(marks, pav), View(), FRAME, CORNERS, list(forbidden), np.empty((0, 2)), lines.append, avec_reperes=avec)
    return d, lines, res


def test_the_accesses_are_placed_only_when_asked_one_label_each():
    marks = [mark('H1', 300.0), mark('H10', 500.0), mark('H2', 700.0, ('S2',))]
    d9, lines, _ = place(marks)
    assert sorted(labels(d9)) == ['H1', 'H10', 'H2'] and 'acces places : 3/3' in lines
    d8, lines8, (placed8, rects8) = place(marks, avec=False)
    assert placed8 == {} and labels(d8) == [] and rects8 == [] and not any(ln.startswith('acces') for ln in lines8)


def test_every_access_has_a_line_and_a_dot_per_holding_point_before_its_label_and_the_log_lines_say_so():
    d, lines, (_, rects) = place([mark('H1', 300.0), mark('H2', 600.0, ('S2',))])
    els = d.layers['Taxiway labels']
    assert [e.split()[0] for e in els] == ['<line', '<circle', '<rect', '<text'] * 2                      # le trait et le point, puis l'etiquette
    assert sum(e.startswith('<line') for e in els) == 2 and sum(e.startswith('<circle') for e in els) == 2
    assert len(rects) == 6                                                                               # traits, points et cadres : les obstacles de la graduation
    assert [ln for ln in lines if ln.startswith('acces H')] == [ln for ln in lines if ln.startswith('acces H')] and len([ln for ln in lines if ln.startswith('acces H')]) == 2
    assert all(re.fullmatch(r'acces H\d+ \(S\d\) : cout \d+\.\d, [65] pt', ln) for ln in lines if ln.startswith('acces H'))
    assert lines[-1] == 'acces places : 2/2' or 'acces places : 2/2' in lines


def test_a_bretelle_has_one_label_and_a_line_to_each_of_its_two_holding_points():
    z0, z1 = 300.0, 340.0
    m = reperes.Repere('H1', '09/27', ['A0'], ['S'], 500.0, z0, [reperes.Acces('H1', ['A0', 'B0'], np.array([[440.0, z0], [440.0, z1]]), [(440.0, z0), (440.0, z1)], True)])
    d, lines, _ = place([m])
    assert labels(d) == ['H1'] and sum(e.startswith('<line') for e in d.layers['Taxiway labels']) == 2 and 'acces H1 (A0+B0) : cout' in ' '.join(lines)


def test_an_access_with_no_room_is_the_label_without_place_error():
    lines = place([mark('H1', 300.0)], forbidden=[(0.0, 0.0, 200.0, 200.0)])[1]                       # toute la page est interdite
    assert f'{compose.LOG_ERROR_LABEL} : H1 (acces S1)' in lines and 'acces places : 0/1' in lines


def test_the_label_of_an_access_is_beside_the_pavement_never_on_it():
    pav = np.zeros((1000, 1000), bool)
    pav[400:500, 280:320] = True                                                                         # la voie : x de 400 a 500, z de 280 a 320 (4 mm de large)
    d, lines, _ = place([mark('H1', 300.0, x_att=410.0)], pav=pav)
    r = [e for e in d.layers['Taxiway labels'] if e.startswith('<rect')][0]
    x, y, w, h = (float(re.search(rf' {k}="([^"]+)"', r).group(1)) for k in ('x', 'y', 'width', 'height'))
    X, Y = np.meshgrid(np.linspace(x - 0.3, x + w + 0.3, 9), np.linspace(y - 0.3, y + h + 0.3, 5))
    gx, gz = View().ground(X.ravel(), Y.ravel())
    assert not pav[np.floor(1000.0 - gx).astype(int), np.floor(gz).astype(int)].any() and 'acces places : 1/1' in lines


def test_no_leader_crosses_a_forbidden_zone_and_the_label_goes_to_the_free_side():
    piste_ = Polygon([(20.0, 40.0), (100.0, 40.0), (100.0, 60.0), (20.0, 60.0)])                      # une bande interdite entre le point d'attente et le nord
    d, lines, _ = place([mark('H1', 300.0, x_att=470.0)], forbidden=[sbox(20.0, 124.0, 100.0, 128.0)])
    segs = [tuple(float(re.search(rf' {k}="([^"]+)"', e).group(1)) for k in ('x1', 'y1', 'x2', 'y2')) for e in d.layers['Taxiway labels'] if e.startswith('<line')]
    assert len(segs) == 1 and not LineString([segs[0][:2], segs[0][2:]]).intersects(sbox(20.0, 124.0, 100.0, 128.0)) and 'acces places : 1/1' in lines


def order(marks):
    return [ln.split()[1] for ln in place(marks)[1] if ln.startswith('acces H')]


def test_the_most_constrained_access_is_placed_first_then_by_name():
    assert order([mark('H2', 300.0, ('S2',)), mark('H1', 700.0, ('S1',))]) == ['H1', 'H2']               # autant de places : l'ordre des noms
    assert order([mark('H1', 300.0, ('S1',)), mark('H2', 990.0, ('S2',))]) == ['H2', 'H1']               # H2, contre le bord du cadre, a moins de places


def mark2(nom, zs, sorties=('S1', 'S2'), x_att=440.0):
    """Une jonction qui a un acces par z de `zs` (le meme identifiant), chacun comme `mark`."""
    accs = [reperes.Acces(nom, [sid], np.array([[500.0, z], [x_att, z]]), [(x_att, z)], False) for z, sid in zip(zs, sorties)]
    return reperes.Repere(nom, '09/27', list(sorties), ['S'], 500.0, zs[0], accs)


def lignes_acces(lines):
    return [ln for ln in lines if ln.startswith('acces H')]


def cadre_de(d, i=0):
    r = [e for e in d.layers['Taxiway labels'] if e.startswith('<rect')][i]
    x, y, w, h = (float(re.search(rf' {k}="([^"]+)"', r).group(1)) for k in ('x', 'y', 'width', 'height'))
    return x, y, x + w, y + h


ZONE = sbox(40.0, 113.0, 60.0, 130.0)                  # une zone interdite qui contient le point d'attente de mark('H1', 400.0) (50 ; 116) : 10 mm de tout bord libre


def test_a_holding_point_inside_a_forbidden_zone_is_placed_by_the_rescue_pass_with_a_longer_line():
    d, lines, _ = place([mark('H1', 400.0)], forbidden=[ZONE])
    assert labels(d) == ['H1'] and 'acces places : 1/1' in lines and not any(compose.LOG_ERROR_LABEL in ln for ln in lines)
    assert re.fullmatch(r'acces H1 \(S1\) : cout \d+\.\d, [65] pt, secours', lignes_acces(lines)[0])
    x0, y0, x1, y1 = cadre_de(d)
    assert not sbox(x0, y0, x1, y1).intersects(ZONE)                                   # l'etiquette ne touche toujours aucune zone interdite
    sg = [tuple(float(re.search(rf' {k}="([^"]+)"', e).group(1)) for k in ('x1', 'y1', 'x2', 'y2')) for e in d.layers['Taxiway labels'] if e.startswith('<line')]
    assert len(sg) == 1 and 9.0 < LineString([sg[0][:2], sg[0][2:]]).length <= 20.0 and sg[0][:2] == (50.0, 116.0)


def test_a_zone_that_does_not_contain_the_holding_point_still_stops_the_line_in_the_rescue_pass():
    anneau = Polygon([(20.0, 113.0), (80.0, 113.0), (80.0, 140.0), (20.0, 140.0)], [[(41.0, 114.0), (59.0, 114.0), (59.0, 129.0), (41.0, 129.0)]])
    lines = place([mark('H1', 400.0)], forbidden=[ZONE, anneau])[1]
    assert f'{compose.LOG_ERROR_LABEL} : H1 (acces S1)' in lines and 'acces places : 0/1' in lines and not any(ln.endswith('secours') for ln in lines)


def test_a_normal_placement_is_not_marked_and_the_rescue_log_lines_end_with_secours():
    lines = place([mark('H1', 300.0), mark('H2', 600.0, ('S2',))])[1]
    assert all(re.fullmatch(r'acces H\d+ \(S\d\) : cout \d+\.\d, [65] pt', ln) for ln in lignes_acces(lines))


PAV = np.zeros((1000, 1000), bool)
PAV[500:, :] = True                                                                       # tout le sud de la piste factice est du revetement


def test_a_label_with_no_room_beside_the_pavement_goes_on_the_taxiway_when_its_identifier_has_no_other_label():
    d, lines, _ = place([mark('H1', 400.0)], pav=PAV)
    assert labels(d) == ['H1'] and 'acces places : 1/1' in lines and not any(compose.LOG_ERROR_LABEL in ln for ln in lines)
    assert re.fullmatch(r'acces H1 \(S1\) : cout \d+\.\d, [65] pt, sur la voie', lignes_acces(lines)[0])
    x0, y0, x1, y1 = cadre_de(d)
    gx, gz = View().ground(np.array([(x0 + x1) / 2]), np.array([(y0 + y1) / 2]))
    assert PAV[np.floor(1000.0 - gx).astype(int), np.floor(gz).astype(int)].all()


def test_the_last_resort_never_puts_a_label_on_a_runway_or_its_extension():
    d, lines, _ = place([mark('H1', 400.0)], pav=PAV)
    x0, y0, x1, y1 = cadre_de(d)
    assert y0 > 112.65 and not sbox(x0, y0, x1, y1).intersects(sbox(10.0, 107.0, 110.0, 112.65))        # la piste : 45 m + 8 m de large, a y = 110


PAV2 = np.zeros((1000, 1000), bool)
PAV2[500:, 500:] = True                                                                    # le revetement a l'est de z = 500 : le premier acces est libre, le second est loin de toute place


def test_the_last_resort_is_not_used_when_the_identifier_has_another_label_and_the_error_stays():
    d, lines, _ = place([mark2('H1', (150.0, 750.0))], pav=PAV2)
    assert labels(d) == ['H1'] and 'acces places : 1/2' in lines and f'{compose.LOG_ERROR_LABEL} : H1 (acces S2)' in lines
    assert not any('sur la voie' in ln for ln in lines) and lines.count(f'{compose.LOG_ERROR_LABEL} : H1 (acces S2)') == 1


def test_the_last_resort_places_the_identifier_without_label_in_the_same_scene():
    d, lines, _ = place([mark2('H1', (150.0,), ('S1',)), mark('H2', 750.0, ('S2',))], pav=PAV2)
    assert sorted(labels(d)) == ['H1', 'H2'] and 'acces places : 2/2' in lines
    assert [ln.split()[1] for ln in lines if ln.endswith('sur la voie')] == ['H2']


def test_the_errors_are_written_once_at_the_end_in_the_order_of_the_normal_placement():
    lines = place([mark('H1', 400.0), mark('H2', 700.0, ('S2',))], forbidden=[sbox(0.0, 0.0, 200.0, 200.0)])[1]
    err = [i for i, ln in enumerate(lines) if compose.LOG_ERROR_LABEL in ln]
    assert [lines[i] for i in err] == [f'{compose.LOG_ERROR_LABEL} : H1 (acces S1)', f'{compose.LOG_ERROR_LABEL} : H2 (acces S2)'] and lines.index('acces places : 0/2') == err[-1] + 1


def test_the_rescue_pass_places_first_the_identifiers_without_label_then_the_others():
    zone = sbox(46.0, 113.0, 84.0, 127.0)                                                  # contient les points d'attente de z = 500 et z = 600 : 14 mm du bord le plus proche
    marks = [mark2('H1', (150.0, 500.0)), mark('H2', 600.0, ('S3',))]
    d, lines, _ = place(marks, forbidden=[zone])
    assert 'acces places : 3/3' in lines and not any(compose.LOG_ERROR_LABEL in ln for ln in lines)
    assert [ln.split()[1:3] for ln in lignes_acces(lines) if ln.endswith('secours')] == [['H2', '(S3)'], ['H1', '(S2)']]        # H1 (S2) vient avant H2 a la pose normale
    assert lignes_acces(lines)[0].startswith('acces H1 (S1)') and not lignes_acces(lines)[0].endswith('secours')


MUR = sbox(20.5, 86.5, 79.5, 145.5)                    # contient le point d'attente (50 ; 116) de mark('H1', 400.0) : le bord libre le plus proche est a 29,5 mm


def test_the_second_step_of_the_last_resort_places_the_identifier_at_45_mm_with_a_longer_line_and_the_log_says_so(monkeypatch):
    d, lines, _ = place([mark('H1', 400.0)], forbidden=[MUR], pav=PAV)
    assert labels(d) == ['H1'] and 'acces places : 1/1' in lines and not any(compose.LOG_ERROR_LABEL in ln for ln in lines)
    assert re.fullmatch(r'acces H1 \(S1\) : cout \d+\.\d, [65] pt, sur la voie, loin', lignes_acces(lines)[0])
    x0, y0, x1, y1 = cadre_de(d)
    assert not sbox(x0, y0, x1, y1).intersects(MUR)                                    # l'etiquette ne touche toujours aucune zone interdite
    sg = [tuple(float(re.search(rf' {k}="([^"]+)"', e).group(1)) for k in ('x1', 'y1', 'x2', 'y2')) for e in d.layers['Taxiway labels'] if e.startswith('<line')]
    ln = LineString([sg[0][:2], sg[0][2:]]).length
    assert len(sg) == 1 and 20.0 < ln <= 30.0 and max(abs((x0 + x1) / 2 - 50.0), abs((y0 + y1) / 2 - 116.0)) > 30.0       # hors du premier palier : 30 mm
    monkeypatch.setattr(compose, 'ACCES_RECOURS_RAYON_MM', compose.ACCES_SECOURS_RAYON_MM)
    lines1 = place([mark('H1', 400.0)], forbidden=[MUR], pav=PAV)[1]                    # sans le second palier, le premier ne trouve pas de place
    assert f'{compose.LOG_ERROR_LABEL} : H1 (acces S1)' in lines1 and 'acces places : 0/1' in lines1


def test_the_second_step_is_only_for_an_identifier_that_still_has_no_label():
    marks = [mark2('H1', (150.0, 400.0))]
    lines = place(marks, forbidden=[MUR], pav=PAV)[1]
    assert not any(ln.endswith(', loin') for ln in lines) and 'acces places : 1/2' in lines and f'{compose.LOG_ERROR_LABEL} : H1 (acces S2)' in lines


def test_an_identifier_that_stays_without_label_does_not_stop_the_page():
    d, lines, (placed, rects) = place([mark('H1', 150.0), mark('H2', 750.0, ('S2',))], forbidden=[sbox(0.0, 0.0, 80.0, 200.0)])        # H1 : rien de libre a 45 mm
    assert labels(d) == ['H2'] and 'acces places : 1/2' in lines and lines.count(f'{compose.LOG_ERROR_LABEL} : H1 (acces S1)') == 1
    assert lines.index('acces places : 1/2') == lines.index(f'{compose.LOG_ERROR_LABEL} : H1 (acces S1)') + 1 and len(rects) == 3


def test_data_without_marks_draws_as_before():
    data = fake_page_data([])
    d, lines = Doc(), []
    assert compose.taxiway_labels(d, data, View(), FRAME, CORNERS, [], np.empty((0, 2)), lines.append, avec_reperes=True) == ({}, [])
    assert lines == ['noms de taxiways gardes : []'] and not d.layers.get('Taxiway labels')


def test_chart_data_has_an_empty_marks_list_by_default():
    f = analysis.ChartData.__dataclass_fields__['reperes']
    assert f.default_factory() == []


# ---------- sur les echantillons ----------
EXPECTED = {                                       # une ligne par jonction : le nom est celui de l'identifiant (R1247, R1253)
    'Konya': [
        ('H1', '01L/19R', 'S10+S1', 'E+O', 341727.54, -283685.02),
        ('H2', '01L/19R', 'S2+S11', 'E+O', 342511.45, -283388.67),
        ('H3', '01L/19R', 'S3', 'O', 342851.19, -283290.96),
        ('H4', '01L/19R', 'S12+S4', 'E+O', 343021.82, -283195.72),
        ('H5', '01L/19R', 'S5', 'O', 343162.15, -283173.41),
        ('H6', '01L/19R', 'S6', 'O', 343369.46, -283095.04),
        ('H7', '01L/19R', 'S7+S13', 'E+O', 343608.10, -282974.09),
        ('H8', '01L/19R', 'S15+S8', 'E+O', 344129.71, -282776.90),
        ('H9', '01L/19R', 'S16+S9', 'E+O', 344864.98, -282498.93),
        ('H1', '01R/19L', 'S17+S23', 'E+O', 341666.42, -283481.40),
        ('H2', '01R/19L', 'S18+S24', 'E+O', 342438.43, -283189.63),
        ('H4', '01R/19L', 'S19+S25', 'E+O', 342946.78, -282997.51),
        ('H7', '01R/19L', 'S26+S20', 'E+O', 343532.61, -282776.10),
        ('H8', '01R/19L', 'S21+S27', 'E+O', 344055.48, -282578.48),
        ('H9', '01R/19L', 'S22+S28', 'E+O', 344762.38, -282311.33),
    ],
    'Ramat_David': [
        ('H1', '09/27', 'S7+S1', 'N+S', -259129.78, -77004.80),
        ('H2', '09/27', 'S2', 'N', -259098.59, -76758.86),
        ('H3', '09/27', 'S8+S3', 'N+S', -259114.11, -76326.26),
        ('H4', '09/27', 'S9+S4', 'N+S', -259095.26, -75509.76),
        ('H5', '09/27', 'S5+S10', 'N+S', -259089.49, -75260.11),
        ('H6', '09/27', 'S11+S6', 'N+S', -259070.61, -74442.54),
        ('H7', '11/29', 'S12', 'N', -259441.98, -77119.62),
        ('H3', '11/29', 'S13', 'N', -259653.48, -76547.86),
        ('H8', '11/29', 'S15', 'N', -260262.35, -74901.87),
        ('H9', '33/15', 'S19', 'SO', -258159.34, -75777.18),
        ('H10', '33/15', 'S21+S18', 'NE+SO', -258775.54, -75333.92),
        ('H11', '33/15', 'S17', 'SO', -259585.24, -74837.38),
        ('H12', '33/15', 'S16+S20', 'NE+SO', -260111.05, -74453.69),
    ],
    'Paphos': [
        ('H1', '11/29', 'S1', 'NE', -18126.85, -315415.53),
        ('H2', '11/29', 'S3+S7', 'NE+SO', -18677.51, -314250.76),
        ('H3', '11/29', 'S8', 'SO', -18940.37, -313733.33),
        ('H4', '11/29', 'S4', 'NE', -19055.86, -313325.86),
        ('H5', '11/29', 'S9+S5', 'NE+SO', -19234.65, -312997.56),
    ],
}
LIENS = {'Konya': [('S10', 'S17'), ('S11', 'S18'), ('S12', 'S19'), ('S13', 'S20'), ('S15', 'S21'), ('S16', 'S22')],     # S16-S22 : l'aire du nord est un cul-de-sac (R1253)
         'Ramat_David': [('S8', 'S13')],                 # S5-S18 : un carrefour de voies larges avant la piste (ADDENDUM_3)
         'Paphos': []}
IDENTIFIANTS = {'Konya': 9, 'Ramat_David': 12, 'Paphos': 5}
ACCES = {                                          # un acces par etiquette : (identifiant, sorties), les bretelles a deux sorties
    'Konya': 'H1 S1|H1 S10+S17|H1 S23|H2 S2|H2 S11+S18|H2 S24|H3 S3|H4 S4|H4 S12+S19|H4 S25|H5 S5|H6 S6|H7 S7|H7 S13+S20|H7 S26|H8 S8|H8 S15+S21|H8 S27|H9 S9|H9 S16+S22|H9 S28',
    'Ramat_David': 'H1 S1|H1 S7|H2 S2|H3 S3|H3 S8+S13|H4 S4|H4 S9|H5 S5|H5 S10|H6 S6|H6 S11|H7 S12|H8 S15|H9 S19|H10 S18|H10 S21|H11 S17|H12 S16|H12 S20',
    'Paphos': 'H1 S1|H2 S3|H2 S7|H3 S8|H4 S4|H5 S5|H5 S9',
}
N_TRAITS = {'Konya': 27, 'Ramat_David': 20, 'Paphos': 7}          # un trait et un point par point d'attente


def close(a, b):
    return abs(a - b) <= 0.01


def check(base, res):
    exp = EXPECTED[base]
    assert len(res) == len(exp)
    for r, (nom, piste_, sorties_, cotes, x, z) in zip(res, exp):
        assert (r.nom, r.piste, '+'.join(r.sorties), '+'.join(r.cotes)) == (nom, piste_, sorties_, cotes)
        assert close(r.x, x) and close(r.z, z), nom


@pytest.fixture(scope='module')
def sample_marks(work):
    out = {}
    for base in EXPECTED:
        lines = []
        folder = work.work_dir / 'out' / 'syria' / base
        ap = sorties.find_airdrome('Syria', json.loads((folder / 'base.json').read_text()))[1]
        postes = [(sl.x, sl.z) for sl in dcsdata.airport_facts(ap).slots]          # les postes du jeu, comme `analysis.analyze` : sans eux, toute composante de voies est sans poste
        out[base] = (reperes.reperes_base(work, 'Syria', base, folder, log=lines.append, postes=postes), lines)
    return out


@pytest.mark.parametrize('base,n', [('Konya', 15), ('Ramat_David', 13), ('Paphos', 5)])
def test_the_samples_give_the_expected_marks(sample_marks, base, n):
    assert len(sample_marks[base][0]) == n
    check(base, sample_marks[base][0])


@pytest.mark.parametrize('base', ['Konya', 'Ramat_David', 'Paphos'])
def test_the_samples_give_the_expected_links_and_identifiers(sample_marks, base):
    marks, lines = sample_marks[base]
    ids = {r.nom for r in marks}
    assert len(ids) == IDENTIFIANTS[base] and ids == {f'H{i}' for i in range(1, IDENTIFIANTS[base] + 1)}          # sans trou
    log = [ln for ln in lines if ln.startswith('reperes :')]
    assert log[0] == f'reperes : {len(marks)} jonctions, {IDENTIFIANTS[base]} identifiants (H1-H{IDENTIFIANTS[base]})'
    found = [tuple(ln.split()[-1].split('-')) for ln in log[1:]]
    assert sorted(found) == sorted(LIENS[base]) and all(ln.startswith('reperes : lien H') for ln in log[1:])


@pytest.mark.parametrize('base', ['Konya', 'Ramat_David', 'Paphos'])
def test_the_samples_give_the_expected_accesses(sample_marks, base):
    marks = sample_marks[base][0]
    got = sorted(f"{a.nom} {'+'.join(a.sorties)}" for r in marks for a in r.acces)
    assert got == sorted(ACCES[base].split('|'))
    assert sum(len(a.ancres) for r in marks for a in r.acces) == N_TRAITS[base]
    assert all(len(a.ancres) == (2 if a.bretelle else 1) and len(a.ligne) >= 2 for r in marks for a in r.acces)
    assert sum(a.bretelle for r in marks for a in r.acces) == len(LIENS[base])                           # un acces par lien


def test_the_links_of_the_samples_are_not_made_by_proximity_alone(sample_marks):
    """Ramat_David S5-S18 (un carrefour de voies larges) et S7-S12 ne sont pas lies ; Konya S16-S22 l'est (l'aire du nord est un cul-de-sac)."""
    for pair in ('S5-S18', 'S7-S12', 'S15-S16'):
        assert not any(ln.endswith(pair) for ln in sample_marks['Ramat_David'][1])
    assert any(ln.endswith('S16-S22') for ln in sample_marks['Konya'][1])


@pytest.fixture
def no_names_page(fresh_work):
    """Konya sans releve du jeu : l'analyse, ses lignes de journal et les pages."""
    lines = []
    data = analysis.analyze(fresh_work, 'Syria', 'Konya', 1985, log=lines.append)
    return data, lines


def test_without_a_game_file_the_analysis_carries_the_marks_and_the_10_9_labels_them(no_names_page):
    data, lines = no_names_page
    assert data.taxiway_source == 'aucun' and data.osm_ways == [] and len(data.reperes) == 15 and len({m.nom for m in data.reperes}) == 9
    assert [ln for ln in lines if ln.startswith('reperes :')][:2] == ['reperes : 15 jonctions, 9 identifiants (H1-H9)', 'reperes : lien H1 S10-S17']
    log = []
    p1 = compose.build_pages(data, log=log.append)[0]
    p2 = compose.build_pages(data, log=lambda *a: None)[0]
    assert p1.id == '10-9' and p1.svg == p2.svg                                   # deux passes : identiques a l'octet
    layer = re.search(r'inkscape:label="Taxiway labels"[^>]*>(.*?)\n</g>', p1.svg, re.S).group(1)
    assert sorted(LAYER_TEXT.findall(layer)) == sorted(i.split()[0] for i in ACCES['Konya'].split('|'))          # une etiquette par acces, 21
    assert not any(compose.LOG_ERROR_LABEL in ln for ln in log) and 'acces places : 21/21' in log
    assert sum(ln.startswith('acces H') for ln in log) == 21


def test_a_page_with_an_identifier_that_stays_without_label_is_still_built(no_names_page):
    import dataclasses
    data, _ = no_names_page
    m = data.reperes[0]
    ligne = np.array([[m.x, m.z], [m.x + 1.0e6, m.z]])                              # un point d'attente a 1 000 km : aucun cadre a 45 mm n'est dans la page
    fantome = reperes.Repere('H99', m.piste, ['S99'], m.cotes, m.x, m.z, [reperes.Acces('H99', ['S99'], ligne, [(m.x + 1.0e6, m.z)])])
    log = []
    pages = compose.build_pages(dataclasses.replace(data, reperes=list(data.reperes) + [fantome]), log=log.append)
    assert pages[0].id == '10-9'
    assert log.count(f'{compose.LOG_ERROR_LABEL} : H99 (acces S99)') == 1 and 'acces places : 21/22' in log
    assert not re.search(r'>H99</text>', pages[0].svg) and len(re.findall(r'>H\d+</text>', pages[0].svg)) == 21


def test_with_a_game_file_there_are_no_marks_and_the_log_says_so(analyse):
    lines = []
    data = analyse('Syria', 'Konya', 1985, log=lines.append)
    assert data.taxiway_source == 'jeu' and data.reperes == []
    assert [ln for ln in lines if ln.startswith('reperes :')] == ['reperes : aucun (relevé du jeu)']
    assert not re.search(r'>H\d+</text>', compose.build_pages(data, log=lambda *a: None)[0].svg)


def test_the_10_9_with_marks_differs_from_the_10_9_without_only_by_the_taxiway_labels_layer(no_names_page):
    data, _ = no_names_page
    with_marks = compose.build_pages(data, log=lambda *a: None)[0].svg
    data.reperes = []
    without = compose.build_pages(data, log=lambda *a: None)[0].svg
    layer = re.search(r'<g inkscape:groupmode="layer" id="layer-taxiway-labels".*?\n</g>\n?', with_marks, re.S).group(0)
    assert with_marks.replace(layer, '') == without


@pytest.fixture(scope='module')
def pages_sans_noms(samples, tmp_path_factory):
    """Les 10-9 des trois bases sans releve du jeu : {base: (ChartData, PageOut, journal)}."""
    import config
    import json
    w = tmp_path_factory.mktemp('work_sans_noms')
    (w / 'out').mkdir()
    (w / 'osm').mkdir()
    for src, dst in ((samples / 'syria', w / 'out' / 'syria'), (samples / 'syria' / 'osm', w / 'osm' / 'syria')):
        dst.symlink_to(src, target_is_directory=True)
    (w / 'config.json').write_text(json.dumps({'work_dir': str(w), 'dcs_install': str(samples / 'dcs_install')}), encoding='utf-8')
    cfg, _ = config.load_config(['x', '--config', str(w / 'config.json')])
    out = {}
    for base in ACCES:
        lines = []
        data = analysis.analyze(cfg, 'Syria', base, 1985, log=lines.append)
        out[base] = (data, compose.build_pages(data, log=lines.append)[0], lines)
    return out


def element_attrs(layer, tag):
    return [dict(re.findall(r'([\w:-]+)="([^"]*)"', m)) for m in re.findall(rf'<{tag}\b([^>]*)/?>', layer)]


@pytest.mark.parametrize('base', ['Konya', 'Ramat_David', 'Paphos'])
def test_the_10_9_has_one_label_per_access_and_one_line_and_dot_per_holding_point(pages_sans_noms, base):
    data, page, lines = pages_sans_noms[base]
    layer = re.search(r'inkscape:label="Taxiway labels"[^>]*>(.*?)\n</g>', page.svg, re.S).group(1)
    assert sorted(LAYER_TEXT.findall(layer)) == sorted(i.split()[0] for i in ACCES[base].split('|'))
    assert len(element_attrs(layer, 'line')) == N_TRAITS[base] == len(element_attrs(layer, 'circle'))
    assert not any(compose.LOG_ERROR_LABEL in ln for ln in lines) and f'acces places : {len(ACCES[base].split("|"))}/{len(ACCES[base].split("|"))}' in lines


@pytest.mark.parametrize('base', ['Konya', 'Ramat_David', 'Paphos'])
def test_no_leader_crosses_a_runway_and_no_label_touches_the_pavement(pages_sans_noms, base):
    data, page, _ = pages_sans_noms[base]
    layer = re.search(r'inkscape:label="Taxiway labels"[^>]*>(.*?)\n</g>', page.svg, re.S).group(1)
    pistes = [Polygon(p) for p in page.info['runway_polys']]
    assert pistes
    for a in element_attrs(layer, 'line'):
        trait = LineString([(float(a['x1']), float(a['y1'])), (float(a['x2']), float(a['y2']))])
        assert not any(trait.intersects(p) for p in pistes), a
    view, g, pav = compose.plan_view(data, page.info['frame']), data.georef, data.masks['pav']
    cadres = element_attrs(layer, 'rect')
    assert len(cadres) == len(ACCES[base].split('|'))
    for a in cadres:
        x, y, w, h = (float(a[k]) for k in ('x', 'y', 'width', 'height'))
        X, Y = np.meshgrid(np.linspace(x - 0.3, x + w + 0.3, 9), np.linspace(y - 0.3, y + h + 0.3, 5))
        gx, gz = view.ground(X.ravel(), Y.ravel())
        row, col = np.floor((g.x_top - gx) / g.mpp).astype(int), np.floor((gz - g.z_left) / g.mpp).astype(int)
        dedans = (row >= 0) & (row < pav.shape[0]) & (col >= 0) & (col < pav.shape[1])
        assert not pav[row[dedans], col[dedans]].any(), a


@pytest.mark.parametrize('base', ['Konya', 'Ramat_David', 'Paphos'])
def test_the_10_8_has_no_access_label(pages_sans_noms, base):
    data = pages_sans_noms[base][0]
    d = Doc()
    compose.taxiway_labels(d, data, compose.plan_view(data, (10.0, 10.0, 100.0, 150.0)), (10.0, 10.0, 100.0, 150.0), ((0, 0, 1, 1), (0, 0, 1, 1)), [], [], lambda *a: None)
    assert not d.layers.get('Taxiway labels')


def test_an_airfield_without_runway_has_no_marks(fresh_work):
    lines = []
    data = analysis.analyze(fresh_work, 'Syria', 'Kharab_Ishk', 1985, log=lines.append)
    assert data.reperes == [] and 'reperes : aucun (aucune piste)' in lines


def test_a_group_without_axis_on_the_runway_axis_takes_the_right_side_and_the_log_says_so(tmp_path, monkeypatch):
    rw = piste('09/27', 90.0)
    ex = [sortie('S1', rw, 100.0, 0.5, statut='rn5_seule', axe=False), sortie('S2', rw, 900.0, -0.5, statut='rn5_seule', axe=False)]
    monkeypatch.setattr(sorties, 'inventaire_base', lambda *a: inventaire([rw], ex))
    lines = []
    res = reperes.reperes_base(cfg_of(tmp_path), 'Syria', 'Konya', tmp_path, log=lines.append)
    acces = [a for r in res for a in r.acces]
    assert len(res) == 2 and all(a.sur_axe for a in acces)
    assert [a.ligne[1][0] - a.ligne[0][0] for a in acces] == pytest.approx([-400.0, -400.0])      # le cote droit du cap est, sur 400 m


def test_the_right_side_log_line_is_written_per_access(tmp_path, monkeypatch):
    rw = piste('09/27', 90.0)
    ex = [sortie('S1', rw, 100.0, 0.5, statut='rn5_seule', axe=False), sortie('S2', rw, 900.0, 40.0)]
    monkeypatch.setattr(sorties, 'inventaire_base', lambda *a: inventaire([rw], ex))
    lines = []
    reperes.reperes_base(cfg_of(tmp_path), 'Syria', 'Konya', tmp_path, log=lines.append)
    assert "reperes : H1 sur l'axe de piste, cote droit" in lines and not any(ln.startswith('reperes : H2') for ln in lines)


# ---------- R1247 : un identifiant par voie ----------
def lien(a, b, pts):
    return reperes.Lien(a, b, np.array(pts, float), 20.0)


def deux_pistes(nb_a, nb_b):
    """Deux pistes paralleles (cap 090, a 300 m l'une de l'autre) et leurs sorties, une tous les 200 m : `nb_a` sur '09/27', `nb_b` sur '10/28'."""
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    ex = [sortie(f'A{i}', a, -400.0 + 200.0 * i, 30.0) for i in range(nb_a)] + [sortie(f'B{i}', b, -400.0 + 200.0 * i, -30.0) for i in range(nb_b)]
    return a, b, ex


def test_a_link_between_two_runways_gives_the_same_name_to_its_two_junctions_and_the_numbers_have_no_gap():
    a, b, ex = deux_pistes(3, 3)
    res = reperes.reperes_de_inventaire(inventaire([a, b], ex), [lien('A1', 'B1', [[0, 0], [1, 1]])])
    assert [(r.nom, r.piste, r.sorties) for r in res] == [('H1', '09/27', ['A0']), ('H2', '09/27', ['A1']), ('H3', '09/27', ['A2']),
                                                           ('H4', '10/28', ['B0']), ('H2', '10/28', ['B1']), ('H5', '10/28', ['B2'])]
    assert {r.nom for r in res} == {f'H{i}' for i in range(1, 6)}


def test_a_chain_of_links_over_three_junctions_is_one_identifier():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    c = piste('11/29', 90.0, x=-600.0)
    ex = [sortie('A0', a, 0.0, 30.0), sortie('B0', b, 0.0, -30.0), sortie('B1', b, 400.0, 30.0), sortie('C0', c, 400.0, -30.0), sortie('C1', c, 800.0, -30.0)]
    res = reperes.reperes_de_inventaire(inventaire([a, b, c], ex), [lien('B1', 'C0', [[0, 0], [1, 1]]), lien('A0', 'B0', [[0, 0], [1, 1]])])
    assert [(r.nom, r.sorties[0]) for r in res] == [('H1', 'A0'), ('H1', 'B0'), ('H2', 'B1'), ('H2', 'C0'), ('H3', 'C1')]


def test_links_compose_when_a_links_to_b_and_b_to_c_even_if_a_and_c_are_not_listed_together():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    c = piste('11/29', 90.0, x=-600.0)
    ex = [sortie('A0', a, 0.0, 30.0), sortie('B0', b, 0.0, -30.0), sortie('B1', b, 400.0, 30.0), sortie('C0', c, 0.0, 30.0)]
    # A0-B0 (H1) ; B0 est lie a C0 : la chaine A0, B0, C0 est un seul identifiant, B1 est a part
    res = reperes.reperes_de_inventaire(inventaire([a, b, c], ex), [lien('A0', 'B0', [[0, 0], [1, 1]]), lien('B0', 'C0', [[0, 0], [1, 1]])])
    assert {(r.sorties[0], r.nom) for r in res} == {('A0', 'H1'), ('B0', 'H1'), ('C0', 'H1'), ('B1', 'H2')}


def test_one_bretelle_per_link_and_the_links_are_listed_in_the_order_of_the_numbers():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    c = piste('11/29', 90.0, x=-600.0)
    ex = [sortie('A0', a, 0.0, 30.0), sortie('B0', b, 0.0, -30.0), sortie('B1', b, 400.0, 30.0), sortie('C0', c, 400.0, -30.0)]
    l_bc = lien('B1', 'C0', [[10, 10], [20, 20]])
    l_ab = lien('A0', 'B0', [[1, 1], [2, 2]])
    res, liens = reperes.reperes_et_liens(inventaire([a, b, c], ex), [l_bc, l_ab])
    assert [r.nom for r in res] == ['H1', 'H1', 'H2', 'H2']
    assert [(ac.nom, ac.sorties) for r in res for ac in r.acces] == [('H1', ['A0', 'B0']), ('H2', ['B1', 'C0'])]
    assert [(n, ln.a, ln.b) for n, ln in liens] == [('H1', 'A0', 'B0'), ('H2', 'B1', 'C0')]


def test_a_chain_of_two_links_gives_two_bretelles():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    c = piste('11/29', 90.0, x=-600.0)
    ex = [sortie('A0', a, 0.0, 30.0), sortie('B0', b, 0.0, -30.0), sortie('B1', b, 400.0, 30.0), sortie('C0', c, 400.0, -30.0)]
    res = reperes.reperes_de_inventaire(inventaire([a, b, c], ex), [lien('A0', 'B0', [[0, 0], [1, 1]]), lien('B0', 'C0', [[0, 0], [1, 1]])])
    assert sorted(tuple(ac.sorties) for r in res for ac in r.acces if ac.bretelle) == [('A0', 'B0'), ('B0', 'C0')]


def test_without_a_link_the_identifiers_are_the_junctions_and_each_keeps_its_own_access():
    a, b, ex = deux_pistes(2, 2)
    res = reperes.reperes_de_inventaire(inventaire([a, b], ex))
    assert [r.nom for r in res] == ['H1', 'H2', 'H3', 'H4'] and all(len(r.acces) == 1 and not r.acces[0].bretelle for r in res)


# ---------- R1247 : les liens, sur un revetement factice ----------
X_TOP, Z_LEFT = 700.0, -800.0


def revetement(rects):
    """Un masque de revetement a 1 m/px (x vers le haut, z vers la droite) : deux pistes de 45 m (cap 090, x = 0 et x = -300) et `rects` (x0, x1, z0, z1)."""
    m = np.zeros((1400, 1600), bool)
    for x0, x1, z0, z1 in [(-22.5, 22.5, -500, 500), (-322.5, -277.5, -500, 500)] + rects:
        m[int(X_TOP - x1):int(X_TOP - x0), int(z0 - Z_LEFT):int(z1 - Z_LEFT)] = True
    return m


def liens_de(rects, ex=None, postes=()):
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    ex = ex or [sortie('S1', a, 100.0, 25.5, axe=False), sortie('S2', b, 100.0, -25.5, axe=False)]
    inv = SimpleNamespace(doc={'sorties': ex}, rws=[a, b], ctx={'pav': revetement(rects), 'g': SimpleNamespace(x_top=X_TOP, z_left=Z_LEFT, mpp=1.0)})
    return [(ln.a, ln.b) for ln in reperes.liens_de_inventaire(inv, postes=postes)]


VOIE = (-278.0, -22.0, 90.0, 110.0)                  # une voie de 20 m qui relie les deux pistes
LIE = [('S1', 'S2')]


def test_one_taxiway_without_branch_links_its_two_junctions():
    assert liens_de([VOIE]) == LIE


def test_no_pavement_between_the_runways_no_link():
    assert liens_de([]) == []


def test_a_wide_side_branch_beyond_the_fillet_zone_is_a_branch_and_inside_it_is_not():
    assert liens_de([VOIE, (-150.0, -130.0, 100.0, 400.0)]) == []                       # a 125 m des bouches
    assert liens_de([VOIE, (-60.0, -40.0, 100.0, 400.0)]) == LIE                        # a 15 a 35 m de la bouche : un conge


def test_a_crossing_narrower_than_the_taxiway_is_not_a_branch_but_the_same_strip_on_one_side_is():
    assert liens_de([VOIE, (-154.0, -146.0, -300.0, 300.0)]) == LIE                     # 8 m des deux cotes : une route
    assert liens_de([VOIE, (-154.0, -146.0, 110.0, 300.0)]) == []                       # d'un cote seulement : un depart de voie


def test_a_crossing_as_wide_as_the_taxiway_is_a_junction_with_a_taxiway():
    assert liens_de([VOIE, (-160.0, -140.0, -300.0, 300.0)]) == []


APRON = (-200.0, -100.0, 20.0, 180.0)                 # une aire de 100 x 160 m que la voie traverse en son milieu (de chaque cote : 100 x 68 m)


def test_a_taxiway_that_crosses_an_apron_is_not_one_taxiway():
    assert liens_de([VOIE, APRON], postes=[(-150.0, 50.0)]) == []                       # un poste a son aire : c'est un parking
    assert liens_de([VOIE, APRON], postes=[(-150.0, 150.0)]) == []                      # ... de l'autre cote aussi


def test_a_holding_bay_without_stand_that_leads_nowhere_does_not_cut_the_link():
    assert liens_de([VOIE, APRON]) == LIE                                               # sans poste, a moins de 100 m de la voie : une aire d'attente
    assert liens_de([VOIE, (-200.0, -100.0, 20.0, 102.0)]) == LIE                       # un seul cote, la meme aire
    assert liens_de([VOIE, (-200.0, -100.0, 20.0, 102.0)], postes=[(-150.0, 50.0)]) == []


def test_an_area_that_goes_beyond_100_m_from_the_taxiway_is_not_a_holding_bay():
    assert liens_de([VOIE, (-200.0, -100.0, -60.0, 110.0)]) == []                       # 150 m de la voie : elle mene ailleurs
    assert liens_de([VOIE, (-200.0, -100.0, 8.0, 110.0)]) == LIE                        # 92 m : encore une aire d'attente (le revetement s'arrete a 100 m)


def test_an_area_that_leads_to_another_taxiway_is_not_a_holding_bay():
    assert liens_de([VOIE, (-200.0, -100.0, 20.0, 88.0), (-150.0, -130.0, -400.0, 20.0)]) == []       # une voie en part, loin au-dela de 100 m


def test_the_exit_without_pavement_within_reach_has_no_link():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    ex = [sortie('S1', a, 100.0, 25.5, axe=False), sortie('S2', b, 600.0, -25.5, axe=False)]       # S2 loin de toute voie
    assert liens_de([VOIE], ex) == []


def test_only_certain_and_rn5_only_exits_are_linked():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    ex = [sortie('S1', a, 100.0, 25.5, axe=False, statut='candidate'), sortie('S2', b, 100.0, -25.5, axe=False)]
    assert liens_de([VOIE], ex) == []


def test_two_exits_of_the_same_runway_are_never_linked():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    ex = [sortie('S1', a, 100.0, 25.5, axe=False), sortie('S2', a, 300.0, 25.5, axe=False)]
    assert liens_de([VOIE, (-278.0, -22.0, 290.0, 310.0)], ex) == []


def test_the_link_line_goes_from_one_mouth_to_the_other_along_the_taxiway():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    ex = [sortie('S1', a, 100.0, 25.5, axe=False), sortie('S2', b, 100.0, -25.5, axe=False)]
    inv = SimpleNamespace(doc={'sorties': ex}, rws=[a, b], ctx={'pav': revetement([VOIE]), 'g': SimpleNamespace(x_top=X_TOP, z_left=Z_LEFT, mpp=1.0)})
    ln = reperes.liens_de_inventaire(inv)[0]
    assert tuple(ln.chemin[0]) == (ex[0]['x'], ex[0]['z']) and tuple(ln.chemin[-1]) == (ex[1]['x'], ex[1]['z'])
    assert ln.largeur_m == pytest.approx(20.0, abs=1.0) and abs(ln.chemin[:, 1].mean() - 100.0) < 6.0
    assert reperes.liens_de_inventaire(inv)[0].chemin.tolist() == ln.chemin.tolist()                  # deterministe


def test_an_inventory_without_capture_context_has_no_link():
    a, b, ex = deux_pistes(2, 2)
    assert reperes.liens_de_inventaire(inventaire([a, b], ex)) == []


# ---------- les acces en trop : aire de retournement (AR3), doublon (DB4), sortie du jeu sans voie (RS2), liaisons faites a la main ----------
PAD = (-60.0, -22.5, 0.0, 200.0)                     # une aire de 38 m de profondeur collee a la piste 09/27, isolee des autres voies : sa propre composante


def avec_voies(rects, ex, contacts=None):
    """Un inventaire factice de deux pistes (09/27 et 10/28) sur le revetement de `revetement(rects)` ; `contacts` : {id: contact en m}."""
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    return SimpleNamespace(doc={'sorties': ex}, rws=[a, b], contacts=contacts or {},
                           ctx={'pav': revetement(rects), 'g': SimpleNamespace(x_top=X_TOP, z_left=Z_LEFT, mpp=1.0)})


def sortie_de(sid, nom, s, t, profondeur=None, **kw):
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    return dict(sortie(sid, a if nom == 'a' else b, s, t, axe=False, **kw), profondeur_m=profondeur)


def test_constants_of_the_inventory_rules():
    assert (reperes.AR3_CONTACT_M, reperes.AR3_PROFONDEUR_M, reperes.LIAISON_M, reperes.BOUCHE_M) == (150.0, 219.0, 30.0, 15.0)


def retraits(rects, ex, contacts, postes=()):
    return reperes.retraits_de_inventaire(avec_voies(rects, ex, contacts), postes)


def test_a_turn_around_pad_is_removed_and_a_taxiway_exit_is_not():
    ex = [sortie_de('S1', 'a', 100.0, 25.5, profondeur=80.0)]
    assert retraits([PAD], ex, {'S1': 200.0}) == [('S1', 'AR3')]
    assert retraits([PAD], ex, {'S1': 149.0}) == []                                      # le contact fait moins de 150 m
    assert retraits([PAD], ex, {'S1': 150.0}) == [('S1', 'AR3')]
    assert retraits([PAD], [sortie_de('S1', 'a', 100.0, 25.5, profondeur=219.0)], {'S1': 200.0}) == []        # la profondeur n'est pas de moins de 219 m
    assert retraits([PAD], [sortie_de('S1', 'a', 100.0, 25.5, profondeur=218.5)], {'S1': 200.0}) == [('S1', 'AR3')]
    assert retraits([PAD], [sortie_de('S1', 'a', 100.0, 25.5, profondeur=None)], {'S1': 200.0}) == []


def test_a_turn_around_pad_is_kept_with_a_stand_or_a_second_exit_on_its_pavement():
    ex = [sortie_de('S1', 'a', 100.0, 25.5, profondeur=80.0)]
    assert retraits([PAD], ex, {'S1': 200.0}, postes=[(-40.0, 100.0)]) == []             # un poste du jeu dans la composante
    assert retraits([PAD], ex, {'S1': 200.0}, postes=[(-40.0, 500.0)]) == [('S1', 'AR3')]        # un poste ailleurs : sans effet
    deux = ex + [sortie_de('S2', 'a', 150.0, 25.5, profondeur=80.0)]
    assert retraits([PAD], deux, {'S1': 200.0, 'S2': 10.0}) == []                         # une deuxieme sortie sur la meme composante


def test_a_rn5_only_exit_without_pavement_within_15_m_is_removed_and_with_pavement_it_is_not():
    ex = [sortie_de('S1', 'a', 600.0, 25.5, statut='rn5_seule')]
    assert retraits([VOIE], ex, {}) == [('S1', 'RS2')]
    assert retraits([VOIE, (-60.0, -22.5, 580.0, 620.0)], ex, {}) == []                  # une voie sous le point
    assert retraits([VOIE, (-60.0, -22.5, 600.0, 620.0)], ex, {}) == []                  # une voie a moins de 15 m
    assert retraits([VOIE, (-60.0, -22.5, 625.0, 640.0)], ex, {}) == [('S1', 'RS2')]     # a plus de 15 m
    assert retraits([VOIE], [sortie_de('S1', 'a', 600.0, 25.5)], {}) == []              # une sortie `certaine` sans voie reste telle quelle


def test_the_removals_are_computed_on_the_whole_inventory():
    ex = [sortie_de('S1', 'a', 100.0, 25.5, profondeur=80.0), sortie_de('S2', 'a', 150.0, 25.5, statut='rn5_seule')]
    assert retraits([PAD], ex, {'S1': 200.0}) == []                                       # S2 est sur la composante de S1 : S1 n'est pas seule


def test_removed_exits_keep_their_trace_and_the_log_says_why():
    inv = avec_voies([PAD], [sortie_de('S1', 'a', 100.0, 25.5, profondeur=80.0), sortie_de('S2', 'b', 600.0, -25.5, statut='rn5_seule')], {'S1': 200.0})
    lines = []
    reperes.retirer(inv, reperes.retraits_de_inventaire(inv), lines.append)
    assert lines == ['reperes : sortie S1 retiree (AR3)', 'reperes : sortie S2 retiree (RS2)']
    assert [s['statut'] for s in inv.doc['sorties']] == ['retiree_AR3', 'retiree_RS2'] and all(s['statut'] not in reperes.STATUTS for s in inv.doc['sorties'])


# RP1 : une sortie `rn5_seule` de 09/27 en (-40, 600), sur une voie, et une autre piste a `ecart` m d'elle
def contre_une_piste(ecart, bord_long=False, statut='rn5_seule', rects=((-60.0, -22.5, 540.0, 660.0),), **kw):
    """L'autre piste presente son bout (piste nord-sud, au sud du point) ou, avec `bord_long`, son bord long (piste est-ouest)."""
    ex = [dict(sortie_de('S1', 'a', 600.0, 40.0, statut=statut, **kw), x=-40.0, z=600.0)]
    inv = avec_voies(list(rects), ex)
    if bord_long:
        inv.rws[1] = piste('18/36', 90.0, x=-40.0 - ecart - 22.5, z=600.0, longueur=1000.0)
    else:
        inv.rws[1] = piste('18/36', 0.0, x=-40.0 - ecart - 500.0, z=600.0, longueur=1000.0)
    return inv


def test_a_rn5_only_exit_at_the_end_of_another_runway_is_removed_up_to_15_m_included():
    assert reperes.retraits_de_inventaire(contre_une_piste(3.0)) == [('S1', 'RP1')]
    assert reperes.retraits_de_inventaire(contre_une_piste(15.0)) == [('S1', 'RP1')]
    assert reperes.retraits_de_inventaire(contre_une_piste(15.5)) == []


def test_a_rn5_only_exit_against_the_long_side_of_another_runway_is_removed():
    assert reperes.retraits_de_inventaire(contre_une_piste(3.0, bord_long=True)) == [('S1', 'RP1')]


def test_the_rectangle_of_the_other_runway_is_the_measured_one():
    inv = contre_une_piste(20.0)
    inv.rws[1].s_ends = (-500.0, 517.0)                                                  # le bout mesure : a 3 m du point
    assert reperes.retraits_de_inventaire(inv) == [('S1', 'RP1')]
    inv = contre_une_piste(20.0, bord_long=True)
    inv.rws[1].e = {+1: 22.5, -1: 39.5}                                                  # le bord mesure du cote du point (t < 0) : a 3 m
    assert reperes.retraits_de_inventaire(inv) == [('S1', 'RP1')]


def test_a_certain_exit_against_another_runway_is_kept():
    assert reperes.retraits_de_inventaire(contre_une_piste(3.0, statut='certaine')) == []


def test_a_rn5_only_exit_far_from_any_other_runway_is_kept():
    assert retraits([VOIE, (-60.0, -22.5, 580.0, 620.0)], [sortie_de('S1', 'a', 600.0, 25.5, statut='rn5_seule')], {}) == []


def test_an_exit_has_one_reason_rs2_before_rp1_before_ar3():
    assert reperes.retraits_de_inventaire(contre_une_piste(3.0, rects=[PAD])) == [('S1', 'RS2')]        # aucun revetement a sa bouche
    inv = contre_une_piste(3.0, profondeur=80.0)
    inv.contacts = {'S1': 200.0}
    assert reperes.retraits_de_inventaire(inv) == [('S1', 'RP1')]                                      # aussi une aire de retournement


def test_an_exit_removed_at_a_runway_end_is_logged():
    inv, lines = contre_une_piste(3.0), []
    reperes.retirer(inv, reperes.retraits_de_inventaire(inv), lines.append)
    assert lines == ['reperes : sortie S1 retiree (RP1)'] and inv.doc['sorties'][0]['statut'] == 'retiree_RP1'


BRANCHE = (-150.0, -130.0, 100.0, 400.0)             # un embranchement large a 125 m des bouches : la voie n'est pas un lien (voir plus haut)


def liens_db4(rects, ex, postes=(), doublons=True, liaisons=()):
    inv = avec_voies(rects, ex)
    return [(ln.a, ln.b) for ln in reperes.liens_de_inventaire(inv, postes=postes, doublons=doublons, liaisons=liaisons)]


EX2 = [sortie_de('S1', 'a', 100.0, 25.5), sortie_de('S2', 'b', 100.0, -25.5)]


def test_the_two_only_exits_of_a_taxiway_between_two_runways_are_one_access_even_with_a_branch():
    assert liens_db4([VOIE, BRANCHE], EX2, doublons=False) == []                          # sans la regle : l'embranchement coupe le lien
    assert liens_db4([VOIE, BRANCHE], EX2) == LIE


def test_two_exits_are_not_joined_with_a_stand_or_a_third_exit_on_their_taxiways():
    assert liens_db4([VOIE, BRANCHE], EX2, postes=[(-150.0, 300.0)]) == []               # un poste a la composante
    assert liens_db4([VOIE, BRANCHE], EX2 + [sortie_de('S3', 'a', 112.0, 25.5)]) == []   # une troisieme sortie
    assert liens_db4([VOIE], EX2) == LIE                                                  # sans embranchement : un lien comme avant


def test_the_inventory_rules_leave_the_inventory_without_context_alone():
    a, b, ex = deux_pistes(2, 2)
    inv = inventaire([a, b], ex)
    assert reperes.retraits_de_inventaire(inv) == [] and reperes.liens_de_inventaire(inv, doublons=True) == []


# ---------- la liste de liaisons faites a la main ----------
def point(inv, sid, ecart=0.0):
    s = next(s for s in inv.doc['sorties'] if s['id'] == sid)
    return {'piste': s['piste'], 'x': s['x'] + ecart, 'z': s['z']}


def test_a_hand_made_link_joins_two_exits_that_no_rule_joins():
    inv = avec_voies([VOIE, BRANCHE] + [(-60.0, -22.5, 700.0, 740.0)], EX2 + [sortie_de('S3', 'a', 112.0, 25.5)])
    entrees = [{'a': point(inv, 'S1', 20.0), 'b': point(inv, 'S2', -25.0)}]               # a 20 m et 25 m des sorties
    paires = reperes.resoudre_liaisons(inv, entrees, 'Konya')
    assert paires == [('S1', 'S2')]
    assert [(ln.a, ln.b) for ln in reperes.liens_de_inventaire(inv, doublons=True)] == []
    assert [(ln.a, ln.b) for ln in reperes.liens_de_inventaire(inv, doublons=True, liaisons=paires)] == LIE


def test_a_hand_made_link_takes_the_nearest_exit_of_its_runway_within_30_m():
    inv = avec_voies([VOIE], [sortie_de('S1', 'a', 100.0, 25.5), sortie_de('S3', 'a', 112.0, 25.5), sortie_de('S2', 'b', 100.0, -25.5)])
    pt = {'piste': '09/27', 'x': inv.doc['sorties'][1]['x'], 'z': inv.doc['sorties'][1]['z'] + 1.0}
    assert reperes._sortie_de_liaison(inv, pt)['id'] == 'S3'
    assert reperes._sortie_de_liaison(inv, dict(pt, z=pt['z'] + 40.0)) is None            # a plus de 30 m
    assert reperes._sortie_de_liaison(inv, dict(pt, piste='10/28')) is None               # la piste compte


def test_a_link_whose_exit_is_missing_is_ignored_and_logged_and_changes_nothing(tmp_path, monkeypatch):
    rw = piste('09/27', 90.0)
    ex = [sortie('S1', rw, 100.0, 30.0), sortie('S2', rw, 900.0, 30.0)]
    loin = {'piste': '09/27', 'x': 5000.0, 'z': 5000.0}
    fichier = tmp_path / 'liaisons.json'
    fichier.write_text('[{"theatre": "Syria", "base": "Konya", "a": %s, "b": %s, "note": "test"}]' % (
        '{"piste": "09/27", "x": %s, "z": %s}' % (ex[0]['x'], ex[0]['z']), '{"piste": "09/27", "x": 5000.0, "z": 5000.0}'), encoding='utf-8')
    monkeypatch.setattr(reperes, 'LIAISONS_JSON', fichier)
    assert len(reperes.liaisons_de_base('Syria', 'Konya')) == 1 and reperes.liaisons_de_base('Syria', 'Paphos') == []
    monkeypatch.setattr(sorties, 'inventaire_base', lambda *a: inventaire([rw], ex))
    avec = []
    res = reperes.reperes_base(cfg_of(tmp_path), 'Syria', 'Konya', tmp_path, log=avec.append)
    monkeypatch.setattr(reperes, 'LIAISONS_JSON', tmp_path / 'absent.json')
    sans = []
    assert noms(res) == noms(reperes.reperes_base(cfg_of(tmp_path), 'Syria', 'Konya', tmp_path, log=sans.append))
    assert 'reperes : liaison Konya ignoree (sortie introuvable)' in avec and avec[-1] == sans[-1] == 'reperes : 2 jonctions, 2 identifiants (H1-H2)'
    assert [ln for ln in avec if ln not in sans] == ['reperes : liaison Konya ignoree (sortie introuvable)']
    assert reperes.resoudre_liaisons(inventaire([rw], ex), [{'a': loin, 'b': loin}], 'Konya', lambda m: None) == []


def reperes_de_voies(monkeypatch, tmp_path, rects, ex, contacts, postes=()):
    inv = avec_voies(rects, ex, contacts)
    monkeypatch.setattr(sorties, 'inventaire_base', lambda *a: inv)
    lines = []
    res = reperes.reperes_base(cfg_of(tmp_path), 'Syria', 'Konya', tmp_path, log=lines.append, postes=postes)
    return res, [ln for ln in lines if ln.startswith('reperes :')]


def test_the_marks_are_numbered_without_gap_after_a_removal(monkeypatch, tmp_path):
    ex = [sortie_de('S1', 'a', 100.0, 25.5, profondeur=80.0), sortie_de('S2', 'a', 600.0, 25.5, profondeur=219.5), sortie_de('S3', 'a', 900.0, 25.5, profondeur=219.5)]
    res, lines = reperes_de_voies(monkeypatch, tmp_path, [PAD, (-60.0, -22.5, 580.0, 620.0), (-60.0, -22.5, 880.0, 920.0)], ex, {'S1': 200.0})
    assert [(r.nom, r.sorties) for r in res] == [('H1', ['S2']), ('H2', ['S3'])]
    assert lines == ['reperes : sortie S1 retiree (AR3)', 'reperes : 2 jonctions, 2 identifiants (H1-H2)']


def test_two_marks_that_merge_move_the_following_ones_up(monkeypatch, tmp_path):
    ex = EX2 + [sortie_de('S3', 'a', 800.0, 25.5), sortie_de('S4', 'b', 900.0, -25.5)]
    res, lines = reperes_de_voies(monkeypatch, tmp_path, [VOIE, BRANCHE, (-60.0, -22.5, 780.0, 820.0), (-322.5, -290.0, 880.0, 920.0)], ex, {})
    assert [(r.nom, r.piste, r.sorties) for r in res] == [('H1', '09/27', ['S1']), ('H2', '09/27', ['S3']), ('H1', '10/28', ['S2']), ('H3', '10/28', ['S4'])]
    assert lines == ['reperes : 4 jonctions, 3 identifiants (H1-H3)', 'reperes : lien H1 S1-S2']
    assert sum(1 for r in res for a in r.acces if a.bretelle) == 1                       # un seul acces pour les deux sorties


def test_the_hand_made_list_has_beirut_and_only_beirut():
    liste = reperes.liaisons_de_base('Syria', 'Beirut')
    assert len(liste) == 1 and (liste[0]['a']['piste'], liste[0]['b']['piste']) == ('17L/35R', '21/03') and liste[0]['note']
    assert len(reperes.json.loads(reperes.LIAISONS_JSON.read_text(encoding='utf-8'))) == 1
