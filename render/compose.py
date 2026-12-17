"""Assemblage des pages d'un chart : 10-9, puis 10-9A, 10-9B... selon la regle du cadrage 4.5, puis les pages d'approche 11-x."""
import base64
import io
import math

import cv2
import numpy as np
from PIL import Image
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry import box as sbox
from shapely.ops import substring
from shapely.strtree import STRtree

from . import dcsdata, directory, geo, layout, vector
from .fonts import CAP_HEIGHT, pt, text_width
from .page import (BEARING_SIZE, CapEnd, GradLabel, GRAD_SIZE, grad_blockers, FOND_PX_MM, FOND_S_MAX, SYM_INSET_R, SYM_PLAN_R, CORNER_PAD, CORNER_PAD_Y, FRAME_CELL, FRAME_W, FRAME_X, FT, LAST_ROW_Y, LEGEND_Y, PAGE_H, PAGE_W, PLAN_MARGIN_M,
                   ROW_PITCH, X0, X1, PageOut, View, cells_from_mask, draw_scene, edge_ticks, fond_circles, fond_number_elems,
                   footer, header, legend, north_block, number_elems, rot_box, rw_axes, runway_table, runway_polygon, scale_block, scale_plan,
                   elem_geom, elems_geom, grad_element, navaid_groups, navaid_label_elems, place_caps, place_graduations, place_navaid_labels,
                   cap_element)
from .svgdoc import BAND, INK, INK2, TAXI, Doc, circle, f, line, rect, slug, text, with_halo

NORTH_WH = (16.0, 20.0)
SCALE_H = 10.0
LABEL_H, LABEL_PAD = 3.0, 1.6
LABEL_STROKE_HALF_MM = 0.1   # le trait de 0,2 mm du cadre d'etiquette, compte par `elem_geom`, ne l'est pas par `free()` : zones interdites elargies d'autant
LOG_ERROR_LABEL = 'ERREUR etiquette de taxiway sans place'
RW_EXT_M, RW_EXT_W = 120.0, 8.0
JONCTION_M = 15.0                    # un taxiway nomme touche une piste s'il passe a moins de 15 m de son bord ou de son bout
ENTREE_FUSION_M = 80.0               # les jonctions d'un meme nom sur une meme piste a moins de 80 m l'une de l'autre n'en font qu'une
ENTREE_LONGUEUR_M = 120.0            # longueur (m) de la ligne d'une entree qui recoit l'etiquette, hors du rectangle de la piste
SEUIL_M = 400.0                      # une entree est « bout de piste » si sa jonction est a 400 m au plus d'un bout de la piste, ou au dela
SORTIE_DIR_M = 60.0                  # la direction d'une entree : de la jonction au point situe a 60 m le long de sa ligne (ou au bout)
SORTIE_RAPIDE_DEG = 50.0             # une entree est « sortie rapide » si sa direction fait 50 degres au plus avec l'axe de la piste
RUNWAY_FREE_M = 20.0
PARKING_FREE_MM = 2.5
NAVAID_FREE_MM = 1.0                  # marge autour d'un symbole de balise que les encarts d'une page neuve evitent
NUM_SIZE = pt(6.0)


def ground_bbox(rings, parkings):
    xs = [r[:, 0] for r in rings] + [np.array([p.x for p in parkings])]
    zs = [r[:, 1] for r in rings] + [np.array([p.z for p in parkings])]
    xs, zs = np.concatenate(xs), np.concatenate(zs)
    return float(xs.min()), float(xs.max()), float(zs.min()), float(zs.max())


def plan_view_f10(data, frame):
    """Lot heliports-fond (4.2) : plan centre sur la boite des aires (centre +- longueur / 2) ; 1:5 000 au plus."""
    fx, fy, fw, fh = frame
    xs0 = [p.x - p.length / 2 for p in data.parkings]
    xs1 = [p.x + p.length / 2 for p in data.parkings]
    zs0 = [p.z - p.length / 2 for p in data.parkings]
    zs1 = [p.z + p.length / 2 for p in data.parkings]
    x0, x1, z0, z1 = min(xs0), max(xs1), min(zs0), max(zs1)
    s = min(FOND_S_MAX, fw / (z1 - z0 + 2 * PLAN_MARGIN_M), fh / (x1 - x0 + 2 * PLAN_MARGIN_M))
    return View(s, (x0 + x1) / 2, (z0 + z1) / 2, fx + fw / 2, fy + fh / 2)


def plan_view(data, frame):
    fx, fy, fw, fh = frame
    x0, x1, z0, z1 = ground_bbox(data.pav_rings, data.parkings)
    for rw in data.runways:                      # lot pistes-v1 : le plan montre les pistes en entier (extremites comprises)
        for px, pz in (rw.p0, rw.p1):
            x0, x1, z0, z1 = min(x0, px), max(x1, px), min(z0, pz), max(z1, pz)
    s = min(fw / (z1 - z0 + 2 * PLAN_MARGIN_M), fh / (x1 - x0 + 2 * PLAN_MARGIN_M))
    return View(s, (x0 + x1) / 2, (z0 + z1) / 2, fx + fw / 2, fy + fh / 2)


def fond_image(view, frame, data, soften=True):
    """Lot heliports-fond (4.3) : la mosaique (icone et nom effaces) sur le terrain couvert par le cadre a l'echelle du plan,
    reechantillonnee en bicubique a la resolution du PNG ; hors de la mosaique : gris (222, 222, 222) ; adoucie
    (directory.soften) sauf `soften=False`. Retourne une image PIL RGB."""
    fx, fy, fw, fh = frame
    g, img, s = data.georef, data.f10_img, view.s
    wpx, hpx = int(round(fw * FOND_PX_MM)), int(round(fh * FOND_PX_MM))
    zc_l, xc_t = view.zc - (fw / 2) / s, view.xc + (fh / 2) / s
    u0, u1 = (zc_l - g.z_left) / g.mpp, (zc_l + fw / s - g.z_left) / g.mpp
    v0, v1 = (g.x_top - xc_t) / g.mpp, (g.x_top - (xc_t - fh / s)) / g.mpp
    wc0, wc1 = int(math.floor(u0)) - 2, int(math.ceil(u1)) + 2
    wr0, wr1 = int(math.floor(v0)) - 2, int(math.ceil(v1)) + 2
    H, W = img.shape[:2]
    win = np.empty((wr1 - wr0, wc1 - wc0, 3), np.uint8)
    win[:] = (222, 222, 222)
    a0, a1, b0, b1 = max(wr0, 0), min(wr1, H), max(wc0, 0), min(wc1, W)
    if a1 > a0 and b1 > b0:
        win[a0 - wr0:a1 - wr0, b0 - wc0:b1 - wc0] = img[a0:a1, b0:b1]
    bg = Image.fromarray(win).resize((wpx, hpx), Image.BICUBIC, box=(u0 - wc0, v0 - wr0, u1 - wc0, v1 - wr0))
    return directory.soften(bg) if soften else bg


