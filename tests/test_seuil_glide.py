"""Altitude du seuil d'un ILS sans point de roulage a 1 000 m : l'antenne de glide que choisit la page d'approche
(`analysis.threshold_from_glide`). Tests purs, sans rendu ; le seul echantillon lu est le beacons.lua de Syria."""
from types import SimpleNamespace

import pytest

from render import analysis, approach, dcsdata

F = 109.5e6
RW = SimpleNamespace(p0=(0.0, 0.0), p1=(3000.0, 0.0))        # piste de 3 000 m le long de +x, premiere moitie : 0 a 1 500 m


def end(thr=None, name='24'):
    return analysis.End(name, 0.0, 0.0, (0.0, 0.0), 0, thr, 'ILS')


def ants(*cands, callsign='IAMN'):
    return {'24': {'callsign': callsign, 'freq_hz': F, 'loc': (3500.0, 0.0), 'gs_candidates': list(cands)}}


def run(e, a):
    msgs = []
    analysis.threshold_from_glide([e], a, [RW], log=msgs.append)
    return msgs


def test_beacons_lua_gives_the_glide_altitude_of_iamn(samples):
    p = samples / 'dcs_install' / 'Mods' / 'terrains' / 'Syria' / 'beacons.lua'
    gs = [b for b in dcsdata.parse_beacons_lua(p).values() if b.type == 'ILS_GLIDESLOPE' and b.callsign == 'IAMN']
    assert [b.y for b in gs] == [pytest.approx(751.314472)]
    assert round(gs[0].y * analysis.FT) == 2465


def test_beacon_y_defaults_to_zero_for_positional_construction():
    assert dcsdata.Beacon('b', 'ILS_GLIDESLOPE', 'X', F, None, 1.0, 2.0, 3.0).y == 0.0


def test_threshold_without_elevation_takes_the_glide_altitude():
    e = end()
    msgs = run(e, ants((300.0, 20.0, F, 751.314472)))
    assert e.thr_elev_ft == 2465
    assert msgs == ["altitude du seuil 24 prise à l'antenne de glide IAMN (300 m du seuil ; aucun point de roulage à 1000 m)"]


def test_kept_as_is_when_the_threshold_has_an_elevation_no_ils_or_the_glide_is_out_of_the_first_half():
    e = end(thr=1969)                                   # point de roulage a 1 000 m ou moins : repli .rn4, glide ignore
    assert run(e, ants((300.0, 20.0, F, 751.0))) == [] and e.thr_elev_ft == 1969
    e = end()                                           # aucun ILS rattache
    assert run(e, {}) == [] and e.thr_elev_ft is None
    e = end()                                           # glide a 2 000 m : au-dela de L / 2
    assert run(e, ants((2000.0, 20.0, F, 751.0))) == [] and e.thr_elev_ft is None
    e = end()                                           # glide avant le seuil
    assert run(e, ants((-50.0, 20.0, F, 751.0))) == [] and e.thr_elev_ft is None
    e = end()                                           # aucun candidat
    assert run(e, ants()) == [] and e.thr_elev_ft is None


def test_two_candidates_take_the_one_pick_glide_chooses():
    near_axis, far_axis = (800.0, 5.0, F, 100.0), (400.0, 60.0, F, 500.0)
    for cands in ((far_axis, near_axis), (near_axis, far_axis)):
        e = end()
        run(e, ants(*cands))
        chosen = approach.pick_glide(end(), list(cands), 3000.0)[0]
        assert chosen == near_axis
        assert e.thr_elev_ft == round(near_axis[3] * analysis.FT)
