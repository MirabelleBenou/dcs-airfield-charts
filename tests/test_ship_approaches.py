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
STEMS = ['CV-1_Case_I', 'CV-2_Case_II', 'CV-3_Case_III', 'H-1_Helicopters', 'T-1_Harrier_Case_I']
SVG = '{http://www.w3.org/2000/svg}'


@pytest.fixture(scope='module')
def pages():
    return dict(ship_approaches.draw_all(SHIPS))


def texts(svg):
    """[(x, y, text)] of the texts of a page, halo copies left out."""
    return [(float(t.get('x')), float(t.get('y')), html.unescape(t.text))
            for t in ET.fromstring(svg.encode('utf-8')).iter(f'{SVG}text') if t.get('class') != 'halo']


# ---------- the pages ----------
def test_the_five_pages(pages):
    assert list(pages) == STEMS
    for stem, svg in pages.items():
        assert ship_approaches.VERSION in [t for _, _, t in texts(svg)], stem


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


# ---------- the published pages ----------
def test_the_published_directory_holds_the_five_pdfs_only():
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


INVALID = {
    'not json': '{',
    'format': {**DATA, 'format': 'dcs-decks-v2'},
    'no nimitz': without('nimitz'),
    'no tarawa': without('tarawa'),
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
