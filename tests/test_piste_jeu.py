"""Lot sochi-adler-piste : quand la bande detectee contredit la piste du jeu, le rendu prend la piste du jeu.
Tests purs de `runways.game_overrides` : ni rendu, ni echantillon."""
import math

from render import runways
from render.runways import Runway

REFS = [('06', '24')]


def det(length, width, ref=0, center=(100.0, 200.0), ang=0.9, n_blocks=3):
    """Piste detectee synthetique : `length` x `width`, centre `center`, direction `ang` (rad)."""
    d = (math.cos(ang), math.sin(ang))
    h = length / 2
    return Runway((center[0] - d[0] * h, center[1] - d[1] * h), (center[0] + d[0] * h, center[1] + d[1] * h), float(width),
                  n_blocks, d, ref, True, 'revetement', 1200.0, length)


def game(length, width, name='6', x=-5000.0, z=3000.0, course=-1.0):
    return {'Name': name, 'course': course, 'length': float(length), 'width': float(width), 'x': x, 'z': z}


def test_sochi_replaced_by_game_runway():
    r = det(1534, 139)
    gr = game(2952, 60)
    out = runways.game_overrides([r], [gr], REFS)
    assert len(out) == 1 and out[0] is not r
    n = out[0]
    c = gr['course']
    d = (math.cos(c), -math.sin(c))
    h = gr['length'] / 2
    assert math.dist(n.p0, (gr['x'] - d[0] * h, gr['z'] - d[1] * h)) < 0.01
    assert math.dist(n.p1, (gr['x'] + d[0] * h, gr['z'] + d[1] * h)) < 0.01
    assert n.width == 60 and abs(n.length - 2952) < 0.01
    assert n.ends_mode == 'jeu' and n.surface == 'dur' and n.marked is True
    assert n.ref == 0 and n.n_blocks == r.n_blocks
    assert n.bars_len is None and n.pave_len == 2952
    assert n.axis_dir == d


def test_log_line():
    msgs = []
    runways.game_overrides([det(1534, 139)], [game(2952, 60)], REFS, lambda m: msgs.append(m))
    assert msgs == ['piste pydcs 06/24 : contredit le jeu (detectee 1534 x 139 m, jeu 2952 x 60 m) -> piste du jeu']


def _kept(r, gr, refs=REFS):
    msgs = []
    out = runways.game_overrides([r], [gr] if gr is not None else [], refs, lambda m: msgs.append(m))
    assert out == [r] and out[0] is r and msgs == []


def test_kept_bremerhaven_like():            # rL 0,62, rl 0,85 : plus court mais pas plus large
    _kept(det(0.62 * 2000, 0.85 * 45), game(2000, 45))


def test_kept_buchel_like():                 # rL 1,04, rl 2,11 : plus large mais pas plus court
    _kept(det(1.04 * 2400, 2.11 * 45), game(2400, 45))


def test_kept_just_inside_thresholds():      # rL 0,79 mais rl 1,49 ; et rL 0,81 avec rl 2,0 ; et rL 0,5 avec rl 1,5 pile
    _kept(det(0.79 * 2000, 1.49 * 50), game(2000, 50))
    _kept(det(0.81 * 2000, 2.0 * 50), game(2000, 50))
    _kept(det(0.50 * 2000, 1.5 * 50), game(2000, 50))
    _kept(det(0.80 * 2000, 3.0 * 50), game(2000, 50))


def test_replaced_just_beyond_thresholds():
    out = runways.game_overrides([det(0.79 * 2000, 1.51 * 50)], [game(2000, 50)], REFS)
    assert out[0].ends_mode == 'jeu'


def test_kept_without_declared_entry():
    _kept(det(1534, 139), None)


def test_kept_declared_other_name():         # l'entree declaree ne designe pas la piste 06/24
    _kept(det(1534, 139), game(2952, 60, name='9'))


def test_kept_two_entries_same_name():
    r = det(1534, 139)
    out = runways.game_overrides([r], [game(2952, 60), game(2900, 60, x=0.0)], REFS)
    assert out == [r] and out[0] is r


def test_kept_without_ref():
    _kept(det(1534, 139, ref=None), game(2952, 60))


def test_two_runways_only_one_triggers():
    refs = [('06', '24'), ('10', '28')]
    a, b = det(1534, 139, ref=0), det(2000, 45, ref=1, center=(900.0, 50.0), ang=1.2)
    ga, gb = game(2952, 60, name='6'), game(2000, 45, name='10', x=900.0, z=50.0, course=-1.2)
    msgs = []
    out = runways.game_overrides([a, b], [gb, ga], refs, lambda m: msgs.append(m))
    assert out[0].ends_mode == 'jeu' and out[0].ref == 0
    assert out[1] is b
    assert len(msgs) == 1 and msgs[0].startswith('piste pydcs 06/24 : contredit le jeu')


def test_order_and_empty():
    assert runways.game_overrides([], [game(2952, 60)], REFS) == []
    a, b = det(1534, 139, ref=0), det(2000, 45, ref=1)
    out = runways.game_overrides([b, a], [game(2952, 60)], [('06', '24'), ('10', '28')])
    assert [r.ref for r in out] == [1, 0]


def test_sochi_with_the_game_data_file():
    """Avec la vraie entree de Sochi-Adler (render/data/game/Caucasus.json) : la bande detectee de 1 534 x 139 m est remplacee
    par la piste que declare le jeu (une seule entree, nommee 6 pour 06/24)."""
    from render import dcsdata
    entry = dcsdata.declared_runways('Caucasus', 'Sochi_Adler', 'Sochi-Adler')
    assert [gr['Name'] for gr in entry if runways.matching_refs(gr['Name'], REFS) == [0]] == ['6']
    gr = [g for g in entry if g['Name'] == '6'][0]
    out = runways.game_overrides([det(1534, 139)], entry, REFS)
    assert out[0].ends_mode == 'jeu'
    assert abs(out[0].length - gr['length']) < 0.01 and out[0].width == gr['width']
    assert math.dist(out[0].center, (gr['x'], gr['z'])) < 0.01
