"""Tuiles XYZ de la carte F10 de DCS : capture en grille a l'echelle d'un zoom cible, reprojection, pyramide, archives.

Usage (python -I capture/f10tiles.py ...) :
  plan      <Theatre> --couche alt|sat --zoom <z> (--emprise <geojson> | --rectangle <lat_s>,<lon_o>,<lat_n>,<lon_e>) [--nom <zone>]
                -> <work_dir>/tuiles_brut/<couche>-<theatre>-z<zoom>-<zone>/grille.json (ne touche pas DCS)
  capture   <memes arguments> [--duree-max-s <s>]
                -> les images de la grille (r<ligne>_c<colonne>.png|webp, captures.jsonl) ; reprend ou elle s'est arretee
  tuiler    <memes arguments> [--zoom-min <z>] [--processus <n>]
                -> les tuiles du zoom cible, la pyramide jusqu'a --zoom-min (defaut 8), les archives sous <work_dir>/out/tuiles/
  aerodromes <Theatre> [<Base> ...]
                -> les tuiles des zooms 17 et 18 des captures de charts out/<theatre>/<Base>/, archives de `alt-<theatre>-aerodromes`
  zones-aerodromes <Theatre> [<Base> ...] [--sortie <geojson>]
                -> les zones des aerodromes (couverture des mosaiques de charts) en GeoJSON, a donner comme --emprise d'une passe
                   (defaut : <work_dir>/out/tuiles/zones-aerodromes-<theatre>.geojson ; ne touche pas DCS)
  couche    <Theatre> --couche alt|sat --edition <YYYYMMDD> --passes <zone>[+<zone> ...] [<zone> ...]
                -> <work_dir>/out/tuiles/<couche>-<theatre>.tuiles.json : la couche faite de plusieurs passes, de la plus large a la
                   plus fine ; <zone>+<zone> reunit des passes de memes zooms en un passage (ne touche pas DCS)
  retoucher <Theatre> --couche alt|sat --base <zone> --retouche <zone> [--zoom-min <z>]
                -> <work_dir>/out/tuiles/<couche>-<theatre>-<base>-<retouche> : les tuiles de la retouche qui la couvrent entierement, et les
                   niveaux du dessous refaits ; a decompresser par-dessus la base (ne touche pas DCS)
Option : --config <chemin> (sinon variable DCS_CHARTS_CONFIG, sinon capture/config.json ; voir config.example.json)

Codes de sortie : 0 fait (ou arret propre `--duree-max-s`), 2 arguments ou grille refuses, 3 arret qui demande une decision
(sync/QUESTION.txt : etalonnage refuse, mode de la carte, disque, premier plan perdu, crochet muet), 4 `tuiler` sur une grille
incomplete.

La camera, l'ecran et l'etalonnage sont ceux de f10capture.py (importe, non modifie) ; la geometrie, la reprojection, la
pyramide et les archives sont dans render/tiles.py. Le mode de la carte (Alt ou Sat) est pose a la main avant la nuit : l'outil
le verifie, sur une image prise a l'altitude du zoom 15 en un point de terre fixe, et ne le change jamais.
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
import numpy as np
from PIL import Image

from render import geo, georef
from render import tiles as T

RECOUVREMENT_PX = 32            # recouvrement de chaque cote d'une case (pas l'OVERLAP de f10capture)
PAS_ETALONNAGE_PX = 300         # pas de l'etalonnage, en pixels a l'echelle prevue (f10capture.CALIB_STEP_M vaut 200 m, fixe)
ESSAIS_ETALONNAGE = 5           # aerodromes essayes quand l'image de l'etalonnage est illisible
WEBP_CAPTURE = {'lossless': True, 'quality': 0, 'method': 0}   # image Sat sans perte, la plus rapide (<= 0,5 s pour 3 350 x 1 404 px)
ESTIM_IMAGE_O = {'alt': 3 * 10 ** 6, 'sat': 6 * 10 ** 6}   # taille d'une image avant la premiere
RESERVE_DISQUE_O = 10 * 10 ** 9
CONTROLE_DISQUE_CASES = 200
ZOOM_MIN_DEFAUT = 8
ZOOMS = (8, 18)
ZOOMS_AERODROMES = (17, 18)
TAILLE_PART_O = T.TAILLE_PART_DEFAUT
CODE_ARGUMENTS, CODE_QUESTION, CODE_INCOMPLET = 2, 3, 4
POINTS_CONTROLE_MODE = {'syria': 'HMed16'}     # cle du theatre -> aerodrome du jeu dont le coin nord-ouest de la zone d'etalonnage sert au mode
ZOOM_CONTROLE_MODE = 15                        # le mode se lit toujours a l'altitude de ce zoom, quel que soit le zoom de la passe
CONTROLE_MODE_LECTURES = 7                     # lectures du mode au plus (la premiere comprise) : les textures du sol de la Sat peuvent tarder
CONTROLE_MODE_ATTENTE_S = 10.0                 # secondes entre deux lectures du mode, sur une image neuve et sans bouger la camera
DECALAGE_CONTROLE_MODE_M = 2000.0              # la camera quitte le point de controle (de ce decalage vers le nord) avant d'y prendre l'image
EDITION_RE = re.compile(r'[0-9]{8}(-[b-z])?')

TIMEOUT_RELANCE_S = 30.0        # plafond de la relance d'une case non stable
DIAG_ECART_S = 1.0              # ecart entre les deux images de diagnostic d'une case qui reste non stable
CALME_S = 3.0                   # secondes d'ecran immobile apres la commande : case uniforme prise telle quelle
_horloge = time.monotonic       # remplacee par les tests


def _espace_libre(chemin):
    return shutil.disk_usage(chemin).free


def _log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------ les arguments

def _parser():
    p = argparse.ArgumentParser(prog='f10tiles.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='commande', required=True)

    def zone(sp):
        sp.add_argument('theatre')
        sp.add_argument('--couche', required=True, choices=('alt', 'sat'))
        sp.add_argument('--zoom', required=True, type=int)
        g = sp.add_mutually_exclusive_group(required=True)
        g.add_argument('--emprise', help='fichier GeoJSON (Feature ou Polygon, lon/lat), tel quel')
        g.add_argument('--rectangle', help='lat_s,lon_o,lat_n,lon_e')
        sp.add_argument('--nom', help='nom de la zone (defaut : theatre pour --emprise, rect pour --rectangle)')

    zone(sub.add_parser('plan'))
    sp = sub.add_parser('capture')
    zone(sp)
    sp.add_argument('--duree-max-s', type=float, default=None)
    sp.add_argument('--attente-s', type=float, default=0.0)
    sp = sub.add_parser('tuiler')
    zone(sp)
    sp.add_argument('--zoom-min', type=int, default=None)
    sp.add_argument('--processus', type=int, default=None)
    sp = sub.add_parser('aerodromes')
    sp.add_argument('theatre')
    sp.add_argument('bases', nargs='*')
    sp = sub.add_parser('zones-aerodromes')
    sp.add_argument('theatre')
    sp.add_argument('bases', nargs='*')
    sp.add_argument('--sortie', default=None, help='fichier GeoJSON a ecrire')
    sp = sub.add_parser('couche')
    sp.add_argument('theatre')
    sp.add_argument('--couche', required=True, choices=('alt', 'sat'))
    sp.add_argument('--edition', required=True)
    sp.add_argument('--passes', required=True, nargs='+', help='noms de zone des passes ; <zone>+<zone> : un seul passage')
    sp = sub.add_parser('retoucher')
    sp.add_argument('theatre')
    sp.add_argument('--couche', required=True, choices=('alt', 'sat'))
    sp.add_argument('--base', required=True)
    sp.add_argument('--retouche', required=True)
    sp.add_argument('--zoom-min', type=int, default=None)
    return p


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
    print(f'ARRET : {msg}', file=sys.stderr)
    raise SystemExit(CODE_ARGUMENTS)


def _theatre_cle(theatre):
    return theatre.replace(' ', '').lower()


def _lire_rectangle(texte):
    try:
        v = [float(s) for s in texte.split(',')]
    except ValueError:
        _refus(f'--rectangle {texte!r} : quatre nombres attendus (lat_s,lon_o,lat_n,lon_e)')
    if len(v) != 4 or not all(math.isfinite(x) for x in v):
        _refus(f'--rectangle {texte!r} : quatre nombres attendus (lat_s,lon_o,lat_n,lon_e)')
    return v


class Zone:
    """Les arguments d'une passe, resolus : emprise, theatre, dossier de la passe."""

    def __init__(self, a):
        if not ZOOMS[0] <= a.zoom <= ZOOMS[1]:
            _refus(f'--zoom {a.zoom} hors de {ZOOMS[0]} a {ZOOMS[1]}')
        self.theatre, self.cle = a.theatre, _theatre_cle(a.theatre)
        self.couche, self.zoom = a.couche, a.zoom
        if a.nom is not None and not re.fullmatch(r'[A-Za-z0-9_-]+', a.nom):
            _refus(f'--nom {a.nom!r} : [A-Za-z0-9_-]+ attendu')
        self.nom = a.nom or ('theatre' if a.emprise else 'rect')
        if a.emprise:
            p = Path(a.emprise)
            if not p.is_file():
                _refus(f'emprise introuvable : {p}')
            try:
                self.emprise, sha = T.charger_emprise(p)
                self.zones = T.zones_emprise(p)
            except (ValueError, KeyError, TypeError) as e:
                _refus(f'emprise illisible : {p} ({e})')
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
        _refus('aucune case : l\'emprise est vide')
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
            _refus(f'{p} illisible : grille refusee, a ne pas reecrire')
        diff = [k for k in ARGS_GRILLE + ('usable_px', 'overlap_px') if ex.get(k) != voulue[k]]
        if len(ex.get('cases', [])) != len(voulue['cases']):
            diff.append('cases')
        if diff:
            _refus(f'la grille existante {p} differe des arguments ({", ".join(diff)}) : autre passe, ou supprimer le dossier '
                   f'pour recommencer')
        return ex
    z.dossier.mkdir(parents=True, exist_ok=True)
    _ecrire_json(p, voulue)
    return voulue


