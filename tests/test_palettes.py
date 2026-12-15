"""Palette de la F10 par theatre (lot ac-caucasus) : table PALETTES, masques synthetiques. Hors table : les constantes d'origine."""
import numpy as np
import pytest

from render import vector

SYRIA_PAV, CAUC_PAV = (153, 149, 131), (214, 210, 182)
SYRIA_BLD, CAUC_BLD = (78, 74, 58), (22, 24, 22)
TREES = ((26, 56, 0), (36, 66, 0))
GROUND, ROAD = (94, 165, 101), (206, 134, 3)


def test_palette_table():
    cau = vector.palette('Caucasus')
    assert cau == {'pavement': (CAUC_PAV, 12), 'building': (CAUC_BLD, 10)}
    assert vector.palette('caucasus') == cau


@pytest.mark.parametrize('theatre', ['Syria', 'GermanyColdWar', 'PersianGulf', None, ''])
def test_theatre_outside_the_table_keeps_the_constants(theatre):
    assert vector.palette(theatre) == {'pavement': (vector.PAVEMENT_RGB, vector.PAVEMENT_TOL),
                                       'building': (vector.BUILDING_RGB, vector.BUILDING_TOL)}
    assert (vector.PAVEMENT_RGB, vector.PAVEMENT_TOL, vector.BUILDING_RGB, vector.BUILDING_TOL) == (SYRIA_PAV, 12, SYRIA_BLD, 14)


def _img(color, size=400, block=(100, 300)):
    img = np.full((size, size, 3), 255, np.uint8)
    img[block[0]:block[1], block[0]:block[1]] = color
    return img


def test_caucasus_pavement_is_detected_with_the_caucasus_palette_and_ignored_with_syria_one():
    img = _img(CAUC_PAV)
    assert vector.pavement_mask(img, 0.5, 'Caucasus')[200, 200]
    assert not vector.pavement_mask(img, 0.5, 'Syria')[200, 200]
    assert not vector.pavement_mask(img, 0.5)[200, 200]


def test_syria_pavement_is_detected_with_the_default_and_ignored_on_caucasus():
    img = _img(SYRIA_PAV)
    assert vector.pavement_mask(img, 0.5, 'Syria')[200, 200] and vector.pavement_mask(img, 0.5)[200, 200]
    assert not vector.pavement_mask(img, 0.5, 'Caucasus')[200, 200]


@pytest.mark.parametrize('color', [GROUND, ROAD, *TREES])
def test_caucasus_ground_roads_and_trees_are_never_pavement(color):
    assert not vector.pavement_mask(_img(color), 0.5, 'Caucasus').any()


def _buildings(img, theatre):
    pav = np.zeros(img.shape[:2], bool)
    pav[310:315, 100:300] = True
    return vector.building_mask(img, pav, 0.5, theatre)


def test_caucasus_building_palette():
    img = _img(CAUC_BLD)
    m, n = _buildings(img, 'Caucasus')
    assert n == 1 and m[200, 200]
    m, n = _buildings(img, 'Syria')
    assert not m.any()
    m, n = _buildings(_img(SYRIA_BLD), 'Syria')
    assert n == 1 and m[200, 200]
    m, n = _buildings(_img(SYRIA_BLD), 'Caucasus')
    assert not m.any()


@pytest.mark.parametrize('tree', TREES)
def test_a_tree_pixel_is_never_taken_for_a_building_on_caucasus(tree):
    m, n = _buildings(_img(tree), 'Caucasus')
    assert not m.any()


def test_the_exit_inventory_reads_the_pavement_with_the_palette_of_its_theatre(monkeypatch):
    """`capture/sorties.analyse_base` passe le theatre a `vector.pavement_mask` (les reperes H d'un theatre a palette propre)."""
    import sorties

    class Stop(Exception):
        pass

    seen = []

    def spy(img, mpp, theatre=None):
        seen.append(theatre)
        raise Stop

    monkeypatch.setattr(sorties, 'load_capture', lambda folder: ({}, type('G', (), {'mpp': 0.5})(), np.zeros((4, 4, 3), np.uint8)))
    monkeypatch.setattr(sorties, 'find_airdrome', lambda theatre, bj: ({'name': 'x', 'runway_geometry': [{'x': 0}]}, object()))
    monkeypatch.setattr(sorties.vector, 'pavement_mask', spy)
    with pytest.raises(Stop):
        sorties.analyse_base('Caucasus', '.', None)
    assert seen == ['Caucasus']
