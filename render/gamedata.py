"""Chargeur des faits du jeu : `render/data/game/<Theatre>.json` (format `dcs-airfields-v1`, releve dans l'editeur de mission
de DCS et importe par `tools/import_gamedata.py`). Nine more theatres have the same format in `render/data/pydcs/`,
generated from pydcs by `tools/import_pydcs.py` (not surveyed in the game); pydcs itself is never imported here. For one
of these nine, a survey in `render/data/game/` takes the place of the pydcs file.

`load_terrain(theatre)` rend un objet qui offre ce que le code lisait de pydcs, avec les memes noms d'attributs :
`airports` (nom -> aerodrome, par id croissant), `bounds` (`top`, `left`, `bottom`, `right`), et pour chaque aerodrome
`id`, `name`, `position.x`, `position.y` (y = le z du jeu), `runways` (dans l'ordre de pydcs : indices 1, 2, ..., n-1 de
l'editeur, puis 0), `atc_radio`, `parking_slots` (par `crossroad_index`).
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from . import geo

GAME_DIR = Path(__file__).resolve().parent / 'data' / 'game'
PYDCS_DIR = Path(__file__).resolve().parent / 'data' / 'pydcs'
FORMAT = 'dcs-airfields-v1'

# nom de theatre reconnu par geo.theatre_module -> nom du dossier du theatre dans le jeu (et du fichier)
GAME_THEATRES = {'germany': 'GermanyColdWar', 'syria': 'Syria', 'caucasus': 'Caucasus'}
# same, for the theatres whose facts come from pydcs (render/data/pydcs/) as long as render/data/game/ has no survey of
# them; the name is the one of a .miz
PYDCS_THEATRES = {'afghanistan': 'Afghanistan', 'falklands': 'Falklands', 'kola': 'Kola', 'marianaislands': 'MarianaIslands',
                  'nevada': 'Nevada', 'normandy': 'Normandy', 'persiangulf': 'PersianGulf', 'sinai': 'SinaiMap',
                  'thechannel': 'TheChannel'}

# Bornes des theatres (x, z du jeu), de pydcs 84f6335 (LGPL-3.0) : les valeurs seules, aucun code recopie.
BOUNDS = {
    'GermanyColdWar': (200000, -600000, -1100000, -300000),
    'Syria': (-320000, -579986, 300000, 579998),
    'Caucasus': (380000, -560000, -600000, 1130000),
    # pydcs 1.0.0 (LGPL-3.0): values only, no code copied.
    'Afghanistan': (532000, -534000, -1180000, 757000),
    'Falklands': (74967, -114995, -129982, 129991),
    'Kola': (900000, -900000, -315000, 855500),
    'MarianaIslands': (10000000, -1000000, -300000, 500000),
    'Nevada': (-166934.953125, -329334.875, -497177.65625, 209836.890625),
    'Normandy': (-132707.84375, -389942.90625, 185756.15625, 165065.078125),
    'PersianGulf': (-218768.75, -392081.9375, 197357.90625, 333129.125),
    'SinaiMap': (-450000, -280000, 500000, 560000),
    'TheChannel': (74967, -114995, -129982, 129991),
}

_HEAD_DIGITS = re.compile(r'^(\d+)')


class Point:
    __slots__ = ('x', 'y')

    def __init__(self, x, y):
        self.x = x
        self.y = y


class Bounds:
    def __init__(self, top, left, bottom, right):
        self.top, self.left, self.bottom, self.right = top, left, bottom, right


class Beacon:
    __slots__ = ('id',)

    def __init__(self, bid):
        self.id = bid


class RunwayEnd:
    def __init__(self, name, heading, beacons):
        self.name = name
        self.heading = heading
        self.beacons = beacons


class Runway:
    def __init__(self, rid, name, main, opposite):
        self.id = rid
        self.name = name
        self.main = main
        self.opposite = opposite


class AtcRadio:
    def __init__(self, vhf_low_hz, vhf_high_hz, uhf_hz, hf_hz):
        self.vhf_low_hz = vhf_low_hz
        self.vhf_high_hz = vhf_high_hz
        self.uhf_hz = uhf_hz
        self.hf_hz = hf_hz


class ParkingSlot:
    def __init__(self, slot_name, crossroad_idx, position, helicopter, airplanes, length, width, height):
        self.slot_name = slot_name
        self.crossroad_idx = crossroad_idx
        self.position = position
        self.helicopter = helicopter
        self.airplanes = airplanes
        self.length = length
        self.width = width
        self.height = height


class Airport:
    def __init__(self, aid, name, position, runways, atc_radio, parking_slots):
        self.id = aid
        self.name = name
        self.position = position
        self.runways = runways
        self.atc_radio = atc_radio
        self.parking_slots = parking_slots

    def __repr__(self):
        return f'Airport({self.name})'


class Terrain:
    def __init__(self, name, dcs_version, airports, bounds):
        self.name = name                    # nom du theatre dans le jeu (GermanyColdWar, Syria, PersianGulf...)
        self.dcs_version = dcs_version
        self.airports = airports
        self.bounds = bounds


def _error(msg):
    from .dcsdata import DataError
    return DataError(msg)


def unknown_theatre_message(theatre):
    """Refusal of an unknown theatre name: what was typed, then every known theatre, taken from the tables."""
    known = sorted([*GAME_THEATRES.values(), *PYDCS_THEATRES.values()])
    return f"unknown theatre '{theatre}'. Known theatres: {', '.join(known)}"


def game_theatre(theatre):
    """Nom du theatre dans le jeu (GermanyColdWar, Syria, PersianGulf...) d'un nom qu'accepte `geo.theatre_module` ;
    DataError sinon."""
    key = geo.theatre_module(str(theatre))
    name = GAME_THEATRES.get(key) or PYDCS_THEATRES.get(key)
    if name is None:
        raise _error(unknown_theatre_message(theatre))
    return name


def _reads_pydcs(name):
    """True for a theatre of PYDCS_THEATRES that has no survey file in render/data/game/."""
    return name in PYDCS_THEATRES.values() and not (GAME_DIR / f'{name}.json').is_file()


def from_pydcs(theatre):
    """True if the facts of this theatre come from pydcs (render/data/pydcs/), not from a survey made in the game."""
    return _reads_pydcs(game_theatre(theatre))


def marked_runways_first(theatre):
    """True for a theatre outside GAME_THEATRES, surveyed in the game or not: the detection takes a marked runway before a longer
    unmarked strip, and warns about a paved runway with no marking seen."""
    return game_theatre(theatre) not in GAME_THEATRES.values()


@lru_cache(maxsize=None)
def _document(name):
    path = (PYDCS_DIR if _reads_pydcs(name) else GAME_DIR) / f'{name}.json'
    if not path.is_file():
        raise _error(f'le jeu : {path} absent (theatre {name})')
    doc = json.loads(path.read_text(encoding='utf-8'))
    if doc.get('format') != FORMAT or doc.get('theatre') != name:
        raise _error(f'le jeu : {path} n\'est pas un fichier {FORMAT} de {name}')
    return doc


def heading(end_name):
    """Cap d'un bout de piste : les chiffres de tete de son nom x 10 ('05' -> 50, '27L' -> 270)."""
    m = _HEAD_DIGITS.match(end_name)
    if not m:
        raise _error(f'le jeu : bout de piste sans numero ({end_name!r})')
    return int(m.group(1)) * 10


