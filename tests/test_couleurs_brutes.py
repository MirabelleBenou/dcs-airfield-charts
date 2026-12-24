"""Couleurs brutes de DCS : reconnaissance du jeu de couleurs, refus, piste marquee avant un taxiway, balises ICLS, memoire du
masque des batiments, etalonnage des tuiles dans un desert uni. Les tests sur captures demandent les echantillons."""
import contextlib
import io
import json
import shutil
import subprocess
import sys

import cv2
import numpy as np
import pytest
from PIL import Image

from conftest import ROOT, _link
from render import analysis, dcsdata, runways, vector
from test_tuiles_monde import ECRAN_MOYEN, FauxDcs, Monde, args, cfg, f10capture, ft, T   # noqa: F401  (cfg : fixture)

THEATRES = ('Syria', 'Caucasus', 'MarianaIslands', 'PersianGulf')


# ---------- reconnaissance du jeu de couleurs ----------
def _img(*aplats):
    """Image grise de 200 x 200 portant, ligne apres ligne, `n` pixels de chaque couleur de `aplats` : (rgb, n)."""
    img = np.full((200 * 200, 3), 200, np.uint8)
    i = 0
    for rgb, n in aplats:
        img[i:i + n] = rgb
        i += n
    return img.reshape(200, 200, 3)


def _colour(theatre, colours, kind='pavement'):
    return vector.palette(theatre, colours)[kind][0]


@pytest.mark.parametrize('theatre', THEATRES)
@pytest.mark.parametrize('colours', vector.COLOUR_SETS)
def test_each_set_is_recognised_by_its_pavement_or_its_buildings(theatre, colours):
    for kind in ('pavement', 'building'):
        assert vector.recognise_colours(_img((_colour(theatre, colours, kind), 600)), 1.0, theatre) == colours


@pytest.mark.parametrize('theatre', THEATRES)
def test_nothing_is_recognised_below_500_m2_or_when_both_sets_weigh_the_same(theatre):
    ref, raw = _colour(theatre, 'reference'), _colour(theatre, 'raw')
    assert vector.recognise_colours(_img((raw, 499)), 1.0, theatre) is None
    assert vector.recognise_colours(_img((raw, 500)), 1.0, theatre) == 'raw'
    assert vector.recognise_colours(_img((raw, 2000)), 0.5, theatre) == 'raw'          # 500 m2 a 0,5 m/px
    assert vector.recognise_colours(_img((ref, 3000), (raw, 3000)), 1.0, theatre) is None
    assert vector.recognise_colours(_img((ref, 2999), (raw, 600)), 1.0, theatre) is None
    assert vector.recognise_colours(_img((ref, 3000), (raw, 600)), 1.0, theatre) == 'reference'


def test_pavement_and_buildings_add_up():
    img = _img((_colour('Syria', 'raw'), 300), (_colour('Syria', 'raw', 'building'), 300))
    assert vector.recognise_colours(img, 1.0, 'Syria') == 'raw'


def test_reference_stays_the_default_of_every_function():
    for theatre in THEATRES + (None,):
        assert vector.palette(theatre) == vector.palette(theatre, 'reference')
    assert vector.palette('Syria', 'raw') == {'pavement': ((148, 145, 132), 12), 'building': ((90, 88, 74), 14)}
    assert vector.palette('caucasus', 'raw') == {'pavement': ((197, 195, 172), 12), 'building': ((39, 39, 39), 10)}
    assert vector.palette('Mariana Islands', 'raw') == {'pavement': ((157, 160, 151), 12), 'building': ((76, 65, 76), 14)}
    img = np.array([[(255, 255, 255), (216, 216, 216), (255, 255, 215), (230, 230, 163)]], np.uint8)
    assert vector.clear_marking_mask(img, 'raw').tolist() == [[True, True, False, False]]
    assert vector.clear_marking_mask(img).tolist() == [[False, False, False, True]]


@pytest.mark.parametrize('base', ['Adana', 'Konya', 'Abu_al-Duhur'])
def test_the_published_captures_are_reference(samples, base):
    folder = samples / 'syria' / base
    mpp = json.loads((folder / 'base.json').read_text(encoding='utf-8'))['m_per_px']
    Image.MAX_IMAGE_PIXELS = None
    img = np.asarray(Image.open(folder / 'mosaic.png').convert('RGB'))
    assert vector.recognise_colours(img, mpp, 'Syria') == 'reference'


