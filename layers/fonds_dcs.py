#!/usr/bin/env python3
"""Fabrique l'edition `couches-dcs-v1.4` des couches d'un theatre (couches DCS neutres, WGS84).

  python3 -I layers/fonds_dcs.py --theatre <nom DCS> --sup5 <nom>.sup5 --gn4 <nom>.gn4 --towns <towns.lua>
        --tuiles <dossier qui contient <tuiles du theatre>/13/...> --sortie <dossier de l'edition, par ex. <cle>-<AAAAMMJJ>/>
        [--jeu <render/data/game/<nom>.json>] [--geo <racine du depot>]

Les theatres connus et ce qui est propre a chacun sont dans layers/theatres.py.

Le manifeste cite le commit du depot qui porte `layers/` (`git rev-parse HEAD`) : un arbre modifie sous `layers/` ou sur le
releve du jeu (`render/data/game/<nom>.json`, lu dans le meme arbre) refuse de produire l'edition.

Routes, rail, cours d'eau, agglomerations, noms : le decodeur (sup5.py, gn4.py, export_couches.py), classe `inconnue` ;
les blocs `Road` d'une couleur de voie ferree passent au rail. Frontieres, selon le theatre : les lignes des couples
(nom de bloc, couleur) du descripteur (au Caucasus, `Undef` 13 ; dans GermanyColdWar, `Road` 12), dans
frontieres.geojson.gz. Vegetation, eau et, selon le theatre, agglomerations : tuiles Alt (classes de couleur).
Pistes et aerodromes : releve du jeu.
Dependances : numpy, scipy, opencv, Pillow, pyproj, pydcs (decodeur), matplotlib (image de controle du decodeur), shapely,
rasterio.

Contrat `couches-dcs-v1.4` : `agglomerations` peut venir des tuiles, sa `couleur` est alors `#rrggbb` (teinte mediane) et
non un `colorIndex` du .sup5 ; `frontieres.geojson.gz` est facultatif (ecrit pour les theatres qui ont des couples de
frontieres, et cite alors au manifeste).
"""
import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from shapely.geometry import Point, Polygon

HERE = Path(__file__).resolve().parent
RACINE = HERE.parent                 # racine du depot : layers/ y est
DECODEUR = HERE
sys.path.insert(0, str(HERE))
import ecrire         # noqa: E402
import jeu as J       # noqa: E402
import raster         # noqa: E402
import theatres as T  # noqa: E402

CONTRAT = 'couches-dcs-v1.4'
PYDCS = '84f6335 (parametres de projection de render/geo.py, dcs-airfield-charts c5d5c8a ; pydcs 1.0.0 installe, utilise seulement par l\'image de controle du decodeur)'
CLES_MANIFESTE = ['contrat', 'theatre', 'edition', 'dcs', 'sources', 'projection', 'outil', 'classes', 'agglomerations',
                  'fichiers', 'relief']


def sha256(chemin):
    h = hashlib.sha256()
    with open(chemin, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def lire_geojson_gz(chemin):
    with gzip.open(chemin, 'rb') as fh:
        return json.loads(fh.read().decode('utf-8'))


def compter_elements(chemin):
    """Nombre d'elements d'un GeoJSON de l'edition, lu au fil du fichier sans le charger : chaque ecrivain met un element
    par ligne."""
    with gzip.open(chemin, 'rt', encoding='utf-8') as fh:
        return sum(1 for ligne in fh if '{"type":"Feature",' in ligne)


def ecrire_gz_texte(chemin, morceaux):
    n = 0
    with open(chemin, 'wb') as fh:
        with gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0, compresslevel=6) as gz:
            for m in morceaux:
                b = m.encode('utf-8')
                n += len(b)
                gz.write(b)
    return n