def fond_image_elem(view, frame, data):
    """L'unique <image> du calque `F10 map` : exactement le cadre, JPEG qualite 88 en data: base64."""
    fx, fy, fw, fh = frame
    buf = io.BytesIO()
    fond_image(view, frame, data).save(buf, 'JPEG', quality=88)
    href = 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()
    return f'<image x="{f(fx)}" y="{f(fy)}" width="{f(fw)}" height="{f(fh)}" preserveAspectRatio="none" href="{href}" xlink:href="{href}"/>'


def poly_cells(poly_mm, origin, shape, grow_mm=0.0):
    """Rasterise un polygone (mm) dans une grille de cellules de CELL_MM ; grow_mm : epaississement."""
    img = np.zeros(shape, np.uint8)
    pts = np.array([[(x - origin[0]) / FRAME_CELL, (y - origin[1]) / FRAME_CELL] for x, y in poly_mm]) * 16
    cv2.fillPoly(img, [pts.astype(np.int32)], 1, lineType=cv2.LINE_8, shift=4)
    if grow_mm > 0:
        n = int(round(grow_mm / FRAME_CELL)) * 2 + 1
        img = cv2.dilate(img, cv2.getStructuringElement(cv2.MORPH_RECT, (n, n)))
    return img > 0


def corner_rects(frame, wh):
    fx, fy, fw, fh = frame
    w, h = wh
    px, py = CORNER_PAD, CORNER_PAD_Y
    return {'BL': (fx + px, fy + fh - py - h, fx + px + w, fy + fh - py),
            'BR': (fx + fw - px - w, fy + fh - py - h, fx + fw - px, fy + fh - py),
            'TL': (fx + px, fy + py, fx + px + w, fy + py + h),
            'TR': (fx + fw - px - w, fy + py, fx + fw - px, fy + py + h)}


def choose_corners(frame, north_wh, scale_wh, cover, park_xy):
    """Un coin pour le nord et un autre pour l'echelle : celui qui recouvre le moins de revetement et aucun parking ;
    deux blocs jamais dans le meme coin. cover(rect) -> surface occupee (cellules)."""
    fx, fy = frame[0], frame[1]
    cn, cs = corner_rects(frame, north_wh), corner_rects(frame, scale_wh)
    pref = ['BL', 'BR', 'TL', 'TR']

    def cost(rc):
        pad = 0.5
        for x, y in park_xy:
            if rc[0] - pad <= x <= rc[2] + pad and rc[1] - pad <= y <= rc[3] + pad:
                return math.inf
        return cover(rc)
    best = None
    for a in pref:
        for b in pref:
            if a == b:
                continue
            c = cost(cn[a]) + cost(cs[b])
            if best is None or c < best[0]:
                best = (c, a, b)
    _, a, b = best
    return a, cn[a], b, cs[b]


def graticule_specs(view, frame, proj):
    """Graduations lat/lon a la minute : [(trait (chaine SVG), libelle GradLabel ou None)] dans l'ordre d'ecriture (bord gauche,
    bord droit, haut, bas ; chaque trait porte son libelle, celui du bord droit ancre `end`, en miroir de celui du bord gauche)."""
    fx, fy, fw, fh = frame
    left, right, top, bot = edge_ticks(view, frame, proj)
    size = GRAD_SIZE
    tl = 1.8
    out = []
    for y, lab in left:
        out.append((line(fx, y, fx + tl, y, INK, 0.3), GradLabel(fx + tl + 0.6, y + size * CAP_HEIGHT / 2, lab, 'start')))
    for y, lab in right:
        out.append((line(fx + fw, y, fx + fw - tl, y, INK, 0.3), GradLabel(fx + fw - tl - 0.6, y + size * CAP_HEIGHT / 2, lab, 'end')))
    for x, lab in top:
        out.append((line(x, fy, x, fy + tl, INK, 0.3), GradLabel(x, fy + tl + 0.6 + size * CAP_HEIGHT, lab, 'middle')))
    for x, lab in bot:
        out.append((line(x, fy + fh, x, fy + fh - tl, INK, 0.3), GradLabel(x, fy + fh - tl - 0.6, lab, 'middle')))
    return out


def graticule(doc, view, frame, proj, obstacles=None, specs=None, halo=False):
    """Traits et libelles des graduations ; les libelles passent par `page.place_graduations` (cadrage 2.3). Retourne la liste
    des resultats (un par libelle) pour le resume du moteur. `halo` (lot ac-variante-contexte, 2.5) : chaque libelle est precede de
    son halo blanc (plan sur le fond F10)."""
    L = 'Frame & grid'
    specs = specs if specs is not None else graticule_specs(view, frame, proj)
    res = place_graduations([lab for _, lab in specs if lab], frame, obstacles or {})
    it = iter(res)
    for ln, lab in specs:
        doc.add(L, ln)
        if lab:
            x, y, reason = next(it)
            if x is not None:
                doc.add(L, with_halo(grad_element(lab, x, y)) if halo else grad_element(lab, x, y))
    return res


def navaid_plan(view, frame, data):
    """Balises du plan : ([(balise, X, Y)], groupes). Les balises dont les symboles sont a 6 mm au plus sur la page (de proche
    en proche) forment un groupe qui n'a qu'une etiquette (lot balises, addendum 1) : ligne 1 : les types (puis l'indicatif
    s'il est commun), ligne 2 : les textes, joints par ' · '. Chaque groupe : {'members', 'lines', 'xs', 'ys'}."""
    fx, fy, fw, fh = frame
    shown = []
    for b in data.beacons:
        X, Y = view.pt(b.x, b.z)
        if fx + 1.5 < X < fx + fw - 1.5 and fy + 1.5 < Y < fy + fh - 1.5:
            shown.append((b, X, Y))
    groups = []
    for grp in navaid_groups([(X, Y) for _, X, Y in shown]):
        gb = [shown[k][0] for k in grp]
        b = gb[0]
        if len(gb) == 1:
            l1, l2 = f'{b.kind} {b.callsign}', b.text
        else:
            calls = {x.callsign for x in gb}
            if len(calls) == 1:
                l1 = ' · '.join(x.kind for x in gb) + f' {b.callsign}'
            else:
                l1 = ' · '.join(f'{x.kind} {x.callsign}' for x in gb)
            l2 = ' · '.join(x.text for x in gb)
        groups.append({'members': grp, 'lines': (l1, l2), 'xs': [shown[k][1] for k in grp], 'ys': [shown[k][2] for k in grp]})
    return shown, groups


def navaid_symbol_elems(kind, X, Y):
    """Symbole d'une balise : cercle pointille (NDB) ou hexagone (les autres), et son point central."""
    if kind == 'NDB':
        return [circle(X, Y, 1.35, '#FFFFFF', INK, 0.3, 'stroke-dasharray="0.5 0.5"'), circle(X, Y, 0.3, INK)]
    r = 1.5
    pts = ' '.join(f'{f(X + r * math.cos(math.radians(60 * k)))},{f(Y + r * math.sin(math.radians(60 * k)))}' for k in range(6))
    return [f'<polygon points="{pts}" fill="#FFFFFF" stroke="{INK}" stroke-width="0.3"/>', circle(X, Y, 0.3, INK)]


