"""Writes the deck plans of the aircraft carriers and helicopter ships.

    python -I render/build_decks.py --out <directory>

For each deck of `downloads/ships/decks.json`: `<Name>_deck.svg`, `.pdf` and `.png`, and the archive
`DCS_Airfield_Charts_Ships_decks.zip` with the same files at its root. An existing output directory is never overwritten,
and nothing is written when the data is invalid.
"""
import argparse
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from render import decks, export, marque  # noqa: E402

DECKS_JSON = ROOT / 'downloads' / 'ships' / 'decks.json'
ZIP_NAME = 'DCS_Airfield_Charts_Ships_decks.zip'
ZIP_DATE = (1980, 1, 1, 0, 0, 0)          # fixed, so that two runs write the same bytes


def write_zip(path, files):
    with zipfile.ZipFile(path, 'w') as z:
        for f in sorted(files, key=lambda p: p.name):
            info = zipfile.ZipInfo(f.name, ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, f.read_bytes())


def build(decks_json, out, log=print):
    """Writes the pages of `decks_json` into the new directory `out`. Every page is drawn before anything is written."""
    out = Path(out)
    if os.path.lexists(out):
        raise decks.DeckError(f'{out} already exists: choose a new output directory')
    data = decks.load(decks_json)
    export.load_cairosvg()
    pages = [(f'{decks.NAMES[d["id"]]}_deck', decks.draw(d)) for d in data['decks']]
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='.decks-', dir=out.parent))
    try:
        files = []
        for stem, svg in pages:
            files += export.export_page(svg, work / stem)
            log(stem)
        write_zip(work / ZIP_NAME, files)
        work.chmod(0o755)
        work.rename(out)
    finally:
        if work.exists():
            shutil.rmtree(work)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description='Writes the deck plans of the aircraft carriers and helicopter ships '
                                                 '(SVG, PDF, PNG and a zip).')
    parser.add_argument('--out', required=True, help='new directory to write (an existing one is never overwritten)')
    parser.add_argument('--decks', default=DECKS_JSON, help='deck data (default: downloads/ships/decks.json)')
    args = parser.parse_args(argv)
    try:
        out = build(args.decks, args.out)
    except (decks.DeckError, export.CairoMissing, marque.MarqueError) as e:
        print(e, file=sys.stderr)
        return 1
    print(f'Written: {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
