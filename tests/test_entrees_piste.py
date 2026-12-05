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
RW_Y, RW_W = 700.0, 45.0                  # piste est-ouest de x = 100 a x = 900, 45 m de large : bords en y = 677,5 et 722,5
EDGE_S = RW_Y - RW_W / 2                  # bord sud
JONCTION_S = EDGE_S - compose.JONCTION_M  # limite sud du rectangle elargi (y = 662,5)


class View:
    def pts(self, xz):
        return np.asarray(xz, float) * S + 10.0

    def pt(self, x, z):
        return (x * S + 10.0, z * S + 10.0)


def runway(y=RW_Y, width=RW_W, x0=100.0, x1=900.0):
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


def test_a_taxiway_touching_the_runway_twice_300_m_apart_gets_two_labels_with_the_same_text():
    ents, _ = entries([('B', u_shape(300.0, 600.0))], [runway()])
    assert [e[0] for e in ents] == ['B#1', 'B#2'] and {e[1] for e in ents} == {'B'}
    doc, lines, placed = run([('B', u_shape(300.0, 600.0))], [runway()])
    assert texts(doc) == ['B', 'B'] and len(placed) == 2 and 'etiquettes placees : 2/2' in lines


def test_a_taxiway_touching_the_runway_twice_50_m_apart_gets_one_label():
    ents, _ = entries([('B', u_shape(300.0, 350.0))], [runway()])
    assert [e[0] for e in ents] == ['B']
    doc, lines, placed = run([('B', u_shape(300.0, 350.0))], [runway()])
    assert texts(doc) == ['B'] and set(placed) == {'B'}


def test_two_branches_of_the_same_name_80_m_apart_are_two_entries_and_79_m_apart_one():
    two = [('B', [(300.0, 600.0), (300.0, 690.0)]), ('B', [(380.0, 600.0), (380.0, 690.0)])]
    assert len(entries(two, [runway()])[0]) == 2
    one = [('B', [(300.0, 600.0), (300.0, 690.0)]), ('B', [(379.0, 600.0), (379.0, 690.0)])]
    assert len(entries(one, [runway()])[0]) == 1


def test_a_taxiway_crossing_the_runway_gets_one_label_when_both_sides_are_less_than_80_m_apart():
    cross = [('C', [(500.0, 450.0), (500.0, 950.0)])]               # rectangle de 75 m (45 + 2 x 15) : les deux cotes a 75 m
    ents, _ = entries(cross, [runway()])
    assert len(ents) == 1
    doc, lines, placed = run(cross, [runway()])
    assert texts(doc) == ['C'] and len(placed) == 1


def test_a_taxiway_crossing_a_wide_runway_gets_one_label_per_side():
    cross = [('C', [(500.0, 450.0), (500.0, 950.0)])]               # rectangle de 100 m (70 + 2 x 15)
    wide = runway(width=70.0)
    ents, _ = entries(cross, [wide])
    assert len(ents) == 2
    ys = sorted(e[2][0][1] for e in ents)
    assert ys == pytest.approx([RW_Y - 35.0 - compose.JONCTION_M, RW_Y + 35.0 + compose.JONCTION_M])
    doc, lines, placed = run(cross, [wide])
    assert texts(doc) == ['C', 'C'] and len(placed) == 2


@pytest.mark.parametrize('gap, touches', [(14.0, True), (15.0, True), (16.0, False)])
def test_a_taxiway_ending_14_15_or_16_m_from_the_runway_edge(gap, touches):
    way = [('D', [(500.0, 450.0), (500.0, EDGE_S - gap)])]
    ents, dropped = entries(way, [runway()])
    assert (len(ents), dropped) == ((1, 0) if touches else (0, 1))
    doc, lines, placed = run(way, [runway()])
    assert texts(doc) == (['D'] if touches else []) and not any('ERREUR' in m for m in lines)


def test_beyond_the_runway_end_the_junction_is_15_m_past_the_end():
    along = lambda dx: [('E', [(900.0 + dx, 300.0), (900.0 + dx, RW_Y)])]         # arrive du sud, au niveau du bout est
    assert len(entries(along(0.0), [runway()])[0]) == 1
    far = [('E', [(900.0 + 16.0, 300.0), (900.0 + 16.0, 600.0)])]
    assert entries(far, [runway()])[0] == []
    past = [('E', [(900.0 + 14.0, 500.0), (900.0 + 14.0, 690.0)])]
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
    assert any(m.startswith('taxiways OSM gardes') for m in lines)


def test_the_log_counts_the_names_without_entry_and_the_entries_placed():
    ways = [('A', bretelle()), ('B', u_shape(300.0, 600.0)), ('P', [(200.0, 300.0), (800.0, 300.0)]), ('Q', [(200.0, 250.0), (800.0, 250.0)])]
    doc, lines, placed = run(ways, [runway()])
    assert 'etiquettes sans entree de piste : 2' in lines and 'etiquettes placees : 3/3' in lines
    assert not any('ERREUR' in m for m in lines) and sorted(texts(doc)) == ['A', 'B', 'B']


def test_an_entry_without_room_is_still_an_error():
    doc, lines, placed = run([('A', bretelle())], [runway()], forbidden=[(0.0, 0.0, 148.0, 210.0)])
    assert placed == {} and 'ERREUR etiquette de taxiway sans place : A' in lines and 'etiquettes placees : 0/1' in lines
