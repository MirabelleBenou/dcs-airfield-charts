#!/usr/bin/env python3
"""Exporte les couches de la carte F10 (sup5 et gn4) d'un theatre de DCS en GeoJSON WGS84, CSV, resume.json et image
de controle, au contrat `couches-dcs-v1`.

Usage :
  python3 export_couches.py --jeu <dcs_install> --geo <depot dcs-airfield-charts> --sortie <dossier sorties> [--theatres Syria ...]

`--jeu` : dossier qui contient Mods/terrains/<Theatre>/map/<Theatre>.sup5, .gn4 et towns.lua (jamais copie ailleurs).
`--geo` : clone (lecture seule) de dcs-airfield-charts : `render/geo.py` fait la conversion en latitude et longitude.
Dependances en plus de la bibliotheque standard : numpy, pyproj, pydcs (par render/geo.py), matplotlib (image).
"""
import argparse
import csv
import gzip
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import couches          # noqa: E402
import gn4              # noqa: E402
import sup5             # noqa: E402

THEATRES = {                       # theatre -> (nom de l'aerodrome du controle, cle pydcs du module)
    'Syria': 'Aleppo',
    'GermanyColdWar': 'Mahlwinkel',
    'Caucasus': 'Kutaisi',
}
DECIMALES = 7
SKIP = ('MGRS', 'GeoName')        # comptes, jamais exportes
TOL_COUCHE = 0.001                # deux couches a moins de 0,1 % l'une de l'autre sont a egalite : on prend la plus basse

LIGNES_CLASSES = {'routes': ('autoroute', 'principale', 'secondaire', 'piste', 'inconnue'),
                  'cours_eau': ('fleuve', 'riviere', 'inconnue')}


# ----------------------------------------------------------------------------- entrees

def importer_geo(geo):
    sys.path.insert(0, str(Path(geo).resolve()))
    from render import geo as g             # noqa: E402
    return g


def lire_towns(path):
    """towns.lua : liste ordonnee de (nom, latitude, longitude, texte_latitude, texte_longitude)."""
    text = Path(path).read_text(encoding='utf-8')
    out = []
    for m in re.finditer(r'\["((?:[^"\\]|\\.)*)"\]\s*=\s*\{\s*latitude\s*=\s*(-?[\d.]+)\s*,\s*longitude\s*=\s*(-?[\d.]+)', text):
        out.append((m.group(1).replace('\\"', '"'), float(m.group(2)), float(m.group(3)), m.group(2), m.group(3)))
    return out


# ----------------------------------------------------------------------------- choix de la couche

def mesure_bloc(sup, o, world):
    """(segments ou triangles, longueur m ou aire m2) d'un bloc."""
    if o.primitive == 'LINELIST':
        L = 0.0
        for i in range(0, len(o.indices), 2):
            a, b = world[o.indices[i]], world[o.indices[i + 1]]
            L += math.hypot(a[0] - b[0], a[1] - b[1])
        return len(o.indices) // 2, L
    A = 0.0
    for i in range(0, len(o.indices), 3):
        A += abs(couches._aire2(world[o.indices[i]], world[o.indices[i + 1]], world[o.indices[i + 2]])) / 2.0
    return len(o.indices) // 3, A