def pydcs_order(items):
    """Ordre de parcours Lua d'une table indicee depuis 0 (celui de pydcs) : 1, 2, ..., n-1, puis 0."""
    return list(items[1:]) + list(items[:1])


def _num(name):
    """Entier des chiffres de tete d'un nom de bout ('03R' -> 3, '7' -> 7) ; None sans chiffre de tete."""
    m = _HEAD_DIGITS.match(name)
    return int(m.group(1)) if m else None


_BEACON_RUNWAY_NAME = re.compile(r'^\d+#')


def beacon_end(runways, side, runway_name):
    """Nom du bout de piste qu'une balise sert, d'apres le nom de piste (`runwayName`) et le bout (`runwaySide`) que
    l'editeur de DCS donne ; None si l'on ne peut pas trancher. `runways` : les pistes du fichier (`id`, `name`, `start`,
    `end`). `runway_id` ne sert pas : il ne designe pas toujours la bonne piste."""
    if not side:
        return None
    candidates = runways
    if runway_name is not None:
        parts = _BEACON_RUNWAY_NAME.sub('', runway_name, count=1).split('-')
        if len(parts) != 2 or not all(_HEAD_DIGITS.match(p) for p in parts):
            return None
        names = {parts[0], parts[1]}
        candidates = [r for r in runways if {r['start'], r['end']} == names]
        if not candidates:
            nums = {_num(parts[0]), _num(parts[1])}
            candidates = [r for r in runways if {_num(r['start']), _num(r['end'])} == nums]
            if not candidates:
                return None
    ends = [e for r in candidates for e in (r['start'], r['end'])]
    found = [e for e in ends if e == side]
    if not found:
        n = _num(side)
        found = [e for e in ends if n is not None and _num(e) == n]
    return found[0] if len(found) == 1 else None


def _airport(a):
    beacons = pydcs_order(a['beacons'])
    attached = [(b['id'], beacon_end(a['runways'], b['side'], b.get('runway_name'))) for b in beacons]
    runways = []
    for r in pydcs_order(a['runways']):
        rid = r['id']

        def end(side):
            bs = [Beacon(bid) for bid, e in attached if e == side]
            return RunwayEnd(side, heading(side), bs)
        runways.append(Runway(None if rid == -1 else rid, r['name'], end(r['start']), end(r['end'])))
    atc = a['atc']
    radio = None if atc is None else AtcRadio(atc['vhf_low_hz'], atc['vhf_high_hz'], atc['uhf_hz'], atc['hf_hz'])
    slots = [ParkingSlot(s['name'], s['crossroad_index'], Point(float(s['x']), float(s['z'])), bool(s['heli']),
                         bool(s['plane']), float(s['length']), float(s['width']),
                         None if s['height'] is None else float(s['height']))
             for s in sorted(a['stands'], key=lambda s: s['crossroad_index'])]
    return Airport(a['id'], a['name'], Point(float(a['x']), float(a['z'])), runways, radio, slots)


def load_terrain(theatre):
    """Terrain du theatre (objets neufs a chaque appel) ; DataError pour un theatre inconnu ou un fichier absent."""
    name = game_theatre(theatre)
    doc = _document(name)
    airports = {}
    for a in sorted(doc['airdromes'], key=lambda a: a['id']):
        if a['name'] in airports:
            raise _error(f'le jeu : deux aerodromes nommes {a["name"]} ({name})')
        airports[a['name']] = _airport(a)
    return Terrain(name, doc['dcs_version'], airports, Bounds(*BOUNDS[name]))