def grille_existante(z):
    """grille.json d'une passe deja planifiee, pour `tuiler` : refus (code 2) s'il manque ou si ses arguments (theatre, couche,
    zoom, zone, emprise) different de ceux de la commande. Rien n'est recalcule : la taille de l'ecran n'intervient pas."""
    p = z.dossier / 'grille.json'
    if not p.is_file():
        _refus(f'{p} introuvable : lancer d\'abord plan ou capture avec les memes arguments')
    try:
        ex = json.loads(p.read_text(encoding='utf-8'))
    except ValueError:
        _refus(f'{p} illisible : grille refusee')
    voulu = {'theatre': z.cle, 'layer': z.couche, 'zoom': z.zoom, 'zone': z.nom, 'extent': z.id_emprise}
    diff = [k for k in ARGS_PASSE if ex.get(k) != voulu[k]]
    if diff:
        _refus(f'la grille {p} differe des arguments ({", ".join(diff)}) : autre passe')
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
    _log(f'passe : {z.dossier}')
    _log(f'theatre {z.cle}, couche {z.couche}, zoom {z.zoom}, zone {z.nom}')
    _log(f'echelle de capture : {z.mpp:.5f} m/px (tuiles du zoom {z.zoom} a la latitude {z.lat_max:.4f}, la plus haute de l\'emprise)')
    _log(f'altitude commandee : {alt:.1f} m (hauteur vraie {T.hauteur_vraie(alt):.1f} m)')
    _log(f'grille : {g["rows"]} lignes x {g["cols"]} colonnes, empreinte {fh:.0f} x {fw:.0f} m, pas {sth:.0f} x {stw:.0f} m')
    _log(f'images : {n}')
    _log(f'tuiles du zoom {z.zoom} : {n_tuiles}')
    _log(f'place disque estimee : {est / 1e9:.1f} Go ({ESTIM_IMAGE_O[z.couche] / 1e6:.0f} Mo par image)')
    return 0


