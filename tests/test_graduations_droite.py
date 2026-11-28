"""Lot graduations-bord-droit : les traits de latitude du bord droit portent leur libelle (ancre `end`), comme ceux du bord gauche."""
from shapely.geometry import box
import pytest

from render import compose, page, republish, svgdoc
from render.fonts import CAP_HEIGHT, text_width

from test_labels import FRAME, synthetic_page

FX, FY, FW, FH = FRAME
H = page.GRAD_SIZE * CAP_HEIGHT


def rlab(y, s='33-50'):
    return page.GradLabel(FX + FW - 2.4, y, s, 'end')


class Proj:
    def to_latlon(self, x, z):
        return 33.0 + x / 111000.0, 35.0 + z / 93000.0


def test_graticule_specs_give_every_right_tick_an_end_label_mirroring_the_left_one():
    view = page.View(0.1, 0.0, 0.0, 74.0, 103.6)
    specs = compose.graticule_specs(view, FRAME, Proj())
    _, right, _, _ = compose.edge_ticks(view, FRAME, Proj())
    ends = [(ln, lab) for ln, lab in specs if lab and lab.anchor == 'end']
    assert right and len(ends) == len(right)
    for (y, text), (ln, lab) in zip(right, ends):
        assert lab.s == text and lab.x == pytest.approx(FX + FW - 2.4) and lab.y == pytest.approx(y + page.GRAD_SIZE * CAP_HEIGHT / 2)
        assert ln.startswith('<line')
    anchors = [lab.anchor for _, lab in specs if lab]
    first_end = anchors.index('end')
    assert set(anchors[:first_end]) == {'start'} and set(anchors[first_end + len(right):]) == {'middle'}   # gauche, droite, haut, bas


def test_end_label_leaving_the_frame_slides_along_its_edge_in_y():
    (x, y, reason), = page.place_graduations([rlab(FY + 0.5)], FRAME, {})
    assert reason == 'glisse' and x == FX + FW - 2.4 and y - H == pytest.approx(FY + 0.6)
    (x, y, reason), = page.place_graduations([rlab(FY + FH + 1.0)], FRAME, {})
    assert reason == 'glisse' and x == FX + FW - 2.4 and y == pytest.approx(FY + FH - 0.6)
    assert page.place_graduations([rlab(100.0)], FRAME, {}) == [(FX + FW - 2.4, 100.0, None)]


def test_end_label_touching_an_obstacle_is_removed():
    w = text_width('33-50', 'regular', page.GRAD_SIZE)
    ob = {'cap': [box(FX + FW - 2.4 - w - 6.0, 90.0, FX + FW - 2.4 - w - 0.9, 110.0)]}
    (x, y, reason), = page.place_graduations([rlab(100.0)], FRAME, ob)
    assert x is None and reason == 'cap'


def _with_end_label(svg, y=100.0):
    anchor = svgdoc.rect(*FRAME, 'none', svgdoc.INK, 0.35)
    tick = svgdoc.line(FX + FW, y, FX + FW - 1.8, y, svgdoc.INK, 0.3)
    assert anchor in svg
    return svg.replace(anchor, anchor + '\n' + tick + '\n' + page.grad_element(rlab(y + H / 2)), 1)


def test_republish_reads_an_end_label_without_error_and_keeps_it_when_free():
    svg = _with_end_label(synthetic_page())
    new, moves, _ = republish.retouch_labels(svg, 'T_10-9')
    assert page.grad_element(rlab(100.0 + H / 2)) in new
    assert not any(m[1] == '33-50' for m in moves)


def test_republish_slides_an_end_label_that_leaves_the_frame():
    svg = _with_end_label(synthetic_page(), y=FY + 0.1)
    new, moves, _ = republish.retouch_labels(svg, 'T_10-9')
    assert any(m[1] == '33-50' for m in moves)
    (_, y, _), = page.place_graduations([rlab(FY + 0.1 + H / 2)], FRAME, {})
    assert page.grad_element(rlab(0), None, y) in new


def test_republish_adds_no_label_to_a_page_without_right_labels():
    svg = synthetic_page()
    new, moves, _ = republish.retouch_labels(svg, 'T_10-9')
    grid = lambda t: [ln for _, _, ln in republish._layer_lines(t, 'Frame & grid')]
    assert not any('text-anchor="end"' in ln for ln in grid(new))
    assert len(grid(new)) == len(grid(svg))                                   # aucun element ajoute au calque
    assert not any(m[1] == '33-50' for m in moves)
