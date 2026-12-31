"""Du raster de classes aux polygones WGS84 : tuiles XYZ web Mercator, traitement par blocs, polygones aux bords de pixels,
recousus entre blocs, trous et petits polygones, sommets colineaires, conversion en longitude et latitude.

Coordonnees de travail : « pixel global » (u, v), entiers, aux COINS des pixels (bord gauche du pixel de colonne u = u),
origine au coin haut-gauche de la tuile (x0, y0) de l'emprise, v vers le bas. Aucun lissage, aucune simplification.
"""
import os

import numpy as np

TUILE = 256
CIRC_M = 40075016.685578488           # circonference equatoriale (m) du web Mercator (EPSG:3857)
HA_M2 = 10000.0


# ----------------------------------------------------------------------------- web Mercator

class Grille:
    """Emprise rectangulaire de tuiles d'un niveau z : colonnes x0..x1, rangees y0..y1 (inclus)."""

    def __init__(self, z, x0, x1, y0, y1):
        self.z, self.x0, self.x1, self.y0, self.y1 = z, x0, x1, y0, y1
        self.n = 2 ** z
        self.larg = (x1 - x0 + 1) * TUILE
        self.haut = (y1 - y0 + 1) * TUILE

    def lonlat(self, u, v):
        """Coins de pixels (u, v) (tableaux ou scalaires) -> (lon, lat) degres WGS84."""
        X = (np.asarray(u, dtype=np.float64) + self.x0 * TUILE) / (self.n * TUILE)
        Y = (np.asarray(v, dtype=np.float64) + self.y0 * TUILE) / (self.n * TUILE)
        lon = X * 360.0 - 180.0
        lat = np.degrees(np.arctan(np.sinh(np.pi * (1.0 - 2.0 * Y))))
        return lon, lat

    def pixel(self, lon, lat):
        """(lon, lat) -> (u, v) flottants (coins de pixels, memes axes)."""
        lon = np.asarray(lon, dtype=np.float64)
        lat = np.radians(np.asarray(lat, dtype=np.float64))
        X = (lon + 180.0) / 360.0
        Y = (1.0 - np.arcsinh(np.tan(lat)) / np.pi) / 2.0
        return X * self.n * TUILE - self.x0 * TUILE, Y * self.n * TUILE - self.y0 * TUILE

    def metres_par_pixel(self, v):
        """Taille d'un pixel (m) a la rangee v (coin) : circonference / (n * 256) * cos(latitude)."""
        _, lat = self.lonlat(0, v)
        return CIRC_M / (self.n * TUILE) * np.cos(np.radians(lat))

    def aire_pixel_m2(self, v):
        return self.metres_par_pixel(v) ** 2

    def emprise_lonlat(self):
        w, n = self.lonlat(0, 0)
        e, s = self.lonlat(self.larg, self.haut)
        return float(w), float(s), float(e), float(n)


def grille_des_tuiles(racine, dossier, z):
    """Lit l'arborescence <racine>/<dossier>/<z>/<x>/<y>.png : emprise et ensemble des tuiles presentes."""
    base = os.path.join(racine, dossier, str(z))
    if not os.path.isdir(base):
        raise FileNotFoundError(f'pas de tuiles au niveau {z} : {base}')
    tuiles = set()
    for d in os.listdir(base):
        if not d.isdigit():
            continue
        for f in os.listdir(os.path.join(base, d)):
            if f.endswith('.png') and f[:-4].isdigit():
                tuiles.add((int(d), int(f[:-4])))
    xs = [t[0] for t in tuiles]
    ys = [t[1] for t in tuiles]
    return Grille(z, min(xs), max(xs), min(ys), max(ys)), tuiles


# ----------------------------------------------------------------------------- tuiles