# ------------------------------------------------------------------ capture

def _nom_image(z, c):
    return z.dossier / T.nom_image(z.couche, c['row'], c['col'])


def _ecrire_image(img, chemin, couche):
    """Image enregistree dans un fichier temporaire puis renommee : un fichier present est complet."""
    tmp = chemin.with_name(chemin.name + '.tmp')
    im = Image.fromarray(img)
    if couche == 'alt':
        im.save(tmp, format='PNG')
    else:
        im.save(tmp, format='WEBP', **WEBP_CAPTURE)      # sans perte, le reglage le plus rapide
    os.replace(tmp, chemin)


def _aerodromes_par_distance(theatre, x, zc):
    """[(nom, x, z)] des aerodromes du theatre (le jeu), du plus proche de (x, zc) au plus lointain ; AskCdP s'il n'y en a aucun."""
    from render import dcsdata
    airports = sorted(dcsdata.load_terrain(theatre).airports.values(),
                      key=lambda ap: math.hypot(ap.position.x - x, ap.position.y - zc))
    if not airports:
        raise f10capture.AskCdP(f'ARRET : aucun aerodrome du jeu pour {theatre}')
    return [(ap.name, float(ap.position.x), float(ap.position.y)) for ap in airports]


def _terrain_aerodrome_proche(theatre, x, zc):
    """(nom, x, z) de l'aerodrome du theatre (le jeu) le plus proche de (x, zc)."""
    return _aerodromes_par_distance(theatre, x, zc)[0]


def _illisible(e):
    """L'etalonnage a echoue parce que l'image est illisible (desert uni, mer) : aucun deplacement mesure, ou quatre mesures qui ne
    s'accordent pas. `calibrate` ne distingue « aucun deplacement » d'une image non stable que par son message."""
    if e.result is None:
        return str(e).startswith('aucun deplacement mesure')
    return e.result.get('max_spread_rel', 0.0) > f10capture.CALIB_SPREAD_MAX


