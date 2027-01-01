"""Approach pages of the ships, one A5 page per procedure, good for every theatre.

CV-1, CV-2 and CV-3 (Case I, II and III to the carriers), H-1 (helicopters to any flat deck), T-1 and T-2 (AV-8B to the
Tarawa, Case I and Case III).
The hull, the island and the angled deck come from `decks.json` (`render/decks.py`); no ship shape is written here.

Each number of a procedure is a named constant, written once: the plan, the profile and the tables compose their texts
from it. In the plans, `point(ahead, starboard)` takes nautical miles from the ship; `ahead` is up on the page.
"""
import math

from . import decks, export, marque, page
from .fonts import pt, text_width
from .svgdoc import BAND, INK, INK2, PAVE, Doc, circle, line, path_d, rect, text, with_halo

VERSION = 'v1'
FOOTER_LEFT = 'DCS AIRFIELD CHARTS · procedures: public guides; deck: DCS World (Eagle Dynamics)'
X0, X1, PAGE_W = page.X0, page.X1, page.PAGE_W
WHITE, HULL, ISLAND, CLOUD, SECTOR = '#FFFFFF', '#9A9A9A', '#4A4A4A', '#ECECEC', '#F1F1F1'
BOLD, REGULAR = 'bold', 'regular'
LARGE, MEDIUM, SMALL = pt(6.6), pt(5.8), pt(5.3)

# ---------- the carriers (CV-1, CV-2, CV-3) ----------
DECK_ANGLE = 9                  # degrees: the angled deck, left of the BRC
GLIDE_PATH_DEG = 3.5
VISIBILITY_NM = 5               # Case I and II above it, Case III below
CASE_1_CEILING_FT = 3000
CASE_2_CEILING_FT = 1000        # Case III below it

INITIAL_NM, INITIAL_FT = 3, 800
BREAK_FT = 800
ABEAM_FT = 600
ABEAM_NM = '1¼ TO 1½'
GROOVE_NM = 0.75
BOLTER_FT = 600                 # Case I and II: climb, parallel to the BRC
SEE_YOU_NM = 10

HOLD_DIAMETER_NM = 5
STACK_FT = (2000, 3000, 4000)   # flight 1, the lowest, first
STACK_STEP_FT = 1000
BREAK_INTERVAL_S = '15-20'
NO_BREAK_NM, NO_BREAK_LIMIT_NM, NO_BREAK_CLIMB_FT = 4, 5, 1200

LEVEL_FT = 1200
LEVEL_BY_NM = 11.5              # where the plans and profiles draw the level-off
CASE_2_DESCENT_NM = 6           # where the CV-2 profile draws the start of the descent from the level-off
PLATFORM_FT, PLATFORM_FT_MIN = 5000, 2000
PLATFORM_NM = 20                # where the plans and profiles draw the platform
GROOVE_DRAWN_FT = 430           # where the CV-1 profile draws the start of the groove

MARSHAL_STEP_FT, MARSHAL_STEP_NM = 1000, 1     # one step up the stack, one step further out
MARSHAL_STACK_FT = tuple(range(6000, 14000, MARSHAL_STEP_FT))
MARSHAL_BASE_NM = 15            # holding distance = altitude / 1000 + this
MARSHAL_MIN, MARSHAL_LEG_MIN, PUSH_INTERVAL_MIN = 6, 1, 1
PUSH_KT, PUSH_FT_MIN = 250, 4000
SLOW_DOWN_NM, GEAR_NM, APPROACH_SPEED_NM = 10, 8, 6
GLIDE_PATH_NM = 3
NEEDLES_LOCK_NM = 6
BALL_NM, LATE_WAVEOFF_NM = 0.75, 0.5
BOLTER_3_FT, BOLTER_3_KT = 1200, 150
BOLTER_3_TURN_NM = (4, 8)
CLOSURE_KT = (100, 110, 120, 130, 140)
FT_MIN_PER_KT = 101.27          # one knot, in feet per minute

# ---------- helicopters (H-1) ----------
LOW_M, LOW_FT = 90, 300
HIGH_M, HIGH_FT = 300, 1000
LOW = f'{LOW_M} M · {LOW_FT} FT'
HIGH = f'{HIGH_M} M · {HIGH_FT} FT'
HELO_CEILING_M, HELO_CEILING_FT = 300, 1000
HELO_VISIBILITY = '6 KM · 3 NM'
HELO_SPEED_KMH, HELO_SPEED_KT = 150, 80
FIRST_CALL = '90 KM · 50 NM'
TOWER_RANGE = '9 KM · 5 NM'
STARBOARD_DELTA_NM, STARBOARD_DELTA_KM = (1, 3), (2, 6)
PORT_DELTA_NM, PORT_DELTA_KM = (3, 5), (6, 9)
DELTA_BEARINGS = (45, 110)      # the starboard Delta stays between these, relative to the BRC
ASTERN_BEARINGS = (225, 315)
SPOT_LINE_DEG = 45
HELO_PLAN = (81.0, 85.0, 10.4)   # the H-1 plan: ship point on the page (mm) and mm per NM

# ---------- AV-8B on the Tarawa (T-1, T-2) ----------
HARRIER_CEILING_FT, HARRIER_VISIBILITY_NM = 3000, 5     # T-1: Case I above them
HARRIER_CASE_1_VERSION = 'v2'
HARRIER_MANUAL_PAGES = (357, 366)       # manual of the AV-8B N/A module; the weather limits are on the first
HOVER_WEIGHT_LB = 20500
GATE_NM, GATE_FT = 12, 1200
HARRIER_INITIAL_NM, HARRIER_PATTERN_FT, HARRIER_ABEAM_FT = 3, 800, 600
HARRIER_BREAK_KT, HARRIER_BREAK_S = 350, 10
HARRIER_ABEAM_NM, HARRIER_ABEAM_DRAWN_NM = '0.8 TO 1.0', 0.9
# the plan gives a range, the profile a value taken in it
NINETY_RANGE_FT, NINETY_FT = '400 TO 450', 425
GROOVE_RANGE_FT, GROOVE_FT = '300 TO 325', 310
SPOT_RANGE_FT, SPOT_FT = '100 TO 120', 110
HARRIER_GROOVE_NM = '½ TO ¾'
HARRIER_GLIDE_DEG = 3
HOVER_FT = 50
HARRIER_SPOT = 'H7'             # the Tarawa spot drawn on T-1, read from decks.json
TURN_IN_WIND_KT = (10, 20)
TURN_IN_LATE_S = '2 to 4'
DESCENT_FT_MIN = '300 to 400'
GROUND_EFFECT_FT = 20
HARRIER_MARSHAL_BASE_NM, HARRIER_MARSHAL_EXAMPLE_FT = 15, 7000
HARRIER_SHIPS_NOTE = 'For the AV-8B on the Tarawa. Distances from the ship, which moves.'

# T-2, Case III
HARRIER_CASE_3_CEILING_FT, HARRIER_CASE_3_VISIBILITY_NM = 1000, 5     # Case III below them
HARRIER_STACK_FT = tuple(range(6000, 14000, MARSHAL_STEP_FT))
HARRIER_CHECKS_NM = 5           # level at the gate height down to here, landing checks done
# (DME in NM, height in ft) of the final, from the end of the level leg
HARRIER_FINAL = ((HARRIER_CHECKS_NM, GATE_FT), (3, 1000), (2, 700), (1, 400))
HARRIER_RADALT_FT = 400
HARRIER_HOVER_STOP_NM = (0.5, 0.8)
HARRIER_HOVER_LOW_FT = 45       # above the deck: from this to HOVER_FT
HARRIER_EXAMPLE_KT = 100        # closure of the example of the rate of descent
HARRIER_OVERHEAD_NM, HARRIER_OVERHEAD_BEARING = 4, 30      # the fix overhead, bearing from the bow
HARRIER_OVERHEAD_LEG_NM = 10
HARRIER_AWLS_TEST_NM, HARRIER_AWLS_TEST_DCS = 12, '2.9.32'      # distance and version of the DCS test

DECK_HEIGHT_DRAWN_FT = 66       # where the profiles end


# ---------- computed ----------
def marshal_distance(altitude_ft, base_nm=MARSHAL_BASE_NM):
    """Holding distance in NM for an altitude of the marshal stack."""
    return altitude_ft // MARSHAL_STEP_FT * MARSHAL_STEP_NM + base_nm


