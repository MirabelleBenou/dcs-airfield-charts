"""Lot ac-pdf-jpeg : les images des PDF sont en JPEG (CairoSVG les ecrit sans perte), les PDF sans image ne sont pas relus.
Les tests At_Tanf / Der_Salman s'executent avec DCS_CHARTS_SAMPLES ; le test de la fonction seule et celui des polices sont purs."""
import base64
import io
import re
import sys

import pytest
from PIL import Image
from pypdf import PdfReader
from pypdf.generic import StreamObject

from render import export


def _images(pdf):
    out = []
    for page in PdfReader(str(pdf)).pages:
        for im in page.images:
            out.append((im.image.size, im.indirect_reference.get_object()))
    return out


def _polices(page):
    fonts = page['/Resources'].get_object().get('/Font')
    if fonts is None:
        return []
    return [str(f.get_object().get('/BaseFont', 'sans nom')) for f in fonts.get_object().values()]


def _contenu(pdf, svg):
    """Message d'un PDF trop gros : ce qu'il contient, une ligne par element."""
    lignes = [f'taille du PDF : {pdf.stat().st_size} octets', f'longueur du SVG : {len(svg)}']
    for data in sorted(set(re.findall(r'href="data:image/[^;"]+;base64,([^"]+)"', svg))):
        lignes.append(f'taille du JPEG du SVG : {len(base64.b64decode(data))} octets')
    reader = PdfReader(str(pdf))
    numeros = sorted({n for table in reader.xref.values() for n in table} | set(reader.xref_objStm))
    total = 0
    for n in numeros:
        obj = reader.get_object(n)
        if not isinstance(obj, StreamObject):
            continue
        taille = len(obj._data)                                  # octets du flux tels qu'ecrits (encodes)
        total += taille
        if taille > 5_000:
            lignes.append(f"flux objet {n} : /Type {obj.get('/Type')}, /Subtype {obj.get('/Subtype')}, "
                          f"/Filter {obj.get('/Filter')}, {taille} octets")
    lignes += [f'police : {nom}' for page in reader.pages for nom in _polices(page)]
    lignes += [f"nombre d'objets : {len(numeros)}", f'somme des tailles des flux : {total} octets']
    return '\n'.join(lignes)


def _page(analyse, base):
    pages = analyse.rendu('Syria', base, 1985)[1]
    assert len(pages) == 1
    return pages[0].svg


def test_jpeg_images_in_pdf_replaces_lossless_image(tmp_path):
    import cairosvg
    buf = io.BytesIO()
    Image.effect_noise((64, 80), 40).convert('RGB').save(buf, 'PNG')
    href = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="100" height="125">'
           f'<image x="10" y="10" width="80" height="100" xlink:href="{href}"/></svg>')
    pdf = tmp_path / 'a.pdf'
    cairosvg.svg2pdf(bytestring=svg.encode(), write_to=str(pdf))
    (before,) = _images(pdf)
    assert before[1]['/Filter'] == '/FlateDecode'
    export.jpeg_images_in_pdf(pdf)
    (after,) = _images(pdf)
    assert after[0] == before[0] == (64, 80)
    assert after[1]['/Filter'] == '/DCTDecode' and after[1]['/ColorSpace'] == '/DeviceRGB'


@pytest.mark.skipif(sys.platform == 'win32', reason='Windows : Cairo utilise les polices installees')
def test_pdf_text_uses_chart_font(tmp_path):
    import cairosvg
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="50">'
           '<text x="10" y="30" font-family="Barlow Condensed" font-size="20">RWY 09 ILS 110.30</text></svg>')
    pdf = tmp_path / 'a.pdf'
    cairosvg.svg2pdf(bytestring=svg.encode(), write_to=str(pdf))  # sans ensure_fonts() ici : le conftest l'a deja fait
    polices = _polices(PdfReader(str(pdf)).pages[0])
    assert polices and all('BarlowCondensed' in nom for nom in polices), polices


def test_at_tanf_pdf_image_is_jpeg(analyse, tmp_path):
    svg = _page(analyse, 'At_Tanf')
    assert '<image' in svg
    _, pdf, _ = export.export_page(svg, tmp_path / 'At_Tanf_10-9')
    images = _images(pdf)
    assert len(images) == 1
    size, obj = images[0]
    assert size == (1488, 1795)                                  # lot balises : la ligne BALISES (TAN) reduit le cadre de 158 a 152 mm (avant : 1866 px)
    assert obj['/Filter'] == '/DCTDecode'
    assert pdf.stat().st_size <= 1_000_000, _contenu(pdf, svg)
    out = tmp_path / 'At_Tanf_charts.pdf'
    export.merge_pdfs([pdf], out)                                # le recueil reprend la page deja en JPEG
    (rsize, robj), = _images(out)
    assert rsize == (1488, 1795) and robj['/Filter'] == '/DCTDecode'
    assert out.stat().st_size <= 1_000_000, _contenu(out, svg)


def test_der_salman_pdf_without_image_gets_no_jpeg_step(analyse, tmp_path, monkeypatch):
    svg = _page(analyse, 'Der_Salman')
    assert '<image' not in svg
    calls = []
    monkeypatch.setattr(export, 'jpeg_images_in_pdf', lambda *a, **k: calls.append(a))
    # la page est reecrite sans sa date, pas par le pas JPEG
    _, pdf, _ = export.export_page(svg, tmp_path / 'Der_Salman_10-9')
    assert calls == []                                           # le pas n'est pas execute
    assert _images(pdf) == []