def lire_tuile(racine, dossier, z, x, y, classer_rgb, transparent_hors_jeu=False):
    """-> (etiquettes uint8 (256, 256), rgb uint8 (256, 256, 3)) ou None si la tuile n'existe pas.
    Une tuile en palette : on ne classe que les entrees de la palette (une table de 256 entrees). Si
    `transparent_hors_jeu`, un pixel transparent (alpha inferieur a 128) est hors du jeu (etiquette 0)."""
    from PIL import Image
    p = os.path.join(racine, dossier, str(z), str(x), f'{y}.png')
    if not os.path.exists(p):
        return None
    im = Image.open(p)
    if im.size != (TUILE, TUILE):
        raise ValueError(f'tuile {p} : {im.size}, 256 x 256 attendu')
    if im.mode == 'P':
        pal = np.array(im.getpalette()[:768] + [0] * max(0, 768 - len(im.getpalette())), np.uint8).reshape(-1, 3)
        idx = np.array(im)
        rgb = pal[idx]
        lut = classer_rgb(pal)
        lab = lut[idx]
    else:
        rgb = np.array(im.convert('RGB'))
        lab = classer_rgb(rgb)
    if transparent_hors_jeu:
        lab[np.array(im.convert('RGBA'))[..., 3] < 128] = 0
    return lab, rgb


# ----------------------------------------------------------------------------- anneaux

def retirer_colineaires(ring):
    """ring : (N, 2) entiers, SANS point de fermeture, ordre cyclique -> meme anneau sans les sommets colineaires avec leurs
    deux voisins (produit vectoriel nul). Aucun sommet de virage n'est touche. Un anneau degenere (moins de 3 sommets
    apres retrait) est rendu tel quel."""
    r = np.asarray(ring, dtype=np.int64)
    if len(r) < 4:
        return r
    prev = np.roll(r, 1, axis=0)
    nxt = np.roll(r, -1, axis=0)
    a = r - prev
    b = nxt - r
    cross = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    dot = a[:, 0] * b[:, 0] + a[:, 1] * b[:, 1]
    keep = ~((cross == 0) & (dot > 0))
    if keep.sum() < 3:
        return r
    return r[keep]


