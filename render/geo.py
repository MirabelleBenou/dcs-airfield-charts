"""Projection DCS <-> lat/lon (parametres de pydcs), convergence de la grille, declinaison magnetique (IGRF-14), formats de cartes."""
import functools
import math
from datetime import datetime, timedelta

import numpy as np
from pyproj import CRS, Geod, Transformer

GEOD = Geod(ellps='WGS84')
GRID_PROBE_M = 500.0


# Lot « ac-germany » : theatres dont la cle courte n'a pas le nom du theatre DCS (GermanyColdWar, dossier du jeu
# Mods/terrains/GermanyColdWar, a la cle `germany`, le nom de son module dans pydcs). Le nom du theatre reste
# GermanyColdWar partout ailleurs (arguments, dossiers de capture et de sortie).
# `SinaiMap` (the name in a .miz) and `Sinai` share the key `sinai`, the name of the pydcs module.
THEATRE_MODULES = {'GermanyColdWar': 'germany', 'SinaiMap': 'sinai'}

# Lot « ac-germany » : nom affiche d'un theatre (en-tete de la chart, titre du repertoire des heliports) ;
# hors table : le nom du theatre en majuscules.
THEATRE_DISPLAY = {'GermanyColdWar': 'GERMANY COLD WAR', 'MarianaIslands': 'MARIANA ISLANDS', 'PersianGulf': 'PERSIAN GULF'}

# Lot « ac-heliports-germany » : cle d'un theatre dans `render/data/towns.json` quand elle differe du nom du theatre
# (la liste allemande y est rangee sous `GermanyCW`) ; hors table : le nom du theatre (Syria -> Syria).
THEATRE_TOWNS = {'GermanyColdWar': 'GermanyCW'}


def _table_get(table, theatre):
    """Entree de `table` pour `theatre`, sans tenir compte de la casse ni des espaces (germanycoldwar = GermanyColdWar)."""
    key = theatre.replace(' ', '').lower()
    for name, value in table.items():
        if name.replace(' ', '').lower() == key:
            return value
    return None


def theatre_module(theatre):
    """Cle courte d'un theatre (le nom de son module dans pydcs) : table THEATRE_MODULES (GermanyColdWar -> germany),
    sinon le nom en minuscules sans espaces (Syria -> syria, PersianGulf -> persiangulf ...)."""
    return _table_get(THEATRE_MODULES, theatre) or theatre.replace(' ', '').lower()


def theatre_display(theatre):
    """Nom affiche d'un theatre : table THEATRE_DISPLAY (GermanyColdWar -> GERMANY COLD WAR), sinon `theatre.upper()`
    (Syria -> SYRIA)."""
    return _table_get(THEATRE_DISPLAY, theatre) or theatre.upper()


def theatre_towns_key(theatre):
    """Cle d'un theatre dans towns.json : table THEATRE_TOWNS (GermanyColdWar -> GermanyCW), sinon le nom du theatre
    (Syria -> Syria)."""
    return _table_get(THEATRE_TOWNS, theatre) or theatre


# Source : « pydcs 84f6335, LGPL-3.0 : paramètres de projection » (les valeurs seules, aucun code recopié).
# Cle courte (theatre_module) -> (meridien central, false easting, false northing).
PROJECTIONS = {
    'germany': (21, 35427.619999985734, -6061633.128000011),
    'syria': (39, 282801.00000003993, -3879865.9999999935),
    'caucasus': (33, -99516.9999999732, -4998114.999999984),
    # pydcs 1.0.0 (LGPL-3.0): dcs/terrain/<module>/projection.py, values only, no code copied.
    'afghanistan': (63, -300150.0, -3759657.0),
    'falklands': (-57, 147639.99999997593, 5815417.000000032),
    'kola': (21, -62702.00000000087, -7543624.999999979),
    'marianaislands': (147, 238417.99999989968, -1491840.000000048),
    'nevada': (-117, -193996.80999964548, -4410028.063999966),
    'normandy': (-3, -195526.00000000204, -5484812.999999951),
    'persiangulf': (57, 75755.99999999645, -2894933.0000000377),
    'sinai': (33, 169221.9999999585, -3325312.9999999693),
    'thechannel': (3, 99376.00000000288, -5636889.00000001),
}
SCALE_FACTOR = 0.9996


class TransverseMercator:
    """Parametres d'une projection transverse de Mercator ; `to_crs()` : la chaine PROJ que construit pydcs."""

    def __init__(self, central_meridian, false_easting, false_northing, scale_factor=SCALE_FACTOR):
        self.central_meridian = central_meridian
        self.false_easting = false_easting
        self.false_northing = false_northing
        self.scale_factor = scale_factor

    def proj4(self):
        return ' '.join(['+proj=tmerc', '+lat_0=0', f'+lon_0={self.central_meridian}', f'+k_0={self.scale_factor}',
                         f'+x_0={self.false_easting}', f'+y_0={self.false_northing}', '+towgs84=0,0,0,0,0,0,0',
                         '+units=m', '+vunits=m', '+ellps=WGS84', '+no_defs', '+axis=neu'])

    def to_crs(self):
        return CRS.from_proj4(self.proj4())


