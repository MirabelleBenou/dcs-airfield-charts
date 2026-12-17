"""Classification des pixels d'une tuile Alt de Syria : vegetation, eau, autre, parasite.

Module pur (numpy, plus scipy/OpenCV pour le voisinage). Les classes sont des DOMAINES DE TEINTE ET DE SATURATION dans
l'espace HSV (teinte H en degres 0-360, saturation S et valeur V entre 0 et 1), mesures sur les quatre zones de
reference. Aucune liste de couleurs exactes.

Codes des etiquettes (uint8) :
  0 = HORS_JEU   pas de tuile (hors de l'emprise servie) : ne vote pas, n'est jamais rempli ;
  1 = VEGETATION ;  2 = EAU ;  3 = AUTRE (sol, ocre du relief, champs, urbain) ;
  255 = PARASITE  couleur hors de toute classe (traits de routes, de rail, de cours d'eau ; icones ; noms ; pictogrammes).
"""
import numpy as np

HORS_JEU, VEGETATION, EAU, AUTRE, PARASITE = 0, 1, 2, 3, 255

# --- les domaines mesures (HSV) -------------------------------------------------------------------------------------
# vegetation : teintes olive a vert (H 47-90) saturees. La vegetation ombree par le relief baisse en V (0,29 a 0,58), pas
#   en teinte ; l'ocre du relief reste a H 34-44. Le trait de courbe de niveau clair sur la foret garde la teinte olive.
VEG_H = (47.0, 90.0)
VEG_S_MIN = 0.40
VEG_V_MIN = 0.12
# eau : le bleu-vert de la mer et des lacs (H 184,7 ; S 0,75 ; V 0,54) ; le bleu franc des icones (H 240) n'en est pas.
EAU_H = (165.0, 215.0)
EAU_S_MIN = 0.35
EAU_V_MIN = 0.25
# autre : les teintes chaudes (orange urbain H 34 ; ocre du relief H 34-44 ; champs et sol clair H 43-46).
AUTRE_H = (20.0, 47.0)
AUTRE_S_MIN = 0.25
AUTRE_V_MIN = 0.20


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


def classer_rgb(rgb):
    """rgb (..., 3) uint8 -> etiquettes uint8 (VEGETATION, EAU, AUTRE ou PARASITE)."""
    h, s, v = hsv(rgb)
    out = np.full(h.shape, PARASITE, np.uint8)
    out[(h >= AUTRE_H[0]) & (h < AUTRE_H[1]) & (s >= AUTRE_S_MIN) & (v >= AUTRE_V_MIN)] = AUTRE
    out[(h >= VEG_H[0]) & (h <= VEG_H[1]) & (s >= VEG_S_MIN) & (v >= VEG_V_MIN)] = VEGETATION
    out[(h >= EAU_H[0]) & (h <= EAU_H[1]) & (s >= EAU_S_MIN) & (v >= EAU_V_MIN)] = EAU
    return out


def classer_pixel(r, g, b):
    return int(classer_rgb(np.array([[r, g, b]], np.uint8))[0])


def _disque(rayon):
    r = int(rayon)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (xx * xx + yy * yy <= rayon * rayon + 0.5).astype(np.float32)


def combler_parasites(lab, rayon=3):
    """Un pixel PARASITE prend la classe majoritaire (VEGETATION, EAU, AUTRE) des pixels classes de son voisinage de
    `rayon` pixels (disque) ; a egalite, la plus petite etiquette. Un parasite sans voisin classe devient AUTRE
    (trait plus large que le voisinage : route, grand pictogramme). HORS_JEU ne vote pas et reste HORS_JEU."""
    import cv2
    par = lab == PARASITE
    if not par.any():
        return lab
    k = _disque(rayon)
    cnt = []
    for c in (VEGETATION, EAU, AUTRE):
        cnt.append(cv2.filter2D((lab == c).astype(np.float32), -1, k, borderType=cv2.BORDER_CONSTANT))
    cnt = np.stack(cnt)
    best = cnt.argmax(axis=0)
    has = cnt.max(axis=0) > 0.5
    out = lab.copy()
    cls = np.array([VEGETATION, EAU, AUTRE], np.uint8)
    out[par] = np.where(has[par], cls[best[par]], AUTRE)
    return out


def ouvrir_eau(lab, rayon=1):
    """Retire de EAU les structures de moins de 2 * rayon + 1 pixels de large (cours d'eau traces par-dessus la carte,
    de la couleur de la mer) : ces pixels deviennent PARASITE, que `combler_parasites` reprend ensuite."""
    import cv2
    eau = (lab == EAU).astype(np.uint8)
    if not eau.any():
        return lab
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (2 * rayon + 1, 2 * rayon + 1))
    # le bord du bloc ne mange pas l'eau : on replique le bord
    ouvert = cv2.morphologyEx(eau, cv2.MORPH_OPEN, k, borderType=cv2.BORDER_REPLICATE)
    out = lab.copy()
    out[(eau == 1) & (ouvert == 0)] = PARASITE
    return out
