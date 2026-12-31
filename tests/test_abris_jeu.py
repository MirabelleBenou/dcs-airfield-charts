"""Pied du repertoire des heliports : `render/republish.py` reconnait les deux jeux de textes du pied publie, l'ancien et celui de
`render/directory.py` ; un pied qui n'est ni l'un ni l'autre arrete. Zips synthetiques, aucun echantillon."""
import io
import zipfile

import pytest
from PIL import Image, ImageDraw

import test_directory_line as tdl
from render import directory, republish


def engine_foot(im, no):
    """Pied d'une page publiee avec les textes du moteur et le pictogramme."""
    return republish.redraw_directory_foot(im, directory.FOOT_INDEX if no <= tdl.N_INDEX else directory.FOOT_LEFT)


def unknown_foot(im, no):
    return republish.redraw_directory_foot(im, 'Page: page of the PDF collection - position: somewhere else - nearest town: towns.json list')


@pytest.fixture(scope='module')
def retouched_pages():
    """Les pages a vignette telles que le zip les porte une fois la ville retouchee (rien a retoucher a la republication)."""
    tiles, _ = republish.directory_tiles('Syria')
    pages = {}
    for no, site, x, w, base2, town, dims, size in tiles:
        if no in tdl.SYRIA_PAGES:
            directory.draw_line2(ImageDraw.Draw(pages.setdefault(no, Image.new('RGB', directory.PAGE_PX, (255, 255, 255)))), x, w, base2, town, dims, size)
    return pages


def entries(path):
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist()}


@pytest.mark.parametrize('foot', [tdl.new_foot, engine_foot], ids=['old texts', 'engine texts'])
def test_a_page_with_either_set_of_footer_texts_comes_out_byte_identical(tmp_path, retouched_pages, foot):
    zin = tdl.make_zip(tmp_path / 'in.zip', retouched_pages, foot=foot)
    res = republish.republish_zip('Syria', zin, tmp_path / 'out.zip')
    d = res.directory
    assert d.foot == [] and d.foot_kept == list(range(1, 48)) and all(g < 1 for g in d.foot_gaps.values())
    a, b = entries(zin), entries(tmp_path / 'out.zip')
    assert [n for n in a if n.endswith('.jpg') and a[n] != b[n]] == []


def test_a_page_without_the_pictogram_is_redrawn_with_the_old_texts(tmp_path, retouched_pages):
    zin = tdl.make_zip(tmp_path / 'in.zip', retouched_pages, foot=tdl.old_foot)
    res = republish.republish_zip('Syria', zin, tmp_path / 'out.zip')
    assert len(res.directory.foot) == 47
    b = entries(tmp_path / 'out.zip')
    for no, text in ((1, republish.FOOT_INDEX_PUBLIE), (4, republish.FOOT_LEFT_PUBLIE)):
        im = Image.open(io.BytesIO(b[f'{tdl.FOLDER}heliports/Syria_heliports_directory_p{no:02d}.jpg'])).convert('RGB')
        assert republish.foot_gap(im, republish.redraw_directory_foot(tdl._white(), text)) < 1


def test_the_two_sets_of_texts_are_the_published_one_and_the_engine_one():
    assert republish.foot_texts(True) == (republish.FOOT_INDEX_PUBLIE, directory.FOOT_INDEX)
    assert republish.foot_texts(False) == (republish.FOOT_LEFT_PUBLIE, directory.FOOT_LEFT)
    assert republish.FOOT_LEFT_PUBLIE != directory.FOOT_LEFT and republish.FOOT_INDEX_PUBLIE != directory.FOOT_INDEX


def test_an_unknown_footer_still_stops_and_writes_nothing(tmp_path, capsys, retouched_pages):
    zin = tdl.make_zip(tmp_path / 'in.zip', retouched_pages, foot=unknown_foot)
    out = tmp_path / 'out.zip'
    assert republish.main(['Syria', '--zip', str(zin), '--out', str(out)]) == 1
    err = capsys.readouterr().err
    assert 'repertoire page 1' in err and 'ecart moyen du pied' in err and not out.exists()


