"""Reperes H1, H2... aux jonctions voie-piste d'une base capturee, pour la 10-9 d'une base sans releve des panneaux du jeu.

Un repere est un endroit ou une voie rejoint une piste : les sorties de l'inventaire (`capture/sorties`, statuts `certaine` et
`rn5_seule`) projetees sur l'axe de chaque piste, les deux cotes d'une traversee n'en faisant qu'un (`REPERE_FUSION_M`). Les reperes
sont numerotes le long de chaque piste depuis le seuil au plus petit cap, puis d'une piste a l'autre. Ce ne sont pas des noms du jeu :
ils tiennent la place des noms de taxiways tant que les panneaux n'ont pas ete lus ; la 10-9 les dessine comme des noms (`compose`).

Une meme voie garde un meme identifiant (R1247) : deux jonctions de pistes differentes sont liees quand une seule voie les relie sans
embranchement (`liens_de_inventaire`) ; les liens se composent et les jonctions liees portent le meme nom.

Tous les acces de l'inventaire n'en sont pas : une aire de retournement collee a la piste (`AR3_CONTACT_M`, `AR3_PROFONDEUR_M`), une sortie du jeu
seul sans voie a sa bouche (`BOUCHE_M`) ou contre une autre piste (`BOUCHE_M` : un bout de piste qui finit contre elle) sont retirees
(`retraits_de_inventaire`), et les deux bouches d'une voie courte qui ne fait que relier deux pistes sont liees en un seul acces (`doublons`) ;
une courte liste faite a la main (`data/reperes_liaisons.json`) lie des sorties qu'aucune regle ne lie.

Chaque acces a une piste (R1250) porte sa propre etiquette (`Acces`) : un cote d'une jonction, ou la bretelle d'un lien entre deux pistes
(un seul acces, deux points d'attente). L'acces donne la ligne que suit le placement (`ligne_du_groupe`) et ses points d'attente
(`point_attente`) ; la 10-9 pose l'etiquette hors du revetement, reliee a chaque point d'attente par un trait fin (`compose.acces_labels`).
"""
import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from .compose import ENTREE_LONGUEUR_M, RW_EXT_W

REPERE_FUSION_M = 90.0                 # deux sorties a 90 m au plus l'une de l'autre le long de l'axe (comparee a la derniere du groupe) : un repere
SUR_AXE_M = 1.0                        # une sortie a moins de 1 m de l'axe de piste n'a pas de cote
STATUTS = ('certaine', 'rn5_seule')    # les seuls statuts de sortie qui donnent un repere
CAPTURE_DIR = Path(__file__).resolve().parent.parent / 'capture'


@dataclass
class Acces:
    """Un acces a une piste (R1250) : une etiquette. `bretelle` : la voie d'un lien entre deux pistes (deux sorties, deux points d'attente)."""
    nom: str                           # le nom de l'identifiant ('H3')
    sorties: list                      # ids des sorties de l'acces (la bretelle : les deux sorties du lien, la plus basse d'abord)
    ligne: np.ndarray                  # (n, 2) : la ligne de l'acces (la voie du lien, ou `ligne_du_groupe` du cote), de la piste vers l'exterieur
    ancres: list                       # [(x, z)] : un point d'attente par sortie de la bretelle, un seul sinon
    bretelle: bool = False
    sur_axe: bool = False              # perpendiculaire d'un groupe dont la premiere sortie est a moins de 1 m de l'axe de piste : le cote droit


@dataclass
class Repere:
    nom: str                           # 'H1', 'H2'... uniques sur l'aerodrome
    piste: str                         # nom de la piste ('25R/07L')
    sorties: list                      # ids des sorties du groupe, dans l'ordre le long de la piste
    cotes: list                        # cotes des sorties, tries, sans doublon
    x: float                           # moyenne des x des sorties
    z: float                           # moyenne des z des sorties
    acces: list = field(default_factory=list)      # les `Acces` comptes a cette jonction : un par cote, une bretelle a la premiere jonction qui la rencontre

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


