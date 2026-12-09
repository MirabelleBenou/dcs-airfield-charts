"""Reperes H1, H2... aux jonctions voie-piste (render/reperes.py) : la regle sur un inventaire factice, puis sur les echantillons
(DCS_CHARTS_SAMPLES) ; leur place sur la 10-9 et leur absence de la 10-8 et des bases qui ont des noms."""
import math
import re
from types import SimpleNamespace

import numpy as np
import pytest

from render import analysis, compose, reperes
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


# ---------- P5 : la ligne de l'etiquette ----------
def test_the_perpendicular_line_of_a_group_without_axis_goes_away_from_the_runway_on_its_side():
    rw = piste('09/27', 90.0)                                    # cap est : la droite du cap est le sud (x decroit), la gauche le nord
    for t, sens in ((40.0, -1.0), (-40.0, 1.0)):
        r = reperes.reperes_de_inventaire(inventaire([rw], [sortie('S1', rw, 100.0, t, statut='rn5_seule', axe=False)]))[0]
        assert r.ligne_source == 'perpendiculaire' and r.ligne.shape == (2, 2)
        x0, z0 = rw.to_xz(100.0, t)
        assert tuple(r.ligne[0]) == (x0, z0)
        assert r.ligne[1][0] - x0 == pytest.approx(sens * 120.0, abs=1e-6) and r.ligne[1][1] - z0 == pytest.approx(0.0, abs=1e-6)


def test_the_perpendicular_line_starts_at_the_first_exit_of_the_group():
    rw = piste('09/27', 90.0)
    ex = [sortie('S1', rw, 100.0, 40.0, statut='rn5_seule', axe=False), sortie('S2', rw, 150.0, -40.0, statut='rn5_seule', axe=False)]
    r = reperes.reperes_de_inventaire(inventaire([rw], ex))[0]
    assert r.sorties == ['S1', 'S2'] and tuple(r.ligne[0]) == rw.to_xz(100.0, 40.0)


def test_the_axis_line_is_the_longest_axis_of_the_group_oriented_from_the_runway_and_cut_at_120_m():
    rw = piste('09/27', 90.0)
    court = sortie('S1', rw, 100.0, 30.0)                        # axe de 100 m
    long_ = sortie('S2', rw, 150.0, -30.0)
    long_['axe'] = [list(rw.to_xz(150.0, -30.0 - 10.0 * k)) for k in range(21)][::-1]     # 200 m, donne du bout lointain vers la piste
    r = reperes.reperes_de_inventaire(inventaire([rw], [court, long_]))[0]
    assert r.ligne_source == 'axe'
    assert tuple(r.ligne[0]) == pytest.approx(rw.to_xz(150.0, -230.0 + 200.0)) and abs(rw.to_st(*r.ligne[0])[1]) < abs(rw.to_st(*r.ligne[-1])[1])
    assert sum(math.dist(a, b) for a, b in zip(r.ligne[:-1], r.ligne[1:])) == pytest.approx(120.0)


def test_a_short_axis_is_kept_whole_and_a_tie_keeps_the_first_exit():
    rw = piste('09/27', 90.0)
    a, b = sortie('S1', rw, 100.0, 30.0), sortie('S2', rw, 150.0, 30.0)
    a['axe'] = [[-30.0, 100.0], [-130.0, 100.0]]                 # deux axes de 100 m exactement
    b['axe'] = [[-30.0, 150.0], [-130.0, 150.0]]
    r = reperes.reperes_de_inventaire(inventaire([rw], [a, b]))[0]
    assert r.ligne.tolist() == [[-30.0, 100.0], [-130.0, 100.0]]


def test_a_group_with_a_rn5_only_exit_and_an_axis_uses_the_axis():
    rw = piste('09/27', 90.0)
    r = reperes.reperes_de_inventaire(inventaire([rw], [sortie('S1', rw, 100.0, 30.0, statut='rn5_seule', axe=False), sortie('S2', rw, 120.0, -30.0)]))[0]
    assert r.ligne_source == 'axe' and tuple(r.ligne[0]) == rw.to_xz(120.0, -30.0)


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


# ---------- la 10-9 pose les reperes, la 10-8 non ----------
FRAME = (10.0, 10.0, 100.0, 150.0)
CORNERS = ((0, 0, 1, 1), (0, 0, 1, 1))


class View:
    def pts(self, xz):
        return np.asarray(xz, float) * 0.1 + 10.0

    def pt(self, x, z):
        return (x * 0.1 + 10.0, z * 0.1 + 10.0)


