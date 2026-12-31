"""Deck plans of the ships (downloads/ships/decks.json, render/decks.py, render/build_decks.py): no sample, no image."""
import copy
import html
import json
import xml.etree.ElementTree as ET
import zipfile

import pytest
from shapely.geometry import Point, Polygon

from render import build_decks, decks
from render.fonts import CAP_HEIGHT, FAMILY, text_width
from test_textes_anglais import french_in

SHIPS = build_decks.DECKS_JSON.parent
DATA = json.loads(build_decks.DECKS_JSON.read_text(encoding='utf-8'))
DECKS = {d['id']: d for d in DATA['decks']}
IDS = list(decks.NAMES)
SVG = '{http://www.w3.org/2000/svg}'
LABEL = '{http://www.inkscape.org/namespaces/inkscape}label'
NAMES = ('VEINTICINCO DE MAYO',)          # a ship name, not French text


@pytest.fixture(scope='module')
def pages():
    return {i: decks.draw(d) for i, d in DECKS.items()}


def layer_texts(svg, layer):
    """[(x, y, text)] of the texts of one layer, halo copies left out."""
    for group in ET.fromstring(svg.encode('utf-8')).findall(f'{SVG}g'):
        if group.get(LABEL) == layer:
            return [(float(t.get('x')), float(t.get('y')), html.unescape(t.text))
                    for t in group.iter(f'{SVG}text') if t.get('class') != 'halo']
    return []


# ---------- the data ----------
def test_format_and_the_ten_decks():
    decks.check(DATA)
    assert DATA['format'] == 'dcs-decks-v1'
    assert [d['id'] for d in DATA['decks']] == IDS
    assert len(IDS) == 10
    types = [t for d in DATA['decks'] for t in d['dcs_types']]
    assert len(types) == len(set(types))


@pytest.mark.parametrize('deck_id', IDS)
def test_outlines_spots_and_length(deck_id):
    d = DECKS[deck_id]
    polygons = [d['outline']] + d['island'] + d['lifts'] + ([d['runway']['polygon']] if 'runway' in d else [])
    for p in polygons:
        assert Polygon(p).is_valid and Polygon(p).area > 0
    wide = Polygon(d['outline']).buffer(3)
    for s in d['helicopter_spots'] + d['aircraft_spots']:
        assert wide.contains(Point(s['ahead'], s['starboard'])), s['spot']
    ahead = [p[0] for p in d['outline']]
    assert d['length'] == round(max(ahead) - min(ahead))
    numbers = [s['mission_number'] for s in d['helicopter_spots']]
    n = sum(v is not None for v in numbers)
    assert numbers == list(range(1, n + 1)) + [None] * (len(numbers) - n)


def test_every_deck_has_its_published_page():
    assert sorted(p.name for p in SHIPS.glob('*.pdf')) == sorted(f'{n}_deck.pdf' for n in decks.NAMES.values())


# ---------- the pages ----------
NO_MI24 = 'HELICOPTER SPOT: in our test, DCS placed no Mi-24P on this ship'
OTHER = 'OTHER AIRCRAFT SPOT, without a known number'
POINT = 'SHIP POINT: origin of the distances'
AIRCRAFT = 'AIRCRAFT SPOT: A1 to A{} = parking number in the mission, read in the game with the {}'
LEGENDS = {
    'tarawa': ['HELICOPTER SPOT: H1 to H4 = parking number in the mission. H5 and up: leave the number empty, DCS fills them in '
               'this order', AIRCRAFT.format(4, 'AV-8B'), OTHER, POINT],
    'atlantic_conveyor': ['HELICOPTER SPOT: leave the parking number empty. In our test, DCS placed only one Mi-24P, on H1',
                          AIRCRAFT.format(4, 'AV-8B'), OTHER, POINT],
    'essex': [NO_MI24, AIRCRAFT.format(16, 'F4U-1D'), OTHER, POINT],
    'type_071': [NO_MI24, POINT],
}


@pytest.mark.parametrize('deck_id', sorted(LEGENDS))
def test_legend(pages, deck_id):
    assert [t for _, _, t in layer_texts(pages[deck_id], 'Runway table')] == LEGENDS[deck_id]


@pytest.mark.parametrize('deck_id', IDS)
def test_each_spot_once_on_the_plan_and_once_in_the_table(pages, deck_id):
    d = DECKS[deck_id]
    spots = sorted(s['spot'] for s in d['helicopter_spots'] + d['aircraft_spots'])
    assert sorted(t for _, _, t in layer_texts(pages[deck_id], 'Parking numbers')) == spots
    assert sorted(t for x, _, t in layer_texts(pages[deck_id], 'Insets') if x == decks.TABLE_X and t in spots) == spots