# ---------- les liens entre jonctions de pistes differentes (R1247) ----------
# Deux jonctions de pistes differentes sont liees quand une seule voie les relie, sans embranchement. La voie est le plus court chemin sur
# le revetement de la capture, hors des pistes, d'une bouche de sortie a l'autre ; elle a la largeur que le revetement a le plus souvent le
# long du chemin ; un depart de revetement, sur un cote, au-dela de cette largeur et de ses congés, est un embranchement.
RESEAU_M = 1.0                         # pas de la grille du reseau de voies : la voie la plus etroite de l'inventaire (6 m) y fait 6 cellules
MARGE_M = 150.0                        # la grille deborde de 150 m des bouches et des bouts de piste : un lien direct n'en sort pas
BOUCHE_M = 15.0                        # la bouche d'une sortie : la cellule de voie la plus proche de son point, a 15 m au plus (le point est sur la ligne de contact, a MARGIN_M du bord)
COUT_AXE = 30.0                        # cout d'une cellule : 1 + COUT_AXE / (1 + d)^2, d = distance au bord du revetement (m) : 31 au bord, 1,25 a 10 m ; le chemin suit l'axe de la voie
LARGEUR_CENTILE = 10                   # largeur de la voie = deux fois la demi-largeur du revetement atteinte ou depassee sur 90 % du chemin : les congés, aires et carrefours l'elargissent, jamais ils ne l'amincissent
TUBE_TOL_M = 2.0                       # le tube de la voie deborde de 2 m de sa demi-largeur : precision du bord du revetement (0,5 m/px de la capture, regrille a 1 m) et ecart du chemin a l'axe
BANDE_M = 20.0                         # un depart de revetement est un embranchement s'il se poursuit sur 20 m au-dela du tube (un conge dépasse le bord d'une voie de moins de 20 m ; une voie ou une aire va plus loin)
TOL_GRILLE_M = 1.6                     # erreur de discretisation de la grille (1,6 cellule) : contact avec le tube et fin de la bande
CONGE_M = 50.0                         # zone des conges de raccordement : 50 m autour de chaque bouche, environ deux largeurs d'une voie courante (le graphe .rn5 s'y ramifie aux conges) ; aucun embranchement n'y compte
CUL_DE_SAC_M = 100.0                   # une aire d'attente ou une raquette s'etend a moins de 100 m de sa voie (Konya : 79 m mesures) ; une voie qui mene ailleurs va plus loin (R1253)
ACCES_LIGNE_M = 400.0                  # la ligne d'un acces simple (et de chaque bout d'une bretelle) : 400 m depuis la piste, assez pour y trouver le point d'attente
ATTENTE_M = 30.0                       # le point d'attente d'un acces : 30 m au-dela de la bande interdite de la piste (demi-largeur de la piste + demi-bande de la page), ou le roulage s'arrete avant de s'engager
AR3_CONTACT_M = 150.0                  # aire de retournement : une sortie qui touche la piste sur 150 m au moins (une bretelle : 58 m en mediane, 127 m au 90e centile)
AR3_PROFONDEUR_M = 219.0               # ... et dont le revetement suivi s'arrete a moins de 219 m (la profondeur est plafonnee a 219,5 m : un acces ordinaire l'atteint)
LIAISON_M = 30.0                       # une liaison faite a la main retrouve sa sortie : la plus proche de son point sur sa piste, a 30 m au plus
LIAISONS_JSON = Path(__file__).resolve().parent / 'data' / 'reperes_liaisons.json'      # les liaisons faites a la main : theatre, base, deux sorties (piste, x, z)


def _capture():
    """(rn5, sorties) du dossier capture/ (hors du paquet render) : importes a l'usage."""
    if str(CAPTURE_DIR) not in sys.path:
        sys.path.insert(0, str(CAPTURE_DIR))
    import rn5 as rn5mod
    import sorties
    return rn5mod, sorties


@dataclass
class Lien:
    a: str                             # id de la sortie de depart (de la piste au plus petit nom)
    b: str                             # id de la sortie d'arrivee
    chemin: np.ndarray                 # (n, 2) : la voie partagee de la bouche de a a la bouche de b, en x, z
    largeur_m: float                   # la largeur de la voie