def fake_page_data(marks):
    rw = SimpleNamespace(p0=(100.0, 700.0), p1=(800.0, 700.0), width=45.0)
    return SimpleNamespace(osm_ways=[], osm_kept=[], runways=[rw], reperes=marks)


def mark(nom, x):
    return reperes.Repere(nom, '09/27', ['S1'], ['S'], x, 650.0, np.array([[x, 650.0], [x, 530.0]]), 'axe')


def labels(doc):
    return [e.split('>')[1].split('<')[0] for e in doc.layers.get('Taxiway labels', []) if e.startswith('<text')]


def test_the_marks_are_placed_as_runway_entries_only_when_asked():
    marks = [mark('H1', 300.0), mark('H10', 500.0), mark('H2', 700.0)]
    d9, lines = Doc(), []
    placed, rects = compose.taxiway_labels(d9, fake_page_data(marks), View(), FRAME, CORNERS, [], np.empty((0, 2)), lines.append, avec_reperes=True)
    assert sorted(placed) == ['H1', 'H10', 'H2'] and labels(d9) == ['H1', 'H2', 'H10'] and 'etiquettes placees : 3/3' in lines
    d8, lines8 = Doc(), []
    placed8, rects8 = compose.taxiway_labels(d8, fake_page_data(marks), View(), FRAME, CORNERS, [], np.empty((0, 2)), lines8.append)
    assert placed8 == {} and labels(d8) == [] and rects8 == [] and 'etiquettes placees' not in ' '.join(lines8)


def test_only_the_marks_that_carry_a_label_are_placed_one_label_per_identifier():
    m1, m2 = mark('H1', 300.0), mark('H1', 500.0)
    m2.etiquette = False
    placed, _ = compose.taxiway_labels(Doc(), fake_page_data([m1, m2, mark('H2', 700.0)]), View(), FRAME, CORNERS, [], np.empty((0, 2)), [].append, avec_reperes=True)
    assert sorted(placed) == ['H1', 'H2']


def test_a_mark_without_room_is_the_label_without_place_error():
    marks = [mark('H1', 300.0)]
    lines = []
    full = [(0.0, 0.0, 200.0, 200.0)]                              # toute la page est interdite
    compose.taxiway_labels(Doc(), fake_page_data(marks), View(), FRAME, CORNERS, full, np.empty((0, 2)), lines.append, avec_reperes=True)
    assert f'{compose.LOG_ERROR_LABEL} : H1' in lines


def test_data_without_marks_draws_as_before():
    data = fake_page_data([])
    d, lines = Doc(), []
    assert compose.taxiway_labels(d, data, View(), FRAME, CORNERS, [], np.empty((0, 2)), lines.append, avec_reperes=True) == ({}, [])
    assert lines == ['noms de taxiways gardes : []'] and not d.layers.get('Taxiway labels')


def test_chart_data_has_an_empty_marks_list_by_default():
    f = analysis.ChartData.__dataclass_fields__['reperes']
    assert f.default_factory() == []


