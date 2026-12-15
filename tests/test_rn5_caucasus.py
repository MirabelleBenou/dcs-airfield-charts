"""Vocabulaire de Caucasus dans le graphe des voies : piste 'vpp', noeuds de bretelle stand_vpp_through / marking_l_*,
intersections marking_*. Graphes synthetiques ; aucun echantillon requis, aucun compte de Caucasus fige."""
import pytest

import rn5
import signcapture as sc


def mk(nodes, segs):
    """nodes : [(type, x, z)] ; segs : [(largeur, noeud a, noeud b, [(x, z), ...])]. Retourne un Rn5."""
    ports = {i: [] for i in range(len(nodes))}
    for sid, (_, a, b, _) in enumerate(segs):
        ports[a].append(sid)
        ports[b].append(sid)
    types = tuple(dict.fromkeys(t for t, _, _ in nodes))
    widths = tuple(dict.fromkeys(w for w, _, _, _ in segs))
    ns = tuple(rn5.Node(i, types.index(t), t, tuple(ports[i]), float(x), float(z), '') for i, (t, x, z) in enumerate(nodes))
    ss = tuple(rn5.Segment(i, widths.index(w), w, a, 0, b, 0, tuple((float(x), 0.0, float(z)) for x, z in pts))
               for i, (w, a, b, pts) in enumerate(segs))
    return rn5.Rn5('synth', widths, types, ss, ns)


def seg(width):
    return rn5.Segment(0, 0, width, 0, 0, 1, 0, ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0)))


@pytest.mark.parametrize('width, expected', [
    ('vpp', True), ('runway_45m', True), ('runway', True),
    ('vpp_x', False), ('markingforbigair', False), ('marking_type2', False), ('taxiway_15m', False)])
def test_is_runway(width, expected):
    assert seg(width).is_runway is expected


def graphe_bretelle(type_noeud):
    """Piste vpp (noeuds 0 et 1) ; un noeud de type donne en son milieu (2) joint la piste et une voie vers le noeud 3."""
    nodes = [('rwy_point_takeoff_landing', 0, 0), ('rwy_point_takeoff_landing', 1000, 0), (type_noeud, 500, 0), ('taxiway_end', 500, 100)]
    segs = [('vpp', 0, 2, [(0, 0), (500, 0)]), ('vpp', 2, 1, [(500, 0), (1000, 0)]), ('marking_type2', 2, 3, [(500, 0), (500, 100)])]
    return sc.Graph(mk(nodes, segs))


@pytest.mark.parametrize('type_noeud, nombre', [
    ('stand_vpp_through', 1), ('marking_l_left', 1), ('marking_l_right', 1),
    ('stand_vpp_no_outlet', 0), ('stand_vpp_no_landing', 0), ('stand_vpp_no_takeoff', 0), ('marking_y', 0)])
def test_bretelles_caucasus(type_noeud, nombre):
    g = graphe_bretelle(type_noeud)
    assert len(sc.bretelles(g)) == nombre


def test_bretelles_vocabulaire_existant_inchange():
    assert len(sc.bretelles(graphe_bretelle('runway_taxiway_t'))) == 1
    for t in ('rwy_point_takeoff_landing', 'rwy_point_takeoff', 'rwy_point_landing', 'rwy_point_no_outlet'):
        assert len(sc.bretelles(graphe_bretelle(t))) == (1 if t == 'rwy_point_takeoff_landing' else 0)


@pytest.mark.parametrize('type_noeud, laterale', [
    ('marking_l_right', True), ('marking_l_left', True), ('runway_taxiway_t', True), ('stand_vpp_through', False)])
def test_laterale(type_noeud, laterale):
    g = graphe_bretelle(type_noeud)
    brs = sc.bretelles(g)
    brets, _ = sc.summarize(g, [], brs, [])
    assert [b['laterale'] for b in brets] == [laterale]


def graphe_intersection(type_noeud):
    """Un noeud (2) a trois branches de 100 m de voie marking_type2, loin de la piste."""
    nodes = [('taxiway_end', 0, 0), ('taxiway_end', 1000, 0), (type_noeud, 500, 300),
             ('taxiway_end', 400, 300), ('taxiway_end', 600, 300), ('taxiway_end', 500, 400)]
    segs = [('vpp', 0, 1, [(0, 0), (1000, 0)]),
            ('marking_type2', 2, 3, [(500, 300), (400, 300)]), ('marking_type2', 2, 4, [(500, 300), (600, 300)]),
            ('marking_type2', 2, 5, [(500, 300), (500, 400)])]
    return sc.Graph(mk(nodes, segs))


@pytest.mark.parametrize('type_noeud, intersection', [
    ('marking_t', True), ('marking_cross', True), ('marking_x', True), ('taxiway_t', True), ('marking_y', False)])
def test_intersections(type_noeud, intersection):
    g = graphe_intersection(type_noeud)
    _, _, _, inter, _ = sc.plan_base(g.r)
    assert (2 in inter) is intersection


def test_intersection_types_tuple():
    assert isinstance(sc.INTERSECTION_TYPES, tuple)
    assert 'marking_y' not in sc.INTERSECTION_TYPES