# ---------- les abris du jeu : l'outil (pur, sans echantillon) ----------
import importlib.util
import json
import math
from pathlib import Path

from render import analysis, page, update_coords, dcsdata

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('abris_du_jeu', ROOT / 'tools' / 'abris_du_jeu.py')
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


@pytest.mark.parametrize('cap, point, want', [
    (0, (110, 200), (10, 0)), (90, (100, 210), (10, 0)), (180, (90, 200), (10, 0)), (270, (100, 190), (10, 0)),      # l'axe de l'objet, aux quatre quadrants
    (0, (100, 205), (0, 5)), (90, (90, 200), (0, 10)), (180, (100, 195), (0, 5)), (270, (110, 200), (0, 10)),        # le cote
    (45, (100 + 10 * math.cos(math.radians(45)), 200 + 10 * math.sin(math.radians(45))), (10, 0)),
])
def test_the_frame_of_an_object_at_the_four_quadrants(cap, point, want):
    lx, lz = tool.local(point[0], point[1], ('T', 100.0, 200.0, float(cap)))
    assert lx == pytest.approx(want[0], abs=1e-9) and lz == pytest.approx(want[1], abs=1e-9)


def test_the_bounds_of_a_footprint_are_inside():
    box = {'x': [-3.0, 3.0], 'z': [-2.0, 2.0]}
    o = ('T', 100.0, 200.0, 0.0)
    assert tool.in_box(103.0, 202.0, o, box) and tool.in_box(97.0, 198.0, o, box)
    assert not tool.in_box(103.0001, 200.0, o, box) and not tool.in_box(100.0, 198.0 - 0.0001, o, box)


def _survey_text(lines):
    return ''.join(f'"{ln}\\\n' if not ln.startswith('-- ') else ln + '\n' for ln in lines)


def test_an_object_without_a_heading_is_ignored_and_the_survey_is_read_as_the_hook_writes_it(tmp_path):
    (tmp_path / 'res_emprises2_syria_01.txt').write_text(_survey_text([
        '-- env mission, 2026-12-11 13:25:44', 'N;3;theatre=Syria;rayon=100;hmin=2.5', 'B;1;Tiyas;id=7', 'P;1;37;68;100.5;200.5',
        'G;1;11;HANGARCOVERED;100.0;200.0;12.5;?;?;?;?;?', 'G;1;12;HANGARCOVERED;300.0;400.0;?;?;?;?;?;?']), encoding='utf-8')
    survey = tool.read_survey(tmp_path, 'res_emprises2_syria')
    assert survey == {'Tiyas': ('7', [(100.5, 200.5)], [('HANGARCOVERED', 100.0, 200.0, 12.5)])}
    with pytest.raises(tool.Stop):
        tool.read_survey(tmp_path, 'res_emprises2_gcw')


def _airdrome(*stands):
    return {'airdromeId': 7, 'name': 'Tiyas', 'parkings': [{'parking': n, 'x': x, 'y': z} for n, x, z in stands]}


def test_a_listed_type_without_a_learned_footprint_takes_the_default_one():
    base = ('7', [], [('UKRYTIE', 100.0, 200.0, 0.0)])
    got, _ = tool.shelters_of(_airdrome((1, 105.9, 203.9), (2, 106.1, 200.0), (3, 100.0, 195.9), (4, 94.0, 196.0)), base, {})
    assert got == {1, 4}                                     # x [-6, 6], z [-4, 4], bornes comprises


