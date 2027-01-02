"""Analyse d'une base capturee : vectorisation + faits du jeu -> ChartData (tout ce qu'il faut pour dessiner)."""
import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from . import dcsdata, directory, gamedata, geo, georef, naming, reperes, runways, vector

FT = 3.28084
NO_FREQUENCY = '\u2014'          # tiret cadratin : frequence de tour inconnue
Image.MAX_IMAGE_PIXELS = None
SHELTER_HALF_M, SHELTER_SHARE = 6.0, 0.35           # theatre sans liste d'abris du jeu : part de batiment sur l'image F10
ABRIS_DIR = Path(__file__).resolve().parent / 'data' / 'abris'      # <Theatre du jeu>.json, fait par tools/abris_du_jeu.py
ABRIS_FORMAT = 'dcs-abris-v1'
THRESHOLD_ELEV_MAX_M, THRESHOLD_ELEV_N = 250.0, 5
THRESHOLD_ELEV_FALLBACK_MAX_M = 1000.0      # repli : aucun point a THRESHOLD_ELEV_MAX_M, le plus proche est pris jusqu'a cette distance
OSM_TAXIWAY_REF = re.compile(r'^[A-Z]{1,2}[0-9]{0,2}$')
OSM_ON_PAVEMENT, OSM_PAVEMENT_GROW_M = 0.80, 5.0
BEACON_BANNER = {'TACAN': 'TACAN', 'VORTAC': 'VORTAC', 'VOR_DME': 'VOR/DME', 'VOR': 'VOR',
                 'AIRPORT_HOMER': 'NDB', 'AIRPORT_HOMER_WITH_MARKER': 'NDB', 'HOMER': 'NDB'}
BANNER_ORDER = ['TACAN', 'VORTAC', 'VOR/DME', 'VOR', 'NDB']
LOCALIZER_TYPES = ('ILS_LOCALIZER', 'PRMG_LOCALIZER')
GLIDESLOPE_TYPES = ('ILS_GLIDESLOPE', 'PRMG_GLIDESLOPE')
ILS_MIN_HZ = 1e6                # lot balises (4.2) : une frequence de 1 MHz ou moins n'est pas un ILS
ILS_COURSE_TOL_DEG = 10.0       # ecart maximal entre le cap d'approche du localizer et l'azimut d'atterrissage de l'extremite
ILS_LATERAL_MAX_M = 300.0       # ecart maximal du localizer a l'axe prolonge de l'extremite (addendum 1 : 150 m trop serre, Ercan 208 m)


class ChartError(Exception):
    pass


@dataclass
class End:
    name: str
    az_grid: float             # sens d'atterrissage, azimut grille (deg)
    mag: float                 # cap magnetique (deg)
    pos: tuple                 # (x, z) du seuil (extremite de piste)
    rw: int
    thr_elev_ft: int = None
    ils: str = None


@dataclass
class Beacon:
    kind: str                  # 'TACAN', 'VORTAC', 'VOR/DME', 'VOR', 'NDB'
    callsign: str
    text: str                  # '88X', '111.20 CH49X', '390'
    x: float = 0.0
    z: float = 0.0


@dataclass
class Parking:
    name: str
    x: float
    z: float
    kind: str                  # 'open', 'shelter', 'heli'
    zone: int = -1
    length: float = 20.0       # lot heliports-fond (4.2) : longueur du slot dans le jeu (m), 20 m si elle manque


