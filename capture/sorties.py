"""Sorties de piste d'une base : celles du graphe de roulage du jeu (.rn5) et celles que l'on voit sur le revetement de la
capture F10, pour la visee des panneaux (signcapture.py visee).

Le graphe du jeu est celui des IA : il ne porte pas toutes les bretelles. Une sortie existe parce qu'on la voit sur la
carte (revetement F10) ; le .rn5 n'est qu'un indice.

Entrees d'une base : la capture F10 (base.json, mosaic.png ; render/vector.pavement_mask), les pistes du jeu
(render/dcsdata : runway_geometry) et le .rn5 deja lu (rn5.py). Repere : x nord, z est (metres du jeu). Pour chaque piste
du jeu (centre x, z ; cap = -course ; longueur ; largeur), le masque de revetement est reechantillonne dans une grille
alignee sur la piste : s le long de l'axe (sens du cap), t perpendiculaire (t > 0 : a droite du cap), pas RES m.

Methode :
  - piste : les bords et les bouts sont mesures sur le revetement (le jeu ne sert qu'a amorcer la mesure), recoupes par la
    piste que detecte render/runways ; une piste a moins de 60 % revetue, ou de moins de 300 m au jeu, est ecartee ;
  - sortie vue : le long du bord mesure + 3 m (et 100 m au-dela de chaque bout), chaque morceau revetu est suivi vers
    l'exterieur ; il est retenu s'il se prolonge d'au moins 60 m, si sa gorge (plus petit cercle inscrit entre 20 et 60 m
    du bord) fait 5 m au moins, et si son contact avec le bord fait 250 m au plus (au-dela : zone collee, pas une sortie) ;
    un contact centre qui couvre plus de 80 % de la largeur au bout de la piste est un prolongement, pas une sortie ;
  - sortie du .rn5 : chaque bretelle et chaque entree non typee (signcapture.bretelles, untyped_entries) est suivie par
    signcapture.walk jusqu'a ce qu'elle quitte le rectangle mesure de la piste ;
  - appariement : une sortie du .rn5 est retrouvee par une sortie vue du meme bord (dans son contact a 5 m pres, ou a moins
    de 60 m, ou sur son revetement).

L'inventaire (Inventaire) donne a chaque sortie un statut :
  certaine   : rn5+vue, ou vue de classe large (gorge de 10 m au moins) ;
  candidate  : vue de classe etroite, jamais visee ;
  rn5_seule  : au .rn5 mais pas vue (herbe, zone collee, piste croisee...), gardee telle quelle.
Il ecrit sorties.json et sorties_controle.png a cote de vues.json.
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))   # python -I n'ajoute pas le dossier du script
sys.path.insert(0, str(ROOT))                              # ... ni la racine du depot (render)

import cv2
import numpy as np
from PIL import Image

from render import vector, geo, georef as georefmod, dcsdata, naming, runways as rwmod

Image.MAX_IMAGE_PIXELS = None

# ---------- seuils ----------
RES = 0.5               # pas de la grille alignee (m)
EXT_M = 700.0           # la grille deborde de 700 m au-dela de chaque bout du jeu (le revetement depasse parfois la longueur du jeu)
SIDE_DEPTH_M = 220.0    # profondeur exploree hors piste
END_GAP_M = 60.0        # bouts mesures : on traverse jusqu'a 60 m sans revetement dans l'axe (barres de seuil, fleches)
MARGIN_M = 3.0          # rectangle de piste gonfle de 3 m (bord mesure + 3 m) : ligne de contact
EDGE_FRAC = 0.5         # bord mesure : premiere distance a l'axe ou moins de 50 % des colonnes (80 % centraux) sont revetues
MIN_W_M = 5.0           # largeur vraie minimale de la gorge entre 20 et 60 m du bord
W_FROM_M, W_TO_M = 20.0, 40.0   # angle (information) entre 20 et 40 m
W_THROAT_TO_M = 60.0    # largeur : gorge la plus etroite entre 20 et 60 m du bord (cercle inscrit)
MIN_LEN_M = 60.0        # la sortie se prolonge d'au moins 60 m au-dela de la ligne de contact
WIDE_CONTACT_M = 250.0  # contact de plus de 250 m le long du bord : zone collee (parking, taxiway accole), pas une sortie
END_PROLONG_FRAC = 0.8  # au bout : contact centre de plus de 80 % de la largeur = prolongement (overrun, blast pad)
FORK_DEPTH_M = 20.0     # branches deja separees a 20 m du bord : une sortie par branche (bretelles soudees par leurs conges)
FORK_MIN_GAP_M = 6.0
END_SIDE_M = 100.0      # les bords lateraux sont explores jusqu'a 100 m au-dela des bouts mesures (entrees au seuil)
REGION_M = 80.0         # revetement d'une sortie retenu pour l'appariement : ses 80 premiers metres
JOIN_M = 30.0           # deux contacts dont les revetements se rejoignent a moins de 30 m du bord : une sortie
PROBE_M = 25.0          # point de comparaison : sur l'axe de la sortie, 25 m au-dela de la ligne de contact
MATCH_M = 60.0          # appariement .rn5 <-> vue : moins de 60 m le long du bord (ou dans l'intervalle de contact)
RN5_DEDUP_M = 15.0      # deux branches .rn5 qui quittent le meme bord a moins de 15 m : une sortie
LARGE_MIN_W_M = 10.0    # classe d'une sortie vue : large si la gorge fait 10 m ou plus, sinon etroite
AXE_STEP_M = 5.0        # pas des points de l'axe d'une sortie
AXE_JUMP_M = 20.0       # l'axe s'arrete quand son centre saute de plus de 20 m d'un point au suivant (le suivi a rejoint un
                        # taxiway ou une aire qui s'etend le long de la piste : ce n'est plus la sortie)
CONTROLE_MAX_PX = 1600  # cote maximal de sorties_controle.png
PISTE_MIN_M = 300.0     # piste du jeu de moins de 300 m : ecartee
PISTE_PAVED_MIN = 0.6   # piste dont la part revetue au centre est inferieure a 60 % : ecartee

STATUT_CERTAINE, STATUT_CANDIDATE, STATUT_RN5_SEULE = 'certaine', 'candidate', 'rn5_seule'
PROV_RN5, PROV_VUE, PROV_RN5_VUE = 'rn5', 'vue', 'rn5+vue'
CLASSE_LARGE, CLASSE_ETROITE = 'large', 'etroite'


def classe_de(largeur_m):
    """Classe d'une sortie vue d'apres sa gorge (m) : large a 10 m et plus, sinon etroite."""
    return CLASSE_LARGE if largeur_m >= LARGE_MIN_W_M else CLASSE_ETROITE


# ---------- donnees du jeu ----------
def game_doc(theatre):
    return json.loads((ROOT / 'render' / 'data' / 'game' / f'{theatre}.json').read_text(encoding='utf-8'))


def find_airdrome(theatre, bj):
    """L'aerodrome du jeu (entree brute du JSON et objet gamedata) le plus proche du centre de l'emprise .rn4 de base.json."""
    center = bj['extent_rn4']['center']
    terrain = dcsdata.load_terrain(theatre)
    ap = dcsdata.match_airport(terrain, center[0], center[1])
    if ap is None:
        return None, None
    raw = next(a for a in game_doc(theatre)['airdromes'] if a['id'] == ap.id)
    return raw, ap


class RW:
    """Une piste du jeu, avec son repere aligne."""

    def __init__(self, rg, idx):
        self.idx = idx
        self.geom_name = rg['name']
        self.c = (float(rg['x']), float(rg['z']))
        self.h = -float(rg['course'])                     # cap (rad), 0 = nord (+x), pi/2 = est (+z)
        self.L = float(rg['length'])
        self.W = float(rg['width'])
        self.u = (math.cos(self.h), math.sin(self.h))     # le long de l'axe
        self.n = (-math.sin(self.h), math.cos(self.h))    # a droite
        self.name = None
        self.end_names = ('', '')
        self.e = {+1: self.W / 2, -1: self.W / 2}         # bord mesure de chaque cote (m de l'axe)
        self.s_ends = (-self.L / 2, self.L / 2)           # bouts mesures sur le revetement

    def p0(self):
        return (self.c[0] - self.u[0] * self.L / 2, self.c[1] - self.u[1] * self.L / 2)

    def p1(self):
        return (self.c[0] + self.u[0] * self.L / 2, self.c[1] + self.u[1] * self.L / 2)

    def to_st(self, x, z):
        dx, dz = x - self.c[0], z - self.c[1]
        return dx * self.u[0] + dz * self.u[1], dx * self.n[0] + dz * self.n[1]

    def to_xz(self, s, t):
        return (self.c[0] + s * self.u[0] + t * self.n[0], self.c[1] + s * self.u[1] + t * self.n[1])

    def side_label(self, sign):
        """Point cardinal (8) de la normale sortante du cote `sign`."""
        hdeg = (math.degrees(self.h) + (90 if sign > 0 else -90)) % 360
        return ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'][int((hdeg + 22.5) // 45) % 8]


def name_runways(rws, ap):
    """Noms des pistes du jeu (naming.name_ends sur les rectangles du jeu)."""
    facts = dcsdata.airport_facts(ap)
    names = naming.name_ends([(r.p0(), r.p1()) for r in rws], [(a.name, a.heading) for a in facts.approaches])
    for r, nm in zip(rws, names):
        r.name = f'{nm[0][0]}/{nm[1][0]}'
        r.end_names = (nm[0][0], nm[1][0])             # bout s = -L/2, bout s = +L/2


# ---------- grille alignee ----------
class Grid:
    def __init__(self, rw, georef, mask, depth=SIDE_DEPTH_M):
        self.rw = rw
        self.s0 = -rw.L / 2 - EXT_M
        self.s1 = rw.L / 2 + EXT_M
        self.T = rw.W / 2 + depth + 40
        ns = int(round((self.s1 - self.s0) / RES)) + 1
        nt = int(round(2 * self.T / RES)) + 1
        s = self.s0 + np.arange(ns) * RES
        t = -self.T + np.arange(nt) * RES
        S, Tt = np.meshgrid(s, t)                        # lignes = t, colonnes = s
        X = rw.c[0] + S * rw.u[0] + Tt * rw.n[0]
        Z = rw.c[1] + S * rw.u[1] + Tt * rw.n[1]
        row = ((georef.x_top - X) / georef.mpp - 0.5).astype(np.float32)
        col = ((Z - georef.z_left) / georef.mpp - 0.5).astype(np.float32)
        self.m = cv2.remap(mask.astype(np.uint8), col, row, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT,
                           borderValue=0).astype(bool)
        inside = (row >= 0) & (row < mask.shape[0]) & (col >= 0) & (col < mask.shape[1])
        self.inside = inside
        self.ns, self.nt = ns, nt

    def j(self, s):
        return int(round((s - self.s0) / RES))

    def i(self, t):
        return int(round((t + self.T) / RES))

    def s_of(self, j):
        return self.s0 + j * RES

    def t_of(self, i):
        return -self.T + i * RES


def measure_edges(rw, grid):
    """Bord mesure de chaque cote, puis bouts du revetement le long de l'axe."""
    ja, jb = grid.j(-0.4 * rw.L), grid.j(0.4 * rw.L)
    prof = grid.m[:, ja:jb].mean(axis=1)               # part revetue par ligne t
    ic = grid.i(0.0)
    out = {}
    for sign in (+1, -1):
        e = None
        k0 = int(round(5.0 / RES))
        for k in range(k0, int(round((rw.W / 2 + 80) / RES))):
            i = ic + sign * k
            if prof[i] < EDGE_FRAC:
                e = k * RES
                break
        out[sign] = e if e is not None else rw.W / 2
    rw.e = out
    ib0, ib1 = grid.i(-min(rw.W / 4, 10.0)), grid.i(min(rw.W / 4, 10.0))
    rw.paved_frac = float(prof[ib0:ib1 + 1].mean())
    rw.e_measured_ok = all(abs(out[s] - rw.W / 2) < 0.5 * rw.W for s in out)
    # bouts : part revetue sur la largeur centrale (80 %)
    ia, ib = grid.i(-0.8 * out[-1]), grid.i(0.8 * out[+1])
    q = grid.m[ia:ib + 1, :].mean(axis=0)
    jc = grid.j(0.0)
    ends = []
    for sign in (-1, +1):
        j = jc
        gap = 0
        last = jc
        while 0 <= j < grid.ns:
            if q[j] >= 0.7:
                last = j
                gap = 0
            else:
                gap += 1
                if gap * RES > END_GAP_M:
                    break
            j += sign
        ends.append(grid.s_of(last))
    rw.s_paved = (ends[0], ends[1])
    # bouts retenus : ceux du revetement mesure (le jeu donne parfois une longueur trop courte, ou trop longue) ; repli sur
    # le jeu si la mesure est aberrante (moins de la moitie de la longueur)
    rw.s_ends = rw.s_paved if ends[1] - ends[0] >= 0.5 * rw.L else (-rw.L / 2, rw.L / 2)
    return out


