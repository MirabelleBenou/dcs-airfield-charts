"""Etiquettes de taxiways : seulement les entrees de piste (compose.runway_entries, compose.taxiway_labels), sur des donnees synthetiques.
Le monde est en metres, la page a 0,1 mm par metre : le cadre (10, 10, 100, 150) couvre 1 000 m x 1 500 m."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from render import compose
from render.svgdoc import Doc

FRAME = (10.0, 10.0, 100.0, 150.0)
CORNERS = ((0, 0, 1, 1), (0, 0, 1, 1))
S = 0.1                                   # mm par metre
X_END = 800.0
RW_Y, RW_W = 700.0, 45.0                  # piste est-ouest de x = 100 a x = 800 (700 m : toute jonction est a 400 m d'un bout), 45 m de large : bords en y = 677,5 et 722,5
EDGE_S = RW_Y - RW_W / 2                  # bord sud
JONCTION_S = EDGE_S - compose.JONCTION_M  # limite sud du rectangle elargi (y = 662,5)


class View:
    def pts(self, xz):
        return np.asarray(xz, float) * S + 10.0

    def pt(self, x, z):
        return (x * S + 10.0, z * S + 10.0)


def runway(y=RW_Y, width=RW_W, x0=100.0, x1=X_END):
    return SimpleNamespace(p0=(x0, y), p1=(x1, y), width=width)


def data_of(ways, runways):
    return SimpleNamespace(osm_ways=[{'ref': n, 'pts_xz': np.array(p, float), 'length': float(sum(math.dist(a, b) for a, b in zip(p, p[1:])))}
                                     for n, p in ways], runways=list(runways), osm_kept=sorted({n for n, _ in ways}))


def run(ways, runways, forbidden=()):
    doc, lines = Doc(), []
    placed, rects = compose.taxiway_labels(doc, data_of(ways, runways), View(), FRAME, CORNERS, list(forbidden), np.empty((0, 2)), lines.append)
    return doc, lines, placed


def texts(doc):
    layer = doc.layers.get('Taxiway labels', [])
    return [e.split('>')[1].split('<')[0] for e in layer if e.startswith('<text')]


def entries(ways, runways):
    return compose.runway_entries(data_of(ways, runways).osm_ways, runways)


def bretelle(x=500.0, y_end=690.0):
    return [(x, 500.0), (x, y_end)]            # arrive du sud et finit sur la piste


def test_constants_have_the_framed_values():
    assert (compose.JONCTION_M, compose.ENTREE_FUSION_M, compose.ENTREE_LONGUEUR_M) == (15.0, 80.0, 120.0)


def test_a_branch_touching_the_runway_gets_one_label_next_to_the_junction():
    doc, lines, placed = run([('A', bretelle())], [runway()])
    assert texts(doc) == ['A'] and set(placed) == {'A'} and not any('ERREUR' in m for m in lines)
    jx, jy = View().pt(500.0, JONCTION_S)
    cx, cy = placed['A']
    half_w = 2.5                                                  # demi-largeur de l'etiquette (mm), large
    assert math.hypot(cx - jx, cy - jy) <= compose.ENTREE_LONGUEUR_M * S + half_w
    assert 'etiquettes placees : 1/1' in lines and 'etiquettes sans entree de piste : 0' in lines


def test_the_label_line_is_the_part_outside_the_enlarged_rectangle_up_to_120_m():
    (key, nm, pts, length), = entries([('A', bretelle())], [runway()])[0]
    assert (key, nm) == ('A', 'A') and pts[0] == pytest.approx((500.0, JONCTION_S))      # la jonction, au bord du rectangle elargi
    assert length == pytest.approx(120.0) and pts[-1] == pytest.approx((500.0, JONCTION_S - 120.0))
    (_, _, short, short_len), = entries([('A', [(500.0, 600.0), (500.0, 690.0)])], [runway()])[0]
    assert short_len == pytest.approx(JONCTION_S - 600.0) and short[-1] == pytest.approx((500.0, 600.0))      # la voie finit avant 120 m


def test_a_parallel_taxiway_150_m_away_gets_no_label():
    par = [(200.0, EDGE_S - 150.0), (800.0, EDGE_S - 150.0)]
    ents, dropped = entries([('P', par)], [runway()])
    assert ents == [] and dropped == 1
    doc, lines, placed = run([('P', par)], [runway()])
    assert placed == {} and texts(doc) == [] and not any('ERREUR' in m for m in lines)
    assert 'etiquettes sans entree de piste : 1' in lines and 'etiquettes placees : 0/0' in lines


def u_shape(x0, x1, y_low=600.0):
    return [(x0, 690.0), (x0, y_low), (x1, y_low), (x1, 690.0)]       # touche la piste en x0 et en x1


def test_a_taxiway_touching_the_runway_twice_300_m_apart_is_labelled_once_per_runway():
    stats = {}
    ents = compose.runway_entries(data_of([('B', u_shape(300.0, 600.0))], [runway()]).osm_ways, [runway()], stats)[0]
    assert [e[0] for e in ents] == ['B'] and stats == {'bout': 2, 'sortie': 0, 'autre': 0, 'deja_pose': 1}
    doc, lines, placed = run([('B', u_shape(300.0, 600.0))], [runway()])
    assert texts(doc) == ['B'] and 'entrees ecartees (nom deja pose sur la piste) : 1' in lines and 'etiquettes placees : 1/1' in lines


def test_a_taxiway_touching_the_runway_twice_50_m_apart_gets_one_label():
    ents, _ = entries([('B', u_shape(300.0, 350.0))], [runway()])
    assert [e[0] for e in ents] == ['B']
    doc, lines, placed = run([('B', u_shape(300.0, 350.0))], [runway()])
    assert texts(doc) == ['B'] and set(placed) == {'B'}


def test_two_branches_of_the_same_name_80_m_apart_are_two_junctions_and_79_m_apart_one():
    def stats_of(x2):
        st = {}
        ways = data_of([('B', [(300.0, 600.0), (300.0, 690.0)]), ('B', [(x2, 600.0), (x2, 690.0)])], [runway()]).osm_ways
        assert len(compose.runway_entries(ways, [runway()], st)[0]) == 1
        return st
    assert stats_of(380.0)['deja_pose'] == 1 and stats_of(379.0)['deja_pose'] == 0      # 79 m : une seule jonction (fusion)


def test_a_taxiway_crossing_the_runway_gets_one_label_when_both_sides_are_less_than_80_m_apart():
    cross = [('C', [(500.0, 450.0), (500.0, 950.0)])]               # rectangle de 75 m (45 + 2 x 15) : les deux cotes a 75 m
    ents, _ = entries(cross, [runway()])
    assert len(ents) == 1
    doc, lines, placed = run(cross, [runway()])
    assert texts(doc) == ['C'] and len(placed) == 1


def test_a_taxiway_crossing_a_wide_runway_gets_one_label_per_side():
    cross = [('C', [(500.0, 450.0), (500.0, 950.0)])]               # rectangle de 100 m (70 + 2 x 15)
    wide = runway(width=70.0)
    stats = {}
    ents = compose.runway_entries(data_of(cross, [wide]).osm_ways, [wide], stats)[0]
    assert len(ents) == 1 and stats['deja_pose'] == 1 and stats['bout'] == 2          # deux jonctions, un nom une fois par piste
    assert ents[0][2][0][1] in (RW_Y - 35.0 - compose.JONCTION_M, RW_Y + 35.0 + compose.JONCTION_M)
    doc, lines, placed = run(cross, [wide])
    assert texts(doc) == ['C'] and len(placed) == 1


@pytest.mark.parametrize('gap, touches', [(14.0, True), (15.0, True), (16.0, False)])
def test_a_taxiway_ending_14_15_or_16_m_from_the_runway_edge(gap, touches):
    way = [('D', [(500.0, 450.0), (500.0, EDGE_S - gap)])]
    ents, dropped = entries(way, [runway()])
    assert (len(ents), dropped) == ((1, 0) if touches else (0, 1))
    doc, lines, placed = run(way, [runway()])
    assert texts(doc) == (['D'] if touches else []) and not any('ERREUR' in m for m in lines)


def test_beyond_the_runway_end_the_junction_is_15_m_past_the_end():
    along = lambda dx: [('E', [(X_END + dx, 300.0), (X_END + dx, RW_Y)])]         # arrive du sud, au niveau du bout est
    assert len(entries(along(0.0), [runway()])[0]) == 1
    far = [('E', [(X_END + 16.0, 300.0), (X_END + 16.0, 600.0)])]
    assert entries(far, [runway()])[0] == []
    past = [('E', [(X_END + 14.0, 500.0), (X_END + 14.0, 690.0)])]
    assert len(entries(past, [runway()])[0]) == 1


def test_a_name_joining_two_runways_has_one_entry_per_runway():
    two = [runway(), runway(y=400.0)]                              # deux pistes paralleles, 300 m plus au sud
    link = [('F', [(500.0, 400.0), (500.0, 700.0)])]                # une voie qui les rejoint toutes les deux
    ents, dropped = entries(link, two)
    assert dropped == 0 and len(ents) >= 2 and {e[1] for e in ents} == {'F'} and len({e[0] for e in ents}) == len(ents)
    doc, lines, placed = run(link, two)
    assert texts(doc).count('F') == len(placed) >= 2


def test_no_runway_no_label_and_no_error():
    doc, lines, placed = run([('A', bretelle()), ('B', u_shape(300.0, 600.0))], [])
    assert placed == {} and texts(doc) == [] and not any('ERREUR' in m for m in lines)
    assert 'etiquettes sans entree de piste : 2' in lines and 'etiquettes placees : 0/0' in lines
    assert any(m.startswith('noms de taxiways gardes') for m in lines)


def test_the_log_counts_the_names_without_entry_and_the_entries_placed():
    ways = [('A', bretelle()), ('B', u_shape(300.0, 600.0)), ('P', [(200.0, 300.0), (800.0, 300.0)]), ('Q', [(200.0, 250.0), (800.0, 250.0)])]
    doc, lines, placed = run(ways, [runway()])
    assert 'etiquettes sans entree de piste : 2' in lines and 'etiquettes placees : 2/2' in lines
    assert 'entrees ecartees (ni bout de piste ni sortie rapide) : 0' in lines and 'entrees ecartees (nom deja pose sur la piste) : 1' in lines
    assert not any('ERREUR' in m for m in lines) and sorted(texts(doc)) == ['A', 'B']


def test_an_entry_without_room_is_still_an_error():
    doc, lines, placed = run([('A', bretelle())], [runway()], forbidden=[(0.0, 0.0, 148.0, 210.0)])
    assert placed == {} and 'ERREUR etiquette de taxiway sans place : A' in lines and 'etiquettes placees : 0/1' in lines


# ---------- addendum : bouts de piste, sorties rapides, un nom une fois par piste ----------
LONG = SimpleNamespace(p0=(0.0, 0.0), p1=(3000.0, 0.0), width=45.0)             # piste de 3 000 m, sur l'axe x
LONG_EDGE = -(22.5 + compose.JONCTION_M)                                        # limite sud du rectangle elargi


def branch(x, angle_deg, name='T', length=100.0, y0=0.0):
    """Une voie qui arrive du sud en faisant `angle_deg` avec l'axe x et finit en (x ; 1 m dans le rectangle elargi de la piste en y0)."""
    a = math.radians(angle_deg)
    end = (x, y0 + LONG_EDGE + 1.0)
    return (name, [(end[0] - length * math.cos(a), end[1] - length * math.sin(a)), end])


