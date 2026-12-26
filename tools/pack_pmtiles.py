"""Pack an XYZ tile directory ({z}/{x}/{y}.webp|png|jpg) into a single PMTiles v3 archive.

Zero third-party dependencies (Python stdlib only). Supports:
  - Hilbert tile IDs (PMTiles v3 spec)
  - Automatic SHA-256 deduplication of identical tiles
  - Run-length encoding for adjacent identical tiles
  - Gzip-compressed root + leaf directories (root fits in first 16 KB)
  - Streaming tile data write (low RAM usage even for millions of tiles)
  - Progress reporting

Usage:
  python tools/pack_pmtiles.py <tiles_dir> <output.pmtiles> [--format webp|png|jpg] [--name "..."] [--attribution "..."]
"""
import argparse
import gzip
import hashlib
import json
import math
import os
import shutil
import struct
import sys
import time
from pathlib import Path

TILE_TYPES = {'mvt': 1, 'png': 2, 'jpg': 3, 'jpeg': 3, 'webp': 4, 'avif': 5}
HEADER_BYTES = 127
ROOT_MAX_BYTES = 16384 - HEADER_BYTES   # PMTiles v3 requires header + root dir within first 16 KB
COMPRESSION_NONE = 1
COMPRESSION_GZIP = 2


# ------------------------------------------------------------------ Hilbert / Tile ID

def _rot(n, x, y, rx, ry):
    if ry == 0:
        if rx == 1:
            x = n - 1 - x
            y = n - 1 - y
        x, y = y, x
    return x, y


def zxy_to_tile_id(z, x, y):
    """Convert (z, x, y) to PMTiles v3 Hilbert tile ID."""
    if z == 0:
        return 0
    # Cumulative tile count for zooms 0..z-1 = (4^z - 1) // 3
    acc = ((1 << (2 * z)) - 1) // 3
    n = 1 << z
    d = 0
    s = n >> 1
    while s > 0:
        rx = 1 if (x & s) else 0
        ry = 1 if (y & s) else 0
        d += s * s * ((3 * rx) ^ ry)
        x, y = _rot(n, x, y, rx, ry)
        s >>= 1
    return acc + d


def tile_bounds_lonlat(z, x, y):
    n = 1 << z
    lon_w = x / n * 360.0 - 180.0
    lon_e = (x + 1) / n * 360.0 - 180.0
    lat_n = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / n))))
    lat_s = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * (y + 1) / n))))
    return lon_w, lat_s, lon_e, lat_n


# ------------------------------------------------------------------ Varint & Directory encoding

def _varint(val):
    out = bytearray()
    while val >= 0x80:
        out.append((val & 0x7F) | 0x80)
        val >>= 7
    out.append(val)
    return out


def _serialize_entries(entries):
    """Serialize list of (tile_id, offset, length, run_length) to PMTiles v3 binary directory."""
    buf = bytearray()
    buf += _varint(len(entries))

    last_id = 0
    for tile_id, _, _, _ in entries:
        buf += _varint(tile_id - last_id)
        last_id = tile_id

    for _, _, _, run_length in entries:
        buf += _varint(run_length)

    for _, _, length, _ in entries:
        buf += _varint(length)

    for i, (_, offset, length, run_length) in enumerate(entries):
        if i > 0 and run_length == 0:
            buf += _varint(offset + 1)
        elif i > 0 and offset == entries[i - 1][1] + entries[i - 1][2]:
            buf += _varint(0)
        else:
            buf += _varint(offset + 1)

    return gzip.compress(bytes(buf), compresslevel=9)


def _build_directories(entries, leaf_size=4096):
    """Build (root_dir_gz, leaf_dirs_gz). Splits into leaf directories if root exceeds 16 KB."""
    root_gz = _serialize_entries(entries)
    if len(root_gz) <= ROOT_MAX_BYTES:
        return root_gz, b''

    while True:
        leaf_buf = bytearray()
        root_entries = []
        for start in range(0, len(entries), leaf_size):
            chunk = entries[start:start + leaf_size]
            leaf_gz = _serialize_entries(chunk)
            root_entries.append((chunk[0][0], len(leaf_buf), len(leaf_gz), 0))
            leaf_buf += leaf_gz
        root_gz = _serialize_entries(root_entries)
        if len(root_gz) <= ROOT_MAX_BYTES:
            return root_gz, bytes(leaf_buf)
        leaf_size = int(leaf_size * 1.5)


