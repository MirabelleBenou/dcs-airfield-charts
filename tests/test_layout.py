"""Zones, regle des parkings (cadrage 4.5 et addendum 2), placement des etiquettes et des numeros."""
import math

import numpy as np
import pytest

from render import layout
from render.layout import Zone


class P:
    def __init__(self, name, x, z):
        self.name, self.x, self.z, self.zone = name, x, z, -1


def Z(i, ext_x, ext_z, s):
    return Zone(i, f'P{i + 1}', [i], 0.0, ext_x, 0.0, ext_z, s, '01', '09')


# ---------- zones ----------
def test_zones_single_link_sorted_by_count():
    pk = [P('1', 0, 0), P('2', 0, 100), P('3', 0, 200), P('4', 0, 440),       # liens de 100 m : 1-2-3, puis 4 a 240 m de 3
          P('5', 2000, 0), P('6', 2100, 0)]
    zones = layout.make_zones(pk)
    assert [z.label for z in zones] == ['P1', 'P2']
    assert [z.count for z in zones] == [4, 2]                    # 240 m < 250 m : 4 rejoint la zone de 1-2-3
    assert [p.zone for p in pk] == [0, 0, 0, 0, 1, 1]
    far = layout.make_zones([P('1', 0, 0), P('2', 0, 251)])
    assert [z.count for z in far] == [1, 1]


def test_reading_scale_bounds_and_value():
    pts = [(0, 0), (0, 20), (0, 40), (0, 60)]                    # plus proche voisin : 20 m partout
    assert layout.reading_scale(pts) == pytest.approx(3.8 / 20)
    assert layout.reading_scale([(0, 0), (0, 2)]) == layout.READ_MAX
    assert layout.reading_scale([(0, 0), (0, 500)]) == layout.READ_MIN
    assert layout.ratio_text(0.1515) == '1:6601'


# ---------- regle des pages (cadrage 4.5) ----------
FRAME = (10.0, 40.0, 126.0, 130.0)


def occ(full):
    w, h = int(FRAME[2] / layout.CELL_MM), int(FRAME[3] / layout.CELL_MM)
    return np.full((h, w), full, bool)


def center_of(z):
    return 70.0, 100.0


def test_rule1_numbers_on_plan_when_plan_scale_is_enough():
    zones = [Z(0, 300, 300, 0.05), Z(1, 300, 300, 0.04)]
    d = layout.decide_mode(zones, 0.041, occ(False), (FRAME[0], FRAME[1]), FRAME, center_of)
    assert d['mode'] == 1                                        # 0,041 >= 80 % de 0,05 et de 0,04


def test_rule2_insets_in_voids_when_they_fit():
    zones = [Z(0, 300, 300, 0.2), Z(1, 200, 200, 0.2), Z(2, 100, 100, 0.2)]
    d = layout.decide_mode(zones, 0.02, occ(False), (FRAME[0], FRAME[1]), FRAME, center_of)
    assert d['mode'] == 2 and d['f'] >= layout.F_MIN
    boxes = d['boxes']
    assert len(boxes) == 3
    for b in boxes:                                              # dans le cadre
        assert b.x >= FRAME[0] and b.x + b.w <= FRAME[0] + FRAME[2]
        assert b.y - layout.TITLE_MM >= FRAME[1] and b.y + b.h <= FRAME[1] + FRAME[3]
    for i, a in enumerate(boxes):                                # sans recouvrement
        for b in boxes[i + 1:]:
            assert (a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y - layout.TITLE_MM
                    or b.y + b.h <= a.y - layout.TITLE_MM)