def descent_rate(closure_kt):
    """Vertical speed on the glide path, ft/min, to the nearest 10."""
    return round(closure_kt * FT_MIN_PER_KT * math.tan(math.radians(GLIDE_PATH_DEG)) / 10) * 10


def time_to_deck(closure_kt):
    """Time to fly the glide path distance, as `m:ss`."""
    seconds = round(GLIDE_PATH_NM / closure_kt * 3600)
    return f'{seconds // 60}:{seconds % 60:02d}'


def starboard_delta():
    """(inner, outer, aft, forward) in NM: the two legs, abeam, and the centres of the two half turns, ahead of the ship;
    each half turn touches its bearing line."""
    inner, outer = STARBOARD_DELTA_NM
    radius, middle = (outer - inner) / 2, (inner + outer) / 2
    first, last = (math.radians(b) for b in DELTA_BEARINGS)
    forward = (middle * math.cos(first) - radius) / math.sin(first)
    aft = (middle * math.cos(last) + radius) / math.sin(last)
    return inner, outer, aft, forward


def feet_per_nm(altitude_ft):
    """Descent from a hold of the Harrier's stack down to the gate, ft per NM, to the nearest 10."""
    distance = marshal_distance(altitude_ft, HARRIER_MARSHAL_BASE_NM)
    return round((altitude_ft - GATE_FT) / (distance - GATE_NM) / 10) * 10


def fraction(nm):
    """A distance under one mile as it is printed."""
    return {0.5: '½', 0.75: '¾'}[nm]


def thousands(value):
    """A weight with a space between the thousands, as printed on T-1."""
    return f'{value:,}'.replace(',', ' ')


# ---------- the page ----------
class Sheet:
    """One approach page: header, bands, the drawing primitives and the footer."""

    def __init__(self, ships, code, title, subtitle, index, conditions, bands, version=VERSION):
        self.ships = ships
        self.doc = Doc(title=f'{title} - {subtitle}')
        add = self.doc.add
        head = 'Header'
        add('Background', rect(0, 0, PAGE_W, page.PAGE_H, WHITE))
        add(head, text(X0, 11.4, code, pt(13), BOLD))
        add(head, text(X0, 14.7, 'ANY THEATRE · DCS', pt(6.5), REGULAR, INK2))
        add(head, text(PAGE_W / 2, 11.9, title, pt(15), BOLD, INK, 'middle', spacing=1.1))
        add(head, text(PAGE_W / 2, 15.0, subtitle, pt(6.5), REGULAR, INK2, 'middle', spacing=0.8))
        add(head, text(X1, 11.4, index, pt(13), BOLD, INK, 'end'))
        add(head, text(X1, 14.7, version, pt(6.5), REGULAR, INK2, 'end'))
        add(head, line(X0, 17.1, X1, 17.1, INK, 0.5))
        widths = [text_width(s, BOLD, pt(7.2)) for s in conditions]
        gap = (X1 - X0 - sum(widths)) / (len(conditions) - 1)
        x = X0
        for s, w in zip(conditions, widths):
            add(head, text(x, 21.2, s, pt(7.2), BOLD))
            x += w + gap
        add(head, line(X0, 22.8, X1, 22.8, INK, 0.25))
        for i, (name, labels) in enumerate(bands):
            y = 23.8 + 6.2 * i
            add(head, rect(X0, y, X1 - X0, 5.2, BAND))
            add(head, text(7.5, y + 3.6, name, pt(7.6), BOLD))
            for label, xx in zip(labels, (38, 73, 108)):
                add(head, text(xx, y + 3.6, label, pt(5.6), REGULAR, INK2))
                add(head, line(xx + text_width(label, REGULAR, pt(5.6)) + 1.4, y + 4.0, xx + 32, y + 4.0, INK2, 0.2))

    # ----- texts -----
    def note(self, x, y, s, size=MEDIUM, weight=REGULAR, fill=None, anchor='start', halo=True):
        element = text(x, y, s, size, weight, fill or (INK if weight == BOLD else INK2), anchor)
        self.doc.add('Insets', with_halo(element) if halo else element)

    def title(self, x, y, s):
        self.note(x, y, s, LARGE, BOLD)

    def label(self, x, y, lines, anchor='start'):
        """A label of several lines: the first in bold, the others in grey."""
        for i, s in enumerate(lines):
            self.note(x, y + 2.7 * i, s, MEDIUM if i else LARGE, REGULAR if i else BOLD, anchor=anchor)

    def steps(self, x, y, items):
        """The list under the drawings: (name, what to do)."""
        for i, (name, what) in enumerate(items):
            if name:                        # a line with no name goes on from the one above
                self.note(x, y + 3.15 * i, name, MEDIUM, BOLD, halo=False)
            self.note(x + 25, y + 3.15 * i, what, MEDIUM, REGULAR, INK, halo=False)

    # ----- lines -----
    def frame(self, x0, y0, x1, y1, title=None):
        self.doc.add('Frame & grid', rect(x0, y0, x1 - x0, y1 - y0, 'none', INK, 0.35))
        if title:
            self.title(x0 + 2, y0 + 4, title)

    def curve(self, d, width=0.55, dash=None, stroke=INK):
        extra = f' stroke-dasharray="{dash}"' if dash else ''
        self.doc.add('Navaids', f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{width}" '
                                f'stroke-linejoin="round"{extra}/>')

    def polyline(self, points, width=0.55, dash=None, stroke=INK):
        self.curve('M' + ' L'.join(xy(p) for p in points), width, dash, stroke)

    def blank(self, x0, x1, y):
        """A line to write on."""
        self.polyline([(x0, y), (x1, y)], 0.2, stroke=INK2)

    def arrow(self, x, y, heading, size=1.5):
        """An arrowhead at (x, y); heading in degrees, clockwise from the top of the page."""
        a = math.radians(heading)
        u, v = (math.sin(a), -math.cos(a)), (math.cos(a), math.sin(a))
        head = [(x + u[0] * size * .6, y + u[1] * size * .6)]
        head += [(x - u[0] * size * .6 + side * v[0] * size * .45, y - u[1] * size * .6 + side * v[1] * size * .45)
                 for side in (1, -1)]
        self.doc.add('Navaids', f'<path d="{path_d([head])}" fill="{INK}"/>')

    def dot(self, x, y, r=0.75, layer='Navaids'):
        self.doc.add(layer, circle(x, y, r, WHITE, INK, 0.45))

    def brc(self, x, y, length):
        self.polyline([(x, y), (x, y - length)], 0.4)
        self.arrow(x, y - length, 0, 1.9)
        self.note(x, y - length - 1.8, 'BRC', LARGE, BOLD, anchor='middle')

    def ship(self, x, y, length, deck_id='nimitz', turn=0):
        """The deck `deck_id`, `length` mm long, its ship point at (x, y), turned `turn` degrees clockwise."""
        deck = self.ships[deck_id]
        scale = length / deck['length']
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))

        def ring(polygon):
            return path_d([[(x + (b * c + a * s) * scale, y - (a * c - b * s) * scale) for a, b in polygon]])

        self.doc.add('Pavement', f'<path d="{ring(deck["outline"])}" fill="{HULL}"/>')
        if deck.get('runway'):
            self.doc.add('Runways', f'<path d="{ring(deck["runway"]["polygon"])}" fill="{INK}"/>')
        for part in deck['island']:
            self.doc.add('Buildings', f'<path d="{ring(part)}" fill="{ISLAND}"/>')

    # ----- end -----
    def footer(self, notes):
        add = self.doc.add
        foot = 'Footer'
        for i, s in enumerate(notes):
            add(foot, text(X0, page.FOOTER_RULE_Y - 1.6 - 2.5 * (len(notes) - 1 - i), s, SMALL, REGULAR, INK2))
        add(foot, line(X0, page.FOOTER_RULE_Y, X1, page.FOOTER_RULE_Y, INK, 0.5))
        add(foot, text(X0 + marque.TEXT_SHIFT_MM, page.FOOTER_Y, FOOTER_LEFT, pt(6.1), REGULAR, INK2))
        add(foot, text(X1, page.FOOTER_Y, page.FOOTER_RIGHT, pt(6.1), BOLD, INK, 'end'))
        add(foot, marque.block())
        return self.doc.render()


def xy(p):
    return f'{p[0]:.2f},{p[1]:.2f}'