# ---------- suivi d'une sortie ----------
def _runs(row):
    """Debuts et fins (inclus) des suites de True d'une ligne booleenne."""
    d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
    st = np.flatnonzero(d == 1)
    en = np.flatnonzero(d == -1) - 1
    return st, en


def track(S, j0, j1, max_rows):
    """Suivi ligne par ligne (8-connexite, vers l'exterieur) depuis l'intervalle [j0, j1] de la ligne 0 de S.
    Retourne la liste, par ligne, des intervalles retenus [(st, en), ...]."""
    active = np.zeros(S.shape[1], bool)
    active[j0:j1 + 1] = True
    rows = [[(j0, j1)]]
    for k in range(1, max_rows):
        dil = active.copy()
        dil[1:] |= active[:-1]
        dil[:-1] |= active[1:]
        st, en = _runs(S[k])
        if len(st) == 0:
            break
        cs = np.concatenate(([0], np.cumsum(dil)))
        hit = (cs[en + 1] - cs[st]) > 0
        if not hit.any():
            break
        new = np.zeros_like(active)
        kept = []
        for a, b in zip(st[hit], en[hit]):
            new[a:b + 1] = True
            kept.append((int(a), int(b)))
        rows.append(kept)
        active = new
    return rows


def _row_stats(intervals):
    w = sum(b - a + 1 for a, b in intervals) * RES
    lo = min(a for a, _ in intervals)
    hi = max(b for _, b in intervals)
    c = sum((a + b) / 2 * (b - a + 1) for a, b in intervals) / sum(b - a + 1 for a, b in intervals)
    return w, lo, hi, c


