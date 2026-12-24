"""Generate the airfield facts of the theatres not surveyed in the game, from pydcs 1.0.0 (LGPL-3.0; values only).

    python -I tools/import_pydcs.py --out <folder> [<Theatre> ...]

Writes one `<Theatre>.json` per theatre (default: the nine), in the `dcs-airfields-v1` format of `tools/import_gamedata.py`.
The repository keeps them in `render/data/pydcs/`. The output is deterministic. Another pydcs version than 1.0.0 is refused
(exit code 1, nothing written). pydcs is only imported when the script runs: rendering and capture never need it.
"""
import argparse
import importlib
import sys
import warnings
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))      # python -I does not add the script's folder
import import_gamedata as ig                                  # noqa: E402

PYDCS_VERSION = '1.0.0'
SOURCE = (f'pydcs {PYDCS_VERSION} (LGPL-3.0): airfields, runways, tower radios, beacons and parking stands; '
          f'not surveyed in the game')
# theatre name (the one of a .miz) -> (pydcs module under dcs.terrain, terrain class)
THEATRES = {
    'Afghanistan': ('afghanistan', 'Afghanistan'),
    'Falklands': ('falklands', 'Falklands'),
    'Kola': ('kola', 'Kola'),
    'MarianaIslands': ('marianaislands', 'MarianaIslands'),
    'Nevada': ('nevada', 'Nevada'),
    'Normandy': ('normandy', 'Normandy'),
    'PersianGulf': ('persiangulf', 'PersianGulf'),
    'SinaiMap': ('sinai', 'Sinai'),
    'TheChannel': ('thechannel', 'TheChannel'),
}


class PydcsError(Exception):
    """pydcs cannot be used, or holds a fact the format cannot carry (nothing is written)."""


def check_pydcs():
    try:
        version = metadata.version('pydcs')
    except metadata.PackageNotFoundError:
        raise PydcsError(f'pydcs is not installed (version {PYDCS_VERSION} is required)')
    if version != PYDCS_VERSION:
        raise PydcsError(f'pydcs {version} is installed, version {PYDCS_VERSION} is required')


def load_pydcs(module, cls):
    """A pydcs terrain object."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', SyntaxWarning)       # invalid escapes in pydcs sources
        return getattr(importlib.import_module(f'dcs.terrain.{module}.{module}'), cls)()


def _file_order(items):
    """Order of the file such that the loader (`gamedata.pydcs_order`: the first entry goes last) gives `items` back."""
    return items[-1:] + items[:-1]


def _beacons(ap):
    """Beacons of an airfield in pydcs order; those a runway end cites also carry the runway and the side."""
    cited = {}
    for rw in ap.runways:
        for end in (rw.main, rw.opposite):
            for b in end.beacons:
                entry = {'id': b.id, 'runway_id': b.runway_id, 'side': b.runway_side, 'runway_name': b.runway_name}
                if cited.setdefault(b.id, entry) != entry:
                    raise PydcsError(f'{ap.name}: beacon {b.id} is cited by two different runway ends')
    ids = [b.id for b in ap.beacons]
    ids += [i for i in cited if i not in ids]
    return [cited.get(i, {'id': i, 'runway_id': None, 'side': None, 'runway_name': None}) for i in ids]


def _stand(ap, s):
    if not s.slot_name:
        raise PydcsError(f'{ap.name}: a parking stand has no name (crossroad index {s.crossroad_idx})')
    if s.length is None or s.width is None:
        raise PydcsError(f'{ap.name}: parking stand {s.slot_name} has no size')
    return {'name': s.slot_name, 'crossroad_index': s.crossroad_idx, 'x': s.position.x, 'z': s.position.y,
            'heli': bool(s.helicopter), 'plane': bool(s.airplanes), 'length': s.length, 'width': s.width,
            'height': s.height}


def _airdrome(ap):
    runways = []
    for r in ap.runways:
        for end in (r.main, r.opposite):
            if not end.name[:1].isdigit():
                raise PydcsError(f'{ap.name}: runway end without a number ({end.name!r})')
        runways.append({'id': -1 if r.id is None else r.id, 'name': r.name, 'start': r.main.name, 'end': r.opposite.name})
    atc = ap.atc_radio
    stands = sorted((_stand(ap, s) for s in ap.parking_slots), key=lambda s: s['crossroad_index'])
    if len({s['crossroad_index'] for s in stands}) != len(stands):
        raise PydcsError(f'{ap.name}: two parking stands with the same crossroad index')
    return {'id': ap.id, 'name': ap.name, 'x': ap.position.x, 'z': ap.position.y,
            'atc': None if atc is None else {k: getattr(atc, k) for k in ig.ATC_KEYS},
            'runways': _file_order(runways), 'beacons': _file_order(_beacons(ap)), 'stands': stands}


def airfields_data(theatre, terrain):
    """`dcs-airfields-v1` dictionary of a pydcs terrain."""
    airports = sorted(terrain.airports.values(), key=lambda a: a.id)
    # pydcs keys its airports by name: count the classes too, so that a duplicate name cannot go unnoticed
    module = importlib.import_module(type(terrain).__module__.rsplit('.', 1)[0] + '.airports')
    if len(airports) != len(module.ALL_AIRPORTS):
        raise PydcsError(f'{theatre}: two airfields with the same name')
    if len({a.id for a in airports}) != len(airports):
        raise PydcsError(f'{theatre}: two airfields with the same id')
    return {'format': ig.FORMAT_AIRFIELDS, 'theatre': theatre, 'dcs_version': f'pydcs {PYDCS_VERSION}', 'source': SOURCE,
            'airdromes': [_airdrome(a) for a in airports]}


def theatre_name(name):
    """Theatre of THEATRES for `name`, ignoring case and spaces; `Sinai` is SinaiMap."""
    key = name.replace(' ', '').lower()
    for theatre, (module, _) in THEATRES.items():
        if key in (theatre.lower(), module):
            return theatre
    raise PydcsError(f"unknown theatre '{name}'. Known theatres: {', '.join(sorted(THEATRES))}")


def build(names=None):
    """[(theatre, text, log line)] of the theatres `names` (default: all), without writing anything."""
    check_pydcs()
    out = []
    for theatre in [theatre_name(n) for n in names] if names else sorted(THEATRES):
        data = airfields_data(theatre, load_pydcs(*THEATRES[theatre]))
        text = ig.airfields_text(data)
        out.append((theatre, text, f'{theatre}: {len(data["airdromes"])} airdromes, '
                                   f'{sum(len(a["stands"]) for a in data["airdromes"])} stands, '
                                   f'{len(text.encode("utf-8"))} bytes'))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Generate airfield facts from pydcs, for theatres not surveyed in the game.')
    ap.add_argument('--out', required=True, help='output folder (created if missing)')
    ap.add_argument('theatres', nargs='*', help=', '.join(sorted(THEATRES)) + ' (default: all)')
    args = ap.parse_args(argv)
    try:
        files = build(args.theatres)
        for theatre, text, line in files:
            ig.write_atomic(Path(args.out) / f'{theatre}.json', text.encode('utf-8'))
            print(line)
    except (PydcsError, OSError) as e:
        print(f'STOP: {e}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
