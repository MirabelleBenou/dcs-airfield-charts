"""Piste restee introuvable, cherchee sur l'axe que donne le jeu (`runways.runways_from_game_axis`). Masques, bandes et base
fabriques : ni mosaique de DCS, ni echantillon. Repere : x vers le nord, z vers l'est ; les pistes d'essai vont vers l'est."""
import json
import math
from types import SimpleNamespace as NS

import numpy as np
import pytest
from PIL import Image

from render import analysis, dcsdata, gamedata, georef, naming, runways

G = georef.Georef(x_top=300.0, z_left=-1000.0, mpp=1.0, width=2000, height=600)
REFS = [('09L', '27R'), ('09R', '27L')]
EAST = -math.pi / 2                 # `course` du jeu d'une bande orientee vers l'est (cap grille = -course)
NORTH_X, SOUTH_X = 100.0, -100.0
LENGTH, WIDTH = 1500.0, 45.0


def band(x, z=0.0, length=LENGTH, name='9'):
    return {'Name': name, 'course': EAST, 'length': length, 'width': WIDTH, 'x': x, 'z': z}


def _fill(mask, x0, x1, z0, z1):
    (r1, c0), (r0, c1) = G.xz_to_rc(x0, z0), G.xz_to_rc(x1, z1)
    mask[int(round(r0)):int(round(r1)), int(round(c0)):int(round(c1))] = True


def scene(*paved, length=LENGTH):
    """Masques (revetement, marquage) d'une piste de `length` m centree en z = 0 a chaque abscisse `paved` : revetement, et a
    chaque bout quatre bandes de seuil de 40 x 6 m."""
    pav, clear = np.zeros((G.height, G.width), bool), np.zeros((G.height, G.width), bool)
    half = length / 2
    for x in paved:
        _fill(pav, x - WIDTH / 2, x + WIDTH / 2, -half, half)
        for z0 in (-half + 10, half - 50):
            for v in (-21.0, -9.0, 3.0, 15.0):
                _fill(clear, x + v, x + v + 6, z0, z0 + 40)
    return pav, clear


def found_on(x, ref):
    return runways.Runway((x, -740.0), (x, 740.0), WIDTH, 8, (0.0, 1.0), ref)


def complete(rws, bands, pav, clear, refs=REFS):
    log = []
    return runways.runways_from_game_axis(rws, bands, refs, pav, G, clear, log.append), log


# ---------- la bande manquante ----------
@pytest.mark.parametrize('missing_x, present_x, present_ref', [
    (NORTH_X, SOUTH_X, 0),          # la piste vue au sud a pris la reference du nord : il reste celle du sud
    (SOUTH_X, NORTH_X, 1),          # et inversement
])
def test_the_missing_parallel_is_found_by_its_position(missing_x, present_x, present_ref):
    pav, clear = scene(NORTH_X, SOUTH_X)
    present = found_on(present_x, present_ref)
    out, log = complete([present], [band(SOUTH_X), band(NORTH_X)], pav, clear)
    assert len(out) == 2 and out[0] is present
    new = out[1]
    assert new.ref == 1 - present_ref
    assert new.center == pytest.approx((missing_x, 0.0), abs=3.0)
    assert new.ends_mode == 'barres' and new.length == pytest.approx(1492.0, abs=10.0)
    assert new.n_blocks == 8 and new.marked and new.surface == 'dur'
    assert log == [f'piste pydcs {"/".join(REFS[new.ref])} : ajoutee depuis l\'axe du jeu, extremites barres, '
                   f'longueur {new.length:.0f} m, blocs 8']
    approaches = [('09L', 90.0), ('27R', 270.0), ('09R', 90.0), ('27L', 270.0)]
    hints = [[a for a in approaches if a[0] in REFS[r.ref]] for r in out]
    names = naming.name_ends([(r.p0, r.p1) for r in out], approaches, hints)
    by_name = {n: r.center[0] for r, ends in zip(out, names) for n, _ in ends}
    assert by_name['09L'] == pytest.approx(NORTH_X, abs=3.0) and by_name['27R'] == pytest.approx(NORTH_X, abs=3.0)
    assert by_name['09R'] == pytest.approx(SOUTH_X, abs=3.0) and by_name['27L'] == pytest.approx(SOUTH_X, abs=3.0)


# ---------- rien ----------
def test_a_band_without_pavement_is_left_and_nothing_changes():
    pav, clear = scene(SOUTH_X)
    present = found_on(SOUTH_X, 0)
    out, log = complete([present], [band(SOUTH_X), band(NORTH_X)], pav, clear)
    assert out == [present] and out[0] is present and log == []


@pytest.mark.parametrize('share, added', [(0.65, 0), (0.75, 1)])
def test_the_share_of_the_axis_on_the_pavement_must_reach_70_percent(share, added):
    pav, clear = np.zeros((G.height, G.width), bool), np.zeros((G.height, G.width), bool)
    _fill(pav, -WIDTH / 2, WIDTH / 2, -LENGTH / 2, -LENGTH / 2 + share * LENGTH)
    out, _ = complete([], [band(0.0)], pav, clear)
    assert len(out) == added


def test_no_free_reference_gives_nothing():
    pav, clear = scene(NORTH_X, SOUTH_X)
    present = found_on(SOUTH_X, 0)
    out, log = complete([present], [band(NORTH_X)], pav, clear, refs=REFS[:1])
    assert out == [present] and log == []