# ---------- Al Dhafra, capture aux couleurs brutes ----------
@pytest.fixture(scope='module')
def dhafra(samples, tmp_path_factory):
    """(ChartData, journal, sortie d'erreur) d'une seule analyse."""
    if not (samples / 'persiangulf' / 'Dhafra_AFB' / 'mosaic.png').is_file():
        pytest.skip('echantillon Al Dhafra absent')
    import config
    w = tmp_path_factory.mktemp('dhafra')
    _link(samples / 'persiangulf', w / 'out' / 'persiangulf')
    path = w / 'config.json'
    path.write_text(json.dumps({'work_dir': str(w), 'dcs_install': str(samples / 'persiangulf' / 'dcs_install')}), encoding='utf-8')
    conf, _ = config.load_config(['x', '--config', str(path)])
    lines, err = [], io.StringIO()
    with contextlib.redirect_stderr(err):
        data = analysis.analyze(conf, 'PersianGulf', 'Dhafra_AFB', 1985, log=lines.append)
    return data, lines, err.getvalue()


def test_dhafra_is_read_as_raw(dhafra):
    _, lines, err = dhafra
    assert 'F10 colours: raw DCS colours' in lines
    assert 'WARNING' not in err


def test_dhafra_runways(dhafra):
    data = dhafra[0]
    names = sorted(tuple(sorted(e.name for e in data.ends if e.rw == i)) for i in range(len(data.runways)))
    assert names == [('13L', '31R'), ('13R', '31L')]
    for r in data.runways:
        assert r.length == pytest.approx(3656, abs=15) and r.ends_mode == 'barres' and 55 <= r.width <= 75


def test_dhafra_buildings_and_ils(dhafra):
    data = dhafra[0]
    assert len(data.bld_rings) > 100
    ils = {e.name: (e.ils or '').split(' ')[0] for e in data.ends}
    assert ils == {'13L': 'IMA', '13R': 'LMA', '31L': 'RMA', '31R': 'MMA'}


# ---------- refus ----------
def test_build_chart_refuses_unknown_colours_and_writes_nothing(samples, tmp_path):
    src = samples / 'syria' / 'Adana'
    folder = tmp_path / 'work' / 'out' / 'syria' / 'Adana'
    folder.mkdir(parents=True)
    for name in ('base.json', 'rn4_points.json'):
        shutil.copy(src / name, folder / name)
    Image.MAX_IMAGE_PIXELS = None
    img = np.asarray(Image.open(src / 'mosaic.png').convert('RGB'))
    Image.fromarray(cv2.add(img, (25, 25, 25, 0))).save(folder / 'mosaic.png', compress_level=1)
    conf = tmp_path / 'config.json'
    conf.write_text(json.dumps({'work_dir': str(tmp_path / 'work'), 'dcs_install': str(samples / 'dcs_install')}), encoding='utf-8')
    r = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'render' / 'build_chart.py'), 'Syria', 'Adana', '--config', str(conf),
                        '--out', str(tmp_path / 'charts')], capture_output=True, text=True)
    assert r.returncode == 2, r.stderr
    assert 'Traceback' not in r.stderr
    assert r.stderr.startswith('the colours of this capture are not those of the F10 map in Alt mode for Syria (most common: ')
    assert r.stderr.endswith('). Turn off ReShade, colour filters and HDR, put the DCS gamma back to its default, '
                             'then capture again in Alt mode.\n')
    assert r.stderr.count(';') == 2 and r.stderr.count('\n') == 1
    assert not (tmp_path / 'charts').exists()


def test_common_colours_most_frequent_first():
    img = _img(((1, 2, 3), 50), ((9, 8, 7), 70))
    assert vector.common_colours(img) == [(200, 200, 200), (9, 8, 7), (1, 2, 3)]


# ---------- une piste marquee passe avant un taxiway ----------
def test_a_marked_runway_wins_over_longer_unmarked_taxiways():
    """Cas Al Dhafra 13R/31L : la piste (4 267 m, 14 blocs) contre des taxiways de 5 909 et 4 718 m sans marquage."""
    cands = [{'heading': 130.0, 'width': 80.0, 'length': 5909.0, 'blocks': 0},
             {'heading': 130.0, 'width': 75.0, 'length': 4718.0, 'blocks': 0},
             {'heading': 130.0, 'width': 71.0, 'length': 4267.0, 'blocks': 14}]
    assert runways.pair_free([130.0], [0], cands) == {0: 0}
    assert runways.pair_free([130.0], [0], cands, marked_first=True) == {0: 2}