@pytest.mark.parametrize('deck_id', IDS)
def test_no_text_outside_the_page(pages, deck_id):
    weights = {(family, 'bold' if w == 'bold' else 'normal'): key for key, (family, w) in FAMILY.items() if key != 'medium'}
    texts = list(ET.fromstring(pages[deck_id].encode('utf-8')).iter(f'{SVG}text'))
    assert texts
    for t in texts:
        size = float(t.get('font-size'))
        spacing = float(t.get('letter-spacing', 0))
        width = text_width(t.text, weights[(t.get('font-family'), t.get('font-weight', 'normal'))], size, spacing)
        x, y = float(t.get('x')), float(t.get('y'))
        left = x - {'start': 0, 'middle': width / 2, 'end': width}[t.get('text-anchor', 'start')]
        assert 0 <= left and left + width <= 148 and 0 <= y - CAP_HEIGHT * size and y <= 210, t.text


@pytest.mark.parametrize('deck_id', IDS)
def test_nothing_overlaps_on_the_plan(deck_id):
    plan = decks.plan(DECKS[deck_id])
    assert plan.collisions == []
    assert decks.overlaps(DECKS[deck_id]) == []
    x0, y0, x1, y1 = decks.PLAN_BOX
    for item in plan.names + plan.labels:
        left, top, right, bottom = item.bounds()
        assert x0 <= left and right <= x1 < decks.TABLE_X and y0 <= top and bottom <= y1, item.s


def test_the_banner_leaves_out_aircraft_spots_when_there_is_none():
    assert decks.banner(DECKS['type_071']) == ['LENGTH 210 M (689 FT)', 'DECK 11 M (36 FT)', 'HELICOPTER SPOTS 2']


@pytest.mark.parametrize('deck_id', IDS)
def test_all_text_is_in_english(pages, deck_id):
    assert french_in(pages[deck_id], NAMES) == []


# ---------- the command ----------
def small_data(tmp_path, data):
    path = tmp_path / 'decks.json'
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding='utf-8')
    return path


def two_decks():
    return {**DATA, 'decks': [copy.deepcopy(DECKS['tarawa']), copy.deepcopy(DECKS['type_071'])]}


def test_the_command_writes_the_same_bytes_twice(tmp_path):
    src = small_data(tmp_path, two_decks())
    stems = ['Tarawa_deck', 'Type_071_deck']
    files = sorted(f'{s}.{e}' for s in stems for e in ('pdf', 'png', 'svg'))
    for name in ('one', 'two'):
        assert build_decks.main(['--decks', str(src), '--out', str(tmp_path / name)]) == 0
        assert sorted(p.name for p in (tmp_path / name).iterdir()) == sorted(files + [build_decks.ZIP_NAME])
    with zipfile.ZipFile(tmp_path / 'one' / build_decks.ZIP_NAME) as z:
        assert z.namelist() == files
        for f in files:
            assert z.read(f) == (tmp_path / 'one' / f).read_bytes()
    for f in files + [build_decks.ZIP_NAME]:
        assert (tmp_path / 'one' / f).read_bytes() == (tmp_path / 'two' / f).read_bytes(), f


def broken(change):
    data = two_decks()
    change(data['decks'][0], data)
    return data


INVALID = {
    'not json': '{',
    'format': broken(lambda d, all_: all_.update(format='dcs-decks-v2')),
    'duplicate id': broken(lambda d, all_: all_['decks'].append(copy.deepcopy(d))),
    'crossed outline': broken(lambda d, all_: d.update(outline=[[0, 0], [10, 10], [10, 0], [0, 10]])),
    'length': broken(lambda d, all_: d.update(length=d['length'] + 2)),
    'gap in numbers': broken(lambda d, all_: d['helicopter_spots'][1].update(mission_number=7)),
    'missing field': broken(lambda d, all_: d.pop('lifts')),
    'bad label': broken(lambda d, all_: d['labels'][0].update(anchor='left')),
}


@pytest.mark.parametrize('case', sorted(INVALID))
def test_invalid_data_stops_the_command_and_writes_nothing(tmp_path, capsys, case):
    src = small_data(tmp_path, INVALID[case])
    assert build_decks.main(['--decks', str(src), '--out', str(tmp_path / 'out')]) == 1
    assert capsys.readouterr().err
    assert [p.name for p in tmp_path.iterdir()] == ['decks.json']


def test_an_existing_output_directory_is_never_overwritten(tmp_path, capsys):
    out = tmp_path / 'out'
    out.mkdir()
    (out / 'kept.txt').write_text('kept', encoding='utf-8')
    assert build_decks.main(['--out', str(out)]) == 1
    assert 'already exists' in capsys.readouterr().err
    assert [p.name for p in out.iterdir()] == ['kept.txt']
