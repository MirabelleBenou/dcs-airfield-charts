"""Rendu d'un chart d'aerodrome A5 (10-8 des abords, 10-9, pages de parkings et pages d'approche 11-x) a partir d'une base capturee.

Usage : python -I render/build_chart.py <Theatre> <Base> [--annee 1985] [--icao LTAN] [--osm <fichier>]
                                         [--out <dossier>] [--config <chemin>] [--approches-seulement]
`--approches-seulement` n'ecrit que les pages d'approche 11-x (ni 10-8, ni 10-9, ni recueil).
La page 10-8 « VICINITY » (premiere page du recueil) est ecrite si la base a sa capture elargie
(`<work_dir>/out/<theatre>/contexte/<Base>/` : base.json et mosaic.png).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))      # python -I n'ajoute pas le dossier du script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'capture'))

import config as capture_config                                       # noqa: E402
from render import analysis, approach, compose, dcsdata, export, gamedata, vicinity  # noqa: E402


def parse_args(argv):
    ap = argparse.ArgumentParser(prog='build_chart.py', description=__doc__.split('\n')[0])
    ap.add_argument('theatre')
    ap.add_argument('base')
    ap.add_argument('--annee', type=float, default=None, help='annee de la declinaison (defaut : config, puis 1985)')
    ap.add_argument('--icao')
    ap.add_argument('--osm', help='fichier OSM (defaut : <osm_dir>/<theatre>/<Base>.json)')
    ap.add_argument('--out', help='dossier de sortie (defaut : <work_dir>/charts)')
    ap.add_argument('--approches-seulement', action='store_true', help="n'ecrit que les pages d'approche 11-x (ni 10-8, ni 10-9, ni recueil)")
    return ap.parse_args(argv)


def main(argv):
    cfg, rest = capture_config.load_config(argv)
    args = parse_args(rest[1:])
    try:                                                  # an unknown theatre is refused before any capture is read
        gamedata.game_theatre(args.theatre)
    except dcsdata.DataError as e:
        print(e, file=sys.stderr)
        return 2
    try:                                                  # Cairo absent : dit avant toute lecture de capture
        export.load_cairosvg()
    except export.CairoMissing as e:
        print(e, file=sys.stderr)
        return 2
    year = args.annee if args.annee is not None else cfg.annee
    osm_dir = cfg.osm_dir
    out_root = Path(args.out) if args.out else Path(cfg.work_dir) / 'charts'
    label_errors = []

    def log(msg):
        print(msg)
        if compose.LOG_ERROR_LABEL in str(msg):          # lot ac-taxiways-etiquettes : un nom sans place fait sortir avec 3
            label_errors.append(msg)
    try:                                                  # every page is built before any file is written
        data = analysis.analyze(cfg, args.theatre, args.base, year, args.icao, args.osm, osm_dir, log=print)
        pages = approach.build_approach_pages(data, log=print) if args.approches_seulement else compose.build_pages(data, log=log)
        if not args.approches_seulement:                  # lot ac-variante-contexte : la 10-8 des abords, en tete, si la capture elargie existe
            ctx = vicinity.context_folder(cfg, args.theatre, args.base)
            if ctx is not None:
                pages.insert(0, vicinity.build_vicinity_page(data, pages[0].info['frame'], ctx, log=log))
    except analysis.ChartError as e:
        print(e, file=sys.stderr)
        return 2
    folder = out_root / args.theatre.lower()
    stem = f'{data.icao}_{args.base}'
    pdfs = []
    for pg in pages:
        svg, pdf, png = export.export_page(pg.svg, folder / f'{stem}_{pg.id}')
        pdfs.append(pdf)
        print(f'{pg.id} : {pdf.name}, {png.name}, {svg.name}')
    if args.approches_seulement:
        return 0
    export.merge_pdfs(pdfs, folder / f'{stem}_charts.pdf')
    print(f'recueil : {stem}_charts.pdf ({len(pdfs)} pages)')
    if label_errors:
        print(f'{len(label_errors)} nom(s) de taxiway sans place : code de sortie 3')
        return 3
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