def test_rule2_f_goes_down_in_steps_of_005_to_the_largest_that_fits():
    zones = [Z(0, 480, 480, 0.2)]                                # 570 m x 0,2 = 114 mm a f = 1 : tient ; 126 mm de large
    d1 = layout.decide_mode(zones, 0.02, occ(False), (FRAME[0], FRAME[1]), FRAME, center_of)
    assert d1['mode'] == 2 and d1['f'] == 1.0
    big = [Z(0, 780, 780, 0.2)]                                  # 870 m x 0,2 = 174 mm a f = 1 : f doit descendre
    d2 = layout.decide_mode(big, 0.02, occ(False), (FRAME[0], FRAME[1]), FRAME, center_of)
    assert d2['mode'] == 2 and d2['f'] < 1.0 and abs(d2['f'] * 20 - round(d2['f'] * 20)) < 1e-6


def test_rule3_pages_when_no_void_and_fewest_pages():
    zones = [Z(i, 900, 900, 0.2) for i in range(4)]
    d = layout.decide_mode(zones, 0.02, occ(True), (FRAME[0], FRAME[1]), FRAME, center_of)
    assert d['mode'] == 3
    n_boxes = sum(len(p) for p in d['pages'])
    assert n_boxes == 4 and d['reduced'] == {}
    # le nombre de pages est le minimum sur tous les f de [0,65 ; 1], rangements en lignes ou en colonnes confondus
    best = min(len(layout._layout_pages(zones, f, {})[1]) for f in layout.f_values())
    assert len(d['pages']) == best
    # le plus grand f qui garde ce nombre de pages
    assert all(len(layout._layout_pages(zones, f, {})[1]) > best for f in layout.f_values() if f > d['f'])


def test_pages_inside_usable_area_without_overlap():
    zones = [Z(i, 300 + 40 * i, 250 + 30 * i, 0.15) for i in range(7)]
    d = layout.plan_pages(zones)
    ux, uy, W, H = layout.USABLE
    for page in d['pages']:
        for i, a in enumerate(page):
            assert a.x >= ux - 1e-6 and a.x + a.w <= ux + W + 1e-6
            assert a.y - layout.TITLE_MM >= uy - 1e-6 and a.y + a.h <= uy + H + 1e-6
            for b in page[i + 1:]:
                assert (a.x + a.w <= b.x + 1e-6 or b.x + b.w <= a.x + 1e-6 or a.y + a.h <= b.y - layout.TITLE_MM + 1e-6
                        or b.y + b.h <= a.y - layout.TITLE_MM + 1e-6)


def test_oversize_inset_is_brought_back_to_usable_area():
    z = Z(0, 3000, 3000, 0.4)
    b = layout.make_inset(z, 1.0, layout.USABLE[2], layout.USABLE[3])
    assert b.w <= layout.USABLE[2] + 1e-9 and b.total_h <= layout.USABLE[3] + 1e-9


# ---------- addendum 2 : reduction des plus grands encarts ----------
def test_reduction_saves_a_page_with_k_in_range():
    zones = [Z(0, 700, 700, 0.2)] + [Z(i, 200, 300, 0.2) for i in (1, 2, 3)]
    assert len(layout._layout_pages(zones, layout.F_MIN, {})[1]) == 2          # sans reduction : 2 pages
    plan = layout.plan_pages(zones)
    assert len(plan['pages']) == 1
    assert list(plan['reduced']) == ['P1']
    assert layout.K_MIN <= plan['reduced']['P1'] < 1.0
    assert plan['f'] == layout.F_MIN
    inset = [b for b in plan['pages'][0] if b.zone.label == 'P1'][0]
    assert inset.k == plan['reduced']['P1']
    assert inset.s == pytest.approx(0.2 * layout.F_MIN * inset.k)             # son propre rapport d'echelle


def test_reduction_one_by_one_largest_first():
    zones = [Z(0, 800, 800, 0.2)] + [Z(i, 200, 300, 0.2) for i in range(1, 6)]
    plan = layout.plan_pages(zones)
    assert len(plan['pages']) == 1
    assert list(plan['reduced'])[0] == 'P1' and plan['reduced']['P1'] == layout.K_MIN
    assert 'P2' in plan['reduced'] and layout.K_MIN <= plan['reduced']['P2'] < 1.0