@dataclass
class ChartData:
    theatre: str
    base: str
    airport_name: str
    icao: str
    year: float
    lat: float
    lon: float
    arp: tuple
    elev_ft: int
    tower: dict                # {'vhf': .., 'uhf': .., 'fm': .., 'hf': ..} (MHz, texte 3 decimales)
    beacons: list              # Beacon
    decl: float
    conv: float                # convergence de la grille au point de reference (information : n'entre plus dans les caps)
    runways: list              # runways.Runway
    ends: list                 # End, tries
    parkings: list
    georef: object
    pav_rings: list
    bld_rings: list
    masks: dict                # 'pav', 'bld' (booleens plein ecran) pour la rasterisation et les fenetres
    osm_ways: list             # [{'ref', 'pts_xz': ndarray}] taxiways gardes
    osm_kept: list             # noms gardes
    osm_icao: str = None
    projection: object = None
    n_shelter: int = 0
    heli_mode: bool = False    # lot heliports (4.1) : toutes les aires du jeu sont reservees aux helicopteres
    icao_known: bool = True    # un OACI a ete donne (option --icao ou fichier OSM) ; sinon `icao` porte le nom de la capture
    f10_img: object = None     # lot heliports-fond (4.3) : mosaique (RGB, icone et nom de l'heliport effaces), seulement sur fond F10
    taxiway_source: str = 'aucun'  # origine des noms de taxiways : 'jeu' (releve taxiways_dcs) ou 'aucun' (pas de releve : pas d'etiquette)
    ils_antennas: dict = field(default_factory=dict)   # lot ac-approche-ils : par nom d'extremite ILS, antennes du localizer et du glide (`ils_antenna_info`)
    reperes: list = field(default_factory=list)        # lot ac-reperes-sorties-piste : reperes H1, H2... (`reperes.Repere`, une par jonction ; les jonctions liees ont le meme nom) d'une base sans releve du jeu, dont la 10-9 dessine les acces (`Repere.acces` : une etiquette par acces a une piste)

    @property
    def on_f10(self):
        """Lot heliports-fond (4.1) : chart sur fond F10 = mode helicoptere et aucune piste."""
        return bool(self.heli_mode and not self.runways)


def load_rn4_points(folder, cfg, theatre, base):
    """Points .rn4 : rn4_points.json du dossier s'il existe, sinon lecture du .rn4 de l'installation DCS."""
    p = Path(folder) / 'rn4_points.json'
    if p.is_file():
        data = json.loads(p.read_text(encoding='utf-8'))
        return np.array([[q[1], q[2], q[3]] for q in data['points']], float)
    from . import f10import
    f10 = f10import.load()
    rn4 = Path(cfg.terrains) / theatre / 'AirfieldsTaxiways' / f'{base}.rn4'
    if not rn4.is_file():
        for q in (Path(cfg.terrains) / theatre / 'AirfieldsTaxiways').glob('*.rn4'):
            if q.stem.lower() == base.lower():
                rn4 = q
    if not rn4.is_file():
        raise ChartError(f'{base}.rn4 introuvable dans {Path(cfg.terrains) / theatre / "AirfieldsTaxiways"}')
    return f10.rn4_points(rn4)


def fmt_mhz(hz, nd=3):
    return f'{hz / 1e6:.{nd}f}'


def banner_beacons(blist):
    """Balises du bandeau (hors ILS), triees TACAN, VORTAC, VOR/DME, VOR, NDB."""
    out = []
    for b in blist:
        kind = BEACON_BANNER.get(b.type)
        if kind is None:
            continue
        if kind == 'TACAN':
            text = f'{b.channel}X'
        elif kind == 'NDB':
            text = f'{b.frequency / 1000:.0f}'
        else:
            text = f'{b.frequency / 1e6:.2f}' + (f' CH{b.channel}X' if b.channel else '')
        out.append(Beacon(kind, b.callsign, text, b.x, b.z))
    out.sort(key=lambda b: (BANNER_ORDER.index(b.kind), b.callsign))
    return out


def with_world_beacons(blist, world):
    """Balises du bandeau de l'aerodrome (`blist`) et balises `world_` rattachees (`world`) ; une balise `world_` de meme
    type et de meme texte qu'une balise deja presente n'est pas ajoutee. Ordre : BANNER_ORDER, puis indicatif."""
    out = banner_beacons(blist)
    for w in banner_beacons(world):
        if not any(o.kind == w.kind and o.text == w.text for o in out):
            out.append(w)
    out.sort(key=lambda b: (BANNER_ORDER.index(b.kind), b.callsign))
    return out


