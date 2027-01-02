#!/usr/bin/env python3
"""Complete une edition publiee `couches-dcs-v1.4` en une edition `couches-dcs-v1.5`, avec les lignes electriques et
l'emprise des batiments.

  python3 -I layers/complete_edition.py --edition <dossier de depart> --sup5 <Theatre.sup5> --terrain <fichier .mgt>
        --sortie <dossier neuf>

Les tuiles ne sont pas relues : les fichiers de l'edition de depart, controles contre son manifeste, sont copies a l'octet,
sauf eau.geojson.gz quand une piece d'eau qui contient un point `mers` du theatre (theatres.py) y est `lac` : son `type`
devient `mer`, le reste du texte GeoJSON est garde a l'octet, et le fichier est recomprime.
S'y ajoutent :
  lignes_electriques.geojson.gz : les lignes de la couche ELT du .sup5 (meme choix de couche, meme projection, meme ordre
        que export_couches.py) ; un theatre sans ligne ELT n'a pas ce fichier ;
  batiments.geojson.gz : le rectangle de chaque batiment de la section `buildings` du fichier de terrain public de DCS
        Mission Generator (.mgt, version 2).
Le manifeste est celui de depart, ou changent `contrat`, `edition`, `outil.commit`, `sources` et `fichiers` (et, si l'eau
change, `octets` et `sha256` de son entree, a la meme place).

Un refus (entree qui ne correspond pas, sortie qui existe, fichier de plus de 95 Mio, arbre modifie) sort en code 2, sans
rien ecrire. Dependances : celles de fonds_dcs.py.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import struct
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RACINE = HERE.parent                 # racine du depot : layers/ et render/ y sont
sys.path.insert(0, str(HERE))
import couches          # noqa: E402
import export_couches   # noqa: E402
import fonds_dcs as F   # noqa: E402
import jeu as J         # noqa: E402
import sup5             # noqa: E402
import theatres as T    # noqa: E402

CONTRAT_DEPART = 'couches-dcs-v1.4'
CONTRAT = 'couches-dcs-v1.5'
LIGNES = 'lignes_electriques.geojson.gz'
BATIMENTS = 'batiments.geojson.gz'
EAU = 'eau.geojson.gz'
VERSION_MGT = 2
DECIMALES_BATIMENTS = 6
MAX_OCTETS = 95 * 2 ** 20            # par fichier de la sortie


class Refus(Exception):
    """Entree ou sortie refusee : le message dit pourquoi ; rien n'est ecrit."""


def empreinte(octets):
    return hashlib.sha256(octets).hexdigest()


def lire(chemin):
    try:
        return Path(chemin).read_bytes()
    except OSError as e:
        raise Refus(f'fichier illisible : {chemin} ({e.strerror})')


def lire_depart(dossier):
    """(manifeste, {nom: octets}) de l'edition de depart ; chaque fichier a la taille et le sha256 de son manifeste."""
    dossier = Path(dossier)
    try:
        m = json.loads(lire(dossier / 'MANIFESTE.json').decode('utf-8'))
        if m['contrat'] != CONTRAT_DEPART:
            raise Refus(f'contrat {m["contrat"]} : seule une edition {CONTRAT_DEPART} se complete')
        fichiers = {}
        for f in m['fichiers']:
            nom = f['nom']
            if Path(nom).name != nom or nom == 'MANIFESTE.json':
                raise Refus(f'nom de fichier refuse au manifeste de depart : {nom}')
            b = lire(dossier / nom)
            if len(b) != f['octets'] or empreinte(b) != f['sha256']:
                raise Refus(f'{nom} : taille ou sha256 different du manifeste de depart')
            fichiers[nom] = b
    except (ValueError, KeyError, TypeError) as e:
        raise Refus(f'MANIFESTE.json de depart illisible ({type(e).__name__} : {e})')
    return m, fichiers