def choisir_theatre(nom):
    """Descripteur du theatre `nom` ; un theatre inconnu est refuse en une phrase qui nomme les theatres connus."""
    if nom not in T.THEATRES:
        raise SystemExit(f'theatre inconnu : {nom} ; les theatres connus sont {", ".join(T.THEATRES)}')
    return T.THEATRES[nom]


def ecrire_lignes(chemin, feats, cles):
    """Reecrit des lignes du decodeur (GeoJSON deja en longitude et latitude) : `id` de 1 en 1, puis les proprietes `cles`."""
    import export_couches
    lignes = [{'props': {'id': i, **{k: f['properties'][k] for k in cles}}, 'type': f['geometry']['type'],
               'coords': [tuple(p) for p in f['geometry']['coordinates']]} for i, f in enumerate(feats, 1)]
    # les coordonnees sont deja des longitudes et latitudes : aucune conversion
    export_couches.ecrire_gz(chemin, export_couches.serialiser(lignes, lambda points: points))


def trier_rail(sortie, couleurs_rail):
    """Les lignes de routes.geojson.gz dont la couleur est de la voie ferree passent a rail.geojson.gz. Dans chaque fichier
    l'ordre du decodeur (celui des blocs) est garde et `id` repart de 1. Sans couleur de rail, rien n'est reecrit."""
    if not couleurs_rail:
        return
    routes = lire_geojson_gz(sortie / 'routes.geojson.gz')['features']
    rail = lire_geojson_gz(sortie / 'rail.geojson.gz')['features']
    passent = [f for f in routes if f['properties']['couleur'] in couleurs_rail]
    restent = [f for f in routes if f['properties']['couleur'] not in couleurs_rail]
    rail = sorted(rail + passent, key=lambda f: f['properties']['bloc'])
    ecrire_lignes(sortie / 'routes.geojson.gz', restent, ('couleur', 'classe', 'bloc'))
    ecrire_lignes(sortie / 'rail.geojson.gz', rail, ('couleur', 'bloc'))


def ecrire_frontieres(decodeur, sortie, couples):
    """frontieres.geojson.gz : les lignes des couples (nom de bloc, couleur), proprietes de `rail`, dans l'ordre du decodeur.
    `decodeur` : dossier de ses sorties pour le theatre. Les lignes d'un nom qui a sa couche (`Road` : routes) la quittent,
    et son `id` repart de 1. Sans couple, aucun fichier."""
    if not couples:
        return
    import export_couches
    frontieres = []
    cherchees = {}                       # fichier du decodeur -> couleurs qui sont des frontieres
    for nom, couleur in couples:
        cherchees.setdefault(export_couches.fichier_de(nom, 'LINELIST'), set()).add(couleur)
    for fichier, couleurs in cherchees.items():
        dans_edition = fichier in ('routes', 'rail', 'cours_eau')
        chemin = (sortie if dans_edition else decodeur) / f'{fichier}.geojson.gz'
        if not chemin.exists():          # aucun bloc de ce nom dans ce theatre
            continue
        feats = lire_geojson_gz(chemin)['features']
        prises = [f for f in feats if f['properties']['couleur'] in couleurs and f['geometry']['type'] == 'LineString']
        frontieres += prises
        if dans_edition and prises:
            cles = tuple(k for k in feats[0]['properties'] if k != 'id')
            ecrire_lignes(chemin, [f for f in feats if f not in prises], cles)
    frontieres.sort(key=lambda f: f['properties']['bloc'])
    ecrire_lignes(sortie / 'frontieres.geojson.gz', frontieres, ('couleur', 'bloc'))


