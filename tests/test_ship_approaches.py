"""Approach pages of the ships (render/ship_approaches.py, render/build_ship_approaches.py): no sample, no image."""
import copy
import html
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile

import pytest

from render import build_decks, build_ship_approaches, ship_approaches
from render.fonts import CAP_HEIGHT, FAMILY, text_width
from test_textes_anglais import french_in

SHIPS = ship_approaches.load_ships(build_decks.DECKS_JSON)
DATA = json.loads(build_decks.DECKS_JSON.read_text(encoding='utf-8'))
PUBLISHED = build_decks.DECKS_JSON.parent / 'approaches'
STEMS = ['CV-1_Case_I', 'CV-2_Case_II', 'CV-3_Case_III', 'H-1_Helicopters', 'T-1_Harrier_Case_I',
         'T-2_Harrier_Case_III']
SVG = '{http://www.w3.org/2000/svg}'


@pytest.fixture(scope='module')
def pages():
    return dict(ship_approaches.draw_all(SHIPS))


def texts(svg):
    """[(x, y, text)] of the texts of a page, halo copies left out."""
    return [(float(t.get('x')), float(t.get('y')), html.unescape(t.text))
            for t in ET.fromstring(svg.encode('utf-8')).iter(f'{SVG}text') if t.get('class') != 'halo']


# ---------- the pages ----------
def test_the_six_pages_and_their_numbers(pages):
    assert list(pages) == STEMS
    for stem, svg in pages.items():
        found = [t for x, y, t in texts(svg) if (x, y) == (ship_approaches.X1, 14.7)]
        assert found == ['v2' if stem == 'T-1_Harrier_Case_I' else 'v1'], stem


@pytest.mark.parametrize('stem', STEMS)
def test_no_text_outside_the_page(pages, stem):
    weights = {(family, 'bold' if w == 'bold' else 'normal'): key for key, (family, w) in FAMILY.items() if key != 'medium'}
    found = list(ET.fromstring(pages[stem].encode('utf-8')).iter(f'{SVG}text'))
    assert found
    for t in found:
        size = float(t.get('font-size'))
        width = text_width(t.text, weights[(t.get('font-family'), t.get('font-weight', 'normal'))], size,
                           float(t.get('letter-spacing', 0)))
        x, y = float(t.get('x')), float(t.get('y'))
        left = x - {'start': 0, 'middle': width / 2, 'end': width}[t.get('text-anchor', 'start')]
        assert 0 <= left and left + width <= 148 and 0 <= y - CAP_HEIGHT * size and y <= 210, t.text


@pytest.mark.parametrize('stem', STEMS)
def test_all_text_is_in_english(pages, stem):
    assert french_in(pages[stem]) == []


@pytest.mark.parametrize('deck_id', ['nimitz', 'forrestal'])
def test_the_angled_deck_of_the_data_is_the_one_the_pages_write(deck_id):
    deck = next(d for d in DATA['decks'] if d['id'] == deck_id)
    (a0, s0), (a1, s1) = deck['runway']['centerline']
    assert abs(math.degrees(math.atan2(s1 - s0, a1 - a0)) + ship_approaches.DECK_ANGLE) <= 0.5


@pytest.mark.parametrize('stem', STEMS[:3])
def test_the_carrier_pages_write_the_deck_angle(pages, stem):
    assert ship_approaches.DECK_ANGLE == 9
    assert 'DECK 9° LEFT OF BRC' in [t for _, _, t in texts(pages[stem])]


def test_marshal_stack_and_descents_of_case_3(pages):
    found = texts(pages['CV-3_Case_III'])

    def row(y):
        return [t for _, yy, t in sorted(found) if yy == y]

    stack = [row(round(59.2 + 4.3 * i, 3)) for i in range(8)]
    stack = [[t for t in r if t.isdigit()] for r in stack]
    assert stack == [[str(6000 + 1000 * i), str(21 + i)] for i in range(8)]
    assert row(174.2)[1:] == ['620', '680', '740', '810', '870']
    assert row(169.5)[1:] == ['100', '110', '120', '130', '140']
    assert row(178.4)[1:] == ['1:48', '1:38', '1:30', '1:23', '1:17']