def arc(r, sweep, end):
    return f'A{r:.2f},{r:.2f} 0 0 {sweep} {xy(end)}'


def bezier(p0, p1, p2, p3):
    return f'M{xy(p0)} C{xy(p1)} {xy(p2)} {xy(p3)}'


def plan_frame(cx, cy, mm_per_nm):
    def point(ahead, starboard):
        return cx + starboard * mm_per_nm, cy - ahead * mm_per_nm

    return point


# ---------- the carriers ----------
CARRIER_SHIPS_NOTE = ('For the Nimitz class (CVN-71 to 75), the Stennis and the Forrestal. '
                      'Distances from the ship, which moves.')
CARRIER_SOURCE_NOTE = ('Not a real chart. Numbers: DCS Supercarrier Operations Guide (20 Nov 2024); '
                       'final bearing measured on the DCS decks.')
CARRIER_NOTES = (CARRIER_SHIPS_NOTE, CARRIER_SOURCE_NOTE)
CARRIER_BANDS = (('SHIP RADIO', ('TOWER', 'MARSHAL', 'LSO')), ('SHIP NAVAIDS', ('TACAN', 'ICLS', 'LINK 4')),
                 ('COURSE', ('BRC', f'FINAL = BRC−{DECK_ANGLE}°', 'ALTIMETER')))
DECK_CONDITION = f'DECK {DECK_ANGLE}° LEFT OF BRC'
SIN_DECK, COS_DECK = math.sin(math.radians(DECK_ANGLE)), math.cos(math.radians(DECK_ANGLE))
ABEAM_DRAWN_NM, BREAK_DRAWN_NM, CENTRE_NM = 1.3, 0.75, 0.12     # where the plans draw the pattern


def carrier_pattern(sheet, point):
    """The visual landing pattern of CV-1 and CV-2."""
    mid, break_at, down, start = CENTRE_NM, BREAK_DRAWN_NM, -ABEAM_DRAWN_NM, -INITIAL_NM
    sheet.polyline([point(start, mid), point(break_at, mid)])
    sheet.arrow(*point(-1.9, mid), 0)
    radius = (point(0, mid)[0] - point(0, down)[0]) / 2
    a, b = point(break_at, mid), point(break_at, down)
    sheet.curve(f'M{xy(a)} {arc(radius, 0, b)}')
    sheet.polyline([b, point(-.1, down)])
    sheet.arrow(*point(.45, down), 180)
    groove = (-GROOVE_NM * COS_DECK, GROOVE_NM * SIN_DECK)
    sheet.curve(bezier(point(-.1, down), point(-1.3, down), point(-1.45, groove[1] + .11), point(*groove)))
    sheet.polyline([point(*groove), point(-.06, .01)])
    sheet.arrow(*point(-.42, .42 * SIN_DECK), -DECK_ANGLE)
    for q in ((start, mid), (break_at, mid), (0, down), groove):
        sheet.dot(*point(*q))


def case_1(ships):
    sheet = Sheet(ships, 'CV', 'CASE I', 'CARRIER RECOVERY · DAY, VISUAL', 'CV-1',
                  (f'CEILING ABOVE {CASE_1_CEILING_FT} FT', f'VISIBILITY ABOVE {VISIBILITY_NM} NM', 'DAY ONLY',
                   DECK_CONDITION), CARRIER_BANDS)
    y0, y1, divide = 43.6, 143.0, 55.0
    sheet.frame(X0, y0, X1, y1)
    sheet.title(X0 + 2, y0 + 4, 'HOLDING')
    sheet.polyline([(divide, y0), (divide, y1)], 0.2, stroke=INK2)
    sheet.title(divide + 2, y0 + 4, 'LANDING PATTERN')

    # holding
    sx, sy, r = 46.5, 84.0, HOLD_DIAMETER_NM / 2 * 6.6
    sheet.ship(sx, sy, 7)
    sheet.brc(sx, sy - 5.5, 9)
    sheet.doc.add('Navaids', circle(sx - r, sy, r, 'none', INK, 0.55))
    sheet.arrow(sx - 2 * r, sy, 180)
    sheet.arrow(sx - r, sy - r, -90)
    sheet.arrow(sx - r, sy + r, 90)
    sheet.label(sx - r, sy - 4, ['LEFT TURNS', 'ship at your 3 o’clock', f'circle {HOLD_DIAMETER_NM} NM wide'], 'middle')
    sheet.label(X0 + 2, 113, ['STACK'])
    low, mid, high = STACK_FT
    for i, s in enumerate((f'{high} FT   flight 3', f'{mid} FT   flight 2', f'{low} FT   flight 1, lowest',
                           f'level by {SEE_YOU_NM} NM · {STACK_STEP_FT} FT apart')):
        sheet.note(X0 + 2, 117 + 3.1 * i, s)
    for y, s in ((133, 'YOUR ALTITUDE'), (138, 'CHARLIE TIME')):
        sheet.note(X0 + 2, y, s)
        sheet.blank(X0 + 21, 50, y + .4)

    # landing pattern
    point = plan_frame(104.0, 78.0, 18.6)
    sheet.ship(*point(0, 0), 9)
    sheet.brc(*point(1.05, 1.55), 7)
    carrier_pattern(sheet, point)
    end = point(-2.3 * COS_DECK, 2.3 * SIN_DECK)
    sheet.polyline([point(-GROOVE_NM * COS_DECK, GROOVE_NM * SIN_DECK), end], 0.25, '1.2,0.9', INK2)
    sheet.note(end[0] + 1, end[1] + 1, 'FINAL BRG')
    x, y = point(-INITIAL_NM, CENTRE_NM)
    sheet.label(x - 2.5, y - 1.5, [f'INITIAL {INITIAL_NM} NM', f'{INITIAL_FT} FT', 'starboard side'], 'end')
    x, y = point(BREAK_DRAWN_NM, CENTRE_NM)
    sheet.label(x + 2.2, y + 1, [f'BREAK {BREAK_FT} FT', 'ahead of the bow', f'{BREAK_INTERVAL_S} S after',
                                 'the one before'])
    x, y = point(0, -ABEAM_DRAWN_NM)
    sheet.label(x - 2, y - 1, [f'ABEAM {ABEAM_FT} FT', f'{ABEAM_NM} NM', 'gear, flaps, hook'], 'end')
    x, y = point(-GROOVE_NM * COS_DECK, GROOVE_NM * SIN_DECK)
    sheet.label(x + 2.4, y - .5, [f'GROOVE {fraction(GROOVE_NM)} NM', 'wings level', 'call the ball'])
    sheet.label(divide + 2, 128, [f'NO BREAK BY {NO_BREAK_NM} NM AHEAD', f'{BREAK_FT} FT to {NO_BREAK_LIMIT_NM} NM ahead,',
                                  f'climb {NO_BREAK_CLIMB_FT} FT, turn left,', 'back to the initial'])

    # profile
    sheet.frame(X0, 146.0, X1, 171.5, 'PROFILE')

    def gx(q):
        return X0 + 12 + q

    def gy(ft):
        return 167.0 - ft * 0.0058

    hold = STACK_FT[0]
    sheet.polyline([(gx(q), gy(ft)) for q, ft in ((0, hold), (20, hold), (34, INITIAL_FT), (74, BREAK_FT), (82, ABEAM_FT),
                                                  (98, ABEAM_FT), (108, GROOVE_DRAWN_FT), (120, DECK_HEIGHT_DRAWN_FT))], 0.6)
    sheet.polyline([(X0 + 5, gy(0)), (X1 - 3, gy(0))], 0.25, stroke=INK2)
    for q, ft, name, value in ((8, hold, 'HOLD', f'{hold} FT +'), (38, INITIAL_FT, 'INITIAL', f'{INITIAL_FT} FT'),
                               (66, BREAK_FT, 'BREAK', f'{BREAK_FT} FT'), (91, ABEAM_FT, 'ABEAM', f'{ABEAM_FT} FT'),
                               (108, GROOVE_DRAWN_FT, 'GROOVE', f'glide path {GLIDE_PATH_DEG}°')):
        sheet.label(gx(q), gy(ft) - 4.0, [name, value], 'middle' if q < 100 else 'start')
    sheet.steps(X0, 176.4, [
        ('MARSHAL', '“inbound” with fuel state; then hold at the altitude given'),
        (f'SEE YOU AT {SEE_YOU_NM}', f'ship in sight at {SEE_YOU_NM} NM: call, then go to tower'),
        ('CHARLIE', f'leave the holding, be at the initial at {INITIAL_FT} FT'),
        ('BOLTER, WAVEOFF', f'climb to {BOLTER_FT} FT, parallel to the BRC past the bow, downwind with interval')])
    return sheet.footer(CARRIER_NOTES)