def analyse_track(rows, dt_map=None):
    """Mesures d'un suivi : profondeur, largeur vraie (gorge : pour chaque ligne entre 20 et 60 m du bord, 2 x le plus grand
    rayon inscrit, transformee de distance de la bande ; on garde le minimum ; independante de l'angle), angle (pente du
    centre, pour information), branches a 20 m."""
    depth = (len(rows) - 1) * RES
    k20, k40 = int(round(W_FROM_M / RES)), int(round(W_TO_M / RES))
    res = {'depth_m': depth}
    if len(rows) > k40:
        st = [_row_stats(rows[k]) for k in range(k20, k40 + 1)]
        c20, c40 = st[0][3], st[-1][3]
        ds = (c40 - c20) * RES
        dt = W_TO_M - W_FROM_M
        ws = [w for w, *_ in st]
        res['w_along_m'] = float(np.median(ws))
        res['angle_deg'] = math.degrees(math.atan2(dt, ds))       # 90 = perpendiculaire
        if dt_map is not None:
            k60 = min(len(rows) - 1, int(round(W_THROAT_TO_M / RES)))
            res['width_m'] = float(min(2 * max(dt_map[k, a:b + 1].max() for a, b in rows[k]) for k in range(k20, k60 + 1))) * RES
        else:
            res['width_m'] = res['w_along_m'] * dt / math.hypot(ds, dt)
        res['extent_40_m'] = (st[-1][2] - st[-1][1] + 1) * RES
    else:
        res['w_along_m'] = res['width_m'] = None
        res['angle_deg'] = None
    kf = int(round(FORK_DEPTH_M / RES))
    if len(rows) > kf:
        res['branches_30'] = _merge_gaps(rows[kf])
    else:
        res['branches_30'] = []
    return res


def _merge_gaps(intervals):
    """Intervalles d'une ligne, ceux separes de moins de FORK_MIN_GAP_M fusionnes (trous de marquage)."""
    out = []
    for a, b in sorted(intervals):
        if out and (a - out[-1][1]) * RES < FORK_MIN_GAP_M:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def side_strip(rw, grid, sign, other_masks):
    """La bande d'un cote, lignes = distance croissante depuis la ligne de contact (bord + MARGIN)."""
    i0 = grid.i(sign * (rw.e[sign] + MARGIN_M))
    nrow = int(round(SIDE_DEPTH_M / RES))
    if sign > 0:
        idx = np.arange(i0, min(i0 + nrow, grid.nt))
    else:
        idx = np.arange(i0, max(i0 - nrow, -1), -1)
    S = grid.m[idx, :].copy()
    if other_masks is not None:
        S &= ~other_masks[idx, :]
    return S, idx


def end_strip(rw, grid, which, other_masks):
    """La bande au-dela d'un bout : lignes = distance croissante depuis le bout (+ MARGIN), colonnes = t."""
    s_end = rw.s_ends[1] if which > 0 else rw.s_ends[0]
    j0 = grid.j(s_end + which * MARGIN_M)
    ncol = int(round(min(SIDE_DEPTH_M, EXT_M - 2 * MARGIN_M) / RES))
    if which > 0:
        idx = np.arange(j0, min(j0 + ncol, grid.ns))
    else:
        idx = np.arange(j0, max(j0 - ncol, -1), -1)
    S = grid.m[:, idx].T.copy()
    if other_masks is not None:
        S &= ~other_masks[:, idx].T
    return S, idx


def other_runways_mask(rw, grid, others):
    """Masque (dans la grille de rw) des rectangles des autres pistes, gonfles de MARGIN."""
    if not others:
        return None
    m = np.zeros((grid.nt, grid.ns), np.uint8)
    for o in others:
        corners = []
        for s, t in ((o.s_ends[0] - MARGIN_M, -o.e[-1] - MARGIN_M), (o.s_ends[1] + MARGIN_M, -o.e[-1] - MARGIN_M),
                     (o.s_ends[1] + MARGIN_M, o.e[+1] + MARGIN_M), (o.s_ends[0] - MARGIN_M, o.e[+1] + MARGIN_M)):
            x, z = o.to_xz(s, t)
            ss, tt = rw.to_st(x, z)
            corners.append(((ss - grid.s0) / RES, (tt + grid.T) / RES))
        cv2.fillPoly(m, [np.round(np.array(corners) * 16).astype(np.int32)], 1, shift=4)
    return m.astype(bool)


def detect_exits(rw, grid, others):
    """Sorties vues d'une piste : liste de dicts."""
    om = other_runways_mask(rw, grid, others)
    out, zones, rejected = [], [], []
    for sign in (+1, -1):
        S, idx = side_strip(rw, grid, sign, om)
        if S.shape[0] < 2:
            continue
        ja, jb = grid.j(rw.s_ends[0] - END_SIDE_M), grid.j(rw.s_ends[1] + END_SIDE_M)
        st, en = _runs(S[0])
        for a, b in zip(st, en):
            a, b = int(a), int(b)
            if b < ja or a > jb:
                continue
            _handle_contact(rw, grid, S, a, b, ('cote', sign), out, zones, rejected)
    for which in (-1, +1):
        S, idx = end_strip(rw, grid, which, om)
        if S.shape[0] < 2:
            continue
        ia, ib = grid.i(-rw.e[-1] - MARGIN_M), grid.i(rw.e[+1] + MARGIN_M)
        st, en = _runs(S[0])
        for a, b in zip(st, en):
            a, b = int(a), int(b)
            if b < ia or a > ib:
                continue
            _handle_contact(rw, grid, S, a, b, ('bout', which), out, zones, rejected)
    return out, zones, rejected


def _contact_to_xz(rw, grid, kind, sign, pos_idx):
    """Coordonnees (s, t, x, z) d'un point de contact (indice de colonne dans la bande)."""
    if kind == 'cote':
        s = grid.s_of(pos_idx)
        t = sign * rw.e[sign]
    else:
        t = grid.t_of(pos_idx)
        s = rw.s_ends[1] if sign > 0 else rw.s_ends[0]
    x, z = rw.to_xz(s, t)
    return s, t, x, z


_DT_CACHE = {}


def _dt_of(S):
    """Transformee de distance (en pixels de grille) de la bande S, mise en cache par identite de S."""
    key = id(S)
    if key not in _DT_CACHE or _DT_CACHE[key][0] is not S:
        _DT_CACHE.clear()
        P = np.zeros((S.shape[0] + 1, S.shape[1]), np.uint8)      # une ligne vide cote piste : le cercle inscrit ne deborde pas
        P[1:] = S
        _DT_CACHE[key] = (S, cv2.distanceTransform(P, cv2.DIST_L2, 5)[1:])
    return _DT_CACHE[key][1]


