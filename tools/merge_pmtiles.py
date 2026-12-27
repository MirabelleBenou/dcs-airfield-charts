"""Merge multiple tile passes (including overlapping target zooms) into one PMTiles file.

Unlike `f10tiles.py pmtiles`, this script allows passes that share a zoom level
(for example `aerodromes` z17-18 and `khasab` z17-18). Tiles are deduplicated by
(z, x, y) using the order given in `--pass` (first pass wins on conflict).

Example:
  python -I tools/merge_pmtiles.py PersianGulf --layer alt \\
    --pass khasab:17-18 \\
    --pass aerodromes:17-18 \\
    --pass pg-towns:16 \\
    --pass PersianGulf:8-15
"""
import argparse
import json
import os
import re
import shutil
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from capture import config as cfg_mod
from render import archive_pmtiles
from render import tiles as T


def parse_pass_spec(spec):
    """Parse 'zone:z' or 'zone:zmin-zmax' into (zone, zmin, zmax)."""
    if ':' not in spec:
        raise argparse.ArgumentTypeError(f'expected ZONE:Z or ZONE:ZMIN-ZMAX, got {spec!r}')
    zone, zrange = spec.split(':', 1)
    if not zone:
        raise argparse.ArgumentTypeError(f'empty zone name in {spec!r}')
    if '-' in zrange:
        parts = zrange.split('-', 1)
        try:
            zmin, zmax = int(parts[0]), int(parts[1])
        except ValueError as e:
            raise argparse.ArgumentTypeError(f'invalid zoom range in {spec!r}') from e
    else:
        try:
            zmin = zmax = int(zrange)
        except ValueError as e:
            raise argparse.ArgumentTypeError(f'invalid zoom in {spec!r}') from e
    if zmin > zmax:
        raise argparse.ArgumentTypeError(f'zoom min {zmin} > max {zmax} in {spec!r}')
    return zone, zmin, zmax


def load_pass(out_dir, prefix, zone):
    man_path = out_dir / f'{prefix}-{zone}.json'
    cfg_path = out_dir / f'{prefix}-{zone}.config.json'
    if not man_path.is_file():
        raise SystemExit(f'ERROR: manifest not found: {man_path}')
    if not cfg_path.is_file():
        raise SystemExit(f'ERROR: config not found: {cfg_path}')
    man = json.loads(man_path.read_text(encoding='utf-8'))
    cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
    parts = []
    for p in man['parts']:
        path = out_dir / p['name']
        if not path.is_file() or path.stat().st_size != int(p['bytes']):
            raise SystemExit(f'ERROR: {zone}: missing or wrong-size part {p["name"]}')
        parts.append(path)
    return man, cfg['bounds'], parts