def _reseau(inv, utiles):
    """Le reseau de voies autour des sorties `utiles` : la grille (pas RESEAU_M) du revetement de la capture, sans les pistes (rectangle
    mesure + MARGIN_M). Retourne un dict : x0, z0 (coin), P (revetement), N (voies), dtP (distance au bord du revetement, m), dtN (idem, voies seules)."""
    import cv2
    g, pav = inv.ctx['g'], inv.ctx['pav']
    pts = [(float(s['x']), float(s['z'])) for s in utiles] + [tuple(q) for rw in inv.rws for q in (rw.p0(), rw.p1())]
    x0 = min(q[0] for q in pts) - MARGE_M
    z0 = min(q[1] for q in pts) - MARGE_M
    ni = int((max(q[0] for q in pts) + MARGE_M - x0) / RESEAU_M) + 1
    nj = int((max(q[1] for q in pts) + MARGE_M - z0) / RESEAU_M) + 1
    xs = x0 + (np.arange(ni) + 0.5) * RESEAU_M
    zs = z0 + (np.arange(nj) + 0.5) * RESEAU_M
    rows = np.rint((g.x_top - xs) / g.mpp - 0.5).astype(int)
    cols = np.rint((zs - g.z_left) / g.mpp - 0.5).astype(int)
    ok_r, ok_c = (rows >= 0) & (rows < pav.shape[0]), (cols >= 0) & (cols < pav.shape[1])
    P = np.zeros((ni, nj), bool)
    P[np.ix_(ok_r, ok_c)] = pav[np.ix_(rows[ok_r], cols[ok_c])]
    N = P.copy()
    for rw in inv.rws:                                           # les pistes ne sont pas des voies : le lien les contourne
        dx, dz = xs[:, None] - rw.c[0], zs[None, :] - rw.c[1]
        s = dx * rw.u[0] + dz * rw.u[1]
        t = dx * rw.n[0] + dz * rw.n[1]
        N &= ~((s >= rw.s_ends[0] - _capture()[1].MARGIN_M) & (s <= rw.s_ends[1] + _capture()[1].MARGIN_M)
               & (t >= -rw.e[-1] - _capture()[1].MARGIN_M) & (t <= rw.e[+1] + _capture()[1].MARGIN_M))
    dist = lambda m: cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5) * RESEAU_M      # noqa: E731
    return {'x0': x0, 'z0': z0, 'P': P, 'N': N, 'dtP': dist(P), 'dtN': dist(N)}


def _bouche(res, s):
    """La cellule de voie (i, j) la plus proche du point de la sortie `s`, a BOUCHE_M au plus ; None s'il n'y en a pas."""
    N = res['N']
    i = (float(s['x']) - res['x0']) / RESEAU_M - 0.5
    j = (float(s['z']) - res['z0']) / RESEAU_M - 0.5
    r = int(BOUCHE_M / RESEAU_M) + 1
    i0, j0 = max(int(round(i)) - r, 0), max(int(round(j)) - r, 0)
    ii, jj = np.nonzero(N[i0:int(round(i)) + r + 1, j0:int(round(j)) + r + 1])
    if len(ii) == 0:
        return None
    ii, jj = ii + i0, jj + j0
    d = np.hypot(ii - i, jj - j)
    k = int(np.argmin(d))
    return (int(ii[k]), int(jj[k])) if d[k] * RESEAU_M <= BOUCHE_M else None


