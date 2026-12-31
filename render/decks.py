"""Deck plans of the aircraft carriers and helicopter ships: reads `decks.json` (format `dcs-decks-v1`), checks it and draws
one A5 page per deck.

Frame of the data: metres from the ship point given by DCS; `ahead` positive toward the bow, `starboard` positive to
starboard; every outline is a list of `[ahead, starboard]` pairs. On the page the bow is up and starboard is to the right.
"""
import json
import math
from dataclasses import dataclass

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from . import marque, page
from .fonts import CAP_HEIGHT, pt, text_width
from .svgdoc import BAND, BUILD, INK, INK2, PAVE, TAXI, Doc, circle, line, path_d, rect, text, with_halo

FORMAT = 'dcs-decks-v1'
VERSION = 'v1'
# deck id -> stem of the page files (`<stem>_deck.pdf`)
NAMES = {
    'tarawa': 'Tarawa', 'invincible': 'Invincible', 'kuznetsov': 'Kuznetsov', 'kuznetsov_2017': 'Kuznetsov_2017',
    'nimitz': 'Nimitz_class', 'forrestal': 'Forrestal', 'essex': 'Essex', 'veinticinco_de_mayo': 'Veinticinco_de_Mayo',
    'atlantic_conveyor': 'Atlantic_Conveyor', 'type_071': 'Type_071',
}
SUBTITLES = {'nimitz': 'DECK PLAN \u00b7 CVN-71 TO CVN-75'}
# decks without any helicopter mission number: what the game did in our test
_NO_MI24 = 'HELICOPTER SPOT: in our test, DCS placed no Mi-24P on this ship'
HELICOPTER_NOTES = {
    'atlantic_conveyor': 'HELICOPTER SPOT: leave the parking number empty. In our test, DCS placed only one Mi-24P, on H1',
    'essex': _NO_MI24,
    'type_071': _NO_MI24,
}
LINE_KINDS = ('tram', 'ski_jump', 'catapult', 'wire')
ANCHORS = ('start', 'middle', 'end')
FOOTER_LEFT = 'DCS AIRFIELD CHARTS \u00b7 data: DCS World files and screenshots (Eagle Dynamics)'

# page geometry, mm
X0, X1, PAGE_W = page.X0, page.X1, page.PAGE_W
FRAME = (11.0, 38.0, 137.0, 183.5)
PLAN_BOX = (13.0, 40.0, 91.5, 181.0)          # left part of the frame: hull, names and labels
TABLE_X, TABLE_Y, TABLE_RIGHT = 93.5, 46.0, 134.0
SCALE_X, SCALE_Y = 94.0, 174.0
LEGEND_SYMBOL_Y = (186.8, 190.7, 194.5, 198.2)

NAME_SIZE = pt(7.6)
LABEL_SIZE = pt(5.6)
HELI_R, AIRCRAFT_R, AIRCRAFT_RING, OTHER_R, OTHER_RING = 1.0, 0.6, 0.85, 0.35, 0.65
HELI_RUNWAY_DISC, HELI_RUNWAY_R = HELI_R + 0.18, 0.72     # on the runway: a white disc, the open circle inside it
CROSS = 1.3
CATAPULT_GREY = '#8C8C8C'
CLEAR = 0.9                                   # a name closer than this to another dot reads as its name


class DeckError(Exception):
    """The deck data is invalid: nothing is written."""


# ---------- reading and checking ----------
def _require(cond, where, what):
    if not cond:
        raise DeckError(f'{where}: {what}')


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _point(v, where):
    _require(isinstance(v, list) and len(v) == 2 and all(_number(c) for c in v), where, 'a point must be [ahead, starboard]')


def _polygon(v, where):
    _require(isinstance(v, list) and len(v) >= 3, where, 'a polygon needs at least three points')
    for p in v:
        _point(p, where)
    poly = Polygon(v)
    _require(poly.is_valid and poly.area > 0, where, 'the polygon must be simple and not empty')


def _mission_number(v):
    return v is None or (isinstance(v, int) and not isinstance(v, bool) and v > 0)


