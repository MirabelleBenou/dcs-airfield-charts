"""Reperes H1, H2... aux jonctions voie-piste d'une base capturee, pour la 10-9 d'une base sans releve des panneaux du jeu.

Un repere est un endroit ou une voie rejoint une piste : les sorties de l'inventaire (`capture/sorties`, statuts `certaine` et
`rn5_seule`) projetees sur l'axe de chaque piste, les deux cotes d'une traversee n'en faisant qu'un (`REPERE_FUSION_M`). Les reperes
sont numerotes le long de chaque piste depuis le seuil au plus petit cap, puis d'une piste a l'autre. Ce ne sont pas des noms du jeu :
ils tiennent la place des noms de taxiways tant que les panneaux n'ont pas ete lus ; la 10-9 les dessine comme des noms (`compose`).

Chaque repere porte la ligne que suit le placement de son etiquette (`ligne`, coupee a `ENTREE_LONGUEUR_M`) : l'axe de sa sortie la
plus longue, orienté depuis la piste, ou, sans axe, la perpendiculaire a la piste du cote de la sortie.
"""
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .compose import ENTREE_LONGUEUR_M

REPERE_FUSION_M = 90.0                 # deux sorties a 90 m au plus l'une de l'autre le long de l'axe (comparee a la derniere du groupe) : un repere
SUR_AXE_M = 1.0                        # une sortie a moins de 1 m de l'axe de piste n'a pas de cote
STATUTS = ('certaine', 'rn5_seule')    # les seuls statuts de sortie qui donnent un repere
CAPTURE_DIR = Path(__file__).resolve().parent.parent / 'capture'


@dataclass
class Repere:
    nom: str                           # 'H1', 'H2'... uniques sur l'aerodrome
    piste: str                         # nom de la piste ('25R/07L')
    sorties: list                      # ids des sorties du groupe, dans l'ordre le long de la piste
    cotes: list                        # cotes des sorties, tries, sans doublon
    x: float                           # moyenne des x des sorties
    z: float                           # moyenne des z des sorties
    ligne: np.ndarray                  # (n, 2) : la ligne de l'etiquette, depuis la piste, ENTREE_LONGUEUR_M m au plus
    ligne_source: str                  # 'axe' (axe d'une sortie) ou 'perpendiculaire'
    sur_axe: bool = False              # perpendiculaire d'un groupe dont la premiere sortie est a moins de 1 m de l'axe de piste : le cote droit

    def as_dict(self):
        return {'repere': self.nom, 'piste': self.piste, 'sorties': list(self.sorties), 'cotes': list(self.cotes), 'x': self.x, 'z': self.z}


def _num(extremite):
    m = re.match(r'\d+', extremite)
    return int(m.group()) if m else 10 ** 6


def extremite_min(nom):
    """L'extremite au plus petit cap (au plus petit nombre) d'un nom de piste : '25R/07L' -> '07L'."""
    return sorted(nom.split('/'), key=_num)[0]


def sens_numerotation(rw):
    """+1 si l'abscisse `s` le long de l'axe (sens du cap de la piste) va du seuil au plus petit cap vers l'autre bout, -1 sinon."""
    cap = math.degrees(rw.h) % 360.0
    bas = _num(extremite_min(rw.name)) * 10
    return 1 if abs((bas - cap + 540.0) % 360.0 - 180.0) < 90.0 else -1


def _longueur(pts):
    return float(sum(math.dist(a, b) for a, b in zip(pts[:-1], pts[1:])))


def _couper(pts, longueur):
    """Les `longueur` premiers metres de la ligne `pts` (liste de (x, z)) ; la ligne entiere si elle est plus courte."""
    out = [tuple(pts[0])]
    reste = longueur
    for a, b in zip(pts[:-1], pts[1:]):
        d = math.dist(a, b)
        if d >= reste:
            if d > 0:
                k = reste / d
                out.append((a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))
            return out
        out.append(tuple(b))
        reste -= d
    return out


def ligne_du_groupe(rw, groupe, longueur=ENTREE_LONGUEUR_M):
    """(ligne (n, 2), source) de l'etiquette d'un groupe de sorties de la piste `rw` : l'axe de la sortie dont l'axe est le plus long
    (a egalite la premiere du groupe), oriente depuis son extremite la plus proche de l'axe de piste, coupe a `longueur` m ; sans axe
    (sortie `rn5_seule`), de la premiere sortie, perpendiculairement a la piste, du cote ou elle se trouve (le cote droit si elle est a moins de `SUR_AXE_M` de l'axe), sur `longueur` m."""
    axes = [[(float(p[0]), float(p[1])) for p in s.get('axe') or []] for s in groupe]
    axes = [a for a in axes if len(a) >= 2 and _longueur(a) > 0.0]
    if axes:
        axe = max(axes, key=_longueur)                       # le premier a egalite
        if abs(rw.to_st(*axe[-1])[1]) < abs(rw.to_st(*axe[0])[1]):
            axe = axe[::-1]
        return np.array(_couper(axe, longueur), float), 'axe'
    s0 = groupe[0]
    x, z = float(s0['x']), float(s0['z'])
    t = rw.to_st(x, z)[1]
    cote = -1.0 if t <= -SUR_AXE_M else 1.0
    nx, nz = -math.sin(rw.h), math.cos(rw.h)                   # la normale a droite du cap (t > 0)
    return np.array([(x, z), (x + nx * cote * longueur, z + nz * cote * longueur)], float), ('perpendiculaire sur l\'axe' if abs(t) < SUR_AXE_M else 'perpendiculaire')