def _departs(res, chemin, postes=()):
    """(largeur de la voie, departs) le long du chemin (cellules (n, 2)) : la largeur est 2 x le LARGEUR_CENTILE-ieme centile de la demi-largeur du
    revetement sur le chemin ; un depart est un morceau de revetement de la bande (BANDE_M) au-dela du tube de la voie (demi-largeur + TUBE_TOL_M),
    accole au tube. Chaque depart : s (abscisse m le long du chemin), cote (+1 / -1), largeur (m, la sienne), suite (il se poursuit au-dela de la bande),
    cul_de_sac (la partie du reseau hors du tube qui le prolonge reste a CUL_DE_SAC_M au plus du chemin et ne porte aucun des `postes` (x, z) du jeu : R1253)."""
    N, dtP = res['N'], res['dtP']
    hw = dtP[chemin[:, 0], chemin[:, 1]]
    h0 = float(np.percentile(hw, LARGEUR_CENTILE))
    a = h0 + TUBE_TOL_M
    marge = int(math.ceil(max(a + BANDE_M, CUL_DE_SAC_M) / RESEAU_M)) + 3        # la fenetre voit toute partie du reseau a CUL_DE_SAC_M du chemin, et une cellule de plus
    lo = np.maximum(chemin.min(0) - marge, 0)
    hi = np.minimum(chemin.max(0) + marge + 1, N.shape)
    sub = (slice(lo[0], hi[0]), slice(lo[1], hi[1]))
    Nc, dtc = N[sub], dtP[sub]
    q = chemin - lo
    pm = np.zeros(Nc.shape, bool)
    pm[q[:, 0], q[:, 1]] = True
    D = ndi.distance_transform_edt(~pm) * RESEAU_M
    hors = Nc & (D > a)
    lab, nl = ndi.label(hors & (D <= a + BANDE_M), structure=np.ones((3, 3)))
    pleine, npl = ndi.label(hors, structure=np.ones((3, 3)))       # la partie du reseau hors du tube, en entier
    loin_max = ndi.maximum(D, pleine, np.arange(1, npl + 1))
    avec_poste = set()
    for x, z in postes:
        i = int(math.floor((float(x) - res['x0']) / RESEAU_M)) - lo[0]
        j = int(math.floor((float(z) - res['z0']) / RESEAU_M)) - lo[1]
        if 0 <= i < pleine.shape[0] and 0 <= j < pleine.shape[1] and pleine[i, j]:
            avec_poste.add(int(pleine[i, j]))
    arc = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))]) * RESEAU_M
    tang = ndi.uniform_filter1d(np.gradient(q.astype(float), axis=0), 15, axis=0)
    tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-9)
    tree = cKDTree(q)
    out = []
    for l in range(1, nl + 1):
        ii, jj = np.nonzero(lab == l)
        d = D[ii, jj]
        touche = d <= a + TOL_GRILLE_M
        if not touche.any():
            continue
        k = tree.query(np.stack([ii, jj], 1))[1]
        v = np.stack([ii, jj], 1) - q[k]
        cr = tang[k, 0] * v[:, 1] - tang[k, 1] * v[:, 0]
        loin = d > a + BANDE_M / 2
        pl = int(pleine[ii[0], jj[0]])                    # la partie en entier dont ce depart fait partie
        out.append({'s': float(arc[int(np.median(k[touche]))]), 'cote': 1 if np.median(cr[touche]) > 0 else -1,
                    'largeur': float(2 * dtc[ii[loin], jj[loin]].max()) if loin.any() else 0.0,
                    'suite': bool(d.max() - a >= BANDE_M - TOL_GRILLE_M),
                    'cul_de_sac': bool(loin_max[pl - 1] <= CUL_DE_SAC_M and pl not in avec_poste)})
    out.sort(key=lambda r: r['s'])
    return 2 * h0, out, float(arc[-1])


def _embranchements(largeur, departs, longueur):
    """Les departs qui sont des embranchements : ceux qui se poursuivent au-dela de la bande, a plus de CONGE_M des deux bouches, qui ne sont pas
    un croisement (deux departs de cotes opposes, a moins d'une largeur de voie l'un de l'autre le long du chemin, chacun plus etroit que la voie :
    une route, un chemin de service) et qui ne sont pas une aire en cul-de-sac (`cul_de_sac` : une aire d'attente sans poste, qui ne mene nulle part)."""
    sui = [r for r in departs if r['suite']]
    out = []
    for r in sui:
        if min(r['s'], longueur - r['s']) <= CONGE_M or r['cul_de_sac']:
            continue
        if r['largeur'] < largeur and any(q is not r and q['cote'] != r['cote'] and abs(q['s'] - r['s']) <= largeur and q['largeur'] < largeur for q in sui):
            continue
        out.append(r)
    return out


def _grandeurs_composantes(utiles, res, comp, postes):
    """{id: (n, p)} des sorties `utiles` : `n` sorties utiles et `p` postes du jeu pour la composante de voies (`comp`, etiquetee sur la grille `res`) de la bouche
    de la sortie ; un poste est dans la composante si sa fenetre de 25 x 25 cellules la touche. {id: None} pour une sortie sans bouche."""
    bouches = {s['id']: _bouche(res, s) for s in utiles}
    n_par_comp = {}
    for s in utiles:
        if bouches[s['id']] is not None:
            n_par_comp[int(comp[bouches[s['id']]])] = n_par_comp.get(int(comp[bouches[s['id']]]), 0) + 1
    postes_par_comp = {}
    for px, pz in postes:
        i = int(math.floor((px - res['x0']) / RESEAU_M))
        j = int(math.floor((pz - res['z0']) / RESEAU_M))
        if 0 <= i < comp.shape[0] and 0 <= j < comp.shape[1]:
            sub = comp[max(i - 12, 0):i + 13, max(j - 12, 0):j + 13]
            for c in np.unique(sub[sub > 0]):
                postes_par_comp[int(c)] = postes_par_comp.get(int(c), 0) + 1
    return {s['id']: None if bouches[s['id']] is None else (n_par_comp[int(comp[bouches[s['id']]])], postes_par_comp.get(int(comp[bouches[s['id']]]), 0))
            for s in utiles}