def _spots(spots, prefix, where):
    _require(isinstance(spots, list), where, 'must be a list')
    for i, s in enumerate(spots, 1):
        _require(isinstance(s, dict) and s.get('spot') == f'{prefix}{i}', where, f'spot {i} must be named {prefix}{i}')
        _require(_number(s.get('ahead')) and _number(s.get('starboard')), where, f'{prefix}{i} needs ahead and starboard')
        _require('mission_number' in s and _mission_number(s['mission_number']), where,
                 f'{prefix}{i}: mission_number must be a positive integer or null')


def _check_deck(d, where):
    keys = ('id', 'dcs_types', 'code', 'title', 'deck_height', 'length', 'outline', 'island', 'lines', 'lifts', 'pads', 'labels',
            'helicopter_spots', 'aircraft', 'aircraft_spots', 'other_aircraft_spots')
    missing = [k for k in keys if k not in d]
    _require(not missing, where, f'missing field(s): {", ".join(missing)}')
    _require(isinstance(d['dcs_types'], list) and d['dcs_types'] and all(isinstance(t, str) and t for t in d['dcs_types']),
             where, 'dcs_types must be a list of type names')
    _require(isinstance(d['code'], str) and isinstance(d['title'], str) and d['title'], where, 'code and title must be texts')
    _require(_number(d['deck_height']), where, 'deck_height must be a number')
    _polygon(d['outline'], f'{where} outline')
    ahead = [p[0] for p in d['outline']]
    _require(isinstance(d['length'], int) and abs(d['length'] - (max(ahead) - min(ahead))) <= 0.5, where,
             'length must be the extent of the outline, to the metre')
    for k in ('island', 'lifts'):
        _require(isinstance(d[k], list), where, f'{k} must be a list of polygons')
        for poly in d[k]:
            _polygon(poly, f'{where} {k}')
    runway = d.get('runway')
    if runway is not None:
        _require(isinstance(runway, dict) and 'polygon' in runway and 'centerline' in runway, where,
                 'runway needs polygon and centerline')
        _polygon(runway['polygon'], f'{where} runway')
        _require(isinstance(runway['centerline'], list) and len(runway['centerline']) == 2, where, 'centerline needs two points')
        for p in runway['centerline']:
            _point(p, f'{where} centerline')
    for ln in d['lines']:
        _require(isinstance(ln, dict) and ln.get('kind') in LINE_KINDS, where, f'line kind must be one of {", ".join(LINE_KINDS)}')
        _require(isinstance(ln.get('points'), list) and len(ln['points']) >= 2, where, 'a line needs at least two points')
        for p in ln['points']:
            _point(p, f'{where} lines')
    for pad in d['pads']:
        _require(isinstance(pad, list) and len(pad) == 3 and all(_number(v) for v in pad) and pad[2] > 0, where,
                 'a pad must be [ahead, starboard, radius]')
    for lb in d['labels']:
        _require(isinstance(lb, dict) and isinstance(lb.get('text'), str) and lb['text'] and lb.get('anchor') in ANCHORS, where,
                 'a label needs text, at and anchor')
        _point(lb.get('at'), f'{where} labels')
    _spots(d['helicopter_spots'], 'H', f'{where} helicopter_spots')
    _spots(d['aircraft_spots'], 'A', f'{where} aircraft_spots')
    _require(isinstance(d['other_aircraft_spots'], list), where, 'other_aircraft_spots must be a list')
    for p in d['other_aircraft_spots']:
        _point(p, f'{where} other_aircraft_spots')
    if d['aircraft_spots']:
        _require(isinstance(d['aircraft'], str) and d['aircraft'], where, 'aircraft must name the aircraft of the aircraft spots')
        numbers = [s['mission_number'] for s in d['aircraft_spots']]
        _require(numbers == list(range(1, len(numbers) + 1)), where, 'aircraft mission numbers must run from 1 without a gap')
    numbers = [s['mission_number'] for s in d['helicopter_spots']]
    n = sum(v is not None for v in numbers)
    _require(numbers == list(range(1, n + 1)) + [None] * (len(numbers) - n), where,
             'helicopter mission numbers must run from 1 without a gap, then be null')
    if d['helicopter_spots'] and not n:
        _require(d['id'] in HELICOPTER_NOTES, where, 'no helicopter mission number and no legend text for this deck')