def _handle_contact(rw, grid, S, a, b, where, out, zones, rejected):
    kind, sign = where
    contact_m = (b - a + 1) * RES
    rows = track(S, a, b, S.shape[0])
    m = analyse_track(rows, _dt_of(S))
    base = {'runway': rw.name, 'kind': kind, 'sign': sign, 'contact': (a, b), 'contact_m': contact_m, **m,
            'rows': rows[:int(round(REGION_M / RES))], 'rows_full': rows, 'rw': rw}
    if kind == 'bout':
        c_t = grid.t_of((a + b) / 2)
        width = rw.e[-1] + rw.e[+1]
        if contact_m > END_PROLONG_FRAC * width and abs(c_t) < 0.25 * width:
            base['why'] = 'prolongement'
            rejected.append(base)
            return
        if grid.t_of(a) <= -rw.e[-1] + 3 or grid.t_of(b) >= rw.e[+1] - 3:
            base['why'] = 'coin (vu par le bord)'
            rejected.append(base)
            return
    if kind == 'cote' and contact_m > WIDE_CONTACT_M:
        base['why'] = 'zone collee'
        zones.append(base)
        return
    if m['depth_m'] < MIN_LEN_M:
        base['why'] = f'courte ({m["depth_m"]:.0f} m)'
        rejected.append(base)
        return
    if m['width_m'] is None or m['width_m'] < MIN_W_M:
        base['why'] = f'etroite ({m["width_m"] or 0:.1f} m)'
        rejected.append(base)
        return
    # branches a 20 m : une sortie par branche assez large (conges soudes)
    br = [(p, q) for p, q in m['branches_30'] if (q - p + 1) * RES >= MIN_W_M]
    k15, k35 = int(round(15 / RES)), int(round(35 / RES))
    if len(br) >= 2 and contact_m < WIDE_CONTACT_M:
        for p, q in br:
            S2 = S[int(round(FORK_DEPTH_M / RES)):]
            sub = track(S2, p, q, S2.shape[0])
            centre30 = (p + q) / 2
            # retour au bord : on retient le centre a 20 m, projete selon la pente moyenne de la sortie
            e = dict(base)
            e['branch'] = True
            e['pos_idx'] = centre30 if m['angle_deg'] is None else centre30 - FORK_DEPTH_M / RES / math.tan(math.radians(m['angle_deg']))
            e['pos_idx'] = min(max(e['pos_idx'], a), b)
            dtm = _dt_of(S)
            kb = int(round(FORK_DEPTH_M / RES))
            e['width_m'] = 2 * float(dtm[kb, p:q + 1].max()) * RES
            e['depth_m'] = FORK_DEPTH_M + (len(sub) - 1) * RES
            e['probe_idx'], e['probe_depth'] = centre30, FORK_DEPTH_M
            e['branch_rows'] = sub
            out.append(_finish(rw, grid, e))
        return
    if len(rows) > k35:
        c15 = _row_stats(rows[k15])[3]
        c35 = _row_stats(rows[k35])[3]
        pos = c15 - 15.0 / 20.0 * (c35 - c15)
    else:
        pos = (a + b) / 2
    base['pos_idx'] = min(max(pos, a), b)
    base['branch'] = False
    kp = int(round(PROBE_M / RES))
    base['probe_idx'], base['probe_depth'] = _row_stats(rows[kp])[3], PROBE_M
    base['probe_rows'] = rows[kp]
    out.append(_finish(rw, grid, base))


def _strip_to_xz(rw, grid, kind, sign, col_idx, depth_m):
    """Point (x, z) d'une bande : colonne col_idx, a depth_m au-dela de la ligne de contact."""
    if kind == 'cote':
        s = grid.s_of(col_idx)
        t = sign * (rw.e[sign] + MARGIN_M + depth_m)
    else:
        t = grid.t_of(col_idx)
        s = (rw.s_ends[1] if sign > 0 else rw.s_ends[0]) + sign * (MARGIN_M + depth_m)
    return rw.to_xz(s, t)


def _finish(rw, grid, e):
    px, pz = _strip_to_xz(rw, grid, e['kind'], e['sign'], e['probe_idx'], e['probe_depth'])
    e['px'], e['pz'] = px, pz
    s, t, x, z = _contact_to_xz(rw, grid, e['kind'], e['sign'], e['pos_idx'])
    e.update({'s': s, 't': t, 'x': x, 'z': z})
    a, b = e['contact']
    if e['kind'] == 'cote':
        e['s_lo'], e['s_hi'] = grid.s_of(a), grid.s_of(b)
    else:
        e['s_lo'], e['s_hi'] = grid.t_of(a), grid.t_of(b)
    e['cote'] = rw.side_label(e['sign']) if e['kind'] == 'cote' else f'bout {rw.end_names[0 if e["sign"] < 0 else 1]}'
    return e


def axe_points(rw, grid, e):
    """L'axe d'une sortie vue : le centre du revetement suivi, du bord vers l'exterieur, un point tous les AXE_STEP_M
    (a partir de la ligne de contact), jusqu'au bout du suivi ; liste de [x, z]. A chaque ligne on garde le morceau de
    revetement (trous de marquage combles) le plus proche du centre de la ligne precedente ; pour une branche, la
    premiere partie va du point de sortie au centre de la branche a FORK_DEPTH_M, puis suit la branche. Le suivi finit
    la ou son centre saute de plus de AXE_JUMP_M (il a rejoint un taxiway ou une aire qui court le long de la piste)."""
    rows = e['rows_full']
    n = len(rows)
    kf = int(round(FORK_DEPTH_M / RES))
    start = e['pos_idx']
    c_prev = start
    pts = []
    step = int(round(AXE_STEP_M / RES))
    for k in range(0, n, step):
        iv = _merge_gaps(rows[k])
        if e.get('branch') and k < kf:
            target = start + (e['probe_idx'] - start) * k / kf
        else:
            target = c_prev
        if e.get('branch') and k >= kf:
            sub = e['branch_rows']
            kk = k - kf
            if kk >= len(sub):
                break
            iv = _merge_gaps(sub[kk])
        a, b = min(iv, key=lambda ab: 0.0 if ab[0] <= target <= ab[1] else min(abs(target - ab[0]), abs(target - ab[1])))
        c = (a + b) / 2
        if pts and abs(c - c_prev) * RES > AXE_JUMP_M:
            break
        c_prev = c
        pts.append(_strip_to_xz(rw, grid, e['kind'], e['sign'], c, k * RES))
    return [[float(x), float(z)] for x, z in pts]