def navaid_geoms(shown, groups, label_elems):
    """Geometries (symboles, puis libelles) ; label_elems : liste, un element par groupe, de [ligne 1, ligne 2]."""
    syms = [elems_geom(navaid_symbol_elems(b.kind, X, Y)) for b, X, Y in shown]
    return syms + [elems_geom(e) for e in label_elems]


def navaid_cells(symbols_mm, origin, shape, free_mm=NAVAID_FREE_MM):
    """Masque d'occupation des symboles de balise : `symbols_mm`, liste des boites englobantes (xmin, ymin, xmax, ymax, en mm) des
    symboles ; chaque boite, agrandie de `free_mm` de chaque cote, marque les cellules qu'elle touche (grille de FRAME_CELL, `origin`
    = coin haut gauche du cadre, `shape` = forme de la grille). Les libelles ne comptent pas."""
    mask = np.zeros(shape, bool)
    for x0, y0, x1, y1 in symbols_mm:
        x0, y0, x1, y1 = x0 - free_mm, y0 - free_mm, x1 + free_mm, y1 + free_mm
        mask |= poly_cells([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], origin, shape)
    return mask


def navaids(doc, view, frame, data, runways=(), caps=(), halo=False, ticks=(), covers=()):
    """Symboles et libelles des balises du plan ; les libelles passent par `page.place_navaid_labels` (cadrage 2.2) : a droite
    du symbole, ou a gauche, dessous, dessus s'ils touchent une piste (`runways`), un cap (`caps`) ou un trait de graduation (`ticks`,
    lot ac-chevauchements-etiquettes : geometries shapely) ou un encart (`covers` : rectangles blancs des encarts, sauf pour une
    balise dont le symbole est sous un encart : voir `page.place_navaid_labels`).
    Retourne (geometries des symboles et des libelles, [(groupe, position, libre)]). `halo` (lot ac-variante-contexte, 2.5) : chaque
    ligne de libelle est precedee de son halo blanc (plan sur le fond F10)."""
    L = 'Navaids'
    shown, groups = navaid_plan(view, frame, data)
    placed = place_navaid_labels([(g['lines'], g['xs'], g['ys']) for g in groups], frame, runways, caps, ticks, covers)
    first = {g['members'][0]: k for k, g in enumerate(groups)}
    for i, (b, X, Y) in enumerate(shown):
        for e in navaid_symbol_elems(b.kind, X, Y):
            doc.add(L, e)
        if i in first:
            for e in placed[first[i]][1]:
                doc.add(L, with_halo(e) if halo else e)
    return navaid_geoms(shown, groups, [p[1] for p in placed]), [(g, p[0], p[2]) for g, p in zip(groups, placed)]


def inset_cover_elem(box):
    """Le fond blanc d'un encart : cadre et titre (ce que l'encart masque sur le plan)."""
    return rect(box.x - 0.3, box.y - layout.TITLE_MM, box.w + 0.6, box.total_h + 0.3, '#FFFFFF')


def draw_inset(doc, box, data, parkings_all, clip_prefix='clip-inset'):
    """Sous-calque d'un encart : fond, contenu decoupe, cadre, titre."""
    z = box.zone
    g = data.georef
    xc, zc = z.center
    view = View(box.s, xc, zc, box.x + box.w / 2, box.y + box.h / 2)
    half_x, half_z = box.h / 2 / box.s + 2.0, box.w / 2 / box.s + 2.0
    r0 = int(max(0, math.floor((g.x_top - (xc + half_x)) / g.mpp)))
    r1 = int(min(g.height, math.ceil((g.x_top - (xc - half_x)) / g.mpp)))
    c0 = int(max(0, math.floor((zc - half_z - g.z_left) / g.mpp)))
    c1 = int(min(g.width, math.ceil((zc + half_z - g.z_left) / g.mpp)))
    rings_p = rings_b = []
    if r1 > r0 and c1 > c0:
        rings_p = vector.mask_rings(data.masks['pav'], g, vector.PAVEMENT_SIMPLIFY_M, (r0, r1, c0, c1))
        rings_b = vector.mask_rings(data.masks['bld'], g, vector.BUILDING_SIMPLIFY_M, (r0, r1, c0, c1))
    members = [parkings_all[i] for i in z.members]
    lay = {k: [] for k in ('Pavement', 'Runways', 'Runway markings', 'Buildings', 'Parking')}
    draw_scene(view, data, rings_p, rings_b, members, lay, sym_r=SYM_INSET_R, mark_w=0.35)
    nums, _ = number_elems(members, view, NUM_SIZE, SYM_INSET_R,
                           clip=(box.x, box.y, box.x + box.w, box.y + box.h))
    cid = f'{clip_prefix}-{z.label}'
    doc.defs.append(f'<clipPath id="{cid}"><rect x="{f(box.x)}" y="{f(box.y)}" width="{f(box.w)}" height="{f(box.h)}"/></clipPath>')
    ident = f'layer-inset-{z.label.lower()}'
    out = [f'<g inkscape:groupmode="layer" id="{ident}" inkscape:label="{z.label}">',
           inset_cover_elem(box),
           f'<g clip-path="url(#{cid})">']
    for k in ('Pavement', 'Runways', 'Runway markings', 'Buildings', 'Parking'):
        out.extend(lay[k])
    out.extend(nums)
    out.append('</g>')
    out.append(rect(box.x, box.y, box.w, box.h, 'none', INK, 0.35))
    out.append(text(box.x, box.y - 0.9, z.title, pt(6.4), 'bold'))
    out.append(text(box.x + box.w, box.y - 0.9, layout.ratio_text(box.s), pt(5.4), 'regular', INK2, 'end'))
    out.append('</g>')
    doc.add('Insets', '\n'.join(out))
    return len(members)