def attach_ils(ends, blist, log=None):
    """Lot balises (4.2) : rattache chaque localizer (> 1 MHz) de l'aerodrome a l'extremite dont l'azimut d'atterrissage
    est a 10 deg au plus de son cap d'approche (direction + 180) et dont l'axe prolonge passe a 300 m au plus de la balise
    (la plus proche de l'axe). Remplit `End.ils`. Retourne la liste des rattachements :
    [{'beacon', 'end' (End ou None), 'lateral_m', 'text', 'duplicate'}]."""
    for e in ends:
        e.ils = None
    gss = [b for b in blist if b.type in GLIDESLOPE_TYPES]
    res = []
    for b in blist:
        if b.type not in LOCALIZER_TYPES or b.frequency <= ILS_MIN_HZ:
            continue
        course = (b.direction + 180.0) % 360.0
        best = None
        for e in ends:
            if naming.angdiff(e.az_grid, course) > ILS_COURSE_TOL_DEG:
                continue
            u = (math.cos(math.radians(e.az_grid)), math.sin(math.radians(e.az_grid)))
            v = (b.x - e.pos[0], b.z - e.pos[1])
            lat = abs(u[0] * v[1] - u[1] * v[0])
            if lat <= ILS_LATERAL_MAX_M and (best is None or lat < best[0]):
                best = (lat, e)
        glide = any(abs(g.frequency - b.frequency) < 1.0 for g in gss)
        text = f'{b.callsign} {b.frequency / 1e6:.2f}'.strip() + ('' if glide else ' (LOC)')
        r = {'beacon': b, 'end': None, 'lateral_m': None, 'text': text, 'duplicate': False}
        if best:
            r['end'], r['lateral_m'] = best[1], best[0]
            if best[1].ils is None:
                best[1].ils = text
            else:
                r['duplicate'] = True                       # deux localizers sur la meme extremite : le premier du fichier reste
        res.append(r)
        if log:
            tgt = f"{r['end'].name} ({r['lateral_m']:.0f} m de l'axe)" if r['end'] else 'aucune extremite'
            log(f"ILS {text} -> {tgt}" + (' [doublon ecarte]' if r['duplicate'] else ''))
    return res


def ils_antenna_info(attachments, blist):
    """Lot ac-approche-ils : antennes de chaque ILS rattache par `attach_ils` (`attachments` : son retour ; `blist` : les balises
    brutes de l'aerodrome). {nom de l'extremite : {'callsign', 'freq_hz', 'loc': (x, z), 'gs_candidates': [(x, z, freq_hz, y)]}} ; un
    doublon (deuxieme localizer d'une extremite) n'y est pas. Les candidats sont toutes les balises `ILS_GLIDESLOPE` (pas
    `PRMG_GLIDESLOPE`) de l'aerodrome a la meme frequence a 1 Hz pres, dans l'ordre du fichier ; le choix de celui d'une extremite
    (dans la premiere moitie de la piste, puis le plus pres de l'axe) est fait par `approach.eligible_ends`."""
    gss = [b for b in blist if b.type == 'ILS_GLIDESLOPE']
    out = {}
    for r in attachments:
        if r['end'] is None or r['duplicate']:
            continue
        b = r['beacon']
        out[r['end'].name] = {'callsign': b.callsign, 'freq_hz': b.frequency, 'loc': (b.x, b.z),
                              'gs_candidates': [(g.x, g.z, g.frequency, g.y) for g in gss if abs(g.frequency - b.frequency) < 1.0]}
    return out


def threshold_from_glide(ends, ils_antennas, rws, log=print):
    """Un seuil sans altitude (`thr_elev_ft` None : aucun point de roulage a THRESHOLD_ELEV_FALLBACK_MAX_M) rattache a un ILS prend
    l'altitude de l'antenne de glide que `approach.pick_glide` choisit pour sa page d'approche (memes candidats, meme longueur de
    piste `L`, celle de `approach.eligible_ends`) : `round(y * FT)`, avec une ligne au journal. Sans glide dans la premiere moitie de
    la piste, rien ne change."""
    from . import approach, page
    for e in ends:
        ant = ils_antennas.get(e.name)
        if e.thr_elev_ft is not None or ant is None:
            continue
        L = page.rw_axes(rws[e.rw])[2]
        gs, s_gs, _ = approach.pick_glide(e, ant['gs_candidates'], L)
        if gs is None:
            continue
        e.thr_elev_ft = int(round(gs[3] * FT))
        log(f"altitude du seuil {e.name} prise à l'antenne de glide {ant['callsign']} ({s_gs:.0f} m du seuil ; aucun point de roulage à {THRESHOLD_ELEV_FALLBACK_MAX_M:.0f} m)")