def _fmt_dur(s):
    if s >= 3600:
        return f'{s / 3600:.1f} h'
    if s >= 60:
        return f'{s / 60:.1f} min'
    return f'{s:.0f} s'


def _header(root_off, root_len, meta_off, meta_len, leaf_off, leaf_len, data_off, data_len,
            n_addressed, n_entries, n_contents, tile_type, min_z, max_z, bounds):
    lon_w, lat_s, lon_e, lat_n = bounds
    center_lon = (lon_w + lon_e) / 2.0
    center_lat = (lat_s + lat_n) / 2.0
    center_z = (min_z + max_z) // 2

    def e7(v):
        return int(round(v * 1e7))

    return struct.pack(
        '<7sB11Q6B4iB2i',
        b'PMTiles', 3,
        root_off, root_len,
        meta_off, meta_len,
        leaf_off, leaf_len,
        data_off, data_len,
        n_addressed, n_entries, n_contents,
        1,                  # clustered
        COMPRESSION_GZIP,   # internal_compression
        COMPRESSION_NONE,   # tile_compression (images are already compressed)
        tile_type,
        min_z, max_z,
        e7(lon_w), e7(lat_s), e7(lon_e), e7(lat_n),
        center_z,
        e7(center_lon), e7(center_lat),
    )


# ------------------------------------------------------------------ Main packer

def _scan_tiles(tiles_dir, ext):
    """Scan {z}/{x}/{y}.<ext> -> sorted list of (tile_id, z, x, y, full_path) + bounds + min/max zoom."""
    suffix = '.' + ext.lower()
    records = []
    min_z, max_z = 999, -1
    min_lon = min_lat = 1e9
    max_lon = max_lat = -1e9
    t0 = time.perf_counter()

    for z_entry in os.scandir(tiles_dir):
        if not z_entry.is_dir() or not z_entry.name.isdigit():
            continue
        z = int(z_entry.name)
        z_count = 0
        for x_entry in os.scandir(z_entry.path):
            if not x_entry.is_dir() or not x_entry.name.isdigit():
                continue
            x = int(x_entry.name)
            for y_entry in os.scandir(x_entry.path):
                name = y_entry.name
                if not name.lower().endswith(suffix) or not y_entry.is_file():
                    continue
                stem = name[:-len(suffix)]
                if not stem.isdigit():
                    continue
                y = int(stem)
                records.append((zxy_to_tile_id(z, x, y), z, x, y, y_entry.path))
                z_count += 1
                if z < min_z:
                    min_z = z
                if z > max_z:
                    max_z = z
                lw, ls, le, ln = tile_bounds_lonlat(z, x, y)
                if lw < min_lon:
                    min_lon = lw
                if ls < min_lat:
                    min_lat = ls
                if le > max_lon:
                    max_lon = le
                if ln > max_lat:
                    max_lat = ln
        if z_count:
            print(f'  scanned z{z}: {z_count:,} tiles', flush=True)

    if not records:
        raise SystemExit(f'ERROR: no *.{ext} tiles found under {tiles_dir}')

    print(f'sorting {len(records):,} tiles in Hilbert order ({time.perf_counter() - t0:.1f} s scan)...', flush=True)
    records.sort(key=lambda r: r[0])
    return records, min_z, max_z, (min_lon, min_lat, max_lon, max_lat)


