"""Lot parkings : fichiers de downloads/parkings/ face aux faits du jeu (sans echantillon). Les trois theatres releves
dans le jeu (GAME) se regenerent depuis render/data/game/ ; les neuf autres restent tels que pydcs les a produits (84f6335 ; c6e16c8 pour l'Afghanistan)."""
import json
import shutil
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from render import export_parkings as ep
from render import gamedata

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / 'downloads' / 'parkings'
KEYS = [k for _, k in ep.THEATRES]
GAME_FILES = sorted([f'{k}.json' for k in ep.GAME] + ['aircraft.json'])
PYDCS_SOURCE = 'pydcs 84f6335 (LGPL-3.0): parking stands of the DCS mission editor'
PYDCS_SOURCE_AFGHANISTAN = 'pydcs c6e16c8 (LGPL-3.0): parking stands of the DCS mission editor'


def _version():
    return json.loads((gamedata.GAME_DIR / 'Syria.json').read_text(encoding='utf-8'))['dcs_version']


def _source():
    return f'DCS World {_version()} mission editor (Eagle Dynamics): parking stands; non-commercial use'


@pytest.fixture(scope='module')
def fresh(tmp_path_factory):
    d = tmp_path_factory.mktemp('parkings')
    shutil.copy(PUB / 'aircraft.json', d / 'aircraft.json')         # les types que le jeu n'a pas viennent du fichier present
    ep.export(d, log=lambda *_: None)
    return d


def _load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def test_commited_files_identical_to_command_output(fresh):
    names = sorted(p.name for p in fresh.iterdir())
    assert names == GAME_FILES and len(names) == 4
    for n in names:
        assert (PUB / n).read_bytes() == (fresh / n).read_bytes(), n


def test_two_passes_same_bytes(fresh, tmp_path):
    shutil.copy(PUB / 'aircraft.json', tmp_path / 'aircraft.json')
    ep.export(tmp_path, log=lambda *_: None)
    for p in fresh.iterdir():
        assert (tmp_path / p.name).read_bytes() == p.read_bytes()
    ep.export(tmp_path, log=lambda *_: None)                         # sur sa propre sortie : les memes octets
    for p in fresh.iterdir():
        assert (tmp_path / p.name).read_bytes() == p.read_bytes()


def test_other_theatres_neither_written_nor_erased(tmp_path):
    (tmp_path / 'Kola.json').write_bytes(b'kola')
    written = ep.export(tmp_path, log=lambda *_: None)
    assert sorted(written) == GAME_FILES
    assert (tmp_path / 'Kola.json').read_bytes() == b'kola'
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(GAME_FILES + ['Kola.json'])


def test_publication_readme_and_no_extra_file():
    assert (PUB / 'README.md').is_file()
    assert sorted(p.name for p in PUB.iterdir() if p.suffix == '.json') == sorted([f'{k}.json' for k in KEYS] + ['aircraft.json'])


@pytest.mark.parametrize('module,key', ep.THEATRES)
def test_theatre_file(module, key):
    raw = (PUB / f'{key}.json').read_bytes()
    assert len(raw) <= 1048576
    assert raw.endswith(b'\n')
    d = json.loads(raw.decode('utf-8'))
    assert list(d) == ['format', 'theatre', 'source', 'airdromes']
    assert d['format'] == 'dcs-parkings-v1'
    assert d['theatre'] == key
    ids = [a['airdromeId'] for a in d['airdromes']]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)
    assert all(list(a) == ['airdromeId', 'name', 'x', 'y', 'parkings'] for a in d['airdromes'])
    for a in d['airdromes']:
        pk = [p['parking'] for p in a['parkings']]
        assert pk == sorted(pk) and len(set(pk)) == len(pk)
        for p in a['parkings']:
            assert set(p) == {'parking', 'parking_id', 'x', 'y', 'heli', 'plane', 'length', 'width', 'height'}
    if key not in ep.GAME:
        # fige jusqu'a son releve dans le jeu
        assert d['source'] == (PYDCS_SOURCE_AFGHANISTAN if key == 'Afghanistan' else PYDCS_SOURCE)
        return
    assert d['source'] == _source()
    terrain = ep.load_terrain(key)
    assert len(d['airdromes']) == len(terrain.airports)
    n = 0
    by_id = {a['airdromeId']: a for a in d['airdromes']}
    for ap in terrain.airports.values():
        a = by_id[ap.id]
        assert a['name'] == ap.name
        assert a['x'] == round(ap.position.x, 2) and a['y'] == round(ap.position.y, 2)
        assert len(a['parkings']) == len(ap.parking_slots)
        got = {p['parking']: p for p in a['parkings']}
        for s in ap.parking_slots:
            p = got[s.crossroad_idx]
            assert p['parking_id'] == str(s.slot_name)
            assert (p['x'], p['y']) == (round(s.position.x, 2), round(s.position.y, 2))
            assert p['heli'] is bool(s.helicopter) and p['plane'] is bool(s.airplanes)
            assert p['length'] == round(s.length, 3) and p['width'] == round(s.width, 3)
            assert p['height'] == (None if s.height is None else round(s.height, 3))
            n += 1
    assert n == sum(len(a['parkings']) for a in d['airdromes'])


