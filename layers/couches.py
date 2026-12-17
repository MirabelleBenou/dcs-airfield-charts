"""Construction des couches a partir des blocs de sup5 : lignes (segments reunis bout a bout) et polygones (triangles
reunis). Bibliotheque standard seulement ; les coordonnees sont celles du repere du theatre de DCS (x nord, z est, metres).

Aucun sommet n'est simplifie, lisse ni deplace. Reunir deux segments dont les extremites coincident a 0,1 m prend, pour
le sommet commun, l'extremite du segment precedent (l'autre est le meme sommet, a 0,1 m pres).
"""
import math
from collections import Counter, defaultdict
from typing import Dict, List, Tuple

TOL = 0.1          # metres : deux extremites a moins de TOL sont le meme noeud


class Noeuds:
    """Regroupe des points a moins de TOL (grille de TOL, voisinage 3 x 3)."""

    def __init__(self, tol=TOL):
        self.t = tol
        self.cells: Dict[Tuple[int, int], List[Tuple[int, float, float]]] = {}
        self.n = 0

    def id(self, x, z):
        t = self.t
        cx, cz = int(x // t), int(z // t)
        cells = self.cells
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                lst = cells.get((cx + dx, cz + dz))
                if lst:
                    for nid, nx, nz in lst:
                        if math.hypot(nx - x, nz - z) <= t:
                            return nid
        nid = self.n
        self.n += 1
        cells.setdefault((cx, cz), []).append((nid, x, z))
        return nid


def construire_lignes(segments):
    """segments : liste de (rang_du_bloc, (ax, az), (bx, bz)).
    Retourne (lignes, stats) ; lignes = liste de (rang_min, [(x, z), ...]) ; une ligne va d'un noeud de degre different
    de 2 (extremite ou carrefour) au suivant (ou boucle sur elle-meme). Les segments nuls et les doublons exacts sont
    ecartes (comptes dans stats ; aucun sommet n'est perdu : il appartient a un autre segment)."""
    nodes = Noeuds()
    S = []
    seen = set()
    nuls = doublons = 0
    for rank, pa, pb in segments:
        na, nb = nodes.id(*pa), nodes.id(*pb)
        if na == nb:
            nuls += 1
            continue
        key = (na, nb) if na < nb else (nb, na)
        if key in seen:
            doublons += 1
            continue
        seen.add(key)
        S.append((na, nb, rank, pa, pb))
    adj = defaultdict(list)
    for i, (na, nb, _, _, _) in enumerate(S):
        adj[na].append(i)
        adj[nb].append(i)
    used = [False] * len(S)
    lignes = []

    def marcher(depart, i):
        pts, ranks, node = [], [], depart
        while True:
            na, nb, rank, pa, pb = S[i]
            used[i] = True
            ranks.append(rank)
            if na == node:
                p0, p1, nxt = pa, pb, nb
            else:
                p0, p1, nxt = pb, pa, na
            if not pts:
                pts.append(p0)
            pts.append(p1)
            node = nxt
            if len(adj[node]) != 2:
                break
            j = adj[node][0] if adj[node][0] != i else adj[node][1]
            if used[j]:
                break
            i = j
        lignes.append((min(ranks), pts))

    order = sorted(adj, key=lambda n: min(adj[n]))         # ordre d'apparition dans le fichier
    for node in order:
        if len(adj[node]) != 2:
            for i in adj[node]:
                if not used[i]:
                    marcher(node, i)
    for i in range(len(S)):                                  # boucles fermees
        if not used[i]:
            marcher(S[i][0], i)
    lignes.sort(key=lambda l: (l[0], l[1][0]))
    return lignes, {'segments_lus': len(segments), 'segments_nuls': nuls, 'segments_doublons': doublons,
                    'segments_retenus': len(S), 'lignes': len(lignes), 'noeuds': nodes.n}


def _aire2(p0, p1, p2):
    """Deux fois l'aire signee dans le plan (est = z, nord = x) : positive si le triangle tourne dans le sens
    trigonometrique."""
    return (p1[1] - p0[1]) * (p2[0] - p0[0]) - (p2[1] - p0[1]) * (p1[0] - p0[0])


def aire_anneau(ring):
    """Aire signee (m2) d'un anneau [(x, z), ...] (ferme ou non), plan (est = z, nord = x), positive si trigonometrique."""
    s = 0.0
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        s += a[1] * b[0] - b[1] * a[0]
    return s / 2.0


def _dans(ring, p):
    """Le point p = (x, z) est-il dans l'anneau (rayon vers l'est) ?"""
    x, z = p
    inside = False
    n = len(ring)
    for i in range(n):
        x1, z1 = ring[i]
        x2, z2 = ring[(i + 1) % n]
        if (x1 > x) != (x2 > x):
            zc = z1 + (x - x1) * (z2 - z1) / (x2 - x1)
            if zc > z:
                inside = not inside
    return inside


def construire_polygones(triangles):
    """triangles : liste de (rang_du_bloc, (p0, p1, p2)), p = (x, z).
    Retourne (polygones, ouvertes, stats) ; polygones = liste de (rang_min, [polygone, ...]) ou un polygone est
    [anneau_exterieur, trou, ...] (anneaux fermes : premier point repete en fin), orientes comme RFC 7946 (exterieur
    trigonometrique dans le plan est/nord). ouvertes = liste de (rang_min, [(x, z), ...]) : les contours qui ne se
    ferment pas (stats['anneaux_ouverts'] = leur nombre) ; aucun contour n'est perdu."""
    nodes = Noeuds()
    coords: List[Tuple[float, float]] = []
    tris = []
    degeneres = 0
    for rank, pts in triangles:
        ids = []
        for p in pts:
            before = nodes.n
            nid = nodes.id(*p)
            if nid == before:
                coords.append(p)
            ids.append(nid)
        if len(set(ids)) < 3 or _aire2(*pts) == 0:
            degeneres += 1
            continue
        if _aire2(*pts) < 0:
            ids[1], ids[2] = ids[2], ids[1]
        tris.append((rank, ids))
    parent = list(range(nodes.n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    E = Counter()
    for _, (a, b, c) in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            E[(u, v)] += 1
        parent[find(a)] = find(b)
        parent[find(b)] = find(c)
    comp_rank: Dict[int, int] = {}
    for rank, (a, _, _) in tris:
        r = find(a)
        comp_rank[r] = min(rank, comp_rank.get(r, rank))
    out = defaultdict(list)
    for (u, v), c in E.items():
        if c > E.get((v, u), 0):                 # arete de contour : plus de passages dans ce sens que dans l'autre
            out[u].append(v)
    used = set()
    rings = []                                  # (composante, anneau)
    ouverts = 0
    ouvertes = []
    for u in list(out):
        for v in list(out[u]):
            if (u, v) in used:
                continue
            ring = [u]
            a, b = u, v
            ok = True
            while True:
                used.add((a, b))
                ring.append(b)
                if b == u:
                    break
                nxt = [w for w in out.get(b, ()) if (b, w) not in used]
                if not nxt:
                    ok = False
                    break
                a, b = b, nxt[0]
            if ok:
                rings.append((find(u), [coords[i] for i in ring]))
            else:
                ouverts += 1
                ouvertes.append((comp_rank.get(find(u), 0), [coords[i] for i in ring]))
    par_comp = defaultdict(list)
    for comp, ring in rings:
        par_comp[comp].append(ring)
    polygones = []
    for comp, rs in par_comp.items():
        outers = [r for r in rs if aire_anneau(r[:-1]) > 0]
        holes = [r for r in rs if aire_anneau(r[:-1]) <= 0]
        polys = [[o] for o in sorted(outers, key=lambda r: -aire_anneau(r[:-1]))]
        for h in holes:
            for poly in reversed(polys):             # le plus petit exterieur qui contient le trou
                if _dans(poly[0][:-1], h[0]):
                    poly.append(h)
                    break
        if polys:
            polygones.append((comp_rank.get(comp, 0), polys))
    polygones.sort(key=lambda p: (p[0], p[1][0][0][0]))
    ouvertes.sort(key=lambda p: (p[0], p[1][0]))
    return polygones, ouvertes, {'triangles_lus': len(triangles), 'triangles_degeneres': degeneres, 'composantes': len(par_comp),
                       'anneaux_ouverts': ouverts, 'noeuds': nodes.n}