def shelter_flags(parkings_xz, bld, g):
    """Part de pixels batiment dans un carre de +-6 m autour de chaque parking."""
    half = SHELTER_HALF_M / g.mpp
    shares = []
    for x, z in parkings_xz:
        r, c = g.xz_to_rc(x, z)
        r0, r1 = int(round(r - half)), int(round(r + half)) + 1
        c0, c1 = int(round(c - half)), int(round(c + half)) + 1
        r0c, r1c, c0c, c1c = max(r0, 0), min(r1, bld.shape[0]), max(c0, 0), min(c1, bld.shape[1])
        if r1c <= r0c or c1c <= c0c:
            shares.append(0.0)
            continue
        shares.append(float(bld[r0c:r1c, c0c:c1c].mean()))
    return shares


def is_shelter(number, listed_numbers, heli_mode):
    """Une place est dessinee en abri si son numero est dans la liste de son aerodrome, sauf sur une base d'helicopteres (`heli_mode` :
    toutes les places reservees aux helicopteres ; sa 10-9 n'a ni en-tete `PARKING` ni abri a la legende) : aucun abri."""
    return (not heli_mode) and number in listed_numbers


def shelter_lists(theatre):
    """{id de l'aerodrome : numeros (`parking`) des places en abri} du theatre, d'apres
    `render/data/abris/<Theatre du jeu>.json` ; None si ce theatre n'a pas de fichier (les abris viennent alors de l'image F10).
    Un fichier illisible ou d'un autre format : ChartError."""
    name = gamedata.game_theatre(theatre)
    path = ABRIS_DIR / f'{name}.json'
    if not path.is_file():
        return None
    try:
        d = json.loads(path.read_text(encoding='utf-8'))
        if d.get('format') != ABRIS_FORMAT or d.get('theatre') != name:
            raise ValueError(f'format {d.get("format")!r}, theatre {d.get("theatre")!r}')
        return {int(k): frozenset(int(n) for n in v) for k, v in d['airdromes'].items()}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise ChartError(f'liste d\'abris illisible : {path} ({e})') from None


def game_taxiways_path(cfg, theatre, base):
    """Fichier de noms de taxiways tire du jeu (commande `attribuer`) : <work_dir>/taxiways_dcs/<theatre en minuscules>/<Base>.json."""
    return Path(cfg.work_dir) / 'taxiways_dcs' / theatre.lower() / f'{base}.json'


def read_osm(path, proj, pav, g, mpp, ways_path=None):
    """Fichier OSM de la base -> (icao, [taxiways gardes]). Le fichier OSM `path` ne donne plus que l'ICAO (`path` peut etre None :
    pas d'ICAO). Les ways ne viennent que de `ways_path`, le releve du jeu (`taxiways_dcs`) : sans `ways_path`, la liste est vide.
    Garde un `taxiway` si ref [A-Z]{1,2}[0-9]{0,2} et >= 80 % de sa longueur sur le revetement elargi de 5 m."""
    d = json.loads(Path(path).read_text(encoding='utf-8')) if path is not None else {}
    src = {}
    if ways_path is not None:
        try:
            src = json.loads(Path(ways_path).read_text(encoding='utf-8'))
        except (ValueError, OSError) as e:
            raise ChartError(f'fichier de taxiways du jeu illisible : {ways_path} ({e})')
    ways = []
    grown = None
    for w in src.get('ways', []):
        if w.get('aeroway') != 'taxiway' or not OSM_TAXIWAY_REF.match(w.get('ref', '')):
            continue
        pts = np.array([proj.to_xz(lat, lon) for lat, lon in w['pts']], float)
        if len(pts) < 2:
            continue
        if grown is None:
            grown = vector.distance_to_mask_m(pav, mpp) <= OSM_PAVEMENT_GROW_M
        tot, on = 0.0, 0.0
        for a, b in zip(pts[:-1], pts[1:]):
            L = float(np.hypot(*(b - a)))
            n = max(2, int(math.ceil(L / 1.0)))
            t = (np.arange(n) + 0.5) / n
            xs, zs = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            r = np.rint((g.x_top - xs) / g.mpp - 0.5).astype(int)
            c = np.rint((zs - g.z_left) / g.mpp - 0.5).astype(int)
            ok = (r >= 0) & (r < grown.shape[0]) & (c >= 0) & (c < grown.shape[1])
            hit = np.zeros(n, bool)
            hit[ok] = grown[r[ok], c[ok]]
            tot += L
            on += L * hit.mean()
        if tot > 0 and on / tot >= OSM_ON_PAVEMENT:
            ways.append({'ref': w['ref'], 'pts_xz': pts, 'length': tot})
    return d.get('icao'), ways