def test_no_reduction_when_it_cannot_save_a_page():
    zones = [Z(i, 900, 900, 0.2) for i in range(4)]
    plan = layout.plan_pages(zones)
    assert plan['reduced'] == {}
    assert all(b.k == 1.0 for pg in plan['pages'] for b in pg)


def test_no_reduction_when_already_one_page():
    plan = layout.plan_pages([Z(0, 300, 300, 0.2), Z(1, 200, 200, 0.2)])
    assert plan['reduced'] == {} and len(plan['pages']) == 1


# ---------- numeros et etiquettes ----------
def overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def test_numbers_first_free_position_and_no_overlap():
    pts = [(10.0, 10.0), (10.0, 12.0), (12.5, 10.0), (50.0, 50.0)]
    out = layout.place_numbers(pts, [2.0] * 4, 1.8, 0.8)
    assert out[3][0] == 'NE'                                      # isole : premiere position
    rects = [o[1] for o in out]
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not overlap(rects[i], rects[j])
    for k, (cx, cy) in enumerate(pts):                            # aucun numero sur un point
        for r in rects:
            assert not layout.circle_rect_overlap(cx, cy, 0.8, r)


def test_labels_do_not_overlap_each_other_forbidden_zones_or_parkings():
    ways = [('A', np.array([[10.0, 50.0], [110.0, 50.0]]), 100.0),
            ('B', np.array([[10.0, 52.0], [110.0, 52.0]]), 100.0),          # presque confondue avec A
            ('C', np.array([[60.0, 10.0], [60.0, 90.0]]), 80.0),
            ('A', np.array([[10.0, 80.0], [20.0, 80.0]]), 10.0)]             # meme nom, plus courte : ignoree
    forbidden = [(55.0, 45.0, 65.0, 56.0)]
    parks = np.array([[35.0, 50.0], [85.0, 50.0]])
    w, h = 4.0, 2.6
    placed = layout.place_labels(ways, lambda nm: (w, h), forbidden, parks, 0.6, (0.0, 0.0, 148.0, 210.0))
    assert set(placed) <= {'A', 'B', 'C'} and 'A' in placed
    rects = {nm: (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2) for nm, (cx, cy) in placed.items()}
    names = sorted(rects)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            assert not overlap(rects[a], rects[b])
        for fz in forbidden:
            assert not layout._hits(rects[a], fz)
        for px, py in parks:
            assert not (rects[a][0] - 0.6 <= px <= rects[a][2] + 0.6 and rects[a][1] - 0.6 <= py <= rects[a][3] + 0.6)
    assert placed['A'][1] == pytest.approx(50.0)                  # sur la plus longue ligne de ce nom


def test_label_not_placed_is_omitted():
    ways = [('A', np.array([[10.0, 50.0], [30.0, 50.0]]), 20.0)]
    placed = layout.place_labels(ways, lambda nm: (4.0, 2.6), [(0.0, 40.0, 148.0, 60.0)], np.empty((0, 2)), 0.6, None)
    assert placed == {}