def controler_sup5(manifeste, theatre, chemin):
    """Le .sup5 est celui que citent les `sources` de depart ; renvoie ses octets."""
    b = lire(chemin)
    attendus = [s.get('sha256') for s in manifeste['sources'] if s.get('fichier') == f'map/{theatre}.sup5']
    if attendus != [empreinte(b)]:
        raise Refus(f'{chemin} : sha256 different de celui de map/{theatre}.sup5 aux sources de depart')
    return b


def entiers_zigzag(octets):
    """Les entiers d'une suite de varints (sept bits par octet, poids faibles d'abord) codes en zigzag."""
    valeurs = []
    v = decalage = 0
    for o in octets:
        v |= (o & 0x7f) << decalage
        if o & 0x80:
            decalage += 7
        else:
            valeurs.append((v >> 1) ^ -(v & 1))
            v = decalage = 0
    if decalage:
        raise Refus('section buildings : le dernier entier est coupe')
    return valeurs


def lire_batiments(donnees, theatre):
    """Fichier de terrain (.mgt) -> tableau (5, count) : x et y (metres DCS, cumules), longueur, largeur, cap (degres)."""
    if donnees[:4] != b'DMGT' or len(donnees) < 16:
        raise Refus('ce n\'est pas un fichier de terrain (.mgt)')
    version, n = struct.unpack_from('<II', donnees, 4)
    if version != VERSION_MGT:
        raise Refus(f'fichier de terrain de version {version} : seule la version {VERSION_MGT} est lue')
    try:
        entete = json.loads(donnees[16:16 + n].decode('utf-8'))
        if entete['theatre'] != theatre:
            raise Refus(f'fichier de terrain du theatre {entete["theatre"]}, edition du theatre {theatre}')
        debut = 16 + n
        for section in entete['sections']:
            if section['name'] == 'buildings':
                break
            debut += section['bytes']
        else:
            raise Refus('fichier de terrain sans section buildings')
        comprimes = donnees[debut:debut + section['bytes']]
        if zlib.crc32(comprimes) != section['crc32']:
            raise Refus('section buildings : crc32 faux')
        valeurs = entiers_zigzag(zlib.decompress(comprimes, -15))
        if len(valeurs) != 5 * section['count']:
            raise Refus(f'section buildings : {len(valeurs)} valeurs au lieu de 5 x {section["count"]}')
    except (ValueError, KeyError, TypeError, zlib.error) as e:
        raise Refus(f'fichier de terrain illisible ({type(e).__name__} : {e})')
    colonnes = np.array(valeurs, dtype=np.int64).reshape(5, section['count'])
    colonnes[:2] = np.cumsum(colonnes[:2], axis=1)
    return colonnes


def lignes_electriques(donnees_sup5, proj):
    """(texte GeoJSON, nombre de lignes) de la couche ELT, ou (None, 0) si le theatre n'en a pas."""
    try:
        sup = sup5.parse(donnees_sup5, 'fichier .sup5')
    except sup5.Sup5Error as e:
        raise Refus(str(e))
    stats, monde = export_couches.analyser(sup._replace(objects=tuple(o for o in sup.objects if o.name == 'ELT')))
    retenue = export_couches.couche_retenue(stats)
    features = []
    for nom, couleur, prim in sorted(retenue):
        if prim != 'LINELIST':
            continue
        segments = []
        for o in sup.objects:
            if o.name == nom and o.params['colorIndex'] == couleur and o.primitive == prim and o.layer == retenue[nom, couleur, prim]:
                w = monde[o.rank]
                segments += [(o.rank, w[o.indices[i]], w[o.indices[i + 1]]) for i in range(0, len(o.indices), 2)]
        for rang, points in couches.construire_lignes(segments)[0]:
            features.append({'props': {'couleur': couleur, 'bloc': rang}, 'type': 'LineString', 'coords': points})
    if not features:
        return None, 0
    features.sort(key=lambda f: (f['props']['bloc'], f['props']['couleur']))
    for i, f in enumerate(features, 1):
        f['props'] = {'id': i, **f['props']}

    def lonlat(points):
        a = np.array(points, dtype=float)
        lat, lon = proj.to_latlon(a[:, 0], a[:, 1])
        return list(zip(np.asarray(lon).tolist(), np.asarray(lat).tolist()))

    return export_couches.serialiser(features, lonlat), len(features)


