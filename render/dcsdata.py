"""Faits du jeu : les fichiers releves dans l'editeur de mission de DCS (`render/gamedata.py` : aerodromes, pistes,
parkings, radios ; pour neuf autres theatres, des faits de pydcs au meme format) et beacons.lua (balises).
"""
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

MATCH_MAX_M = 3000.0
WORLD_MAX_M = 5000.0          # balise `world_` rattachee a l'aerodrome le plus proche, a 5 km au plus (lot balises, 4.3)


class DataError(Exception):
    """Fait absent ou introuvable (arret du cadrage 8)."""


def load_terrain(theatre):
    """Terrain du jeu (`render/gamedata.py`) ; DataError, qui nomme le theatre, s'il n'a pas de fichier."""
    from . import gamedata
    return gamedata.load_terrain(theatre)


def match_airport(terrain, x, z, max_m=MATCH_MAX_M):
    """Aerodrome du jeu dont l'ARP est le plus proche de (x, z), a moins de `max_m` (sinon None)."""
    best, best_d = None, None
    for ap in terrain.airports.values():
        d = math.hypot(ap.position.x - x, ap.position.y - z)
        if best_d is None or d < best_d:
            best, best_d = ap, d
    if best is None or best_d > max_m:
        return None
    return best


@dataclass
class Beacon:
    id: str
    type: str                  # 'ILS_LOCALIZER', 'VOR_DME', 'AIRPORT_HOMER' ...
    callsign: str
    frequency: float           # Hz (NDB : Hz aussi, 395000.0) ; une NDB lue a 2 MHz ou plus (mille fois trop haut dans le jeu) est divisee par 1000
    channel: int = None
    x: float = 0.0
    z: float = 0.0
    direction: float = 0.0     # degres, tel quel dans beacons.lua (0 si absent) ; pour un localizer : direction de l'antenne
    y: float = 0.0             # altitude de l'antenne en metres : deuxieme composante de `position` dans beacons.lua


_BLOCK = re.compile(r'beaconId\s*=\s*\'([^\']+)\'')
NDB_TYPES = ('AIRPORT_HOMER', 'AIRPORT_HOMER_WITH_MARKER', 'HOMER')
NDB_HZ_TROP_HAUT = 2_000_000       # une NDB lue a 2 MHz ou plus est mille fois trop haute dans beacons.lua (CKR : 320 000 000 Hz)


def find_beacons_lua(folder):
    """`beacons.lua` du dossier d'un theatre, nom sans egard a la casse (`Beacons.lua` au Nevada) ; None s'il manque."""
    if not folder.is_dir():
        return None
    return next((p for p in sorted(folder.iterdir()) if p.is_file() and p.name.lower() == 'beacons.lua'), None)


def parse_beacons_lua(path):
    """Blocs `beaconId = '...'` de beacons.lua (`airfield<id>_<n>` et `world_<n>`) ; retourne {beaconId: Beacon}."""
    text = Path(path).read_text(encoding='utf-8', errors='replace')
    out = {}
    for blk in re.split(r'\n\t\{\n', text):
        m = _BLOCK.search(blk)
        if not m:
            continue

        def grab(pattern, cast=str):
            mm = re.search(pattern, blk)
            return cast(mm.group(1)) if mm else None
        typ = grab(r'type\s*=\s*BEACON_TYPE_([A-Z_0-9]+)')
        pos = re.search(r'position\s*=\s*\{\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*\}', blk)
        if typ is None or pos is None:
            continue
        if typ.startswith('ICLS_') and m.group(1) in out:
            continue                                   # un bloc ICLS qui reprend un beaconId (celui d'un ILS) ne le remplace pas
        ch = grab(r'channel\s*=\s*(\d+)', int)
        freq = grab(r'frequency\s*=\s*([-\d.eE+]+)', float) or 0.0
        if typ in NDB_TYPES and freq >= NDB_HZ_TROP_HAUT:
            freq /= 1000
        out[m.group(1)] = Beacon(m.group(1), typ, grab(r"callsign\s*=\s*'([^']*)'") or '',
                                 freq, ch,
                                 float(pos.group(1)), float(pos.group(3)), grab(r'direction\s*=\s*([-\d.eE+]+)', float) or 0.0,
                                 float(pos.group(2)))
    return out


def airfield_beacons(beacons, airport_id):
    """Balises `airfield<id>_<n>` d'un aerodrome."""
    pre = f'airfield{airport_id}_'
    return [b for k, b in beacons.items() if k.startswith(pre)]


