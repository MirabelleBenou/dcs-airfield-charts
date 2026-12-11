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