def couches_du_sup5(theatre, sup5, gn4, towns, geo, sortie, log):
    """Le decodeur produit routes, rail, cours_eau, agglomerations (si le theatre les prend au .sup5) et noms.csv (memes
    fichiers, memes id) ; la classe est `inconnue` (sup5.CLASSES est vide). La voie ferree rangee dans `Road` passe au
    rail, et les frontieres du theatre s'ecrivent a part. Renvoie les couleurs rencontrees par fichier."""
    sys.path.insert(0, str(DECODEUR))
    import export_couches
    with tempfile.TemporaryDirectory(prefix='fonds_jeu_') as tj, tempfile.TemporaryDirectory(prefix='fonds_dec_') as td:
        carte = Path(tj) / 'Mods' / 'terrains' / theatre.nom / 'map'
        carte.mkdir(parents=True)
        for src, nom in ((sup5, f'{theatre.nom}.sup5'), (gn4, f'{theatre.nom}.gn4'), (towns, 'towns.lua')):
            os.symlink(os.path.abspath(src), carte / nom)
        export_couches.exporter_theatre(theatre.nom, tj, geo, td, verbose=False)
        out = Path(td) / theatre.nom
        fichiers = ['routes', 'rail', 'cours_eau']
        if not theatre.agglomerations_tuiles:
            fichiers.append('agglomerations')
        for f in fichiers:
            shutil.copy(out / f'{f}.geojson.gz', sortie / f'{f}.geojson.gz')
        shutil.copy(out / 'noms.csv', sortie / 'noms.csv')
        trier_rail(sortie, theatre.couleurs_rail)
        ecrire_frontieres(out, sortie, theatre.frontieres)
    couleurs = {}
    for f in ('routes', 'cours_eau'):
        feats = lire_geojson_gz(sortie / f'{f}.geojson.gz')['features']
        bad = [x for x in feats if x['properties'].get('classe') != 'inconnue']
        if bad:
            raise SystemExit(f'{f} : une classe differente de inconnue sort du decodeur')
        couleurs[f] = sorted({str(x['properties']['couleur']) for x in feats}, key=int)
    log(f'couches du sup5 : {couleurs}')
    return couleurs


# Un polygone d'eau dont tous les sommets de l'anneau exterieur sont a cette distance (m) au plus d'un cote du cadre
# est le bord de l'image, pas de l'eau : il n'est pas ecrit.
BANDE_BORD_M = 6_000.0
# Un polygone d'eau est `mer` si son aire (m2 en coordonnees DCS, trous deduits) atteint ce seuil (km2), ou s'il contient
# un des points `mers` du theatre ; `lac` sinon.
AIRE_MER_KM2 = 10_000


def distance_au_cadre(xz, cadre):
    """Distance (m) de chaque point (N, 2) de coordonnees DCS (x, z) au cote le plus proche du cadre
    ((x_min, x_max), (z_min, z_max))."""
    cadre_x, cadre_z = cadre
    x, z = xz[:, 0], xz[:, 1]
    return np.minimum(np.minimum(x - cadre_x[0], cadre_x[1] - x), np.minimum(z - cadre_z[0], cadre_z[1] - z))


def aire_m2(ext, holes):
    """Aire (m2) d'un polygone en coordonnees DCS : anneau exterieur moins les trous (formule du lacet)."""
    def anneau(r):
        x, y = r[:, 0], r[:, 1]
        return abs(float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))) / 2.0
    return anneau(ext) - sum(anneau(h) for h in holes)


def pieces_de_mer(pieces, points):
    """pieces : [(anneau exterieur, trous)] ; points : dans les memes coordonnees planes. Renvoie (les rangs des pieces qui
    contiennent un des points, les points qui ne sont dans aucune piece : hors de l'eau ou dans un trou)."""
    rangs, perdus = set(), []
    polygones = [Polygon(ext, trous) for ext, trous in pieces]
    for point in points:
        dedans = [i for i, p in enumerate(polygones) if p.contains(Point(point))]
        rangs.update(dedans)
        if not dedans:
            perdus.append(point)
    return rangs, perdus