def runway_entries(osm_ways, runways, stats=None):
    """Entrees de piste des taxiways nommes (du jeu). Une entree : un nom dont la ligne touche le rectangle d'une piste (axe, largeur,
    elargi de JONCTION_M de chaque cote et au dela de chaque bout). Jonction : chaque point ou la ligne entre dans ce rectangle ou en
    sort ; les jonctions d'un meme nom sur une meme piste a moins de ENTREE_FUSION_M m l'une de l'autre n'en font qu'une (celle dont la
    ligne dehors est la plus longue, a egalite la premiere dans l'ordre de `osm_ways`). La ligne d'une entree : la partie de la ligne hors du
    rectangle, depuis la jonction, sur ENTREE_LONGUEUR_M m au plus, en s'eloignant de la piste. Retourne ([(cle, nom, points (x, z), longueur m)],
    nombre de noms sans entree) ; la cle est le nom seul si le nom n'a qu'une entree, sinon le nom suivi de `#n` (non affiche).
    Ensuite chaque entree est classee : « bout de piste » (jonction projetee sur l'axe a SEUIL_M m au plus d'un bout, ou au dela),
    « sortie rapide » (direction de la jonction au point a SORTIE_DIR_M m de sa ligne : SORTIE_RAPIDE_DEG degres au plus avec l'axe), « autre »
    (sans etiquette). Un nom n'est pose qu'une fois par piste : un bout de piste d'abord, puis une sortie rapide ; a egalite la ligne dehors
    la plus longue, puis la premiere de `osm_ways`. `stats` (dict, si donne) recoit les nombres bout, sortie, autre, deja_pose."""
    rects = []
    for rw in runways:
        u, n, L = rw_axes(rw)
        P0, P1 = np.array(rw.p0, float) - u * JONCTION_M, np.array(rw.p1, float) + u * JONCTION_M
        h = rw.width / 2 + JONCTION_M
        rects.append(Polygon([tuple(q) for q in (P0 + n * h, P1 + n * h, P1 - n * h, P0 - n * h)]))
    found = {}                                  # (nom, piste) -> [(longueur dehors, rang, points, jonction)]
    names = []
    for rank, w in enumerate(osm_ways):
        nm = w['ref']
        if nm not in names:
            names.append(nm)
        pts = np.asarray(w['pts_xz'], float)
        if len(pts) < 2:
            continue
        line = LineString(pts)
        for ri, rect in enumerate(rects):
            if not line.intersects(rect):
                continue
            outside = line.difference(rect)
            pieces = [] if outside.is_empty else (list(outside.geoms) if hasattr(outside, 'geoms') else [outside])
            for piece in pieces:
                if piece.geom_type != 'LineString' or piece.length <= 0.0:
                    continue
                xy = np.asarray(piece.coords, float)
                for q, oriented in ((xy[0], xy), (xy[-1], xy[::-1])):
                    if rect.distance(Point(q)) > 1e-6:
                        continue                        # un bout libre de la ligne, pas une jonction
                    cut = LineString(oriented)
                    if cut.length > ENTREE_LONGUEUR_M:
                        cut = substring(cut, 0.0, ENTREE_LONGUEUR_M)
                    found.setdefault((nm, ri), []).append((cut.length, rank, np.asarray(cut.coords, float), np.asarray(oriented[0], float)))
    kept = {}                                   # nom -> [points]
    n_bout = n_sortie = n_autre = n_dup = 0
    for (nm, ri), cands in found.items():
        chosen = []
        for length, rank, cut, junction in sorted(cands, key=lambda c: (-c[0], c[1])):
            if all(math.hypot(*(junction - c[1])) >= ENTREE_FUSION_M for c in chosen):
                chosen.append((cut, junction, length, rank))
        u, _, L = rw_axes(runways[ri])
        classed = []
        for cut, junction, length, rank in chosen:
            t = float(np.dot(junction - np.array(runways[ri].p0, float), u))
            bout = t <= SEUIL_M or t >= L - SEUIL_M
            v = np.asarray(substring(LineString(cut), 0.0, min(SORTIE_DIR_M, length)).coords, float)[-1] - junction
            norm = float(np.hypot(*v))
            sortie = norm > 0 and math.degrees(math.acos(min(1.0, abs(float(np.dot(v, u))) / norm))) <= SORTIE_RAPIDE_DEG
            if bout:
                n_bout += 1
            elif sortie:
                n_sortie += 1
            else:
                n_autre += 1
                continue
            classed.append((0 if bout else 1, -length, rank, cut))
        if classed:
            kept.setdefault(nm, []).append(min(classed, key=lambda c: c[:3])[3])
            n_dup += len(classed) - 1
    out = []
    for nm in sorted(kept, key=dcsdata.natural_key):
        for i, cut in enumerate(kept[nm]):
            out.append((nm if len(kept[nm]) == 1 else f'{nm}#{i + 1}', nm, cut, float(LineString(cut).length)))
    found_names = {nm for nm, _ in found}
    if stats is not None:
        stats.update(bout=n_bout, sortie=n_sortie, autre=n_autre, deja_pose=n_dup)
    return out, len([nm for nm in names if nm not in found_names])


ACCES_RAYON_MM = 16.0            # les places d'une etiquette d'acces : les centres a 16 mm au plus de la moyenne des points d'attente (un trait de 9 mm au plus et la demi-etiquette)
ACCES_PAS_MM = 0.4               # le pas de la grille des centres : le double du trait de 0,2 mm
ACCES_PAS_COMPTE_MM = 1.0        # le pas de la grille qui compte les places d'un acces seul (l'ordre de pose)
ACCES_POIDS_VOIE = 0.3           # le cout d'un centre : les traits (mm) + 0,3 par mm de distance a la ligne de l'acces, pour rester pres de la voie sans passer avant les traits courts
ACCES_TRAIT_MAX_MM = 9.0         # un trait de plus de 9 mm par point d'attente ne relie plus l'etiquette a son point : candidat ecarte
ACCES_TRAIT_MIN_MM = 0.5         # un trait de moins de 0,5 mm ne se voit pas a cote de son point de 0,5 mm de diametre
ACCES_ECART_ETIQUETTE_MM = 0.3   # entre deux etiquettes d'acces : le trait de 0,2 mm de leur cadre et un jeu de 0,1 mm
ACCES_ECART_POSTE_MM = 0.6       # d'un poste du plan (`park_xy`) : le rayon de son symbole
ACCES_ECART_REVETEMENT_MM = 0.3  # du revetement : la place est a cote de la voie, pas dessus (9 x 5 points du rectangle agrandi de 0,3 mm)
ACCES_POINT_R_MM = 0.25          # le rayon du point d'attache, comme les traits des etiquettes deportees (passe 4)
ACCES_SECOURS_RAYON_MM = 30.0    # la passe de secours : les centres a 30 mm au plus de la moyenne des points d'attente
ACCES_SECOURS_TRAIT_MAX_MM = 20.0  # la passe de secours : un trait de 20 mm au plus par point d'attente (au lieu de 9)
ACCES_RECOURS_RAYON_MM = 45.0    # le second palier du dernier recours : les centres a 45 mm au plus
ACCES_RECOURS_TRAIT_MAX_MM = 30.0  # le second palier du dernier recours : un trait de 30 mm au plus par point d'attente