def main(argv=None):
    cfg, argv = cfg_mod.load_config(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('theatre', help='DCS theatre name, e.g. PersianGulf')
    ap.add_argument('--layer', choices=('alt', 'sat'), default='alt', help='map layer (default: alt)')
    ap.add_argument('--pass', dest='passes', action='append', required=True, type=parse_pass_spec,
                    metavar='ZONE:ZMIN-ZMAX',
                    help='pass and zoom range to include (repeat in priority order; first pass wins on duplicate z/x/y)')
    ap.add_argument('--format', choices=('webp', 'png'), default='webp',
                    help='output tile format (default: webp; sat tiles are already WebP)')
    ap.add_argument('--output', type=Path, default=None, help='output .pmtiles path')
    ap.add_argument('--processes', type=int, default=None, help='worker processes (default: CPU cores - 2)')
    args = ap.parse_args(argv)

    if args.layer == 'sat' and args.format == 'png':
        raise SystemExit('ERROR: --format png is not supported for sat (already WebP)')
    if args.processes is not None and args.processes < 1:
        raise SystemExit('ERROR: --processes must be >= 1')

    theatre_key = args.theatre.lower()
    prefix = f'{args.layer}-{theatre_key}'
    ext = T.EXTENSIONS[args.layer]
    out_dir = cfg.work_dir / 'out' / 'tuiles'
    dest = args.output if args.output else out_dir / f'{prefix}.pmtiles'

    loaded = []
    total_tar_bytes = 0
    for zone, zmin, zmax in args.passes:
        man, bounds, parts = load_pass(out_dir, prefix, zone)
        loaded.append((zone, zmin, zmax, man, bounds, parts))
        total_tar_bytes += sum(p.stat().st_size for p in parts)

    convert = archive_pmtiles.en_webp if args.layer == 'alt' and args.format == 'webp' else None
    needed = total_tar_bytes * (1 if convert else 2)
    free_parent = next(d for d in dest.resolve().parents if d.is_dir())
    free = shutil.disk_usage(free_parent).free
    print(f'Free space: {free / 1e9:.1f} GB (estimated needed: {needed / 1e9:.1f} GB)')
    if free < needed:
        raise SystemExit(f'ERROR: not enough disk space: {free / 1e9:.1f} GB free, {needed / 1e9:.1f} GB needed')

    sud = min(b[0] for *_, b, _ in loaded)
    ouest = min(b[1] for *_, b, _ in loaded)
    nord = max(b[2] for *_, b, _ in loaded)
    est = max(b[3] for *_, b, _ in loaded)
    mn = min(zmin for _, zmin, *_ in loaded)
    mx = max(zmax for _, _, zmax, *_ in loaded)

    meta = {
        'name': prefix,
        'format': args.format,
        'type': 'baselayer',
        'minzoom': str(mn),
        'maxzoom': str(mx),
        'attribution': T.MENTION,
    }

    pattern = re.compile(re.escape(prefix) + r'/(\d+)/(\d+)/(\d+)\.' + re.escape(ext))
    seen = set()
    kept_per_zoom = {}
    skipped_per_zoom = {}
    t0 = time.monotonic()
    last_log = t0
    emitted = 0

    def iter_tiles():
        nonlocal emitted, last_log
        for zone, zmin, zmax, _man, _bounds, parts in loaded:
            z_count = 0
            z_skip = 0
            for part in parts:
                with tarfile.open(part, 'r|') as tf:
                    for m in tf:
                        if not m.isfile():
                            continue
                        r = pattern.fullmatch(m.name)
                        if r is None:
                            continue
                        z, x, y = int(r[1]), int(r[2]), int(r[3])
                        if z < zmin or z > zmax:
                            continue
                        key = (z, x, y)
                        if key in seen:
                            skipped_per_zoom[z] = skipped_per_zoom.get(z, 0) + 1
                            z_skip += 1
                            continue
                        seen.add(key)
                        kept_per_zoom[z] = kept_per_zoom.get(z, 0) + 1
                        z_count += 1
                        emitted += 1
                        yield key, tf.extractfile(m).read()
                        now = time.monotonic()
                        if now - last_log >= 30:
                            last_log = now
                            print(f'  {emitted} tiles streamed ({(now - t0) / 60:.1f} min)', flush=True)
            print(f'{zone} (z{zmin}-z{zmax}): kept {z_count}, skipped {z_skip} duplicates', flush=True)

    n_proc = args.processes or max(1, (os.cpu_count() or 2) - 2)
    print(f'Writing {dest} ({args.format}, {n_proc} processes)...', flush=True)
    n, u, size = archive_pmtiles.ecrire(
        dest, iter_tiles(), convert, n_proc, args.format,
        (ouest, sud, est, nord), mn, mx, meta
    )
    print('Kept per zoom:', dict(sorted(kept_per_zoom.items())))
    if skipped_per_zoom:
        print('Skipped duplicates per zoom:', dict(sorted(skipped_per_zoom.items())))
    print(f'DONE: {n} tiles ({u} unique), zooms {mn}-{mx}, {size / 1e6:.1f} MB -> {dest} in {(time.monotonic() - t0) / 60:.1f} min')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