def world_beacons_near(beacons, airports, airport_id, max_m=WORLD_MAX_M):
    """Balises `world_...` rattachees a l'aerodrome `airport_id` : celles dont il est l'aerodrome du jeu le plus proche
    (distance horizontale a `airport.position`), a `max_m` au plus. Retourne [(Beacon, distance_m)] dans l'ordre du fichier.
    `airports` : aerodromes du jeu (id, position.x, position.y)."""
    out = []
    for k, b in beacons.items():
        if not k.startswith('world_'):
            continue
        best = min(((math.hypot(a.position.x - b.x, a.position.y - b.z), a.id) for a in airports), default=None)
        if best is not None and best[1] == airport_id and best[0] <= max_m:
            out.append((b, best[0]))
    return out


@dataclass
class Slot:
    name: str
    x: float
    z: float
    heli_only: bool
    airplanes: bool
    length: float = None
    width: float = None


@dataclass
class Approach:
    name: str                  # '01L'
    heading: float             # cap du jeu (degres)


@dataclass
class AirportFacts:
    id: int
    name: str
    x: float
    z: float
    atc: dict                  # vhf_high_hz, uhf_hz, vhf_low_hz, hf_hz ; None si le jeu n'a pas de radio de tour
    approaches: list
    slots: list
    rw_refs: list = field(default_factory=list)    # une entree par piste du jeu : (Approach main, Approach opposite)


def airport_facts(ap):
    """Faits du jeu d'un aerodrome ; DataError si un fait attendu manque."""
    atc = getattr(ap, 'atc_radio', None)
    if atc is None:
        atc_d = None                                  # pas de radio de tour dans le jeu : le bandeau affiche des tirets (lot pistes-v1, 4.6)
    else:
        try:
            atc_d = {'vhf_high_hz': atc.vhf_high_hz, 'uhf_hz': atc.uhf_hz, 'vhf_low_hz': atc.vhf_low_hz, 'hf_hz': atc.hf_hz}
        except AttributeError as e:
            raise DataError(f"le jeu : atc_radio incomplet pour {ap.name} ({e})")
    aps, rw_refs = [], []
    for rw in ap.runways:
        pair = []
        for app in (rw.main, rw.opposite):
            pair.append(Approach(app.name, float(app.heading)))
        aps.extend(pair)
        rw_refs.append(tuple(pair))
    slots = []
    for s in ap.parking_slots:
        if s.slot_name is None:
            raise DataError(f'le jeu : slot_name absent ({ap.name})')
        slots.append(Slot(str(s.slot_name), s.position.x, s.position.y, bool(s.helicopter and not s.airplanes),
                          bool(s.airplanes), s.length, s.width))
    return AirportFacts(ap.id, ap.name, ap.position.x, ap.position.y, atc_d, aps, slots, rw_refs)


def _norm_name(name):
    """Nom de base compare sans casse et avec `_` pour une espace (dossier `Grosse_Wiese` sur le PC)."""
    return str(name).lower().replace('_', ' ')


@lru_cache(maxsize=None)
def _declared_index(game_name):
    """Pistes declarees d'un theatre (`runway_geometry` de ses aerodromes, faits du jeu) : nom normalise de l'aerodrome ->
    liste de dicts {Name, course, length, width, x, z}. Les aerodromes sans `runway_geometry` n'y figurent pas."""
    from . import gamedata
    index = {}
    for ap in gamedata._document(game_name)['airdromes']:
        geometry = ap.get('runway_geometry')
        if geometry:
            index[_norm_name(ap['name'])] = [{'Name': str(g['name']), 'course': g['course'], 'length': g['length'],
                                              'width': g['width'], 'x': g['x'], 'z': g['z']} for g in geometry]
    return index


def declared_runways(theatre, base, airport_name=None):
    """Pistes declarees par le jeu (`runway_geometry` de `render/data/game/<Theatre>.json`) d'une base d'un theatre : liste de
    dicts {Name, course, length, width, x, z} (radians, metres ; `Name` en texte, tel que le jeu l'ecrit). Le nom se cherche
    sans tenir compte de la casse, `_` valant une espace, par le nom du dossier de la base (`base`) puis par le nom du jeu
    (`airport_name`) ; le theatre aussi se trouve sans tenir compte de la casse. Liste vide si le theatre n'a pas de fichier
    de faits, ou la base pas d'entree (inconnue, ou sans `runway_geometry`)."""
    from . import gamedata
    try:
        game_name = gamedata.game_theatre(theatre)
    except DataError:
        return []
    index = _declared_index(game_name)
    for key in (base, airport_name):
        if key and _norm_name(key) in index:
            return [dict(r) for r in index[_norm_name(key)]]
    return []


def natural_key(name):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', name)]