def check(data):
    """Raises `DeckError` unless `data` is a valid `dcs-decks-v1` document."""
    _require(isinstance(data, dict) and data.get('format') == FORMAT, 'decks', f'format must be {FORMAT}')
    _require(isinstance(data.get('source'), str) and data['source'], 'decks', 'source is missing')
    decks = data.get('decks')
    _require(isinstance(decks, list) and decks, 'decks', 'the list of decks is empty')
    ids, types = set(), set()
    for d in decks:
        _require(isinstance(d, dict) and d.get('id') in NAMES, 'decks', f'unknown deck id: {d.get("id") if isinstance(d, dict) else d!r}')
        where = d['id']
        _require(where not in ids, where, 'duplicate id')
        ids.add(where)
        _check_deck(d, where)
        for t in d['dcs_types']:
            _require(t not in types, where, f'duplicate DCS type {t}')
            types.add(t)


def load(path):
    """Reads and checks a `decks.json` file."""
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise DeckError(f'{path}: cannot be read ({type(e).__name__}: {e})') from None
    check(data)
    return data


# ---------- layout of the plan ----------
@dataclass
class Item:
    """A text of the plan, positioned relative to the ship point (mm on the page)."""
    s: str
    x: float
    y: float                      # baseline
    size: float
    weight: str
    fill: str
    anchor: str

    def bounds(self):
        w = text_width(self.s, self.weight, self.size)
        left = self.x - {'start': 0.0, 'middle': w / 2, 'end': w}[self.anchor]
        return left, self.y - CAP_HEIGHT * self.size, left + w, self.y


@dataclass
class Plan:
    scale: float                  # mm per metre
    cx: float                     # page position of the ship point
    cy: float
    names: list                   # Item of each spot name
    labels: list                  # Item of each label, `BOW` included
    collisions: list              # names that could not be kept clear (empty on the delivered pages)

    def q(self, ahead, starboard):
        return self.cx + starboard * self.scale, self.cy - ahead * self.scale


def _spot_rows(deck):
    return deck['helicopter_spots'], deck['aircraft_spots']


def _discs(deck, sc):
    """The dots of the plan as (x, y, radius), relative to the ship point."""
    heli, planes = _spot_rows(deck)
    out = [(s['starboard'] * sc, -s['ahead'] * sc, HELI_R + 0.18) for s in heli]
    out += [(s['starboard'] * sc, -s['ahead'] * sc, AIRCRAFT_RING) for s in planes]
    out += [(st * sc, -a * sc, OTHER_R) for a, st in deck['other_aircraft_spots']]
    return out


def _candidates(x, y, port):
    """Places of a spot name around its dot, the outer side of the ship first: (x, baseline, anchor)."""
    right, left = (x + 1.7, y + 0.95, 'start'), (x - 1.7, y + 0.95, 'end')
    sides = [left, right] if port else [right, left]
    return sides + [(x, y - 1.6, 'middle'), (x, y + 3.5, 'middle'),
                    (x + 1.2, y - 0.9, 'start'), (x - 1.2, y - 0.9, 'end'), (x + 1.2, y + 2.8, 'start'), (x - 1.2, y + 2.8, 'end')]


def _labels(deck, sc):
    out = [Item(lb['text'], lb['at'][1] * sc, -lb['at'][0] * sc + 0.7, LABEL_SIZE, 'regular', INK2, lb['anchor'])
           for lb in deck['labels']]
    bow = max(p[0] for p in deck['outline'])
    tip = [p[1] for p in deck['outline'] if p[0] >= bow - 0.5]
    out.append(Item('BOW', (min(tip) + max(tip)) / 2 * sc, -bow * sc - 2.2, LABEL_SIZE, 'regular', INK2, 'middle'))
    return out