def test_marked_first_applies_the_75_percent_rule_among_marked_candidates():
    cands = [{'heading': 130.0, 'width': 90.0, 'length': 1000.0, 'blocks': 3},
             {'heading': 130.0, 'width': 40.0, 'length': 3000.0, 'blocks': 2},
             {'heading': 130.0, 'width': 99.0, 'length': 6000.0, 'blocks': 1}]
    assert runways.pair_free([130.0], [0], cands, marked_first=True) == {0: 1}
    assert runways.pair_free([10.0], [0], cands, marked_first=True) == {}
    unmarked = [dict(c, blocks=0) for c in cands]
    assert runways.pair_free([130.0], [0], unmarked, marked_first=True) == runways.pair_free([130.0], [0], unmarked)


# ---------- balises ----------
def _block(bid, typ, callsign):
    return ("\t{\n\t\tdisplay_name = _('x');\n\t\tbeaconId = '%s';\n\t\ttype = BEACON_TYPE_%s;\n\t\tcallsign = '%s';\n"
            "\t\tfrequency = 108700000.000000;\n\t\tposition = { 1.0, 2.0, 3.0 };\n\t\tdirection = 0.0;\n\t};\n" % (bid, typ, callsign))


def test_an_icls_block_does_not_replace_the_ils_of_the_same_id(tmp_path):
    path = tmp_path / 'beacons.lua'
    path.write_text('beacons = {\n' + _block('airfield1_0', 'ILS_LOCALIZER', 'ILS1') + _block('airfield1_0', 'ICLS_LOCALIZER', 'CV')
                    + _block('airfield1_9', 'ICLS_GLIDESLOPE', 'NEW') + '}\n', encoding='utf-8')
    got = dcsdata.parse_beacons_lua(path)
    assert (got['airfield1_0'].type, got['airfield1_0'].callsign) == ('ILS_LOCALIZER', 'ILS1')
    assert (got['airfield1_9'].type, got['airfield1_9'].callsign) == ('ICLS_GLIDESLOPE', 'NEW')


# ---------- masque des batiments ----------
def _old_building_mask(img, pav, mpp):
    """L'ancien calcul de `vector.building_mask` (tri de toute la mosaique), recopie."""
    m = vector.near_color(img, *vector.palette(None)['building'])
    m = vector.open_mask(m, vector.BUILDING_OPEN_M, mpp)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m.view(np.uint8), connectivity=8)
    if n <= 1:
        return m, n
    dist = vector.distance_to_mask_m(pav, mpp)
    dmin = np.full(n, np.inf)
    flat = lab.ravel()
    order = np.argsort(flat, kind='stable')
    sl = flat[order]
    starts = np.searchsorted(sl, np.arange(n))
    dflat = dist.ravel()[order]
    dmin[1:] = np.minimum.reduceat(dflat, starts[1:])
    keep = np.zeros(n, bool)
    area = stats[:, cv2.CC_STAT_AREA] * mpp * mpp
    keep[1:] = (dmin[1:] < vector.BUILDING_NEAR_M) & (area[1:] >= vector.BUILDING_MIN_M2)
    mk = keep[lab]
    nb, labb, stb, _ = cv2.connectedComponentsWithStats((~mk).view(np.uint8), connectivity=4)
    h, w = mk.shape
    x, y = stb[:, cv2.CC_STAT_LEFT], stb[:, cv2.CC_STAT_TOP]
    touches = (x == 0) | (y == 0) | (x + stb[:, cv2.CC_STAT_WIDTH] == w) | (y + stb[:, cv2.CC_STAT_HEIGHT] == h)
    hole = (~touches) & (stb[:, cv2.CC_STAT_AREA] * mpp * mpp <= 40.0)
    hole[0] = False
    return mk | hole[labb], int(keep.sum())


@pytest.mark.parametrize('seed', range(6))
def test_building_mask_is_bit_identical_to_the_old_computation(seed):
    rng = np.random.default_rng(seed)
    img = np.full((300, 400, 3), 255, np.uint8)
    for _ in range(60):
        r, c, h, w = rng.integers(0, 280), rng.integers(0, 380), rng.integers(4, 30), rng.integers(4, 30)
        img[r:r + h, c:c + w] = vector.BUILDING_RGB if rng.random() < 0.8 else 255
    pav = np.zeros((300, 400), bool)
    r = int(rng.integers(0, 280))
    pav[r:r + 10, :int(rng.integers(20, 200))] = True
    want, n_want = _old_building_mask(img, pav, 0.7)
    got, n_got = vector.building_mask(img, pav, 0.7)
    assert n_got == n_want and np.array_equal(got, want)