def test_a_type_off_the_list_is_not_a_shelter_and_a_learned_footprint_replaces_the_default():
    base = ('7', [], [('HANGAR_TYPE_1', 100.0, 200.0, 0.0), ('HANGAR_TYPE_4', 300.0, 200.0, 0.0)])
    boxes = {'HANGAR_TYPE_1': {'n': 9, 'x': [-30.0, 30.0], 'z': [-30.0, 30.0]}, 'HANGAR_TYPE_4': {'n': 9, 'x': [-1.0, 1.0], 'z': [-1.0, 1.0]}}
    got, _ = tool.shelters_of(_airdrome((1, 100.0, 200.0), (2, 300.5, 200.5), (3, 302.0, 200.0)), base, boxes)
    assert got == {2}


@pytest.mark.parametrize('kind', ['AIRFIELDS_BUILDING_23', 'AIRFIELDS_BUILDING_33'])
def test_a_stand_on_a_generic_shelter_object_of_syria_is_a_shelter(kind):
    base = ('7', [], [(kind, 100.0, 200.0, 0.0)])
    got, _ = tool.shelters_of(_airdrome((1, 100.0, 200.0), (2, 500.0, 500.0)), base, {})
    assert got == {1}


def test_the_provisional_rule_keeps_a_listed_stand_unless_it_is_in_a_hangar():
    base = ('7', [], [('AIRFIELD_HANGAR_BALTIKA_04', 500.0, 500.0, 0.0), ('NO_FOOTPRINT_TYPE', 900.0, 900.0, 0.0)])
    boxes = {'AIRFIELD_HANGAR_BALTIKA_04': {'n': 9, 'x': [-40.0, 40.0], 'z': [-40.0, 40.0]}}
    ad = _airdrome((1, 10.0, 10.0), (2, 510.0, 510.0), (3, 20.0, 20.0), (4, 905.0, 900.0))
    assert tool.shelters_of(ad, base, boxes, labels={1, 2, 4}, provisional=True) == ({1, 4}, {1, 4})
    assert tool.shelters_of(ad, base, boxes, labels={1, 2, 4}, provisional=False) == (set(), set())
    assert tool.shelters_of(ad, None, boxes, labels={1}, provisional=True) == ({1}, {1})


def test_a_footprint_is_learned_from_five_offsets_with_a_margin_and_a_minimum_half_width():
    assert tool.learn_boxes({'T': [(0.0, 0.0)] * 4}) == {}
    got = tool.learn_boxes({'T': [(0.0, 0.0)] * 5})['T']
    assert got == {'n': 5, 'x': [-3.0, 3.0], 'z': [-3.0, 3.0]}
    v = [(float(i), 0.0) for i in range(100)]
    got = tool.learn_boxes({'T': v})['T']
    assert got['x'] == [2.0, 98.0] and got['z'] == [-3.0, 3.0]       # q(.05) = 5 - 3, q(.95) = 95 + 3 ; demi-largeur 3 en z


def test_a_far_stand_teaches_nothing_to_the_footprint_of_hangar_cover_only():
    v = [(0.0, 0.0)] * 40 + [(7.3, 0.0), (24.0, -23.0)]
    got = tool.learn_boxes({'HANGAR_COVER': v, 'T': v + [(24.0, -23.0)] * 3})
    assert got['HANGAR_COVER'] == {'n': 41, 'x': [-3.0, 10.3], 'z': [-3.0, 3.0]}       # 7,3 m reste, le lointain est ecarte
    assert got['T']['n'] == 45 and got['T']['x'][1] == 27.0 and got['T']['z'][0] == -26.0


def _write_theatre(root, prefix, key, name, labelled=()):
    (root / 'survey').mkdir(exist_ok=True)
    (root / 'survey' / f'{prefix}_01.txt').write_text(_survey_text(['B;1;Tiyas;id=7', 'P;1;1;68;100.0;200.0', 'P;1;2;68;500.0;500.0',
                                                                    'G;1;1;SOMETYPE;100.0;200.0;0.0;?;?;?;?;?']), encoding='utf-8')
    (root / 'parkings').mkdir(exist_ok=True)
    (root / 'parkings' / f'{key}.json').write_text(json.dumps({'airdromes': [_airdrome((1, 100.0, 200.0), (2, 500.0, 500.0))]}), encoding='utf-8')
    (root / 'labels').mkdir(exist_ok=True)
    if labelled:
        (root / 'labels' / f'{key}.json').write_text(json.dumps({'airdromes': {'7': list(labelled)}}), encoding='utf-8')