def _place_names(deck, sc, labels):
    """Puts every spot name on a side of its dot where it covers neither another name, nor a label, nor a dot."""
    discs = _discs(deck, sc)
    taken = [box(*it.bounds()) for it in labels]
    cross = box(-CROSS, -CROSS, CROSS, CROSS)
    island = unary_union([Polygon([(st * sc, -a * sc) for a, st in poly]) for poly in deck['island']])
    names, collisions = [], []
    heli, planes = _spot_rows(deck)
    spots = heli + planes
    spots = sorted(spots, key=lambda s: (s['mission_number'] is None, s['spot'][0] != 'H'))
    for s in spots:
        x, y = s['starboard'] * sc, -s['ahead'] * sc
        numbered = s['mission_number'] is not None
        best = None
        for rank, (tx, ty, anchor) in enumerate(_candidates(x, y, s['starboard'] < 0)):
            it = Item(s['spot'], tx, ty, NAME_SIZE, 'bold' if numbered else 'regular', INK if numbered else INK2, anchor)
            b = box(*it.bounds())
            hard = sum(b.buffer(0.2).intersects(o) for o in taken)
            gaps = [b.distance(Point(dx, dy)) - r for dx, dy, r in discs if (dx, dy) != (x, y)]
            hard += sum(g < 0.1 for g in gaps)
            hard += b.intersects(cross)
            score = (hard, any(g < CLEAR for g in gaps), b.intersects(island), rank)
            if best is None or score < best[0]:
                best = (score, it, b)
        if best[0][0]:
            collisions.append(s['spot'])
        names.append(best[1])
        taken.append(best[2])
    return names, collisions


def _extent(deck, sc, names, labels):
    pts = [(st * sc, -a * sc) for a, st in deck['outline']]
    for poly in deck['island']:
        pts += [(st * sc, -a * sc) for a, st in poly]
    for x, y, r in _discs(deck, sc):
        pts += [(x - r, y - r), (x + r, y + r)]
    for it in names + labels:
        x0, y0, x1, y1 = it.bounds()
        pts += [(x0 - 0.35, y0 - 0.35), (x1 + 0.35, y1 + 0.35)]          # 0.35 mm: half of the halo
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def plan(deck):
    """The largest scale at which the hull, its names and its labels fit the left part of the frame."""
    bx0, by0, bx1, by1 = PLAN_BOX
    ahead = [p[0] for p in deck['outline']]
    starboard = [p[1] for p in deck['outline']]
    top = min((by1 - by0) / (max(ahead) - min(ahead)), (bx1 - bx0) / (max(starboard) - min(starboard)))
    for step in range(200):
        sc = top * (1 - step * 0.005)
        labels = _labels(deck, sc)
        names, collisions = _place_names(deck, sc, labels)
        x0, y0, x1, y1 = _extent(deck, sc, names, labels)
        if x1 - x0 <= bx1 - bx0 and y1 - y0 <= by1 - by0:
            cx, cy = (bx0 + bx1) / 2 - (x0 + x1) / 2, (by0 + by1) / 2 - (y0 + y1) / 2
            for it in names + labels:
                it.x += cx
                it.y += cy
            return Plan(sc, cx, cy, names, labels, collisions)
    raise DeckError(f'{deck["id"]}: the plan does not fit the frame')


# ---------- drawing ----------
def legend_lines(deck):
    """The legend of the page: (symbol, text); a line whose object the ship does not have is left out."""
    out = []
    heli, planes = _spot_rows(deck)
    if heli:
        n = sum(s['mission_number'] is not None for s in heli)
        out.append(('heli', f'HELICOPTER SPOT: H1 to H{n} = parking number in the mission. H{n + 1} and up: leave the number '
                            'empty, DCS fills them in this order' if n else HELICOPTER_NOTES[deck['id']]))
    if planes:
        out.append(('aircraft', f'AIRCRAFT SPOT: A1 to A{len(planes)} = parking number in the mission, read in the game with '
                                f'the {deck["aircraft"]}'))
    if deck['other_aircraft_spots']:
        out.append(('other', 'OTHER AIRCRAFT SPOT, without a known number'))
    out.append(('point', 'SHIP POINT: origin of the distances'))
    return out