def test_a_free_reference_with_other_numbers_gives_nothing():
    pav, clear = scene(NORTH_X)
    out, log = complete([], [band(NORTH_X)], pav, clear, refs=[('18', '36')])
    assert out == [] and log == []


def test_a_band_shorter_than_100_m_is_not_searched():
    pav, clear = scene(NORTH_X)
    out, _ = complete([], [band(NORTH_X, length=99.0)], pav, clear)
    assert out == []


# ---------- deux bandes sur un meme axe ----------
def test_two_bands_on_one_axis_give_one_runway():
    pav, clear = scene(NORTH_X)
    refs = [('09', '27'), ('09', '27')]                       # une seconde reference reste libre : seul l'axe arrete
    out, log = complete([], [band(NORTH_X, z=450.0, length=600.0), band(NORTH_X, z=-300.0, length=900.0)], pav, clear, refs)
    assert len(out) == 1 and len(log) == 1
    assert out[0].ref == 0 and out[0].length == pytest.approx(1492.0, abs=10.0)


# ---------- dans `analyze` : quand l'etape tourne ----------
class Stop(Exception):
    pass


def _run_analyze(tmp_path, monkeypatch, theatre, detected_refs, added_ref=1):
    """`analyze` sur une base fabriquee, la detection et l'etape remplacees par des temoins, arret juste apres les pistes.
    Retourne (appels dans l'ordre, segments des pistes)."""
    folder = tmp_path / 'out' / theatre.lower() / 'Essai'
    folder.mkdir(parents=True)
    Image.new('RGB', (64, 64)).save(folder / 'mosaic.png')
    (folder / 'base.json').write_text(json.dumps({'georef_version': 2, 'm_per_px': 1.0, 'mosaic_px': [64, 64],
                                                  'mosaic_coverage_m': {'x_min': -32, 'x_max': 32, 'z_min': -32, 'z_max': 32}}))
    approaches = [dcsdata.Approach(n, h) for n, h in (('09L', 90.0), ('27R', 270.0), ('09R', 90.0), ('27L', 270.0))]
    facts = dcsdata.AirportFacts(1, 'Essai', 0.0, 0.0, {}, approaches, [],
                                 [(approaches[0], approaches[1]), (approaches[2], approaches[3])])
    calls, segments = [], []

    def temoin(name, result):
        def f(*a, **k):
            calls.append(name)
            return result(*a)
        return f

    def stop(pav, g, segs, *a):
        segments.extend(segs)
        raise Stop

    monkeypatch.setattr(analysis, 'load_rn4_points', lambda *a: np.array([[0.0, 0.0, 0.0]]))
    monkeypatch.setattr(dcsdata, 'load_terrain', lambda t: NS(airports={}))
    monkeypatch.setattr(dcsdata, 'match_airport', lambda *a: object())
    monkeypatch.setattr(dcsdata, 'airport_facts', lambda ap: facts)
    monkeypatch.setattr(dcsdata, 'find_beacons_lua', lambda folder: folder)
    monkeypatch.setattr(dcsdata, 'parse_beacons_lua', lambda path: {})
    monkeypatch.setattr(dcsdata, 'declared_runways', lambda *a: [band(0.0)])
    monkeypatch.setattr(analysis.vector, 'recognise_colours', lambda *a: 'reference')
    monkeypatch.setattr(analysis.vector, 'airfield_pavement', stop)
    monkeypatch.setattr(runways, 'detect_runways', temoin('detect', lambda *a: [found_on(0.0, i) for i in detected_refs]))
    monkeypatch.setattr(runways, 'runways_from_game_axis', temoin('axe', lambda rws, *a: rws + [found_on(100.0, added_ref)]))
    monkeypatch.setattr(runways, 'runways_from_declared', temoin('herbe', lambda *a: [found_on(0.0, 0)]))
    monkeypatch.setattr(runways, 'game_overrides', temoin('jeu', lambda rws, *a: rws))
    with pytest.raises(Stop):
        analysis.analyze(NS(work_dir=tmp_path, terrains=tmp_path), theatre, 'Essai', 1985, log=lambda *a: None)
    return calls, segments


@pytest.mark.parametrize('theatre', ['Syria', 'GermanyColdWar', 'Caucasus'])
def test_the_step_does_not_run_on_the_three_published_theatres(tmp_path, monkeypatch, theatre):
    assert not gamedata.marked_runways_first(theatre)
    calls, segments = _run_analyze(tmp_path, monkeypatch, theatre, [0])
    assert calls == ['detect', 'jeu'] and len(segments) == 1


def test_the_step_runs_before_the_game_overrides_when_a_reference_has_no_runway(tmp_path, monkeypatch):
    calls, segments = _run_analyze(tmp_path, monkeypatch, 'Nevada', [0])
    assert calls == ['detect', 'axe', 'jeu'] and len(segments) == 2


def test_the_step_runs_before_the_grass_strip_when_no_runway_is_detected(tmp_path, monkeypatch):
    calls, segments = _run_analyze(tmp_path, monkeypatch, 'Nevada', [])
    assert calls == ['detect', 'detect', 'axe', 'jeu'] and len(segments) == 1


def test_the_step_does_not_run_when_every_reference_has_its_runway(tmp_path, monkeypatch):
    calls, _ = _run_analyze(tmp_path, monkeypatch, 'Nevada', [0, 1])
    assert calls == ['detect', 'jeu']
