"""zone_base (capture/f10capture.py) : la zone capturee d'une base aerienne couvre aussi les bouts de piste du jeu.
Sans DCS : GAME_DATA_DIR est remplace par un dossier de test, la capture est simulee comme dans test_capture_marge.py."""
import json
import math
import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from render import f10import


@pytest.fixture(scope='module')
def f10():
    return f10import.load()


def _ext(cx=0.0, cz=0.0, half=500.0):
    return {'x_min': cx - half, 'x_max': cx + half, 'z_min': cz - half, 'z_max': cz + half,
            'center': [cx, cz], 'size_m': [2 * half, 2 * half], 'y_max': 10.0, 'n_points': 10}


def _rwy(x, z, length, course=0.0, name='09'):
    return {'name': name, 'x': x, 'z': z, 'course': course, 'length': length, 'width': 50}


def _af(aid, name, x, z, runways):
    return {'id': aid, 'name': name, 'x': x, 'z': z, 'runway_geometry': runways}


@pytest.fixture
def game(f10, tmp_path, monkeypatch):
    d = tmp_path / 'game'
    d.mkdir()
    monkeypatch.setattr(f10, 'GAME_DATA_DIR', d)

    def write(airdromes, theatre='T'):
        (d / f'{theatre}.json').write_text(json.dumps({'format': 'dcs-airfields-v1', 'theatre': theatre,
                                                       'airdromes': airdromes}), encoding='utf-8')
    return write


def test_constants(f10):
    assert f10.PISTES_APPARIEMENT_MAX_M == 4000.0
    assert f10.GAME_DATA_DIR == Path(f10.__file__).resolve().parent.parent / 'render' / 'data' / 'game'
    assert (f10.GAME_DATA_DIR / 'Syria.json').is_file()


def test_runway_end_outside_widens_zone_to_end_plus_margin(f10, game):
    # cap = -course : course 0 -> piste selon x ; bouts x = +-1500 ; z = 0
    game([_af(1, 'Base', 0, 0, [_rwy(0, 0, 3000)])])
    ext = _ext()
    zone, info = f10.zone_base('T', ext)
    assert zone == {'x_min': -1500 - 400.0, 'x_max': 1500 + 400.0, 'z_min': -900.0, 'z_max': 900.0}
    assert info == {'airdrome': 'Base', 'id': 1, 'distance_m': 0.0, 'runways': ['09'], 'widened': True}
    assert zone == {**f10.zone_of(ext), 'x_min': -1900.0, 'x_max': 1900.0}


def test_runway_end_with_a_heading(f10, game):
    course = math.radians(-30.0)                     # h = -course = 30 deg
    game([_af(1, 'Base', 0, 0, [_rwy(100, 200, 4000, course)])])
    zone, info = f10.zone_base('T', _ext())
    h = -course
    ends = [(100 + s * 2000 * math.cos(h), 200 + s * 2000 * math.sin(h)) for s in (-1, 1)]
    assert zone['x_min'] == pytest.approx(min(-900.0, min(e[0] for e in ends) - 400))
    assert zone['x_max'] == pytest.approx(max(900.0, max(e[0] for e in ends) + 400))
    assert zone['z_min'] == pytest.approx(min(-900.0, min(e[1] for e in ends) - 400))
    assert zone['z_max'] == pytest.approx(max(900.0, max(e[1] for e in ends) + 400))
    assert info['widened'] is True


def test_runway_inside_zone_leaves_it_unchanged(f10, game):
    game([_af(1, 'Base', 0, 0, [_rwy(0, 0, 800)])])
    ext = _ext()
    zone, info = f10.zone_base('T', ext)
    assert zone == f10.zone_of(ext)
    assert info['widened'] is False and info['runways'] == ['09']


def test_zone_never_shrinks(f10, game):
    game([_af(1, 'Base', 0, 0, [_rwy(0, 0, 10)])])
    ext = _ext()
    assert f10.zone_base('T', ext)[0] == f10.zone_of(ext)


def test_every_runway_counts(f10, game):
    game([_af(1, 'Base', 0, 0, [_rwy(0, 0, 3000, 0.0, '09'), _rwy(0, 0, 4000, math.pi / 2, '18')])])
    zone, info = f10.zone_base('T', _ext())
    assert zone['x_max'] == 1900.0 and zone['z_max'] == pytest.approx(2400.0) and zone['z_min'] == pytest.approx(-2400.0)
    assert info['runways'] == ['09', '18']


def test_theatre_without_file(f10, game):
    game([_af(1, 'Base', 0, 0, [_rwy(0, 0, 3000)])], theatre='Other')
    ext = _ext()
    assert f10.zone_base('T', ext) == (f10.zone_of(ext), None)


def test_game_file_found_without_regard_to_case(f10, game):
    game([_af(1, 'Base', 0, 0, [_rwy(0, 0, 3000)])], theatre='GermanyColdWar')
    zone, info = f10.zone_base('germanycoldwar', _ext())
    assert info['airdrome'] == 'Base' and info['widened'] is True
    ext = _ext()
    assert f10.zone_base('Other', ext) == (f10.zone_of(ext), None)


