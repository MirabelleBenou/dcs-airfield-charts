"""Rattachement des balises au bout de piste par le nom de piste et le bout que donne l'editeur de DCS
(`render.gamedata.beacon_end`), puis sur les fichiers du jeu commites."""
import json

import pytest

from render import gamedata
from render.gamedata import beacon_end


def rw(name, start, end, rid=1):
    return {'id': rid, 'name': name, 'start': start, 'end': end}


def test_exact_name():
    assert beacon_end([rw('09-27', '09', '27'), rw('18-36', '18', '36', 2)], '36', '18-36') == '36'


def test_reversed_name():
    assert beacon_end([rw('21-03', '21', '03')], '03', '03-21') == '03'


def test_digits_only_name():
    assert beacon_end([rw('23L-05R', '23L', '05R')], '23', '05-23') == '23L'


def test_side_without_letter_on_lettered_runway():
    assert beacon_end([rw('03R-21L', '03R', '21L')], '03', '03R-21L') == '03R'


def test_parallel_runways_told_apart_by_letters():
    runways = [rw('27L-09R', '27L', '09R', 1), rw('27R-09L', '27R', '09L', 2), rw('09L-27R', '09L', '27R', 3)]
    assert beacon_end(runways[:2], '09', '09L-27R') == '09L'
    assert beacon_end(runways[:2], '27', '09L-27R') == '27R'
    assert beacon_end(runways[:2], '09L', '09L-27R') == '09L'


def test_prefix_hash():
    assert beacon_end([rw('04-22', '04', '22')], '22', '1#04-22') == '22'


def test_one_digit_name():
    assert beacon_end([rw('07-25', '07', '25')], '25', '7-25') == '25'


def test_no_name_all_runways():
    assert beacon_end([rw('09-27', '09', '27'), rw('18-36', '18', '36', 2), rw('04-28', '04', '28', 3)], '28', None) == '28'


def test_no_name_two_possible_ends():
    runways = [rw('09L-27R', '09L', '27R'), rw('09R-27L', '09R', '27L', 2)]
    assert beacon_end(runways, '09', None) is None


def test_no_side():
    assert beacon_end([rw('09-27', '09', '27')], None, '09-27') is None
    assert beacon_end([rw('09-27', '09', '27')], '', '09-27') is None


@pytest.mark.parametrize('name', ['09', '09-27-18', 'A-27', '09-', '', '#09-27'])
def test_malformed_name(name):
    assert beacon_end([rw('09-27', '09', '27')], '09', name) is None


def test_name_without_runway():
    assert beacon_end([rw('09-27', '09', '27')], '18', '18-36') is None


def _load(tmp_path, monkeypatch, airdrome):
    doc = {'format': 'dcs-airfields-v1', 'theatre': 'Caucasus', 'dcs_version': '9.9', 'source': 's', 'airdromes': [airdrome]}
    (tmp_path / 'Caucasus.json').write_text(json.dumps(doc), encoding='utf-8')
    monkeypatch.setattr(gamedata, 'GAME_DIR', tmp_path)
    gamedata._document.cache_clear()
    try:
        return gamedata.load_terrain('Caucasus').airports['B']
    finally:
        gamedata._document.cache_clear()


def test_runway_minus_one_gets_its_beacon(tmp_path, monkeypatch):
    a = {'id': 5, 'name': 'B', 'x': 1, 'z': 2, 'atc': None, 'stands': [],
         'runways': [{'id': -1, 'name': '05L-23R', 'start': '05L', 'end': '23R'}],
         'beacons': [{'id': 'b0', 'runway_id': -1, 'side': '23', 'runway_name': '05L-23R'}]}
    ap = _load(tmp_path, monkeypatch, a)
    assert ap.runways[0].id is None
    assert [b.id for b in ap.runways[0].opposite.beacons] == ['b0'] and ap.runways[0].main.beacons == []


def test_contradicting_runway_id_is_ignored(tmp_path, monkeypatch):
    a = {'id': 5, 'name': 'B', 'x': 1, 'z': 2, 'atc': None, 'stands': [],
         'runways': [{'id': 1, 'name': '03-21', 'start': '03', 'end': '21'},
                     {'id': 2, 'name': '17-35', 'start': '17', 'end': '35'}],
         'beacons': [{'id': 'b0', 'runway_id': 2, 'side': '03', 'runway_name': '03-21'}]}
    ap = _load(tmp_path, monkeypatch, a)
    by_name = {r.name: r for r in ap.runways}
    assert [b.id for b in by_name['03-21'].main.beacons] == ['b0']
    assert all(not e.beacons for e in (by_name['17-35'].main, by_name['17-35'].opposite, by_name['03-21'].opposite))


def _attached(theatre):
    out = {}
    for ap in gamedata.load_terrain(theatre).airports.values():
        for r in ap.runways:
            for e in (r.main, r.opposite):
                for b in e.beacons:
                    assert (ap.name, b.id) not in out
                    out[(ap.name, b.id)] = e.name
    return out


def test_attached_counts_and_witnesses():
    syria, cauc, germany = _attached('Syria'), _attached('Caucasus'), _attached('GermanyColdWar')
    assert (len(syria), len(cauc), len(germany)) == (79, 82, 190)
    witnesses = [(syria, 'Beirut-Rafic Hariri', 'airfield6_2', '03'), (syria, 'Beirut-Rafic Hariri', 'airfield6_3', '17'),
                 (syria, 'Chukurova', 'airfield90_0', '03R'), (syria, 'Chukurova', 'airfield90_5', '21L'),
                 (syria, 'Marka', 'airfield67_0', '24'), (syria, 'Larnaca', 'airfield47_0', '22'),
                 (syria, 'Hatzor', 'airfield222_0', '05'), (syria, 'Prince Hassan', 'airfield64_0', '31'),
                 (cauc, 'Vaziani', 'airfield31_0', '13R'), (cauc, 'Vaziani', 'airfield31_2', '31L'),
                 (cauc, 'Krasnodar-Pashkovsky', 'airfield19_2', '23L'),
                 (germany, 'Zerbst', 'airfield4_0', '07'), (germany, 'Hannover', 'airfield19_8', '09L'),
                 (germany, 'Bindersleben', 'airfield164_0', '28'), (germany, 'Tegel', 'airfield28_4', '08L')]
    for table, airfield, bid, end in witnesses:
        assert table[(airfield, bid)] == end, (airfield, bid)