# ---------- sorties du .rn5 (bretelles et entrees non typees de signcapture) ----------
def rn5_exits(r, rws):
    """Les sorties du .rn5 au sens de signcapture : pour chaque bretelle (bretelles(g)), chaque troncon non-piste qui quitte
    un de ses noeuds vers l'exterieur ; pour chaque entree non typee (untyped_entries(g)), son premier troncon. La marche
    (signcapture.walk) est suivie jusqu'a ce qu'elle sorte du rectangle mesure (bord + MARGIN) de la piste la plus proche du
    noeud ; le point de sortie est ce franchissement."""
    import signcapture as sc
    g = sc.Graph(r)
    brs = sc.bretelles(g)
    ents = sc.untyped_entries(g)
    starts = []
    for nodes in brs:
        inb = set(nodes)
        for nid in nodes:
            for t in g.r.nodes[nid].ports:
                if g.runway[t] or g.other_end(t, nid) in inb:
                    continue
                starts.append(('bretelle', nodes[0], nid, t))
    for nid in ents:
        ports = g.r.nodes[nid].ports
        if ports:
            starts.append(('entree', nid, nid, ports[0]))
    exits = []
    for genre, gid, nid, seg in starts:
        p = g.pos[nid]
        rw = min(rws, key=lambda q: _rect_dist(q, *p))
        if _rect_dist(rw, *p) > 60:
            exits.append({'genre': genre, 'group': gid, 'node': nid, 'seg': seg, 'runway': None, 'why': 'loin de toute piste du jeu',
                          'x': p[0], 'z': p[1]})
            continue
        w = sc.walk(g, nid, seg, None)
        cross = _crossing(rw, w.pts)
        if cross is None:
            exits.append({'genre': genre, 'group': gid, 'node': nid, 'seg': seg, 'runway': rw.name, 'why': 'ne quitte pas la piste',
                          'x': p[0], 'z': p[1]})
            continue
        kind, sign, s, t, x, z = cross
        px, pz = _probe(rw, w.pts, x, z)
        exits.append({'genre': genre, 'group': gid, 'node': nid, 'seg': seg, 'runway': rw.name, 'rw': rw, 'kind': kind, 'sign': sign,
                      's': s, 't': t, 'x': x, 'z': z, 'px': px, 'pz': pz, 'why': None,
                      'cote': rw.side_label(sign) if kind == 'cote' else f'bout {rw.end_names[0 if sign < 0 else 1]}'})
    # dedoublonnage : meme piste, meme cote, moins de RN5_DEDUP_M le long du bord
    kept = []
    for e in exits:
        e['liees'] = [(e['group'], e['seg'], e['node'])]
        if e['why'] is None:
            dup = next((k for k in kept if k['why'] is None and k['runway'] == e['runway'] and k['kind'] == e['kind']
                        and k['sign'] == e['sign'] and abs(_along(k) - _along(e)) < RN5_DEDUP_M), None)
            if dup is not None:
                dup.setdefault('merged', []).append(e['node'])
                dup['liees'].append((e['group'], e['seg'], e['node']))
                continue
        kept.append(e)
    return kept, brs, ents


def _probe(rw, pts, x0, z0):
    """Point de la marche a PROBE_M au-dela du rectangle gonfle (bord + MARGIN) ; a defaut le dernier point, a defaut le
    franchissement."""
    prev = None
    for p in pts:
        d = _rect_dist(rw, *p) - MARGIN_M
        if d >= PROBE_M:
            if prev is None:
                return p
            (q, dq) = prev
            f = 0.0 if d == dq else (PROBE_M - dq) / (d - dq)
            return (q[0] + f * (p[0] - q[0]), q[1] + f * (p[1] - q[1]))
        prev = (p, d)
    far = max(pts, key=lambda p: _rect_dist(rw, *p)) if pts else None
    if far is None or _rect_dist(rw, *far) <= MARGIN_M:
        return (x0, z0)
    return far


def _along(e):
    return e['s'] if e['kind'] == 'cote' else e['t']


def _rect_dist(rw, x, z):
    s, t = rw.to_st(x, z)
    ds = max(0.0, rw.s_ends[0] - s, s - rw.s_ends[1])
    dt = max(0.0, -rw.e[-1] - t, t - rw.e[+1])
    return math.hypot(ds, dt)


def _crossing(rw, pts):
    """Ou la marche .rn5 quitte la piste : premier point ou |t| depasse le bord mesure + MARGIN, l'abscisse s etant a moins
    de END_SIDE_M au-dela d'un bout (sortie laterale, coins compris) ; sinon, premier point a plus de END_SIDE_M au-dela d'un
    bout (sortie par le bout, dans l'axe) ; sinon None. Retour : (kind, sign, s, t, x, z), le point ramene sur le bord."""
    lo_s, hi_s = rw.s_ends[0] - END_SIDE_M, rw.s_ends[1] + END_SIDE_M
    prev = None
    for p in pts:
        s, t = rw.to_st(*p)
        lat = t > rw.e[+1] + MARGIN_M or t < -rw.e[-1] - MARGIN_M
        out_s = s < lo_s or s > hi_s
        if prev is None and (lat or out_s) and _rect_dist(rw, *p) > 60:
            return None
        if lat and not out_s:
            sign = +1 if t > 0 else -1
            if prev is not None:
                s0, t0 = prev
                lim = sign * (rw.e[sign] + MARGIN_M)
                f = 1.0 if t == t0 else max(0.0, min(1.0, (lim - t0) / (t - t0)))
                s = s0 + f * (s - s0)
            x, z = rw.to_xz(s, sign * rw.e[sign])
            return 'cote', sign, s, sign * rw.e[sign], x, z
        if out_s:
            sign = +1 if s > hi_s else -1
            ss = rw.s_ends[1] if sign > 0 else rw.s_ends[0]
            x, z = rw.to_xz(ss, t)
            return 'bout', sign, ss, t, x, z
        prev = (s, t)
    return None


# ---------- appariement ----------
def probe_dist(a, b):
    return math.hypot(a['px'] - b['px'], a['pz'] - b['pz'])


def _rows_meet(ra, rb, kmax):
    for k in range(1, min(kmax, len(ra), len(rb))):
        for a0, a1 in ra[k]:
            for b0, b1 in rb[k]:
                if a0 <= b1 + 1 and b0 <= a1 + 1:
                    return True
    return False


def _gap(a, b):
    return max(0, max(a[0], b[0]) - min(a[1], b[1]))


def merge_joined(exits):
    """Deux contacts voisins d'un meme bord (moins de JOIN_M entre eux) dont les revetements se rejoignent a moins de JOIN_M du
    bord (un conge coupe en deux) : une seule sortie, celle au plus long contact."""
    kmax = int(round(JOIN_M / RES))
    out = []
    for e in sorted(exits, key=lambda e: -e['contact_m']):
        tgt = next((o for o in out if o['kind'] == e['kind'] and o['sign'] == e['sign'] and o['contact'] != e['contact']
                    and _gap(o['contact'], e['contact']) * RES < JOIN_M and _rows_meet(o['rows'], e['rows'], kmax)), None)
        if tgt is not None:
            tgt.setdefault('fusion', []).append(round(e['s']))
            continue
        out.append(e)
    return out


def dedupe_seen(seen):
    """Une sortie de coin vue deux fois (par le bout et par le bord) : le point du bout est retire si son point de comparaison
    est a moins de 45 m de celui d'une sortie de bord."""
    out = []
    for e in seen:
        if e['kind'] == 'bout' and any(o['kind'] == 'cote' and probe_dist(e, o) < 45 for o in seen):
            continue
        out.append(e)
    return out