def liens_de_inventaire(inv, detail=None, postes=(), doublons=False, liaisons=()):
    """Les liens (`Lien`) entre sorties de pistes differentes d'un `sorties.Inventaire` (statuts `certaine` et `rn5_seule`), triees par ids de piste
    puis de sortie. Il faut `inv.ctx` : le revetement ('pav') et le georef ('g') de la capture. Avec `detail` (une liste), y ajoute un dict par paire
    de sorties reliees par le revetement : a, b, longueur, largeur, lien, embranchements. `postes` : les (x, z) des postes de stationnement du jeu (une aire
    qui en porte un n'est pas une aire d'attente en cul-de-sac). Avec `doublons`, une voie qui n'est qu'une liaison entre deux pistes est un lien meme avec
    un embranchement : les deux seules sorties de leur composante de voies, sans poste (la composante est celle de l'inventaire complet). `liaisons` : des
    paires d'ids de sorties (liste de couples) liees quoi qu'il y ait sur la voie, du moment qu'une voie les relie."""
    import cv2  # noqa: F401 - echoue tot si absent
    from skimage.graph import MCP_Geometric
    utiles = [s for s in inv.doc['sorties'] if s['statut'] in STATUTS]
    if len(inv.rws) < 2 or len(utiles) < 2 or getattr(inv, 'ctx', None) is None:
        return []
    res = _reseau(inv, utiles)
    N = res['N']
    comp, _ = ndi.label(N, structure=np.ones((3, 3)))
    bouches = {s['id']: _bouche(res, s) for s in utiles}
    grandeurs = _grandeurs_composantes(utiles, res, comp, postes) if doublons else {}
    forcees = {frozenset(p) for p in liaisons}
    cout = np.where(N, 1.0 + COUT_AXE / (1.0 + res['dtN']) ** 2, np.inf)
    liens = []
    for sa in utiles:
        ba = bouches[sa['id']]
        if ba is None:
            continue
        cibles = [sb for sb in utiles if sb['piste'] > sa['piste'] and bouches[sb['id']] is not None and comp[bouches[sb['id']]] == comp[ba]]
        if not cibles:
            continue
        mcp = MCP_Geometric(cout, fully_connected=True)
        couts, _ = mcp.find_costs([ba], [bouches[sb['id']] for sb in cibles], find_all_ends=True)
        for sb in cibles:
            bb = bouches[sb['id']]
            if not np.isfinite(couts[bb]):
                continue
            chemin = np.array(mcp.traceback(bb))
            largeur, departs, longueur = _departs(res, chemin, postes)
            bloc = _embranchements(largeur, departs, longueur)
            if detail is not None:
                detail.append({'a': sa['id'], 'b': sb['id'], 'longueur': longueur, 'largeur': largeur, 'lien': not bloc, 'embranchements': bloc})
            forcee = frozenset((sa['id'], sb['id'])) in forcees or (doublons and grandeurs.get(sa['id']) == (2, 0))
            if not bloc or forcee:
                xz = np.stack([res['x0'] + (chemin[:, 0] + 0.5) * RESEAU_M, res['z0'] + (chemin[:, 1] + 0.5) * RESEAU_M], 1)
                xz = np.vstack([[float(sa['x']), float(sa['z'])], xz, [float(sb['x']), float(sb['z'])]])
                liens.append(Lien(sa['id'], sb['id'], _simplifier(xz), largeur))
    return liens


def _simplifier(pts, tol=1.0):
    """La polyligne `pts` (x, z) simplifiee (Douglas-Peucker, tol m) : le chemin de la voie a un point par cellule."""
    from shapely.geometry import LineString
    return np.array(LineString(pts).simplify(tol, preserve_topology=False).coords, float)


def _nat(sid):
    return int(re.sub(r'\D', '', sid) or 0)


