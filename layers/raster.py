"""Traitement par blocs des tuiles Alt : classes, parasites, polygones de vegetation, d'eau et de bati (en pixels globaux)."""
import time

import numpy as np

import classif as C
import vecteur as V

RAYON_PARASITES = 3
RAYON_OUVERTURE = 1


def charger_region(racine, theatre, grille, tuiles, cache, tx0, tx1, ty0, ty1, avec_rgb=True):
    """Mosaique des tuiles tx0..tx1 x ty0..ty1 (bornes incluses, rognees a l'emprise) : etiquettes (HORS_JEU = 0 la ou la
    tuile manque, et sur un pixel transparent si le descripteur `theatre` le dit) et rgb. Renvoie
    (etiquettes, rgb, u0, v0) ; (u0, v0) = coin haut-gauche en pixels globaux."""
    tx0, tx1 = max(tx0, grille.x0), min(tx1, grille.x1)
    ty0, ty1 = max(ty0, grille.y0), min(ty1, grille.y1)
    w, h = (tx1 - tx0 + 1) * V.TUILE, (ty1 - ty0 + 1) * V.TUILE
    lab = np.zeros((h, w), np.uint8)
    rgb = np.zeros((h, w, 3), np.uint8) if avec_rgb else None
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            if (tx, ty) not in tuiles:
                continue
            t = cache.get((tx, ty))
            if t is None:
                t = V.lire_tuile(racine, theatre.tuiles, grille.z, tx, ty,
                                 lambda rgb: C.classer_rgb(rgb, theatre.couleurs), theatre.transparent_hors_jeu)
                cache[(tx, ty)] = t
            r, c = (ty - ty0) * V.TUILE, (tx - tx0) * V.TUILE
            lab[r:r + V.TUILE, c:c + V.TUILE] = t[0]
            if avec_rgb:
                rgb[r:r + V.TUILE, c:c + V.TUILE] = t[1]
    return lab, rgb, (tx0 - grille.x0) * V.TUILE, (ty0 - grille.y0) * V.TUILE


def classer_region(lab, au_plus_proche=False, ouvrir_vegetation=False):
    """Ouverture de l'eau (et, si `ouvrir_vegetation`, de la vegetation), puis parasites au vote du voisinage ; aucun
    parasite ne reste (voir combler_parasites)."""
    lab = C.ouvrir(lab, C.EAU, RAYON_OUVERTURE)
    if ouvrir_vegetation:
        lab = C.ouvrir(lab, C.VEGETATION, RAYON_OUVERTURE)
    return C.combler_parasites(lab, RAYON_PARASITES, au_plus_proche)


def traiter(racine, theatre, z=13, bloc=8, bornes=None, log=print, verbose_every=25):
    """Produit {'vegetation': [polygones], 'eau': [polygones], 'bati': [polygones]} (polygones en pixels globaux,
    recousus, trous et petits polygones traites) et les comptes de pixels par classe (`hors_classe` : avant le vote).
    `theatre` : descripteur de theatres.py ; `bornes` = (x0, x1, y0, y1) en tuiles pour un essai partiel."""
    grille, tuiles = V.grille_des_tuiles(racine, theatre.tuiles, z)
    if bornes:
        bx0, bx1, by0, by1 = bornes
        tuiles = {t for t in tuiles if bx0 <= t[0] <= bx1 and by0 <= t[1] <= by1}
        grille = V.Grille(z, bx0, bx1, by0, by1)
    classes = (('vegetation', C.VEGETATION), ('eau', C.EAU), ('bati', C.BATI))
    finis = {nom: [] for nom, _ in classes}
    bords = {nom: [] for nom, _ in classes}
    pixels = {'vegetation': 0, 'eau': 0, 'bati': 0, 'autre': 0, 'hors_classe': 0, 'hors_jeu': 0}
    cache = {}
    t0 = time.time()
    nb = 0
    nrows = (grille.y1 - grille.y0 + 1 + bloc - 1) // bloc
    for ib, ty in enumerate(range(grille.y0, grille.y1 + 1, bloc)):
        for tx in range(grille.x0, grille.x1 + 1, bloc):
            brut, rgb, u0, v0 = charger_region(racine, theatre, grille, tuiles, cache, tx - 1, tx + bloc, ty - 1, ty + bloc)
            if not brut.any():
                continue
            lab = classer_region(brut, theatre.reste_au_plus_proche, theatre.ouvrir_vegetation)
            # recadrage sur le bloc : les tuiles tx..tx+bloc-1, ty..ty+bloc-1
            gx0 = max(tx, grille.x0)
            gy0 = max(ty, grille.y0)
            r0, c0 = (gy0 - max(ty - 1, grille.y0)) * V.TUILE, (gx0 - max(tx - 1, grille.x0)) * V.TUILE
            gx1 = min(tx + bloc - 1, grille.x1)
            gy1 = min(ty + bloc - 1, grille.y1)
            h, w = (gy1 - gy0 + 1) * V.TUILE, (gx1 - gx0 + 1) * V.TUILE
            li = lab[r0:r0 + h, c0:c0 + w]
            ri = rgb[r0:r0 + h, c0:c0 + w]
            bu, bv = (gx0 - grille.x0) * V.TUILE, (gy0 - grille.y0) * V.TUILE
            pixels['vegetation'] += int((li == C.VEGETATION).sum())
            pixels['eau'] += int((li == C.EAU).sum())
            pixels['bati'] += int((li == C.BATI).sum())
            pixels['autre'] += int((li == C.AUTRE).sum())
            pixels['hors_jeu'] += int((li == C.HORS_JEU).sum())
            pixels['hors_classe'] += int((brut[r0:r0 + h, c0:c0 + w] == C.PARASITE).sum())
            for nom, code in classes:
                for p in V.polygoniser_bloc(li == code, bu, bv, None if nom == 'eau' else ri):
                    if p['bord']:
                        bords[nom].append(p)
                    else:
                        q = V.combler_et_filtrer(grille, p)
                        if q is not None:
                            finis[nom].append(q)
            nb += 1
        # on libere les rangees de tuiles qui ne serviront plus
        for k in [k for k in cache if k[1] < ty + bloc - 1]:
            del cache[k]
        if verbose_every and (ib % 1 == 0):
            log(f'  rangee de blocs {ib + 1}/{nrows} : {nb} blocs, {time.time() - t0:.0f} s, '
                f'vegetation {len(finis["vegetation"])}+{len(bords["vegetation"])} bord, eau {len(finis["eau"])}+{len(bords["eau"])} bord')
    for nom, _ in classes:
        for p in V.recoudre(bords[nom]):
            q = V.combler_et_filtrer(grille, p)
            if q is not None:
                finis[nom].append(q)
        bords[nom] = []
    return grille, finis, pixels
