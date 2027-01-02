"""Descripteurs des theatres de fonds_dcs.py : des donnees, sans logique. Tout ce qui est propre a un theatre est ici ; un
theatre de plus = un descripteur de plus, ajoute a THEATRES."""
from dataclasses import dataclass

import classif as C


@dataclass(frozen=True)
class Theatre:
    nom: str                     # nom DCS : fichiers du jeu, projection, render/data/game/<nom>.json
    cle: str                     # cle d'edition (`theatre` du manifeste)
    tuiles: str                  # dossier des tuiles : <tuiles>/<ce dossier>/13/<x>/<y>.png
    navaids: str                 # fichier de downloads/navaids/
    couleurs_rail: tuple         # couleurs (`colorIndex`) des blocs `Road` du .sup5 qui sont de la voie ferree
    agglomerations_tuiles: bool  # agglomerations lues dans les tuiles (bati), et non dans les blocs `Town` du .sup5
    cadre_f10: tuple             # ((x_min, x_max), (z_min, z_max)) : bord de l'image F10 a retirer ; None : rien
    transparent_hors_jeu: bool   # un pixel transparent d'une tuile est hors du jeu : ne vote pas, n'est jamais rempli
    reste_au_plus_proche: bool   # un pixel hors classe sans voisin classe prend la classe la plus proche (sinon AUTRE)
    ouvrir_vegetation: bool      # la vegetation de moins de 3 px de large est hors classe (lignes fines de la carte)
    frontieres: tuple            # couples (nom de bloc du .sup5, couleur) qui sont des frontieres
    couleurs: tuple              # regles (classe, (canal 'h', 's' ou 'v', comparaison, borne)...) : la derniere qui
                                 # convient l'emporte ; aucune : PARASITE
    decimales_tuiles: int = 7    # decimales des longitudes et latitudes des couches tirees des tuiles
    mers: tuple = ()             # points (longitude, latitude) : la piece d'eau qui en contient un est `mer`


# Domaines HSV de Syria (H en degres, S et V de 0 a 1), mesures sur quatre zones de reference.
# vegetation : teintes olive a vert (H 47-90) saturees. La vegetation ombree par le relief baisse en V (0,29 a 0,58), pas
#   en teinte ; l'ocre du relief reste a H 34-44. Le trait de courbe de niveau clair sur la foret garde la teinte olive.
# eau : le bleu-vert de la mer et des lacs (H 184,7 ; S 0,75 ; V 0,54) ; le bleu franc des icones (H 240) n'en est pas.
# autre : les teintes chaudes (orange urbain H 34 ; ocre du relief H 34-44 ; champs et sol clair H 43-46).
COULEURS_SYRIA = (
    (C.AUTRE, ('h', '>=', 20.0), ('h', '<', 47.0), ('s', '>=', 0.25), ('v', '>=', 0.20)),
    (C.VEGETATION, ('h', '>=', 47.0), ('h', '<=', 90.0), ('s', '>=', 0.40), ('v', '>=', 0.12)),
    (C.EAU, ('h', '>=', 165.0), ('h', '<=', 215.0), ('s', '>=', 0.35), ('v', '>=', 0.25)),
)

# Domaines HSV du Caucase. Vegetation et sol ne different que par V, avec un creux entre 0,55 et 0,59.
COULEURS_CAUCASUS = (
    (C.AUTRE, ('h', '>=', 15.0), ('h', '<=', 140.0), ('s', '<', 0.62), ('v', '>=', 0.585)),     # sol, du vert au jaune
    (C.AUTRE, ('s', '<', 0.15), ('v', '>', 0.80)),                                              # blanc des sommets
    (C.VEGETATION, ('h', '>=', 105.0), ('h', '<=', 135.0), ('s', '>=', 0.25), ('v', '>=', 0.50), ('v', '<', 0.575)),
    (C.EAU, ('h', '>=', 180.0), ('h', '<=', 200.0), ('s', '>=', 0.25), ('v', '>=', 0.65)),
    (C.BATI, ('h', '>=', 30.0), ('h', '<=', 45.0), ('s', '>=', 0.85), ('v', '>=', 0.65)),
)

SYRIA = Theatre(
    nom='Syria', cle='syria', tuiles='alt-syria', navaids='Syria.json', couleurs_rail=(), agglomerations_tuiles=False,
    # Bord exterieur de l'image de la carte F10 de Syria, mesure sur l'edition syria-20261217 (les sommets du lisere d'eau
    # fictif qui en fait le tour), en metres DCS (x vers le nord, z vers l'est). Les limites de pydcs ne conviennent pas.
    cadre_f10=((-500_491.0, 478_729.0), (-701_456.0, 730_783.0)),
    transparent_hors_jeu=False, reste_au_plus_proche=False, ouvrir_vegetation=False, frontieres=(),
    couleurs=COULEURS_SYRIA)

CAUCASUS = Theatre(
    nom='Caucasus', cle='caucasus', tuiles='alt-caucasus', navaids='Caucasus.json', couleurs_rail=('8',),
    agglomerations_tuiles=True, cadre_f10=None, transparent_hors_jeu=True, reste_au_plus_proche=True,
    # sur la carte, le trait fin des lignes `ELT` se mele au sol et prend la teinte du bois
    ouvrir_vegetation=True,
    # les blocs `Undef` de couleur 13 sont les frontieres, tracees en rouge sombre
    frontieres=(('Undef', '13'),), couleurs=COULEURS_CAUCASUS,
    # baie de Karkinit : le bord ouest de la carte la coupe de la mer Noire
    mers=((33.0, 45.8),))

# Domaines HSV de Cold War Germany. Le bois est un vert sature et sombre, le sol un vert pale et clair.
COULEURS_GERMANY = (
    (C.AUTRE, ('h', '>=', 85.0), ('h', '<=', 140.0), ('s', '<', 0.55), ('v', '>=', 0.50)),     # sol
    # gris des aerodromes ; au-dessus de V 0,75 ce sont les noms ecrits en blanc, qui perceraient les bois
    (C.AUTRE, ('s', '<', 0.15), ('v', '>=', 0.50), ('v', '<', 0.75)),
    (C.VEGETATION, ('h', '>=', 65.0), ('h', '<=', 108.0), ('s', '>=', 0.62), ('v', '>=', 0.15), ('v', '<=', 0.50)),
    (C.EAU, ('h', '>=', 175.0), ('h', '<=', 195.0), ('s', '>=', 0.55), ('v', '>=', 0.40)),
    (C.BATI, ('h', '>=', 28.0), ('h', '<=', 42.0), ('s', '>=', 0.50), ('v', '>=', 0.90)),
)

GERMANY = Theatre(
    nom='GermanyColdWar', cle='germanycw', tuiles='alt-germanycoldwar', navaids='GermanyCW.json', couleurs_rail=('11',),
    agglomerations_tuiles=True, cadre_f10=None, transparent_hors_jeu=True, reste_au_plus_proche=True,
    ouvrir_vegetation=True,
    # les blocs `Road` de couleur 12 sont les frontieres de 1980
    frontieres=(('Road', '12'),), couleurs=COULEURS_GERMANY,
    # 0,1 m pres, pour un pixel de 11 a 13 m : le fichier des bois reste sous la limite de taille
    decimales_tuiles=6)

THEATRES = {t.nom: t for t in (SYRIA, CAUCASUS, GERMANY)}