def trier_eau(polys, vers_xz, cadre, mers=()):
    """polys : polygones de l'eau en pixels ({'ext', 'holes'}) ; vers_xz(anneau en pixels) -> tableau (N, 2) en metres DCS.
    Renvoie (gardes, types, retires) : les polygones gardes, `{id(polygone): 'mer' | 'lac'}` et le nombre de polygones du
    bord de la carte retires (tous les sommets de l'anneau exterieur a BANDE_BORD_M au plus du cadre F10 `cadre` ;
    sans cadre (None), rien n'est retire). `mers` : points (x, z) en metres DCS ; un polygone garde qui en contient un est
    `mer` quelle que soit son aire, et un point dans aucun polygone garde est refuse (SystemExit)."""
    gardes, types, retires, pieces = [], {}, 0, []
    for p in polys:
        ext = vers_xz(p['ext'])
        if cadre is not None and float(distance_au_cadre(ext, cadre).max()) <= BANDE_BORD_M:
            retires += 1
            continue
        trous = [vers_xz(h) for h in p['holes']]
        km2 = aire_m2(ext, trous) / 1e6
        types[id(p)] = 'mer' if km2 >= AIRE_MER_KM2 else 'lac'
        gardes.append(p)
        if mers:
            pieces.append((ext, trous))
    rangs, perdus = pieces_de_mer(pieces, mers)
    if perdus:
        xz = ', '.join(f'x {x:.0f} z {z:.0f}' for x, z in perdus)
        raise SystemExit(f'point de mer dans aucune piece d\'eau (hors de l\'eau ou dans un trou) : {xz} (metres DCS)')
    for i in rangs:
        types[id(gardes[i])] = 'mer'
    return gardes, types, retires


def vegetation_et_eau(theatre, tuiles, bloc, sortie, log, geo):
    """Forets, eau et, si le theatre le dit, agglomerations (bati) depuis les tuiles. `geo` : racine du depot
    dcs-airfield-charts (la projection DCS du theatre vient de render/geo.py)."""
    grille, finis, pixels = raster.traiter(tuiles, theatre, 13, bloc, log=log, verbose_every=0)
    proj = J.importer_geo(geo).Projection.for_theatre(theatre.nom)

    def couleur(p, i):
        return {'id': i, 'couleur': '#%02x%02x%02x' % p['rgb']}

    dec = theatre.decimales_tuiles
    n_f, _ = ecrire.ecrire_polygones(sortie / 'forets.geojson.gz', grille, finis['vegetation'], couleur, dec)

    def vers_xz(r):
        lon, lat = grille.lonlat(r[:, 0], r[:, 1])
        return np.array([proj.to_xz(la, lo) for la, lo in zip(lat, lon)], dtype=float).reshape(-1, 2)

    mers = [proj.to_xz(lat, lon) for lon, lat in theatre.mers]
    gardes, types, retires = trier_eau(finis['eau'], vers_xz, theatre.cadre_f10, mers)

    def typ(p, i):
        return {'id': i, 'type': types[id(p)]}

    n_e, _ = ecrire.ecrire_polygones(sortie / 'eau.geojson.gz', grille, gardes, typ, dec)
    n_mer = sum(1 for t in types.values() if t == 'mer')
    log(f'forets : {n_f} polygones ; eau : {n_e} polygones ; bord de la carte retire : {retires} ; mer : {n_mer}')
    comptes = {'forets': n_f, 'eau': n_e}
    if theatre.agglomerations_tuiles:
        comptes['agglomerations'], _ = ecrire.ecrire_polygones(sortie / 'agglomerations.geojson.gz', grille, finis['bati'],
                                                               couleur, dec)
        log(f"agglomerations (bati des tuiles) : {comptes['agglomerations']} polygones")
    return grille, pixels, comptes