def acces_labels(doc, data, view, bounds, forbidden, park_xy, taxi_rects, log, size):
    """Les etiquettes d'acces (R1250) de la 10-9 d'une base sans noms du jeu : une etiquette jaune par acces a une piste (`data.reperes[].acces`),
    hors du revetement, a cote de la voie, reliee par un trait de 0,2 mm a chaque point d'attente (un point de 0,25 mm de rayon) ; aucun trait
    ne croise une zone interdite (les pistes comprises). Le centre est cherche sur une grille de ACCES_PAS_MM autour de la moyenne des points
    d'attente, du cout le plus bas au plus haut (traits + ACCES_POIDS_VOIE x distance a la ligne), 6 pt puis 5 pt ; les acces les plus
    contraints (le moins de places possibles seuls) d'abord. Les acces que cette pose normale laisse sans place passent ensuite par une passe de
    secours (ACCES_SECOURS_RAYON_MM, ACCES_SECOURS_TRAIT_MAX_MM ; les identifiants sans etiquette d'abord ; le trait d'un point d'attente sort
    de la zone interdite qui le contient), puis, pour un identifiant qui n'a toujours aucune etiquette, par un dernier recours qui leve le test du
    revetement (l'etiquette peut se poser sur une voie, jamais sur une piste), puis, s'il en reste un, par un second palier plus large
    (ACCES_RECOURS_RAYON_MM, ACCES_RECOURS_TRAIT_MAX_MM). Un acces sans place : ligne `LOG_ERROR_LABEL`, ecrite a la fin.
    Ecrit le calque `Taxiway labels` et ajoute les traits, points et cadres a `taxi_rects` (obstacles de la graduation). Journalise une ligne par
    acces pose (finie par `, secours`, `, sur la voie` ou `, sur la voie, loin` hors pose normale), puis `acces places : n/m`."""
    acces = [a for m in data.reperes for a in m.acces]
    acces.sort(key=lambda a: (dcsdata.natural_key(a.nom), not a.bretelle))          # a egalite : l'ordre des jonctions (tri stable)
    g, pav = data.georef, data.masks['pav']
    obst = np.asarray(park_xy, float).reshape(-1, 2)
    interdit = [sbox(*z) if isinstance(z, tuple) else z for z in forbidden]
    arbre = STRtree(interdit)
    rects, traces = [], []                     # les cadres poses ; les traits (epaissis) et points d'attache poses

    def touche_interdit(geom):
        return len(arbre.query(geom, predicate='intersects')) > 0

    def sur_revetement(r):
        X, Y = np.meshgrid(np.linspace(r[0] - ACCES_ECART_REVETEMENT_MM, r[2] + ACCES_ECART_REVETEMENT_MM, 9),
                           np.linspace(r[1] - ACCES_ECART_REVETEMENT_MM, r[3] + ACCES_ECART_REVETEMENT_MM, 5))
        x, z = view.ground(X.ravel(), Y.ravel())
        row, col = np.floor((g.x_top - x) / g.mpp).astype(int), np.floor((z - g.z_left) / g.mpp).astype(int)
        ok = (row >= 0) & (row < pav.shape[0]) & (col >= 0) & (col < pav.shape[1])
        return bool(pav[row[ok], col[ok]].any())

    def libre(r, sur_voie=False):
        if not (r[0] >= bounds[0] and r[1] >= bounds[1] and r[2] <= bounds[2] and r[3] <= bounds[3]):
            return False
        if len(obst) and np.any((obst[:, 0] >= r[0] - ACCES_ECART_POSTE_MM) & (obst[:, 0] <= r[2] + ACCES_ECART_POSTE_MM)
                                & (obst[:, 1] >= r[1] - ACCES_ECART_POSTE_MM) & (obst[:, 1] <= r[3] + ACCES_ECART_POSTE_MM)):
            return False
        e = ACCES_ECART_ETIQUETTE_MM
        if any(r[0] <= q[2] + e and r[2] >= q[0] - e and r[1] <= q[3] + e and r[3] >= q[1] - e for q in rects):
            return False
        bx = sbox(*r)
        return not touche_interdit(bx) and not any(bx.intersects(t) for t in traces) and (sur_voie or not sur_revetement(r))

    def traits(r, ancres, secours=False):
        """Les traits des points d'attente au point le plus proche du cadre `r`, ou None si l'un est trop court ou en croise un obstacle. En
        secours, une zone interdite qui contient le point d'attache ne l'arrete pas (le trait en sort) ; toute autre l'arrete."""
        segs = []
        for ax, ay in ancres:
            ex, ey = min(max(ax, r[0]), r[2]), min(max(ay, r[1]), r[3])
            if math.hypot(ex - ax, ey - ay) < ACCES_TRAIT_MIN_MM:
                return None
            sg = LineString([(ax, ay), (ex, ey)])
            if (any(not interdit[q].contains(Point(ax, ay)) for q in arbre.query(sg, predicate='intersects')) if secours else touche_interdit(sg)) \
                    or any(sg.intersects(sbox(*q)) for q in rects) or any(sg.intersects(t) for t in traces) or any(sg.intersects(o) for o in segs):
                return None
            segs.append(sg)
        return segs

    def centres(ancres, pas, rayon=ACCES_RAYON_MM):
        """Les centres de la grille (le long de x d'abord) autour de la moyenne des points d'attente : tableau (n, 2)."""
        ref = np.mean(ancres, axis=0)
        gx = np.arange(-rayon, rayon + 1e-9, pas)
        return ref + np.stack(np.meshgrid(gx, gx, indexing='ij'), -1).reshape(-1, 2)

    def cadres(c, nm, k):
        w, h = text_width(nm, 'bold', size * k) + LABEL_PAD * k, LABEL_H * k
        return np.stack([c[:, 0] - w / 2, c[:, 1] - h / 2, c[:, 0] + w / 2, c[:, 1] + h / 2], 1)

    def somme_traits(R, ancres):
        return sum(np.hypot(np.clip(ax, R[:, 0], R[:, 2]) - ax, np.clip(ay, R[:, 1], R[:, 3]) - ay) for ax, ay in ancres)

    def places(a, ancres):                     # les places possibles de l'acces seul (aucune pose), a 6 pt, sur la grille de ACCES_PAS_COMPTE_MM
        R = cadres(centres(ancres, ACCES_PAS_COMPTE_MM), a.nom, 1.0)
        R = R[somme_traits(R, ancres) <= ACCES_TRAIT_MAX_MM * len(ancres)]
        return sum(1 for r in R if libre(r) and traits(r, ancres) is not None)

    ancres = [[view.pt(*q) for q in a.ancres] for a in acces]
    compte = [places(a, anc) for a, anc in zip(acces, ancres)]
    ordre = sorted(range(len(acces)), key=lambda i: compte[i])                # les plus contraints d'abord ; a egalite l'ordre ci-dessus
    nommes = set()                             # les identifiants qui ont une etiquette

    def poser(i, rayon=ACCES_RAYON_MM, trait_max=ACCES_TRAIT_MAX_MM, secours=False, sur_voie=False, suite=''):
        """Pose l'acces `i` (premier candidat libre, 6 pt puis 5 pt) : vrai s'il est pose."""
        a, anc = acces[i], ancres[i]
        voie = LineString(view.pts(a.ligne))
        pose = None
        for k in (1.0, layout.LABEL_SMALL):
            C = centres(anc, ACCES_PAS_MM, rayon)
            R = cadres(C, a.nom, k)
            lt = somme_traits(R, anc)
            cout = lt + ACCES_POIDS_VOIE * shapely.distance(shapely.points(C), voie)
            for j in np.argsort(np.where(lt <= trait_max * len(anc), cout, np.inf), kind='stable'):
                if lt[j] > trait_max * len(anc):
                    break
                r = tuple(float(v) for v in R[j])
                if libre(r, sur_voie):
                    segs = traits(r, anc, secours)
                    if segs is not None:
                        pose = (r, segs, k, float(cout[j]))
                        break
            if pose:
                break
        if pose is None:
            return False
        r, segs, k, cout = pose
        nommes.add(a.nom)
        rects.append(r)
        for sg, (ax, ay) in zip(segs, anc):
            (x0, y0), (x1, y1) = sg.coords
            for el in (line(x0, y0, x1, y1, INK, 0.2), circle(ax, ay, ACCES_POINT_R_MM, INK)):       # le trait et le point, avant l'etiquette
                doc.add('Taxiway labels', el)
                taxi_rects.append(el)
            traces.extend([sg.buffer(LABEL_STROKE_HALF_MM), Point(ax, ay).buffer(ACCES_POINT_R_MM)])
        taxi_rects.append(rect(r[0], r[1], r[2] - r[0], r[3] - r[1], TAXI, INK, 0.2))
        doc.add('Taxiway labels', taxi_rects[-1])
        doc.add('Taxiway labels', text((r[0] + r[2]) / 2, (r[1] + r[3]) / 2 + size * k * CAP_HEIGHT / 2, a.nom, size * k, 'bold', INK, 'middle'))
        log(f'acces {a.nom} ({"+".join(a.sorties)}) : cout {cout:.1f}, {5 if k < 1 else 6} pt{suite}')
        return True

    sans = [i for i in ordre if not poser(i)]                                  # la pose normale ; ses acces sans place, dans son ordre
    n_ok = len(acces) - len(sans)
    if sans:
        sans_nom = {acces[i].nom for i in sans} - nommes                         # la passe de secours : les identifiants sans etiquette d'abord
        reste = []
        for i in sorted(sans, key=lambda i: acces[i].nom not in sans_nom):
            if poser(i, ACCES_SECOURS_RAYON_MM, ACCES_SECOURS_TRAIT_MAX_MM, secours=True, suite=', secours'):
                n_ok += 1
            else:
                reste.append(i)
        reste = [i for i in sans if i in reste]
        # le dernier recours, un palier puis un second, pour les identifiants sans etiquette : le revetement n'arrete plus l'etiquette
        for rayon, trait_max, suite in ((ACCES_SECOURS_RAYON_MM, ACCES_SECOURS_TRAIT_MAX_MM, ', sur la voie'),
                                        (ACCES_RECOURS_RAYON_MM, ACCES_RECOURS_TRAIT_MAX_MM, ', sur la voie, loin')):
            sans, reste = reste, []
            for i in sans:
                if acces[i].nom not in nommes and poser(i, rayon, trait_max, secours=True, sur_voie=True, suite=suite):
                    n_ok += 1
                else:
                    reste.append(i)
        for i in reste:
            a = acces[i]
            log(f'{LOG_ERROR_LABEL} : {a.nom} (acces {"+".join(a.sorties)})')
    log(f'acces places : {n_ok}/{len(acces)}')


