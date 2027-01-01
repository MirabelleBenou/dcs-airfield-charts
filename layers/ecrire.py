"""Ecriture des GeoJSON (gzip) de l'edition : memes conventions que export_couches.py du decodeur (7 decimales par
defaut, un element par ligne, gzip sans nom ni date)."""
import gzip
import json

import numpy as np

DECIMALES = 7


def _anneau(grille, r, ccw, decimales):
    """Anneau (N, 2) en pixels globaux -> texte GeoJSON ferme, en lon/lat, oriente (exterieur CCW, trou CW : RFC 7946)."""
    lon, lat = grille.lonlat(r[:, 0], r[:, 1])
    a = np.stack([lon, lat], axis=1)
    x, y = a[:, 0], a[:, 1]
    s = float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
    if (s > 0) != ccw:
        a = a[::-1]
    a = np.vstack([a, a[:1]])
    return '[' + ','.join(f'[{p[0]:.{decimales}f},{p[1]:.{decimales}f}]' for p in a) + ']'


def texte_polygone(grille, poly, decimales=DECIMALES):
    parts = [_anneau(grille, poly['ext'], True, decimales)]
    parts += [_anneau(grille, h, False, decimales) for h in poly['holes']]
    return '[' + ','.join(parts) + ']'


def cle_tri(poly):
    e = poly['ext']
    i = int(np.lexsort((e[:, 0], e[:, 1]))[0])
    return (int(e[i, 1]), int(e[i, 0]), len(e))


def ecrire_polygones(chemin, grille, polys, proprietes, decimales=DECIMALES):
    """polys : polygones en pixels ; proprietes(poly, id) -> dict. Ecrit la FeatureCollection gzip ; renvoie le nombre
    d'elements et la taille non compressee."""
    polys = sorted(polys, key=cle_tri)
    n_raw = 0
    with open(chemin, 'wb') as fh:
        with gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0, compresslevel=6) as gz:
            def w(s):
                nonlocal n_raw
                b = s.encode('utf-8')
                n_raw += len(b)
                gz.write(b)
            w('{"type":"FeatureCollection","features":[')
            for i, p in enumerate(polys, 1):
                props = json.dumps(proprietes(p, i), ensure_ascii=False, separators=(',', ':'))
                w(('' if i == 1 else ',\n') + f'{{"type":"Feature","id":{i},"properties":{props},'
                  f'"geometry":{{"type":"Polygon","coordinates":{texte_polygone(grille, p, decimales)}}}}}')
            w(']}\n')
    return len(polys), n_raw