# ---------- sur les echantillons ----------
EXPECTED = {                                       # une ligne par jonction : le nom est celui de l'identifiant (attendus_2 : R1247)
    'Konya': [
        ('H1', '01L/19R', 'S10+S1', 'E+O', 341727.58, -283685.00),
        ('H2', '01L/19R', 'S2+S11', 'E+O', 342511.29, -283388.72),
        ('H3', '01L/19R', 'S3', 'O', 342851.41, -283290.88),
        ('H4', '01L/19R', 'S12+S4', 'E+O', 343021.74, -283195.75),
        ('H5', '01L/19R', 'S5', 'O', 343162.37, -283173.33),
        ('H6', '01L/19R', 'S6', 'O', 343369.09, -283095.18),
        ('H7', '01L/19R', 'S13+S7', 'E+O', 343608.35, -282973.99),
        ('H8', '01L/19R', 'S15+S8', 'E+O', 344129.92, -282776.81),
        ('H9', '01L/19R', 'S16+S9', 'E+O', 344864.44, -282499.14),
        ('H1', '01R/19L', 'S17+S23', 'E+O', 341666.42, -283481.40),
        ('H2', '01R/19L', 'S18+S24', 'E+O', 342438.43, -283189.63),
        ('H4', '01R/19L', 'S19+S25', 'E+O', 342946.78, -282997.51),
        ('H7', '01R/19L', 'S26+S20', 'E+O', 343532.61, -282776.10),
        ('H8', '01R/19L', 'S21+S27', 'E+O', 344055.48, -282578.48),
        ('H10', '01R/19L', 'S22+S28', 'E+O', 344762.38, -282311.33),
    ],
    'Ramat_David': [
        ('H1', '09/27', 'S7+S1', 'N+S', -259129.78, -77004.65),
        ('H2', '09/27', 'S2', 'N', -259098.59, -76758.84),
        ('H3', '09/27', 'S8+S3', 'N+S', -259114.11, -76326.34),
        ('H4', '09/27', 'S9+S4', 'N+S', -259095.24, -75509.21),
        ('H5', '09/27', 'S5+S10', 'N+S', -259089.49, -75260.09),
        ('H6', '09/27', 'S11+S6', 'N+S', -259070.61, -74442.65),
        ('H7', '11/29', 'S12', 'N', -259442.06, -77119.41),
        ('H3', '11/29', 'S13', 'N', -259653.49, -76547.82),
        ('H8', '11/29', 'S15', 'N', -260262.43, -74901.65),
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
LIENS = {'Konya': [('S10', 'S17'), ('S11', 'S18'), ('S12', 'S19'), ('S13', 'S20'), ('S15', 'S21')],
         'Ramat_David': [('S8', 'S13')],                 # S5-S18 : un carrefour de voies larges avant la piste (ADDENDUM_3)
         'Paphos': []}
IDENTIFIANTS = {'Konya': 10, 'Ramat_David': 12, 'Paphos': 5}


def close(a, b):
    return abs(a - b) <= 0.01


def check(base, res):
    exp = EXPECTED[base]
    assert len(res) == len(exp)
    for r, (nom, piste_, sorties_, cotes, x, z) in zip(res, exp):
        assert (r.nom, r.piste, '+'.join(r.sorties), '+'.join(r.cotes)) == (nom, piste_, sorties_, cotes)
        assert close(r.x, x) and close(r.z, z), nom
        assert r.ligne_source in ('axe', 'perpendiculaire', 'voie partagee') and len(r.ligne) >= 2


@pytest.fixture(scope='module')
def sample_marks(work):
    out = {}
    for base in EXPECTED:
        lines = []
        out[base] = (reperes.reperes_base(work, 'Syria', base, work.work_dir / 'out' / 'syria' / base, log=lines.append), lines)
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
    assert sum(r.etiquette for r in marks) == IDENTIFIANTS[base]                                              # une etiquette par identifiant
    assert [r.ligne_source for r in marks if r.etiquette].count('voie partagee') == len(LIENS[base])             # ici chaque lien est un identifiant


def test_a_linked_identifier_is_labelled_once_on_its_shared_taxiway(sample_marks):
    marks = sample_marks['Konya'][0]
    carriers = [r for r in marks if r.nom == 'H2']
    assert [r.etiquette for r in carriers] == [True, False] and carriers[0].ligne_source == 'voie partagee'
    ligne = carriers[0].ligne
    assert math.dist(ligne[0], (carriers[0].x, carriers[0].z)) < 80.0 and 100.0 < sum(math.dist(a, b) for a, b in zip(ligne[:-1], ligne[1:])) < 250.0


def test_the_links_of_the_samples_are_not_made_by_proximity_alone(sample_marks):
    """Konya S16-S22 (une voie qui traverse une aire de stationnement) et Ramat_David S5-S18 (un carrefour de voies larges) ne sont pas lies."""
    for base, pair in (('Konya', 'S16-S22'), ('Ramat_David', 'S5-S18')):
        assert not any(ln.endswith(pair) for ln in sample_marks[base][1])


@pytest.fixture
def no_names_page(fresh_work):
    """Konya sans releve du jeu : l'analyse, ses lignes de journal et les pages."""
    lines = []
    data = analysis.analyze(fresh_work, 'Syria', 'Konya', 1985, log=lines.append)
    return data, lines


def test_without_a_game_file_the_analysis_carries_the_marks_and_the_10_9_labels_them(no_names_page):
    data, lines = no_names_page
    assert data.taxiway_source == 'aucun' and data.osm_ways == [] and len(data.reperes) == 15 and len({m.nom for m in data.reperes}) == 10
    assert [ln for ln in lines if ln.startswith('reperes :')][:2] == ['reperes : 15 jonctions, 10 identifiants (H1-H10)', 'reperes : lien H1 S10-S17']
    log = []
    p1 = compose.build_pages(data, log=log.append)[0]
    p2 = compose.build_pages(data, log=lambda *a: None)[0]
    assert p1.id == '10-9' and p1.svg == p2.svg                                   # deux passes : identiques a l'octet
    layer = re.search(r'inkscape:label="Taxiway labels"[^>]*>(.*?)\n</g>', p1.svg, re.S).group(1)
    assert sorted(LAYER_TEXT.findall(layer), key=lambda t: int(t[1:])) == [f'H{i}' for i in range(1, 11)]
    assert sorted(p1.info['labels']) == sorted(f'H{i}' for i in range(1, 11))
    assert not any(compose.LOG_ERROR_LABEL in ln for ln in log) and 'etiquettes placees : 10/10' in log


def test_with_a_game_file_there_are_no_marks_and_the_log_says_so(work):
    lines = []
    data = analysis.analyze(work, 'Syria', 'Konya', 1985, log=lines.append)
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
    assert all(r.sur_axe and r.ligne_source == 'perpendiculaire' for r in res) and len(res) == 2
    assert [r.ligne[1][0] - r.ligne[0][0] for r in res] == pytest.approx([-120.0, -120.0])      # le cote droit du cap est


def test_the_right_side_log_line_is_written_per_mark(tmp_path, monkeypatch):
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


def test_one_label_per_identifier_on_the_first_link_of_the_lowest_numbers():
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    c = piste('11/29', 90.0, x=-600.0)
    ex = [sortie('A0', a, 0.0, 30.0), sortie('B0', b, 0.0, -30.0), sortie('B1', b, 400.0, 30.0), sortie('C0', c, 400.0, -30.0)]
    l_bc = lien('B1', 'C0', [[10, 10], [20, 20]])
    l_ab = lien('A0', 'B0', [[1, 1], [2, 2]])
    res, liens = reperes.reperes_et_liens(inventaire([a, b, c], ex), [l_bc, l_ab])
    assert [r.nom for r in res] == ['H1', 'H1', 'H2', 'H2'] and [r.etiquette for r in res] == [True, False, True, False]
    assert res[0].ligne.tolist() == [[1.0, 1.0], [2.0, 2.0]] and res[0].ligne_source == 'voie partagee'      # de la jonction la plus basse a l'autre
    assert res[2].ligne.tolist() == [[10.0, 10.0], [20.0, 20.0]]
    assert [(n, ln.a, ln.b) for n, ln in liens] == [('H1', 'A0', 'B0'), ('H2', 'B1', 'C0')]


def test_the_shared_line_is_read_from_the_lowest_junction_whichever_way_the_link_was_found():
    a, b, ex = deux_pistes(1, 1)
    res = reperes.reperes_de_inventaire(inventaire([a, b], ex), [lien('B0', 'A0', [[5, 5], [6, 6], [7, 7]])])
    assert [r.nom for r in res] == ['H1', 'H1'] and res[0].ligne.tolist() == [[7.0, 7.0], [6.0, 6.0], [5.0, 5.0]]


def test_without_a_link_the_identifiers_are_the_junctions_and_each_keeps_its_own_line():
    a, b, ex = deux_pistes(2, 2)
    res = reperes.reperes_de_inventaire(inventaire([a, b], ex))
    assert [r.nom for r in res] == ['H1', 'H2', 'H3', 'H4'] and all(r.etiquette for r in res)


# ---------- R1247 : les liens, sur un revetement factice ----------
X_TOP, Z_LEFT = 700.0, -800.0


def revetement(rects):
    """Un masque de revetement a 1 m/px (x vers le haut, z vers la droite) : deux pistes de 45 m (cap 090, x = 0 et x = -300) et `rects` (x0, x1, z0, z1)."""
    m = np.zeros((1400, 1600), bool)
    for x0, x1, z0, z1 in [(-22.5, 22.5, -500, 500), (-322.5, -277.5, -500, 500)] + rects:
        m[int(X_TOP - x1):int(X_TOP - x0), int(z0 - Z_LEFT):int(z1 - Z_LEFT)] = True
    return m


def liens_de(rects, ex=None):
    a, b = piste('09/27', 90.0, x=0.0), piste('10/28', 90.0, x=-300.0)
    ex = ex or [sortie('S1', a, 100.0, 25.5, axe=False), sortie('S2', b, 100.0, -25.5, axe=False)]
    inv = SimpleNamespace(doc={'sorties': ex}, rws=[a, b], ctx={'pav': revetement(rects), 'g': SimpleNamespace(x_top=X_TOP, z_left=Z_LEFT, mpp=1.0)})
    return [(ln.a, ln.b) for ln in reperes.liens_de_inventaire(inv)]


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


def test_a_taxiway_that_crosses_an_apron_is_not_one_taxiway():
    assert liens_de([VOIE, (-200.0, -100.0, 20.0, 180.0)]) == []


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