def test_the_provisional_rule_is_for_syria_only_and_two_runs_are_identical_to_the_byte(tmp_path):
    for name, prefix, key in tool.THEATRES:
        _write_theatre(tmp_path, prefix, key, name, labelled=(2,))
    args = ['--sonde', str(tmp_path / 'survey'), '--parkings', str(tmp_path / 'parkings'), '--etiquettes', str(tmp_path / 'labels')]
    for out in ('a', 'b'):
        assert tool.main(args + ['--sortie', str(tmp_path / out)]) == 0
    for fn in ('Syria.json', 'GermanyColdWar.json', 'Caucasus.json', 'emprises.json'):
        assert (tmp_path / 'a' / fn).read_bytes() == (tmp_path / 'b' / fn).read_bytes()
    syria = json.loads((tmp_path / 'a' / 'Syria.json').read_text(encoding='utf-8'))
    assert syria['format'] == 'dcs-abris-v1' and syria['theatre'] == 'Syria' and syria['airdromes'] == {'7': [2]}
    assert not (tmp_path / 'a' / 'GermanyColdWar.json').read_text(encoding='utf-8').count('"7"')       # SOMETYPE hors liste blanche, pas de regle provisoire
    assert json.loads((tmp_path / 'a' / 'Caucasus.json').read_text(encoding='utf-8'))['airdromes'] == {}


def test_the_tool_stops_and_writes_nothing_without_a_survey(tmp_path, capsys):
    assert tool.main(['--sonde', str(tmp_path), '--parkings', str(tmp_path), '--sortie', str(tmp_path / 'out')]) == 1
    assert 'ARRET' in capsys.readouterr().err and not (tmp_path / 'out').exists()


def test_the_committed_lists_have_the_expected_totals():
    d = ROOT / 'render' / 'data' / 'abris'
    got = {}
    for name in ('Syria', 'GermanyColdWar', 'Caucasus'):
        j = json.loads((d / f'{name}.json').read_text(encoding='utf-8'))
        assert j['format'] == 'dcs-abris-v1' and j['theatre'] == name
        assert all(v == sorted(set(v)) and v for v in j['airdromes'].values())
        got[name] = (sum(len(v) for v in j['airdromes'].values()), len(j['airdromes']))
    assert got == {'Syria': (1281, 51), 'GermanyColdWar': (1497, 61), 'Caucasus': (283, 9)}


# ---------- le moteur et la republication ----------
def test_shelter_lists_reads_the_file_of_the_theatre_and_none_without_one(tmp_path, monkeypatch):
    got = analysis.shelter_lists('Syria')
    assert got and all(isinstance(k, int) and isinstance(v, frozenset) for k, v in got.items())
    assert analysis.shelter_lists('germany') and analysis.shelter_lists('Caucasus')
    monkeypatch.setattr(analysis, 'ABRIS_DIR', tmp_path)
    assert analysis.shelter_lists('Syria') is None
    (tmp_path / 'Syria.json').write_text('{"format": "other", "theatre": "Syria", "airdromes": {}}', encoding='utf-8')
    with pytest.raises(analysis.ChartError):
        analysis.shelter_lists('Syria')


def _quiet(*a):
    pass


def _ids(pages):
    return {p.id: p.svg for p in pages}