def case_2(ships):
    sheet = Sheet(ships, 'CV', 'CASE II', 'CARRIER RECOVERY · DAY, THROUGH THE CLOUDS', 'CV-2',
                  (f'CEILING ABOVE {CASE_2_CEILING_FT} FT', f'VISIBILITY ABOVE {VISIBILITY_NM} NM', 'DAY ONLY',
                   DECK_CONDITION), CARRIER_BANDS)
    sheet.frame(X0, 43.6, X1, 143.0)
    k, cx, cy = 5.9, 76.0, 57.0
    point = plan_frame(cx, cy, k)
    sheet.ship(cx, cy, 8)
    sheet.brc(*point(.6, 5.2), 6)
    r, a = SEE_YOU_NM * k, math.radians(48)
    left, right = (cx - r * math.sin(a), cy + r * math.cos(a)), (cx + r * math.sin(a), cy + r * math.cos(a))
    sheet.doc.add('Pavement', f'<path d="M{xy((cx, cy))} L{xy(left)} {arc(r, 0, right)} Z" fill="{SECTOR}"/>')
    sheet.curve(f'M{xy(left)} {arc(r, 0, right)}', 0.4, '1.6,1.0')
    sheet.label(right[0] - 1, right[1] - 6.0, [f'{SEE_YOU_NM} NM', 'inside: Case I', 'outside: Case III'], 'end')
    sheet.polyline([point(-13.3, CENTRE_NM), point(-INITIAL_NM, CENTRE_NM)], 0.6)
    for ahead in (-11.8, -6.6):
        sheet.arrow(*point(ahead, CENTRE_NM), 0)
    carrier_pattern(sheet, point)
    sheet.dot(*point(-SEE_YOU_NM, CENTRE_NM))
    x, y = point(-SEE_YOU_NM, CENTRE_NM)
    sheet.label(x + 2.6, y + 3.6, [f'SEE YOU AT {SEE_YOU_NM}', 'ship in sight: call, go to tower'])
    x, y = point(-5, CENTRE_NM)
    sheet.label(x + 2.6, y - 6, ['NO SHIP IN SIGHT', 'stay on Case III (CV-3)'])
    x, y = point(-INITIAL_NM, CENTRE_NM)
    sheet.label(x + 2.6, y - .5, [f'INITIAL {INITIAL_NM} NM · {INITIAL_FT} FT'])
    x, y = point(0, -ABEAM_DRAWN_NM)
    sheet.label(x - 2.5, y - 1, [f'ABEAM {ABEAM_FT} FT', f'{ABEAM_NM} NM'], 'end')
    x, y = point(BREAK_DRAWN_NM, CENTRE_NM)
    sheet.label(x + 2.4, y + 1.6, [f'BREAK {BREAK_FT} FT'])
    x, y = point(-12.6, CENTRE_NM)
    sheet.label(x - 2.6, y - 1, ['FROM THE MARSHAL', 'on the reciprocal of the BRC',
                                 f'as CV-3: {MARSHAL_STEP_FT} FT + {MARSHAL_STEP_NM} NM each'], 'end')
    x, y = point(-8, CENTRE_NM)
    sheet.label(x - 2.6, y - 1, [f'LEVEL {LEVEL_FT} FT', 'until the ship is in sight,', f'then down to {INITIAL_FT} FT'], 'end')

    # profile
    sheet.frame(X0, 146.0, X1, 171.5, 'PROFILE')

    def gx(nm):
        return X1 - 9 - nm * 5.6

    def gy(ft):
        return 167.0 - ft * 0.0031

    sheet.doc.add('Pavement', rect(X0 + .3, gy(4600), X1 - X0 - .6, gy(1700) - gy(4600), CLOUD))
    sheet.note(gx(3.2), gy(2900), 'CLOUDS', anchor='middle', halo=False)
    sheet.polyline([(gx(nm), gy(ft)) for nm, ft in (
        (marshal_distance(MARSHAL_STACK_FT[0]), MARSHAL_STACK_FT[0]), (PLATFORM_NM, PLATFORM_FT),
        (LEVEL_BY_NM, LEVEL_FT), (CASE_2_DESCENT_NM, LEVEL_FT),
                                                    (4.5, INITIAL_FT), (1.2, INITIAL_FT), (0, ABEAM_FT))], 0.65)
    sheet.polyline([(gx(22), gy(0)), (gx(-1), gy(0))], 0.25, stroke=INK2)
    for nm in (PLATFORM_NM, SEE_YOU_NM, INITIAL_NM):
        sheet.note(gx(nm), gy(0) + 3.2, f'{nm}', SMALL, anchor='middle')
        sheet.polyline([(gx(nm), gy(0)), (gx(nm), gy(0) + .7)], 0.25, stroke=INK2)
    sheet.note(gx(0), gy(0) + 3.2, '0 NM', SMALL, anchor='middle')
    sheet.label(gx(18.3), gy(PLATFORM_FT) - .2, [f'PLATFORM {PLATFORM_FT} · {PLATFORM_FT_MIN} FT/MIN'])
    sheet.note(gx(8.7), gy(LEVEL_FT) + 2.9, f'{LEVEL_FT} FT', LARGE, BOLD, anchor='middle')
    sheet.note(gx(2.6), gy(INITIAL_FT) - 1.2, f'{INITIAL_FT} FT', LARGE, BOLD, anchor='middle')
    sheet.steps(X0, 176.4, [
        ('MARSHAL', 'as Case III: a distance, an altitude, a push time (CV-3)'),
        (f'INSIDE {SEE_YOU_NM} NM', 'ship in sight: straight to the initial, no holding overhead'),
        ('LANDING', 'break and pattern as Case I (CV-1)'),
        ('BOLTER, WAVEOFF', f'{BOLTER_FT} FT, parallel to the BRC, back into the Case I pattern')])
    return sheet.footer(CARRIER_NOTES)