def test_the_starboard_delta_stays_between_its_bearings(pages):
    cx, cy, k = ship_approaches.HELO_PLAN
    number = r'(-?[\d.]+),(-?[\d.]+)'
    track = re.compile(rf'd="M{number} L{number} A([\d.]+),[\d.]+ 0 0 1 {number} L{number} A')
    found = track.findall(pages['H-1_Helicopters'])
    assert len(found) == 1                                   # the only track with right turns
    values = [float(v) for v in found[0]]
    # (starboard, ahead) in NM of the ends of the straight legs
    a, b, c, d = [((values[i] - cx) / k, (cy - values[i + 1]) / k) for i in (0, 2, 5, 7)]
    radius = values[4] / k
    assert a[0] == pytest.approx(1, abs=0.02) and b[0] == pytest.approx(1, abs=0.02)
    assert c[0] == pytest.approx(3, abs=0.02) and d[0] == pytest.approx(3, abs=0.02)
    assert radius == pytest.approx(1, abs=0.02)
    for (starboard, ahead), bearing, side in (((2.0, b[1]), 45, 1), ((2.0, a[1]), 110, -1)):
        t = math.radians(bearing)
        # distance of the centre of the half turn to the bearing line, positive inside the sector
        inside = side * (starboard * math.cos(t) - ahead * math.sin(t))
        assert inside == pytest.approx(radius, abs=0.02), bearing


def test_the_landing_point_of_t_1_is_the_spot_h7_of_the_data(pages):
    deck = next(d for d in DATA['decks'] if d['id'] == 'tarawa')
    h7 = next(s for s in deck['helicopter_spots'] if s['spot'] == 'H7')
    svg = pages['T-1_Harrier_Case_I']
    # the inset: the larger of the two hulls, and the only dot of radius 1
    hulls = [[float(v) for v in re.findall(r'-?[\d.]+', d)] for d in re.findall(r'<path d="(M[^"]*Z)" fill="#9A9A9A"', svg)]
    hull = max(hulls, key=lambda v: max(v[1::2]) - min(v[1::2]))
    (x, y), = [(float(a), float(b)) for a, b in re.findall(r'<circle cx="([\d.]+)" cy="([\d.]+)" r="1" ', svg)]
    # the ship point, from the outline: the bow is up, starboard to the right
    scale = (max(hull[1::2]) - min(hull[1::2])) / (max(a for a, _ in deck['outline']) - min(a for a, _ in deck['outline']))
    sx = min(hull[0::2]) - min(s for _, s in deck['outline']) * scale
    sy = min(hull[1::2]) + max(a for a, _ in deck['outline']) * scale
    assert x == pytest.approx(sx + h7['starboard'] * scale, abs=0.02)
    assert y == pytest.approx(sy - h7['ahead'] * scale, abs=0.02)


# ---------- the Harrier ----------
def test_the_marshal_table_of_t_2(pages):
    found = texts(pages['T-2_Harrier_Case_III'])
    rows = [[t for x, y, t in sorted(found) if y == round(59.2 + 4.3 * i, 3) and x >= 100] for i in range(8)]
    assert rows == [[str(altitude), str(nm), str(per_nm)] for altitude, nm, per_nm in (
        (6000, 21, 530), (7000, 22, 580), (8000, 23, 620), (9000, 24, 650), (10000, 25, 680), (11000, 26, 700),
        (12000, 27, 720), (13000, 28, 740))]


def test_the_final_of_t_2_has_each_height_over_its_distance(pages):
    found = texts(pages['T-2_Harrier_Case_III'])
    # the distances under the ground line, and the heights written in the profile
    axis = {t: x for x, y, t in found if y > 163 and y < 168 and t.isdigit()}
    assert sorted(axis, key=int) == ['1', '2', '3', '5', '12']
    heights = sorted((x, y, t) for x, y, t in found if 136 < y < 160 and re.fullmatch(r'\d+ FT', t))
    assert [t for _, _, t in heights] == ['1200 FT', '1200 FT', '1000 FT', '700 FT', '400 FT']
    for (x, _, height), nm, beside in zip(heights, ('12', '5', '3', '2', '1'), (0, 0, 1.1, 1.1, 1.1)):
        assert x == pytest.approx(axis[nm] + beside, abs=0.01), height
    ys = [y for _, y, _ in heights]
    assert ys[0] == ys[1] < ys[2] < ys[3] < ys[4]