def taxiway_labels(doc, data, view, frame, corners, extra_forbidden, park_xy, log, avec_reperes=False):
    """Etiquettes de taxiways (du jeu) du plan : une etiquette jaune par entree de piste (`runway_entries` : les taxiways nommes qui
    touchent une piste, une etiquette a la jonction ; aucune autre), hors des coins (`corners` : les rectangles du nord
    et de l'echelle, agrandis de 1,5 mm), des geometries `extra_forbidden` (encarts, caps) et des pistes prolongees. Quatre passes
    (`layout.place_labels_passes`) : la plus longue ligne ; toutes les lignes, positions plus fines ; 5 pt ; etiquette deportee
    avec un trait. Toutes les entrees passent par la passe 1 ; les passes 2 a 4 ne traitent que les entrees dont la ligne coupe le cadre.
    Avec `avec_reperes` (la 10-9 seulement), les acces des reperes de `data.reperes` (H1, H2... : une base sans releve du jeu) sont poses apres les
    noms, une etiquette par acces a une piste (`acces_labels`) ; la 10-8 ne les recoit pas.
    Un nom sans entree de piste n'a pas d'etiquette (journal `etiquettes sans entree de piste`). Une entree a poser sans place : ligne
    `ERREUR etiquette de taxiway sans place`. Ecrit le calque `Taxiway labels`, journalise comme le moteur. Partagee par la 10-9 et la 10-8. Retourne ({nom: (cx, cy)}, elements SVG des etiquettes, traits et points d'attache
    (obstacles de la graduation))."""
    fx, fy, fw, fh = frame
    placed = {}
    taxi_rects = []
    marks = [m for m in (getattr(data, 'reperes', None) or []) if m.acces] if avec_reperes else []
    if data.osm_ways or marks:
        size = pt(6.0)
        stats = {}
        entries, n_no_entry = runway_entries(data.osm_ways, data.runways, stats)
        shown = {key: nm for key, nm, _, _ in entries}            # cle interne -> texte affiche
        ways = [(key, view.pts(pts), length) for key, _, pts, length in entries]
        forbidden = [(r[0] - 1.5, r[1] - 1.5, r[2] + 1.5, r[3] + 1.5) for r in corners] \
            + [e if isinstance(e, tuple) else e.buffer(LABEL_STROKE_HALF_MM) for e in extra_forbidden]
        for rw in data.runways:
            u, n, L = rw_axes(rw)
            P0, P1 = np.array(rw.p0) - u * RW_EXT_M, np.array(rw.p1) + u * RW_EXT_M
            h = rw.width / 2 + RW_EXT_W / 2
            forbidden.append(Polygon([view.pt(*q) for q in (P0 + n * h, P1 + n * h, P1 - n * h, P0 - n * h)]))
        bounds = (fx + 0.5, fy + 0.5, fx + fw - 0.5, fy + fh - 0.5)

        frame_box = sbox(*bounds)

        def in_frame(pts):                       # un troncon coupe le cadre (un seul point : il y est)
            pts = np.asarray(pts, float)
            return (frame_box.intersects(Point(pts[0])) if len(pts) == 1 else frame_box.intersects(LineString(pts)))
        names_ok = {nm for nm, pts, _ in ways if in_frame(pts)}
        placed, info = layout.place_labels_passes(
            ways, lambda key, k: (text_width(shown[key], 'bold', size * k) + LABEL_PAD * k, LABEL_H * k), forbidden, park_xy, 0.6, bounds,
            to_place=names_ok)
        for key in sorted({key for key, _, _ in ways} - names_ok - set(placed), key=dcsdata.natural_key):
            log(f'etiquette hors du cadre : {shown[key]}')
        names_ok |= set(placed)
        for key, (cx, cy) in placed.items():
            nm, k = shown[key], info[key][1]
            w, h = text_width(nm, 'bold', size * k) + LABEL_PAD * k, LABEL_H * k
            if info[key][0] == 4:                      # etiquette deportee : le trait et le point d'attache, avant l'etiquette
                (ax, ay), (ex, ey) = info[key][2], info[key][3]
                for el in (line(ax, ay, ex, ey, INK, 0.2), circle(ax, ay, 0.25, INK)):
                    doc.add('Taxiway labels', el)
                    taxi_rects.append(el)           # la graduation evite aussi le trait et le point
            taxi_rects.append(rect(cx - w / 2, cy - h / 2, w, h, TAXI, INK, 0.2))
            doc.add('Taxiway labels', taxi_rects[-1])
            doc.add('Taxiway labels', text(cx, cy + size * k * CAP_HEIGHT / 2, nm, size * k, 'bold', INK, 'middle'))
        if marks:
            acces_labels(doc, data, view, bounds, forbidden, park_xy, taxi_rects, log, size)
        log(f'noms de taxiways gardes : {data.osm_kept}')
        log(f'etiquettes sans entree de piste : {n_no_entry}')
        log(f"entrees ecartees (ni bout de piste ni sortie rapide) : {stats['autre']}")
        log(f"entrees ecartees (nom deja pose sur la piste) : {stats['deja_pose']}")
        log(f'etiquettes placees : {len(placed)}/{len(names_ok)}')
        log('etiquettes : ' + ', '.join(f'passe {n} {sum(1 for v in info.values() if v[0] == n)}' for n in (1, 2, 3))
            + f', deportees {sum(1 for v in info.values() if v[0] == 4)}')
        for key in sorted((n for n in info if info[n][0] == 4), key=dcsdata.natural_key):
            log(f'etiquette deportee : {shown[key]} a {info[key][4]:g} mm, {5 if info[key][1] < 1 else 6} pt'
                + (" (point d'attache deplace)" if info[key][6] else ''))
        for key in sorted(names_ok - set(placed), key=dcsdata.natural_key):
            log(f'{LOG_ERROR_LABEL} : {shown[key]}')
    else:
        log('noms de taxiways gardes : []')
    return placed, taxi_rects