def classes(ways, runways=(LONG,)):
    st = {}
    ents, _ = compose.runway_entries(data_of(ways, list(runways)).osm_ways, list(runways), st)
    return ents, st


def test_a_perpendicular_branch_in_the_middle_of_a_3000_m_runway_is_dropped():
    ents, st = classes([branch(1500.0, 90.0)])
    assert ents == [] and st == {'bout': 0, 'sortie': 0, 'autre': 1, 'deja_pose': 0}


@pytest.mark.parametrize('x, kept', [(390.0, True), (410.0, False), (2610.0, True), (2590.0, False), (-10.0, True), (3010.0, True), (-20.0, False)])
def test_a_perpendicular_branch_is_kept_within_400_m_of_an_end_or_beyond(x, kept):
    ents, st = classes([branch(x, 90.0)])
    assert (len(ents), st['bout']) == ((1, 1) if kept else (0, 0))


@pytest.mark.parametrize('angle, kept', [(30.0, True), (49.0, True), (51.0, False), (130.0, True), (129.0, False)])
def test_a_branch_in_the_middle_is_kept_when_it_leaves_at_50_degrees_or_less_either_way(angle, kept):
    ents, st = classes([branch(1500.0, angle)])
    assert len(ents) == (1 if kept else 0) and st['sortie'] == (1 if kept else 0) and st['bout'] == 0