def on_region(e, grid, x, z, tol_m=3.0):
    """Le point (x, z) est-il sur le revetement suivi de la sortie vue e (80 premiers metres, +-3 m) ?"""
    rw = e['rw']
    s, t = rw.to_st(x, z)
    if e['kind'] == 'cote':
        k = (e['sign'] * t - rw.e[e['sign']] - MARGIN_M) / RES
        col = (s - grid.s0) / RES
    else:
        s_end = rw.s_ends[1] if e['sign'] > 0 else rw.s_ends[0]
        k = (e['sign'] * (s - s_end) - MARGIN_M) / RES
        col = (t + grid.T) / RES
    k = int(round(k))
    if -int(round((MARGIN_M + 2.0) / RES)) <= k < 0:
        k = 0
    if k < 0 or k >= len(e['rows']):
        return False
    tol = tol_m / RES
    return any(a - tol <= col <= b + tol for a, b in e['rows'][k])


def match(seen, rn5x, grids):
    """Appariement : une sortie .rn5 est retrouvee par une sortie vue de la meme piste si leurs points de comparaison (sur
    l'axe de la sortie, PROBE_M au-dela du bord gonfle) sont a moins de MATCH_M, ou si le point .rn5 tombe sur le revetement
    suivi de la sortie vue (80 premiers metres). Pour chaque sortie vue : distance au point .rn5 le plus proche."""
    for e in seen:
        e['d_rn5'] = None
        e['in_rn5'] = False
    for r in rn5x:
        r['seen'] = None
        r['d_seen'] = None
        r['how'] = None
        if r.get('why'):
            continue
        best = None
        for e in seen:
            d = probe_dist(e, r)
            if e['d_rn5'] is None or d < e['d_rn5']:
                e['d_rn5'] = d
            if e['runway'] != r['runway']:
                continue
            if e['kind'] == r['kind'] and e['sign'] == r['sign'] and e['s_lo'] - 5 <= _along(r) <= e['s_hi'] + 5:
                cand = (0, min(d, abs(_along(r) - _along(e))), e, 'dans le contact')
            elif d <= MATCH_M:
                cand = (0, d, e, 'distance')
            elif on_region(e, grids[e['runway']], r['px'], r['pz']):
                cand = (1, d, e, 'sur le revetement')
            else:
                continue
            if best is None or cand[:2] < best[:2]:
                best = cand
        if best is not None:
            _, d, e, how = best
            e['in_rn5'] = True
            r['d_seen'], r['seen'], r['how'] = d, e, how
    return seen, rn5x


def in_zone(r, zones, grid_by_rw):
    for zn in zones:
        if zn['runway'] == r['runway'] and zn['kind'] == r['kind'] and zn['sign'] == r['sign']:
            g = grid_by_rw[r['runway']]
            a, b = zn['contact']
            if g.s_of(a) - 5 <= r['s'] <= g.s_of(b) + 5:
                return True
    return False


# ---------- piste detectee par render/runways (recoupement) ----------
def detected_runways(theatre, img, pav, g, ap, log=None, colours=None):
    facts = dcsdata.airport_facts(ap)
    proj = geo.Projection.for_theatre(theatre)
    lat, lon = proj.to_latlon(facts.x, facts.z)
    decl = geo.declination(lat, lon, 1985.0)
    colours = colours or vector.recognise_colours(img, g.mpp, theatre) or 'reference'
    clear = vector.clear_marking_mask(img, colours, theatre)

    def mag_heading(ln):
        az = math.degrees(math.atan2(ln['d'][1], ln['d'][0]))
        return (az + proj.convergence(*ln['p']) - decl) % 180.0
    refs = [(f'{m.name}/{o.name}', m.heading) for m, o in facts.rw_refs]
    if not refs:
        return []
    return rwmod.detect_runways(img, pav, g, clear, refs=refs, heading_fn=mag_heading, log=log)


def compare_detected(rw, det):
    """Ecarts entre la piste du jeu et la piste detectee la plus proche (cap, decalage lateral, longueur, largeur)."""
    best = None
    for d in det:
        cx, cz = d.center
        s, t = rw.to_st(cx, cz)
        hd = math.degrees(math.atan2(d.p1[1] - d.p0[1], d.p1[0] - d.p0[0]))
        dh = abs((hd - math.degrees(rw.h) + 90) % 180 - 90)
        if dh < 10 and (best is None or abs(t) < abs(best['lateral_m'])):
            best = {'dcap_deg': dh, 'lateral_m': t, 'along_m': s, 'L_det': d.length, 'W_det': d.width}
    return best


# ---------- base entiere ----------
def load_capture(folder):
    bj = georefmod.load_base_json(folder)
    g = georefmod.georef_from_base(bj)
    img = np.asarray(Image.open(Path(folder) / 'mosaic.png').convert('RGB'))
    if img.shape[1] != g.width or img.shape[0] != g.height:
        raise RuntimeError('mosaique et base.json incoherents')
    return bj, g, img


def analyse_base(theatre, folder, r, with_detection=True, log=None):
    """Sorties vues et sorties du .rn5 de la base ; r : le Rn5 lu (None : pas de .rn5). Retourne (res, ctx) ; ctx est None
    quand la base n'a aucune piste mesurable (res['skip'] dit pourquoi)."""
    bj, g, img = load_capture(folder)
    raw, ap = find_airdrome(theatre, bj)
    res = {'base': Path(folder).name, 'theatre': theatre, 'mpp': g.mpp}
    if raw is None or not raw.get('runway_geometry'):
        res['skip'] = 'aucune piste du jeu'
        return res, None
    colours = vector.recognise_colours(img, g.mpp, theatre) or 'reference'
    raw_colours = {'colours': colours} if colours == 'raw' else {}
    pav = vector.pavement_mask(img, g.mpp, theatre, **raw_colours)
    rws = [RW(rg, i) for i, rg in enumerate(raw['runway_geometry']) if float(rg['length']) >= PISTE_MIN_M]
    if not rws:
        res['skip'] = 'pistes du jeu toutes < 300 m'
        return res, None
    name_runways(rws, ap)
    res['airdrome'] = raw['name']
    grids = {}
    for rw in rws:
        grids[rw.name] = Grid(rw, g, pav)
        measure_edges(rw, grids[rw.name])
    unpaved = [rw for rw in rws if rw.paved_frac < PISTE_PAVED_MIN]
    res['pistes_non_revetues'] = [rw.name for rw in unpaved]
    rws = [rw for rw in rws if rw.paved_frac >= PISTE_PAVED_MIN]
    if not rws:
        res['skip'] = 'aucune piste revetue sur la F10'
        return res, None
    det = []
    if with_detection:
        try:
            det = detected_runways(theatre, img, pav, g, ap, colours=colours)
        except Exception as ex:  # noqa: BLE001
            res['detection_erreur'] = repr(ex)
    res['runways'] = []
    for rw in rws:
        cmp_ = compare_detected(rw, det) if det else None
        if cmp_ is not None:
            # la mesure du revetement s'arrete parfois avant le bout (marquages, croisement) : les bouts de la piste
            # detectee par render/runways, s'ils vont plus loin de 50 m, etendent le rectangle
            a, b = cmp_['along_m'] - cmp_['L_det'] / 2, cmp_['along_m'] + cmp_['L_det'] / 2
            if a < rw.s_ends[0] - 50 or b > rw.s_ends[1] + 50:
                rw.s_ends = (min(rw.s_ends[0], a), max(rw.s_ends[1], b))
                res.setdefault('bouts_etendus_par_detection', []).append(rw.name)
        res['runways'].append({'name': rw.name, 'L_jeu': rw.L, 'W_jeu': rw.W, 'e_droite': rw.e[+1], 'e_gauche': rw.e[-1],
                               's_paved': rw.s_paved, 's_ends': rw.s_ends, 'paved_frac': rw.paved_frac, 'edge_ok': rw.e_measured_ok,
                               'detectee': cmp_})
    seen, zones, rejected = [], [], []
    for rw in rws:
        others = [o for o in rws if o is not rw]
        a, b, c = detect_exits(rw, grids[rw.name], others)
        seen += dedupe_seen(merge_joined(a))
        zones += b
        rejected += c
    rn5x, brs, ents = ([], [], [])
    if r is not None:
        rn5x, brs, ents = rn5_exits(r, rws)
    match(seen, rn5x, grids)
    for x in rn5x:
        x['in_zone'] = (not x.get('why')) and x['seen'] is None and in_zone(x, zones, grids)
    res.update({'seen': seen, 'zones': zones, 'rejected': rejected, 'rn5x': rn5x, 'n_bretelles': len(brs), 'n_entrees': len(ents)})
    ctx = {'img': img, 'g': g, 'pav': pav, 'rws': rws, 'grids': grids}
    return res, ctx