def build_pages(data, log=print):
    g = data.georef
    parkings = data.parkings
    zones = layout.make_zones(parkings)

    # ---- page 10-9 : cadre
    doc = Doc()
    doc.add('Background', rect(0, 0, PAGE_W, PAGE_H, '#FFFFFF'))
    bottom = header(doc, data, '10-9', 'HELICOPTER BASE' if data.heli_mode else 'AIRFIELD', bands=True)
    n_rows = len(data.ends)
    first_row = LAST_ROW_Y - (n_rows - 1) * ROW_PITCH
    head_y = first_row - 3.8
    frame_bottom = head_y - 3.7
    frame_top = bottom + 2.9
    nx = int(FRAME_W / FRAME_CELL)
    ny = int((frame_bottom - frame_top) / FRAME_CELL)
    frame = (FRAME_X, frame_top, FRAME_W, ny * FRAME_CELL)
    fx, fy, fw, fh = frame
    doc.add_clip('clip-plan', fx, fy, fw, fh)
    view = plan_view_f10(data, frame) if data.on_f10 else plan_view(data, frame)
    s = view.s
    log(f'plan : echelle {s:.5f} mm/m (1:{1000 / s:,.0f}), cadre {fw:.1f} x {fh:.1f} mm')

    # ---- occupation
    shown, ngroups = navaid_plan(view, frame, data)
    x_hi, z_lo = view.ground(fx, fy)
    x_lo, z_hi = view.ground(fx + fw, fy + fh)
    fg = (x_hi, x_lo, z_lo, z_hi)
    pav_c = cells_from_mask(data.masks['pav'], g, fg, nx, ny)
    bld_c = cells_from_mask(data.masks['bld'], g, fg, nx, ny)
    origin = (fx, fy)
    occ = pav_c | bld_c
    park_xy = [view.pt(p.x, p.z) for p in parkings]
    for rw in data.runways:
        poly = [view.pt(*q) for q in runway_polygon(rw, RUNWAY_FREE_M)]
        occ |= poly_cells(poly, origin, occ.shape)
    pk = np.zeros(occ.shape, np.uint8)
    for X, Y in park_xy:
        cx, cy = int((X - fx) / FRAME_CELL), int((Y - fy) / FRAME_CELL)
        if 0 <= cx < nx and 0 <= cy < ny:
            cv2.circle(pk, (cx, cy), int(round(PARKING_FREE_MM / FRAME_CELL)), 1, -1)
    occ |= pk > 0

    # ---- coins : nord et echelle
    scale_len = scale_plan(s)[0] * s                # lot heliports (4.3) : la barre de moins de 500 m a son propre pas
    scale_wh = (scale_len + 9.0, SCALE_H)

    def cover(rc):
        a, b = int((rc[0] - fx) / FRAME_CELL), int((rc[2] - fx) / FRAME_CELL)
        c, d = int((rc[1] - fy) / FRAME_CELL), int((rc[3] - fy) / FRAME_CELL)
        return int((pav_c | bld_c)[max(c, 0):d, max(a, 0):b].sum())
    cn, rn, cs, rs = choose_corners(frame, NORTH_WH, scale_wh, cover, park_xy)
    for rc in (rn, rs):
        a, b = int((rc[0] - fx) / FRAME_CELL), int(math.ceil((rc[2] - fx) / FRAME_CELL))
        c, d = int((rc[1] - fy) / FRAME_CELL), int(math.ceil((rc[3] - fy) / FRAME_CELL))
        occ[max(c, 0):d, max(a, 0):b] = True
    log(f'coins : nord {cn}, echelle {cs}')

    # ---- regle des pages
    def zone_center_mm(z):
        return view.pt(*z.center)
    if data.on_f10:                                  # lot heliports-fond (4.1) : une seule page, ni encarts ni pages de parkings
        decision = {'mode': 1}
        mode = 1
        log(f'{len(zones)} zones ' + ', '.join(f'{z.label}:{z.count}' for z in zones) + ' -> regle 1 (fond F10, forcee)')
    else:
        occ |= navaid_cells([elems_geom(navaid_symbol_elems(b.kind, X, Y)).bounds for b, X, Y in shown], origin, occ.shape)
        decision = layout.decide_mode(zones, s, occ, origin, frame, zone_center_mm)
        mode = decision['mode']
        log(f'{len(zones)} zones ' + ', '.join(f'{z.label}:{z.count}' for z in zones) + f' -> regle {mode}'
            + (f' (f={decision["f"]})' if 'f' in decision else '')
            + (' encarts reduits : ' + ', '.join(f'{lab} k={k:.2f}' for lab, k in decision['reduced'].items())
               if decision.get('reduced') else ''))

    # ---- plan
    lay = {k: [] for k in ('Pavement', 'Runways', 'Runway markings', 'Buildings', 'Parking')}
    scene_boxes = []
    if data.on_f10:                                  # lot heliports-fond (4.3, 4.4) : le fond remplace revetement et batiments
        doc.add('F10 map', fond_image_elem(view, frame, data))
        fond_circles(view, parkings, lay)
    else:
        draw_scene(view, data, data.pav_rings, data.bld_rings, parkings, lay, boxes=scene_boxes)
    for k, v in lay.items():
        for e in v:
            doc.add(k, e)
    n_numbers = 0
    if mode == 1:
        if data.on_f10:
            nums, n_numbers = fond_number_elems(parkings, view, NUM_SIZE)
        else:
            nums, n_numbers = number_elems(parkings, view, NUM_SIZE, SYM_PLAN_R, clip=None)
        for e in nums:
            doc.add('Parking numbers', e)
    # ---- caps de piste (cadrage 2.1), puis libelles de balises (2.2) : les deux voient les pistes, les encarts et les balises
    runway_geoms = [elem_geom(e) for e in lay['Runways']]
    inset_covers = [elem_geom(inset_cover_elem(b)) for b in decision['boxes']] if mode == 2 else []
    nav_right = [navaid_label_elems(g['lines'], 'right', g['xs'], g['ys']) for g in ngroups]
    cap_ends = []
    for e in data.ends:
        rw = data.runways[e.rw]
        az = math.radians(e.az_grid)
        cap_ends.append(CapEnd(f'{e.mag:05.1f}°', view.pt(*e.pos), (math.sin(az), -math.cos(az)), rw.width / 2 * s, e.az_grid))
    grad_specs = graticule_specs(view, frame, data.projection)
    caps = place_caps(cap_ends, s, frame, runway_geoms, navaid_geoms(shown, ngroups, nav_right), inset_covers,
                      grad_blockers([lab for _, lab in grad_specs if lab]))      # les taxiways, posees apres, evitent les caps
    bear_boxes = []
    for e, ce, (cx, cy, rot, poly, moved) in zip(data.ends, cap_ends, caps):
        cap_svg = cap_element(ce.label, cx, cy, rot, BEARING_SIZE)
        doc.add('Runway bearings', with_halo(cap_svg) if data.on_f10 else cap_svg)
        bear_boxes.append((e.name, rot_box(cx, cy, text_width(ce.label, 'bold', BEARING_SIZE), BEARING_SIZE * CAP_HEIGHT, rot)))
    cap_polys = [c[3] for c in caps]
    tick_geoms = [elem_geom(ln) for ln, _ in grad_specs]                   # les traits de graduation : les libelles de balises les evitent
    nav_geoms, nav_info = navaids(doc, view, frame, data, runway_geoms, cap_polys, halo=data.on_f10, ticks=tick_geoms, covers=inset_covers)

    # ---- encarts sur le plan
    inset_rects = []
    if mode == 2:
        for b in decision['boxes']:
            n_numbers += draw_inset(doc, b, data, parkings)
            inset_rects.append((b.x - 0.3, b.y - layout.TITLE_MM - 0.3, b.x + b.w + 0.3, b.y + b.h + 0.3))
        for z in zones:
            X, Y = view.pt(*z.center)
            doc.add('Insets', circle(X, Y, 2.5, '#FFFFFF', INK, 0.3))
            doc.add('Insets', text(X, Y + pt(6.5) * CAP_HEIGHT / 2, z.label, pt(6.5), 'bold', INK, 'middle'))

    # ---- etiquettes de taxiways
    placed, taxi_rects = taxiway_labels(doc, data, view, frame, (rn, rs), inset_rects + cap_polys + list(nav_geoms), park_xy, log, avec_reperes=True)

    # ---- cadre, grille, nord, echelle
    nx0 = (rn[0] + rn[2]) / 2
    north_elems = north_block(nx0, rn[1] + 13.0 if cn[0] == 'B' else rn[1] + 13.0, data.decl, data.year)
    sb, Lmm = scale_block(rs[0] + 1.0, rs[1] + 5.0, s)
    doc.add('Frame & grid', rect(fx, fy, fw, fh, 'none', INK, 0.35))
    grad_res = graticule(doc, view, frame, data.projection,
                         {'encart': inset_covers, 'nord': [elems_geom(north_elems)], 'echelle': [elems_geom(sb)], 'cap': cap_polys,
                          'balise': nav_geoms, 'taxi': [elem_geom(r) for r in taxi_rects]}, grad_specs, halo=data.on_f10)
    if data.on_f10:                                  # lot heliports-fond (4.5) : un rectangle blanc sous chacun des deux blocs
        doc.add('Frame & grid', rect(rn[0] - 1, rn[1] - 1, rn[2] - rn[0] + 2, rn[3] - rn[1] + 2, '#FFFFFF',
                                     extra='rx="1" fill-opacity="0.85"'))
    for e in north_elems:
        doc.add('Frame & grid', e)
    if data.on_f10:
        doc.add('Frame & grid', rect(rs[0] - 1, rs[1] - 1, rs[2] - rs[0] + 2, rs[3] - rs[1] + 2, '#FFFFFF',
                                     extra='rx="1" fill-opacity="0.85"'))
    for e in sb:
        doc.add('Frame & grid', e)

    # ---- tableau, legende, pied
    rows_y = [first_row + i * ROW_PITCH for i in range(n_rows)]
    runway_table(doc, data, frame_bottom, head_y, rows_y)
    legend(doc, LEGEND_Y, x_right=X1, heli=data.heli_mode, fond=data.on_f10)
    footer(doc, data, True)

    pages = [PageOut('10-9', doc.render(), {'mode': mode, 'zones': len(zones), 'labels': placed, 'n_numbers': n_numbers,
                                          'scale': s, 'frame': frame, 'f': decision.get('f'),
                                          'reduced': decision.get('reduced', {}), 'inset_rects': inset_rects,
                                          'bearing_boxes': bear_boxes, 'bearings_moved': [e.name for e, c in zip(data.ends, caps) if c[4]],
                                          'navaid_positions': [(g['lines'][0], p, free) for g, p, free in nav_info],
                                          'graduations': [(r[0] is None, r[2]) for r in grad_res], 'runway_polys': [b for k, b in scene_boxes if k == 'runway'],
                                          'designator_polys': [b for k, b in scene_boxes if k == 'designator']})]

    # ---- pages de parkings
    if mode == 3:
        for k, pg in enumerate(decision['pages']):
            letter = chr(ord('A') + k)
            d2 = Doc()
            d2.add('Background', rect(0, 0, PAGE_W, PAGE_H, '#FFFFFF'))
            header(d2, data, f'10-9{letter}', 'PARKING', bands=False)
            n = 0
            for b in pg:
                n += draw_inset(d2, b, data, parkings)
            legend(d2, 199.3, x_left=X0, note='PARKING NUMBERS AS IN DCS', sym_r=SYM_INSET_R, heli=data.heli_mode)
            footer(d2, data, False)
            pages.append(PageOut(f'10-9{letter}', d2.render(), {'insets': [b.zone.label for b in pg], 'n_numbers': n,
                                                              'k': {b.zone.label: b.k for b in pg}}))
    # ---- pages d'approche 11-x (lot ac-approche-ils) : une par extremite ILS avec glide
    from . import approach
    pages.extend(approach.build_approach_pages(data, log))
    return pages