# ---------- etalonnage des tuiles dans un desert uni ----------
@pytest.fixture
def passe(cfg, monkeypatch):
    """Passe planifiee ; `lire(k)` de `shifts` dit ce que la correlation de phase voit au k-ieme aerodrome (vrai `calibrate`) :
    'ok', 'uniforme' (aucun deplacement), 'desaccord' (quatre mesures qui different), 'loin' (d'accord, loin de la prevision)."""
    cfg(ecran=ECRAN_MOYEN)
    z = ft.Zone(ft._parser().parse_args(ft._recoller_rectangle(args('plan', 'Syria', zoom=15, rectangle='35.00,36.00,35.02,36.02')[1:])))
    g = ft.assurer_grille(z)
    FauxDcs(Monde('bruit'), ECRAN_MOYEN).installer(monkeypatch)
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('alt', 0.5, 100.0))
    pred = T.mpp_camera(g['commanded_alt_m'])
    zones, plan = [], []
    real = f10capture.calibrate

    def calibrate(zone, alt, mpp_pred, odir, label, prog=None):
        zones.append((zone, odir, label))
        kind = plan[len(zones) - 1]
        calls = []

        def shift(a, b):
            px = f10capture.CALIB_STEP_M / pred
            calls.append(None)
            if kind == 'uniforme':
                return 0.0, 0.0, 0.2
            px *= 1.1 if kind == 'loin' else 3.0 if kind == 'desaccord' and len(calls) == 3 else 1.0
            return (0.0, px, 0.5) if len(calls) % 2 else (-px, 0.0, 0.5)
        monkeypatch.setattr(f10capture, 'phase_shift', shift)
        return real(zone, alt, mpp_pred, odir, label, prog)
    monkeypatch.setattr(f10capture, 'calibrate', calibrate)
    return z, g, plan, zones, pred


@pytest.mark.parametrize('kind', ['uniforme', 'desaccord'])
def test_an_unreadable_airfield_gives_way_to_the_next(passe, capsys, kind):
    z, g, plan, zones, pred = passe
    plan.extend([kind, 'ok'])
    before = f10capture.CALIB_STEP_M
    cal = ft._etalonner(z, g)
    assert f10capture.CALIB_STEP_M == before
    assert cal['calibrated'] is True and cal['mpp'] == pytest.approx(pred) and 'reason' not in cal
    assert len(zones) == 2 and zones[0][0] != zones[1][0] and zones[0][1] != zones[1][1]
    assert cal['airfield'] in zones[1][2] and cal['folder'] == zones[0][1].name
    assert (zones[0][1] / 'calib' / 'nw_c0.png').is_file() and (zones[1][1] / 'calib' / 'nw_c0.png').is_file()
    assert capsys.readouterr().out.count('calibration unreadable at ') == 1


def test_five_unreadable_airfields_keep_the_predicted_scale(passe, capsys):
    z, g, plan, zones, pred = passe
    plan.extend(['uniforme'] * 5)
    before = f10capture.CALIB_STEP_M
    cal = ft._etalonner(z, g)
    assert f10capture.CALIB_STEP_M == before
    assert len(zones) == 5 and len({label for _, _, label in zones}) == 5
    assert cal['calibrated'] is False and cal['mpp'] == cal['mpp_predicted'] == pred
    assert cal['reason'].startswith('aucun deplacement mesure')
    assert {'measures', 'spread_rel', 'dev_vs_predicted_rel', 'align_deg', 'airfield', 'alt_m', 'folder', 'mode'} <= set(cal)
    out = capsys.readouterr().out
    assert out.count('calibration unreadable at ') == 5 and 'WARNING calibration unreadable' in out


def test_a_coherent_failure_stops_at_the_first_airfield(passe):
    z, g, plan, zones, _ = passe
    plan.extend(['loin', 'ok'])
    before = f10capture.CALIB_STEP_M
    with pytest.raises(f10capture.AskCdP, match='prevision'):
        ft._etalonner(z, g)
    assert len(zones) == 1 and f10capture.CALIB_STEP_M == before