def point_attente(rw, ligne):
    """Le point d'attente d'une ligne tracee depuis la piste `rw` : le premier point ou |t| (la distance a l'axe) atteint la demi-largeur de la piste
    + la demi-bande interdite de la page + ATTENTE_M, interpole sur le segment ; le dernier point de la ligne si elle n'y arrive pas."""
    seuil = rw.W / 2 + RW_EXT_W / 2 + ATTENTE_M
    pts = [(float(p[0]), float(p[1])) for p in ligne]
    ts = [abs(rw.to_st(x, z)[1]) for x, z in pts]
    if ts[0] >= seuil:
        return pts[0]
    for (x0, z0), (x1, z1), t0, t1 in zip(pts, pts[1:], ts, ts[1:]):
        if t1 >= seuil:
            k = (seuil - t0) / (t1 - t0)
            return (x0 + k * (x1 - x0), z0 + k * (z1 - z0))
    return pts[-1]


def reperes_et_liens(inv, liens=None, postes=()):
    """([Repere], [(nom, Lien)]) d'un inventaire : une jonction par repere (`REPERE_FUSION_M`), numerotes H1, H2... le long des pistes ; les jonctions
    liees (`liens`, une liste de `Lien` ; sinon `liens_de_inventaire(inv, postes=postes)`) portent le meme nom : une jonction liee a une jonction deja
    numerotee prend son numero, les autres le numero suivant. Les acces (`Acces`, R1250) sont portes par les jonctions, jonction par jonction, puis
    cote par cote (l'ordre des noms de cote) : un cote dont une sortie porte un lien est la bretelle de ce lien (un acces par lien, compte a la
    premiere jonction qui le rencontre ; deux points d'attente, un par sortie, la voie du lien pour ligne), les autres cotes sont des acces simples."""
    rws = {rw.name: rw for rw in inv.rws}
    sorties_ = inv.doc['sorties']
    groupes = []                                              # [(piste, [sortie])]
    for nom in sorted(rws, key=extremite_min):                # le nom de l'extremite au plus petit nombre, compare en texte
        rw = rws[nom]
        sens = sens_numerotation(rw)
        ex = [(rw.to_st(s['x'], s['z'])[0], s) for s in sorties_ if s['piste'] == nom and s['statut'] in STATUTS]
        ex.sort(key=lambda t: sens * t[0])
        cl = []
        for s_abs, s in ex:
            if cl and abs(s_abs - cl[-1][-1][0]) <= REPERE_FUSION_M:
                cl[-1].append((s_abs, s))
            else:
                cl.append([(s_abs, s)])
        groupes += [(nom, [s for _, s in c]) for c in cl]
    if liens is None:
        liens = liens_de_inventaire(inv, postes=postes)
    de = {s['id']: i for i, (_, g) in enumerate(groupes) for s in g}
    parent = list(range(len(groupes)))

    def racine(i):
        while parent[i] != i:
            i = parent[i]
        return i
    liens = [ln for ln in liens if ln.a in de and ln.b in de]
    for ln in liens:
        ra, rb = racine(de[ln.a]), racine(de[ln.b])
        parent[max(ra, rb)] = min(ra, rb)
    num, n, noms_ = {}, 0, []
    for i in range(len(groupes)):
        r = racine(i)
        if r not in num:
            n += 1
            num[r] = n
        noms_.append(f'H{num[r]}')
    ordre = sorted(liens, key=lambda ln: tuple(sorted((de[ln.a], de[ln.b]))) + (de[ln.a],))
    par_sortie = {}                                           # id de sortie -> ses liens, dans l'ordre des numeros
    for ln in ordre:
        par_sortie.setdefault(ln.a, []).append(ln)
        par_sortie.setdefault(ln.b, []).append(ln)
    par_id = {s['id']: s for s in sorties_}
    out, vus = [], set()
    for i, (nom, g) in enumerate(groupes):
        acces = []
        for cote in sorted({s['cote'] for s in g}):
            ss = [s for s in g if s['cote'] == cote]
            lns = []
            for s in ss:
                lns += [ln for ln in par_sortie.get(s['id'], []) if all(ln is not q for q in lns)]
            if not lns:
                ligne, source = ligne_du_groupe(rws[nom], ss, ACCES_LIGNE_M)
                acces.append(Acces(noms_[i], [s['id'] for s in ss], ligne, [point_attente(rws[nom], ligne)], False, source.endswith("l'axe")))
            for ln in lns:
                if id(ln) in vus:
                    continue
                vus.add(id(ln))
                bouts = [ligne_du_groupe(rws[par_id[sid]['piste']], [par_id[sid]], ACCES_LIGNE_M) for sid in (ln.a, ln.b)]
                acces.append(Acces(noms_[i], [ln.a, ln.b], np.asarray(ln.chemin, float),
                                   [point_attente(rws[par_id[sid]['piste']], lg) for sid, (lg, _) in zip((ln.a, ln.b), bouts)], True,
                                   any(src.endswith("l'axe") for _, src in bouts)))
        out.append(Repere(noms_[i], nom, [s['id'] for s in g], sorted({s['cote'] for s in g}),
                          sum(s['x'] for s in g) / len(g), sum(s['z'] for s in g) / len(g), acces))
    return out, [(noms_[de[ln.a]], ln) for ln in ordre]