def heliport_has_radio(bj, theatre):
    """Lot heliports (4.2) : un `base.json` de `kind: heliport` se rend en chart si son aerodrome du jeu a une radio de tour.
    L'aerodrome est apparie par le centre de l'emprise .rn4 de base.json (le .rn4 lui-meme n'existe que pour ces heliports)."""
    center = (bj.get('extent_rn4') or {}).get('center')
    if not center:
        return False
    ap = dcsdata.match_airport(dcsdata.load_terrain(theatre), center[0], center[1])
    return ap is not None and getattr(ap, 'atc_radio', None) is not None


def threshold_elev_ft(pts, pos):
    """Altitude du seuil `pos` (x, z), en pieds : la mediane des THRESHOLD_ELEV_N points .rn4 `pts` (x, y, z) les plus proches si le
    plus proche est a THRESHOLD_ELEV_MAX_M au plus ; sinon (repli) la meme mediane si le plus proche est a THRESHOLD_ELEV_FALLBACK_MAX_M
    au plus ; sinon None. Retourne (altitude ou None, distance du plus proche si repli, sinon None)."""
    d = np.hypot(pts[:, 0] - pos[0], pts[:, 2] - pos[1])
    dmin = float(d.min())
    if dmin > THRESHOLD_ELEV_FALLBACK_MAX_M:
        return None, None
    thr = int(round(float(np.median(pts[np.argsort(d)[:THRESHOLD_ELEV_N], 1])) * FT))
    return thr, (None if dmin <= THRESHOLD_ELEV_MAX_M else dmin)


def colour_refusal(img, theatre):
    """Texte du refus d'une mosaique dont les couleurs ne sont d'aucun jeu connu."""
    common = '; '.join(f'{r},{g},{b}' for r, g, b in vector.common_colours(img))
    return (f'the colours of this capture are not those of the F10 map in Alt mode for {gamedata.game_theatre(theatre)} '
            f'(most common: {common}). Turn off ReShade, colour filters and HDR, put the DCS gamma back to its default, '
            'then capture again in Alt mode.')


