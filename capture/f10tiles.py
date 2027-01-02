"""XYZ tiles of the DCS F10 map: grid capture at the scale of a target zoom, reprojection, pyramid, archives.

Usage (python -I capture/f10tiles.py ...):
  plan      <Theatre> --layer alt|sat --zoom <z> (--extent <geojson> | --rectangle <lat_s>,<lon_w>,<lat_n>,<lon_e>) [--name <zone>]
                -> <work_dir>/tuiles_brut/<layer>-<theatre>-z<zoom>-<zone>/grille.json (does not touch DCS)
  capture   <same arguments> [--max-duration-s <s>] [--wait-s <s>]
                -> the images of the grid (r<row>_c<column>.webp, captures.jsonl); resumes where it stopped, .png images count too
  tile      <same arguments> [--min-zoom <z>] [--processes <n>]
                -> the tiles of the target zoom, the pyramid down to --min-zoom (default 8), the archives under <work_dir>/out/tuiles/
  pack      <same arguments> [--format webp|png]
                -> the tar parts, the manifest and the description again from the tiles that `tile` left under <pass>/tuiles/
                   (does not touch DCS)
  airfields <Theatre> [<Base> ...]
                -> the tiles of zooms 17 and 18 from the chart captures out/<theatre>/<Base>/, archives of `alt-<theatre>-aerodromes`
  airfield-zones <Theatre> [<Base> ...] [--output <geojson>]
                -> the airfield areas (what the chart mosaics cover) as GeoJSON, to give as the --extent of a pass
                   (default: <work_dir>/out/tuiles/zones-aerodromes-<theatre>.geojson; does not touch DCS)
  land-zones <Theatre> --pass <zone> [--output <geojson>]
                -> the land found in the zoom 13 tiles of an `alt` pass, as GeoJSON rectangles to give as the --extent of the
                   detailed passes (default: <work_dir>/out/tuiles/land-zones-<theatre>.geojson; does not touch DCS)
  town-zones <Theatre> --pass <zone> [--min-km2 <s>] [--output <geojson>]
                -> the towns found in the zoom 13 tiles of an `alt` pass (zoom 13 or more), as GeoJSON rectangles to give as
                   the --extent of a zoom 16 pass
                   (default: <work_dir>/out/tuiles/town-zones-<theatre>.geojson; does not touch DCS)
  layer     <Theatre> --layer alt|sat --edition <YYYYMMDD> --passes <zone> [<zone> ...]
                -> <work_dir>/out/tuiles/<layer>-<theatre>.tuiles.json: the layer made of several passes, from the widest to the
                   finest; passes with the same highest zoom are joined into one (does not touch DCS)
  pmtiles   <Theatre> --layer alt|sat --passes <zone> [<zone> ...] [--format webp|png] [--output <file>] [--processes <n>]
                -> <work_dir>/out/tuiles/<layer>-<theatre>.pmtiles: the passes of a layer in one PMTiles file, the `alt` tiles
                   converted to WebP unless --format png (does not touch DCS)
  patch     <Theatre> --layer alt|sat --base <zone> --patch <zone> [--min-zoom <z>]
                -> <work_dir>/out/tuiles/<layer>-<theatre>-<base>-<patch>: the tiles that the patch pass covers entirely, and the
                   levels below them rebuilt; to extract over the base pass (does not touch DCS)
Option: --config <path> (otherwise the DCS_CHARTS_CONFIG variable, otherwise capture/config.json; see config.example.json)
The French names of the commands and options still work.

Exit codes: 0 done (or clean stop at `--max-duration-s`), 2 arguments or grid refused, 3 stopped, something to fix
(sync/QUESTION.txt: calibration refused, map mode, disk space, foreground lost, hook not answering), 4 `tile` on an
incomplete grid.

The camera, the screen and the calibration are those of f10capture.py; the geometry, the reprojection, the pyramid and the
archives are in render/tiles.py. You select the map mode (Alt or Sat) by hand before the capture: the tool checks it, on an
image taken at the altitude of zoom 15 over a fixed point on land, and never changes it.
"""
import argparse
import json
import math
import multiprocessing
import os
import re
import shutil
import sys
import tarfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))   # python -I n'ajoute pas le dossier du script
sys.path.insert(0, str(ROOT))                              # ... ni la racine du depot (render)
try:
    import f10capture
except AttributeError:                                     # hors Windows : ctypes.windll absent (tests, plan, tuiler, aerodromes)
    from render import f10import
    f10capture = f10import.load()
import config
import numpy as np
from PIL import Image

from render import archive_pmtiles, geo, georef
from render import tiles as T

RECOUVREMENT_PX = 32            # recouvrement de chaque cote d'une case (pas l'OVERLAP de f10capture)
PAS_ETALONNAGE_PX = 300         # pas de l'etalonnage, en pixels a l'echelle prevue (f10capture.CALIB_STEP_M vaut 200 m, fixe)
ESSAIS_ETALONNAGE = 5           # aerodromes essayes quand l'image de l'etalonnage est illisible
WEBP_CAPTURE = {'lossless': True, 'quality': 0, 'method': 0}   # image sans perte, la plus rapide (<= 0,5 s pour 3 350 x 1 404 px)
ESTIM_IMAGE_O = {'alt': 3 * 10 ** 6, 'sat': 6 * 10 ** 6}   # taille d'une image avant la premiere
RESERVE_DISQUE_O = 10 * 10 ** 9
CONTROLE_DISQUE_CASES = 200
ZOOM_MIN_DEFAUT = 8
ZOOMS = (8, 18)
ZOOMS_AERODROMES = (17, 18)
ZOOM_TERRE = 13                                # zoom de la passe large ou `land-zones` cherche la terre et `town-zones` les villes
ZOOM_BLOCS_VILLES = ZOOM_TERRE + 1             # zoom des tuiles que suivent les zones de `town-zones`
TAILLE_PART_O = T.TAILLE_PART_DEFAUT
CODE_ARGUMENTS, CODE_QUESTION, CODE_INCOMPLET = 2, 3, 4
POINTS_CONTROLE_MODE = {'syria': 'HMed16', 'afghanistan': 'Kabul'}     # cle du theatre -> aerodrome du jeu dont le coin nord-ouest de la zone d'etalonnage sert au mode
ZOOM_CONTROLE_MODE = 15                        # le mode se lit toujours a l'altitude de ce zoom, quel que soit le zoom de la passe
CONTROLE_MODE_LECTURES = 7                     # lectures du mode au plus (la premiere comprise) : les textures du sol de la Sat peuvent tarder
CONTROLE_MODE_ATTENTE_S = 10.0                 # secondes entre deux lectures du mode, sur une image neuve et sans bouger la camera
DECALAGE_CONTROLE_MODE_M = 2000.0              # la camera quitte le point de controle (de ce decalage vers le nord) avant d'y prendre l'image
EDITION_RE = re.compile(r'[0-9]{8}(-[b-z])?')

TIMEOUT_RELANCE_S = 30.0        # plafond de la relance d'une case non stable
DIAG_ECART_S = 1.0              # ecart entre les deux images de diagnostic d'une case qui reste non stable
CALME_S = f10capture.CALME_S    # secondes d'ecran immobile apres la commande : case uniforme prise telle quelle
_horloge = time.monotonic       # remplacee par les tests


def _espace_libre(chemin):
    return shutil.disk_usage(chemin).free


_ligne_affichee = 0             # longueur de la ligne d'avancement a l'ecran (0 : aucune)


def _log(*a):
    global _ligne_affichee
    if _ligne_affichee:                                    # la ligne d'avancement s'efface : le message a sa propre ligne
        print('\r' + ' ' * _ligne_affichee + '\r', end='')
        _ligne_affichee = 0
    print(*a, flush=True)


def _montrer_avancement(ligne):
    global _ligne_affichee
    avant, _ligne_affichee = _ligne_affichee, len(ligne)
    print('\r' + ligne.ljust(avant), end='', flush=True)


def _finir_avancement():
    global _ligne_affichee
    if _ligne_affichee:
        _ligne_affichee = 0
        print(flush=True)


# ------------------------------------------------------------------ les arguments

# noms anglais des commandes (les noms francais, qui restent, sont les noms internes)
NOMS_ANGLAIS = {'tile': 'tuiler', 'airfields': 'aerodromes', 'airfield-zones': 'zones-aerodromes', 'layer': 'couche',
                'patch': 'retoucher'}