def case_3(ships):
    sheet = Sheet(ships, 'CV', 'CASE III', 'CARRIER RECOVERY · NIGHT OR INSTRUMENTS', 'CV-3',
                  (f'NIGHT, OR CEILING BELOW {CASE_2_CEILING_FT} FT', f'OR VISIBILITY BELOW {VISIBILITY_NM} NM',
                   DECK_CONDITION), CARRIER_BANDS)
    sheet.frame(X0, 43.6, X1, 132.0)
    k, cx, cy = 2.72, 58.0, 54.5
    point = plan_frame(cx, cy, k)
    sheet.ship(cx, cy, 8, turn=DECK_ANGLE)
    sheet.note(cx + 3.5, cy - 1.5, 'final bearing up')
    sheet.note(cx + 3.5, cy + 1.4, f'BRC {DECK_ANGLE}° to the right')
    holding_nm = marshal_distance(MARSHAL_STACK_FT[0])
    for nm, half in ((GLIDE_PATH_NM, 40), (SLOW_DOWN_NM, 24), (holding_nm, 24)):
        r, a = nm * k, math.radians(half)
        left, right = (cx - r * math.sin(a), cy + r * math.cos(a)), (cx + r * math.sin(a), cy + r * math.cos(a))
        sheet.curve(f'M{xy(left)} {arc(r, 0, right)}', 0.22, '1.2,0.9', INK2)
        sheet.note(right[0] + 1, right[1] + 1, f'{nm} NM')

    # the final, the marshal pattern and the bolter pattern
    out, side = -25.2, -5.3
    sheet.polyline([point(out, 0), point(-.9, 0)], 0.6)
    for ahead in (-23, -16, -6.5):
        sheet.arrow(*point(ahead, 0), 0)
    r = 2.65 * k
    a, b = point(-holding_nm, 0), point(-holding_nm, side)
    c, d = point(out, side), point(out, 0)
    sheet.curve(f'M{xy(a)} {arc(r, 0, b)} L{xy(c)} {arc(r, 0, d)}')
    sheet.arrow(*point(-23, side), 180)
    for ahead in (-holding_nm, -PLATFORM_NM, -LEVEL_BY_NM, -GLIDE_PATH_NM):
        sheet.dot(*point(ahead, 0))
    sheet.label(point(0, side)[0] - 2, point(-22.4, 0)[1],
                ['MARSHAL', f'left turns, {MARSHAL_MIN} MIN', f'legs {MARSHAL_LEG_MIN} MIN'], 'end')
    sheet.label(cx + 2.5, point(-22.9, 0)[1], ['PUSH AT YOUR TIME', f'{PUSH_KT} KT, {PUSH_FT_MIN} FT/MIN'])
    sheet.label(cx + 2.5, point(-18.0, 0)[1], [f'PLATFORM {PLATFORM_FT} FT', f'call it, then {PLATFORM_FT_MIN} FT/MIN'])
    sheet.label(cx + 2.5, point(-11.8, 0)[1], [f'LEVEL {LEVEL_FT} FT', f'{SLOW_DOWN_NM} NM: slow down',
                                               f'{GEAR_NM} NM: gear, flaps', f'{APPROACH_SPEED_NM} NM: approach speed'])
    sheet.label(cx + 2.5, point(-3.6, 0)[1], [f'GLIDE PATH {GLIDE_PATH_NM} NM', f'{GLIDE_PATH_DEG}° · ICLS'])
    q0, v, wide = point(1.6, 0), point(-6.5, -7.4), point(0, -7.4)[0]
    sheet.curve(f'M{xy(q0)} C{xy((q0[0], q0[1] - 6))} {xy((wide, q0[1] - 6))} {xy((wide, point(-1.5, 0)[1]))} L{xy(v)} '
                f'C{xy((v[0], v[1] + 9))} {xy((cx, v[1] + 11))} {xy((cx, point(-7.5, 0)[1]))}', 0.4, '1.6,1.0')
    sheet.arrow(*point(-4, -7.4), 180)
    first, last = BOLTER_3_TURN_NM
    sheet.label(wide - 2, point(-1.6, 0)[1], ['BOLTER, WAVEOFF', f'{BOLTER_3_FT} FT, {BOLTER_3_KT} KT', 'downwind when told',
                                              f'turn in {first} to {last} NM', 'past abeam'], 'end')

    # the marshal stack
    tx = 100.0
    sheet.title(tx, 50, 'MARSHAL STACK')
    sheet.polyline([(tx, 51.4), (X1 - 2.5, 51.4)], 0.3)
    for s, x, anchor in (('ALT FT', tx, 'start'), ('NM', tx + 17, 'end'), ('FLIGHT', tx + 21, 'start'),
                         ('PUSH', X1 - 3, 'end')):
        sheet.note(x, 54.8, s, SMALL, anchor=anchor)
    for i, altitude in enumerate(MARSHAL_STACK_FT):
        y = 59.2 + 4.3 * i
        sheet.note(tx, y, f'{altitude}', LARGE, BOLD)
        sheet.note(tx + 17, y, f'{marshal_distance(altitude)}', LARGE, BOLD, anchor='end')
        sheet.blank(tx + 21, tx + 31, y + .5)
        sheet.blank(tx + 33, X1 - 3, y + .5)
    sheet.note(tx, 95.2, f'distance = altitude ÷ {MARSHAL_STEP_FT // MARSHAL_STEP_NM} + {MARSHAL_BASE_NM}')
    sheet.note(tx, 98.2, f'pushes {PUSH_INTERVAL_MIN} MIN apart')
    sheet.note(tx, 105, 'MARSHAL RADIAL')
    sheet.blank(tx + 20, X1 - 3, 105.4)
    sheet.note(tx, 108.2, 'as given by Marshal', SMALL)

    # profile
    sheet.frame(X0, 135.0, X1, 163.5, 'PROFILE')

    def gx(nm):
        return X1 - 10 - nm * 5.35

    def gy(ft):
        return 158.0 - ft * 0.0027

    start = MARSHAL_STACK_FT[0]
    sheet.polyline([(gx(nm), gy(ft)) for nm, ft in ((23.2, start), (holding_nm, start), (PLATFORM_NM, PLATFORM_FT), (LEVEL_BY_NM, LEVEL_FT),
                                                    (GLIDE_PATH_NM, LEVEL_FT), (0, DECK_HEIGHT_DRAWN_FT))], 0.65)
    sheet.polyline([(gx(23.6), gy(0)), (gx(-1), gy(0))], 0.25, stroke=INK2)
    for nm in (holding_nm, PLATFORM_NM, SLOW_DOWN_NM, APPROACH_SPEED_NM, GLIDE_PATH_NM):
        sheet.polyline([(gx(nm), gy(0)), (gx(nm), gy(0) + .9)], 0.25, stroke=INK2)
        sheet.note(gx(nm), gy(0) + 3.4, f'{nm}', SMALL, anchor='end' if nm == holding_nm else 'middle')
    sheet.note(gx(0), gy(0) + 3.4, '0 NM', SMALL, anchor='middle')
    sheet.label(gx(18.4), gy(PLATFORM_FT) - 1.6, [f'PLATFORM {PLATFORM_FT} · {PLATFORM_FT_MIN} FT/MIN'])
    sheet.label(gx(23.0), gy(start) + 4.6, [f'{start}', f'{PUSH_FT_MIN} FT/MIN'])
    sheet.label(gx(8.4), gy(LEVEL_FT) - 4.2, [f'{LEVEL_FT} FT', 'level'], 'middle')
    sheet.label(gx(2.4), gy(LEVEL_FT) - 1.4, [f'{GLIDE_PATH_DEG}°'])

    # closure speeds
    sheet.doc.add('Background', rect(X0, 166.0, X1 - X0, 5.0, BAND))
    for y, s in ((169.5, 'CLOSURE KT'), (174.2, f'VS FT/MIN ON {GLIDE_PATH_DEG}°'), (178.4, f'{GLIDE_PATH_NM} NM TO DECK')):
        sheet.note(X0 + 2, y, s, halo=False)
    for speed, x in zip(CLOSURE_KT, (62, 80, 98, 116, 134)):
        sheet.note(x, 169.5, f'{speed}', LARGE, BOLD, anchor='middle', halo=False)
        sheet.note(x, 174.2, f'{descent_rate(speed)}', LARGE, fill=INK, anchor='middle', halo=False)
        sheet.note(x, 178.4, time_to_deck(speed), LARGE, fill=INK, anchor='middle', halo=False)
    sheet.steps(X0, 183.6, [
        ('CALLS', 'inbound · established · commencing · platform · needles · ball'),
        ('NEEDLES', f'ICLS from the start of the final; ACLS locks near {NEEDLES_LOCK_NM} NM (F/A-18C)'),
        ('BALL', f'{fraction(BALL_NM)} NM. Waveoff at {fraction(LATE_WAVEOFF_NM)} NM if still off the glide path')])
    return sheet.footer(CARRIER_NOTES)