def aire_signee(ring):
    r = np.asarray(ring, dtype=np.float64)
    x, y = r[:, 0], r[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def sans_fermeture(coords):
    c = np.asarray(coords, dtype=np.int64)
    if len(c) > 1 and (c[0] == c[-1]).all():
        c = c[:-1]
    return c


def polygone_pixels(ext, holes):
    return {'ext': ext, 'holes': list(holes)}


def aire_m2(grille, poly):
    """Aire (m2) d'un polygone en pixels : aire en pixels fois l'aire d'un pixel a la rangee moyenne de l'anneau."""
    ext = poly['ext']
    a = abs(aire_signee(ext)) - sum(abs(aire_signee(h)) for h in poly['holes'])
    return a * float(grille.aire_pixel_m2(float(ext[:, 1].mean())))


def combler_et_filtrer(grille, poly, min_m2=HA_M2):
    """Comble les trous de moins de 1 ha ; renvoie None si le polygone fait moins de 1 ha (apres comblement)."""
    keep = []
    for h in poly['holes']:
        a = abs(aire_signee(h)) * float(grille.aire_pixel_m2(float(h[:, 1].mean())))
        if a >= min_m2:
            keep.append(h)
    out = {**poly, 'holes': keep}
    if aire_m2(grille, out) < min_m2:
        return None
    return out


# ----------------------------------------------------------------------------- polygonisation d'un bloc

def polygoniser_bloc(masque, u0, v0, rgb=None):
    """masque : bool (h, w) -> liste de polygones en pixels globaux, un par composante 4-connexe.
    Chaque polygone : {'ext', 'holes', 'n' (pixels), 'rgb' (mediane par canal, ou None), 'bord' (touche le bord du masque)}.
    Les contours suivent les bords de pixels (GDAL polygonize, connectivite 4)."""
    import cv2
    from rasterio import features
    from affine import Affine
    if not masque.any():
        return []
    n, lab = cv2.connectedComponents(masque.astype(np.uint8), connectivity=4, ltype=cv2.CV_32S)
    h, w = masque.shape
    # statistiques par composante
    flat = lab.ravel()
    sel = np.nonzero(flat)[0]
    labs = flat[sel]
    cnt = np.bincount(labs, minlength=n)
    med = None
    if rgb is not None:
        med = np.zeros((n, 3), np.uint8)
        ordre = np.argsort(labs, kind='stable')
        sl = labs[ordre]
        debut = np.searchsorted(sl, np.arange(n))
        fin = np.searchsorted(sl, np.arange(n), side='right')
        pix = rgb.reshape(-1, 3)[sel][ordre]
        for c in range(3):
            col = pix[:, c]
            # mediane par groupe : tri local par (groupe, valeur)
            o2 = np.lexsort((col, sl))
            cs = col[o2]
            m = debut + (fin - debut) // 2
            ok = fin > debut
            med[ok, c] = cs[np.clip(m[ok], 0, len(cs) - 1)]
    transform = Affine(1, 0, u0, 0, 1, v0)
    out = []
    for geom, val in features.shapes(lab, mask=lab > 0, connectivity=4, transform=transform):
        rings = geom['coordinates']
        ext = retirer_colineaires(sans_fermeture(rings[0]))
        holes = [retirer_colineaires(sans_fermeture(r)) for r in rings[1:]]
        k = int(val)
        bord = bool((ext[:, 0].min() == u0) or (ext[:, 0].max() == u0 + w) or (ext[:, 1].min() == v0) or (ext[:, 1].max() == v0 + h))
        out.append({'ext': ext, 'holes': holes, 'n': int(cnt[k]), 'rgb': None if med is None else tuple(int(t) for t in med[k]),
                    'bord': bord})
    return out


# ----------------------------------------------------------------------------- recoudre les polygones coupes

def recoudre(polys):
    """Les polygones de bord de bloc (liste de polygones en pixels) qui se touchent par un cote ne font qu'un : union exacte
    (coordonnees entieres). Renvoie la liste des polygones recousus, avec 'n' somme et 'rgb' = mediane des medianes des
    morceaux, ponderee par leur nombre de pixels (approximation ; exacte si un seul morceau)."""
    import shapely
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from shapely import STRtree
    if not polys:
        return []
    geoms = [Polygon(p['ext'], p['holes']) for p in polys]
    uni = unary_union(geoms)
    parts = [uni] if uni.geom_type == 'Polygon' else list(uni.geoms)
    tree = STRtree(parts)
    pts = shapely.points(np.array([g.representative_point().coords[0] for g in geoms]))
    # morceau -> polygone recousu qui le contient
    q = tree.query(pts, predicate='intersects')
    owner = {}
    for i_pt, i_part in zip(q[0], q[1]):
        owner.setdefault(int(i_pt), int(i_part))
    groupes = {}
    for i, p in enumerate(polys):
        groupes.setdefault(owner.get(i, -1), []).append(p)
    out = []
    for k, part in enumerate(parts):
        mem = groupes.get(k, [])
        ext = retirer_colineaires(sans_fermeture(np.array(part.exterior.coords)))
        holes = [retirer_colineaires(sans_fermeture(np.array(r.coords))) for r in part.interiors]
        n = sum(m['n'] for m in mem)
        rgbs = [m for m in mem if m['rgb'] is not None]
        rgb = None
        if rgbs:
            rgb = tuple(_mediane_ponderee([m['rgb'][c] for m in rgbs], [m['n'] for m in rgbs]) for c in range(3))
        out.append({'ext': ext, 'holes': holes, 'n': n, 'rgb': rgb, 'bord': True})
    return out


def _mediane_ponderee(vals, poids):
    o = sorted(range(len(vals)), key=lambda i: vals[i])
    tot = sum(poids)
    acc = 0
    for i in o:
        acc += poids[i]
        if acc * 2 >= tot:
            return int(vals[i])
    return int(vals[o[-1]])