def pistes_et_aerodromes(theatre, jeu_json, navaids, geo, sortie, log):
    g = J.importer_geo(geo)
    proj = g.Projection.for_theatre(theatre.nom)
    jeu = J.charger(jeu_json, theatre.nom)
    pst = J.pistes(jeu, proj)
    feats = []
    for i, p in enumerate(pst, 1):
        props = json.dumps({'id': i, 'aerodrome': p['aerodrome'], 'piste': p['piste'], 'longueur_m': p['longueur_m'],
                            'largeur_m': p['largeur_m']}, ensure_ascii=False, separators=(',', ':'))
        ring = '[' + ','.join(f'[{lo:.7f},{la:.7f}]' for lo, la in p['anneau']) + ']'
        feats.append(f'{{"type":"Feature","id":{i},"properties":{props},"geometry":{{"type":"Polygon","coordinates":[{ring}]}}}}')
    ecrire_gz_texte(sortie / 'pistes.geojson.gz', ['{"type":"FeatureCollection","features":[' + ',\n'.join(feats) + ']}\n'])
    codes, bilan = J.oaci_navaids(navaids, jeu)
    rows = J.lignes_aerodromes(jeu, proj, codes)
    J.ecrire_aerodromes(sortie / 'aerodromes.csv', rows)
    log(f'pistes : {len(pst)} ; aerodromes : {len(rows)} ; OACI {bilan}')
    return jeu, len(pst), len(rows), bilan


def commit_du_depot(racine, jeu):
    """Commit (40 hex) du depot qui porte `layers/`, lu par `git rev-parse HEAD`. Refuse (SystemExit) un arbre modifie : toute
    difference, tout fichier non suivi sous `layers/` ou sur le releve du jeu `jeu` (qui doit etre dans le meme depot)."""
    racine = Path(racine).resolve()

    def git(*args):
        try:
            return subprocess.run(['git', '-C', str(racine), *args], capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError) as e:
            raise SystemExit(f'commit introuvable : {racine} n\'est pas un depot git lisible par git ({e})')

    if Path(git('rev-parse', '--show-toplevel').strip()).resolve() != racine:
        raise SystemExit(f'commit introuvable : layers/ doit etre dans un depot dont {racine} est la racine')
    commit = git('rev-parse', 'HEAD').strip()
    if len(commit) != 40:
        raise SystemExit('commit introuvable : git rev-parse HEAD ne rend pas 40 hexadecimaux')
    try:
        jeu_rel = Path(jeu).resolve().relative_to(racine).as_posix()
    except ValueError:
        raise SystemExit(f'le releve du jeu {jeu} doit etre dans le depot {racine} : le manifeste cite son commit')
    modif = git('status', '--porcelain', '--untracked-files=all', '--', 'layers', jeu_rel).strip()
    if modif:
        raise SystemExit('arbre modifie : le manifeste cite le commit, il refuse un arbre qui differe de lui :\n' + modif)
    return commit