# ---------- helicopters ----------
def helicopters(ships):
    sheet = Sheet(ships, 'SHIP', 'HELICOPTERS', 'VISUAL RECOVERY · ANY FLAT DECK', 'H-1',
                  (f'CEILING ABOVE {HELO_CEILING_M} M · {HELO_CEILING_FT} FT', f'VISIBILITY ABOVE {HELO_VISIBILITY}',
                   f'{HELO_SPEED_KMH} KM/H · {HELO_SPEED_KT} KT'),
                  (('SHIP RADIO', ('TOWER', 'SPOT', 'WIND')), ('SHIP', ('BRC', 'SPEED', 'QNH')),
                   ('FINDING IT', ('BEARING', 'DISTANCE', 'AT TIME'))))
    y1 = 136.0
    sheet.frame(X0, 43.6, X1, y1)
    cx, cy, k = HELO_PLAN
    point = plan_frame(cx, cy, k)
    sheet.ship(cx, cy, 9, 'tarawa')
    sheet.brc(*point(2.6, 0), 6)
    first, last = DELTA_BEARINGS
    aft_left, fore_left = ASTERN_BEARINGS
    for bearing, r0, r1, dx, dy in ((first, 9, 47, 0, -1), (last, 9, 34, 4.5, 1.2), (aft_left, 33, 48, -2, 3),
                                    (fore_left, 26, 48, -1, -1)):
        a = math.radians(bearing)
        u, v = math.sin(a), -math.cos(a)
        sheet.polyline([(cx + r0 * u, cy + r0 * v), (cx + r1 * u, cy + r1 * v)], 0.22, '1.2,0.9', INK2)
        sheet.note(cx + r1 * u + dx, cy + r1 * v + dy, f'{bearing:03d}°', anchor='middle')

    def delta(near, far, aft, forward, turn):
        """A race track between the lateral legs `near` and `far`, flown right (turn 1) or left (turn 0)."""
        r = abs(far - near) / 2 * k
        q = [point(aft, near), point(forward, near), point(forward, far), point(aft, far)]
        sheet.curve(f'M{xy(q[0])} L{xy(q[1])} {arc(r, turn, q[2])} L{xy(q[3])} {arc(r, turn, q[0])}')
        middle = (aft + forward) / 2
        sheet.arrow(*point(middle, near), 0)
        sheet.arrow(*point(middle, far), 180)

    inner, outer, aft, forward = starboard_delta()
    delta(inner, outer, aft, forward, 1)
    port_near, port_far = PORT_DELTA_NM
    delta(-port_near, -port_far, -.5, .5, 0)
    sheet.label(point(0, (inner + outer) / 2)[0], point(.92, 0)[1],
                ['STARBOARD DELTA', LOW, 'right turns',
                 '{} to {} KM · {} to {} NM'.format(*STARBOARD_DELTA_KM, *STARBOARD_DELTA_NM)], 'middle')
    sheet.label(point(0, -(port_near + port_far) / 2)[0], point(.35, 0)[1],
                ['PORT DELTA', LOW, 'left turns',
                 '{} to {} KM · {} to {} NM'.format(*PORT_DELTA_KM, *PORT_DELTA_NM)], 'middle')

    # the Charlie pattern
    centre, down = -.12, -.97
    a, b = point(.9, centre), point(.9, down)
    sheet.curve(f'M{xy(point(-1.0, centre))} L{xy(a)} {arc(.425 * k, 0, b)} L{xy(point(0, down))}', 0.6)
    e, g, h = point(0, down), point(-.33, -.42), point(-.02, -.08)
    sheet.curve(bezier(e, (e[0], e[1] + 5.6), (g[0] - 2.6, g[1] + 2.6), g) + f' L{xy(h)}', 0.6)
    sheet.arrow(*point(.5, down), 180)
    sheet.arrow(*point(-.6, centre), 0)
    sheet.dot(*e)
    sheet.label(point(0, -1.12)[0], point(1.35, 0)[1], ['CHARLIE', LOW, f'left turns, {HELO_SPEED_KMH} KM/H'], 'end')
    x, y = point(-1.0, centre)
    sheet.polyline([(x, y + 14), (x, y)], 0.4, '1.6,1.0')
    sheet.label(x - 2.2, y + 9.4, ['ENTRY FROM ASTERN', f'direct: {LOW}', f'or from the {HIGH_FT} FT Delta'],
                'end')
    sheet.note(x - 2.2, y + 18.4, f'{TOWER_RANGE} out: go to tower', anchor='end')

    # the landing on a port spot
    ix, iy = 98.0, 101.5
    sheet.doc.add('Insets', rect(ix, iy, X1 - 2 - ix, y1 - 2 - iy, WHITE, INK, 0.25))
    sheet.note(ix + 2, iy + 3.8, 'LANDING ON A PORT SPOT', LARGE, BOLD, halo=False)
    dx = ix + 29.0
    sheet.doc.add('Insets', rect(dx, iy + 6.0, 10.5, y1 - 4 - iy - 6.0, PAVE))
    sheet.doc.add('Insets', line(dx + 3.4, iy + 6.0, dx + 3.4, y1 - 4, WHITE, .4))
    spot = (dx + 3.4, iy + 13.5)
    run = 11.5                   # the last leg, at SPOT_LINE_DEG: as far aft as abeam of the spot
    f45 = (spot[0] - run, spot[1] + run * math.tan(math.radians(SPOT_LINE_DEG)))
    tx = f45[0] - 11.0
    last_turn = (f'M{xy((tx, iy + 7))} L{xy((tx, spot[1]))} C{xy((tx, f45[1] + 2))} {xy((f45[0] - 5, f45[1] + 5))} '
                 f'{xy(f45)} L{xy(spot)}')
    sheet.doc.add('Insets', f'<path d="{last_turn}" fill="none" stroke="{INK}" stroke-width="0.6"/>')
    sheet.dot(*spot, 1.1, layer='Insets')
    sheet.dot(tx, spot[1], layer='Insets')
    sheet.note(tx + 2, spot[1] - 1.2, 'ABEAM', weight=BOLD)
    sheet.note(tx + 2, spot[1] + 1.6, 'turn in, no later')
    sheet.note(f45[0] + .6, f45[1] + 5.2, f'{SPOT_LINE_DEG}° LINE to the spot', weight=BOLD)

    # profile
    sheet.frame(X0, 139.0, X1, 160.5, 'PROFILE')

    def gx(q):
        return X0 + 10 + q

    def gy(ft):
        return 156.5 - ft * 0.0125

    sheet.polyline([(gx(q), gy(ft)) for q, ft in ((0, HIGH_FT), (22, HIGH_FT), (44, LOW_FT), (98, LOW_FT),
                                                  (116, DECK_HEIGHT_DRAWN_FT))], 0.65)
    sheet.polyline([(X0 + 4, gy(0)), (gx(112), gy(0))], 0.25, stroke=INK2)
    sheet.doc.add('Runways', rect(gx(112), gy(DECK_HEIGHT_DRAWN_FT), 9, gy(0) - gy(DECK_HEIGHT_DRAWN_FT), INK))
    sheet.label(gx(36), gy(HIGH_FT) + 1.6, ['DELTA ROUND THE SHIP', HIGH])
    sheet.label(gx(66), gy(LOW_FT) - 4.4, ['DELTA, CHARLIE', LOW], 'middle')
    sheet.label(gx(98), gy(LOW_FT) - 4.4, ['ABEAM THE SPOT', 'turn and descend'], 'middle')
    sheet.steps(X0, 165.6, [
        (FIRST_CALL, 'first call to the ship, if you can'),
        (TOWER_RANGE, 'ship in sight: tower gives Delta to wait, Charlie to land'),
        ('SPOTS', 'numbers and places: the deck plan of the ship (DECK)'),
        ('DELTAS', f'round the ship: {HIGH}, left turns. Port, starboard: {LOW}'),
        ('WAVEOFF', f'climb to {LOW} parallel to the BRC, then as the tower says'),
        ('NO SHIP BEACON', 'the DCS editor gives ships no NDB, and the Mi-24P has no TACAN:'),
        ('', 'note bearing, distance and time in the briefing, fly the map and the Doppler')])
    return sheet.footer(('Not a real chart. Numbers: FM 1-564 (29 Jun 1997, figures 5-1 and 5-2), a US public document. '
                         'All angles from the ship heading (BRC). Essex and Type 071: no Mi-24P spot in our test.',))


# ---------- the Harrier ----------
HARRIER_BANDS = (('SHIP RADIO', ('TOWER', 'MARSHAL', 'SPOT')), ('SHIP', ('BRC', 'SPEED', 'TACAN')),
                 ('LANDING', ('WEIGHT', 'WIND', 'ALTIMETER')))


