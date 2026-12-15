"""La fixture de session `analyse` (conftest.py) : une analyse calculee une fois, rendue en copie profonde, journal rejoue."""
from render import analysis


def _champs(data):
    return ([(r.p0, r.p1, r.length, r.width, r.surface) for r in data.runways],
            [(e.name, e.thr_elev_ft) for e in data.ends],
            [(p.name, p.x, p.z, p.kind) for p in data.parkings],
            data.airport_name, data.icao, data.elev_ft, data.heli_mode, data.taxiway_source, len(data.osm_kept))


def test_same_key_gives_distinct_equal_objects(analyse):
    a = analyse('Syria', 'Adana', 1985)
    b = analyse('Syria', 'Adana', 1985)
    assert a is not b and a.runways is not b.runways and a.parkings is not b.parkings and a.masks is not b.masks
    assert a.runways and a.ends and a.parkings
    assert _champs(a) == _champs(b)
    assert a.masks.keys() == b.masks.keys() and a.masks['pav'] is not b.masks['pav']
    assert all((a.masks[k] is None and b.masks[k] is None) or (a.masks[k].shape == b.masks[k].shape and (a.masks[k] == b.masks[k]).all()) for k in a.masks)
    assert analyse('Syria', 'Adana', 1985.0) is not analyse('Syria', 'Adana', 1985)           # 1985 et 1985.0 : la meme cle


def test_modifying_a_copy_leaves_the_others_untouched(analyse):
    a = analyse('Syria', 'Adana', 1985)
    ref = _champs(analyse('Syria', 'Adana', 1985))
    n_rings = len(a.pav_rings)
    a.runways[0].width = -1.0
    a.runways.clear()
    a.parkings.clear()
    a.ends[0].thr_elev_ft = 123456
    a.masks['pav'][:] = False
    a.pav_rings.clear()
    b = analyse('Syria', 'Adana', 1985)
    assert _champs(b) == ref and b.masks['pav'].any() and len(b.pav_rings) == n_rings
    pages_1 = analyse.rendu('Syria', 'Adana', 1985)
    pages_1[1][0].svg = ''
    pages_1[0].parkings.clear()
    data, pages = analyse.rendu('Syria', 'Adana', 1985)
    assert pages[0].svg and data.parkings and data is not pages_1[0] and pages is not pages_1[1]


def test_log_is_replayed_identically_in_order(analyse, work):
    direct = []
    analysis.analyze(work, 'Syria', 'Adana', 1985, log=direct.append)
    first, second, silent = [], [], []
    analyse('Syria', 'Adana', 1985, log=first.append)
    analyse('Syria', 'Adana', 1985, log=second.append)
    analyse('Syria', 'Adana', 1985, log=lambda *a: silent.append(a))
    assert direct and first == direct and second == direct and len(silent) == len(direct)


def test_shared_analysis_equals_a_direct_call(analyse, work):
    assert _champs(analyse('Syria', 'Adana', 1985)) == _champs(analysis.analyze(work, 'Syria', 'Adana', 1985, log=lambda *a: None))


def test_different_keys_are_different_entries(analyse):
    assert analyse('Syria', 'Adana', 1985).base == 'Adana' and analyse('Syria', 'Konya', 1985).base == 'Konya'
