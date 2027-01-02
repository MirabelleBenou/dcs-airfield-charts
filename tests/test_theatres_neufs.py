"""Mariana Islands, Persian Gulf, Nevada, Normandy, Afghanistan : couleurs F10, noms et cles, cadre des pages a l'ouest et au
sud, casse de `beacons.lua`. Images et projections fabriquees."""
import numpy as np
import pytest

from render import compose, dcsdata, fiches, gamedata, geo, page, relief, tiles, vector

from test_labels import FRAME

NEW = ('MarianaIslands', 'PersianGulf', 'Nevada', 'Normandy', 'Afghanistan')


# ---------- couleurs ----------
def test_palettes_of_the_mariana_islands_and_of_normandy():
    assert vector.palette('Mariana Islands') == {'pavement': ((167, 171, 158), 12), 'building': ((66, 49, 66), 10)}
    for colours in vector.COLOUR_SETS:
        assert vector.palette('normandy', colours) == vector.palette('Caucasus', colours)
    for theatre in ('PersianGulf', 'Nevada', 'Afghanistan'):
        assert vector.palette(theatre) == vector.palette(None)


def _marked(theatre, rgbs, colours='reference'):
    return vector.clear_marking_mask(np.array([rgbs], np.uint8), colours, theatre)[0].tolist()


YELLOW, WHITE, PALE = (230, 230, 163), (216, 216, 216), (185, 187, 119)


@pytest.mark.parametrize('theatre', ['PersianGulf', 'Persian Gulf', 'Nevada'])
def test_the_marking_is_white_in_the_persian_gulf_and_in_nevada(theatre):
    assert _marked(theatre, [WHITE, (255, 255, 255), (215, 216, 216), YELLOW, PALE]) == [True, True, False, False, False]


def test_the_marking_of_the_mariana_islands():
    got = _marked('MarianaIslands', [PALE, (177, 179, 111), (193, 195, 127), (176, 187, 119), (185, 187, 128), WHITE, YELLOW])
    assert got == [True, True, True, False, False, False, False]


@pytest.mark.parametrize('theatre', [None, 'Syria', 'GermanyColdWar', 'Caucasus', 'Normandy', 'Afghanistan'])
def test_the_other_theatres_keep_the_yellow_marking(theatre):
    assert _marked(theatre, [YELLOW, WHITE, PALE]) == [True, False, False]


@pytest.mark.parametrize('theatre', NEW)
def test_the_raw_marking_is_white_everywhere(theatre):
    assert _marked(theatre, [WHITE, PALE, YELLOW], 'raw') == [True, False, False]


# ---------- noms et cles ----------
def test_names_and_keys_of_the_newer_surveys():
    assert geo.theatre_display('MarianaIslands') == 'MARIANA ISLANDS'
    assert geo.theatre_display('persiangulf') == 'PERSIAN GULF'
    for name in NEW:
        assert fiches.resolve_theatre(name.lower()) == (name, name)
        assert tiles.CLES_ROUTE_PLANNER[name.lower()] == name
        assert relief.nom_dcs(name) == name and relief.cle_theatre(name) == name


# ---------- marked runways first ----------
def test_marked_runways_come_first_outside_the_three_theatres_surveyed_or_not():
    assert gamedata.from_pydcs('PersianGulf') is False
    for theatre in NEW + ('Persian Gulf', 'Falklands', 'Kola', 'SinaiMap', 'TheChannel'):
        assert gamedata.marked_runways_first(theatre) is True
    for theatre in ('Syria', 'GermanyColdWar', 'germany', 'Caucasus', 'caucasus'):
        assert gamedata.marked_runways_first(theatre) is False


# ---------- cadre des pages ----------
class Proj:
    def __init__(self, lat, lon):
        self.lat, self.lon = lat, lon

    def to_latlon(self, x, z):
        return self.lat + x / 111000.0, self.lon + z / 93000.0


def _labels(lat, lon):
    view = page.View(0.02, 0.0, 0.0, 74.0, 103.6)              # 0,02 mm/m : la page couvre plusieurs minutes
    left, right, top, bot = compose.edge_ticks(view, FRAME, Proj(lat, lon))
    return {s for _, s in left + right}, {s for _, s in top + bot}


def test_west_and_south_give_the_absolute_value_with_a_letter():
    lats, lons = _labels(-(51 + 41.0 / 60), -(115 + 1.5 / 60))
    assert 'S51-41' in lats and 'W115-02' in lons and 'W115-01' in lons
    assert all(s.startswith('S51-') for s in lats) and all(s.startswith(('W114-', 'W115-')) for s in lons)


def test_north_and_east_are_unchanged():
    lats, lons = _labels(36.0 + 14.0 / 60, 115.0 + 1.5 / 60)
    assert '36-14' in lats and '115-01' in lons and '115-02' in lons
    assert all(s[0].isdigit() for s in lats | lons)


# ---------- beacons.lua ----------
@pytest.mark.parametrize('name', ['beacons.lua', 'Beacons.lua', 'BEACONS.LUA'])
def test_beacons_file_is_found_in_any_case(tmp_path, name):
    (tmp_path / name).write_text('beacons = {\n}\n', encoding='utf-8')
    assert dcsdata.find_beacons_lua(tmp_path) == tmp_path / name


def test_no_beacons_file(tmp_path):
    assert dcsdata.find_beacons_lua(tmp_path) is None
    assert dcsdata.find_beacons_lua(tmp_path / 'absent') is None