def reperes_de_inventaire(inv):
    """Les reperes d'un `sorties.Inventaire` (ou de tout objet a `doc['sorties']` et `rws` : des pistes a `name`, `h` (cap, rad) et `to_st`) : [Repere], numerotes H1, H2... sur l'aerodrome."""
    rws = {rw.name: rw for rw in inv.rws}
    sorties = inv.doc['sorties']
    groupes = []                                              # [(piste, [sortie])]
    for nom in sorted(rws, key=extremite_min):                # le nom de l'extremite au plus petit nombre, compare en texte
        rw = rws[nom]
        sens = sens_numerotation(rw)
        ex = [(rw.to_st(s['x'], s['z'])[0], s) for s in sorties if s['piste'] == nom and s['statut'] in STATUTS]
        ex.sort(key=lambda t: sens * t[0])
        cl = []
        for s_abs, s in ex:
            if cl and abs(s_abs - cl[-1][-1][0]) <= REPERE_FUSION_M:
                cl[-1].append((s_abs, s))
            else:
                cl.append([(s_abs, s)])
        groupes += [(nom, [s for _, s in c]) for c in cl]
    out = []
    for i, (nom, g) in enumerate(groupes, 1):
        ligne, source = ligne_du_groupe(rws[nom], g)
        out.append(Repere(f'H{i}', nom, [s['id'] for s in g], sorted({s['cote'] for s in g}),
                          sum(s['x'] for s in g) / len(g), sum(s['z'] for s in g) / len(g), ligne,
                          'perpendiculaire' if source.startswith('perp') else source, source.endswith("l'axe")))
    return out


def rn5_path(cfg, theatre, base):
    """Le .rn5 de la base (`<terrains>/<Theatre>/AirfieldsTaxiways/<Base>.rn5`, casse du nom indifferente), ou None s'il n'existe pas."""
    d = Path(cfg.terrains) / theatre / 'AirfieldsTaxiways'
    p = d / f'{base}.rn5'
    if p.is_file():
        return p
    if d.is_dir():
        for q in sorted(d.glob('*.rn5')):
            if q.stem.lower() == base.lower():
                return q
    return None


def reperes_base(cfg, theatre, base, folder, log=print):
    """Les reperes de la base capturee `base` (dossier de capture `folder`) : l'inventaire de ses sorties (`sorties.inventaire_base`, avec
    son .rn5 s'il existe), puis `reperes_de_inventaire`. Journalise une ligne `reperes : ...`. Une base ecartee par l'inventaire, sans
    sortie utile ou dont l'inventaire echoue n'a aucun repere (la raison est au journal). Retourne la liste des reperes."""
    if str(CAPTURE_DIR) not in sys.path:
        sys.path.insert(0, str(CAPTURE_DIR))
    import rn5 as rn5mod
    import sorties
    path = rn5_path(cfg, theatre, base)
    try:
        r = rn5mod.read(path) if path is not None else None
        if path is None:
            log(f'inventaire des sorties : aucun .rn5 pour {base} dans {Path(cfg.terrains) / theatre / "AirfieldsTaxiways"}')
        inv = sorties.inventaire_base(theatre, base, Path(folder), r)
        if inv.doc.get('ecartee'):
            log(f"reperes : aucun (base ecartee par l'inventaire : {inv.doc['ecartee']})")
            return []
        if not inv.rws:
            log('reperes : aucun (aucune piste)')
            return []
        res = reperes_de_inventaire(inv)
    except Exception as e:  # noqa: BLE001 - un repere manquant ne doit pas faire echouer le rendu de la base
        log(f'reperes : aucun (inventaire des sorties en erreur : {e!r})')
        return []
    for m in res:
        if m.sur_axe:
            log(f"reperes : {m.nom} sur l'axe de piste, cote droit")
    if not res:
        log('reperes : aucun (aucune sortie certaine ni rn5_seule)')
    else:
        log(f'reperes : {len(res)} (H1-H{len(res)})')
    return res