# ---------- l'inventaire ----------
def _r(v, n):
    return None if v is None else round(float(v), n)


def _sort_key(e):
    return (e['runway'], e['kind'], e['sign'], e['s'], _along(e))


def _assemble(res, ctx):
    """Les sorties de l'inventaire (dicts de travail, dans l'ordre piste, bord, abscisse, ids S1, S2...), a partir de
    l'analyse : toutes les sorties vues (appariees ou non), puis les sorties du .rn5 que rien ne montre sur le revetement."""
    liens = {}
    for x in res['rn5x']:
        if not x.get('why') and x['seen'] is not None:
            liens.setdefault(id(x['seen']), []).append(x)
    items = []
    for e in res['seen']:
        rn = liens.get(id(e), [])
        main = min(rn, key=lambda x: x['d_seen']) if rn else None
        largeur = round(float(e['width_m']), 1)
        prov = PROV_RN5_VUE if rn else PROV_VUE
        classe = classe_de(largeur)
        statut = STATUT_CERTAINE if (rn or classe == CLASSE_LARGE) else STATUT_CANDIDATE
        items.append({'ref': e, 'runway': e['runway'], 'kind': e['kind'], 'sign': e['sign'], 's': e['s'], 'along': _along(e),
                      'cote': e['cote'], 'x': e['x'], 'z': e['z'], 'largeur': largeur, 'profondeur': round(float(e['depth_m']), 1),
                      'classe': classe, 'provenance': prov, 'statut': statut, 'rn5': rn, 'main': main, 'note': None,
                      'axe': axe_points(e['rw'], ctx['grids'][e['runway']], e)})
    for x in res['rn5x']:
        if x.get('why') or x['seen'] is not None:
            continue
        items.append({'ref': None, 'runway': x['runway'], 'kind': x['kind'], 'sign': x['sign'], 's': x['s'], 'along': _along(x),
                      'cote': x['cote'], 'x': x['x'], 'z': x['z'], 'largeur': None, 'profondeur': None, 'classe': None,
                      'provenance': PROV_RN5, 'statut': STATUT_RN5_SEULE, 'rn5': [x], 'main': x,
                      'note': 'zone collee' if x.get('in_zone') else None, 'axe': []})
    items.sort(key=lambda it: (it['runway'], it['kind'], it['sign'], it['s'], it['along']))
    for i, it in enumerate(items, 1):
        it['id'] = f'S{i}'
    return items


class Inventaire:
    """L'inventaire des sorties d'une base : `doc` (le contenu de sorties.json), `sorties` (la liste de doc['sorties']),
    et ce qu'il faut a la visee : retrouver une sortie par (bretelle, troncon) du .rn5, savoir si un point est sur une piste. `contacts` : le contact
    de chaque sortie avec la piste (m), tel que l'inventaire l'a mesure ; il n'est pas dans `doc`."""

    def __init__(self, doc, rws, ctx=None, marques=None, contacts=None):
        self.doc = doc
        self.sorties = doc['sorties']
        self.rws = rws
        self.ctx = ctx
        self.marques = marques or []
        self.contacts = contacts or {}      # id de sortie -> longueur (m) de son contact avec la piste ; None pour une sortie du jeu seul (`rn5_seule`)
        self._par_id = {s['id']: s for s in self.sorties}
        self._liens = {}
        for s in self.sorties:
            for ln in s.get('rn5_liees', []):
                self._liens[(ln['bretelle'], ln['troncon'])] = s['id']

    def sortie(self, sid):
        return self._par_id.get(sid)

    def liee(self, bretelle, troncon):
        """L'id de la sortie de l'inventaire a laquelle appartient la bretelle (ou l'entree non typee) et son troncon, ou None."""
        return self._liens.get((bretelle, troncon))

    def dans_piste(self, x, z):
        """Le point (x, z) est-il dans le rectangle mesure d'une piste (bords et bouts mesures, gonfles de MARGIN_M) ?"""
        for rw in self.rws:
            s, t = rw.to_st(x, z)
            if (rw.s_ends[0] - MARGIN_M <= s <= rw.s_ends[1] + MARGIN_M
                    and -rw.e[-1] - MARGIN_M <= t <= rw.e[+1] + MARGIN_M):
                return True
        return False


def _compter(sorties):
    par_statut = {k: 0 for k in (STATUT_CERTAINE, STATUT_CANDIDATE, STATUT_RN5_SEULE)}
    par_prov = {k: 0 for k in (PROV_RN5, PROV_VUE, PROV_RN5_VUE)}
    for s in sorties:
        par_statut[s['statut']] += 1
        par_prov[s['provenance']] += 1
    return {'par_statut': par_statut, 'par_provenance': par_prov}