def test_airdrome_beyond_4000_m(f10, game):
    ext = _ext()
    game([_af(1, 'Far', 4000.1, 0, [_rwy(4000.1, 0, 3000)])])
    assert f10.zone_base('T', ext) == (f10.zone_of(ext), None)
    game([_af(1, 'Edge', 4000.0, 0, [_rwy(4000.0, 0, 100)])])
    assert f10.zone_base('T', ext)[1]['airdrome'] == 'Edge'          # 4000 m exactement : retenu


def test_no_candidate(f10, game):
    ext = _ext()
    game([_af(1, 'NoRunway', 0, 0, [])])
    assert f10.zone_base('T', ext) == (f10.zone_of(ext), None)
    game([])
    assert f10.zone_base('T', ext) == (f10.zone_of(ext), None)


def test_airdromes_without_geometry_are_not_candidates(f10, game):
    game([_af(1, 'Closest', 0, 0, []), _af(2, 'Next', 900, 0, [_rwy(900, 0, 100)])])
    zone, info = f10.zone_base('T', _ext())
    assert info['id'] == 2 and info['distance_m'] == 900.0


def test_nearest_airdrome_wins_and_tie_goes_to_smallest_id(f10, game):
    game([_af(9, 'B', 0, 300, [_rwy(0, 300, 100)]), _af(4, 'A', 300, 0, [_rwy(300, 0, 100)]),
          _af(2, 'Far', 0, 1000, [_rwy(0, 1000, 100)])])
    assert f10.zone_base('T', _ext())[1]['id'] == 4
    game([_af(9, 'B', 0, 300, [_rwy(0, 300, 100)]), _af(4, 'A', 0, -300, [_rwy(0, -300, 100)])])
    assert f10.zone_base('T', _ext())[1]['id'] == 4
    game([_af(4, 'A', 0, -300, [_rwy(0, -300, 100)]), _af(3, 'C', 0, 300, [_rwy(0, 300, 100)])])
    assert f10.zone_base('T', _ext())[1]['id'] == 3


def test_distance_is_rounded_to_a_tenth(f10, game):
    game([_af(1, 'Base', 0.123, 0, [_rwy(0, 0, 100)])])
    assert f10.zone_base('T', _ext())[1]['distance_m'] == 0.1
    game([_af(1, 'Base', 3.0, 4.04, [_rwy(0, 0, 100)])])
    assert f10.zone_base('T', _ext())[1]['distance_m'] == 5.0


def test_margin_1500(f10, game):
    game([_af(1, 'Base', 0, 0, [_rwy(0, 0, 3000)])])
    ext = _ext()
    zone, info = f10.zone_base('T', ext, 1500.0)
    assert zone == {'x_min': -3000.0, 'x_max': 3000.0, 'z_min': -2000.0, 'z_max': 2000.0}
    assert info['widened'] is True
    assert f10.zone_base('T', ext, 1500.0)[0] != f10.zone_of(ext, 1500.0)
    game([_af(1, 'Base', 0, 0, [_rwy(0, 0, 1000)])])
    zone, info = f10.zone_base('T', ext, 1500.0)
    assert zone == f10.zone_of(ext, 1500.0) and info['widened'] is False


def test_zone_of_is_untouched(f10):
    ext = _ext()
    assert f10.MARGIN_ZONE_M == 400.0
    assert f10.zone_of(ext) == {'x_min': -900.0, 'x_max': 900.0, 'z_min': -900.0, 'z_max': 900.0}


# ---------- capture simulee ----------
def _rn4_bytes(n=400):
    pts = []
    for i in range(n):
        pts += [343000.0 + i * 3.0, 1038.5 + (i % 3) * 0.1, -283000.0 + i * 2.0]
    return struct.pack('<' + 'd' * len(pts), *pts)


@pytest.fixture
def fake_capture(f10, tmp_path, monkeypatch):
    terrains = tmp_path / 'terrains'
    d = terrains / 'Fake' / 'AirfieldsTaxiways'
    d.mkdir(parents=True)
    (d / 'Zeta.rn4').write_bytes(_rn4_bytes())
    work = tmp_path / 'work'
    monkeypatch.setattr(f10, 'CFG', SimpleNamespace(terrains=terrains, work_dir=work))

    def calibrate(zone, alt, mpp_pred, odir, label, prog=None, calme_s=None):
        Path(odir).mkdir(parents=True, exist_ok=True)
        (Path(odir) / 'calib.json').write_text('{}', encoding='utf-8')
        return {'measures': [mpp_pred] * 6, 'mean': mpp_pred, 'max_spread_rel': 0.0, 'dev_vs_predicted_rel': 0.0,
                'align_deg_max': 0.0, 'peaks': [], 'detail': {}}

    def mosaic(tiles, fw, fh, odir, mpp):
        (Path(odir) / 'mosaic.png').write_bytes(b'png')
        return 10, 10, max(t['x'] for t in tiles) + fh / 2, min(t['z'] for t in tiles) - fw / 2

    monkeypatch.setattr(f10, 'calibrate', calibrate)
    monkeypatch.setattr(f10, 'move_and_stabilize',
                        lambda x, z, alt, expect_change=True, calme_s=None: (np.zeros((4, 4, 3), np.uint8), 0.1, 2, True, (x, z, alt)))
    monkeypatch.setattr(f10, 'crop', lambda img: img)
    monkeypatch.setattr(f10, 'save_png', lambda img, path: (Path(path).parent.mkdir(parents=True, exist_ok=True),
                                                            Path(path).write_bytes(b'png')))
    monkeypatch.setattr(f10, 'build_mosaic', mosaic)
    monkeypatch.setattr(f10, 'usable_px', lambda: (1000, 700))
    monkeypatch.setattr(f10, 'screen_size', lambda: (1090, 736))
    monkeypatch.setattr(f10, 'set_status', lambda s: None)
    monkeypatch.setattr(f10, 'hook_release', lambda: None)
    return SimpleNamespace(work=work, rn4=d / 'Zeta.rn4')