def test_game_counts():
    counts = {k: (len(d['airdromes']), sum(len(a['parkings']) for a in d['airdromes']))
              for k in ep.GAME for d in [_load(PUB / f'{k}.json')]}
    assert counts == {'GermanyCW': (247, 7724), 'Syria': (224, 3976), 'Caucasus': (21, 900)}


def test_afghanistan_counts_and_unique_stands():
    d = _load(PUB / 'Afghanistan.json')
    assert d['theatre'] == 'Afghanistan' and d['source'] == PYDCS_SOURCE_AFGHANISTAN
    assert len(d['airdromes']) == 26
    assert sum(len(a['parkings']) for a in d['airdromes']) == 1381
    for a in d['airdromes']:
        pk = [p['parking'] for p in a['parkings']]
        assert len(set(pk)) == len(pk) and a['parkings']


def test_syria_first_airdrome():
    d = _load(PUB / 'Syria.json')
    a = d['airdromes'][0]
    assert a['airdromeId'] == 1 and a['name'] == 'Abu al-Duhur'
    p = a['parkings'][0]
    assert p['parking'] == 2 and p['parking_id'] == '26'
    assert p['heli'] is True and p['plane'] is True
    assert (p['length'], p['width'], p['height']) == (40, 40, 12)


def test_aircraft_file():
    d = _load(PUB / 'aircraft.json')
    assert list(d) == ['format', 'source', 'aircraft']
    assert d['format'] == 'dcs-aircraft-sizes-v1'
    assert d['source'] == (f'DCS World {_version()} mission editor (Eagle Dynamics): aircraft sizes; '
                           'types not installed: pydcs 84f6335 (LGPL-3.0)')
    keys = list(d['aircraft'])
    assert keys == sorted(keys)
    game = _load(gamedata.GAME_DIR / 'aircraft.json')['aircraft']
    assert len(game) == 172 and set(game) <= set(keys)
    for k, v in game.items():
        assert d['aircraft'][k] == {'heli': v['heli'], 'length': round(v['length'], 3), 'width': round(v['width'], 3),
                                    'height': round(v['height'], 3)}, k
    assert len(keys) == 175                                          # 172 du jeu, 3 de pydcs que le jeu n'a pas
    assert d['aircraft']['Mi-24P'] == {'heli': True, 'length': 20.953, 'width': 17.3, 'height': 4.354}