def pack(tiles_dir, output_path, fmt='webp', name=None, attribution=None):
    ext = fmt.lower()
    if ext not in TILE_TYPES:
        raise SystemExit(f'ERROR: unsupported format {fmt!r} (expected one of {", ".join(TILE_TYPES)})')
    tile_type = TILE_TYPES[ext]
    tiles_dir = Path(tiles_dir)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data_tmp = output_path.with_suffix(output_path.suffix + '.data.tmp')

    t_start = time.perf_counter()
    print(f'scanning {tiles_dir} for *.{ext} tiles...', flush=True)
    records, min_z, max_z, bounds = _scan_tiles(tiles_dir, ext)
    total = len(records)
    print(f'found {total:,} tiles, zooms z{min_z}-z{max_z}, bounds={tuple(round(v, 5) for v in bounds)}', flush=True)

    # Stream unique tile payloads into temp file, building run-length encoded directory entries
    seen = {}          # sha256_digest -> (offset, length)
    entries = []       # list of [tile_id, offset, length, run_length]
    data_offset = 0
    deduped = 0
    t_write = time.perf_counter()
    step = max(1, total // 40)

    try:
        with open(data_tmp, 'wb', buffering=4 * 1024 * 1024) as df:
            for idx, (tid, _, _, _, path) in enumerate(records, 1):
                with open(path, 'rb') as tf:
                    payload = tf.read()
                digest = hashlib.sha256(payload).digest()
                hit = seen.get(digest)
                if hit is not None:
                    off, length = hit
                    deduped += 1
                else:
                    off = data_offset
                    length = len(payload)
                    df.write(payload)
                    data_offset += length
                    seen[digest] = (off, length)

                if entries and tid == entries[-1][0] + entries[-1][3] and off == entries[-1][1] and length == entries[-1][2]:
                    entries[-1][3] += 1
                else:
                    entries.append([tid, off, length, 1])

                if idx == total or idx % step == 0 or idx == 1:
                    dt = time.perf_counter() - t_write
                    eta = dt * (total - idx) / idx if idx else 0.0
                    pct = idx / total * 100.0
                    bar_n = int(20 * idx / total)
                    bar = '#' * bar_n + '-' * (20 - bar_n)
                    print(f'[{bar}] {idx:,}/{total:,} ({pct:5.1f}%) | unique {len(seen):,} | '
                          f'data {data_offset / 1e6:.1f} MB | elapsed {_fmt_dur(dt)} | ETA ~{_fmt_dur(eta)}',
                          flush=True)

        print(f'building PMTiles v3 directories ({len(entries):,} entries, {len(seen):,} unique tiles)...', flush=True)
        root_gz, leaf_gz = _build_directories(entries)

        meta = {
            'name': name or output_path.stem,
            'format': ext,
            'type': 'baselayer',
            'minzoom': str(min_z),
            'maxzoom': str(max_z),
        }
        if attribution:
            meta['attribution'] = attribution
        meta_gz = gzip.compress(json.dumps(meta, ensure_ascii=False).encode('utf-8'), compresslevel=9)

        root_off = HEADER_BYTES
        root_len = len(root_gz)
        meta_off = root_off + root_len
        meta_len = len(meta_gz)
        leaf_off = meta_off + meta_len
        leaf_len = len(leaf_gz)
        tile_data_off = leaf_off + leaf_len
        tile_data_len = data_offset

        header = _header(
            root_off, root_len,
            meta_off, meta_len,
            leaf_off, leaf_len,
            tile_data_off, tile_data_len,
            total, len(entries), len(seen),
            tile_type, min_z, max_z, bounds,
        )
        assert len(header) == HEADER_BYTES, f'bad header length: {len(header)}'

        out_tmp = output_path.with_suffix(output_path.suffix + '.tmp')
        print(f'writing final archive {output_path}...', flush=True)
        with open(out_tmp, 'wb', buffering=4 * 1024 * 1024) as out_f:
            out_f.write(header)
            out_f.write(root_gz)
            out_f.write(meta_gz)
            if leaf_gz:
                out_f.write(leaf_gz)
            with open(data_tmp, 'rb', buffering=4 * 1024 * 1024) as df:
                shutil.copyfileobj(df, out_f, length=4 * 1024 * 1024)
        os.replace(out_tmp, output_path)
    finally:
        if data_tmp.exists():
            data_tmp.unlink()

    final_size = output_path.stat().st_size
    elapsed = time.perf_counter() - t_start
    print(f'DONE: {output_path} ({final_size / 1e9:.2f} GB, {total:,} tiles, '
          f'{deduped:,} deduplicated, root={root_len:,} B, leaves={leaf_len / 1e6:.2f} MB, {_fmt_dur(elapsed)})',
          flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('tiles_dir', help='Directory containing {z}/{x}/{y}.<format> tiles')
    p.add_argument('output', help='Output .pmtiles file path')
    p.add_argument('--format', default='webp', choices=sorted(TILE_TYPES), help='Tile image format (default: webp)')
    p.add_argument('--name', default=None, help='Archive metadata name')
    p.add_argument('--attribution', default=(
        'Map imagery © Eagle Dynamics SA — captured from the DCS World F10 map. '
        'Non-commercial use only. Not affiliated with or endorsed by Eagle Dynamics.'
    ), help='Attribution string stored in metadata')
    a = p.parse_args()
    pack(a.tiles_dir, a.output, fmt=a.format, name=a.name, attribution=a.attribution)


if __name__ == '__main__':
    main()