def reperes_de_inventaire(inv, liens=None, postes=()):
    """Les reperes d'un `sorties.Inventaire` (ou de tout objet a `doc['sorties']` et `rws` : des pistes a `name`, `h` (cap, rad) et `to_st`) : [Repere], une par
    jonction, numerotes H1, H2... sur l'aerodrome ; les jonctions liees partagent un nom (`reperes_et_liens`). Sans `liens`, ils sont cherches sur le
    revetement de `inv.ctx` ; un inventaire sans `ctx` (factice) n'a aucun lien."""
    return reperes_et_liens(inv, liens, postes)[0]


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


def _distance_au_rectangle(rw, x, z):
    """La distance (m) du point (x, z) au rectangle mesure de la piste `rw` (bouts `s_ends`, bords `e`, sans marge) ; nulle dedans."""
    s, t = rw.to_st(x, z)
    return math.hypot(max(rw.s_ends[0] - s, 0.0, s - rw.s_ends[1]), max(-rw.e[-1] - t, 0.0, t - rw.e[+1]))


def retraits_de_inventaire(inv, postes=()):
    """[(id, motif)] des sorties de l'inventaire qui ne sont pas des acces, calcule sur l'inventaire complet (avant tout retrait). `AR3` : une aire de
    retournement, une sortie qui touche la piste sur `AR3_CONTACT_M` au moins, dont la profondeur est de moins de `AR3_PROFONDEUR_M`, seule sortie de sa
    composante de voies et sans poste du jeu dans la composante. `RS2` : une sortie `rn5_seule` sans cellule de voie a `BOUCHE_M` de son point.
    `RP1` : une sortie `rn5_seule` dont le point est a `BOUCHE_M` au plus du rectangle mesure d'une autre piste (le bout d'une piste qui finit contre
    elle). Une sortie a un seul motif, dans l'ordre `RS2`, `RP1`, `AR3`."""
    utiles = [s for s in inv.doc['sorties'] if s['statut'] in STATUTS]
    if not utiles or getattr(inv, 'ctx', None) is None:
        return []
    res = _reseau(inv, utiles)
    comp, _ = ndi.label(res['N'], structure=np.ones((3, 3)))
    grandeurs = _grandeurs_composantes(utiles, res, comp, postes)
    contacts = getattr(inv, 'contacts', {})
    out = []
    for s in utiles:
        contact, profondeur = contacts.get(s['id']), s.get('profondeur_m')
        if s['statut'] == 'rn5_seule' and grandeurs[s['id']] is None:
            out.append((s['id'], 'RS2'))
        elif s['statut'] == 'rn5_seule' and any(_distance_au_rectangle(rw, float(s['x']), float(s['z'])) <= BOUCHE_M
                                                for rw in inv.rws if rw.name != s['piste']):
            out.append((s['id'], 'RP1'))
        elif (grandeurs[s['id']] == (1, 0) and contact is not None and contact >= AR3_CONTACT_M
              and profondeur is not None and profondeur < AR3_PROFONDEUR_M):
            out.append((s['id'], 'AR3'))
    return out


def retirer(inv, retraits, log=print):
    """Retire de l'inventaire les sorties de `retraits` ([(id, motif)]) : leur statut devient `retiree_<motif>` (elles restent dans l'inventaire, ne sont
    plus dans `STATUTS`) ; une ligne au journal par sortie."""
    par_id = {s['id']: s for s in inv.doc['sorties']}
    for sid, motif in retraits:
        log(f'reperes : sortie {sid} retiree ({motif})')
        par_id[sid]['statut'] = 'retiree_' + motif