def test_aircraft_extras_kept_as_they_are(tmp_path):
    game = tmp_path / 'game.json'
    game.write_text(json.dumps({'format': 'dcs-aircraft-game-v1', 'dcs_version': '9.9', 'source': 's', 'aircraft': {
        'B': {'heli': False, 'length': 1.23456, 'width': 2, 'height': 3}}}), encoding='utf-8')
    present = tmp_path / 'aircraft.json'
    present.write_text(json.dumps({'format': 'dcs-aircraft-sizes-v1', 'source': 'x', 'aircraft': {
        'A': {'heli': True, 'length': 9.87654, 'width': 1, 'height': 2},
        'B': {'heli': True, 'length': 0, 'width': 0, 'height': 0}}}), encoding='utf-8')
    d = ep.aircraft_data(present, game=game)
    assert d['aircraft'] == {'A': {'heli': True, 'length': 9.87654, 'width': 1, 'height': 2},
                             'B': {'heli': False, 'length': 1.235, 'width': 2.0, 'height': 3.0}}
    assert d['source'] == 'DCS World 9.9 mission editor (Eagle Dynamics): aircraft sizes; types not installed: pydcs 84f6335 (LGPL-3.0)'
    alone = ep.aircraft_data(tmp_path / 'absent.json', game=game)           # sans fichier present : le jeu seul
    assert list(alone['aircraft']) == ['B']
    assert alone['source'] == 'DCS World 9.9 mission editor (Eagle Dynamics): aircraft sizes'
    present.write_text(json.dumps({'format': 'dcs-aircraft-sizes-v1', 'source': 'x', 'aircraft': {
        'B': {'heli': True, 'length': 0, 'width': 0, 'height': 0}}}), encoding='utf-8')
    same = ep.aircraft_data(present, game=game)                             # aucun type de plus : pas de mention de pydcs
    assert same == alone


def _terrain(slots, airports=None):
    ap = NS(id=1, name='Fake', position=NS(x=0.0, y=0.0), parking_slots=slots)
    return NS(airports={0: ap} if airports is None else airports, dcs_version='9.9')


def _slot(idx, name='1', length=10, width=10):
    return NS(crossroad_idx=idx, slot_name=name, position=NS(x=1.234, y=2.345), helicopter=True, airplanes=False,
              length=length, width=width, height=None)


def test_stops():
    ok = ep.theatre_data('Fake', _terrain([_slot(1), _slot(2)]))
    assert ok['airdromes'][0]['parkings'][0]['height'] is None
    for slots, word in (([_slot(5), _slot(5)], 'crossroad_idx'), ([_slot(1, name=None)], 'slot_name'),
                        ([_slot(1, length=None)], 'length'), ([_slot(1, width=None)], 'width')):
        with pytest.raises(ep.ExportError) as e:
            ep.theatre_data('Fake', _terrain(slots))
        msg = str(e.value)
        assert 'Fake' in msg and 'aerodrome 1 (Fake)' in msg and word in msg
    a = _terrain([])
    b = _terrain([])
    b.airports[0].name = 'Other'
    with pytest.raises(ep.ExportError) as e:
        ep.theatre_data('Fake', NS(airports={0: a.airports[0], 1: b.airports[0]}, dcs_version='9.9'))
    assert 'Fake' in str(e.value) and 'Other' in str(e.value) and ' 1' in str(e.value)


def test_missing_game_file_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(ep, 'GAME_AIRCRAFT', tmp_path / 'absent.json')
    out = tmp_path / 'out'
    with pytest.raises(ep.ExportError, match='absent.json'):
        ep.export(out, log=lambda *_: None)
    assert not out.exists()
    assert ep.main(['--out', str(out)]) == 1
    assert not out.exists()


def test_stop_midway_writes_nothing(tmp_path, monkeypatch):
    real = ep.load_terrain
    calls = []

    def load(key):
        calls.append(key)
        t = real(key)
        if key == 'Syria':
            ap = next(iter(t.airports.values()))
            ap.parking_slots.append(ap.parking_slots[0])
        return t
    monkeypatch.setattr(ep, 'load_terrain', load)
    out = tmp_path / 'out'
    out.mkdir()
    with pytest.raises(ep.ExportError):
        ep.export(out, log=lambda *_: None)
    assert 'Syria' in calls and list(out.iterdir()) == []


def test_aircraft_missing_height(tmp_path):
    game = tmp_path / 'game.json'
    game.write_text(json.dumps({'format': 'dcs-aircraft-game-v1', 'dcs_version': '9.9', 'source': 's', 'aircraft': {
        'Mi-24P': {'heli': True, 'length': 20.953, 'width': 17.3, 'height': None}}}), encoding='utf-8')
    with pytest.raises(ep.ExportError, match='Mi-24P'):
        ep.aircraft_data(game=game)


def test_theatre_outside_the_game_refused():
    with pytest.raises(ep.ExportError, match='Kola'):
        ep.load_terrain('Kola')
