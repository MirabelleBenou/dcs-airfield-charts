"""Classification des pixels d'une tuile Alt : vegetation, eau, bati, autre, parasite.

Module pur (numpy, plus scipy/OpenCV pour le voisinage). Les classes sont des DOMAINES DE TEINTE ET DE SATURATION dans
l'espace HSV (teinte H en degres 0-360, saturation S et valeur V entre 0 et 1), donnes par le descripteur du theatre
(theatres.py). Aucune liste de couleurs exactes.

Codes des etiquettes (uint8) :
  0 = HORS_JEU   pas de tuile (hors de l'emprise servie), ou pixel transparent sur les theatres qui le disent : ne vote
                 pas, n'est jamais rempli ;
  1 = VEGETATION ;  2 = EAU ;  3 = AUTRE (sol, ocre du relief, champs, urbain) ;  4 = BATI (theatres qui le distinguent) ;
  255 = PARASITE  couleur hors de toute classe (traits de routes, de rail, de cours d'eau ; icones ; noms ; pictogrammes).
"""
import operator

import numpy as np

HORS_JEU, VEGETATION, EAU, AUTRE, BATI, PARASITE = 0, 1, 2, 3, 4, 255
CLASSEES = (VEGETATION, EAU, AUTRE, BATI)         # les classes qui votent ; a egalite, la premiere l'emporte
COMPARAISONS = {'>=': operator.ge, '>': operator.gt, '<=': operator.le, '<': operator.lt}


def hsv(rgb):
    """rgb : tableau (..., 3) uint8 -> (H deg, S, V) float32, memes formes sans le dernier axe."""
    a = np.asarray(rgb, dtype=np.float32) / 255.0
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    d = mx - mn
    with np.errstate(divide='ignore', invalid='ignore'):
        s = np.where(mx > 0, d / mx, 0.0)
        h = np.zeros_like(mx)
        m = d > 0
        rc = np.where(m, (mx - r) / np.where(m, d, 1), 0)
        gc = np.where(m, (mx - g) / np.where(m, d, 1), 0)
        bc = np.where(m, (mx - b) / np.where(m, d, 1), 0)
        h = np.where(mx == r, bc - gc, np.where(mx == g, 2.0 + rc - bc, 4.0 + gc - rc))
    h = (h / 6.0) % 1.0
    h = np.where(m, h, 0.0) * 360.0
    return h.astype(np.float32), s.astype(np.float32), mx.astype(np.float32)


def classer_rgb(rgb, regles):
    """rgb (..., 3) uint8 -> etiquettes uint8. `regles` : les domaines de couleur d'un theatre (theatres.py), la derniere
    qui convient l'emporte ; aucune : PARASITE."""
    canaux = dict(zip('hsv', hsv(rgb)))
    out = np.full(canaux['h'].shape, PARASITE, np.uint8)
    for classe, *bornes in regles:
        convient = True
        for canal, comparaison, borne in bornes:
            convient = convient & COMPARAISONS[comparaison](canaux[canal], borne)
        out[convient] = classe
    return out


def classer_pixel(r, g, b, regles):
    return int(classer_rgb(np.array([[r, g, b]], np.uint8), regles)[0])


def _disque(rayon):
    r = int(rayon)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (xx * xx + yy * yy <= rayon * rayon + 0.5).astype(np.float32)


def combler_parasites(lab, rayon=3, au_plus_proche=False):
    """Un pixel PARASITE prend la classe majoritaire (CLASSEES) des pixels classes de son voisinage de `rayon` pixels
    (disque) ; a egalite, la plus petite etiquette. Un parasite sans voisin classe (trait plus large que le voisinage :
    route, grand pictogramme) devient AUTRE, ou, si `au_plus_proche`, prend la classe du pixel classe le plus proche
    (AUTRE s'il n'y en a aucun). HORS_JEU ne vote pas et reste HORS_JEU."""
    import cv2
    par = lab == PARASITE
    if not par.any():
        return lab
    k = _disque(rayon)
    cnt = []
    for c in CLASSEES:
        cnt.append(cv2.filter2D((lab == c).astype(np.float32), -1, k, borderType=cv2.BORDER_CONSTANT))
    cnt = np.stack(cnt)
    best = cnt.argmax(axis=0)
    has = cnt.max(axis=0) > 0.5
    out = lab.copy()
    cls = np.array(CLASSEES, np.uint8)
    out[par] = np.where(has[par], cls[best[par]], AUTRE)
    if au_plus_proche:
        seuls = par & ~has
        if seuls.any():
            classes = np.isin(lab, cls)
            if classes.any():
                from scipy import ndimage
                iy, ix = ndimage.distance_transform_edt(~classes, return_distances=False, return_indices=True)
                out[seuls] = lab[iy[seuls], ix[seuls]]
    return out


def ouvrir(lab, classe, rayon=1):
    """Retire de `classe` les structures de moins de 2 * rayon + 1 pixels de large (traits de la carte qui ont la couleur
    de la classe : cours d'eau de la couleur de la mer, lignes fines de la teinte du bois) : ces pixels deviennent
    PARASITE, que `combler_parasites` reprend ensuite."""
    import cv2
    masque = (lab == classe).astype(np.uint8)
    if not masque.any():
        return lab
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (2 * rayon + 1, 2 * rayon + 1))
    # le bord du bloc ne mange pas la classe : on replique le bord
    ouvert = cv2.morphologyEx(masque, cv2.MORPH_OPEN, k, borderType=cv2.BORDER_REPLICATE)
    out = lab.copy()
    out[(masque == 1) & (ouvert == 0)] = PARASITE
    return out