@pytest.fixture(scope='module')
def sample(work, analyse, tmp_path_factory):
    """Konya (10-9, 10-9A, 10-9B) et Abu al-Duhur (encarts sur la 10-9) rendues avec la liste d'abris du jeu, puis sans fichier (l'image)."""
    from render import compose
    out = {}
    for base in ('Konya', 'Abu_al-Duhur'):
        logs = []
        data = analyse('Syria', base, 1985, log=logs.append)
        out[base] = (data, _ids(compose.build_pages(data, log=_quiet)), logs)
    mp = pytest.MonkeyPatch()
    mp.setattr(analysis, 'ABRIS_DIR', tmp_path_factory.mktemp('sans_abris'))
    try:
        for base in ('Konya', 'Abu_al-Duhur'):
            logs = []
            data = analysis.analyze(work, 'Syria', base, 1985, log=logs.append)
            out[base + '/image'] = (data, _ids(compose.build_pages(data, log=_quiet)), logs)
    finally:
        mp.undo()
    return out


def test_the_engine_draws_exactly_the_listed_stands_as_shelters(sample):
    lists = analysis.shelter_lists('Syria')
    terrain = dcsdata.load_terrain('Syria')
    for base, n in (('Konya', 42), ('Abu_al-Duhur', 20)):
        data, pages, logs = sample[base]
        ap = next(a for a in terrain.airports.values() if a.name == data.airport_name)
        want = [s.crossroad_idx in lists.get(ap.id, ()) for s in ap.parking_slots]
        assert [p.kind == 'shelter' for p in data.parkings] == want and data.n_shelter == n == sum(want)
        assert f'abris : jeu ({n})' in logs and 'SHELTER (HAS)' in pages['10-9'] and 'HANGAR)' not in pages['10-9']
        assert f'PARKING: {len(data.parkings)} ({n} SHELTERED)' in pages['10-9']


def test_a_theatre_without_a_list_keeps_the_reading_of_the_image(sample):
    data, pages, logs = sample['Konya/image']
    assert 'abris : image' in logs and not any(x.startswith('abris : jeu') for x in logs)
    assert data.n_shelter == 48 and f'PARKING: {len(data.parkings)} (48 SHELTERED)' in pages['10-9']
    assert 'SHELTER (HAS)' in pages['10-9']                  # la legende est la meme pour tous les theatres


def _retouch(svg, name, shelters):
    index = update_coords.arp_index('Syria')
    fields = [t for _, _, t in republish.header_elements(svg, name)]
    return republish.retouch_shelters(svg, name, fields, index, shelters)


@pytest.fixture(scope='module')
def shelters():
    return republish.Shelters(dcsdata.load_terrain('Syria'), analysis.shelter_lists('Syria'))


@pytest.mark.parametrize('base', ['Konya', 'Abu_al-Duhur'])
def test_the_republication_of_a_page_drawn_from_the_image_gives_the_page_of_the_engine(sample, shelters, base):
    """Pages 10-9, 10-9A... redessinees d'apres l'image : la retouche donne a l'octet la page rendue d'apres le jeu (ronds, compte)."""
    _, pages_game, _ = sample[base]
    _, pages_image, _ = sample[base + '/image']
    changed = 0
    for pid, svg in pages_image.items():
        if not pid.startswith('10-9'):
            continue
        new, det = _retouch(svg, f'{base}_{pid}', shelters)
        assert new == pages_game[pid], pid
        again, det2 = _retouch(new, f'{base}_{pid}', shelters)
        assert again == new and det2['circles'] == 0 and not det2['legend']          # deux fois : rien de plus
        changed += det['circles']
    assert changed > 0


def _old_legend(svg, y, **kw):
    blocks = []
    for text in (page.SHELTER_LEGEND, 'SHELTER (HAS, HANGAR)'):
        d = page.Doc()
        page.legend(d, y, shelter_text=text, **kw)
        blocks.append('\n'.join(d.layer('Runway table')))
    assert svg.count(blocks[0]) == 1
    return svg.replace(blocks[0], blocks[1])