def harrier(ships):
    sheet = Sheet(ships, 'TARAWA', 'HARRIER CASE I', 'VERTICAL LANDING · DAY, VISUAL', 'T-1',
                  (f'CEILING ABOVE {HARRIER_CEILING_FT} FT', f'VISIBILITY ABOVE {HARRIER_VISIBILITY_NM} NM', 'DAY ONLY',
                   f'MAX {thousands(HOVER_WEIGHT_LB)} LB TO HOVER'),
                  HARRIER_BANDS, HARRIER_CASE_1_VERSION)
    sheet.frame(X0, 43.6, X1, 143.0, 'LANDING PATTERN')
    k = 21.0
    point = plan_frame(62.0, 82.0, k)
    sheet.ship(*point(0, 0), 9, 'tarawa')
    sheet.brc(*point(1.05, 1.0), 7)
    mid, break_at, down, start = CENTRE_NM, .97, -HARRIER_ABEAM_DRAWN_NM, -2.55
    sheet.polyline([point(start, mid), point(break_at, mid)])
    sheet.arrow(*point(-1.9, mid), 0)
    a, b = point(break_at, mid), point(break_at, down)
    sheet.curve(f'M{xy(a)} {arc((mid - down) / 2 * k, 0, b)}')
    sheet.polyline([b, point(0, down)])
    sheet.arrow(*point(.5, down), 180)
    groove, ninety = (-.62, -.1), (-1.02, -.5)
    sheet.curve(f'M{xy(point(0, down))} C{xy(point(-.65, down))} {xy(point(-1.02, -.8))} {xy(point(*ninety))} '
                f'S{xy(point(-.95, -.1))} {xy(point(*groove))} L{xy(point(-.02, -.1))}')
    sheet.arrow(*point(-.3, -.1), 0)
    for q in ((break_at, mid), (0, down), ninety, groove, (0, -.1)):
        sheet.dot(*point(*q))
    x, y = point(start, mid)
    sheet.polyline([(x, y), (x, y + 5)], 0.4, '1.6,1.0')
    sheet.dot(x, y)
    sheet.label(x + 2.6, y - 1.5, [f'INITIAL {HARRIER_INITIAL_NM} NM', f'{HARRIER_PATTERN_FT} FT, starboard side',
                                   f'gate: {GATE_NM} NM, {GATE_FT} FT'])
    x, y = point(break_at, mid)
    sheet.label(x + 2.4, y + 1, [f'BREAK {HARRIER_PATTERN_FT} FT', f'{HARRIER_BREAK_KT} KT',
                                 f'{HARRIER_BREAK_S} S past the bow'])
    x, y = point(0, down)
    sheet.label(x - 2.2, y - 3, [f'ABEAM {HARRIER_ABEAM_FT} FT', f'{HARRIER_ABEAM_NM} NM', 'checks, anti-skid off'], 'end')
    x, y = point(*ninety)
    sheet.label(x - 1, y + 4.4, ['THE 90', f'{NINETY_RANGE_FT} FT'], 'middle')
    x, y = point(*groove)
    sheet.label(x + 5.6, y - .5, [f'GROOVE {HARRIER_GROOVE_NM} NM', f'{GROOVE_RANGE_FT} FT, {HARRIER_GLIDE_DEG}°'])

    # over the ship
    ix, iy, right, height = 101.0, 66.0, X1 - 2, 70.0
    sheet.doc.add('Insets', rect(ix, iy, right - ix, height, 'none', INK, 0.25))
    sheet.title(ix + 2, iy + 3.8, 'OVER THE SHIP')
    sx, sy, length = right - 8.5, iy + 37, 54.0
    sheet.ship(sx, sy, length, 'tarawa')
    scale = length / ships['tarawa']['length']
    h7 = helicopter_spot(ships['tarawa'], HARRIER_SPOT)
    bx, spot = sx - 27 * scale, (sx + h7['starboard'] * scale, sy - h7['ahead'] * scale)
    sheet.polyline([(bx, iy + height - 2), (bx, spot[1]), (spot[0] - 1.1, spot[1])], 0.6)
    sheet.arrow(bx, spot[1] + 10, 0)
    sheet.dot(bx, spot[1])
    sheet.dot(*spot, 1.0)
    sheet.label(bx - 2, spot[1] - 1, ['ABEAM THE SPOT', f'{SPOT_RANGE_FT} FT', 'one wingspan off', 'the deck edge'], 'end')
    sheet.label(bx - 2, spot[1] - 22, ['LEVEL CROSS', 'slide right, level'], 'end')
    sheet.label(bx - 2, spot[1] - 14, [f'HOVER {HOVER_FT} FT', 'then straight down'], 'end')

    # profile
    sheet.frame(X0, 146.0, X1, 171.5, 'PROFILE')

    def gx(q):
        return X0 + 10 + q

    def gy(ft):
        return 167.0 - ft * 0.0105

    pattern, abeam = HARRIER_PATTERN_FT, HARRIER_ABEAM_FT
    sheet.polyline([(gx(q), gy(ft)) for q, ft in (
        (0, GATE_FT), (10, GATE_FT), (22, pattern), (50, pattern), (58, abeam), (72, abeam), (84, NINETY_FT),
        (95, GROOVE_FT), (108, SPOT_FT), (114, SPOT_FT), (116, DECK_HEIGHT_DRAWN_FT))], 0.6)
    sheet.polyline([(X0 + 5, gy(0)), (X1 - 3, gy(0))], 0.25, stroke=INK2)
    sheet.doc.add('Runways', rect(gx(112), gy(DECK_HEIGHT_DRAWN_FT), 9, gy(0) - gy(DECK_HEIGHT_DRAWN_FT), INK))
    for q, ft, name, value in ((14, 1100, 'GATE', GATE_FT), (26, pattern, 'INITIAL', pattern),
                               (46, pattern, 'BREAK', pattern), (65, abeam, 'ABEAM', abeam),
                               (84, NINETY_FT, '90', NINETY_FT), (97, GROOVE_FT, 'GROOVE', GROOVE_FT),
                               (113, SPOT_FT, 'SPOT', SPOT_FT)):
        sheet.label(gx(q), gy(ft) - 4.0, [name, f'{value} FT'], 'middle')
    low, high = TURN_IN_WIND_KT
    example = marshal_distance(HARRIER_MARSHAL_EXAMPLE_FT, HARRIER_MARSHAL_BASE_NM)
    sheet.steps(X0, 176.4, [
        ('TURN IN', f'wind above {high} KT: before abeam · {low} to {high} KT: abeam · '
                    f'below {low} KT: {TURN_IN_LATE_S} S after'),
        ('DOWN', f'below {DESCENT_FT_MIN} FT/MIN; ground effect from {GROUND_EFFECT_FT} FT'),
        ('ON DECK', 'idle, brakes, nozzles aft'),
        ('MARSHAL', f'if told to hold: right astern, {HARRIER_MARSHAL_BASE_NM} NM + {MARSHAL_STEP_NM} NM per {MARSHAL_STEP_FT} FT '
                    f'({HARRIER_MARSHAL_EXAMPLE_FT} FT: {example} NM)')])
    return sheet.footer((HARRIER_SHIPS_NOTE,
                         'Not a real chart. Numbers: AV-8B training mission 9, as printed in Chuck’s Guide to '
                         f'the AV-8B N/A; weather limits: manual of the module, page {HARRIER_MANUAL_PAGES[0]}.'))