def analyser(sup):
    """Par (nom, couleur, primitive, couche) : blocs, elements, sommets, mesure, etendue. Garde les coordonnees monde."""
    stats = {}
    monde = {}
    off = {}
    for g in sup.groups:
        off.setdefault((g.layer, g.index), g.origin)
    for o in sup.objects:
        ox, oz = off[(o.layer, o.group)]
        v = o.vertices
        w = [(v[3 * i] + ox, v[3 * i + 2] + oz) for i in range(len(v) // 3)]
        monde[o.rank] = w
        n, m = mesure_bloc(sup, o, w)
        k = (o.name, o.params['colorIndex'], o.primitive, o.layer)
        s = stats.setdefault(k, {'blocs': 0, 'elements': 0, 'sommets': 0, 'mesure': 0.0,
                                 'xmin': 1e18, 'xmax': -1e18, 'zmin': 1e18, 'zmax': -1e18})
        s['blocs'] += 1
        s['elements'] += n
        s['sommets'] += len(w)
        s['mesure'] += m
        if w:
            s['xmin'] = min(s['xmin'], min(p[0] for p in w))
            s['xmax'] = max(s['xmax'], max(p[0] for p in w))
            s['zmin'] = min(s['zmin'], min(p[1] for p in w))
            s['zmax'] = max(s['zmax'], max(p[1] for p in w))
    return stats, monde


def couche_retenue(stats):
    """Pour chaque (nom, couleur, primitive) : la couche la plus complete (mesure maximale ; a egalite a 0,1 % pres, la plus basse)."""
    best = {}
    for (name, col, prim, layer), s in stats.items():
        k = (name, col, prim)
        best.setdefault(k, []).append((layer, s['mesure']))
    out = {}
    for k, lst in best.items():
        top = max(m for _, m in lst)
        out[k] = min(l for l, m in lst if m >= top * (1 - TOL_COUCHE))
    return out


def fichier_de(name, prim):
    if name == 'Road' and prim == 'LINELIST':
        return 'routes'
    if name == 'Rail' and prim == 'LINELIST':
        return 'rail'
    if name == 'River' and prim == 'LINELIST':
        return 'cours_eau'
    if name == 'Town' and prim == 'TRI':
        return 'agglomerations'
    if name in ('Road', 'Rail', 'River', 'Town'):
        return f'autres_{name}_{prim}'
    return f'autres_{name}'


# ----------------------------------------------------------------------------- GeoJSON

def fmt(v):
    return f'{v:.{DECIMALES}f}'


def serialiser(features, lonlat):
    """features : liste de dict {props, type, coords} ou coords = structure de listes de (x, z) ; lonlat(points) -> [(lon, lat)]."""
    flat = []

    def collect(c):
        if isinstance(c, tuple):
            flat.append(c)
        else:
            for e in c:
                collect(e)

    for f in features:
        collect(f['coords'])
    conv = lonlat(flat)
    it = iter(conv)

    def build(c):
        if isinstance(c, tuple):
            lon, lat = next(it)
            return f'[{fmt(lon)},{fmt(lat)}]'
        return '[' + ','.join(build(e) for e in c) + ']'

    parts = []
    for f in features:
        p = f['props']
        props = json.dumps(p, ensure_ascii=False, separators=(',', ':'))
        parts.append(f'{{"type":"Feature","id":{p["id"]},"properties":{props},'
                     f'"geometry":{{"type":"{f["type"]}","coordinates":{build(f["coords"])}}}}}')
    return '{"type":"FeatureCollection","features":[' + ',\n'.join(parts) + ']}\n'


def ecrire_gz(path, text):
    raw = text.encode('utf-8')
    with open(path, 'wb') as fh:
        with gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0, compresslevel=6) as gz:
            gz.write(raw)
    return len(raw)


# ----------------------------------------------------------------------------- controles de coordonnees

def controle_mgrs(sup, monde, geo, P):
    """Chaque sommet des blocs MGRS (couches 0 et 1, puis les autres) est sur une ligne de la grille UTM de 10 km :
    ecart = distance a la ligne la plus proche (fuseau du sommet ou voisin)."""
    import numpy as np
    from pyproj import CRS, Transformer
    res = {}
    for layer in range(sup.n_layers):
        xs, zs = [], []
        for o in sup.objects:
            if o.name == 'MGRS' and o.layer == layer:
                for x, z in monde[o.rank]:
                    xs.append(x)
                    zs.append(z)
        if not xs:
            continue
        lat, lon = P._fwd.transform(np.array(xs), np.array(zs))
        lat, lon = np.asarray(lat), np.asarray(lon)
        z0 = np.floor((lon + 180) / 6).astype(int) + 1
        best = np.full(len(xs), 1e18)
        for dz in (-1, 0, 1):
            zone = z0 + dz
            for zn in np.unique(zone):
                m = zone == zn
                tr = Transformer.from_crs(CRS('WGS84'), CRS.from_epsg((32600 if lat[m][0] >= 0 else 32700) + int(zn)), always_xy=True)
                e, n = tr.transform(lon[m], lat[m])
                de = np.abs((e + 5000) % 10000 - 5000)
                dn = np.abs((n + 5000) % 10000 - 5000)
                best[m] = np.minimum(best[m], np.minimum(de, dn))
        res[str(layer)] = {'points': int(len(xs)), 'ecart_moyen_m': round(float(best.mean()), 4),
                           'ecart_max_m': round(float(best.max()), 3), 'points_a_plus_de_50_m': int((best > 50).sum())}
    return res


def controle_gn4_towns(g4, towns, P):
    """Chaque lieu de towns.lua cherche, parmi les noms de gn4 de meme nom, le plus proche (en x, z)."""
    par_nom = defaultdict(list)
    for n in g4.names:
        par_nom[n.name].append(n)
    d = []
    absents = []
    for name, lat, lon, _, _ in towns:
        x, z = P.to_xz(lat, lon)
        c = par_nom.get(name)
        if not c:
            absents.append(name)
            continue
        d.append(min(math.hypot(n.x - x, n.z - z) for n in c))
    if not d:
        return {'points': 0}
    return {'points': len(d), 'ecart_moyen_m': round(sum(d) / len(d), 4), 'ecart_max_m': round(max(d), 3),
            'points_a_plus_de_50_m': sum(1 for v in d if v > 50), 'lieux_de_towns_lua_absents_de_gn4': len(absents),
            'absents_exemples': absents[:5]}


# ----------------------------------------------------------------------------- image de controle

COULEURS = {'routes': '#d62728', 'rail': '#4d4d4d', 'cours_eau': '#1f77b4', 'agglomerations': '#ff9f1c',
            'autres_ELT': '#c51b8a', 'autres_Line': '#7f7f7f', 'autres_Undef': '#2ca02c', 'autres_Building': '#a6761d',
            'autres_Runway': '#ff1493', 'autres_Road_TRI': '#8c564b', 'MGRS': '#bdbdbd', 'GeoName': '#17becf'}


def image_controle(path, theatre, base, centre, geom, towns_xz, piste, demi=15000.0):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection, PolyCollection
    cx, cz = centre
    fig = plt.figure(figsize=(16, 16), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(cz - demi, cz + demi)
    ax.set_ylim(cx - demi, cx + demi)
    ax.set_aspect('equal')
    ax.set_facecolor('white')
    ax.tick_params(labelsize=9)
    handles = []
    import matplotlib.lines as mlines
    import matplotlib.patches as mpatches
    for nom in sorted(geom, key=lambda n: (geom[n]['kind'] != 'poly', n)):
        g = geom[nom]
        col = COULEURS.get(nom, '#000000')
        if g['kind'] == 'poly':
            rings = [[(z, x) for x, z in r] for r in g['rings'] if r]
            if rings:
                ax.add_collection(PolyCollection(rings, facecolors=col, alpha=0.35, edgecolors=col, linewidths=0.6))
            handles.append(mpatches.Patch(facecolor=col, alpha=0.5, edgecolor=col, label=f'{nom} ({len(rings)})'))
        else:
            ls = [[(z, x) for x, z in l] for l in g['lines'] if len(l) > 1]
            if ls:
                lw = 0.5 if nom in ('MGRS', 'autres_Line') else 1.3
                ax.add_collection(LineCollection(ls, colors=col, linewidths=lw))
            handles.append(mlines.Line2D([], [], color=col, lw=2, label=f'{nom} ({len(ls)})'))
    for nm, x, z in towns_xz:
        ax.plot([z], [x], 'o', color='black', ms=3, zorder=5)
        ax.annotate(nm, (z, x), xytext=(3, 3), textcoords='offset points', fontsize=8, zorder=6)
    handles.append(mlines.Line2D([], [], color='black', marker='o', ms=4, lw=0, label='villes de towns.lua'))
    if piste:
        (x0, z0), (x1, z1), label = piste
        ax.plot([z0, z1], [x0, x1], color='black', lw=3.5, zorder=7, solid_capstyle='butt')
        handles.append(mlines.Line2D([], [], color='black', lw=3.5, label=label))
    ax.legend(handles=handles, loc='upper left', fontsize=11, framealpha=0.92, title=f'{theatre} - {base} (30 km) - repere DCS : x nord, z est')
    ax.grid(True, color='#cccccc', lw=0.3)
    fig.savefig(path, dpi=100)
    plt.close(fig)


# ----------------------------------------------------------------------------- un theatre

def exporter_theatre(theatre, jeu, geo, sortie, verbose=True):
    import numpy as np
    log = (lambda *a: print(*a, flush=True)) if verbose else (lambda *a: None)
    carte = Path(jeu) / 'Mods' / 'terrains' / theatre / 'map'
    out = Path(sortie) / theatre
    out.mkdir(parents=True, exist_ok=True)
    g = importer_geo(geo)
    P = g.Projection.for_theatre(theatre)

    log(f'[{theatre}] lecture sup5 / gn4')
    sup = sup5.read(carte / f'{theatre}.sup5')
    g4 = gn4.read(carte / f'{theatre}.gn4')
    towns = lire_towns(carte / 'towns.lua')

    def lonlat(points):
        if not points:
            return []
        a = np.array(points, dtype=float)
        lat, lon = P._fwd.transform(a[:, 0], a[:, 1])
        return list(zip(np.asarray(lon).tolist(), np.asarray(lat).tolist()))

    stats, monde = analyser(sup)
    retenue = couche_retenue(stats)
    noms_blocs = Counter(o.name for o in sup.objects)

    # ---- noms.csv, noms_gn4.csv
    with open(out / 'noms.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        w.writerow(['nom', 'lat', 'lon', 'type'])
        for nm, _, _, tl, tn in towns:
            w.writerow([nm, tl, tn, ''])
    lon_lat = lonlat([(n.x, n.z) for n in g4.names])
    with open(out / 'noms_gn4.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        w.writerow(['nom', 'categorie', 'x', 'z', 'lat', 'lon'])
        for n, (lo, la) in zip(g4.names, lon_lat):
            w.writerow([n.name, n.category, f'{n.x:.2f}', f'{n.z:.2f}', fmt(la), fmt(lo)])

    # ---- geometries par fichier
    cles_par_fichier = defaultdict(list)           # nom de fichier -> [(nom, couleur, primitive)]
    for (name, col, prim) in sorted(retenue):
        if name in SKIP:
            continue
        cles_par_fichier[fichier_de(name, prim)].append((name, col, prim))
    for requis in ('routes', 'rail', 'cours_eau', 'agglomerations'):
        cles_par_fichier.setdefault(requis, [])

    resume_f = {}
    geom_img = {}
    classes = sup5.CLASSES
    couches_candidates = defaultdict(list)
    for (name, col, prim, layer) in stats:
        couches_candidates[(name, col, prim)].append(layer)
    for fich, cles in sorted(cles_par_fichier.items()):
        features = []
        par_couleur = {}
        choix = {}
        for (name, col, prim) in sorted(cles):
            if prim == 'LINELIST':
                layer = retenue[(name, col, prim)]
                blocs = [o for o in sup.objects if o.name == name and o.params['colorIndex'] == col and o.primitive == prim and o.layer == layer]
                segs = []
                for o in blocs:
                    w = monde[o.rank]
                    for i in range(0, len(o.indices), 2):
                        segs.append((o.rank, w[o.indices[i]], w[o.indices[i + 1]]))
                lignes, st = couches.construire_lignes(segs)
                km = sum(math.hypot(a[0] - b[0], a[1] - b[1]) for _, pts in lignes for a, b in zip(pts, pts[1:])) / 1000.0
                for rank, pts in lignes:
                    features.append({'rank': rank, 'props': {'couleur': col, 'bloc': rank}, 'type': 'LineString', 'coords': pts})
                par_couleur[col] = {'primitive': prim, 'couche_source': layer, 'blocs': len(blocs), 'elements': len(lignes),
                                    'km': round(km, 3), 'decoupe': st}
            else:
                # polygones : la couche qui ferme tous ses contours et couvre la plus grande aire (union des triangles)
                essais = {}
                for layer in sorted(couches_candidates[(name, col, prim)]):
                    blocs = [o for o in sup.objects if o.name == name and o.params['colorIndex'] == col and o.primitive == prim and o.layer == layer]
                    tris = []
                    for o in blocs:
                        w = monde[o.rank]
                        for i in range(0, len(o.indices), 3):
                            tris.append((o.rank, (w[o.indices[i]], w[o.indices[i + 1]], w[o.indices[i + 2]])))
                    polys, ouv, st = couches.construire_polygones(tris)
                    aire = sum(couches.aire_anneau(p[0][:-1]) - sum(abs(couches.aire_anneau(h[:-1])) for h in p[1:]) for _, pl in polys for p in pl)
                    essais[layer] = (polys, ouv, st, aire, len(blocs))
                bonnes = [l for l, e in essais.items() if e[2]['anneaux_ouverts'] == 0] or sorted(essais, key=lambda l: essais[l][2]['anneaux_ouverts'])[:1]
                top = max(essais[l][3] for l in bonnes)
                layer = min(l for l in bonnes if essais[l][3] >= top * (1 - TOL_COUCHE))
                polys, ouv, st, aire, nblocs = essais[layer]
                for rank, pl in polys:
                    if len(pl) == 1:
                        features.append({'rank': rank, 'props': {'couleur': col, 'bloc': rank}, 'type': 'Polygon', 'coords': pl[0]})
                    else:
                        features.append({'rank': rank, 'props': {'couleur': col, 'bloc': rank}, 'type': 'MultiPolygon', 'coords': pl})
                for rank, pts in ouv:                     # contours qui ne se ferment pas : gardes en lignes
                    features.append({'rank': rank, 'props': {'couleur': col, 'bloc': rank}, 'type': 'LineString', 'coords': pts})
                par_couleur[col] = {'primitive': prim, 'couche_source': layer, 'blocs': nblocs, 'elements': len(polys) + len(ouv),
                                    'km2': round(aire / 1e6, 4), 'contours_ouverts_en_lignes': len(ouv), 'decoupe': st,
                                    'couches_essayees': {str(l): {'aire_union_km2': round(e[3] / 1e6, 3), 'polygones': len(e[0]), 'contours_ouverts': e[2]['anneaux_ouverts']} for l, e in sorted(essais.items())}}
            choix[col] = layer
        forme_agglo = None
        if fich == 'agglomerations' and features:
            forme_agglo = 'polygones' if all(f['type'] != 'LineString' for f in features) else 'lignes'
        features.sort(key=lambda f: (f['rank'], f['props']['couleur']))
        for i, f in enumerate(features, 1):
            f['props'] = {'id': i, 'couleur': f['props']['couleur'],
                          **({'classe': _classe(fich, f['props']['couleur'], classes)} if fich in LIGNES_CLASSES else {}),
                          'bloc': f['props']['bloc']}
        text = serialiser(features, lonlat)
        nb = ecrire_gz(out / f'{fich}.geojson.gz', text)
        resume_f[f'{fich}.geojson.gz'] = {
            'elements': len(features), 'geometries': dict(Counter(f['type'] for f in features)), 'octets_non_compresses': nb,
            **({'agglomerations': forme_agglo} if forme_agglo else {}),
            'couleur': par_couleur,
            **({'note': "aucun bloc de ce nom dans le sup5 de ce theatre : collection vide"} if not cles else {}),
        }
        log(f'[{theatre}] {fich}: {len(features)} elements, {nb/1e6:.1f} Mo (non compresse)')
        geom_img[fich] = features

    # ---- controles
    ctrl = {'mgrs_grille_utm_10km': controle_mgrs(sup, monde, g, P), 'gn4_towns_lua': controle_gn4_towns(g4, towns, P)}
    # les lieux de noms.csv : position identique a towns.lua (texte recopie)
    ctrl['noms_csv'] = {'lignes': len(towns), 'positions': 'recopiees telles quelles de towns.lua'}

    # ---- etendue
    root = sup.footers[0].tree[0]
    xs = (root[0], root[3])
    zs = (root[2], root[5])
    corners = lonlat([(xs[0], zs[0]), (xs[0], zs[1]), (xs[1], zs[0]), (xs[1], zs[1])])
    etendue = {'x': [round(xs[0], 1), round(xs[1], 1)], 'z': [round(zs[0], 1), round(zs[1], 1)],
               'lat': [round(min(c[1] for c in corners), 4), round(max(c[1] for c in corners), 4)],
               'lon': [round(min(c[0] for c in corners), 4), round(max(c[0] for c in corners), 4)]}

    # ---- types
    types = {}
    for (name, col, prim, layer), s in sorted(stats.items()):
        t = types.setdefault(name, {'blocs': 0, 'par_couche_et_couleur': []})
        t['blocs'] += s['blocs']
        t['par_couche_et_couleur'].append({
            'couche': layer, 'couleur': col, 'primitive': prim, 'blocs': s['blocs'],
            ('segments' if prim == 'LINELIST' else 'triangles'): s['elements'], 'sommets': s['sommets'],
            ('longueur_km' if prim == 'LINELIST' else 'aire_km2'): round(s['mesure'] / (1000.0 if prim == 'LINELIST' else 1e6), 3),
            'etendue_xz': [round(s['xmin'], 1), round(s['xmax'], 1), round(s['zmin'], 1), round(s['zmax'], 1)],
            'retenue_pour_export': retenue.get((name, col, prim)) == layer and name not in SKIP})

    # ---- image
    base = THEATRES[theatre]
    ap = _aerodrome(theatre, base)
    centre = (ap['x'], ap['z'])
    demi = 15000.0
    fen = lambda p: abs(p[0] - centre[0]) <= demi * 1.1 and abs(p[1] - centre[1]) <= demi * 1.1
    geom = {}
    for fich, feats in geom_img.items():
        if not feats:
            continue
        if any(f['type'] != 'LineString' for f in feats):
            rings = []
            for f in feats:
                if f['type'] == 'LineString':
                    polys = [[f['coords']]]
                elif f['type'] == 'Polygon':
                    polys = [f['coords']]
                else:
                    polys = f['coords']
                for poly in polys:
                    for ring in poly:
                        if any(fen(p) for p in ring):
                            rings.append(ring)
            geom[fich] = {'kind': 'poly', 'rings': rings}
        else:
            geom[fich] = {'kind': 'line', 'lines': [f['coords'] for f in feats if any(fen(p) for p in f['coords'])]}
    for name, layer_pref in (('MGRS', 1), ('GeoName', 0)):
        blocs = [o for o in sup.objects if o.name == name and o.layer == layer_pref]
        if name == 'MGRS':
            ls = []
            for o in blocs:
                w = monde[o.rank]
                for i in range(0, len(o.indices), 2):
                    a, b = w[o.indices[i]], w[o.indices[i + 1]]
                    if fen(a) or fen(b):
                        ls.append([a, b])
            geom[name] = {'kind': 'line', 'lines': ls}
        else:
            rings = []
            for o in blocs:
                w = monde[o.rank]
                for i in range(0, len(o.indices), 3):
                    t = [w[j] for j in o.indices[i:i + 3]]
                    if fen(t[0]):
                        rings.append(t)
            geom[name] = {'kind': 'poly', 'rings': rings}
    dans_fenetre = {}
    for fich in ('routes', 'cours_eau'):
        acc = defaultdict(lambda: [0, 0.0])
        for f in geom_img.get(fich, []):
            if f['type'] != 'LineString':
                continue
            L = 0.0
            for a, b in zip(f['coords'], f['coords'][1:]):
                mx, mz = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                if abs(mx - centre[0]) <= demi and abs(mz - centre[1]) <= demi:
                    L += math.hypot(a[0] - b[0], a[1] - b[1])
            if L:
                acc[f['props']['couleur']][0] += 1
                acc[f['props']['couleur']][1] += L / 1000.0
        dans_fenetre[fich] = {c: {'elements': v[0], 'km': round(v[1], 2)} for c, v in sorted(acc.items())}
    tx = []
    for nm, lat, lon, _, _ in towns:
        x, z = P.to_xz(lat, lon)
        if abs(x - centre[0]) <= demi and abs(z - centre[1]) <= demi:
            tx.append((nm, x, z))
    piste = None
    if ap['pistes']:
        h = ap['pistes'][0]
        L = 2400.0
        hx, hz = math.cos(math.radians(h)), math.sin(math.radians(h))
        piste = ((centre[0] - hx * L / 2, centre[1] - hz * L / 2), (centre[0] + hx * L / 2, centre[1] + hz * L / 2),
                 f'piste pydcs {ap["nom"]} (cap {h:03d}/{(h + 180) % 360:03d}, 2 400 m conventionnels)')
    image_controle(out / f'controle_{base}.png', theatre, base, centre, geom, tx, piste, demi)

    # observation : pistes de Caucasus (blocs Runway) autour des aerodromes de pydcs
    obs = _obs_pistes(theatre, sup, monde, retenue)

    resume = {
        'theatre': theatre,
        'sup5': {'octets_lus': sup.n_bytes, 'octets_fichier': (carte / f'{theatre}.sup5').stat().st_size, 'couches': sup.n_layers,
                 'groupes_par_couche': [sum(1 for g_ in sup.groups if g_.layer == l) for l in range(sup.n_layers)],
                 'blocs': len(sup.objects), 'blocs_par_nom': dict(sorted(noms_blocs.items())),
                 'blocs_par_nom_et_couche': {n: dict(sorted(Counter(o.layer for o in sup.objects if o.name == n).items())) for n in sorted(noms_blocs)},
                 'non_decode_octets': sup.non_decode},
        'gn4': {'octets_lus': g4.n_bytes, 'octets_fichier': (carte / f'{theatre}.gn4').stat().st_size, 'noms': len(g4.names),
                'noms_par_couche': [len(l.order) for l in g4.layers], 'non_decode_octets': g4.non_decode},
        'etendue': etendue,
        'types': types,
        'fichiers_geojson': resume_f,
        'controle_coordonnees': ctrl,
        'observations': obs,
        'image': {'fichier': f'controle_{base}.png', 'aerodrome': ap['nom'], 'centre_xz': [round(centre[0], 1), round(centre[1], 1)],
                  'cote_m': 2 * demi, 'pistes_pydcs': ap['pistes'],
                  'par_couleur_dans_la_fenetre': dans_fenetre},
    }
    (out / 'resume.json').write_text(json.dumps(resume, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    log(f'[{theatre}] resume.json ecrit')
    return resume


def _classe(fich, couleur, classes):
    return classes.get(fich, {}).get(couleur, 'inconnue')


def _aerodrome(theatre, nom):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    mod = {'Syria': ('dcs.terrain.syria', 'Syria'), 'GermanyColdWar': ('dcs.terrain.germany', 'Germany'),
           'Caucasus': ('dcs.terrain.caucasus', 'Caucasus')}[theatre]
    import importlib
    t = getattr(importlib.import_module(mod[0]), mod[1])()
    a = t.airports[nom]
    return {'nom': nom, 'x': float(a.position.x), 'z': float(a.position.y),
            'pistes': [int(r.main.heading) for r in a.runways]}


def _obs_pistes(theatre, sup, monde, retenue):
    keys = [k for k in retenue if k[0] == 'Runway']
    if not keys:
        return {'runway': 'aucun bloc Runway dans ce theatre'}
    import importlib
    mod = {'Syria': ('dcs.terrain.syria', 'Syria'), 'GermanyColdWar': ('dcs.terrain.germany', 'Germany'),
           'Caucasus': ('dcs.terrain.caucasus', 'Caucasus')}[theatre]
    t = getattr(importlib.import_module(mod[0]), mod[1])()
    layer = retenue[keys[0]]
    pts = [(p, o.rank) for o in sup.objects if o.name == 'Runway' and o.layer == layer for p in monde[o.rank]]
    res = []
    for nom, a in t.airports.items():
        d = min(math.hypot(p[0] - a.position.x, p[1] - a.position.y) for p, _ in pts)
        if d < 3000:
            res.append((nom, round(d, 1)))
    res.sort(key=lambda r: r[1])
    return {'runway': {'couche': layer, 'aerodromes_pydcs_a_moins_de_3_km_d_un_sommet_Runway': res,
                       'note': "distance du point de reference de l'aerodrome (pydcs) au sommet Runway le plus proche"}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--jeu', required=True)
    ap.add_argument('--geo', required=True)
    ap.add_argument('--sortie', required=True)
    ap.add_argument('--theatres', nargs='*', default=list(THEATRES))
    a = ap.parse_args(argv)
    for t in a.theatres:
        exporter_theatre(t, a.jeu, a.geo, a.sortie)


if __name__ == '__main__':
    main()