@pytest.mark.parametrize('pid, y, kw', [('10-9', 198.9, {'x_right': page.X1}),
                                        ('10-9A', 199.3, {'x_left': page.X0, 'note': 'PARKING NUMBERS AS IN DCS', 'sym_r': page.SYM_INSET_R})])
def test_a_theatre_without_a_list_republishes_the_legend_only(sample, pid, y, kw):
    _, pages, _ = sample['Konya']
    old = _old_legend(pages[pid], y, **kw)
    assert old != pages[pid] and 'SHELTER (HAS, HANGAR)' in old
    new, det = _retouch(old, f'Konya_{pid}', None)
    assert new == pages[pid] and det == {'circles': 0, 'header': None, 'legend': True}


def test_a_circle_with_no_stand_stops_the_republication(sample, shelters):
    _, pages, _ = sample['Konya/image']
    svg = pages['10-9']
    first = svg.index('<circle', svg.index('id="layer-parking"'))
    cut = svg[:first] + svg[svg.index('\n', first) + 1:]
    with pytest.raises(republish.RepublishError):
        _retouch(cut, 'Konya_10-9', shelters)


# ---------- une base d'helicopteres ne dessine aucun abri (Oranienburg) ----------
def test_a_helicopter_base_draws_no_shelter_even_for_a_listed_number():
    assert analysis.is_shelter(28, frozenset({28, 69}), False) is True
    assert analysis.is_shelter(28, frozenset({28, 69}), True) is False
    assert analysis.is_shelter(5, frozenset({28, 69}), False) is False


def _synthetic_page(ap, kind_of, header):
    """Une 10-9 minimale d'apres le jeu : le calque Parking (un rond par place, calage X = 20 + z*0,02, Y = 150 - x*0,02) et le decompte."""
    circles = [page.parking_symbol(kind_of(s), 20 + s.position.y * 0.02, 150 - s.position.x * 0.02, 0.45) for s in ap.parking_slots]
    return ('<svg>\n<g inkscape:groupmode="layer" id="layer-parking" inkscape:label="Parking" clip-path="url(#clip-plan)">\n'
            + '\n'.join(circles) + f'\n</g>\n<text x="142" y="1" font-size="2">{header}</text>\n</svg>\n')


def _arp_key(index, ap):
    return next(k for k, hits in index.items() if len(hits) == 1 and hits[0][0] == ap.name)


def test_the_republication_keeps_the_helicopter_symbol_on_oranienburg_and_draws_shelters_on_an_airfield():
    th = 'GermanyColdWar'
    terrain, listed, index = dcsdata.load_terrain(th), analysis.shelter_lists(th), update_coords.arp_index(th)
    sh = republish.Shelters(terrain, listed)
    ap = next(a for a in terrain.airports.values() if a.name == 'Oranienburg')
    assert listed[ap.id] == frozenset({28, 69}) and republish._heli_mode(list(ap.parking_slots))
    svg = _synthetic_page(ap, lambda s: 'heli', 'HELIPADS: 81')
    new, det = republish.retouch_shelters(svg, 'Oranienburg_10-9', ['x', _arp_key(index, ap)], index, sh)
    assert new == svg and det == {'circles': 0, 'header': None, 'legend': False}
    laage = next(a for a in terrain.airports.values() if a.name == 'Laage')
    n = len(listed[laage.id])
    svg = _synthetic_page(laage, lambda s: 'heli' if s.helicopter and not s.airplanes else 'open', f'PARKING: {len(laage.parking_slots)} (0 SHELTERED)')
    new, det = republish.retouch_shelters(svg, 'Laage_10-9', ['x', _arp_key(index, laage)], index, sh)
    assert n > 0 and det['circles'] == n and det['header'] == (len(laage.parking_slots), 0, n)
    assert f'({n} SHELTERED)' in new and new.count('stroke-width="0.2"') == n