def analyze(cfg, theatre, base, year=1985.0, icao=None, osm_path=None, osm_dir=None, log=print):
    out_root = Path(cfg.work_dir) / 'out' / theatre.lower()
    folder = out_root / base
    if not (folder / 'base.json').is_file():
        raise ChartError(f'base capturee introuvable : {folder}')
    bj = georef.load_base_json(folder)
    is_heliport = bj.get('kind') == 'heliport'
    if is_heliport and not heliport_has_radio(bj, theatre):
        raise ChartError(f'{base} est une helistation : pas de chart d\'aerodrome')
    g = georef.georef_from_base(bj)
    img = np.asarray(Image.open(folder / 'mosaic.png').convert('RGB'))
    if img.shape[1] != g.width or img.shape[0] != g.height:
        raise ChartError(f'mosaique {img.shape[1]}x{img.shape[0]} differente de base.json {g.width}x{g.height}')

    pts = load_rn4_points(folder, cfg, theatre, base)
    if len(pts) == 0:
        raise ChartError('aucun point .rn4')
    center = ((pts[:, 0].min() + pts[:, 0].max()) / 2, (pts[:, 2].min() + pts[:, 2].max()) / 2)

    terrain = dcsdata.load_terrain(theatre)
    ap = dcsdata.match_airport(terrain, *center)
    if ap is None:
        raise ChartError(f'aucun aerodrome du jeu a moins de {dcsdata.MATCH_MAX_M:.0f} m de {base}')
    facts = dcsdata.airport_facts(ap)
    proj = geo.Projection.for_theatre(theatre)
    beacons_lua = dcsdata.find_beacons_lua(Path(cfg.terrains) / theatre)
    if beacons_lua is None:
        raise ChartError(f'beacons.lua introuvable : {Path(cfg.terrains) / theatre / "beacons.lua"}')
    all_beacons = dcsdata.parse_beacons_lua(beacons_lua)
    blist = dcsdata.airfield_beacons(all_beacons, facts.id)
    world = dcsdata.world_beacons_near(all_beacons, terrain.airports.values(), facts.id)      # lot balises, 4.3
    for b, d in world:
        log(f'balise world {b.type} {b.callsign} a {d:.0f} m')

    log(f'{base} -> {facts.name} (id {facts.id}), mosaique {g.width}x{g.height}, {g.mpp:.4f} m/px')
    refs = [(f'{m.name}/{o.name}', m.heading) for m, o in facts.rw_refs]
    colours = vector.recognise_colours(img, g.mpp, theatre)
    if colours is None and refs:                           # refus avant toute detection, pistes en herbe comprises
        raise ChartError(colour_refusal(img, theatre))
    if colours == 'raw':
        log('F10 colours: raw DCS colours')
    colours = colours or 'reference'
    marked_first = gamedata.marked_runways_first(theatre)
    pav = vector.pavement_mask(img, g.mpp, theatre, colours)
    heli_mode = bool(facts.slots) and all(sl.heli_only for sl in facts.slots)
    clear = vector.clear_marking_mask(img, colours, theatre)
    lat, lon = proj.to_latlon(facts.x, facts.z)
    decl = geo.declination(lat, lon, year)
    conv = proj.convergence(facts.x, facts.z)

    def mag_heading(ln):
        """Cap magnetique (modulo 180) d'une droite candidate : azimut grille + convergence - declinaison (cadrage 4.1). Pour
        l'appariement seulement : le jeu nomme ses pistes au monde reel, et avec le cap du cockpit (azimut grille - declinaison)
        13 extremites de Cold War Germany passeraient au-dela de la tolerance de 13 deg (Dusseldorf : 16,2 deg)."""
        az = math.degrees(math.atan2(ln['d'][1], ln['d'][0]))
        return (az + proj.convergence(*ln['p']) - decl) % 180.0

    if refs:
        rws = runways.detect_runways(img, pav, g, clear, refs=refs, heading_fn=mag_heading, log=log,
                                     second_pass_min=runways.HELI_SPARE_SEGMENT_MIN_M if heli_mode else None,
                                     marked_first=marked_first)
        entry = []
        detected = bool(rws)
        if not rws:                                       # lot germany-2932 : le numero ne suit pas la piste vue -> le cap du jeu
            entry = dcsdata.declared_runways(theatre, base, facts.name)     # les pistes que declare le jeu (runway_geometry)
            if entry:
                refs_game = runways.game_heading_refs(refs, [(m.name, o.name) for m, o in facts.rw_refs], entry, proj.convergence, decl)
                rws = runways.detect_runways(img, pav, g, clear, refs=refs_game, heading_fn=mag_heading, log=log,
                                             second_pass_min=runways.HELI_SPARE_SEGMENT_MIN_M if heli_mode else None,
                                             marked_first=marked_first)
                if rws:
                    detected = True
                    log('pistes appariees au cap du jeu (runway_geometry) : ' + ', '.join(refs_game[r.ref][0] for r in rws))
        if marked_first and set(range(len(refs))) - {r.ref for r in rws}:     # piste restee introuvable : l'axe que donne le jeu
            if not entry:
                entry = dcsdata.declared_runways(theatre, base, facts.name)
            rws = runways.runways_from_game_axis(rws, entry, [(m.name, o.name) for m, o in facts.rw_refs], pav, g, clear, log)
            detected = bool(rws)
        if not rws:                                       # lot terrains-herbe : la piste en herbe que declare le jeu
            dropped = []
            rws = runways.runways_from_declared(entry, [(m.name, o.name) for m, o in facts.rw_refs], dropped)
            for r in rws:
                log(f'AVERTISSEMENT piste declaree par le jeu {r.declared_name} : {r.length:.0f} m (aucune piste detectee sur la F10)')
            for gr, why in dropped:
                log(f'piste declaree par le jeu {gr["Name"]} ecartee : {why}')
            only_short = bool(entry) and len(dropped) == len(entry) and all(gr['length'] < runways.DECLARED_MIN_LENGTH_M for gr, _ in dropped)
            if not rws and not (only_short and heli_mode):
                raise ChartError('aucune piste detectee')
        if detected:                                      # lot sochi-adler-piste : la bande detectee contredit la piste du jeu -> la piste du jeu
            if not entry:
                entry = dcsdata.declared_runways(theatre, base, facts.name)
            rws = runways.game_overrides(rws, entry, [(m.name, o.name) for m, o in facts.rw_refs], log)
        if marked_first:                                   # piste en dur sans marquage vu : ses extremites ne sont pas sures
            for r in rws:
                if r.surface == 'dur' and r.n_blocks < runways.MARK_BLOCKS_MIN:
                    print(f'WARNING runway {refs[r.ref][0]}: no runway marking seen on the map, its ends may be wrong: check them.',
                          file=sys.stderr)
    else:
        rws = []                                          # lot heliports (4.2) : aucune piste dans le jeu, la detection ne tourne pas
        log('aucune piste dans le jeu : detection des pistes non lancee')
    if rws:                                              # lot « ac-germany » (4.3) : le revetement de l'aerodrome seul, apres la detection (masque complet)
        pav, n_comp, n_drop = vector.airfield_pavement(pav, g, [(r.p0, r.p1) for r in rws], [(sl.x, sl.z) for sl in facts.slots])
        log(f'revetement : {n_comp} composantes, {n_drop} ecartees (loin des pistes et des parkings)')
    else:
        log('revetement : aucune piste detectee, masque non filtre')       # mode helicoptere : le masque reste tel quel
    bld, n_bld = vector.building_mask(img, pav, g.mpp, theatre, colours)  # les batiments se gardent a 60 m du revetement filtre
    f10_img = None
    if heli_mode and not rws:                              # lot heliports-fond (4.1, 4.3) : le plan prend le fond de la F10
        r, c = g.xz_to_rc(facts.x, facts.z)
        f10_img = directory.erase_label(img, int(round(r)), int(round(c)), facts.name)
    del img

    hints = [[(a.name, a.heading) for a in facts.rw_refs[r.ref]] if r.ref is not None else None for r in rws]
    names = naming.name_ends([(r.p0, r.p1) for r in rws], [(a.name, a.heading) for a in facts.approaches], hints)
    ends = []
    elev_m = float(np.median(pts[:, 1]))
    for i, r in enumerate(rws):
        for k in range(2):
            nm, az = names[i][k]
            pos = r.p0 if k == 0 else r.p1
            clat, clon = proj.to_latlon(*pos)
            mag = (az - decl) % 360.0            # cap lu au compas du cockpit : le nord de la grille est le nord du jeu (lot caps-cockpit)
            thr, fallback_m = threshold_elev_ft(pts, pos)
            if fallback_m is not None:
                log(f'altitude du seuil {nm} prise à {fallback_m:.0f} m du seuil (aucun point de roulage à {THRESHOLD_ELEV_MAX_M:.0f} m)')
            ends.append(End(nm, az, mag, pos, i, thr))
    attachments = attach_ils(ends, blist, log=log)          # ILS rattaches par la geometrie (lot balises, 4.2)
    ils_antennas = ils_antenna_info(attachments, blist)     # lot ac-approche-ils : antennes de chaque ILS rattache
    threshold_from_glide(ends, ils_antennas, rws, log)      # un seuil sans point de roulage proche prend l'altitude de son glide
    ends.sort(key=lambda e: naming.sort_key(e.name))

    parkings = []
    listed = shelter_lists(theatre)
    if listed is None:                                    # pas de liste du jeu pour ce theatre : le bati de l'image F10
        shares = shelter_flags([(s.x, s.z) for s in facts.slots], bld, g)
        flags = [sh >= SHELTER_SHARE for sh in shares]
    else:                                                 # le numero de la place est dans la liste de son aerodrome
        mine = listed.get(ap.id, frozenset())
        flags = [is_shelter(ps.crossroad_idx, mine, heli_mode) for ps in ap.parking_slots]
    for s, shelter in zip(facts.slots, flags):
        kind = 'shelter' if shelter else ('heli' if s.heli_only else 'open')
        parkings.append(Parking(s.name, s.x, s.z, kind, length=float(s.length or 20.0)))
    log(f'abris : jeu ({sum(flags)})' if listed is not None else 'abris : image')
    n_shelter = sum(1 for p in parkings if p.kind == 'shelter')

    osm_icao, osm_ways = None, []
    osm = Path(osm_path) if osm_path else Path(osm_dir or Path(cfg.work_dir) / 'osm') / theatre.lower() / f'{base}.json'
    game = game_taxiways_path(cfg, theatre, base)       # les seuls noms de taxiways : le releve du jeu, base par base (y compris avec --osm)
    if not game.is_file():
        game = None
    if osm.is_file() or game is not None:
        osm_icao, osm_ways = read_osm(osm if osm.is_file() else None, proj, pav, g, g.mpp, ways_path=game)    # le fichier OSM ne donne que l'ICAO
    if game is not None:
        log(f'taxiways : jeu ({game})')
    else:
        log(f'taxiways : aucun releve du jeu ({game_taxiways_path(cfg, theatre, base)}), aucune etiquette')
    if game is not None:
        marks = []
        log('reperes : aucun (relevé du jeu)')           # les noms du jeu : pas de repere (leur cohabitation est une etape a venir)
    elif not rws:
        marks = []
        log('reperes : aucun (aucune piste)')
    else:
        marks = reperes.reperes_base(cfg, theatre, base, folder, log=log, postes=[(sl.x, sl.z) for sl in facts.slots])
    code = icao or osm_icao or base
    icao_known = bool(icao or osm_icao)

    if facts.atc is None:
        tower = {k: NO_FREQUENCY for k in ('vhf', 'uhf', 'fm', 'hf')}     # pas de radio de tour dans le jeu (cadrage 4.6)
    else:
        tower = {'vhf': fmt_mhz(facts.atc['vhf_high_hz']), 'uhf': fmt_mhz(facts.atc['uhf_hz']),
                 'fm': fmt_mhz(facts.atc['vhf_low_hz']), 'hf': fmt_mhz(facts.atc['hf_hz'])}
    pav_rings = vector.mask_rings(pav, g, vector.PAVEMENT_SIMPLIFY_M)
    bld_rings = vector.mask_rings(bld, g, vector.BUILDING_SIMPLIFY_M)
    return ChartData(theatre=theatre, base=base, airport_name=facts.name, icao=code, year=float(year), lat=lat, lon=lon,
                     arp=(facts.x, facts.z), elev_ft=int(round(elev_m * FT)), tower=tower,
                     beacons=with_world_beacons(blist, [b for b, _ in world]), decl=decl, conv=conv, runways=rws, ends=ends, parkings=parkings,
                     georef=g, pav_rings=pav_rings, bld_rings=bld_rings, masks={'pav': pav, 'bld': bld, 'clear': None},
                     osm_ways=osm_ways, osm_kept=sorted({w['ref'] for w in osm_ways}, key=dcsdata.natural_key),
                     osm_icao=osm_icao, projection=proj, n_shelter=n_shelter, heli_mode=heli_mode, icao_known=icao_known, f10_img=f10_img,
                     ils_antennas=ils_antennas, taxiway_source='jeu' if game is not None else 'aucun', reperes=marks)