def coins_batiments(colonnes):
    """Les quatre coins (x, y) de chaque rectangle, en metres DCS (x nord, y est) : tableaux (count, 4). L'ordre donne un
    anneau de sens trigonometrique en longitude et latitude."""
    x, y, longueur, largeur, cap = colonnes
    e = np.radians(cap)
    ux, uy = np.cos(e) * longueur / 2.0, np.sin(e) * longueur / 2.0
    wx, wy = -np.sin(e) * largeur / 2.0, np.cos(e) * largeur / 2.0
    signes = ((1, 1), (1, -1), (-1, -1), (-1, 1))
    return (np.stack([x + a * ux + b * wx for a, b in signes], axis=1),
            np.stack([y + a * uy + b * wy for a, b in signes], axis=1))


def batiments(colonnes, proj):
    """(texte GeoJSON, nombre de polygones) : un polygone par batiment, dans l'ordre du fichier de terrain."""
    x, y = coins_batiments(colonnes)
    lat, lon = proj.to_latlon(x.ravel(), y.ravel())
    lat = np.asarray(lat).reshape(x.shape).tolist()
    lon = np.asarray(lon).reshape(x.shape).tolist()
    d = DECIMALES_BATIMENTS
    parts = []
    for i, (los, las) in enumerate(zip(lon, lat), 1):
        anneau = [f'[{lo:.{d}f},{la:.{d}f}]' for lo, la in zip(los, las)]
        anneau.append(anneau[0])
        parts.append(f'{{"type":"Feature","id":{i},"properties":{{"id":{i}}},'
                     f'"geometry":{{"type":"Polygon","coordinates":[[{",".join(anneau)}]]}}}}')
    return '{"type":"FeatureCollection","features":[' + ',\n'.join(parts) + ']}\n', len(parts)


def comprimer(texte):
    """Les octets d'un .geojson.gz, comme ceux de export_couches.ecrire_gz : sans nom ni date."""
    tampon = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=tampon, mtime=0, compresslevel=6) as gz:
        gz.write(texte.encode('utf-8'))
    return tampon.getvalue()


def corriger_eau(octets, points):
    """`octets` : eau.geojson.gz de depart (None : l'edition n'en a pas) ; points : (longitude, latitude) de la mer. Renvoie
    (octets recomprimes, id des pieces passees de `lac` a `mer`), ou (None, []) si rien ne change."""
    if not points:
        return None, []
    try:
        texte = '' if octets is None else gzip.decompress(octets).decode('utf-8')
        features = json.loads(texte)['features'] if texte else []
        anneaux = [f['geometry']['coordinates'] for f in features]
        rangs, perdus = F.pieces_de_mer([(a[0], a[1:]) for a in anneaux], points)
        if perdus:
            raise Refus('point de mer dans aucune piece d\'eau (hors de l\'eau ou dans un trou) : '
                        + ', '.join(f'longitude {lon} latitude {lat}' for lon, lat in perdus))
        changes = [features[i]['id'] for i in sorted(rangs) if features[i]['properties']['type'] == 'lac']
        for n in changes:
            avant = f'{{"type":"Feature","id":{n},"properties":{{"id":{n},"type":"lac"}}'
            if texte.count(avant) != 1:
                raise Refus(f'{EAU} : la piece {n} n\'est pas ecrite comme attendu, son type ne peut pas changer')
            texte = texte.replace(avant, avant.replace('"type":"lac"', '"type":"mer"'))
    except (OSError, EOFError, zlib.error, ValueError, KeyError, IndexError, TypeError) as e:
        raise Refus(f'{EAU} de depart illisible ({type(e).__name__} : {e})')
    return (comprimer(texte), changes) if changes else (None, [])