def banner(deck):
    heli, planes = _spot_rows(deck)
    metres = lambda m: f'{m:.0f} M ({m * 3.28084:.0f} FT)'
    out = [f'LENGTH {metres(deck["length"])}', f'DECK {metres(deck["deck_height"])}', f'HELICOPTER SPOTS {len(heli)}']
    total = len(planes) + len(deck['other_aircraft_spots'])
    if total:
        out.append(f'AIRCRAFT SPOTS {total}')
    return out


def signed(v):
    """A distance of the table: whole metres with its sign (zero is `+0`)."""
    n = round(v)
    return f'{n:+d}'.replace('-', '\u2212')


def _cross(x, y):
    """The ship point: a black cross on a white one, to be seen on the angled deck and on the superstructures."""
    def bars(half, stroke, width):
        return line(x - half, y, x + half, y, stroke, width) + line(x, y - half, x, y + half, stroke, width)

    return bars(CROSS + 0.2, '#FFFFFF', 0.75) + bars(CROSS, INK, 0.25)


def _header(doc, deck):
    H = 'Header'
    add = doc.add
    if deck['code']:
        add(H, text(X0, 11.4, deck['code'], pt(13), 'bold'))
    add(H, text(X0, 14.7, 'ANY THEATRE \u00b7 DCS', pt(6.5), 'regular', INK2))
    add(H, text(PAGE_W / 2, 11.9, deck['title'], pt(15), 'bold', INK, 'middle', spacing=1.1))
    add(H, text(PAGE_W / 2, 15.0, SUBTITLES.get(deck['id'], 'DECK PLAN'), pt(6.5), 'regular', INK2, 'middle', spacing=0.8))
    add(H, text(X1, 11.4, 'DECK', pt(13), 'bold', INK, 'end'))
    add(H, text(X1, 14.7, VERSION, pt(6.5), 'regular', INK2, 'end'))
    add(H, line(X0, 17.1, X1, 17.1, INK, 0.5))
    items = banner(deck)
    widths = [text_width(s, 'bold', pt(7.2)) for s in items]
    gap = (X1 - X0 - sum(widths)) / (len(items) - 1)
    x = X0
    for s, w in zip(items, widths):
        add(H, text(x, 21.2, s, pt(7.2), 'bold'))
        x += w + gap
    add(H, line(X0, 22.8, X1, 22.8, INK, 0.25))
    bands = ((23.8, 'SHIP RADIO', (('TOWER', 44), ('MARSHAL', 76), ('LSO', 110))),
             (30.0, 'SHIP NAVAIDS', (('TACAN', 44), ('ICLS', 76), ('SHIP HDG', 110))))
    for y, name, cells in bands:
        add(H, rect(X0, y, X1 - X0, 5.2, BAND))
        add(H, text(7.5, y + 3.6, name, pt(7.6), 'bold'))
        for label, xx in cells:
            add(H, text(xx, y + 3.6, label, pt(5.6), 'regular', INK2))
            add(H, line(xx + text_width(label, 'regular', pt(5.6)) + 1.4, y + 4.0, xx + 30, y + 4.0, INK2, 0.2))