def test_a_name_touching_the_runway_at_an_end_and_as_a_rapid_exit_is_labelled_once_at_the_end():
    exit_way = branch(1500.0, 30.0, 'T')
    end_way = branch(200.0, 90.0, 'T')
    ents, st = classes([exit_way, end_way])
    assert len(ents) == 1 and st == {'bout': 1, 'sortie': 1, 'autre': 0, 'deja_pose': 1}
    assert abs(ents[0][2][0][0] - 200.0) < 1.0                                    # l'entree gardee est celle du bout
    ents, _ = classes([end_way, exit_way])
    assert abs(ents[0][2][0][0] - 200.0) < 1.0


def test_the_same_name_on_two_runways_is_labelled_on_each():
    other = SimpleNamespace(p0=(0.0, 1000.0), p1=(3000.0, 1000.0), width=45.0)
    ents, st = classes([branch(200.0, 90.0), branch(200.0, 90.0, y0=1000.0)], (LONG, other))
    assert len(ents) == 2 and {e[1] for e in ents} == {'T'} and len({e[0] for e in ents}) == 2


def test_the_log_counts_the_discarded_entries():
    ways = [('T', [(1500.0, 100.0), (1500.0, 690.0)])]
    doc, lines, placed = run(ways, [runway(y=700.0, x0=0.0, x1=3000.0)])
    assert 'entrees ecartees (ni bout de piste ni sortie rapide) : 1' in lines
    assert 'entrees ecartees (nom deja pose sur la piste) : 0' in lines and not any('ERREUR' in m for m in lines) and placed == {}