def commit_propre():
    """Commit du depot ; refuse un arbre modifie sous layers/ ou sur render/geo.py, la projection que la commande lit."""
    try:
        return F.commit_du_depot(RACINE, RACINE / 'render' / 'geo.py')
    except SystemExit as e:
        raise Refus(str(e))


def completer(edition, chemin_sup5, terrain, sortie, log=print):
    """Ecrit l'edition completee dans `sortie` (dossier neuf) et renvoie son manifeste. Refus : rien n'est ecrit."""
    sortie = Path(sortie)
    if os.path.lexists(sortie):
        raise Refus(f'le dossier de sortie existe deja : {sortie}')
    commit = commit_propre()
    m, fichiers = lire_depart(edition)
    try:
        theatre = m['dcs']['terrain']
        donnees_sup5 = controler_sup5(m, theatre, chemin_sup5)
        donnees_mgt = lire(terrain)
        colonnes = lire_batiments(donnees_mgt, theatre)
        proj = J.importer_geo(RACINE).Projection.for_theatre(theatre)
        nouveaux = {}                                    # nom -> (octets, elements)
        texte, n = lignes_electriques(donnees_sup5, proj)
        if texte is None:
            log(f'aucune ligne ELT dans le .sup5 de {theatre} : pas de {LIGNES}')
        else:
            nouveaux[LIGNES] = (comprimer(texte), n)
        texte, n = batiments(colonnes, proj)
        nouveaux[BATIMENTS] = (comprimer(texte), n)
        desc = T.THEATRES.get(theatre)
        eau, en_mer = corriger_eau(fichiers.get(EAU), desc.mers if desc else ())
        if eau is not None:
            fichiers[EAU] = eau
            entree = next(f for f in m['fichiers'] if f['nom'] == EAU)
            entree['octets'], entree['sha256'] = len(eau), empreinte(eau)
            log(f'{EAU} : de lac a mer, id {", ".join(map(str, en_mer))}')
        m['contrat'] = CONTRAT
        m['edition'] = sortie.resolve().name
        m['outil']['commit'] = commit
        m['sources'].append({'fichier': f'dcs-mission-generator/data/terrain/{Path(terrain).name}',
                             'octets': len(donnees_mgt), 'sha256': empreinte(donnees_mgt)})
        for nom, (b, n) in nouveaux.items():
            m['fichiers'].append({'nom': nom, 'octets': len(b), 'sha256': empreinte(b), 'elements': n})
            fichiers[nom] = b
    except (KeyError, TypeError) as e:
        raise Refus(f'MANIFESTE.json de depart illisible ({type(e).__name__} : {e})')
    fichiers['MANIFESTE.json'] = (json.dumps(m, indent=1, ensure_ascii=False) + '\n').encode('utf-8')
    for nom, b in fichiers.items():
        if len(b) > MAX_OCTETS:
            raise Refus(f'{nom} : {len(b) / 2 ** 20:.1f} Mio, plus de {MAX_OCTETS / 2 ** 20:.0f} Mio pour un fichier')
    if commit_propre() != commit:
        raise Refus('le depot a change pendant le traitement')
    sortie.mkdir(parents=True)
    for nom, b in fichiers.items():                      # le manifeste en dernier
        (sortie / nom).write_bytes(b)
    for nom, (b, n) in nouveaux.items():
        log(f'{nom:32s} {len(b) / 2 ** 20:8.2f} Mio  {n:7d} elements')
    return m


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ('edition', 'sup5', 'terrain', 'sortie'):
        ap.add_argument('--' + k, required=True)
    a = ap.parse_args(argv)
    try:
        completer(a.edition, a.sup5, a.terrain, a.sortie, log=lambda *x: print(*x, flush=True))
    except Refus as e:
        print(f'refus : {e}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