def _ship(doc, deck, pl):
    add = doc.add

    def ring(poly):
        return path_d([[pl.q(*p) for p in poly]])

    def seg(points, stroke, width, dash=''):
        d = ' '.join(f'{x:.2f},{y:.2f}' for x, y in (pl.q(*p) for p in points))
        extra = f' stroke-dasharray="{dash}"' if dash else ''
        return f'<polyline points="{d}" fill="none" stroke="{stroke}" stroke-width="{width}"{extra}/>'

    add('Pavement', f'<path d="{ring(deck["outline"])}" fill="{PAVE}"/>')
    runway = deck.get('runway')
    if runway:
        add('Runways', f'<path d="{ring(runway["polygon"])}" fill="{INK}"/>')
        add('Runway markings', seg(runway['centerline'], '#FFFFFF', 0.4, '2.2 1.5'))
    for a, s, r in deck['pads']:
        x, y = pl.q(a, s)
        add('Runway markings', circle(x, y, r * pl.scale, 'none', '#FFFFFF', 0.5))
    for ln in deck['lines']:
        kind, points = ln['kind'], ln['points']
        if kind == 'tram':
            add('Runway markings', seg(points, TAXI, 0.9))
            add('Runway markings', seg(points, '#FFFFFF', 0.2, '1.6 1.2'))
        elif kind == 'ski_jump':
            add('Runway markings', seg(points, TAXI, 0.7, '2.2 1.2'))
        elif kind == 'catapult':
            add('Runway markings', seg(points, CATAPULT_GREY, 0.5))
        else:
            add('Runway markings', seg(points, '#FFFFFF', 0.25))
    for poly in deck['lifts']:
        add('Runway markings', f'<path d="{ring(poly)}" fill="none" stroke="{INK2}" stroke-width="0.25"/>')
    for poly in deck['island']:
        add('Buildings', f'<path d="{ring(poly)}" fill="{BUILD}"/>')
    add('Navaids', _cross(*pl.q(0, 0)))


def _spots_on_plan(doc, deck, pl):
    add = doc.add
    runway = Polygon(deck['runway']['polygon']) if deck.get('runway') else None
    heli, planes = _spot_rows(deck)

    def on_runway(a, s):
        return runway is not None and runway.distance(Point(a, s)) < 1.5

    for a, s in deck['other_aircraft_spots']:
        x, y = pl.q(a, s)
        if on_runway(a, s):
            add('Parking', circle(x, y, OTHER_RING, '#FFFFFF'))
        add('Parking', circle(x, y, OTHER_R, INK2))
    for sp in planes:
        x, y = pl.q(sp['ahead'], sp['starboard'])
        add('Parking', circle(x, y, AIRCRAFT_RING, '#FFFFFF'))
        add('Parking', circle(x, y, AIRCRAFT_R, INK))
    for sp in heli:
        x, y = pl.q(sp['ahead'], sp['starboard'])
        if on_runway(sp['ahead'], sp['starboard']):
            add('Parking', circle(x, y, HELI_RUNWAY_DISC, '#FFFFFF'))
            add('Parking', circle(x, y, HELI_RUNWAY_R, '#FFFFFF', INK, 0.3))
        else:
            add('Parking', circle(x, y, HELI_R, '#FFFFFF', INK, 0.35))
    for it in pl.names:
        add('Parking numbers', with_halo(text(it.x, it.y, it.s, it.size, it.weight, it.fill, it.anchor)))
    on_page = Polygon([pl.q(*p) for p in deck['runway']['polygon']]) if runway is not None else None
    for it in pl.labels:
        label = text(it.x, it.y, it.s, it.size, it.weight, it.fill, it.anchor)
        if on_page is not None and on_page.intersects(box(*it.bounds())):
            label = with_halo(label)
        add('Towns', label)


def _table(doc, deck):
    G = 'Insets'
    add = doc.add
    x, y, right = TABLE_X, TABLE_Y, TABLE_RIGHT
    add(G, text(x, y, 'SPOTS', pt(7.6), 'bold'))
    add(G, text(right, y, 'METRES FROM THE SHIP POINT', pt(4.9), 'regular', INK2, 'end'))
    add(G, line(x, y + 1.2, right, y + 1.2, INK, 0.25))
    y += 4.4
    add(G, text(x, y, 'SPOT', pt(5.2), 'regular', INK2))
    add(G, text(x + 18, y, 'AHEAD', pt(5.2), 'regular', INK2, 'end'))
    add(G, text(right, y, 'STARBOARD', pt(5.2), 'regular', INK2, 'end'))
    heli, planes = _spot_rows(deck)
    for sp in heli + planes:
        if planes and sp is planes[0] and heli:
            y += 1.6
        y += 3.7
        numbered = sp['mission_number'] is not None
        add(G, text(x, y, sp['spot'], pt(7), 'bold' if numbered else 'regular', INK if numbered else INK2))
        add(G, text(x + 18, y, signed(sp['ahead']), pt(7), 'regular', INK, 'end'))
        add(G, text(right, y, signed(sp['starboard']), pt(7), 'regular', INK, 'end'))


