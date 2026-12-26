"""Export SVG -> PDF et PNG (CairoSVG), recueil PDF (pypdf)."""
import os
import sys
import tempfile
from pathlib import Path

from .fonts import FONT_DIR

PNG_SIZE = (1748, 2480)
JPEG_QUALITY = 88
CAIRO_HELP_URL = 'https://github.com/MirabelleBenou/dcs-airfield-charts#cairo-and-the-fonts-on-windows'


class CairoMissing(Exception):
    """La bibliotheque Cairo est introuvable ; le texte dit quoi installer sur ce systeme."""


def ensure_fonts():
    """Rend les polices de render/fonts/ visibles de Cairo (fontconfig) avant son chargement.
    Windows : Cairo y utilise les polices installees ; installer les .ttf de render/fonts/."""
    if sys.platform == 'win32' or os.environ.get('FONTCONFIG_FILE'):
        return
    conf = Path(tempfile.gettempdir()) / 'dcs_airfield_charts_fonts.conf'
    sys_conf = '/etc/fonts/fonts.conf'
    conf.write_text(
        '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n<fontconfig>\n'
        f'<include ignore_missing="yes">{sys_conf}</include>\n<dir>{FONT_DIR}</dir>\n</fontconfig>\n', encoding='utf-8')
    os.environ['FONTCONFIG_FILE'] = str(conf)


def load_cairosvg():
    """La seule porte vers Cairo : pose les polices, importe `cairosvg` et le rend. `CairoMissing` si Cairo manque."""
    ensure_fonts()
    try:
        import cairosvg
    except OSError as e:
        if sys.platform == 'win32':
            how = ('Install the 64-bit GTK runtime, open a new terminal and run the command again.\n'
                   f'Steps: {CAIRO_HELP_URL}')
        else:
            how = ("Install it with your system's packages (libcairo2 on Debian and Ubuntu, cairo with Homebrew) "
                   'and run the command again.')
        raise CairoMissing(f'The Cairo library was not found: the charts cannot be drawn.\n{how}') from e
    return cairosvg


def export_page(svg_text, base_path):
    """Ecrit <base>.svg, <base>.pdf, <base>.png."""
    cairosvg = load_cairosvg()
    base_path = Path(base_path)
    base_path.parent.mkdir(parents=True, exist_ok=True)
    svg_path = base_path.with_suffix('.svg')
    svg_path.write_text(svg_text, encoding='utf-8')
    data = svg_text.encode('utf-8')
    pdf_path = base_path.with_suffix('.pdf')
    cairosvg.svg2pdf(bytestring=data, write_to=str(pdf_path))
    if '<image' in svg_text:
        jpeg_images_in_pdf(pdf_path)
    strip_pdf_dates(pdf_path)
    png_path = base_path.with_suffix('.png')
    cairosvg.svg2png(bytestring=data, write_to=str(png_path), output_width=PNG_SIZE[0], output_height=PNG_SIZE[1])
    if '<image' in svg_text:
        quantize_png(png_path)
    return svg_path, base_path.with_suffix('.pdf'), base_path.with_suffix('.png')


def quantize_png(png_path):
    """Page dessinee sur le fond F10 (SVG avec `<image>`) : le PNG de CairoSVG (RGBA, 1,9 a 3,7 Mo) est converti en RGB puis
    reduit a 256 couleurs (mediane coupee), meme taille en pixels, et reecrit au meme chemin (PNG a palette, optimise)."""
    from PIL import Image
    png_path = Path(png_path)
    with Image.open(png_path) as im:
        q = im.convert('RGB').quantize(256, method=Image.Quantize.MEDIANCUT)
    q.save(png_path, 'PNG', optimize=True)


def jpeg_images_in_pdf(pdf_path, quality=JPEG_QUALITY):
    """Remplace chaque image de chaque page du PDF par la meme image en RGB encodee en JPEG (CairoSVG les ecrit sans
    perte, FlateDecode : 3,8 Mo la page au lieu de 40 ko). Le drapeau /Interpolate que CairoSVG ecrit sur l'image est perdu
    au remplacement : il est remis (les lecteurs lissent l'image au zoom). Le PDF est reecrit au meme chemin."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import BooleanObject, NameObject
    pdf_path = Path(pdf_path)
    writer = PdfWriter(clone_from=str(pdf_path))
    for page in writer.pages:
        for image in page.images:
            image.replace(image.image.convert('RGB'), quality=quality)
            image.indirect_reference.get_object()[NameObject('/Interpolate')] = BooleanObject(True)
    with open(pdf_path, 'wb') as fh:
        writer.write(fh)


def strip_pdf_dates(path):
    """Retire /CreationDate et /ModDate du dictionnaire Info du PDF (deux passes identiques a l'octet) ; reecrit au meme chemin."""
    from pypdf import PdfWriter
    from pypdf.generic import NameObject
    w = PdfWriter(clone_from=str(path))
    info = w._info.get_object() if w._info is not None else None
    if info is not None:
        for k in ('/CreationDate', '/ModDate'):
            if NameObject(k) in info:
                del info[NameObject(k)]
    with open(path, 'wb') as fh:
        w.write(fh)


def merge_pdfs(paths, out):
    from pypdf import PdfWriter
    w = PdfWriter()
    for p in paths:
        w.append(str(p))
    with open(out, 'wb') as fh:
        w.write(fh)
