"""The nine theatres with facts from pydcs (`render/data/pydcs/`), read unless `render/data/game/` has a survey, and the
refusal of unknown theatre names."""
import json
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import pytest

from render import dcsdata, gamedata, geo

from test_tuiles_monde import args, cfg, f10capture, ft      # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import import_pydcs as ip                                     # noqa: E402

NINE = ('Afghanistan', 'Falklands', 'Kola', 'MarianaIslands', 'Nevada', 'Normandy', 'PersianGulf', 'SinaiMap', 'TheChannel')
KNOWN = ('Afghanistan, Caucasus, Falklands, GermanyColdWar, Kola, MarianaIslands, Nevada, Normandy, PersianGulf, SinaiMap, '
         'Syria, TheChannel')


def phrase(name):
    return f"unknown theatre '{name}'. Known theatres: {KNOWN}"


def _pydcs():
    try:
        ip.check_pydcs()
    except ip.PydcsError as e:
        pytest.skip(str(e))


def test_generator_gives_the_committed_files_byte_for_byte(tmp_path, capsys):
    _pydcs()
    assert ip.main(['--out', str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(f'{t}.json' for t in NINE)
    assert sorted(p.name for p in gamedata.PYDCS_DIR.iterdir()) == sorted(f'{t}.json' for t in NINE)
    for t in NINE:
        assert (tmp_path / f'{t}.json').read_bytes() == (gamedata.PYDCS_DIR / f'{t}.json').read_bytes(), t


def test_generator_refuses_another_pydcs_and_an_unknown_theatre(tmp_path, capsys, monkeypatch):
    out = tmp_path / 'out'
    assert ip.main(['--out', str(out), 'Iraq']) == 1
    assert not out.exists()
    monkeypatch.setattr(ip.metadata, 'version', lambda name: '0.15.0')
    assert ip.main(['--out', str(out)]) == 1
    assert 'pydcs 0.15.0 is installed' in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize('theatre,module', [('Syria', 'syria'), ('Caucasus', 'caucasus')])
def test_pydcs_facts_match_the_game_facts(theatre, module, tmp_path, monkeypatch):
    _pydcs()
    game = gamedata.load_terrain(theatre)
    data = ip.airfields_data(theatre, ip.load_pydcs(module, theatre))
    (tmp_path / f'{theatre}.json').write_bytes(ip.ig.airfields_text(data).encode('utf-8'))
    monkeypatch.setattr(gamedata, 'GAME_DIR', tmp_path)
    gamedata._document.cache_clear()
    try:
        other = gamedata.load_terrain(theatre)
    finally:
        gamedata._document.cache_clear()
    assert other.dcs_version == 'pydcs 1.0.0'
    assert list(other.airports) == list(game.airports)
    for name, a in game.airports.items():
        b = other.airports[name]
        assert b.id == a.id
        assert (b.position.x, b.position.y) == pytest.approx((a.position.x, a.position.y), abs=0.01), name
        atc = [None if r is None else (r.vhf_low_hz, r.vhf_high_hz, r.uhf_hz, r.hf_hz) for r in (a.atc_radio, b.atc_radio)]
        assert atc[0] == atc[1], name
        runways = [[(r.id, r.name, r.main.name, r.main.heading, r.opposite.name, r.opposite.heading) for r in ap.runways]
                   for ap in (a, b)]
        assert runways[0] == runways[1], name
        assert [s.crossroad_idx for s in b.parking_slots] == [s.crossroad_idx for s in a.parking_slots], name
        for s, t in zip(a.parking_slots, b.parking_slots):
            assert (t.slot_name, t.helicopter, t.airplanes) == (s.slot_name, s.helicopter, s.airplanes), name
            assert (t.position.x, t.position.y, t.length, t.width) == \
                pytest.approx((s.position.x, s.position.y, s.length, s.width), abs=0.01), (name, s.slot_name)
            assert (t.height is None) == (s.height is None), (name, s.slot_name)
            if s.height is not None:
                assert t.height == pytest.approx(s.height, abs=0.01), (name, s.slot_name)


def test_projections_and_bounds_are_those_of_pydcs():
    _pydcs()
    assert geo.SCALE_FACTOR == 0.9996
    for theatre, (module, cls) in ip.THEATRES.items():
        terrain = ip.load_pydcs(module, cls)
        p = __import__(f'dcs.terrain.{module}.projection', fromlist=['PARAMETERS']).PARAMETERS
        assert geo.theatre_module(theatre) == module
        assert geo.PROJECTIONS[module] == (p.central_meridian, p.false_easting, p.false_northing), theatre
        assert p.scale_factor == geo.SCALE_FACTOR, theatre
        b = terrain.bounds
        assert gamedata.BOUNDS[theatre] == (b.top, b.left, b.bottom, b.right), theatre


@pytest.mark.parametrize('theatre,airfield,lat,lon', [('PersianGulf', 'Al Dhafra AFB', 24.248, 54.548),
                                                      ('Nevada', 'Nellis', 36.236, -115.034)])
def test_airfields_fall_where_they_are(theatre, airfield, lat, lon):
    ap = dcsdata.load_terrain(theatre).airports[airfield]
    got = geo.Projection.for_theatre(theatre).to_latlon(ap.position.x, ap.position.y)
    assert got == pytest.approx((lat, lon), abs=0.01)


@pytest.mark.parametrize('theatre', NINE)
def test_the_nine_theatres_load(theatre):
    terrain = dcsdata.load_terrain(theatre)
    surveyed = not gamedata.from_pydcs(theatre)              # a survey in render/data/game/ takes the place of pydcs
    assert surveyed == (theatre in ('Afghanistan', 'MarianaIslands', 'Nevada', 'Normandy', 'PersianGulf'))
    assert terrain.name == theatre and terrain.dcs_version == ('2.9.32.30490' if surveyed else 'pydcs 1.0.0') and terrain.airports
    for ap in terrain.airports.values():
        dcsdata.airport_facts(ap)
    assert dcsdata.load_terrain(f' {theatre.upper()}').name == theatre
    base = next(iter(terrain.airports))
    assert bool(dcsdata.declared_runways(theatre, base)) == surveyed      # runway_geometry comes from a survey alone


def test_sinai_is_sinaimap():
    a, b = dcsdata.load_terrain('Sinai'), dcsdata.load_terrain('SinaiMap')
    assert a.name == b.name == 'SinaiMap' and list(a.airports) == list(b.airports)
    assert geo.Projection.for_theatre('Sinai').params.proj4() == geo.Projection.for_theatre('SinaiMap').params.proj4()


def test_runtime_never_imports_pydcs():
    code = ('import sys; sys.path[:0] = sys.argv[1:]; from render import dcsdata, f10import, geo; f10import.load(); '
            'import f10tiles, build_chart; dcsdata.load_terrain("PersianGulf"); geo.Projection.for_theatre("PersianGulf"); '
            'sys.exit(1 if "dcs" in sys.modules else 0)')
    r = subprocess.run([sys.executable, '-I', '-c', code, str(ROOT), str(ROOT / 'capture'), str(ROOT / 'render')],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_f10tiles_plan_on_persian_gulf(cfg, capsys):
    cfg()
    assert ft.executer(args('plan', 'PersianGulf', zoom=13, rectangle='25.20,55.25,25.24,55.30')) == 0
    assert 'theatre persiangulf, layer alt, zoom 13' in capsys.readouterr().out
    x, z = geo.Projection.for_theatre('PersianGulf').to_xz(24.248, 54.548)
    assert ft._terrain_aerodrome_proche('PersianGulf', x, z)[0] == 'Al Dhafra AFB'


def test_unknown_theatre_refusals_of_the_loader_and_projection():
    with pytest.raises(dcsdata.DataError) as e:
        dcsdata.load_terrain('PersianGul')
    assert str(e.value) == phrase('PersianGul')
    with pytest.raises(ModuleNotFoundError) as e:
        geo.Projection.for_theatre('Iraq')
    assert str(e.value) == phrase('Iraq')


def test_f10tiles_refuses_an_unknown_theatre(cfg, capsys):
    cfg()
    with pytest.raises(SystemExit) as e:
        ft.executer(args('plan', 'PersianGul', zoom=13, rectangle='25.20,55.25,25.24,55.30'))
    assert e.value.code == 2
    assert capsys.readouterr().err == f'ERROR: {phrase("PersianGul")}\n'


def test_build_chart_refuses_an_unknown_theatre(tmp_path):
    (tmp_path / 'dcs' / 'Mods' / 'terrains').mkdir(parents=True)
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'work_dir': str(tmp_path / 'work'), 'dcs_install': str(tmp_path / 'dcs')}), encoding='utf-8')
    r = subprocess.run([sys.executable, '-I', str(ROOT / 'render' / 'build_chart.py'), 'Iraq', 'Base', '--config', str(config)],
                       capture_output=True, text=True)
    assert r.returncode == 2, r.stderr
    assert r.stderr == phrase('Iraq') + '\n' and r.stdout == ''