class Projection:
    """Projection transverse de Mercator du theatre (parametres de pydcs, +axis=neu)."""

    def __init__(self, params):
        self.params = params
        crs = params.to_crs()
        wgs = CRS('WGS84')
        self._fwd = Transformer.from_crs(crs, wgs)          # (x, z) -> (lat, lon)
        self._inv = Transformer.from_crs(wgs, crs)          # (lat, lon) -> (x, z)

    @classmethod
    def for_theatre(cls, theatre):
        key = theatre_module(theatre)
        if key not in PROJECTIONS:
            from . import gamedata
            raise ModuleNotFoundError(gamedata.unknown_theatre_message(theatre))
        return cls(TransverseMercator(*PROJECTIONS[key]))

    def to_latlon(self, x, z):
        lat, lon = self._fwd.transform(x, z)
        return lat, lon

    def to_xz(self, lat, lon):
        x, z = self._inv.transform(lat, lon)
        return x, z

    def convergence(self, x, z):
        """Azimut vrai (degres, geodesique WGS84) de la direction nord grille en (x, z) : deux points a +-500 m en x."""
        lat0, lon0 = self.to_latlon(x - GRID_PROBE_M, z)
        lat1, lon1 = self.to_latlon(x + GRID_PROBE_M, z)
        az, _, _ = GEOD.inv(lon0, lat0, lon1, lat1)
        return az if abs(az) <= 180 else az - 360 * math.copysign(1, az)


def year_to_datetime(year):
    """Date de la declinaison : 1er juillet de l'annee ; annee decimale -> 1er janvier + fraction de l'annee."""
    y = float(year)
    yi = int(math.floor(y))
    if y == yi:
        return datetime(yi, 7, 1)
    start, end = datetime(yi, 1, 1), datetime(yi + 1, 1, 1)
    return start + timedelta(seconds=(y - yi) * (end - start).total_seconds())


def declination(lat, lon, year, h_km=0.0):
    """Declinaison magnetique IGRF-14 en degres, positive vers l'Est."""
    import ppigrf
    be, bn, _ = ppigrf.igrf(lon, lat, h_km, year_to_datetime(year))
    return float(np.degrees(np.arctan2(np.ravel(be)[0], np.ravel(bn)[0])))


def norm360(a):
    return a % 360.0


def dm(value, pos, neg, deg_width=2):
    """Degres et minutes decimales : N37°58.7' ; E032°33.7'."""
    hemi = pos if value >= 0 else neg
    v = abs(value)
    d = int(v)
    m = round((v - d) * 60, 1)
    if m >= 60.0:
        d, m = d + 1, 0.0
    return f"{hemi}{d:0{deg_width}d}°{m:04.1f}'"


def dms(value, pos, neg, deg_width=2):
    """Degres, minutes et secondes (arrondies a l'entier) : N52°23'18" ; E011°49'35". La retenue se propage (60" -> minute
    suivante, 60' -> degre suivant)."""
    hemi = pos if value >= 0 else neg
    d, rest = divmod(int(math.floor(abs(value) * 3600 + 0.5)), 3600)
    m, s = divmod(rest, 60)
    return f"{hemi}{d:0{deg_width}d}°{m:02d}'{s:02d}\""


MGRS_BANDS = 'CDEFGHJKLMNPQRSTUVWX'
MGRS_COLUMNS = ('ABCDEFGH', 'JKLMNPQR', 'STUVWXYZ')
MGRS_ROWS = 'ABCDEFGHJKLMNPQRSTUV'


def _mgrs_zone(lat, lon):
    zone = int(math.floor((lon + 180) / 6)) + 1
    if 56 <= lat < 64 and 3 <= lon < 12:                  # Norvege
        return 32
    if 72 <= lat < 84:                                     # Svalbard
        for lo, hi, z in ((0, 9, 31), (9, 21, 33), (21, 33, 35), (33, 42, 37)):
            if lo <= lon < hi:
                return z
    return zone


@functools.lru_cache(maxsize=None)
def _utm_transformer(epsg):
    return Transformer.from_crs(CRS('WGS84'), CRS.from_epsg(epsg), always_xy=True)


def mgrs(lat, lon):
    """MGRS WGS84 a 10 m (4 + 4 chiffres, tronques) : 32U PD 9233 0798. Hors de -80 <= lat < 84 : ValueError."""
    if not -80 <= lat < 84:
        raise ValueError(f'MGRS : latitude hors de -80 a 84 : {lat}')
    lon = (lon + 180) % 360 - 180
    zone = _mgrs_zone(lat, lon)
    band = MGRS_BANDS[min(int(math.floor((lat + 80) / 8)), len(MGRS_BANDS) - 1)]       # la bande X couvre 72 a 84
    e, n = _utm_transformer((32600 if lat >= 0 else 32700) + zone).transform(lon, lat)
    col_i = int(e // 100000) - 1
    columns = MGRS_COLUMNS[(zone - 1) % 3]
    if not 0 <= col_i < len(columns):
        raise ValueError(f'MGRS : easting hors de la zone {zone} : {e:.0f}')
    row = MGRS_ROWS[(int(n // 100000) + (5 if zone % 2 == 0 else 0)) % 20]
    return f'{zone}{band} {columns[col_i]}{row} {int(e % 100000) // 10:04d} {int(n % 100000) // 10:04d}'


def arp_text(lat, lon):
    return f"ARP {dm(lat, 'N', 'S', 2)} {dm(lon, 'E', 'W', 3)}"


def var_text(decl, year):
    """VAR 3°E (1985) : declinaison arrondie au degre ; annee entiere ou decimale."""
    r = int(round(abs(decl)))
    return f"VAR {r}°{'E' if decl >= 0 else 'W'}", year_label(year)


def year_label(year):
    y = float(year)
    return f"({int(y)})" if y == int(y) else f"({y:g})"


def thin(n):
    """Entier sans separateur des milliers (texte de page) : 11089."""
    return str(int(round(n)))