def _scale_bar(doc, sc):
    G = 'Insets'
    add = doc.add
    bx, by = SCALE_X, SCALE_Y
    add(G, line(bx, by, bx + 50 * sc, by, INK, 0.4))
    for m in (0, 25, 50):
        add(G, line(bx + m * sc, by, bx + m * sc, by + 1.5, INK, 0.3))
        add(G, text(bx + m * sc, by + 4.3, f'{m} M' if m == 50 else str(m), pt(5.6), 'regular', INK, 'middle'))
    hundred_feet = 100 / 3.28084
    for m, label in ((0, '0'), (hundred_feet, '100 FT')):
        add(G, line(bx + m * sc, by, bx + m * sc, by - 1.5, INK, 0.3))
        add(G, text(bx + m * sc, by - 2.4, label, pt(5.6), 'regular', INK, 'middle'))


def _legend(doc, deck):
    L = 'Runway table'
    add = doc.add
    for (symbol, s), y in zip(legend_lines(deck), LEGEND_SYMBOL_Y):
        cx = X0 + 1.4
        if symbol == 'heli':
            add(L, circle(cx, y, HELI_R, '#FFFFFF', INK, 0.35))
        elif symbol == 'aircraft':
            add(L, circle(cx, y, AIRCRAFT_R, INK))
        elif symbol == 'other':
            add(L, circle(cx, y, OTHER_R, INK2))
        else:
            add(L, line(cx - 1, y, cx + 1, y, INK, 0.25))
            add(L, line(cx, y - 1, cx, y + 1, INK, 0.25))
        add(L, text(X0 + 4, y + (0.8 if symbol == 'point' else 1.0), s, pt(6.3), 'regular', INK2))


def _footer(doc):
    L = 'Footer'
    doc.add(L, line(X0, page.FOOTER_RULE_Y, X1, page.FOOTER_RULE_Y, INK, 0.5))
    doc.add(L, text(X0 + marque.TEXT_SHIFT_MM, page.FOOTER_Y, FOOTER_LEFT, pt(6.1), 'regular', INK2))
    doc.add(L, text(X1, page.FOOTER_Y, page.FOOTER_RIGHT, pt(6.1), 'bold', INK, 'end'))
    doc.add(L, marque.block())


def draw(deck):
    """The SVG page of a checked deck."""
    pl = plan(deck)
    doc = Doc(title=f'{deck["title"]} - deck plan')
    doc.add('Background', rect(0, 0, PAGE_W, page.PAGE_H, '#FFFFFF'))
    _header(doc, deck)
    doc.add('Frame & grid', rect(FRAME[0], FRAME[1], FRAME[2] - FRAME[0], FRAME[3] - FRAME[1], 'none', INK, 0.35))
    _ship(doc, deck, pl)
    _spots_on_plan(doc, deck, pl)
    _table(doc, deck)
    _scale_bar(doc, pl.scale)
    _legend(doc, deck)
    _footer(doc)
    return doc.render()


def overlaps(deck):
    """Texts of the plan that cover another text or a dot (used by the tests): a list of (text, what it covers)."""
    pl = plan(deck)
    items = pl.names + pl.labels
    out = []
    discs = [(x + pl.cx, y + pl.cy, r) for x, y, r in _discs(deck, pl.scale)]
    for i, a in enumerate(items):
        b = box(*a.bounds())
        out += [(a.s, other.s) for other in items[i + 1:] if b.intersects(box(*other.bounds()))]
        out += [(a.s, 'a dot') for x, y, r in discs if b.distance(Point(x, y)) < r]
    return out