def _parser():
    p = argparse.ArgumentParser(prog='f10tiles.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='commande', required=True, metavar='<command>')

    def commande(nom, aide, ancien=None):
        return sub.add_parser(nom, aliases=[ancien] if ancien else [], help=aide, description=aide)

    def theatre(sp):
        sp.add_argument('theatre', help='DCS theatre name, for example Syria or PersianGulf')

    def couche(sp):
        sp.add_argument('--layer', '--couche', dest='couche', required=True, choices=('alt', 'sat'), help='map layer')

    def min_zoom(sp, aide):
        sp.add_argument('--min-zoom', '--zoom-min', dest='zoom_min', type=int, default=None, metavar='Z', help=aide)

    def zone(sp):
        theatre(sp)
        couche(sp)
        sp.add_argument('--zoom', required=True, type=int, help='target zoom, 8 to 18')
        g = sp.add_mutually_exclusive_group(required=True)
        g.add_argument('--extent', '--emprise', dest='emprise', metavar='GEOJSON',
                       help='area as a GeoJSON file (Feature or Polygon, lon/lat), used as it is')
        g.add_argument('--rectangle', metavar='LAT_S,LON_W,LAT_N,LON_E', help='area as a latitude/longitude rectangle')
        sp.add_argument('--name', '--nom', dest='nom', metavar='ZONE',
                        help='zone name (default: theatre with --extent, rect with --rectangle)')

    zone(commande('plan', 'compute the grid of a pass and write it; does not touch DCS'))
    sp = commande('capture', 'capture the images of the grid in DCS; resumes where it stopped')
    zone(sp)
    sp.add_argument('--max-duration-s', '--duree-max-s', dest='duree_max_s', type=float, default=None, metavar='S',
                    help='stop cleanly before this many seconds')
    sp.add_argument('--wait-s', '--attente-s', dest='attente_s', type=float, default=0.0, metavar='S',
                    help='seconds to wait on each cell before keeping the image (default 0)')
    sp = commande('tile', 'make the tiles and archives from a complete grid; does not touch DCS', 'tuiler')
    zone(sp)
    min_zoom(sp, 'lowest zoom of the pyramid (default 8, or the target zoom if it is lower)')
    sp.add_argument('--processes', '--processus', dest='processus', type=int, default=None, metavar='N',
                    help='number of processes (default: cores minus two, at least one)')
    sp = commande('pack', 'package already-built tiles into .tar archives, manifest and config; does not touch DCS')
    zone(sp)
    sp.add_argument('--format', choices=('webp', 'png'), default=None,
                    help='tile extension to pack (default: auto-detect webp/png in the tiles folder)')

    def bases(sp):
        theatre(sp)
        sp.add_argument('bases', nargs='*', metavar='BASE', help='airfields (default: all those with a chart capture)')

    bases(commande('airfields', 'zoom 17 and 18 tiles from the chart captures', 'aerodromes'))
    sp = commande('airfield-zones', 'write the airfield areas as GeoJSON; does not touch DCS', 'zones-aerodromes')
    bases(sp)
    sp.add_argument('--output', '--sortie', dest='sortie', default=None, metavar='GEOJSON', help='GeoJSON file to write')
    sp = commande('land-zones', 'write the land of a zoom 13 pass as GeoJSON; does not touch DCS')
    theatre(sp)
    sp.add_argument('--pass', dest='passe', required=True, metavar='ZONE', help='zone name of the wide pass (layer alt)')
    sp.add_argument('--output', dest='sortie', default=None, metavar='GEOJSON', help='GeoJSON file to write')
    sp = commande('town-zones', 'write the towns of an alt pass (zoom 13 or more) as GeoJSON; does not touch DCS')
    theatre(sp)
    sp.add_argument('--pass', dest='passe', required=True, metavar='ZONE', help='zone name of the wide pass (layer alt)')
    sp.add_argument('--min-km2', dest='min_km2', type=float, default=1.0, metavar='S',
                    help='keep the towns with at least this many square kilometres of buildings (default 1)')
    sp.add_argument('--output', dest='sortie', default=None, metavar='GEOJSON', help='GeoJSON file to write')
    aide_passes = 'zone names of the passes; those with the same highest zoom are joined, the first one given wins'
    sp = commande('layer', 'describe a layer made of several passes; does not touch DCS', 'couche')
    theatre(sp)
    couche(sp)
    sp.add_argument('--edition', required=True, help='edition of the layer: YYYYMMDD, or YYYYMMDD-b to -z')
    sp.add_argument('--passes', required=True, nargs='+', metavar='ZONE', help=aide_passes)
    sp = commande('pmtiles', 'put the passes of a layer in one .pmtiles file; does not touch DCS')
    theatre(sp)
    couche(sp)
    sp.add_argument('--passes', required=True, nargs='+', metavar='ZONE', help=aide_passes)
    sp.add_argument('--format', choices=('webp', 'png'), default='webp',
                    help='format of the tiles of the file (default webp; the sat tiles are already WebP)')
    sp.add_argument('--output', dest='sortie', default=None, metavar='FILE', help='.pmtiles file to write')
    sp.add_argument('--processes', dest='processus', type=int, default=None, metavar='N',
                    help='number of processes (default: cores minus two, at least one)')
    sp = commande('patch', 'redo the tiles covered by a small pass over a base pass; does not touch DCS', 'retoucher')
    theatre(sp)
    couche(sp)
    sp.add_argument('--base', required=True, metavar='ZONE', help='zone name of the base pass')
    sp.add_argument('--patch', '--retouche', dest='retouche', required=True, metavar='ZONE', help='zone name of the patch pass')
    min_zoom(sp, 'lowest zoom to rebuild (default: the target zoom minus one)')
    return p


def analyser(argv):
    """Les arguments de la ligne de commande (sans le nom du script) ; `commande` porte toujours le nom francais."""
    a = _parser().parse_args(_recoller_rectangle(argv))
    a.commande = NOMS_ANGLAIS.get(a.commande, a.commande)
    return a


def _recoller_rectangle(argv):
    """`--rectangle -3,1,2,4` : argparse prendrait la valeur pour une option ; on la recolle en `--rectangle=-3,1,2,4`."""
    out, i = [], 0
    while i < len(argv):
        if argv[i] == '--rectangle' and i + 1 < len(argv):
            out.append('--rectangle=' + argv[i + 1])
            i += 2
        else:
            out.append(argv[i])
            i += 1
    return out


def _refus(msg):
    print(f'ERROR: {msg}', file=sys.stderr)
    raise SystemExit(CODE_ARGUMENTS)


def _theatre_cle(theatre):
    return theatre.replace(' ', '').lower()


def _lire_rectangle(texte):
    try:
        v = [float(s) for s in texte.split(',')]
    except ValueError:
        _refus(f'--rectangle {texte!r}: four numbers expected (lat_s,lon_w,lat_n,lon_e)')
    if len(v) != 4 or not all(math.isfinite(x) for x in v):
        _refus(f'--rectangle {texte!r}: four numbers expected (lat_s,lon_w,lat_n,lon_e)')
    return v


class Zone:
    """Les arguments d'une passe, resolus : emprise, theatre, dossier de la passe."""

    def __init__(self, a):
        if not ZOOMS[0] <= a.zoom <= ZOOMS[1]:
            _refus(f'--zoom {a.zoom}: must be from {ZOOMS[0]} to {ZOOMS[1]}')
        self.theatre, self.cle = a.theatre, _theatre_cle(a.theatre)
        self.couche, self.zoom = a.couche, a.zoom
        if a.nom is not None and not re.fullmatch(r'[A-Za-z0-9_-]+', a.nom):
            _refus(f'--name {a.nom!r}: only letters, digits, _ and - are allowed')
        self.nom = a.nom or ('theatre' if a.emprise else 'rect')
        if a.emprise:
            p = Path(a.emprise)
            if not p.is_file():
                _refus(f'extent file not found: {p}')
            try:
                self.emprise, sha = T.charger_emprise(p)
                self.zones = T.zones_emprise(p)
            except (ValueError, KeyError, TypeError) as e:
                _refus(f'cannot read the extent file: {p} ({e})')
            self.id_emprise = {'geojson_sha256': sha}
        else:
            self.zones = []
            v = _lire_rectangle(a.rectangle)
            try:
                self.emprise = T.emprise_rectangle(*v)
            except ValueError as e:
                _refus(str(e))
            self.id_emprise = {'rectangle': v}
        self.dossier = f10capture.CFG.work_dir / 'tuiles_brut' / f'{self.couche}-{self.cle}-z{self.zoom}-{self.nom}'
        self.nom_sortie = f'{self.couche}-{self.cle}-{self.nom}'

    @property
    def lat_max(self):
        return self.emprise.bounds[3]

    @property
    def mpp(self):
        """Echelle de capture : celle des tuiles du zoom cible a la latitude la plus haute de l'emprise."""
        return T.mpp_tuile(self.zoom, self.lat_max)


def _projection(theatre):
    try:
        return geo.Projection.for_theatre(theatre)
    except ImportError as e:
        _refus(str(e))


def grille_voulue(z):
    """La grille de la passe (dict de grille.json, sans etalonnage)."""
    uw, uh = f10capture.usable_px()
    dxp, dzp = f10capture.crop_offset(1.0)
    mpp = z.mpp
    exz = T.emprise_xz(z.emprise, _projection(z.theatre))
    g = T.plan_grille(exz, mpp, (uw, uh), RECOUVREMENT_PX, (dxp, dzp))
    if not g['cases']:
        _refus('no cell: the extent is empty')
    return {'version': 1, 'theatre': z.cle, 'layer': z.couche, 'zoom': z.zoom, 'zone': z.nom, 'extent': z.id_emprise,
            'mpp_planned': mpp, 'commanded_alt_m': T.altitude_commandee(mpp), 'usable_px': [uw, uh],
            'overlap_px': RECOUVREMENT_PX, 'crop_offset_px': [dxp, dzp], 'footprint_m': g['empreinte_m'],
            'step_m': g['pas_m'], 'rows': g['lignes'], 'cols': g['colonnes'], 'cases': g['cases'], 'calibrations': []}


ARGS_GRILLE = ('theatre', 'layer', 'zoom', 'zone', 'extent', 'rows', 'cols')
ARGS_PASSE = ('theatre', 'layer', 'zoom', 'zone', 'extent')      # ce que `tuiler` compare : rien qui depende de l'ecran


def _ecrire_json(chemin, doc):
    chemin = Path(chemin)
    tmp = chemin.with_name(chemin.name + '.tmp')
    tmp.write_text(json.dumps(doc, indent=1), encoding='utf-8')
    os.replace(tmp, chemin)


def assurer_grille(z):
    """grille.json de la passe : ecrit s'il manque ; une grille existante qui differe (autres arguments) est refusee (code 2),
    jamais reecrite. Retourne le dict de grille.json."""
    voulue = grille_voulue(z)
    p = z.dossier / 'grille.json'
    if p.is_file():
        try:
            ex = json.loads(p.read_text(encoding='utf-8'))
        except ValueError:
            _refus(f'cannot read {p}: the grid is refused and will not be rewritten; delete the folder of the pass to start again')
        diff = [k for k in ARGS_GRILLE + ('usable_px', 'overlap_px') if ex.get(k) != voulue[k]]
        if len(ex.get('cases', [])) != len(voulue['cases']):
            diff.append('cases')
        if diff:
            _refus(f'the existing grid {p} differs from the arguments ({", ".join(diff)}): use another --name, or delete '
                   f'the folder of the pass to start again')
        return ex
    z.dossier.mkdir(parents=True, exist_ok=True)
    _ecrire_json(p, voulue)
    return voulue


def grille_existante(z):
    """grille.json d'une passe deja planifiee, pour `tuiler` : refus (code 2) s'il manque ou si ses arguments (theatre, couche,
    zoom, zone, emprise) different de ceux de la commande. Rien n'est recalcule : la taille de l'ecran n'intervient pas."""
    p = z.dossier / 'grille.json'
    if not p.is_file():
        _refus(f'{p} not found: run plan or capture first, with the same arguments')
    try:
        ex = json.loads(p.read_text(encoding='utf-8'))
    except ValueError:
        _refus(f'cannot read {p}: the grid is refused; delete the folder of the pass and capture it again')
    voulu = {'theatre': z.cle, 'layer': z.couche, 'zoom': z.zoom, 'zone': z.nom, 'extent': z.id_emprise}
    diff = [k for k in ARGS_PASSE if ex.get(k) != voulu[k]]
    if diff:
        _refus(f'the grid {p} differs from the arguments ({", ".join(diff)}): use the arguments of the capture')
    return ex


# ------------------------------------------------------------------ plan

def cmd_plan(a):
    z = Zone(a)
    g = assurer_grille(z)
    n_tuiles = len(T.tuiles_de_emprise(z.emprise, z.zoom))
    n = len(g['cases'])
    fh, fw = g['footprint_m']
    sth, stw = g['step_m']
    alt = g['commanded_alt_m']
    est = n * ESTIM_IMAGE_O[z.couche]
    _log(f'pass: {z.dossier}')
    _log(f'theatre {z.cle}, layer {z.couche}, zoom {z.zoom}, zone {z.nom}')
    _log(f'capture scale: {z.mpp:.5f} m/px (tiles of zoom {z.zoom} at latitude {z.lat_max:.4f}, the highest of the extent)')
    _log(f'commanded altitude: {alt:.1f} m (true height {T.hauteur_vraie(alt):.1f} m)')
    _log(f'grid: {g["rows"]} rows x {g["cols"]} columns, footprint {fh:.0f} x {fw:.0f} m, step {sth:.0f} x {stw:.0f} m')
    _log(f'images: {n}')
    _log(f'tiles at zoom {z.zoom}: {n_tuiles}')
    _log(f'estimated disk space: {est / 1e9:.1f} GB ({ESTIM_IMAGE_O[z.couche] / 1e6:.0f} MB per image)')
    return 0


# ------------------------------------------------------------------ capture

def _nom_image(z, c):
    return z.dossier / T.nom_image(z.couche, c['row'], c['col'])


def _ecrire_image(img, chemin, couche):
    """Image enregistree dans un fichier temporaire puis renommee : un fichier present est complet."""
    tmp = chemin.with_name(chemin.name + '.tmp')
    Image.fromarray(img).save(tmp, format='WEBP', **WEBP_CAPTURE)      # sans perte, le reglage le plus rapide
    os.replace(tmp, chemin)


def _aerodromes_par_distance(theatre, x, zc):
    """[(nom, x, z)] des aerodromes du theatre (le jeu), du plus proche de (x, zc) au plus lointain ; AskCdP s'il n'y en a aucun."""
    from render import dcsdata
    airports = sorted(dcsdata.load_terrain(theatre).airports.values(),
                      key=lambda ap: math.hypot(ap.position.x - x, ap.position.y - zc))
    if not airports:
        raise f10capture.AskCdP(f'no airfield in the game data for {theatre}: check the theatre name')
    return [(ap.name, float(ap.position.x), float(ap.position.y)) for ap in airports]


def _terrain_aerodrome_proche(theatre, x, zc):
    """(nom, x, z) de l'aerodrome du theatre (le jeu) le plus proche de (x, zc)."""
    return _aerodromes_par_distance(theatre, x, zc)[0]


def _illisible(e):
    """L'etalonnage a echoue parce que l'image est illisible (desert uni, mer) : aucun deplacement mesure, ou quatre mesures qui ne
    s'accordent pas. `calibrate` ne distingue « aucun deplacement » d'une image non stable que par son message."""
    if e.result is None:
        return str(e).startswith('no shift measured')
    return e.result.get('max_spread_rel', 0.0) > f10capture.CALIB_SPREAD_MAX


def _verifier_disque(z, restantes):
    """La place libre du disque de work_dir doit couvrir le reste (taille moyenne des images deja faites, a defaut 3 Mo pour
    alt et 6 Mo pour sat) plus 10 Go ; sinon arret (QUESTION)."""
    tailles = [p.stat().st_size for p in z.dossier.glob('r*_c*.*') if p.suffix in ('.png', '.webp')]
    moy = sum(tailles) / len(tailles) if tailles else ESTIM_IMAGE_O[z.couche]
    besoin = restantes * moy + RESERVE_DISQUE_O
    libre = _espace_libre(f10capture.CFG.work_dir)
    if libre < besoin:
        raise f10capture.AskCdP(f'not enough disk space: {libre / 1e9:.1f} GB free, {besoin / 1e9:.1f} GB needed '
                                f'({restantes} images of {moy / 1e6:.1f} MB, plus {RESERVE_DISQUE_O / 1e9:.0f} GB): free some '
                                f'space, then run the command again')


def _dossier_etalonnage(dossier):
    """Dossier d'etalonnage neuf : le numero suit le plus haut `etalonnage_NNN` present (pas le nombre d'etalonnages reussis), pour
    qu'aucune image d'une execution precedente ne soit lue pour le mode."""
    nums = [int(m.group(1)) for p in dossier.glob('etalonnage_*') if (m := re.fullmatch(r'etalonnage_(\d+)', p.name))]
    odir = dossier / f'etalonnage_{max(nums, default=0) + 1:03d}'
    odir.mkdir(parents=True, exist_ok=False)
    return odir


def _terrain_aerodrome_nomme(theatre, nom):
    """(x, z) de l'aerodrome `nom` du theatre (le jeu), ou AskCdP s'il n'y est pas."""
    from render import dcsdata
    for ap in dcsdata.load_terrain(theatre).airports.values():
        if ap.name == nom:
            return float(ap.position.x), float(ap.position.y)
    raise f10capture.AskCdP(f'the map mode check point {nom} is missing from the game data for {theatre}: update the tool')


def point_controle_mode(theatre, x, z):
    """Point ou se lit le mode de la carte : le coin nord-ouest de la zone d'etalonnage de l'aerodrome de POINTS_CONTROLE_MODE pour
    ce theatre, a defaut de l'aerodrome le plus proche de (x, z) ; a l'altitude du zoom ZOOM_CONTROLE_MODE a la latitude du point.
    Retourne {'airfield', 'x', 'z', 'alt_m'}."""
    nom = POINTS_CONTROLE_MODE.get(_theatre_cle(theatre))
    if nom is not None:
        ax, az = _terrain_aerodrome_nomme(theatre, nom)
    else:
        nom, ax, az = _terrain_aerodrome_proche(theatre, x, z)
    px, pz = ax + f10capture.MARGIN_ZONE_M, az - f10capture.MARGIN_ZONE_M
    lat, _ = _projection(theatre).to_latlon(px, pz)
    return {'airfield': nom, 'x': px, 'z': pz, 'alt_m': T.altitude_commandee(T.mpp_tuile(ZOOM_CONTROLE_MODE, float(lat)))}


def _mode_affiche(mode):
    return 'unknown' if mode == 'inconnu' else mode      # la donnee (mode_essais) garde 'inconnu'


def _etalonner(z, g):
    """Controle du mode de la carte, puis etalonnage de l'echelle. Quatre prises avant les cases, dans cet ordre :
      1. une prise au point de decalage (le point de controle decale de DECALAGE_CONTROLE_MODE_M vers le nord) : la camera quitte le
         point de controle ou un refus de mode precedent l'a laissee ; image ni lue ni enregistree, resultat ignore ;
      2. la prise du mode, au point de controle du theatre (point_controle_mode : de la terre, a l'altitude du zoom 15, quel que
         soit le zoom de la passe) ; son image recadree est enregistree sous `mode.png` dans le dossier d'etalonnage neuf, et le
         mode se lit sur ce fichier ; un mode lu qui n'est pas la couche est relu sur une image neuve, sans bouger la camera, toutes les
         CONTROLE_MODE_ATTENTE_S s, jusqu'a CONTROLE_MODE_LECTURES lectures (l'image fausse reste sous `mode_lecture_<n>.png`) ;
      3. une seconde prise au point de decalage, ignoree comme la premiere : le point de controle est aussi, le plus souvent, le
         premier coin de l'etalonnage, que `calibrate` prendrait sans voir de changement ;
      4. l'etalonnage (`calibrate`), a l'altitude commandee de la passe, sur l'aerodrome le plus proche du centre de la zone ; si
         l'image y est illisible (`_illisible`), sur le suivant, ESSAIS_ETALONNAGE aerodromes au plus (dossiers `essai_<n>`), puis
         a l'echelle prevue (`calibrated` faux, `reason`). Tout autre echec arrete la passe.
    Retourne l'enregistrement de l'etalonnage (note au grille.json).
    Le pas de `calibrate` (200 m, fixe) est porte pendant l'etalonnage a PAS_ETALONNAGE_PX pixels a l'echelle prevue, puis remis."""
    alt = g['commanded_alt_m']
    pred = T.mpp_camera(alt)
    xs = [c['x'] for c in g['cases']]
    zs = [c['z'] for c in g['cases']]
    cx, cz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2
    pt = point_controle_mode(z.theatre, cx, cz)
    aerodromes = _aerodromes_par_distance(z.theatre, cx, cz)[:ESSAIS_ETALONNAGE]
    m = f10capture.MARGIN_ZONE_M
    odir = _dossier_etalonnage(z.dossier)
    # La camera peut deja etre au point de controle (refus de mode d'une passe precedente) : une prise au point de decalage, dont
    # l'image n'est ni lue ni enregistree et le resultat ignore, la fait quitter ; la prise du mode voit alors un changement.
    decaler = lambda: f10capture.move_and_stabilize(pt['x'] + DECALAGE_CONTROLE_MODE_M, pt['z'], pt['alt_m'], calme_s=CALME_S)
    decaler()
    img, delai, _, stable, _ = f10capture.move_and_stabilize(pt['x'], pt['z'], pt['alt_m'])
    if not stable:
        raise f10capture.AskCdP(f'cannot read the map mode: the image at the check point ({pt["airfield"]}) is still changing '
                                f'after {delai:.1f} s; check that the F10 map is open, then run the command again')
    img_mode = odir / 'mode.png'
    f10capture.save_png(f10capture.crop(img), img_mode)
    L = CONTROLE_MODE_LECTURES
    essais = []
    n = 0
    while True:
        n += 1
        mode, aplat, sat = T.mode_de_image(f10capture.load_png(img_mode))
        if mode == z.couche:
            if essais:
                _log(f'mode: {z.couche} at reading {n}/{L}')
            break
        if n < L:
            _log(f'mode: reading {n}/{L}: {_mode_affiche(mode)} (flat share {aplat:.3f}) instead of {z.couche}')
            nom_l = f'mode_lecture_{n}.png'
            img_mode.replace(odir / nom_l)
            essais.append({'mode': mode, 'aplat': aplat, 'saturation': sat, 'image': nom_l})
            f10capture.time.sleep(CONTROLE_MODE_ATTENTE_S)
            f10capture.save_png(f10capture.crop(f10capture.grab()), img_mode)
            continue
        raise f10capture.AskCdP(
            f'the F10 map is in {_mode_affiche(mode)} mode (flat share {aplat:.3f}, saturation {sat:.1f}) instead of {z.couche}'
            f' ({L} readings over {(L - 1) * CONTROLE_MODE_ATTENTE_S:.0f} s): '
            f'select {z.couche.upper()} at the top right of the F10 map; if it is already selected, turn off ReShade, colour '
            f'filters, sharpening and HDR; then run the command again (the tool never changes the mode); '
            f'image {img_mode}, point {pt["airfield"]}')
    # Le point de controle est le coin nord-ouest de la zone d'etalonnage de son aerodrome : la premiere prise de `calibrate` y serait
    # (a quelques decimetres d'altitude pres au z15) et ne verrait aucun changement. Une seconde prise de decalage, toujours.
    decaler()
    pas_avant = f10capture.CALIB_STEP_M
    f10capture.CALIB_STEP_M = PAS_ETALONNAGE_PX * pred
    cal, raison = None, None
    try:
        for essai, (nom, ax, az) in enumerate(aerodromes, 1):
            zone = {'x_min': ax - m, 'x_max': ax + m, 'z_min': az - m, 'z_max': az + m}
            dossier = odir if essai == 1 else odir / f'essai_{essai}'      # un essai n'ecrase pas les images du precedent
            dossier.mkdir(exist_ok=True)
            try:
                cal = f10capture.calibrate(zone, alt, pred, dossier, f'{nom} (tiles)')
                break
            except f10capture.CalibrationFailed as e:
                if not _illisible(e):
                    raise f10capture.AskCdP(f'{e}: check that the F10 map is open and nothing covers it, then run the '
                                            f'command again')
                raison = str(e)
                _log(f'calibration unreadable at {nom} (attempt {essai}/{len(aerodromes)}): {raison}')
    finally:
        f10capture.CALIB_STEP_M = pas_avant
    if cal is None:
        nom = aerodromes[0][0]
        _log(f'WARNING calibration unreadable on {len(aerodromes)} airfields: the pass goes on with the predicted scale '
             f'{pred:.5f} m/px')
        mesure = {'mpp': pred, 'measures': [], 'spread_rel': None, 'dev_vs_predicted_rel': None, 'align_deg': None,
                  'calibrated': False, 'reason': raison}
    else:
        mesure = {'mpp': cal['mean'], 'measures': cal['measures'], 'spread_rel': cal['max_spread_rel'],
                  'dev_vs_predicted_rel': cal['dev_vs_predicted_rel'], 'align_deg': cal['align_deg_max'], 'calibrated': True}
    return {'time': datetime.now().isoformat(timespec='seconds'), 'airfield': nom, 'alt_m': alt, 'mpp_predicted': pred, **mesure,
            'calib_step_px': PAS_ETALONNAGE_PX, 'mode': mode, 'aplat': aplat, 'saturation': sat, 'folder': odir.name,
            'mode_airfield': pt['airfield'], 'mode_alt_m': pt['alt_m'], 'mode_image': img_mode.name,
            'mode_lectures': n, 'mode_essais': essais}


def _diagnostic(z, c, alt, delai_premiere, delai_relance):
    """Case restee non stable apres sa relance : deux images de l'ecran entier a DIAG_ECART_S d'ecart et un .json, dans
    <dossier de la passe>_instables/ (a cote de la passe). Une erreur se journalise, sans changer le sort de la case."""
    nom = f'r{c["row"]}_c{c["col"]}'
    try:
        d = z.dossier.with_name(z.dossier.name + '_instables')
        d.mkdir(parents=True, exist_ok=True)
        im1 = f10capture.grab()
        time.sleep(DIAG_ECART_S)
        im2 = f10capture.grab()
        f10capture.save_png(im1, d / f'{nom}_1.png')
        f10capture.save_png(im2, d / f'{nom}_2.png')
        chg = np.abs(im1.astype(np.int16) - im2.astype(np.int16)).max(axis=2) > f10capture.PIX_THR
        ys, xs = np.nonzero(chg)
        boite = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None
        _ecrire_json(d / f'{nom}.json', {
            'row': c['row'], 'col': c['col'], 'x': c['x'], 'z': c['z'], 'alt': alt, 'couche': z.couche,
            'delai_premiere_s': round(delai_premiere, 3), 'delai_relance_s': round(delai_relance, 3), 'ecart_s': DIAG_ECART_S,
            'diff_frac': f10capture.diff_frac(im1, im2), 'pixels_changes': int(len(xs)), 'boite': boite})
        _log(f'diagnostic: {d / (nom + ".json")}')
    except Exception as e:
        _log(f'diagnostic failed: {e}')


NOM_IMAGE_RE = re.compile(r'r[0-9]+_c[0-9]+\.(png|webp)')
VOISINES_AU_PLUS = 5


def _compter_images(dossier):
    """Nombre d'images r<ligne>_c<colonne> du dossier, en une lecture."""
    with os.scandir(dossier) as entrees:
        return sum(1 for e in entrees if NOM_IMAGE_RE.fullmatch(e.name))


def _autres_passes(z):
    """[(zone, nombre d'images)] des autres passes de meme couche, theatre et zoom qui ont des images ; un dossier illisible
    s'ignore."""
    prefixe = f'{z.couche}-{z.cle}-z{z.zoom}-'
    out = []
    for d in z.dossier.parent.glob(prefixe + '*'):
        if d.name == z.dossier.name or d.name.endswith('_instables'):
            continue
        try:
            k = _compter_images(d)
        except OSError:
            continue
        if k:
            out.append((d.name[len(prefixe):], k))
    return sorted(out, key=lambda v: (-v[1], v[0]))


def _annoncer(z, total, reste):
    """Au demarrage : le dossier de la passe, reprise ou depart a zero, et ce qui pourrait expliquer un depart a zero."""
    _log(f'folder: {z.dossier}')
    deja = total - reste
    if deja:
        _log(f'resuming: {deja}/{total} pictures already there, {reste} to take')
    else:
        _log(f'starting: {total} pictures to take')
    if deja:
        return
    passes = _autres_passes(z)
    if passes:
        liste = ', '.join(f'{zone} ({k})' for zone, k in passes[:VOISINES_AU_PLUS])
        if len(passes) > VOISINES_AU_PLUS:
            liste += f', and {len(passes) - VOISINES_AU_PLUS} more'
        _log(f'note: other passes of this theatre, layer and zoom already have pictures: {liste}; to go on with one of them, '
             f'press Ctrl+C and use its --name')


DUREES_AVANCEMENT = 200         # cases dont la duree moyenne donne le temps restant


def _temps_restant(secondes):
    s = int(secondes)
    return f'{s // 3600} h {s % 3600 // 60} min' if s >= 3600 else f'{s // 60} min' if s >= 60 else 'under 1 min'


def _ligne_avancement(presentes, total, durees, a_prendre):
    """La ligne d'avancement, 79 caracteres au plus ; barre, pourcentage et temps restant sont tronques, jamais arrondis."""
    recentes = durees[-DUREES_AVANCEMENT:]
    moy = sum(recentes) / len(recentes)
    reste = _temps_restant(moy * a_prendre)
    barre = ('#' * (20 * presentes // total)).ljust(20, '-')
    dixiemes = 1000 * presentes // total
    return f'[{barre}] {presentes}/{total} {dixiemes / 10:5.1f}% | {moy:.1f} s each | {reste} left'[:79]


def cmd_capture(a):
    attente = a.attente_s
    if not attente >= 0:
        _refus('--wait-s must be a number >= 0')
    z = Zone(a)
    g = assurer_grille(z)
    cases = T.ordre_serpentin(g['cases'])
    total = len(cases)
    for tmp in z.dossier.glob('*.tmp'):
        tmp.unlink()
    restantes = [c for c in cases if not T.chemin_image(z.dossier, c['row'], c['col'])]
    t0 = _horloge()
    limite = a.duree_max_s
    if not restantes:
        _log(f'COMPLETE {total}/{total}')
        return 0
    _annoncer(z, total, len(restantes))
    try:
        _verifier_disque(z, len(restantes))
        cal = _etalonner(z, g)
        g['calibrations'].append(cal)
        _ecrire_json(z.dossier / 'grille.json', g)
        mpp = cal['mpp']
        _log(f'calibration: {mpp:.5f} m/px (predicted {cal["mpp_predicted"]:.5f}), mode {cal["mode"]}, airfield {cal["airfield"]}')
        alt = g['commanded_alt_m']
        durees, faites_ici, non_stables, inchangees = [], 0, 0, 0
        ecarts = []                                  # (ecart, ligne, colonne) de chaque case attendue dans cette execution
        terminal = sys.stdout.isatty()               # hors terminal (journal, tube), aucune ligne d'avancement

        def avancer():
            if terminal:
                presentes = total - len(restantes) + faites_ici
                _montrer_avancement(_ligne_avancement(presentes, total, durees, len(restantes) - len(durees)))
        for c in restantes:
            if limite is not None:
                moy = sum(durees) / len(durees) if durees else f10capture.EST_PER_CAPTURE_S
                if _horloge() - t0 + moy > limite:
                    break
            if faites_ici and faites_ici % CONTROLE_DISQUE_CASES == 0:
                _verifier_disque(z, len(restantes) - faites_ici)
            tt = _horloge()
            f10capture.set_status(f'CAPTURE tiles {z.dossier.name} {total - len(restantes) + faites_ici + 1}/{total}')
            img, delai, n, ok, cmd = f10capture.move_and_stabilize(c['x'], c['z'], alt, calme_s=CALME_S)
            relance = False
            if not ok:
                _log(f'r{c["row"]}_c{c["col"]} not stable after {delai:.1f} s: retrying (limit {TIMEOUT_RELANCE_S:.0f} s)')
                premier_delai = delai
                img, delai, n, ok, cmd = f10capture.move_and_stabilize(c['x'], c['z'], alt, calme_s=CALME_S,
                                                                       timeout_s=TIMEOUT_RELANCE_S)
                relance = ok
                if ok:
                    _log(f'r{c["row"]}_c{c["col"]} stable on retry after {delai:.1f} s')
            if not ok:
                non_stables += 1
                _log(f'r{c["row"]}_c{c["col"]} NOT STABLE after {delai:.1f} s: image not saved (taken again on the next run)')
                _diagnostic(z, c, alt, premier_delai, delai)
                durees.append(_horloge() - tt)          # son temps compte dans l'estimation qui protege --duree-max-s
                avancer()
                continue
            sans_changement = bool(f10capture.derniere_prise['unchanged'])
            premier = None if sans_changement else f10capture.derniere_prise['first_change_s']
            en_plus = {}
            if attente > 0:
                tardive = f10capture.attendre_tenu(c['x'], c['z'], alt, attente)
                ecart = f10capture.diff_frac(f10capture.crop(img), f10capture.crop(tardive))
                img = tardive
                ecarts.append((ecart, c['row'], c['col']))
                en_plus = {'attente_s': attente, 'diff_attente': round(ecart, 6)}
                _log(f'r{c["row"]}_c{c["col"]} wait {attente:g} s: change {ecart * 100:.3f} %')
            _ecrire_image(f10capture.crop(img), _nom_image(z, c), z.couche)
            with open(z.dossier / 'captures.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'row': c['row'], 'col': c['col'], 'x': c['x'], 'z': c['z'], 'rendered_x': cmd[0],
                                    'rendered_z': cmd[1], 'rendered_alt': cmd[2], 'delay_s': round(delai, 3), 'n_images': n,
                                    'mpp': mpp, 'timestamp': datetime.now().isoformat(timespec='milliseconds'),
                                    'unchanged': sans_changement, 'first_change_s': premier,
                                    **({'relance': True} if relance else {}), **en_plus}) + '\n')
            inchangees += sans_changement
            durees.append(_horloge() - tt)
            faites_ici += 1
            avancer()
    finally:
        _finir_avancement()
        f10capture.hook_release()
    faites = sum(1 for c in cases if T.chemin_image(z.dossier, c['row'], c['col']))
    _log(f'unchanged {inchangees}')
    if ecarts:
        pire = max(ecarts)
        _log(f'wait: {len(ecarts)} cell(s), mean change {sum(e[0] for e in ecarts) / len(ecarts) * 100:.3f} %, '
             f'largest {pire[0] * 100:.3f} % (r{pire[1]}_c{pire[2]})')
    if faites < total:
        _log(f'INCOMPLETE {faites}/{total}')
    else:
        _log(f'COMPLETE {total}/{total}')
    return 0


# ------------------------------------------------------------------ tuiler

OCTETS_TUILE_O = {'alt': 50000, 'sat': 20000}      # poids d'une tuile pour l'estimation du disque de `tuiler`


def _verifier_disque_tuiler(z, n_tuiles):
    """Avant `tuiler` : la place libre du disque de work_dir doit couvrir (tuiles du zoom cible x 4/3 x poids d'une tuile) x 2
    plus 10 Go ; sinon arret (QUESTION), rien d'efface."""
    besoin = n_tuiles * 4 / 3 * OCTETS_TUILE_O[z.couche] * 2 + RESERVE_DISQUE_O
    libre = _espace_libre(f10capture.CFG.work_dir)
    if libre < besoin:
        raise f10capture.AskCdP(f'not enough disk space to make the tiles: {libre / 1e9:.1f} GB free, {besoin / 1e9:.1f} GB '
                                f'needed ({n_tuiles} tiles at zoom {z.zoom}, the lower zooms, twice, plus '
                                f'{RESERVE_DISQUE_O / 1e9:.0f} GB); nothing was deleted: free some space, then run the command '
                                f'again')


def _supprimer_dossier(d):
    """Dossier de travail : supprime sans taire les erreurs (une erreur arrete la commande, code 3)."""
    if d.exists():
        shutil.rmtree(d)


def processus_defaut():
    """Nombre de processus de `tuiler` par defaut : les coeurs moins deux, au moins un (la machine reste utilisable)."""
    return max(1, (os.cpu_count() or 1) - 2)


def _executer_blocs(taches, ctx_spec, n_proc, local):
    """Execute des blocs ; retourne la liste de leurs resultats. n_proc 1 : dans ce processus (avec `local` = (projection,
    sources, cache))."""
    res = []
    if n_proc <= 1 or len(taches) <= 1:
        for t in taches:
            res.append(T.traiter_bloc(t, *local))
        return res
    ctx = multiprocessing.get_context()
    with ctx.Pool(min(n_proc, len(taches))) as pool:
        for r in pool.imap_unordered(T.travailler, [(ctx_spec, t) for t in taches]):
            res.append(r)
    return res


def _empaqueter_passe(z, fichiers, out, ext):
    """Parts tar, manifeste et description sous `out`, a partir des tuiles `fichiers` (extension `ext`) ; retourne les parts."""
    par_zoom = {}
    for zz, _, _, _ in fichiers:
        par_zoom[zz] = par_zoom.get(zz, 0) + 1
    _log('tiles per zoom: ' + ', '.join(f'z{k} {v}' for k, v in sorted(par_zoom.items())))
    out.mkdir(parents=True, exist_ok=True)
    T.nettoyer_provisoires(out, z.nom_sortie)
    t_pack = time.perf_counter()

    def avancer(faites, total, part):
        reste = _temps_restant((time.perf_counter() - t_pack) * (total - faites) / faites)
        barre = ('#' * (20 * faites // total)).ljust(20, '-')
        _montrer_avancement(f'[{barre}] {faites}/{total} {1000 * faites // total / 10:5.1f}% | part {part} | {reste} left'[:79])

    try:
        parts = T.empaqueter(fichiers, f'{z.couche}-{z.cle}', out, z.nom_sortie, z.zoom, TAILLE_PART_O, provisoire=True,
                             on_progress=avancer if sys.stdout.isatty() else None)
    finally:
        _finir_avancement()
    lon_o, lat_s, lon_e, lat_n = z.emprise.bounds
    meta = {'layer': z.couche, 'theatre': z.cle, 'zone': z.nom, 'zoom': z.zoom, 'format': ext}
    if z.zones:
        meta['zones'] = z.zones
    T.ecrire_manifeste(out / f'{z.nom_sortie}.json.tmp', meta, parts, par_zoom)
    T.ecrire_config(out / f'{z.nom_sortie}.config.json.tmp', z.couche, T.CLES_ROUTE_PLANNER.get(z.cle, z.theatre),
                    min(par_zoom), max(par_zoom), (lat_s, lon_o, lat_n, lon_e), ext)
    T.publier(out, z.nom_sortie, [z.zoom], parts, [f'{z.nom_sortie}.json', f'{z.nom_sortie}.config.json'])   # tout est ecrit : on remplace
    return parts


def cmd_pack(a):
    z = Zone(a)
    grille_existante(z)
    dossier = z.dossier / 'tuiles'
    incomplet = f'pass {z.nom}: its tiles are incomplete, tile was stopped before the end: run tile again'
    # `tuiler` pose `pyramide_tmp` avant de supprimer la premiere tuile et ne l'enleve qu'une fois toutes ses phases finies
    if (z.dossier / 'pyramide_tmp').exists():
        _refus(incomplet)
    if not dossier.is_dir():
        _refus(f'tiles folder not found: {dossier}')
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    raison = T.manifeste_refuse(out, z.nom_sortie, z.zoom)
    if raison:
        _refus(raison)
    ext = a.format
    if ext is None:
        # Auto-detect the extension actually present under tuiles/
        pref = T.EXTENSIONS[z.couche]
        for cand in (pref, 'webp', 'png'):
            if next(dossier.glob(f'*/*/*.{cand}'), None) is not None:
                ext = cand
                break
        if ext is None:
            _refus(f'no .webp or .png tiles found under {dossier}')
    fichiers = T.lister_tuiles(dossier, z.couche, ext)
    if not fichiers:
        _refus(f'no .{ext} tiles found under {dossier}')
    if not any(f[0] == z.zoom for f in fichiers):
        _refus(incomplet)
    t0 = time.perf_counter()
    _log(f'packing .{ext} tiles from {dossier}...')
    parts = _empaqueter_passe(z, fichiers, out, ext)
    dt = time.perf_counter() - t0
    _log(f'{len(fichiers)} tiles, {len(parts)} part(s) under {out}, {dt:.0f} s')
    attendue = T.EXTENSIONS[z.couche]
    if ext != attendue:
        _log(f'note: these tiles are .{ext}: layer, land-zones, town-zones, pmtiles and patch only read .{attendue} tiles in '
             f'{z.couche}. To use them, run tile again')
    return 0


def cmd_tuiler(a):
    z = Zone(a)
    zoom_min = a.zoom_min if a.zoom_min is not None else min(ZOOM_MIN_DEFAUT, z.zoom)
    if not 0 <= zoom_min <= z.zoom:
        _refus(f'--min-zoom {zoom_min}: must be from 0 to {z.zoom}')
    if a.processus is not None and a.processus < 1:
        _refus('--processes: an integer >= 1 is expected')
    g = grille_existante(z)
    captures = T.lire_captures(z.dossier)
    sources, absentes = T.sources_de_grille(g, captures, z.dossier)
    total = len(g['cases'])
    if absentes:
        _log(f'INCOMPLETE {total - len(absentes)}/{total}')
        return CODE_INCOMPLET
    n_proc = a.processus or processus_defaut()
    t0 = time.perf_counter()
    proj = _projection(z.theatre)
    dossier, tmp = z.dossier / 'tuiles', z.dossier / 'pyramide_tmp'
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    raison = T.manifeste_refuse(out, z.nom_sortie, z.zoom)
    if raison:
        _refus(raison)
    uw, uh = g['usable_px']
    T.verifier_taille_source(z.dossier, (uw, uh))
    base = T.tuiles_de_emprise(z.emprise, z.zoom)
    _verifier_disque_tuiler(z, len(base))
    tmp.mkdir(exist_ok=True)                     # la marque d'un `tuiler` arrete en route (`pack` la refuse) : d'abord
    _supprimer_dossier(dossier)
    for p in list(tmp.iterdir()):                # vide, sans jamais supprimer la marque
        if p.is_dir():
            _supprimer_dossier(p)
        else:
            p.unlink()
    out.mkdir(parents=True, exist_ok=True)
    T.nettoyer_provisoires(out, z.nom_sortie)
    _log(f'{len(base)} tiles at zoom {z.zoom}, {total} images, pyramid down to zoom {zoom_min}, {n_proc} processes')
    cache = T.CacheImages(T.charger_image_rgb)       # borne : T.CACHE_IMAGES images par processus
    ctx_spec = {'type': 'grille', 'passe': str(z.dossier), 'theatre': z.theatre}
    local = (proj, sources, cache)
    stats = {'ms_rendu': 0.0, 'ms_reduction': 0.0, 'ms_codage': 0.0, 'octets': 0, 'rendues': 0, 'vides': 0}
    tuiles_phase = [(int(x), int(y)) for x, y in base]
    for k, (zb, niveaux) in enumerate(T.plan_phases(z.zoom, zoom_min)):
        blocs = T.blocs_de(tuiles_phase, zb, T.BLOC_NIVEAUX)
        taches = []
        for (bx, by), lst in sorted(blocs.items()):
            taches.append({'base_zoom': zb, 'bx': bx, 'by': by, 'niveaux': niveaux, 'source': 'rendu' if k == 0 else 'spill',
                           'tuiles': lst, 'couche': z.couche, 'dossier': str(dossier), 'tmp': str(tmp), 'ecrire_base': k == 0,
                           'garder_haut': zb - niveaux > zoom_min})
        _log(f'phase {k + 1}: zoom {zb} -> {zb - niveaux}, {len(taches)} blocks')
        for r in _executer_blocs(taches, ctx_spec, n_proc, local):
            for key in stats:
                stats[key] += r[key]
        if zb - niveaux > zoom_min:
            zh = zb - niveaux
            tuiles_phase = sorted((int(p.parent.name), int(p.stem)) for p in (tmp / str(zh)).glob('*/*.npy')) if (tmp / str(zh)).is_dir() else []
    _supprimer_dossier(tmp)
    fichiers = T.lister_tuiles(dossier, z.couche)
    parts = _empaqueter_passe(z, fichiers, out, T.EXTENSIONS[z.couche])
    dt = time.perf_counter() - t0
    if stats['rendues']:
        _log(f'time per tile and per core: reprojection {stats["ms_rendu"] / stats["rendues"]:.1f} ms '
             f'(image reading included), encoding {stats["ms_codage"] / max(1, len(fichiers)):.1f} ms, '
             f'pyramid reduction {stats["ms_reduction"] / max(1, len(fichiers)):.1f} ms per tile written')
    _log(f'{len(fichiers)} tiles, {len(parts)} part(s) under {out}, {dt:.0f} s ({stats["octets"] / 1e6:.0f} MB of tiles)')
    return 0


# ------------------------------------------------------------------ aerodromes

def _bases_a_traiter(theatre, noms):
    racine = f10capture.out_theatre(theatre)
    if not racine.is_dir():
        _refus(f'folder not found: {racine}; capture the airfields of this theatre first')
    if noms:
        for n in noms:
            if not (racine / n / 'base.json').is_file():
                _refus(f'airfield not found: {racine / n}; check its name, or capture it first')
        return list(noms)
    return [d.name for d in sorted(racine.iterdir()) if (d / 'base.json').is_file() and (d / 'mosaic.png').is_file()]


def _couverture_lonlat(g, proj):
    """Rectangle couvert par la mosaique (repere DCS) -> polygone lon/lat, bords decoupes."""
    import shapely
    x1, x0 = g.x_top, g.x_top - g.height * g.mpp
    z0, z1 = g.z_left, g.z_left + g.width * g.mpp
    pts = []
    n = 40
    for t in np.linspace(0, 1, n, endpoint=False):
        pts.append((x0 + (x1 - x0) * t, z0))
    for t in np.linspace(0, 1, n, endpoint=False):
        pts.append((x1, z0 + (z1 - z0) * t))
    for t in np.linspace(0, 1, n, endpoint=False):
        pts.append((x1 - (x1 - x0) * t, z1))
    for t in np.linspace(0, 1, n, endpoint=False):
        pts.append((x0, z1 - (z1 - z0) * t))
    xs, zs = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
    lat, lon = proj.to_latlon(xs, zs)
    return shapely.Polygon(np.stack([np.asarray(lon), np.asarray(lat)], axis=1))


def bases_gardees(bases, racine_out, proj, log=_log):
    """Les bases de charts `bases` (sous racine_out/<Base>/) que `aerodromes` garde, dans l'ordre : celles dont la mosaique existe et
    a la taille de base.json (les autres sont ignorees, une ligne de log). Une seule fonction, pour les tuiles, les `zones` du manifeste
    d'`aerodromes` et `zones-aerodromes`. Retourne [{'nom', 'g', 'mosaique', 'couverture' (polygone lon/lat), 'boite'}], `boite` =
    [lat_s, lon_o, lat_n, lon_e] de la couverture ; refus (code 2) s'il n'en reste aucune."""
    gardees = []
    for b in bases:
        d = Path(racine_out) / b
        bj = georef.load_base_json(d)
        g = georef.georef_from_base(bj)
        mos = d / 'mosaic.png'
        if not mos.is_file():
            log(f'{b}: no mosaic.png, skipped')
            continue
        with Image.open(mos) as im:
            T.verifier_taille_source(mos, im.size)
            if im.size != (g.width, g.height):
                log(f'{b}: mosaic {im.size[0]}x{im.size[1]} differs from base.json {g.width}x{g.height}, skipped')
                continue
        couv = _couverture_lonlat(g, proj)
        lon_o, lat_s, lon_e, lat_n = couv.bounds
        gardees.append({'nom': b, 'g': g, 'mosaique': mos, 'couverture': couv,
                        'boite': [float(lat_s), float(lon_o), float(lat_n), float(lon_e)]})
    if not gardees:
        _refus('no airfield to process (base.json and mosaic.png): capture one first')
    return gardees


def fabriquer_aerodromes(theatre, bases, racine_out, dossier, proj, zooms=ZOOMS_AERODROMES, log=_log, gardees=None):
    """Tuiles des zooms `zooms` des mosaiques de charts `bases` (sous racine_out/<Base>/) ecrites sous `dossier`. Retourne
    ({zoom: nombre de tuiles}, bounds lat/lon union (sud, ouest, nord, est), [bases traitees]). `gardees` : le retour de
    `bases_gardees` s'il est deja calcule."""
    import shapely
    if gardees is None:
        gardees = bases_gardees(bases, racine_out, proj, log)
    xc, zc, mpp, w, h, cles, couv, noms = [], [], [], [], [], [], [], []
    for bg in gardees:
        g = bg['g']
        xc.append(g.x_top - g.height * g.mpp / 2)
        zc.append(g.z_left + g.width * g.mpp / 2)
        mpp.append(g.mpp)
        w.append(g.width)
        h.append(g.height)
        cles.append(str(bg['mosaique']))
        couv.append(bg['couverture'])
        noms.append(bg['nom'])
    sources = T.Sources(xc, zc, mpp, w, h, cles)
    cache = T.CacheImages(T.charger_image_rgb, n=3)
    _supprimer_dossier(Path(dossier))
    par_zoom = {}
    for zoom in zooms:
        faites = set()
        for emp in couv:                                  # base par base : la mosaique est lue une fois pour ses tuiles
            tl = [(int(x), int(y)) for x, y in T.tuiles_de_emprise(emp, zoom) if (int(x), int(y)) not in faites]
            for x, y in tl:
                faites.add((x, y))
                t = T.rendre_tuile(zoom, x, y, proj, sources, cache)
                if t is not None:
                    T.ecrire_tuile(dossier, zoom, x, y, 'alt', t)
                    par_zoom[zoom] = par_zoom.get(zoom, 0) + 1
        log(f'zoom {zoom}: {par_zoom.get(zoom, 0)} tiles')
    union = shapely.union_all(couv)
    lon_o, lat_s, lon_e, lat_n = union.bounds
    return par_zoom, (lat_s, lon_o, lat_n, lon_e), noms


def cmd_aerodromes(a):
    cle = _theatre_cle(a.theatre)
    bases = _bases_a_traiter(a.theatre, a.bases)
    proj = _projection(a.theatre)
    nom = f'alt-{cle}-aerodromes'
    dossier = f10capture.CFG.work_dir / 'tuiles_brut' / nom
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    raison = T.manifeste_refuse(out, nom, list(ZOOMS_AERODROMES))
    if raison:
        _refus(raison)
    racine = f10capture.out_theatre(a.theatre)
    gardees = bases_gardees(bases, racine, proj)
    par_zoom, bounds, traitees = fabriquer_aerodromes(a.theatre, bases, racine, dossier, proj, gardees=gardees)
    out.mkdir(parents=True, exist_ok=True)
    T.nettoyer_provisoires(out, nom)
    fichiers = T.lister_tuiles(dossier, 'alt')
    parts = []
    for zoom in ZOOMS_AERODROMES:
        parts += T.empaqueter([f for f in fichiers if f[0] == zoom], f'alt-{cle}', out, nom, zoom, TAILLE_PART_O, provisoire=True)
    meta = {'layer': 'alt', 'theatre': cle, 'zone': 'aerodromes', 'zoom': list(ZOOMS_AERODROMES), 'format': 'png',
            'bases': traitees, 'zones': [bg['boite'] for bg in gardees]}
    T.ecrire_manifeste(out / f'{nom}.json.tmp', meta, parts, par_zoom)
    T.ecrire_config(out / f'{nom}.config.json.tmp', 'alt', T.CLES_ROUTE_PLANNER.get(cle, a.theatre), min(ZOOMS_AERODROMES),
                    max(ZOOMS_AERODROMES), bounds)
    T.publier(out, nom, list(ZOOMS_AERODROMES), parts, [f'{nom}.json', f'{nom}.config.json'])
    _log(f'{len(traitees)} airfields, {sum(par_zoom.values())} tiles, {len(parts)} part(s) under {out}')
    return 0


def cmd_zones_aerodromes(a):
    cle = _theatre_cle(a.theatre)
    bases = _bases_a_traiter(a.theatre, a.bases)
    proj = _projection(a.theatre)
    gardees = bases_gardees(bases, f10capture.out_theatre(a.theatre), proj)
    sortie = Path(a.sortie) if a.sortie else f10capture.CFG.work_dir / 'out' / 'tuiles' / f'zones-aerodromes-{cle}.geojson'
    doc = {'type': 'FeatureCollection', 'features': []}
    for bg in gardees:
        s, o, n, e = bg['boite']
        doc['features'].append({'type': 'Feature', 'properties': {'nom': bg['nom']},
                                'geometry': {'type': 'Polygon', 'coordinates': [[[o, s], [e, s], [e, n], [o, n], [o, s]]]}})
    sortie.parent.mkdir(parents=True, exist_ok=True)
    _ecrire_json(sortie, doc)
    _log(f'{len(gardees)} zones written to {sortie}')
    return 0


# ------------------------------------------------------------------ land-zones

def _flux_tuiles(parts, prefixe, ext, zoom):
    """Les tuiles du zoom `zoom` des parts `parts`, lues en flux, une a la fois : ((x, y), octets)."""
    motif = re.compile(re.escape(prefixe) + rf'/{zoom}/(\d+)/(\d+)\.' + re.escape(ext))
    for chemin in parts:
        with tarfile.open(chemin, 'r|') as tf:
            for m in tf:
                r = motif.fullmatch(m.name) if m.isfile() else None
                if r is not None:
                    yield (int(r[1]), int(r[2])), tf.extractfile(m).read()


def _passe_alt(cle, zone):
    """(dossier out/tuiles, manifeste verifie) de la passe `alt` de la zone ; refus (code 2) sinon."""
    if not re.fullmatch(r'[A-Za-z0-9_-]+', zone):
        _refus(f'zone {zone!r}: only letters, digits, _ and - are allowed')
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    return out, _manifeste_retouche(out, 'alt', cle, zone, 'pass')


def _passe_large(cle, zone):
    """(dossier out/tuiles, parts) de la passe large `alt` au zoom ZOOM_TERRE ; refus (code 2) sinon."""
    out, man = _passe_alt(cle, zone)
    if man['zoom'] != ZOOM_TERRE:
        _refus(f'pass {zone}: its target zoom is {man["zoom"]}, but {ZOOM_TERRE} is expected: capture the wide pass at zoom '
               f'{ZOOM_TERRE}')
    return out, man['parts']


def _ecrire_zones(sortie, nom, zoom, blocs):
    """Les tuiles `blocs` du zoom `zoom` en rectangles, ecrits en GeoJSON (`<nom> 1`, `<nom> 2`...) ; retourne leur nombre."""
    doc = {'type': 'FeatureCollection', 'features': []}
    for i, rect in enumerate(T.rectangles_de_blocs(blocs), 1):
        o, s, e, nord = T.boite_rectangle(zoom, *rect)
        doc['features'].append({'type': 'Feature', 'properties': {'nom': f'{nom} {i}'},
                                'geometry': {'type': 'Polygon',
                                             'coordinates': [[[o, s], [e, s], [e, nord], [o, nord], [o, s]]]}})
    sortie.parent.mkdir(parents=True, exist_ok=True)
    _ecrire_json(sortie, doc)
    return len(doc['features'])


def cmd_land_zones(a):
    cle, zone = _theatre_cle(a.theatre), a.passe
    out, parts = _passe_large(cle, zone)
    presentes, cases, eau = set(), [], False
    n = T.TILE // T.CASE_TERRE_PX
    for (x, y), data in _flux_tuiles(parts, f'alt-{cle}', T.EXTENSIONS['alt'], ZOOM_TERRE):
        presentes.add((x, y))
        terre, mouille = T.cases_terre(T.decoder_tuile(data))
        eau = eau or mouille
        cases += [(x * n + int(col), y * n + int(lig)) for lig, col in zip(*np.nonzero(terre))]
    blocs = T.blocs_terre(presentes, cases)
    if not blocs:
        _refus(f'pass {zone}: no land found')
    sortie = Path(a.sortie) if a.sortie else out / f'land-zones-{cle}.geojson'
    n_zones = _ecrire_zones(sortie, 'land', ZOOM_TERRE, blocs)
    part = round(100 * (len(presentes) - len(blocs)) / len(presentes))
    _log(f'land in {len(blocs)} of {len(presentes)} tiles of zoom {ZOOM_TERRE} ({part}% left out as open water)')
    _log(f'{n_zones} zones written to {sortie}')
    if not eau:
        _log('note: no open water found, so nothing is left out. If this area has sea, turn off ReShade and colour filters, '
             'then capture the pass again')
    return 0


# ------------------------------------------------------------------ town-zones

def cmd_town_zones(a):
    cle, zone = _theatre_cle(a.theatre), a.passe
    if not (math.isfinite(a.min_km2) and a.min_km2 > 0):
        _refus('--min-km2: a number above 0 is expected')
    out, man = _passe_alt(cle, zone)
    if man['zoom'] < ZOOM_TERRE:
        _refus(f'pass {zone}: its target zoom is {man["zoom"]}, but {ZOOM_TERRE} or more is expected')
    if man['zoom'] > ZOOM_TERRE and not man['tpz'].get(ZOOM_TERRE):
        _refus(f'pass {zone}: it has no tiles of zoom {ZOOM_TERRE}: make its tiles again with --min-zoom {ZOOM_TERRE} or lower')
    parts = man['parts']

    def tuiles():
        return _flux_tuiles(parts, f'alt-{cle}', T.EXTENSIONS['alt'], ZOOM_TERRE)

    presentes, oranges, comptes = set(), set(), {}           # premiere lecture : la couleur des villes
    for xy, data in tuiles():
        presentes.add(xy)
        codes, nombres = T.couleurs_famille(T.decoder_tuile(data))
        if len(codes):
            oranges.add(xy)
        if len(nombres) == 1 and nombres[0] == T.TILE ** 2:  # tuile d'un seul aplat : elle ne choisit pas la couleur
            continue
        for c, k in zip(codes.tolist(), nombres.tolist()):
            comptes[c] = comptes.get(c, 0) + k
    couleur = T.couleur_des_villes(comptes)
    cases = [np.empty((3, 0), np.int64)]                     # seconde lecture : les cases baties (cx, cy, pixels)
    if couleur is not None:
        n = T.TILE // T.CASE_VILLE_PX
        for (x, y), data in tuiles():
            if (x, y) in oranges:
                nombres = T.cases_ville(T.decoder_tuile(data), couleur)
                lig, col = np.nonzero(nombres)
                cases.append(np.stack([x * n + col, y * n + lig, nombres[lig, col]]))
    *cases_gardees, n_aplats = T.sans_aplats(*np.concatenate(cases, axis=1))
    etendues, n_villes, gardes, total = T.villes(*cases_gardees, a.min_km2, ZOOM_TERRE)
    if not n_villes:
        _refus(f'pass {zone}: no town of {a.min_km2:g} km2 or more found. Some maps do not draw their towns in orange (the '
               f'Mariana Islands): choose the areas yourself')
    blocs = T.boucher_trous(T.blocs_ville(etendues, presentes), presentes)
    sortie = Path(a.sortie) if a.sortie else out / f'town-zones-{cle}.geojson'
    n_zones = _ecrire_zones(sortie, 'towns', ZOOM_BLOCS_VILLES, blocs)
    _log(f'town colour {",".join(map(str, couleur))}: {n_villes} towns of {a.min_km2:g} km2 or more '
         f'({round(100 * gardes / total)}% of the built-up area)')
    if n_aplats:
        _log(f'left out: {n_aplats} plain area(s) of the town colour, too large and too even to be a town (off the map, or '
             f'bare ground)')
    _log(f'{n_zones} zones written to {sortie}')
    return 0


# ------------------------------------------------------------------ couche

def _lire_json_passe(chemin, zone, quoi):
    try:
        doc = json.loads(Path(chemin).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        _refus(f'pass {zone}: {quoi} {chemin} is missing or cannot be read ({e})')
    if not isinstance(doc, dict):
        _refus(f'pass {zone}: cannot read {quoi} {chemin} (a JSON object is expected)')
    return doc


def _entier(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _boite_valide(v):
    return isinstance(v, list) and len(v) == 4 and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                       and math.isfinite(x) for x in v)


def _ligne_reunies(noms):
    return f'same zoom, joined: {", ".join(noms)} (where they overlap, the first one is used)'


def passages_de_couche(couche, cle, out, noms):
    """(passages, membres) de la couche, du plus large au plus fin, lus aux manifestes et descriptions de `noms` sous `out`
    (regle des niveaux natifs : chaque zoom vient d'un seul passage). Les passes de meme plus haut zoom vise font un passage ;
    `membres` : les noms des passes de chacun, dans l'ordre donne. Refus (code 2) nommant la zone et la raison ; rien n'est
    ecrit."""
    out = Path(out)

    def lire(nom):
        base = f'{couche}-{cle}-{nom}'
        man = _lire_json_passe(out / f'{base}.json', nom, 'the manifest')
        cfg = _lire_json_passe(out / f'{base}.config.json', nom, 'the description')
        if man.get('layer') != couche or man.get('theatre') != cle:
            _refus(f'pass {nom}: the manifest is for layer {man.get("layer")!r} of theatre {man.get("theatre")!r} '
                   f'(expected {couche!r}, {cle!r})')
        _verifier_format(man, couche, 'pass', nom)
        zooms = man.get('zoom')
        zooms = [zooms] if _entier(zooms) else zooms
        if not isinstance(zooms, list) or not zooms or not all(_entier(v) for v in zooms):
            _refus(f'pass {nom}: unreadable zoom in the manifest ({man.get("zoom")!r})')
        tpz = man.get('tiles_per_zoom')
        try:
            tpz = {int(k): int(v) for k, v in tpz.items()}
        except (AttributeError, ValueError, TypeError):
            _refus(f'pass {nom}: unreadable tiles_per_zoom in the manifest')
        bounds = cfg.get('bounds')
        if not _boite_valide(bounds):
            _refus(f'pass {nom}: unreadable bounds in the description ({bounds!r})')
        zones = man.get('zones', [])
        if not isinstance(zones, list) or not all(_boite_valide(v) for v in zones):
            _refus(f'pass {nom}: unreadable zones in the manifest')
        return {'nom': nom, 'cibles': zooms, 'tpz': tpz, 'bounds': bounds, 'zones': zones}

    groupes = {}                                    # plus haut zoom vise -> les passes, dans l'ordre donne
    for element in noms:
        reunies = [lire(nom) for nom in element.split('+')]
        tete = reunies[0]
        for p in reunies[1:]:
            if max(p['cibles']) != max(tete['cibles']):
                _refus(f'pass {p["nom"]}: its highest target zoom {max(p["cibles"])} differs from that of {tete["nom"]} '
                       f'({max(tete["cibles"])}): passes joined by + must have the same one')
        for p in reunies:
            groupes.setdefault(max(p['cibles']), []).append(p)
    passages, membres, prec = [], [], None
    for mx, groupe in sorted(groupes.items()):
        nom = groupe[0]['nom']
        for p in groupe:
            if prec is not None and min(p['cibles']) <= prec:
                _refus(f'pass {p["nom"]}: its lowest target zoom {min(p["cibles"])} is not above level {prec} of the previous '
                       f'pass (two passes on the same level)')
        if prec is None:
            bas = []
            for p in groupe:
                avec_tuiles = [k for k, n in p['tpz'].items() if n >= 1]
                if not avec_tuiles:
                    _refus(f'pass {p["nom"]}: no tile in tiles_per_zoom')
                bas.append(min(avec_tuiles))
                if bas[-1] != bas[0]:
                    _refus(f'pass {p["nom"]}: its lowest zoom with tiles is {bas[-1]}, but {bas[0]} for {nom}: run tile again '
                           f'with the same --min-zoom')
            mn = bas[0]
        else:
            mn = prec + 1
        if mn > mx:
            _refus(f'pass {nom}: its first level with tiles ({mn}) is above its target zoom {mx}')
        for p in groupe:
            for niveau in range(mn, mx + 1):
                if p['tpz'].get(niveau, 0) < 1:
                    _refus(f'pass {p["nom"]}: level {niveau} (from {mn} to {mx}) has no tile in tiles_per_zoom')
        sud, ouest, nord, est = zip(*(p['bounds'] for p in groupe))
        passage = {'nom': nom, 'minNativeZoom': mn, 'maxNativeZoom': mx,
                   'bounds': T.arrondi_exterieur(min(sud), min(ouest), max(nord), max(est))}
        if len(groupe) == 1:
            zones = groupe[0]['zones']
        else:                                       # une passe sans zones compte pour une zone, ses bounds
            zones = [v for p in groupe for v in (p['zones'] or [p['bounds']])]
        if zones:
            passage['zones'] = [T.arrondi_exterieur(*v) for v in zones]
        passages.append(passage)
        membres.append([p['nom'] for p in groupe])
        prec = mx
    return passages, membres


def _verifier_noms_passes(elements):
    """Les elements de `--passes` : des noms de zones (joints par `+`), chacun donne une fois ; refus (code 2) sinon."""
    for element in elements:
        if not all(re.fullmatch(r'[A-Za-z0-9_-]+', nom) for nom in element.split('+')):
            _refus(f'--passes {element!r}: only letters, digits, _ and - are allowed (+ joins passes)')
    noms = [nom for element in elements for nom in element.split('+')]
    doublons = sorted({n for n in noms if noms.count(n) > 1})
    if doublons:
        _refus(f'zone given twice: {", ".join(doublons)}')


def _noms_des_tuiles(out, couche, cle, noms, mn, mx):
    """({zoom: {(x, y)}}, None) : les tuiles des niveaux `mn` a `mx`, d'apres les seuls noms dans les `.tar` des passes `noms` ;
    (None, fichier) si un `.tar` manque ou ne se lit pas ; (None, None) si un manifeste ne liste aucune part."""
    motif = re.compile(re.escape(f'{couche}-{cle}') + r'/(\d+)/(\d+)/(\d+)\.' + re.escape(T.EXTENSIONS[couche]))
    listes = [_lire_json_passe(out / f'{couche}-{cle}-{nom}.json', nom, 'the manifest').get('parts') for nom in noms]
    if not all(isinstance(liste, list) and liste for liste in listes):
        return None, None
    niveaux = {z: set() for z in range(mn, mx + 1)}
    for part in (p for liste in listes for p in liste):
        fichier = part.get('name') if isinstance(part, dict) else part
        try:
            chemin = out / fichier
            if 'bytes' in part and chemin.stat().st_size != part['bytes']:      # tronque : des tuiles sembleraient manquer
                return None, fichier
            with tarfile.open(chemin, 'r:') as tf:                              # saute les images sans les lire
                for m in tf:
                    r = motif.fullmatch(m.name) if m.isfile() else None
                    if r is not None and int(r[1]) in niveaux:
                        niveaux[int(r[1])].add((int(r[2]), int(r[3])))
        except (OSError, TypeError, tarfile.TarError):
            return None, fichier
    return niveaux, None


def _zones_sur_les_tuiles(out, couche, cle, passage, noms):
    """Refait les zones du passage d'apres les tuiles de ses passes `noms` ; la ligne a afficher apres la sienne, ou None.
    Refus (code 2) s'il ne lui reste aucune zone."""
    if 'zones' not in passage:
        return None
    nom, mn, mx = passage['nom'], passage['minNativeZoom'], passage['maxNativeZoom']
    niveaux, illisible = _noms_des_tuiles(out, couche, cle, noms, mn, mx)
    if illisible is not None:
        return f'note: {illisible} is missing or cannot be read: the areas of {nom} are not checked against the tiles'
    if niveaux is None:
        return None
    presentes = T.tuiles_completes(niveaux, mn, mx)
    refaites = [T.zones_sur_tuiles(zone, mx, presentes) for zone in passage['zones']]
    changees = sum(r != [zone] for zone, r in zip(passage['zones'], refaites))
    passage['zones'] = [zone for r in refaites for zone in r]
    if not passage['zones']:
        _refus(f'pass {nom}: none of its areas has a tile')
    return f'{changees} area(s) of {nom} fitted to the tiles that exist' if changees else None


def cmd_couche(a):
    cle = _theatre_cle(a.theatre)
    if not EDITION_RE.fullmatch(a.edition):
        _refus(f'--edition {a.edition!r}: YYYYMMDD or YYYYMMDD-<letter b to z> expected')
    _verifier_noms_passes(a.passes)
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    passages, membres = passages_de_couche(a.couche, cle, out, a.passes)
    suites = [_zones_sur_les_tuiles(out, a.couche, cle, p, noms) for p, noms in zip(passages, membres)]
    doc = {'format': 'dcs-tiles-layer-v1', 'couche': a.couche, 'theatre': cle, 'edition': a.edition,
           'ext': T.EXTENSIONS[a.couche], 'passages': passages}
    chemin = out / f'{a.couche}-{cle}.tuiles.json'
    tmp = chemin.with_name(chemin.name + '.tmp')
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, chemin)
    for p, noms, suite in zip(passages, membres, suites):
        zones = f', {len(p["zones"])} zone(s)' if 'zones' in p else ''
        _log(f'{p["nom"]}: levels {p["minNativeZoom"]} to {p["maxNativeZoom"]}, bounds {p["bounds"]}{zones}')
        if suite:
            _log(suite)
        if len(noms) > 1:
            _log(_ligne_reunies(noms))
    _log(f'{len(passages)} pass(es) written to {chemin}')
    return 0


# ------------------------------------------------------------------ pmtiles

def _tuiles_des_passages(passages, manifestes, prefixe, ext):
    """((z, x, y), octets) des niveaux de chaque passage, lus en flux dans les archives de ses passes, et elles seules ;
    `manifestes` : par passage, les (nom, manifeste) de ses passes dans l'ordre donne. Une tuile deja prise dans une passe
    d'avant du meme passage est sautee. Apres chaque passe, le compte de chaque niveau (sautees comprises) est celui de son
    manifeste, sinon refus (code 2)."""
    motif = re.compile(re.escape(prefixe) + r'/(\d+)/(\d+)/(\d+)\.' + re.escape(ext))
    total = sum(m['tpz'][z] for p, passes in zip(passages, manifestes) for _, m in passes
                for z in range(p['minNativeZoom'], p['maxNativeZoom'] + 1))
    n, t0 = 0, _horloge()
    annonce = t0
    for p, passes in zip(passages, manifestes):
        mn, mx = p['minNativeZoom'], p['maxNativeZoom']
        prises = {} if len(passes) > 1 else None             # un entier par tuile (un dict : moins lourd qu'un set)
        for nom, man in passes:
            comptes, sautees = dict.fromkeys(range(mn, mx + 1), 0), 0
            for chemin in man['parts']:
                with tarfile.open(chemin, 'r|') as tf:
                    for m in tf:
                        r = motif.fullmatch(m.name) if m.isfile() else None
                        if r is None or int(r[1]) not in comptes:
                            continue
                        z, x, y = (int(v) for v in r.groups())
                        comptes[z] += 1
                        n += 1
                        # unique par (z, x, y), y < 2^18 ; le produit disperse les bits bas, ceux que le dict regarde
                        cle = (x * 1000003 + y) * 32 + z
                        if prises is not None and cle in prises:
                            sautees += 1
                        else:
                            if prises is not None:
                                prises[cle] = None
                            yield (z, x, y), tf.extractfile(m).read()
                        maintenant = _horloge()
                        if maintenant - annonce >= 60:
                            annonce = maintenant
                            _log(f'{n} of {total} tiles, {(maintenant - t0) / 60:.0f} min')
            for z, k in comptes.items():
                if k != man['tpz'][z]:
                    _refus(f'pass {nom}: {k} tile(s) read at zoom {z}, but the manifest says {man["tpz"][z]}: make its tiles '
                           f'again')
            saut = f', {sautees} skipped (already in an earlier pass)' if sautees else ''
            _log(f'{nom}: levels {mn} to {mx}, {sum(comptes.values())} tile(s){saut}')


def cmd_pmtiles(a):
    cle, couche = _theatre_cle(a.theatre), a.couche
    _verifier_noms_passes(a.passes)
    if couche == 'sat' and a.format == 'png':
        _refus('--format png: the sat tiles are already WebP')
    if a.processus is not None and a.processus < 1:
        _refus('--processes: an integer >= 1 is expected')
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    passages, membres = passages_de_couche(couche, cle, out, a.passes)
    manifestes = [[(nom, _manifeste_retouche(out, couche, cle, nom, 'pass', listes=True)) for nom in noms] for noms in membres]
    sortie = Path(a.sortie) if a.sortie else out / f'{couche}-{cle}.pmtiles'
    convertir = archive_pmtiles.en_webp if couche == 'alt' and a.format == 'webp' else None
    besoin = sum(c.stat().st_size for passes in manifestes for _, m in passes for c in m['parts']) * (1 if convertir else 2)
    libre = _espace_libre(next(d for d in sortie.resolve().parents if d.is_dir()))
    if libre < besoin:
        _refus(f'not enough disk space for the file: {libre / 1e9:.1f} GB free, {besoin / 1e9:.1f} GB needed')
    mn, mx = passages[0]['minNativeZoom'], passages[-1]['maxNativeZoom']
    sud, ouest = (min(p['bounds'][0][i] for p in passages) for i in (0, 1))
    nord, est = (max(p['bounds'][1][i] for p in passages) for i in (0, 1))
    meta = {'name': f'{couche}-{cle}', 'format': a.format, 'type': 'baselayer', 'minzoom': str(mn), 'maxzoom': str(mx),
            'attribution': T.MENTION}
    for noms in membres:
        if len(noms) > 1:
            _log(_ligne_reunies(noms))
    tuiles = _tuiles_des_passages(passages, manifestes, f'{couche}-{cle}', T.EXTENSIONS[couche])
    n, u, taille = archive_pmtiles.ecrire(sortie, tuiles, convertir, a.processus or processus_defaut(), a.format,
                                          (ouest, sud, est, nord), mn, mx, meta)
    _log(f'{n} tiles ({u} different), zooms {mn} to {mx}, {taille / 1e6:.0f} MB written to {sortie}')
    return 0


# ------------------------------------------------------------------ retoucher

def _verifier_format(man, couche, quoi, zone):
    """Refus (code 2) d'un manifeste dont les tuiles n'ont pas l'extension de la couche ; sans `format`, il passe."""
    attendue = T.EXTENSIONS[couche]
    if man.get('format', attendue) != attendue:
        _refus(f'{quoi} {zone}: its tiles are .{man["format"]}, but .{attendue} is expected: run tile again')


def _manifeste_retouche(out, couche, cle, zone, quoi, listes=False):
    """Le manifeste `<couche>-<cle>-<zone>.json` sous `out`, ses parts verifiees (existence et taille). Refus (code 2) sinon.
    `listes` : une liste de zooms cibles (passe `aerodromes`) est acceptee."""
    doc = _lire_json_passe(Path(out) / f'{couche}-{cle}-{zone}.json', zone, f'the manifest ({quoi})')
    if doc.get('layer') != couche or doc.get('theatre') != cle:
        _refus(f'{quoi} {zone}: the manifest is for layer {doc.get("layer")!r} of theatre {doc.get("theatre")!r} '
               f'(expected {couche!r}, {cle!r})')
    _verifier_format(doc, couche, quoi, zone)
    zoom = doc.get('zoom')
    if not (_entier(zoom) or listes and isinstance(zoom, list) and zoom and all(_entier(v) for v in zoom)):
        _refus(f'{quoi} {zone}: unreadable zoom in the manifest ({doc.get("zoom")!r})')
    try:
        tpz = {int(k): int(v) for k, v in doc['tiles_per_zoom'].items()}
        parts = [(p['name'], int(p['bytes'])) for p in doc['parts']]
    except (KeyError, AttributeError, ValueError, TypeError):
        _refus(f'{quoi} {zone}: unreadable tiles_per_zoom or parts in the manifest')
    for nom, taille in parts:
        if not isinstance(nom, str) or nom != Path(nom).name:
            _refus(f'{quoi} {zone}: invalid part name ({nom!r})')
        chemin = Path(out) / nom
        if not chemin.is_file() or chemin.stat().st_size != taille:
            _refus(f'{quoi} {zone}: part {nom} is missing or does not have the size in the manifest ({taille} bytes): make it again')
    return {'zoom': doc['zoom'], 'tpz': tpz, 'parts': [Path(out) / nom for nom, _ in parts]}


def _lire_parts(parts, prefixe, ext, voulues=None):
    """Les tuiles des parts `parts`, lues en flux dans l'ordre : dict {(z, x, y): octets}. `voulues` : ensemble de (z, x, y) ;
    la lecture s'arrete des qu'elles sont toutes trouvees (None : tout lire). Retourne (tuiles, nombre de parts lues)."""
    motif = re.compile(re.escape(prefixe) + r'/(\d+)/(\d+)/(\d+)\.' + re.escape(ext))
    trouvees, lues = {}, 0
    if voulues is not None and not voulues:
        return trouvees, lues
    for chemin in parts:
        lues += 1
        with tarfile.open(chemin, 'r|') as tf:
            for m in tf:
                r = motif.fullmatch(m.name) if m.isfile() else None
                if r is None:
                    continue
                k = tuple(int(v) for v in r.groups())
                if voulues is None or k in voulues:
                    trouvees[k] = tf.extractfile(m).read()
                    if voulues is not None and len(trouvees) == len(voulues):
                        return trouvees, lues
    return trouvees, lues


def cmd_retoucher(a):
    cle, couche = _theatre_cle(a.theatre), a.couche
    for nom in (a.base, a.retouche):
        if not re.fullmatch(r'[A-Za-z0-9_-]+', nom):
            _refus(f'zone {nom!r}: only letters, digits, _ and - are allowed')
    if a.base == a.retouche:
        _refus('--base and --patch are the same zone')
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    mb = _manifeste_retouche(out, couche, cle, a.base, 'base')
    mr = _manifeste_retouche(out, couche, cle, a.retouche, 'patch')
    zmax = mb['zoom']
    if mr['zoom'] != zmax:
        _refus(f'different zooms: base {zmax}, patch {mr["zoom"]}')
    zmin = a.zoom_min if a.zoom_min is not None else zmax - 1
    if zmin > zmax:
        _refus(f'--min-zoom {zmin} is above the target zoom {zmax}')
    for niveau in range(zmin, zmax + 1):
        if mb['tpz'].get(niveau, 0) < 1:
            _refus(f'base {a.base}: level {niveau} has no tile in tiles_per_zoom')
    prefixe, ext = f'{couche}-{cle}', T.EXTENSIONS[couche]
    brutes, _ = _lire_parts(mr['parts'], prefixe, ext)
    changees = {}                                   # (x, y) du niveau zmax -> (octets, rgba)
    for (zz, x, y), data in sorted(brutes.items()):
        if zz != zmax:
            continue
        rgba = T.decoder_tuile(data)
        if (rgba[:, :, 3] == 255).all():
            changees[(x, y)] = (data, rgba)
    if not changees:
        _refus(f'patch {a.retouche}: no tile of level {zmax} is entirely opaque')
    _log(f'{len(changees)} tile(s) kept at zoom {zmax}')
    # les niveaux a refaire, et d'avance les tuiles de la base dont ils ont besoin
    niveaux = {zmax: set(changees)}
    voulues = set()
    for niveau in range(zmax - 1, zmin - 1, -1):
        niveaux[niveau] = {(x // 2, y // 2) for x, y in niveaux[niveau + 1]}
        for px, py in niveaux[niveau]:
            for dx in (0, 1):
                for dy in (0, 1):
                    f = (2 * px + dx, 2 * py + dy)
                    if f not in niveaux[niveau + 1]:
                        voulues.add((niveau + 1, *f))
    base_tuiles, n_lues = _lire_parts(mb['parts'], prefixe, ext, voulues)
    _log(f'{n_lues} of {len(mb["parts"])} part(s) of the base read')
    nom = f'{couche}-{cle}-{a.base}-{a.retouche}'
    travail = out / f'{nom}_travail'
    _supprimer_dossier(travail)
    try:
        rgbas = {(zmax, *k): v[1] for k, v in changees.items()}
        for k, (data, _) in changees.items():
            p = T.chemin_tuile(travail, zmax, k[0], k[1], couche)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        for niveau in range(zmax - 1, zmin - 1, -1):
            for px, py in sorted(niveaux[niveau]):
                filles = {}
                for dx in (0, 1):
                    for dy in (0, 1):
                        k = (niveau + 1, 2 * px + dx, 2 * py + dy)
                        if k in rgbas:
                            filles[(dx, dy)] = rgbas[k]
                        elif k in base_tuiles:
                            filles[(dx, dy)] = T.decoder_tuile(base_tuiles[k])
                        else:
                            filles[(dx, dy)] = None
                rgba = T.reduire(filles)
                if rgba is None:
                    continue
                rgbas[(niveau, px, py)] = rgba
                T.ecrire_tuile(travail, niveau, px, py, couche, rgba)
        fichiers = T.lister_tuiles(travail, couche)
        par_zoom = {}
        for zz, _, _, _ in fichiers:
            par_zoom[zz] = par_zoom.get(zz, 0) + 1
        _log('tiles per zoom: ' + ', '.join(f'z{k} {v}' for k, v in sorted(par_zoom.items())))
        T.nettoyer_provisoires(out, nom)
        parts = T.empaqueter(fichiers, prefixe, out, nom, zmax, TAILLE_PART_O, provisoire=True)
        meta = {'layer': couche, 'theatre': cle, 'zone': a.base, 'retouche': a.retouche, 'zoom': zmax, 'format': ext}
        T.ecrire_manifeste(out / f'{nom}.json.tmp', meta, parts, par_zoom)
        T.publier(out, nom, [zmax], parts, [f'{nom}.json'])
    finally:
        _supprimer_dossier(travail)
    _log(f'{len(parts)} part(s) written under {out}')
    return 0


# ------------------------------------------------------------------ main

def main(argv):
    a = analyser(argv[1:])
    return {'plan': cmd_plan, 'capture': cmd_capture, 'tuiler': cmd_tuiler, 'pack': cmd_pack, 'aerodromes': cmd_aerodromes,
            'zones-aerodromes': cmd_zones_aerodromes, 'land-zones': cmd_land_zones, 'town-zones': cmd_town_zones,
            'couche': cmd_couche, 'pmtiles': cmd_pmtiles,
            'retoucher': cmd_retoucher}[a.commande](a)


def executer(argv):
    """main + les arrets qui demandent une decision : sync/QUESTION.txt et code 3 (comme f10capture)."""
    try:
        return main(argv)
    except (f10capture.AskCdP, f10capture.ForegroundFailure, RuntimeError, OSError) as e:
        f10capture.hook_release()
        console, question = f10capture.motifs_arret(e)
        f10capture.ask(question)
        print('STOPPED:', console)
        return CODE_QUESTION


def aide_sans_configuration(argv):
    """`-h` / `--help` : l'aide s'affiche (code 0) sans lire config.json ; sinon, rien."""
    if '-h' in argv or '--help' in argv:
        analyser(config._split_option(argv)[1])


if __name__ == '__main__':
    aide_sans_configuration(sys.argv[1:])
    _argv = f10capture.init(sys.argv)
    sys.exit(executer(_argv))