def liaisons_de_base(theatre, base, chemin=None):
    """Les liaisons faites a la main de la base (`LIAISONS_JSON`) : [{'a': {'piste', 'x', 'z'}, 'b': {...}, ...}]. Aucune si le fichier n'existe pas."""
    chemin = Path(chemin or LIAISONS_JSON)
    if not chemin.is_file():
        return []
    return [e for e in json.loads(chemin.read_text(encoding='utf-8')) if e['theatre'] == theatre and e['base'] == base]


def _sortie_de_liaison(inv, pt):
    """La sortie de la piste `pt['piste']` (statuts de `STATUTS`) la plus proche du point (x, z) de `pt`, a `LIAISON_M` au plus ; None sinon."""
    candidats = [(math.hypot(float(s['x']) - pt['x'], float(s['z']) - pt['z']), s) for s in inv.doc['sorties']
                 if s['piste'] == pt['piste'] and s['statut'] in STATUTS]
    candidats = [(d, s) for d, s in candidats if d <= LIAISON_M]
    return min(candidats, key=lambda t: t[0])[1] if candidats else None


def resoudre_liaisons(inv, liaisons, base, log=print):
    """[(id, id)] : les liaisons de `liaisons` (`liaisons_de_base`) dont les deux sorties sont dans l'inventaire (`_sortie_de_liaison`) et sur deux
    pistes differentes. Les autres sont ignorees, avec une ligne au journal : ce n'est pas une erreur."""
    out = []
    for e in liaisons:
        a, b = _sortie_de_liaison(inv, e['a']), _sortie_de_liaison(inv, e['b'])
        if a is None or b is None:
            log(f'reperes : liaison {base} ignoree (sortie introuvable)')
        elif a['piste'] == b['piste']:
            log(f'reperes : liaison {base} ignoree (meme piste)')
        else:
            out.append((a['id'], b['id']))
    return out


def reperes_base(cfg, theatre, base, folder, log=print, postes=()):
    """Les reperes de la base capturee `base` (dossier de capture `folder`) : l'inventaire de ses sorties (`sorties.inventaire_base`, avec
    son .rn5 s'il existe), les liens (doublons et liaisons faites a la main comprises), les retraits (`retraits_de_inventaire`), puis `reperes_et_liens`
    (`postes` : les (x, z) des postes de stationnement du jeu). Journalise `reperes : sortie <S> retiree (<motif>)` pour chaque retrait, `reperes : liaison <base> ignoree (<raison>)`, `reperes : <n> jonctions, <m> identifiants (H1-H<m>)` et une ligne par lien
    (`reperes : lien H<k> <Sa>-<Sb>`). Une base ecartee par l'inventaire, sans sortie utile ou dont l'inventaire ou les liens echouent n'a aucun
    repere (la raison est au journal). Retourne la liste des reperes (une par jonction ; les jonctions liees ont le meme nom)."""
    rn5mod, sorties = _capture()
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
        paires = resoudre_liaisons(inv, liaisons_de_base(theatre, base), base, log)
        liens = liens_de_inventaire(inv, postes=postes, doublons=True, liaisons=paires)       # la grille et les composantes : celles de l'inventaire complet
        for a, b in paires:
            if not any({ln.a, ln.b} == {a, b} for ln in liens):
                log(f'reperes : liaison {base} ignoree (aucune voie entre {a} et {b})')
        retirer(inv, retraits_de_inventaire(inv, postes), log)
        res, liens = reperes_et_liens(inv, liens, postes)
    except Exception as e:  # noqa: BLE001 - un repere manquant ne doit pas faire echouer le rendu de la base
        log(f'reperes : aucun (inventaire des sorties en erreur : {e!r})')
        return []
    for m in res:
        for a in m.acces:
            if a.sur_axe:
                log(f"reperes : {a.nom} sur l'axe de piste, cote droit")
    if not res:
        log('reperes : aucun (aucune sortie certaine ni rn5_seule)')
        return res
    n_id = len({m.nom for m in res})
    log(f'reperes : {len(res)} jonctions, {n_id} identifiants (H1-H{n_id})')
    for nom, ln in liens:
        a, b = sorted((ln.a, ln.b), key=_nat)
        log(f'reperes : lien {nom} {a}-{b}')
    return res