def inventaire_base(theatre, base, folder, r, with_detection=True, log=None):
    """L'inventaire de la base `base` : capture F10 du dossier `folder`, Rn5 `r` (ou None). Retourne un Inventaire ;
    toute erreur de lecture ou de calcul est levee telle quelle (cmd_visee en fait un arret)."""
    res, ctx = analyse_base(theatre, folder, r, with_detection, log)
    doc = {'theatre': theatre, 'base': base, 'capture': str(folder), 'pistes': [], 'sorties': [], 'comptes': {}}
    if ctx is None:
        doc['ecartee'] = res['skip']
        doc['comptes'] = _compter([])
        return Inventaire(doc, [], None)
    for rw, m in zip(ctx['rws'], res['runways']):
        det = m['detectee']
        doc['pistes'].append({
            'nom': rw.name, 'longueur_jeu_m': _r(rw.L, 1), 'largeur_jeu_m': _r(rw.W, 1),
            'centre': {'x': _r(rw.c[0], 2), 'z': _r(rw.c[1], 2)}, 'cap_deg': _r(math.degrees(rw.h) % 360.0, 2),
            'bord_droit_m': _r(rw.e[+1], 1), 'bord_gauche_m': _r(rw.e[-1], 1),
            'bouts_s_m': [_r(rw.s_ends[0], 1), _r(rw.s_ends[1], 1)], 'bouts_revetus_s_m': [_r(rw.s_paved[0], 1), _r(rw.s_paved[1], 1)],
            'part_revetue': _r(rw.paved_frac, 3), 'recoupee_par_detection': det is not None})
    if res.get('pistes_non_revetues'):
        doc['pistes_non_revetues'] = res['pistes_non_revetues']
    if res.get('detection_erreur'):
        doc['detection_erreur'] = res['detection_erreur']
    items = _assemble(res, ctx)
    for it in items:
        s = {'id': it['id'], 'piste': it['runway'], 'cote': it['cote'], 'x': _r(it['x'], 2), 'z': _r(it['z'], 2),
             'axe': [[_r(x, 2), _r(z, 2)] for x, z in it['axe']], 'largeur_m': it['largeur'], 'profondeur_m': it['profondeur'],
             'classe': it['classe'], 'provenance': it['provenance'], 'statut': it['statut']}
        main = it['main']
        if it['rn5']:
            s['bretelle'], s['noeud'], s['troncon'] = main['group'], main['node'], main['seg']
            s['rn5_liees'] = [{'bretelle': g_, 'noeud': n_, 'troncon': t_} for x in it['rn5'] for g_, t_, n_ in x['liees']]
        if it['note']:
            s['note'] = it['note']
        doc['sorties'].append(s)
    doc['comptes'] = _compter(doc['sorties'])
    marques = [(it['id'], it['x'], it['z'], it['provenance'], it['statut'], it['classe']) for it in items]
    contacts = {it['id']: (float(it['ref']['contact_m']) if it['ref'] is not None else None) for it in items}
    return Inventaire(doc, ctx['rws'], ctx, marques, contacts)


# ---------- l'image de controle ----------
GREEN, RED, ORANGE, BLUE, YELLOW = (0, 170, 0), (230, 0, 0), (255, 140, 0), (0, 80, 255), (240, 200, 0)


def _rc(g, x, z):
    r, c = g.xz_to_rc(x, z)
    return int(round(c)), int(round(r))


def _mark(canvas, g, x, z, off, scale, color, label=None, radius=10, th=2, cross=False):
    c, r = _rc(g, x, z)
    p = (int(round((c - off[0]) * scale)), int(round((r - off[1]) * scale)))
    if cross:
        cv2.drawMarker(canvas, p, color, cv2.MARKER_TILTED_CROSS, radius * 2, th, cv2.LINE_AA)
    else:
        cv2.circle(canvas, p, radius, color, th, cv2.LINE_AA)
    if label:
        cv2.putText(canvas, label, (p[0] + radius + 2, p[1] - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(canvas, label, (p[0] + radius + 2, p[1] - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)


def image_controle(inv, titre=None, max_px=CONTROLE_MAX_PX):
    """La mosaique autour des pistes (rectangles mesures en jaune), les sorties vues hors graphe (rouge : certaines ;
    orange : candidates) et les sorties du .rn5 seules (croix bleue) marquees de leur id, les sorties rn5+vue d'un cercle
    vert sans id. Image RGB (ndarray), au plus max_px de cote ; None si l'inventaire n'a pas de piste."""
    ctx = inv.ctx
    if ctx is None:
        return None
    img, g, rws = ctx['img'], ctx['g'], ctx['rws']
    cs, rs = [], []
    for rw in rws:
        for s in rw.s_ends:
            for t in (-rw.e[-1] - 250, rw.e[+1] + 250):
                c, r = _rc(g, *rw.to_xz(s, t))
                cs.append(c)
                rs.append(r)
    c0, c1 = max(min(cs), 0), min(max(cs), img.shape[1])
    r0, r1 = max(min(rs), 0), min(max(rs), img.shape[0])
    crop = img[r0:r1, c0:c1]
    scale = min(1.0, max_px / max(crop.shape[:2]))
    canvas = cv2.resize(crop, (max(1, int(crop.shape[1] * scale)), max(1, int(crop.shape[0] * scale))), interpolation=cv2.INTER_AREA)
    canvas = np.ascontiguousarray(canvas)
    off = (c0, r0)
    for rw in rws:
        pts = []
        for s, t in ((rw.s_ends[0], -rw.e[-1]), (rw.s_ends[1], -rw.e[-1]), (rw.s_ends[1], rw.e[+1]), (rw.s_ends[0], rw.e[+1])):
            c, r = _rc(g, *rw.to_xz(s, t))
            pts.append(((c - off[0]) * scale, (r - off[1]) * scale))
        cv2.polylines(canvas, [np.round(np.array(pts)).astype(np.int32)], True, YELLOW, 1, cv2.LINE_AA)
    rad = max(6, int(round(12 * scale ** 0.3)))
    for sid, x, z, prov, statut, _classe in inv.marques:
        if prov == PROV_RN5_VUE:
            _mark(canvas, g, x, z, off, scale, GREEN, None, radius=rad)
        elif prov == PROV_VUE:
            _mark(canvas, g, x, z, off, scale, RED if statut == STATUT_CERTAINE else ORANGE, sid, radius=rad)
        else:
            _mark(canvas, g, x, z, off, scale, BLUE, sid, radius=rad, cross=True)
    if titre:
        cv2.rectangle(canvas, (0, 0), (min(canvas.shape[1], 9 * len(titre) + 10), 22), (255, 255, 255), -1)
        cv2.putText(canvas, titre, (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
    return canvas


def _write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_bytes(data)
    tmp.replace(path)


def ecrire(inv, dossier):
    """Ecrit sorties.json et sorties_controle.png dans `dossier` (celui de vues.json). Sans piste mesuree, pas d'image (et
    l'image d'une passe precedente est retiree : elle ne dirait plus la verite)."""
    dossier = Path(dossier)
    _write_bytes(dossier / 'sorties.json', (json.dumps(inv.doc, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))
    png = dossier / 'sorties_controle.png'
    titre = (f'{inv.doc["theatre"]} {inv.doc["base"]} - vert: rn5+vue / rouge: vue large / orange: vue etroite / '
             f'bleu X: rn5 seule')
    canvas = image_controle(inv, titre)
    if canvas is None:
        png.unlink(missing_ok=True)
        return
    ok, buf = cv2.imencode('.png', cv2.cvtColor(canvas, cv2.COLOR_RGB2BGR))
    if not ok:
        raise RuntimeError('image de controle : encodage impossible')
    _write_bytes(png, buf.tobytes())