def harrier_case_3(ships):
    sheet = Sheet(ships, 'TARAWA', 'HARRIER CASE III', 'VERTICAL LANDING · NIGHT OR INSTRUMENTS', 'T-2',
                  (f'CEILING BELOW {HARRIER_CASE_3_CEILING_FT} FT',
                   f'OR VISIBILITY BELOW {HARRIER_CASE_3_VISIBILITY_NM} NM', 'OR NIGHT, NO GOGGLES',
                   f'MAX {thousands(HOVER_WEIGHT_LB)} LB TO HOVER'),
                  HARRIER_BANDS)
    floor = HARRIER_STACK_FT[0]
    hold = marshal_distance(floor, HARRIER_MARSHAL_BASE_NM)
    sheet.frame(X0, 43.6, X1, 130.0)
    k, cx, cy = 2.66, 52.0, 54.5
    point = plan_frame(cx, cy, k)
    sheet.ship(cx, cy, 8, 'tarawa')
    sheet.brc(cx + 14, cy + 2, 6)
    for nm, half in ((HARRIER_CHECKS_NM, 32), (GATE_NM, 24), (hold, 20)):
        r, a = nm * k, math.radians(half)
        left, right = (cx - r * math.sin(a), cy + r * math.cos(a)), (cx + r * math.sin(a), cy + r * math.cos(a))
        sheet.curve(f'M{xy(left)} {arc(r, 0, right)}', 0.22, '1.2,0.9', INK2)
        sheet.note(right[0] + 1, right[1] + 1, f'{nm} NM')

    # the final and the marshal pattern
    out, side = -24.6, -5.3
    sheet.polyline([point(out, 0), point(-1.6, 0)], 0.6)
    for ahead in (-22.8, -16, -8.3):
        sheet.arrow(*point(ahead, 0), 0)
    r = 2.65 * k
    a, b = point(-hold, 0), point(-hold, side)
    c, d = point(out, side), point(out, 0)
    sheet.curve(f'M{xy(a)} {arc(r, 0, b)} L{xy(c)} {arc(r, 0, d)}')
    sheet.arrow(*point(-22.8, side), 180)
    for ahead in (-hold, -GATE_NM, -HARRIER_CHECKS_NM):
        sheet.dot(*point(ahead, 0))
    sheet.label(point(0, side)[0] - 2, point(-22.2, 0)[1],
                ['MARSHAL', 'directly astern, left turns', f'{floor} FT or above'], 'end')
    sheet.label(cx + 2.6, point(-17.6, 0)[1], ['DESCENT', 'from your hold to the gate:', 'FT per NM in the table'])
    sheet.label(cx + 2.6, point(-GATE_NM, 0)[1] + 4.4,
                [f'GATE {GATE_NM} NM · {GATE_FT} FT', f'APU on, radar altimeter set to {HARRIER_RADALT_FT} FT'])
    sheet.label(cx + 2.6, point(-HARRIER_CHECKS_NM, 0)[1] + 4.4,
                [f'{HARRIER_CHECKS_NM} NM · {GATE_FT} FT', 'landing checks done'])

    # the marshal stack, then the hold overhead
    tx = 100.0
    sheet.title(tx, 50, 'MARSHAL STACK')
    sheet.polyline([(tx, 51.4), (X1 - 2.5, 51.4)], 0.3)
    for s, x, anchor in (('ALT FT', tx, 'start'), ('NM', tx + 15, 'end'), ('FT PER NM', tx + 28, 'end'),
                         ('PUSH', X1 - 3, 'end')):
        sheet.note(x, 54.8, s, SMALL, anchor=anchor)
    for i, altitude in enumerate(HARRIER_STACK_FT):
        y = 59.2 + 4.3 * i
        sheet.note(tx, y, f'{altitude}', LARGE, BOLD)
        sheet.note(tx + 15, y, f'{marshal_distance(altitude, HARRIER_MARSHAL_BASE_NM)}', LARGE, BOLD, anchor='end')
        sheet.note(tx + 28, y, f'{feet_per_nm(altitude)}', LARGE, fill=INK, anchor='end')
        sheet.blank(tx + 31, X1 - 3, y + .5)
    sheet.note(tx, 95.2, f'distance = altitude ÷ {MARSHAL_STEP_FT // MARSHAL_STEP_NM} + {HARRIER_MARSHAL_BASE_NM}')
    sheet.title(tx, 103, 'OR HOLD OVERHEAD')
    sheet.polyline([(tx, 104.4), (X1 - 2.5, 104.4)], 0.3)
    for i, s in enumerate((f'fix: {HARRIER_OVERHEAD_NM} NM, {HARRIER_OVERHEAD_BEARING:03d}° from the bow',
                           f'inbound BRC + {HARRIER_OVERHEAD_BEARING + 180}°',
                           f'left turns, {HARRIER_OVERHEAD_LEG_NM} NM legs', f'{floor} FT or above')):
        sheet.note(tx, 108.2 + 3.1 * i, s)

    # profile
    sheet.frame(X0, 133.0, X1, 168.5, 'FINAL BY DME')

    def gx(nm):
        return X1 - 11 - nm * 9.75

    def gy(ft):
        return 161.4 - ft * 0.0148

    checks, upper, lower, last = HARRIER_FINAL
    over_deck = DECK_HEIGHT_DRAWN_FT + HOVER_FT
    sheet.polyline([(gx(-1), gy(0)), (gx(12.4), gy(0))], 0.25, stroke=INK2)
    fixes = ((GATE_NM, GATE_FT),) + HARRIER_FINAL
    sheet.polyline([(gx(12.4), gy(GATE_FT))] + [(gx(nm), gy(ft)) for nm, ft in fixes]
                   + [(gx(.65), gy(last[1])), (gx(.06), gy(over_deck)), (gx(-.12), gy(over_deck))], 0.65)
    sheet.doc.add('Runways', rect(gx(.05), gy(DECK_HEIGHT_DRAWN_FT), 7, gy(0) - gy(DECK_HEIGHT_DRAWN_FT), INK))
    for nm, ft in fixes:
        sheet.polyline([(gx(nm), gy(0)), (gx(nm), gy(0) + .9)], 0.25, stroke=INK2)
        sheet.note(gx(nm), gy(0) + 4.2, f'{nm}', LARGE, BOLD, anchor='middle')
        sheet.dot(gx(nm), gy(ft))
        level = nm >= HARRIER_CHECKS_NM      # the height is centred over the dot on the level leg, beside it after
        sheet.note(gx(nm) + (0 if level else 1.1), gy(ft) - (2.0 if level else 1.5), f'{ft} FT', LARGE, BOLD,
                   anchor='middle' if level else 'start')
    sheet.note(gx(0), gy(0) + 4.2, '0 NM', SMALL, anchor='middle')
    sheet.note(gx(8.5), gy(GATE_FT) + 3.6, 'level', anchor='middle')
    near, far = HARRIER_HOVER_STOP_NM
    sheet.label(gx(1.75), gy(150) - 1.6, [f'{near} TO {far} NM', 'nozzles to hover stop'], 'end')
    sheet.polyline([(gx(1.7), gy(190)), (gx(.72), gy(375))], 0.2, stroke=INK2)
    above = f'{HARRIER_HOVER_LOW_FT} TO {HOVER_FT}'
    sheet.label(X1 - 1.5, gy(last[1]) - 7.0, ['OVER THE DECK', f'{above} FT'], 'end')

    per_nm = (upper[1] - last[1]) // (upper[0] - last[0])
    factor = per_nm // 60                   # ft/min for each knot of closure
    sheet.steps(X0, 173.6, [
        ('NAVAID', 'TACAN only: no AWLS signal came from the Tarawa in our DCS test '
                   f'({HARRIER_AWLS_TEST_NM} NM, {HARRIER_AWLS_TEST_DCS})'),
        ('', 'selecting AWLS can change the TACAN channel: check it after'),
        (f'{upper[0]} NM TO {last[0]} NM', f'{per_nm} FT per NM: closure in KT × {factor} = FT/MIN '
                                          f'({HARRIER_EXAMPLE_KT} KT: {HARRIER_EXAMPLE_KT * factor} FT/MIN)'),
        ('LENS', f'{HARRIER_GLIDE_DEG}° glide path'),
        ('OVER THE SHIP', f'hover {above} FT above the deck, level cross, then straight down (T-1)'),
        ('RADIO', '“inbound” is answered as by an airfield: a heading, no Case, no marshal')])
    first_page, last_page = HARRIER_MANUAL_PAGES
    return sheet.footer((f'{HARRIER_SHIPS_NOTE} The manual gives no speed for Case III.',
                         f'Not a real chart. Numbers: manual of the DCS AV-8B N/A module, pages {first_page} to '
                         f'{last_page}; hover weight as T-1; descent figures computed.'))


# file stem -> page
PAGES = {
    'CV-1_Case_I': case_1,
    'CV-2_Case_II': case_2,
    'CV-3_Case_III': case_3,
    'H-1_Helicopters': helicopters,
    'T-1_Harrier_Case_I': harrier,
    'T-2_Harrier_Case_III': harrier_case_3,
}
DECKS_DRAWN = ('nimitz', 'tarawa')


def helicopter_spot(deck, name):
    """The helicopter spot `name` of a deck, or None."""
    return next((s for s in deck['helicopter_spots'] if s['spot'] == name), None)


def load_ships(path):
    """The decks of `decks.json` by id, read and checked by `decks.load`; `decks.DeckError` if something drawn here is
    missing: a deck, the angled deck of the Nimitz class or the Tarawa spot of T-1."""
    ships = {d['id']: d for d in decks.load(path)['decks']}
    missing = [i for i in DECKS_DRAWN if i not in ships]
    if missing:
        raise decks.DeckError(f'{path}: missing deck(s): {", ".join(missing)}')
    if not ships['nimitz'].get('runway'):
        raise decks.DeckError(f'{path}: nimitz: missing runway')
    if not helicopter_spot(ships['tarawa'], HARRIER_SPOT):
        raise decks.DeckError(f'{path}: tarawa: missing helicopter spot {HARRIER_SPOT}')
    return ships


def draw_all(ships):
    """[(stem, SVG)] of the six pages."""
    export.load_cairosvg()
    return [(stem, draw(ships)) for stem, draw in PAGES.items()]