# ---------- rangees de numeros (lot parkings-v2) ----------
def _legacy_place_numbers(points, widths, text_h, dot_r, clip=None):
    """Regle des 8 positions d'avant le lot, telle quelle (reference des points hors rangee)."""
    from scipy.spatial import cKDTree
    off = dot_r + 0.35
    placed, out = [], []
    tree = cKDTree(np.array(points, float)) if points else None
    for (cx, cy), w in zip(points, widths):
        chosen = None
        for pos in layout.POS8:
            rect, anc = layout.number_rect(pos, cx, cy, w, text_h, off)
            ok = True
            if clip is not None and not (rect[0] >= clip[0] and rect[1] >= clip[1] and rect[2] <= clip[2] and rect[3] <= clip[3]):
                ok = False
            if ok and any(layout.rects_overlap(rect, r2) for r2 in placed):
                ok = False
            if ok and tree is not None:
                for j in tree.query_ball_point([(rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2],
                                               (rect[2] - rect[0] + rect[3] - rect[1]) / 2 + dot_r + 0.5):
                    if layout.circle_rect_overlap(points[j][0], points[j][1], dot_r, rect):
                        ok = False
                        break
            if ok:
                chosen = (pos, rect, anc)
                break
        if chosen is None:
            rect, anc = layout.number_rect(layout.POS8[0], cx, cy, w, text_h, off)
            chosen = (layout.POS8[0], rect, anc)
        placed.append(chosen[1])
        out.append(chosen)
    return out


def _no_conflict(pts, out, dot_r):
    rects = [o[1] for o in out]
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not overlap(rects[i], rects[j])
        for (cx, cy) in pts:
            assert not layout.circle_rect_overlap(cx, cy, dot_r, rects[i])


def test_row_of_five_all_numbers_same_side_without_overlap():
    pts = [(10.0 + 3.0 * k, 50.0 + 0.1 * (k % 2)) for k in range(5)]
    assert layout.find_rows(pts) == [[0, 1, 2, 3, 4]]
    out = layout.place_numbers(pts, [2.0] * 5, 1.8, 0.8)
    assert all(o[0] == 'ROW' and o[2] == 'middle' for o in out)
    assert all((o[1][1] + o[1][3]) / 2 > p[1] for o, p in zip(out, pts))      # tous sous leurs points (vers le bas de la page)
    _no_conflict(pts, out, 0.8)


def test_row_diagonal_same_side_perpendicular():
    pts = [(10.0 + 2.5 * k, 20.0 + 1.5 * k) for k in range(6)]
    out = layout.place_numbers(pts, [2.0] * 6, 1.8, 0.8)
    n = layout.row_normal(pts)
    assert n[1] > 0
    sides = [np.dot([(o[1][0] + o[1][2]) / 2 - p[0], (o[1][1] + o[1][3]) / 2 - p[1]], n) for o, p in zip(out, pts)]
    assert all(s > 0 for s in sides)
    _no_conflict(pts, out, 0.8)


def test_two_close_parallel_rows_keep_their_side_without_conflict():
    a = [(10.0 + 3.0 * k, 50.0) for k in range(5)]
    b = [(10.0 + 3.0 * k, 54.5) for k in range(5)]
    pts = a + b
    assert layout.find_rows(pts) == [list(range(5)), list(range(5, 10))]
    out = layout.place_numbers(pts, [2.0] * 10, 1.8, 0.8)
    assert all(o[0] == 'ROW' for o in out)
    for grp in (out[:5], out[5:]):
        ys = [(o[1][1] + o[1][3]) / 2 for o in grp]
        assert len({round(y, 6) for y in ys}) == 1                             # meme cote, meme alignement
    _no_conflict(pts, out, 0.8)


def test_row_takes_the_side_without_conflict():
    pts = [(10.0 + 3.0 * k, 50.0) for k in range(5)] + [(16.0, 52.2)]         # un point isole sous la rangee
    out = layout.place_numbers(pts, [2.0] * 6, 1.8, 0.8)
    assert all(o[0] == 'ROW' for o in out[:5])
    assert all((o[1][1] + o[1][3]) / 2 < p[1] for o, p in zip(out[:5], pts))  # cote bloque : la rangee passe dessus
    _no_conflict(pts, out, 0.8)


def test_row_blocked_on_both_sides_goes_entirely_to_free_placement():
    pts = [(10.0 + 3.0 * k, 50.0) for k in range(5)] + [(16.0, 52.2), (16.0, 47.8)]    # un point sous, un point dessus
    out = layout.place_numbers(pts, [2.0] * 7, 1.8, 0.8)
    assert not any(o[0] == 'ROW' for o in out)                                            # tout ou rien
    assert out == _legacy_place_numbers(pts, [2.0] * 7, 1.8, 0.8)


def test_isolated_points_keep_the_eight_positions_rule():
    pts = [(10.0, 10.0), (50.0, 80.0), (120.0, 30.0), (10.0, 90.0)]
    assert layout.find_rows(pts) == []
    out = layout.place_numbers(pts, [2.0, 2.4, 1.6, 2.0], 1.8, 0.8, clip=(0.0, 0.0, 148.0, 210.0))
    assert out == _legacy_place_numbers(pts, [2.0, 2.4, 1.6, 2.0], 1.8, 0.8, clip=(0.0, 0.0, 148.0, 210.0))
    assert out[0][0] == 'NE'


def test_curved_chain_is_not_a_row():
    pts = [(30.0 * math.cos(t), 30.0 * math.sin(t)) for t in np.linspace(0, math.pi, 7)]
    assert layout.find_rows(pts) == []


def test_row_normal_vertical_row_goes_right():
    pts = [(10.0, 10.0 + 3.0 * k) for k in range(4)]
    n = layout.row_normal(pts)
    assert n[0] > 0 and abs(n[1]) < 1e-9


# ---------- les encarts evitent les symboles de balise (cadrage ac-balise-sous-encart) ----------
def test_navaid_cells_marks_the_symbol_box_grown_by_one_millimetre():
    from render import compose
    shape = occ(False).shape
    c = layout.CELL_MM
    origin = (FRAME[0], FRAME[1])
    sym = [(40.0, 60.0, 43.0, 63.0), (90.0, 100.0, 93.0, 103.0)]
    m = compose.navaid_cells(sym, origin, shape)
    assert m.dtype == bool and m.shape == shape and compose.NAVAID_FREE_MM == 1.0
    ys, xs = np.nonzero(m)
    for x0, y0, x1, y1 in sym:                                   # chaque boite agrandie de 1 mm est marquee, rien au-dela de 1 cellule
        cx0, cx1 = int((x0 - 1.0 - origin[0]) / c) + 1, int((x1 + 1.0 - origin[0]) / c) - 1
        cy0, cy1 = int((y0 - 1.0 - origin[1]) / c) + 1, int((y1 + 1.0 - origin[1]) / c) - 1
        assert m[cy0:cy1 + 1, cx0:cx1 + 1].all()
    assert xs.min() >= int((40.0 - 1.0 - origin[0]) / c) - 1 and xs.max() <= int((93.0 + 1.0 - origin[0]) / c) + 1
    assert ys.min() >= int((60.0 - 1.0 - origin[1]) / c) - 1 and ys.max() <= int((103.0 + 1.0 - origin[1]) / c) + 1
    assert not compose.navaid_cells([], origin, shape).any()
    assert not m[int((50.0 - origin[1]) / c), int((70.0 - origin[0]) / c)]          # entre les deux symboles : libre


def test_insets_keep_clear_of_a_marked_navaid_symbol():
    from render import compose
    zones = [Z(0, 100, 100, 0.2)]
    origin = (FRAME[0], FRAME[1])
    free = occ(False)
    full = occ(True)
    b = layout.make_inset(zones[0], 0.2)
    nw, nh = int(math.ceil(b.w / layout.CELL_MM)) + 2, int(math.ceil(b.total_h / layout.CELL_MM)) + 2
    full[:nh, :nw] = False                                       # le seul vide : en haut a gauche
    full[nh // 2:nh // 2 + 1, nw // 2:nw // 2 + 1] = True       # ... et un symbole marque en plein milieu
    full[:nh, nw + 3:2 * nw + 3] = False                         # un second vide, plus loin
    centre = lambda z: (origin[0] + nw / 2 * layout.CELL_MM, origin[1] + nh / 2 * layout.CELL_MM)
    boxes = layout.place_in_voids(zones, 0.2, full, origin, FRAME, centre)
    assert boxes and boxes[0].x > origin[0] + (nw + 2) * layout.CELL_MM          # va dans le second vide
    full[:nh, nw + 3:2 * nw + 3] = True
    assert layout.place_in_voids(zones, 0.2, full, origin, FRAME, centre) is None
    assert layout.place_in_voids(zones, 0.2, free, origin, FRAME, centre)[0].x == pytest.approx(origin[0] + layout.CELL_MM)
