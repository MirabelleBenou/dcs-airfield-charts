"""Writes the approach pages of the ships.

    python -I render/build_ship_approaches.py --out <directory>

Six pages (`CV-1_Case_I`, `CV-2_Case_II`, `CV-3_Case_III`, `H-1_Helicopters`, `T-1_Harrier_Case_I`,
`T-2_Harrier_Case_III`), each as `.svg`, `.pdf` and `.png`, and the archive `DCS_Airfield_Charts_Ships_approaches.zip` with the same files at its root. The decks are drawn
from `downloads/ships/decks.json`. An existing output directory is never overwritten, and nothing is written when the data
is invalid.
"""
import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from render import build_decks, decks, export, marque, ship_approaches  # noqa: E402

ZIP_NAME = 'DCS_Airfield_Charts_Ships_approaches.zip'


def build(decks_json, out, log=print):
    """Writes the pages into the new directory `out`. Every page is drawn before anything is written."""
    out = Path(out)
    if os.path.lexists(out):
        raise decks.DeckError(f'{out} already exists: choose a new output directory')
    pages = ship_approaches.draw_all(ship_approaches.load_ships(decks_json))
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='.approaches-', dir=out.parent))
    try:
        files = []
        for stem, svg in pages:
            files += export.export_page(svg, work / stem)
            log(stem)
        build_decks.write_zip(work / ZIP_NAME, files)
        work.chmod(0o755)
        work.rename(out)
    finally:
        if work.exists():
            shutil.rmtree(work)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description='Writes the approach pages of the ships (SVG, PDF, PNG and a zip).')
    parser.add_argument('--out', required=True, help='new directory to write (an existing one is never overwritten)')
    parser.add_argument('--decks', default=build_decks.DECKS_JSON, help='deck data (default: downloads/ships/decks.json)')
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