def manifeste(a, theatre, sortie, edition, jeu, couleurs, comptes, bilan_tuiles, geo, commit):
    fichiers = []
    frontieres = ['frontieres.geojson.gz'] if theatre.frontieres else []
    for nom in ['routes.geojson.gz', 'rail.geojson.gz', 'cours_eau.geojson.gz', 'agglomerations.geojson.gz', *frontieres,
                'eau.geojson.gz', 'forets.geojson.gz', 'pistes.geojson.gz', 'noms.csv', 'aerodromes.csv']:
        p = sortie / nom
        if nom.endswith('.csv'):
            with open(p, encoding='utf-8') as fh:
                n = sum(1 for _ in fh) - 1
        else:
            n = compter_elements(p)
        fichiers.append({'nom': nom, 'octets': p.stat().st_size, 'sha256': sha256(p), 'elements': n})
    jeu_abs = Path(a.jeu).resolve()
    jeu_rel = jeu_abs.relative_to(RACINE.resolve()).as_posix()
    sources = [{'fichier': f'map/{theatre.nom}.sup5', 'octets': Path(a.sup5).stat().st_size, 'sha256': sha256(a.sup5)},
               {'fichier': f'map/{theatre.nom}.gn4', 'octets': Path(a.gn4).stat().st_size, 'sha256': sha256(a.gn4)},
               {'fichier': 'map/towns.lua', 'octets': Path(a.towns).stat().st_size, 'sha256': sha256(a.towns)},
               {'tuiles': {'release': bilan_tuiles['release'], 'zoom': 13, 'sha256_bilan': sha256(a.bilan)}},
               {'jeu': {'fichier': jeu_rel, 'commit': commit,
                        'sha256': sha256(jeu_abs)}}]
    m = {'contrat': CONTRAT, 'theatre': theatre.cle, 'edition': edition,
         'dcs': {'version': jeu['dcs_version'], 'terrain': theatre.nom},
         'sources': sources,
         'projection': {'pydcs': PYDCS, 'theatre': theatre.nom},
         'outil': {'depot': 'dcs-airfield-charts', 'chemin': 'layers', 'commit': commit},
         'classes': {'routes': {c: 'inconnue' for c in couleurs['routes']},
                     'cours_eau': {c: 'inconnue' for c in couleurs['cours_eau']}},
         'agglomerations': 'polygones', 'fichiers': fichiers, 'relief': None}
    assert list(m) == CLES_MANIFESTE
    (sortie / 'MANIFESTE.json').write_text(json.dumps(m, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return m


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ('theatre', 'sup5', 'gn4', 'towns', 'tuiles', 'sortie'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--jeu', help='releve du jeu, dans le depot (defaut : render/data/game/<theatre>.json)')
    ap.add_argument('--geo', help='racine du depot dcs-airfield-charts (defaut : celle du depot qui porte layers/)')
    ap.add_argument('--navaids', help='navaids du theatre (defaut : <geo>/downloads/navaids/<theatre>.json)')
    ap.add_argument('--bilan', help='bilan.json de la release des tuiles (defaut : <tuiles>/bilan.json)')
    ap.add_argument('--bloc', type=int, default=8, help='cote d\'un bloc de traitement, en tuiles')
    ap.add_argument('--date', help='AAAAMMJJ de l\'edition (defaut : aujourd\'hui)')
    a = ap.parse_args(argv)
    th = choisir_theatre(a.theatre)
    t0 = time.time()
    log = lambda *x: print(*x, flush=True)
    a.jeu = a.jeu or str(RACINE / 'render' / 'data' / 'game' / f'{th.nom}.json')
    a.geo = a.geo or str(RACINE)
    a.navaids = a.navaids or str(Path(a.geo) / 'downloads' / 'navaids' / th.navaids)
    a.bilan = a.bilan or str(Path(a.tuiles) / 'bilan.json')
    commit = commit_du_depot(RACINE, a.jeu)
    sortie = Path(a.sortie)
    edition = sortie.resolve().name
    sortie.mkdir(parents=True, exist_ok=True)
    bilan_tuiles = json.loads(Path(a.bilan).read_text(encoding='utf-8'))
    couleurs = couches_du_sup5(th, a.sup5, a.gn4, a.towns, a.geo, sortie, log)
    grille, pixels, comptes = vegetation_et_eau(th, a.tuiles, a.bloc, sortie, log, a.geo)
    jeu, np_, na, bilan_oaci = pistes_et_aerodromes(th, a.jeu, a.navaids, a.geo, sortie, log)
    if commit_du_depot(RACINE, a.jeu) != commit:
        raise SystemExit('le depot a change pendant le traitement : le manifeste n\'est pas ecrit')
    m = manifeste(a, th, sortie, edition, jeu, couleurs, comptes, bilan_tuiles, a.geo, commit)
    for f in m['fichiers']:
        log(f"{f['nom']:28s} {f['octets'] / 2 ** 20:8.2f} Mio  {f['elements']:7d} elements")
    log(f'duree {time.time() - t0:.0f} s')
    log(f'pixels par classe : {pixels}')


if __name__ == '__main__':
    main()