def _read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def test_airbase_capture_widens_zone_and_records_zone_runways(f10, fake_capture, game):
    ext = f10.rn4_extent(fake_capture.rn4)
    cx, cz = ext['center']
    game([_af(7, 'Zeta Intl', cx, cz, [_rwy(cx, cz, 4000, 0.0, '09')])], theatre='Fake')
    f10.main(['f10capture.py', 'capture', 'Fake', 'Zeta'])
    bj = _read(fake_capture.work / 'out' / 'fake' / 'Zeta' / 'base.json')
    assert bj['kind'] == 'airbase'
    assert bj['zone_captured']['x_min'] == pytest.approx(cx - 2000 - 400)
    assert bj['zone_captured']['x_max'] == pytest.approx(cx + 2000 + 400)
    assert bj['zone_captured']['z_min'] == ext['z_min'] - 400
    assert bj['zone_runways'] == {'airdrome': 'Zeta Intl', 'id': 7, 'distance_m': 0.0, 'runways': ['09'], 'widened': True}
    keys = list(bj)
    assert keys[keys.index('zone_captured') + 1] == 'zone_runways'


def test_airbase_capture_without_match_has_null_zone_runways(f10, fake_capture, game):
    f10.main(['f10capture.py', 'capture', 'Fake', 'Zeta'])
    bj = _read(fake_capture.work / 'out' / 'fake' / 'Zeta' / 'base.json')
    assert bj['zone_runways'] is None
    assert bj['zone_captured'] == f10.zone_of(f10.rn4_extent(fake_capture.rn4))


def test_airbase_capture_with_margin_uses_it(f10, fake_capture, game):
    ext = f10.rn4_extent(fake_capture.rn4)
    cx, cz = ext['center']
    game([_af(7, 'Zeta Intl', cx, cz, [_rwy(cx, cz, 4000, 0.0, '09')])], theatre='Fake')
    f10.main(['f10capture.py', 'capture', 'Fake', '--marge', '1500', 'Zeta'])
    bj = _read(fake_capture.work / 'out' / 'fake' / 'contexte' / 'Zeta' / 'base.json')
    assert bj['zone_captured']['x_max'] == pytest.approx(cx + 2000 + 1500)
    assert bj['zone_runways']['widened'] is True


def test_heliport_keeps_zone_of(f10, fake_capture, game, monkeypatch):
    ext = f10.rn4_extent(fake_capture.rn4)
    cx, cz = ext['center']
    game([_af(7, 'Zeta Intl', cx, cz, [_rwy(cx, cz, 4000, 0.0, '09')])], theatre='Fake')
    monkeypatch.setattr(f10, 'is_heliport_file', lambda p: True)
    f10.main(['f10capture.py', 'capture', 'Fake', 'Zeta'])
    bj = _read(fake_capture.work / 'out' / 'fake' / 'Zeta' / 'base.json')
    assert bj['kind'] == 'heliport'
    assert bj['zone_captured'] == f10.zone_of(ext)
    assert bj['zone_runways'] is None


def test_index_grid_follows_the_widened_zone_for_airbases_only(f10, fake_capture, game, monkeypatch):
    ext = f10.rn4_extent(fake_capture.rn4)
    cx, cz = ext['center']
    game([_af(7, 'Zeta Intl', cx, cz, [_rwy(cx, cz, 9000, 0.0, '09')])], theatre='Fake')
    f10.cmd_index('Fake')
    idx = _read(fake_capture.work / 'out' / 'fake' / 'index.json')
    narrow = f10.plan_grid(f10.zone_of(ext), f10.cam_params(ext)[1])
    wide = f10.plan_grid(f10.zone_base('Fake', ext)[0], f10.cam_params(ext)[1])
    assert wide['nrow'] * wide['ncol'] > narrow['nrow'] * narrow['ncol']
    assert idx['bases'][0]['n_captures'] == wide['nrow'] * wide['ncol']
    monkeypatch.setattr(f10, 'is_heliport_file', lambda p: True)
    f10.cmd_index('Fake')
    idx = _read(fake_capture.work / 'out' / 'fake' / 'index.json')
    assert idx['heliports'][0]['n_captures'] == narrow['nrow'] * narrow['ncol']