def test_the_weather_of_t_1_and_t_2_does_not_overlap(pages):
    def limit(stem, pattern):
        (value,), = [m for _, _, t in texts(pages[stem]) if (m := re.findall(pattern, t))]
        return int(value)

    for what, unit in (('CEILING', 'FT'), ('VISIBILITY', 'NM')):
        case_1 = limit('T-1_Harrier_Case_I', rf'^{what} ABOVE (\d+) {unit}$')
        case_3 = limit('T-2_Harrier_Case_III', rf'{what} BELOW (\d+) {unit}$')
        assert case_1 >= case_3, what


# ---------- the published pages ----------
def test_the_published_directory_holds_the_six_pdfs_only():
    assert sorted(p.name for p in PUBLISHED.iterdir()) == sorted(f'{s}.pdf' for s in STEMS)


# ---------- the command ----------
def test_the_command_writes_the_same_bytes_twice(tmp_path):
    files = sorted(f'{s}.{e}' for s in STEMS for e in ('pdf', 'png', 'svg'))
    for name in ('one', 'two'):
        assert build_ship_approaches.main(['--out', str(tmp_path / name)]) == 0
        assert sorted(p.name for p in (tmp_path / name).iterdir()) == sorted(files + [build_ship_approaches.ZIP_NAME])
    with zipfile.ZipFile(tmp_path / 'one' / build_ship_approaches.ZIP_NAME) as z:
        assert z.namelist() == files
        for f in files:
            assert z.read(f) == (tmp_path / 'one' / f).read_bytes()
    for f in files + [build_ship_approaches.ZIP_NAME]:
        assert (tmp_path / 'one' / f).read_bytes() == (tmp_path / 'two' / f).read_bytes(), f


def without(deck_id):
    data = copy.deepcopy(DATA)
    data['decks'] = [d for d in data['decks'] if d['id'] != deck_id]
    return data


def without_runway(deck_id):
    data = copy.deepcopy(DATA)
    del next(d for d in data['decks'] if d['id'] == deck_id)['runway']
    return data


def without_spot(deck_id, name):
    """The data without this spot and those after it: spot names run from 1 without a gap."""
    data = copy.deepcopy(DATA)
    deck = next(d for d in data['decks'] if d['id'] == deck_id)
    spots = [s['spot'] for s in deck['helicopter_spots']]
    del deck['helicopter_spots'][spots.index(name):]
    return data


INVALID = {
    'not json': '{',
    'format': {**DATA, 'format': 'dcs-decks-v2'},
    'no nimitz': without('nimitz'),
    'no tarawa': without('tarawa'),
    'nimitz without a runway': without_runway('nimitz'),
    'tarawa without H7': without_spot('tarawa', 'H7'),
}


@pytest.mark.parametrize('case', sorted(INVALID))
def test_invalid_data_stops_the_command_and_writes_nothing(tmp_path, capsys, case):
    data = INVALID[case]
    src = tmp_path / 'decks.json'
    src.write_text(data if isinstance(data, str) else json.dumps(data), encoding='utf-8')
    assert build_ship_approaches.main(['--decks', str(src), '--out', str(tmp_path / 'out')]) == 1
    assert capsys.readouterr().err
    assert [p.name for p in tmp_path.iterdir()] == ['decks.json']


def test_an_existing_output_directory_is_never_overwritten(tmp_path, capsys):
    out = tmp_path / 'out'
    out.mkdir()
    (out / 'kept.txt').write_text('kept', encoding='utf-8')
    assert build_ship_approaches.main(['--out', str(out)]) == 1
    assert 'already exists' in capsys.readouterr().err
    assert [p.name for p in out.iterdir()] == ['kept.txt']
