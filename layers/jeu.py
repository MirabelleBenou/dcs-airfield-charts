"""Pistes et aerodromes depuis le releve du jeu (render/data/game/Syria.json de dcs-airfield-charts) : rectangles de pistes,
aerodromes.csv, code OACI. Ni image ni reseau. La projection est celle du decodeur (render/geo.py, parametres de pydcs)."""
import csv
import json
import math
import re
import sys
from pathlib import Path

DECIMALES = 7


def importer_geo(racine_depot):
    sys.path.insert(0, str(Path(racine_depot).resolve()))
    from render import geo
    return geo


def rectangle_xz(x, z, course, longueur, largeur):
    """Rectangle d'une piste dans le repere du jeu (x nord, z est), construit comme `runways_from_declared` de
    render/runways.py : axe d = (cos course, -sin course), extremites = centre -/+ d * longueur / 2, largeur declaree.
    Renvoie (p0, p1, [quatre coins]) ; p0 et p1 sont les milieux des petits cotes."""
    d = (math.cos(course), -math.sin(course))
    h = longueur / 2.0
    p0 = (x - d[0] * h, z - d[1] * h)
    p1 = (x + d[0] * h, z + d[1] * h)
    n = (-d[1], d[0])                      # perpendiculaire a l'axe
    w = largeur / 2.0
    coins = [(p0[0] + n[0] * w, p0[1] + n[1] * w), (p1[0] + n[0] * w, p1[1] + n[1] * w),
             (p1[0] - n[0] * w, p1[1] - n[1] * w), (p0[0] - n[0] * w, p0[1] - n[1] * w)]
    return p0, p1, coins


def _numero(nom):
    """'05L' -> 5, '23' -> 23 ; None sans chiffre."""
    ch = ''.join(c for c in str(nom) if c.isdigit())
    return int(ch) if ch else None


def nom_de_paire(runways, nom_geometrie, utilises):
    """Nom de la paire de `runways` (par ex. '27-09') dont une extremite porte le numero de la geometrie ; une paire pas encore
    prise est preferee ; sinon le `name` de la geometrie. Renvoie (nom, paire_trouvee)."""
    n = _numero(nom_geometrie)
    cand = [r for r in runways if n is not None and n in (_numero(r.get('start')), _numero(r.get('end')))]
    if not cand:
        return str(nom_geometrie), False
    libres = [r for r in cand if r['name'] not in utilises]
    r = (libres or cand)[0]
    return r['name'], True


def charger(chemin):
    d = json.loads(Path(chemin).read_text(encoding='utf-8'))
    if d.get('format') != 'dcs-airfields-v1' or d.get('theatre') != 'Syria':
        raise ValueError(f'releve du jeu inattendu : {d.get("format")} / {d.get("theatre")}')
    return d


def pistes(jeu, proj):
    """-> liste de dicts {aerodrome, piste, longueur_m, largeur_m, anneau: [(lon, lat) x 5], centre_xz}. Une par entree de
    `runway_geometry`, sans filtre."""
    out = []
    for a in jeu['airdromes']:
        utilises = set()
        for g in a.get('runway_geometry', []):
            nom, ok = nom_de_paire(a.get('runways', []), g['name'], utilises)
            if ok:
                utilises.add(nom)
            _, _, coins = rectangle_xz(g['x'], g['z'], g['course'], g['length'], g['width'])
            ll = [proj.to_latlon(c[0], c[1]) for c in coins]
            anneau = [(lon, lat) for lat, lon in ll]
            anneau.append(anneau[0])
            out.append({'aerodrome': a['name'], 'piste': nom, 'longueur_m': round(float(g['length']), 2),
                        'largeur_m': round(float(g['width']), 2), 'anneau': anneau, 'centre_xz': (g['x'], g['z']),
                        'paire_trouvee': ok})
    return out


def oaci_navaids(navaids_json, jeu):
    """Code OACI de chaque aerodrome a piste : navaids/Syria.json (OurAirports, apparie par position a 3 km par
    export_navaids.py) lu par `airdromeId`, le meme `id` et le meme nom que le releve du jeu. Au plus un code par aerodrome,
    un aerodrome par code. Renvoie ({id: code}, {'poses', 'ambigus': [(code, [noms])], 'sans_piste_ecartes'})."""
    nav = {a['airdromeId']: a for a in json.loads(Path(navaids_json).read_text(encoding='utf-8'))['airdromes']}
    par_code = {}
    sans_piste = 0
    for a in jeu['airdromes']:
        n = nav.get(a['id'])
        if n is None or n['name'] != a['name']:
            raise ValueError(f'navaids : {a["id"]} {a["name"]} introuvable ou renomme')
        code = n.get('icao')
        if not code or not re.fullmatch(r'[A-Z0-9]{3,4}', code):
            continue
        if not a.get('runway_geometry'):
            sans_piste += 1
            continue
        par_code.setdefault(code, []).append(a)
    res, ambigus = {}, []
    for code, lst in par_code.items():
        if len(lst) > 1:
            ambigus.append((code, [x['name'] for x in lst]))
            continue
        res[lst[0]['id']] = code
    return res, {'poses': len(res), 'ambigus': ambigus, 'sans_piste_ecartes': sans_piste}


def lignes_aerodromes(jeu, proj, codes):
    rows = []
    for a in jeu['airdromes']:
        lat, lon = proj.to_latlon(a['x'], a['z'])
        typ = 'aerodrome' if a.get('runway_geometry') else 'heliport'
        rows.append([a['name'], codes.get(a['id'], ''), f'{lat:.{DECIMALES}f}', f'{lon:.{DECIMALES}f}', typ])
    return rows


def ecrire_aerodromes(chemin, rows):
    with open(chemin, 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        w.writerow(['nom', 'oaci', 'lat', 'lon', 'type'])
        w.writerows(rows)