def _verifier_disque(z, restantes):
    """La place libre du disque de work_dir doit couvrir le reste (taille moyenne des images deja faites, a defaut 3 Mo pour
    alt et 6 Mo pour sat) plus 10 Go ; sinon arret (QUESTION)."""
    tailles = [p.stat().st_size for p in z.dossier.glob('r*_c*.*') if p.suffix in ('.png', '.webp')]
    moy = sum(tailles) / len(tailles) if tailles else ESTIM_IMAGE_O[z.couche]
    besoin = restantes * moy + RESERVE_DISQUE_O
    libre = _espace_libre(f10capture.CFG.work_dir)
    if libre < besoin:
        raise f10capture.AskCdP(f'Place disque insuffisante : libre {libre / 1e9:.1f} Go < {besoin / 1e9:.1f} Go '
                                f'({restantes} images a {moy / 1e6:.1f} Mo + {RESERVE_DISQUE_O / 1e9:.0f} Go)')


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
    raise f10capture.AskCdP(f'ARRET : le point de controle du mode {nom} est absent des donnees du jeu pour {theatre}')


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
        raise f10capture.AskCdP(f'Mode de la carte illisible : image non stable au point de controle ({pt["airfield"]}) apres '
                                f'{delai:.1f} s ; verifier la carte F10 et relancer')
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
                _log(f'mode : {z.couche} a la lecture {n}/{L}')
            break
        if n < L:
            _log(f'mode : lecture {n}/{L} : {mode} (aplat {aplat:.3f}) au lieu de {z.couche}')
            nom_l = f'mode_lecture_{n}.png'
            img_mode.replace(odir / nom_l)
            essais.append({'mode': mode, 'aplat': aplat, 'saturation': sat, 'image': nom_l})
            f10capture.time.sleep(CONTROLE_MODE_ATTENTE_S)
            f10capture.save_png(f10capture.crop(f10capture.grab()), img_mode)
            continue
        raise f10capture.AskCdP(
            f'Mode de la carte : {mode} (aplat {aplat:.3f}, saturation {sat:.1f}) au lieu de {z.couche}'
            f' ({L} lectures sur {(L - 1) * CONTROLE_MODE_ATTENTE_S:.0f} s) : '
            f'poser le mode {z.couche.upper()} dans la F10 puis relancer (l\'outil ne change jamais le mode) ; '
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
                cal = f10capture.calibrate(zone, alt, pred, dossier, f'{nom} (tuiles)')
                break
            except f10capture.CalibrationFailed as e:
                if not _illisible(e):
                    raise f10capture.AskCdP(str(e))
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
        _log(f'diagnostic : {d / (nom + ".json")}')
    except Exception as e:
        _log(f'diagnostic impossible : {e}')


def cmd_capture(a):
    attente = a.attente_s
    if not attente >= 0:
        _refus('--attente-s doit etre un nombre >= 0')
    z = Zone(a)
    g = assurer_grille(z)
    cases = T.ordre_serpentin(g['cases'])
    total = len(cases)
    for tmp in z.dossier.glob('*.tmp'):
        tmp.unlink()
    restantes = [c for c in cases if not _nom_image(z, c).is_file()]
    t0 = _horloge()
    limite = a.duree_max_s
    if not restantes:
        _log(f'COMPLET {total}/{total}')
        return 0
    try:
        _verifier_disque(z, len(restantes))
        cal = _etalonner(z, g)
        g['calibrations'].append(cal)
        _ecrire_json(z.dossier / 'grille.json', g)
        mpp = cal['mpp']
        _log(f'etalonnage : {mpp:.5f} m/px (prevu {cal["mpp_predicted"]:.5f}), mode {cal["mode"]}, aerodrome {cal["airfield"]}')
        alt = g['commanded_alt_m']
        durees, faites_ici, non_stables, inchangees = [], 0, 0, 0
        ecarts = []                                  # (ecart, ligne, colonne) de chaque case attendue dans cette execution
        for c in restantes:
            if limite is not None:
                moy = sum(durees) / len(durees) if durees else f10capture.EST_PER_CAPTURE_S
                if _horloge() - t0 + moy > limite:
                    break
            if faites_ici and faites_ici % CONTROLE_DISQUE_CASES == 0:
                _verifier_disque(z, len(restantes) - faites_ici)
            tt = _horloge()
            f10capture.set_status(f'CAPTURE tuiles {z.dossier.name} {total - len(restantes) + faites_ici + 1}/{total}')
            img, delai, n, ok, cmd = f10capture.move_and_stabilize(c['x'], c['z'], alt, calme_s=CALME_S)
            relance = False
            if not ok:
                _log(f'r{c["row"]}_c{c["col"]} non stable apres {delai:.1f} s : relance (plafond {TIMEOUT_RELANCE_S:.0f} s)')
                premier_delai = delai
                img, delai, n, ok, cmd = f10capture.move_and_stabilize(c['x'], c['z'], alt, calme_s=CALME_S,
                                                                       timeout_s=TIMEOUT_RELANCE_S)
                relance = ok
                if ok:
                    _log(f'r{c["row"]}_c{c["col"]} stable a la relance apres {delai:.1f} s')
            if not ok:
                non_stables += 1
                _log(f'r{c["row"]}_c{c["col"]} NON STABLE apres {delai:.1f} s : image non enregistree (reprise a la prochaine execution)')
                _diagnostic(z, c, alt, premier_delai, delai)
                durees.append(_horloge() - tt)          # son temps compte dans l'estimation qui protege --duree-max-s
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
                _log(f'r{c["row"]}_c{c["col"]} attente {attente:g} s : ecart {ecart * 100:.3f} %')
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
    finally:
        f10capture.hook_release()
    faites = sum(1 for c in cases if _nom_image(z, c).is_file())
    _log(f'inchangees {inchangees}')
    if ecarts:
        pire = max(ecarts)
        _log(f'attente : {len(ecarts)} case(s), ecart moyen {sum(e[0] for e in ecarts) / len(ecarts) * 100:.3f} %, '
             f'maximal {pire[0] * 100:.3f} % (r{pire[1]}_c{pire[2]})')
    if faites < total:
        _log(f'INCOMPLET {faites}/{total}')
    else:
        _log(f'COMPLET {total}/{total}')
    return 0


# ------------------------------------------------------------------ tuiler

OCTETS_TUILE_O = {'alt': 50000, 'sat': 20000}      # poids d'une tuile pour l'estimation du disque de `tuiler`


def _verifier_disque_tuiler(z, n_tuiles):
    """Avant `tuiler` : la place libre du disque de work_dir doit couvrir (tuiles du zoom cible x 4/3 x poids d'une tuile) x 2
    plus 10 Go ; sinon arret (QUESTION), rien d'efface."""
    besoin = n_tuiles * 4 / 3 * OCTETS_TUILE_O[z.couche] * 2 + RESERVE_DISQUE_O
    libre = _espace_libre(f10capture.CFG.work_dir)
    if libre < besoin:
        raise f10capture.AskCdP(f'Place disque insuffisante pour tuiler : libre {libre / 1e9:.1f} Go < {besoin / 1e9:.1f} Go '
                                f'({n_tuiles} tuiles au zoom {z.zoom}, pyramide, deux fois, plus {RESERVE_DISQUE_O / 1e9:.0f} Go) ; '
                                f'rien n\'a ete efface')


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


def cmd_tuiler(a):
    z = Zone(a)
    zoom_min = a.zoom_min if a.zoom_min is not None else min(ZOOM_MIN_DEFAUT, z.zoom)
    if not 0 <= zoom_min <= z.zoom:
        _refus(f'--zoom-min {zoom_min} hors de 0 a {z.zoom}')
    if a.processus is not None and a.processus < 1:
        _refus('--processus : un entier >= 1')
    g = grille_existante(z)
    captures = T.lire_captures(z.dossier)
    sources, absentes = T.sources_de_grille(g, captures, z.dossier)
    total = len(g['cases'])
    if absentes:
        _log(f'INCOMPLET {total - len(absentes)}/{total}')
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
    for d in (dossier, tmp):
        _supprimer_dossier(d)
    out.mkdir(parents=True, exist_ok=True)
    T.nettoyer_provisoires(out, z.nom_sortie)
    _log(f'{len(base)} tuiles au zoom {z.zoom}, {total} images, pyramide jusqu\'au zoom {zoom_min}, {n_proc} processus')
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
        _log(f'phase {k + 1} : zoom {zb} -> {zb - niveaux}, {len(taches)} blocs')
        for r in _executer_blocs(taches, ctx_spec, n_proc, local):
            for key in stats:
                stats[key] += r[key]
        if zb - niveaux > zoom_min:
            zh = zb - niveaux
            tuiles_phase = sorted((int(p.parent.name), int(p.stem)) for p in (tmp / str(zh)).glob('*/*.npy')) if (tmp / str(zh)).is_dir() else []
    _supprimer_dossier(tmp)
    fichiers = T.lister_tuiles(dossier, z.couche)
    par_zoom = {}
    for zz, _, _, _ in fichiers:
        par_zoom[zz] = par_zoom.get(zz, 0) + 1
    _log('tuiles par zoom : ' + ', '.join(f'z{k} {v}' for k, v in sorted(par_zoom.items())))
    parts = T.empaqueter(fichiers, f'{z.couche}-{z.cle}', out, z.nom_sortie, z.zoom, TAILLE_PART_O, provisoire=True)
    lon_o, lat_s, lon_e, lat_n = z.emprise.bounds
    meta = {'layer': z.couche, 'theatre': z.cle, 'zone': z.nom, 'zoom': z.zoom, 'format': T.EXTENSIONS[z.couche]}
    if z.zones:
        meta['zones'] = z.zones
    T.ecrire_manifeste(out / f'{z.nom_sortie}.json.tmp', meta, parts, par_zoom)
    T.ecrire_config(out / f'{z.nom_sortie}.config.json.tmp', z.couche, T.CLES_ROUTE_PLANNER.get(z.cle, z.theatre),
                    min(par_zoom), max(par_zoom), (lat_s, lon_o, lat_n, lon_e))
    T.publier(out, z.nom_sortie, [z.zoom], parts, [f'{z.nom_sortie}.json', f'{z.nom_sortie}.config.json'])   # tout est ecrit : on remplace
    dt = time.perf_counter() - t0
    if stats['rendues']:
        _log(f'temps par tuile et par coeur : reprojection {stats["ms_rendu"] / stats["rendues"]:.1f} ms '
             f'(lecture des images comprise), codage {stats["ms_codage"] / max(1, len(fichiers)):.1f} ms, '
             f'reduction de la pyramide {stats["ms_reduction"] / max(1, len(fichiers)):.1f} ms par tuile ecrite')
    _log(f'{len(fichiers)} tuiles, {len(parts)} part(s) sous {out}, {dt:.0f} s ({stats["octets"] / 1e6:.0f} Mo de tuiles)')
    return 0


# ------------------------------------------------------------------ aerodromes

def _bases_a_traiter(theatre, noms):
    racine = f10capture.out_theatre(theatre)
    if not racine.is_dir():
        _refus(f'dossier introuvable : {racine}')
    if noms:
        for n in noms:
            if not (racine / n / 'base.json').is_file():
                _refus(f'base introuvable : {racine / n}')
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
            log(f'{b} : mosaic.png absente, ignoree')
            continue
        with Image.open(mos) as im:
            T.verifier_taille_source(mos, im.size)
            if im.size != (g.width, g.height):
                log(f'{b} : mosaique {im.size[0]}x{im.size[1]} differente de base.json {g.width}x{g.height}, ignoree')
                continue
        couv = _couverture_lonlat(g, proj)
        lon_o, lat_s, lon_e, lat_n = couv.bounds
        gardees.append({'nom': b, 'g': g, 'mosaique': mos, 'couverture': couv,
                        'boite': [float(lat_s), float(lon_o), float(lat_n), float(lon_e)]})
    if not gardees:
        _refus('aucune base a traiter (base.json et mosaic.png)')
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
        log(f'zoom {zoom} : {par_zoom.get(zoom, 0)} tuiles')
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
    _log(f'{len(traitees)} bases, {sum(par_zoom.values())} tuiles, {len(parts)} part(s) sous {out}')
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
    _log(f'{len(gardees)} zones sous {sortie}')
    return 0


# ------------------------------------------------------------------ couche

def _lire_json_passe(chemin, zone, quoi):
    try:
        doc = json.loads(Path(chemin).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        _refus(f'passe {zone} : {quoi} {chemin} absent ou illisible ({e})')
    if not isinstance(doc, dict):
        _refus(f'passe {zone} : {quoi} {chemin} illisible (un objet JSON est attendu)')
    return doc


def _entier(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _boite_valide(v):
    return isinstance(v, list) and len(v) == 4 and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                       and math.isfinite(x) for x in v)


def _reunir(passes):
    """Un element de `--passes` : la passe seule telle quelle, ou les passes reunies par `+` en une seule, au nom de la premiere."""
    if len(passes) == 1:
        return passes[0]
    tete = passes[0]
    for p in passes[1:]:
        if sorted(p['cibles']) != sorted(tete['cibles']):
            _refus(f'passe {p["nom"]} : zooms cibles {sorted(p["cibles"])} differents de ceux de {tete["nom"]} '
                   f'({sorted(tete["cibles"])}) : deux passes reunies ont les memes')
    for p in passes:
        if not p['zones']:
            _refus(f'passe {p["nom"]} : sans zones, elle ne peut pas etre reunie')
    niveaux = set().union(*(p['tpz'] for p in passes))
    sud, ouest, nord, est = zip(*(p['bounds'] for p in passes))
    return {'nom': tete['nom'], 'cibles': tete['cibles'], 'tpz': {z: min(p['tpz'].get(z, 0) for p in passes) for z in niveaux},
            'bounds': [min(sud), min(ouest), max(nord), max(est)], 'zones': [v for p in passes for v in p['zones']]}


def passages_de_couche(couche, cle, out, noms):
    """Les passages de la couche, du plus large au plus fin, lus aux manifestes et descriptions de `noms` sous `out` (regle des
    niveaux natifs : chaque zoom vient d'une seule passe). Refus (code 2) nommant la zone et la raison ; rien n'est ecrit."""
    out = Path(out)

    def lire(nom):
        base = f'{couche}-{cle}-{nom}'
        man = _lire_json_passe(out / f'{base}.json', nom, 'le manifeste')
        cfg = _lire_json_passe(out / f'{base}.config.json', nom, 'la description')
        if man.get('layer') != couche or man.get('theatre') != cle:
            _refus(f'passe {nom} : le manifeste est de la couche {man.get("layer")!r} du theatre {man.get("theatre")!r} '
                   f'(attendu {couche!r}, {cle!r})')
        zooms = man.get('zoom')
        zooms = [zooms] if _entier(zooms) else zooms
        if not isinstance(zooms, list) or not zooms or not all(_entier(v) for v in zooms):
            _refus(f'passe {nom} : zoom du manifeste illisible ({man.get("zoom")!r})')
        tpz = man.get('tiles_per_zoom')
        try:
            tpz = {int(k): int(v) for k, v in tpz.items()}
        except (AttributeError, ValueError, TypeError):
            _refus(f'passe {nom} : tiles_per_zoom du manifeste illisible')
        bounds = cfg.get('bounds')
        if not _boite_valide(bounds):
            _refus(f'passe {nom} : bounds de la description illisible ({bounds!r})')
        zones = man.get('zones', [])
        if not isinstance(zones, list) or not all(_boite_valide(v) for v in zones):
            _refus(f'passe {nom} : zones du manifeste illisibles')
        return {'nom': nom, 'cibles': zooms, 'tpz': tpz, 'bounds': bounds, 'zones': zones}

    passes = [_reunir([lire(nom) for nom in element.split('+')]) for element in noms]
    passes.sort(key=lambda p: min(p['cibles']))
    passages, prec = [], None
    for p in passes:
        nom, mx = p['nom'], max(p['cibles'])
        if prec is not None and min(p['cibles']) <= prec:
            _refus(f'passe {nom} : son plus petit zoom cible {min(p["cibles"])} ne depasse pas le niveau {prec} de la passe '
                   f'precedente (deux passes sur un meme niveau)')
        avec_tuiles = sorted(k for k, n in p['tpz'].items() if n >= 1)
        if prec is None:
            if not avec_tuiles:
                _refus(f'passe {nom} : aucune tuile dans tiles_per_zoom')
            mn = avec_tuiles[0]
        else:
            mn = prec + 1
        if mn > mx:
            _refus(f'passe {nom} : son premier niveau avec des tuiles ({mn}) depasse son zoom cible {mx}')
        for niveau in range(mn, mx + 1):
            if p['tpz'].get(niveau, 0) < 1:
                _refus(f'passe {nom} : le niveau {niveau} (de {mn} a {mx}) n\'a aucune tuile dans tiles_per_zoom')
        passage = {'nom': nom, 'minNativeZoom': mn, 'maxNativeZoom': mx, 'bounds': T.arrondi_exterieur(*p['bounds'])}
        if p['zones']:
            passage['zones'] = [T.arrondi_exterieur(*v) for v in p['zones']]
        passages.append(passage)
        prec = mx
    return passages


def cmd_couche(a):
    cle = _theatre_cle(a.theatre)
    if not EDITION_RE.fullmatch(a.edition):
        _refus(f'--edition {a.edition!r} : AAAAMMJJ ou AAAAMMJJ-<lettre b a z> attendu')
    for element in a.passes:
        if not all(re.fullmatch(r'[A-Za-z0-9_-]+', nom) for nom in element.split('+')):
            _refus(f'--passes {element!r} : [A-Za-z0-9_-]+ attendu')
    noms = [nom for element in a.passes for nom in element.split('+')]
    doublons = sorted({n for n in noms if noms.count(n) > 1})
    if doublons:
        _refus(f'zone donnee deux fois : {", ".join(doublons)}')
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    passages = passages_de_couche(a.couche, cle, out, a.passes)
    doc = {'format': 'dcs-tiles-layer-v1', 'couche': a.couche, 'theatre': cle, 'edition': a.edition,
           'ext': T.EXTENSIONS[a.couche], 'passages': passages}
    chemin = out / f'{a.couche}-{cle}.tuiles.json'
    tmp = chemin.with_name(chemin.name + '.tmp')
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, chemin)
    for p in passages:
        zones = f', {len(p["zones"])} zone(s)' if 'zones' in p else ''
        _log(f'{p["nom"]} : niveaux {p["minNativeZoom"]} a {p["maxNativeZoom"]}, bounds {p["bounds"]}{zones}')
    _log(f'{len(passages)} passage(s) sous {chemin}')
    return 0


# ------------------------------------------------------------------ retoucher

def _manifeste_retouche(out, couche, cle, zone, quoi):
    """Le manifeste `<couche>-<cle>-<zone>.json` sous `out`, ses parts verifiees (existence et taille). Refus (code 2) sinon."""
    doc = _lire_json_passe(Path(out) / f'{couche}-{cle}-{zone}.json', zone, f'le manifeste ({quoi})')
    if doc.get('layer') != couche or doc.get('theatre') != cle:
        _refus(f'{quoi} {zone} : le manifeste est de la couche {doc.get("layer")!r} du theatre {doc.get("theatre")!r} '
               f'(attendu {couche!r}, {cle!r})')
    if not _entier(doc.get('zoom')):
        _refus(f'{quoi} {zone} : zoom du manifeste illisible ({doc.get("zoom")!r})')
    try:
        tpz = {int(k): int(v) for k, v in doc['tiles_per_zoom'].items()}
        parts = [(p['name'], int(p['bytes'])) for p in doc['parts']]
    except (KeyError, AttributeError, ValueError, TypeError):
        _refus(f'{quoi} {zone} : tiles_per_zoom ou parts du manifeste illisibles')
    for nom, taille in parts:
        if not isinstance(nom, str) or nom != Path(nom).name:
            _refus(f'{quoi} {zone} : nom de part illisible ({nom!r})')
        chemin = Path(out) / nom
        if not chemin.is_file() or chemin.stat().st_size != taille:
            _refus(f'{quoi} {zone} : la part {nom} manque ou n\'a pas la taille du manifeste ({taille} octets)')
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
            _refus(f'zone {nom!r} : [A-Za-z0-9_-]+ attendu')
    if a.base == a.retouche:
        _refus('--base et --retouche sont la meme zone')
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    mb = _manifeste_retouche(out, couche, cle, a.base, 'base')
    mr = _manifeste_retouche(out, couche, cle, a.retouche, 'retouche')
    zmax = mb['zoom']
    if mr['zoom'] != zmax:
        _refus(f'zoom different : base {zmax}, retouche {mr["zoom"]}')
    zmin = a.zoom_min if a.zoom_min is not None else zmax - 1
    if zmin > zmax:
        _refus(f'--zoom-min {zmin} depasse le zoom cible {zmax}')
    for niveau in range(zmin, zmax + 1):
        if mb['tpz'].get(niveau, 0) < 1:
            _refus(f'base {a.base} : le niveau {niveau} n\'a aucune tuile dans tiles_per_zoom')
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
        _refus(f'retouche {a.retouche} : aucune tuile du niveau {zmax} n\'est entierement opaque')
    _log(f'{len(changees)} tuile(s) retenue(s) au zoom {zmax}')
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
    _log(f'{n_lues} part(s) de la base lue(s) sur {len(mb["parts"])}')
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
        _log('tuiles par zoom : ' + ', '.join(f'z{k} {v}' for k, v in sorted(par_zoom.items())))
        T.nettoyer_provisoires(out, nom)
        parts = T.empaqueter(fichiers, prefixe, out, nom, zmax, TAILLE_PART_O, provisoire=True)
        meta = {'layer': couche, 'theatre': cle, 'zone': a.base, 'retouche': a.retouche, 'zoom': zmax, 'format': ext}
        T.ecrire_manifeste(out / f'{nom}.json.tmp', meta, parts, par_zoom)
        T.publier(out, nom, [zmax], parts, [f'{nom}.json'])
    finally:
        _supprimer_dossier(travail)
    _log(f'{len(parts)} part(s) ecrite(s) sous {out}')
    return 0


# ------------------------------------------------------------------ main

def main(argv):
    a = _parser().parse_args(_recoller_rectangle(argv[1:]))
    return {'plan': cmd_plan, 'capture': cmd_capture, 'tuiler': cmd_tuiler, 'aerodromes': cmd_aerodromes,
            'zones-aerodromes': cmd_zones_aerodromes, 'couche': cmd_couche,
            'retoucher': cmd_retoucher}[a.commande](a)


def executer(argv):
    """main + les arrets qui demandent une decision : sync/QUESTION.txt et code 3 (comme f10capture)."""
    try:
        return main(argv)
    except (f10capture.AskCdP, f10capture.ForegroundFailure, RuntimeError, OSError) as e:
        f10capture.hook_release()
        f10capture.ask(f'{type(e).__name__}: {e}')
        print('QUESTION ecrite :', e)
        return CODE_QUESTION


if __name__ == '__main__':
    _argv = f10capture.init(sys.argv)
    sys.exit(executer(_argv))
