"""Importe les faits du jeu releves dans l'editeur de mission de DCS par une sonde (bibliotheque standard seulement).

    python -I tools/import_gamedata.py airfields --theatre <Theatre> --out <fichier> [--taxiways <dossier>] <reponses...>
    python -I tools/import_gamedata.py aircraft --out <fichier> <reponse>

Une reponse de l'editeur : une ligne d'en-tete `-- env gui, <date>`, puis la valeur rendue par la sonde, une chaine Lua au format `%q`
(entre guillemets), puis au plus la ligne `-- second retour : true` du crochet ; tout autre texte apres la chaine est
refuse. Ses lignes, une par fait, champs separes par `;`, tables aplaties en `cle.sous-cle=valeur` :
`V;<version de DCS>;<sources...>`, `N;<nombre>`, `A;<id>;<aerodrome>`, `S;<id>;<cle>;<parking>`, `F;<id>;<frequences>`,
`U;<type>;heli=<true|false>;<champs>` (appareils), `E;<quoi>;...` (une erreur de la sonde).

Une reponse de mission (`airfields` seulement, donnee apres celles de l'editeur, qui sont exigees) : en-tete
`-- env mission, <date>`, meme chaine `%q` ; lignes `N;<n>;theatre=<nom>`, `B;<rang>;<nom>;<champs>` (dont `id=<entier>`),
`R;<rang>;<champs>` (`Name`, `course`, `length`, `position.x`, `position.y`, `position.z`, `width`), `P;...` (ignoree).
Chaque aerodrome recoit alors `runway_geometry`, juste apres `runways`.

A un aerodrome de plusieurs pistes, le jeu donne a la geometrie k la position et le cap de `runways[k]` mais le nom d'un autre
bout et la longueur de `runways[k // 2]` : `--taxiways <dossier des .rn5>` (exige des qu'un aerodrome a plusieurs geometries)
rend a chacune le numero du `start` de sa piste et sa longueur, controlee ou mesuree entre les noeuds de seuil : `rwy_point_*`,
ou `stand_vpp_*` sur les cartes plus anciennes. Les noeuds portent le nom des bouts de la piste ; a defaut d'une telle paire,
deux noeuds sans nom. Une piste dont un seul bout est un noeud, et dont l'autre touche le bout d'une autre piste du meme axe
(piste que le jeu coupe en deux), mesure deux fois la distance du noeud a son centre.

Sorties : `dcs-airfields-v1` (aerodromes, pistes, radios de tour, balises, parkings d'un theatre) et
`dcs-aircraft-game-v1` (gabarits des appareils). Sortie deterministe ; rien n'est ecrit si une reponse est refusee
(`ARRET : <raison>` sur la sortie d'erreur, code 1).
"""
import argparse
import importlib.util
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path

# les theatres de render/gamedata.py (GAME_THEATRES, puis PYDCS_THEATRES) : l'outil n'importe rien de render/
THEATRES = ('GermanyColdWar', 'Syria', 'Caucasus', 'Afghanistan', 'Falklands', 'Kola', 'MarianaIslands', 'Nevada',
            'Normandy', 'PersianGulf', 'SinaiMap', 'TheChannel')
FORMAT_AIRFIELDS = 'dcs-airfields-v1'
FORMAT_AIRCRAFT = 'dcs-aircraft-game-v1'
HEADER = '-- env gui, '
HEADER_MISSION = '-- env mission, '
HEADERS = {'gui': HEADER, 'mission': HEADER_MISSION}
# theatre de la ligne N d'une reponse de mission -> theatre de --theatre
MISSION_THEATRES = {('GermanyCW' if t == 'GermanyColdWar' else t): t for t in THEATRES}
TRAILER = b'-- second retour : true'     # ligne du crochet de la sonde apres la chaine : au plus une fois, ou absente

# bandes des radios de tour (Hz) : HF sous 30 MHz, VHF basse sous 88 MHz, VHF haute sous 200 MHz, UHF au-dela
BANDS = ((30_000_000, 'hf_hz'), (88_000_000, 'vhf_low_hz'), (200_000_000, 'vhf_high_hz'), (None, 'uhf_hz'))
ATC_KEYS = ('vhf_low_hz', 'vhf_high_hz', 'uhf_hz', 'hf_hz')
STAND_FIELDS = ('name', 'crossroad_index', 'x', 'y', 'params.FOR_HELICOPTERS', 'params.FOR_AIRPLANES', 'params.LENGTH',
                'params.WIDTH')

# correction des pistes d'un aerodrome de plusieurs pistes (les .rn5 du jeu), en metres
THRESHOLD_AXIS_M = 2.0       # ecart maximal d'un seuil a l'axe de la geometrie
THRESHOLD_CENTRE_M = 0.5     # ecart maximal, le long de l'axe, du milieu des seuils au centre de la geometrie
KNOWN_LENGTH_M = 0.5         # ecart maximal entre une longueur connue du jeu et la distance des seuils
SAME_PAIR_M = 0.01           # deux paires de longueurs egales a cette tolerance pres n'en font qu'une
JOINED_END_M = 1.0           # ecart maximal entre les bouts de deux pistes d'un meme axe qui se touchent
THRESHOLD_TYPES = ('rwy_point_', 'stand_vpp_')      # types des noeuds de seuil (stand_vpp_ : cartes plus anciennes)

_INT = re.compile(r'^-?\d+$')
_FLOAT = re.compile(r'^-?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$')
_RUNWAY = re.compile(r'^runways\.(\d+)\.(id|name|start|end)$')
_BEACON = re.compile(r'^beacons\.(\d+)\.(beaconId|runwayId|runwayName|runwaySide)$')
_FREQ = re.compile(r'^frequencyList\.(\d+)\.1$')


class GameDataError(Exception):
    """Reponse refusee (arret : rien n'est ecrit)."""


# ------------------------------------------------------------------ la chaine %q

def header_of(raw):
    """'gui' ou 'mission' d'apres la ligne 1 d'une reponse (octets) ; None pour une autre en-tete."""
    first = raw.split(b'\n', 1)[0].decode('utf-8', 'replace') if b'\n' in raw else ''
    return next((env for env, h in HEADERS.items() if first.startswith(h)), None)


def _header_error(where, allowed):
    return GameDataError(f'{where} : la ligne 1 n\'est pas une en-tete '
                         + ' ou '.join(f'« {HEADERS[e]}<date> »' for e in allowed))


def unquote(raw, where, allowed=('gui',)):
    """Valeur d'une reponse (octets) : la chaine `%q` qui suit la ligne d'en-tete, sans ses echappements (texte UTF-8).
    `allowed` : les sortes d'en-tete acceptees."""
    nl = raw.find(b'\n')
    if nl < 0 or header_of(raw) not in allowed:
        raise _header_error(where, allowed)
    body = raw[nl + 1:]
    if not body.startswith(b'"'):
        raise GameDataError(f'{where} : le corps n\'est pas entre guillemets')
    out = bytearray()
    i, n = 1, len(body)
    while True:
        if i >= n:
            raise GameDataError(f'{where} : le corps n\'est pas entre guillemets (guillemet fermant absent)')
        c = body[i]
        if c == 0x22:                                          # "
            break
        if c == 0x0A:
            raise GameDataError(f'{where} : le corps n\'est pas entre guillemets (saut de ligne non echappe)')
        if c != 0x5C:                                          # pas un \
            out.append(c)
            i += 1
            continue
        e = body[i + 1:i + 2]
        if e == b'\n':
            out.append(0x0A)
            i += 2
        elif e in (b'"', b'\\'):
            out += e
            i += 2
        elif e == b'r':
            out.append(0x0D)
            i += 2
        elif e.isdigit():
            m = re.match(rb'\d{1,3}', body[i + 1:i + 4])
            v = int(m.group())
            if v > 255:
                raise GameDataError(f'{where} : echappement inconnu \\{m.group().decode()}')
            out.append(v)
            i += 1 + len(m.group())
        else:
            raise GameDataError(f'{where} : echappement inconnu \\{e.decode("utf-8", "replace")}')
    rest = body[i + 1:]
    if rest not in (b'', b'\n') + tuple(b'\n' + TRAILER + end for end in (b'', b'\n')):
        first = rest.lstrip(b'\n').split(b'\n', 1)[0].decode('utf-8', 'replace')
        raise GameDataError(f'{where} : le corps n\'est pas entre guillemets (texte apres la chaine : « {first} »)')
    try:
        return out.decode('utf-8')
    except UnicodeDecodeError as e:
        raise GameDataError(f'{where} : chaine qui n\'est pas de l\'UTF-8 ({e})')


def read_lines(path, allowed=('gui',)):
    """[(ou, ligne)] d'une reponse ; `ou` nomme le fichier et le numero de ligne de la valeur."""
    p = Path(path)
    text = unquote(p.read_bytes(), p.name, allowed)
    return [(f'{p.name}, ligne {k} de la valeur', ln) for k, ln in enumerate(text.split('\n'), 1)]


# ------------------------------------------------------------------ les champs

def number(v, where, what):
    if _INT.match(v):
        return int(v)
    if _FLOAT.match(v):
        return float(v)
    raise GameDataError(f'{where} : {what} n\'est pas un nombre ({v!r})')


def integer(v, where, what):
    if not _INT.match(v):
        raise GameDataError(f'{where} : {what} n\'est pas un entier ({v!r})')
    return int(v)


def flat(fields, where):
    """{cle: valeur} des champs aplatis `cle=valeur`."""
    out = {}
    for f in fields:
        k, eq, v = f.partition('=')
        if not eq:
            raise GameDataError(f'{where} : champ sans « = » ({f!r})')
        out[k] = v
    return out


def collect(files, allowed):
    """Lignes des reponses : (V, N, [(type, ou, champs)]) ; arret sur une ligne `E`, un type inconnu, des V ou des N qui
    different, une reponse sans V ou sans N."""
    v_line = n_val = None
    facts = []
    for path in files:
        seen_v = seen_n = False
        for where, ln in read_lines(path):
            fields = ln.split(';')
            kind = fields[0]
            if kind == 'E':
                raise GameDataError(f'{where} : erreur de la sonde ({ln})')
            if kind == 'V':
                if v_line is not None and ln != v_line:
                    raise GameDataError(f'{where} : V differe ({ln!r} ; avant : {v_line!r})')
                v_line, seen_v = ln, True
            elif kind == 'N':
                n = integer(";".join(fields[1:]), where, "N")
                if n_val is not None and n != n_val:
                    raise GameDataError(f'{where} : N differe ({n} ; avant : {n_val})')
                n_val, seen_n = n, True
            elif kind in allowed:
                facts.append((kind, where, fields[1:]))
            else:
                raise GameDataError(f'{where} : ligne d\'un type inconnu ({ln[:60]!r})')
        if not seen_v or not seen_n:
            raise GameDataError(f'{Path(path).name} : ligne {"V" if not seen_v else "N"} absente')
    if v_line is None:
        raise GameDataError('aucune reponse')
    version = v_line.split(';')[1] if len(v_line.split(';')) > 1 else ''
    if not version:
        raise GameDataError(f'V sans version ({v_line!r})')
    return v_line, version, n_val, facts


# ------------------------------------------------------------------ aerodromes

def _runways(a, where):
    found = {}
    for k, v in a.items():
        m = _RUNWAY.match(k)
        if m:
            found.setdefault(int(m.group(1)), {})[m.group(2)] = v
    if sorted(found) != list(range(len(found))):
        raise GameDataError(f'{where} : indices de pistes discontinus ({sorted(found)})')
    out = []
    for i in range(len(found)):
        r = found[i]
        miss = [f for f in ('id', 'name', 'start', 'end') if f not in r]
        if miss:
            raise GameDataError(f'{where} : piste {i} sans {", ".join(miss)}')
        for f in ('start', 'end'):
            if not re.match(r'^\d', r[f]):
                raise GameDataError(f'{where} : piste {i} : {f} {r[f]!r} vide ou sans chiffre de tete')
        out.append({'id': integer(r['id'], where, f'runways.{i}.id'), 'name': r['name'], 'start': r['start'],
                    'end': r['end']})
    return out


def _beacons(a, where):
    found = {}
    for k, v in a.items():
        m = _BEACON.match(k)
        if m:
            found.setdefault(int(m.group(1)), {})[m.group(2)] = v
    if sorted(found) != list(range(len(found))):
        raise GameDataError(f'{where} : indices de balises discontinus ({sorted(found)})')
    out = []
    for k in range(len(found)):
        b = found[k]
        if 'beaconId' not in b:
            raise GameDataError(f'{where} : balise {k} sans beaconId')
        rid = b.get('runwayId')
        out.append({'id': b['beaconId'], 'runway_id': None if rid is None else integer(rid, where, f'beacons.{k}.runwayId'),
                    'side': b.get('runwaySide'), 'runway_name': b.get('runwayName')})
    return out


def _atc(f, where):
    """{vhf_low_hz, vhf_high_hz, uhf_hz, hf_hz} par la regle des bandes ; None sans frequencyList."""
    if f is None:
        return None
    freqs = sorted((int(m.group(1)), v) for k, v in f.items() for m in [_FREQ.match(k)] if m)
    if not freqs:
        return None
    atc = {}
    for j, v in freqs:
        hz = number(v, where, f'frequencyList.{j}.1')
        if hz != int(hz):
            raise GameDataError(f'{where} : frequencyList.{j}.1 n\'est pas un nombre entier de Hz ({v!r})')
        hz = int(hz)
        band = next(name for limit, name in BANDS if limit is None or hz < limit)
        if band in atc:
            raise GameDataError(f'{where} : deux frequences dans la bande {band} ({atc[band]} et {hz})')
        atc[band] = hz
    return {k: atc.get(k) for k in ATC_KEYS}


def _stand(s, where):
    miss = [f for f in STAND_FIELDS if f not in s or s[f] == '']
    if miss:
        raise GameDataError(f'{where} : parking sans {", ".join(miss)}')
    flags = []
    for f in ('params.FOR_HELICOPTERS', 'params.FOR_AIRPLANES'):
        if s[f] not in ('0', '1'):
            raise GameDataError(f'{where} : {f} vaut {s[f]!r} (0 ou 1 attendu)')
        flags.append(s[f] == '1')
    h = s.get('params.HEIGHT')
    return {'name': s['name'], 'crossroad_index': integer(s['crossroad_index'], where, 'crossroad_index'),
            'x': number(s['x'], where, 'x'), 'z': number(s['y'], where, 'y'), 'heli': flags[0], 'plane': flags[1],
            'length': number(s['params.LENGTH'], where, 'params.LENGTH'),
            'width': number(s['params.WIDTH'], where, 'params.WIDTH'),
            'height': None if h in (None, '') else number(h, where, 'params.HEIGHT')}


def collect_mission(files):
    """Reponses de mission : (n, theatre, B, R) ; B {rang: (ou, id, nom)}, R [(ou, rang, champs)] dans l'ordre d'apparition.
    Arret sur une ligne `E`, un type inconnu, un N absent ou different, un rang B en double, un B sans id entier ou sans nom."""
    n_val = theatre = None
    brk, rows = {}, []
    for path in files:
        seen_n = False
        for where, ln in read_lines(path, ('mission',)):
            fields = ln.split(';')
            kind = fields[0]
            if kind == 'E':
                raise GameDataError(f'{where} : erreur de la sonde ({ln})')
            if kind == 'N':
                if len(fields) != 3:
                    raise GameDataError(f'{where} : ligne N mal formee ({ln[:60]!r})')
                n = integer(fields[1], where, 'N')
                th = flat(fields[2:], where).get('theatre', '')
                if th == '':
                    raise GameDataError(f'{where} : ligne N sans theatre')
                if n_val is not None and (n, th) != (n_val, theatre):
                    raise GameDataError(f'{where} : N ou theatre differe ({n} {th} ; avant : {n_val} {theatre})')
                n_val, theatre, seen_n = n, th, True
            elif kind == 'B':
                if len(fields) < 3:
                    raise GameDataError(f'{where} : ligne B incomplete')
                rank = integer(fields[1], where, 'le rang de B')
                if rank in brk:
                    raise GameDataError(f'{where} : rang B {rank} en double')
                b = flat(fields[3:], where)
                if fields[2] == '':
                    raise GameDataError(f'{where} : B {rank} sans nom')
                brk[rank] = (where, integer(b.get('id', ''), where, f'l\'id du B {rank}'), fields[2])
            elif kind == 'R':
                if len(fields) < 2:
                    raise GameDataError(f'{where} : ligne R incomplete')
                rows.append((where, integer(fields[1], where, 'le rang de R'), flat(fields[2:], where)))
            elif kind != 'P':
                raise GameDataError(f'{where} : ligne d\'un type inconnu ({ln[:60]!r})')
        if not seen_n:
            raise GameDataError(f'{Path(path).name} : ligne N absente')
    return n_val, theatre, brk, rows


def _runway_geometry(where, r):
    if r.get('Name', '') == '':
        raise GameDataError(f'{where} : R sans Name')
    vals = {}
    for key in ('course', 'length', 'position.x', 'position.z', 'width'):
        if r.get(key, '') == '':
            raise GameDataError(f'{where} : R sans {key}')
        vals[key] = number(r[key], where, key)
    return {'name': r['Name'], 'x': vals['position.x'], 'z': vals['position.z'], 'course': vals['course'],
            'length': vals['length'], 'width': vals['width']}


def mission_geometry(theatre, files, editor_names, notes):
    """{id d'aerodrome de l'editeur: [pistes]} des reponses de mission ; `notes` recoit les lignes pour les aerodromes
    de la mission absents de l'editeur. `editor_names` : {id: nom}."""
    n, th, brk, rows = collect_mission(files)
    if MISSION_THEATRES.get(th) != theatre:
        raise GameDataError(f'theatre de la mission {th!r} : {theatre!r} attendu')
    if sorted(brk) != list(range(1, n + 1)):
        raise GameDataError(f'rangs B de 1 a {n} attendus, trouves {len(brk)} rang(s) (une tranche manquante ?)')
    ids = {}
    for rank in sorted(brk):
        where, aid, name = brk[rank]
        if aid in ids:
            raise GameDataError(f'{where} : id {aid} en double dans la mission')
        ids[aid] = rank
        if aid in editor_names and editor_names[aid] != name:
            raise GameDataError(f'{where} : aerodrome {aid} : {name!r} dans la mission, {editor_names[aid]!r} dans l\'editeur')
    by_rank = {}
    for where, rank, r in rows:
        if rank not in brk:
            raise GameDataError(f'{where} : R d\'un rang B inconnu ({rank})')
        by_rank.setdefault(rank, []).append(_runway_geometry(where, r))
    for rank in sorted(brk):
        _, aid, name = brk[rank]
        if aid not in editor_names:
            notes.append(f'{theatre}: mission airdrome {aid} {name} is not in the editor, runways ignored')
    return {brk[rank][1]: by_rank.get(rank, []) for rank in brk if brk[rank][1] in editor_names}


# ------------------------------------------------------------------ plusieurs pistes (.rn5)

def _rn5_module():
    """capture/rn5.py (bibliotheque standard seulement), charge par son chemin : `python -I` n'ajoute aucun dossier."""
    spec = importlib.util.spec_from_file_location('rn5', Path(__file__).resolve().parent.parent / 'capture' / 'rn5.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_thresholds(folder):
    """Les noeuds de seuil (THRESHOLD_TYPES) de chaque .rn5 du dossier : [(fichier, [(x, z, nom du bout)])] ; un nom `2#05R`
    donne `05R` ; un noeud sans nom, ''."""
    rn5 = _rn5_module()
    paths = sorted(Path(folder).glob('*.rn5'))
    if not paths:
        raise GameDataError(f'{folder} : aucun fichier .rn5')
    out = []
    for path in paths:
        try:
            graph = rn5.read(path)
        except (rn5.Rn5Error, OSError) as e:
            raise GameDataError(f'.rn5 illisible : {path.name} ({e})')
        out.append((path.name, [(n.x, n.z, re.sub(r'^\d+#', '', n.name)) for n in graph.nodes
                                if n.type.startswith(THRESHOLD_TYPES)]))
    return out


def _axis(geometry):
    h = -geometry['course']
    return math.cos(h), math.sin(h)


def _along_across(geometry, x, z):
    """Position de (x, z) le long de l'axe de la geometrie, depuis son centre, et ecart a cet axe."""
    ux, uz = _axis(geometry)
    dx, dz = x - geometry['x'], z - geometry['z']
    return dx * ux + dz * uz, abs(dx * uz - dz * ux)


def _pair_lengths(geometry, ends, thresholds):
    """Distances des paires de seuils d'une geometrie : deux noeuds d'un meme fichier, sur l'axe, un de chaque cote du centre,
    centres sur lui, nommes comme les deux bouts `ends` de la piste ; sans une telle paire, deux noeuds sans nom."""
    for names in (sorted(ends), ['', '']):
        lengths = []
        for _, nodes in thresholds:
            before, after = [], []
            for x, z, name in nodes:
                along, across = _along_across(geometry, x, z)
                if name in names and across < THRESHOLD_AXIS_M and along != 0:
                    (before if along < 0 else after).append((along, x, z, name))
            lengths += [math.hypot(b[1] - a[1], b[2] - a[2]) for a in before for b in after
                        if sorted((a[3], b[3])) == names and abs((a[0] + b[0]) / 2) < THRESHOLD_CENTRE_M]
        if lengths:
            return lengths
    return []


def _one_end_candidates(geometry, ends, thresholds):
    """[(longueur, position de l'autre bout le long de l'axe)] d'une piste sans paire : un noeud sur son axe en fait un bout,
    et aucun noeud n'est a l'autre."""
    on_axis = []
    for _, nodes in thresholds:
        for x, z, name in nodes:
            along, across = _along_across(geometry, x, z)
            if (name == '' or name in ends) and across < THRESHOLD_AXIS_M:
                on_axis.append(along)
    return [(2 * abs(a), -a) for a in on_axis if a != 0 and not any(abs(b + a) <= JOINED_END_M for b in on_axis)]


def _touches(geometry, other_end, other, length):
    """Vrai si la position `other_end` (le long de l'axe de `geometry`) est a JOINED_END_M au plus d'un bout de la piste
    `other` de longueur `length`, elle-meme sur cet axe."""
    ux, uz = _axis(other)
    found = False
    for sign in (-0.5, 0.5):
        along, across = _along_across(geometry, other['x'] + sign * length * ux, other['z'] + sign * length * uz)
        if across >= THRESHOLD_AXIS_M:
            return False
        found = found or abs(along - other_end) <= JOINED_END_M
    return found


def _joined_lengths(geometry, runways, paired, thresholds):
    """{k: [longueurs]} des pistes sans paire : un seul bout est un noeud, l'autre touche le bout d'une autre piste du meme
    axe (mesuree par sa paire, ou de la meme facon : deux morceaux d'une piste coupee se tiennent l'un l'autre)."""
    found = {k: _one_end_candidates(geometry[k], (r['start'], r['end']), thresholds)
             for k, r in enumerate(runways) if k not in paired}
    while True:
        kept = {k: [(length, end) for length, end in candidates
                    if any(_touches(geometry[k], end, geometry[j], other)
                           for j in range(len(runways)) if j != k
                           for other in ([paired[j]] if j in paired else [c[0] for c in found[j]]))]
                for k, candidates in found.items()}
        if kept == found:
            return {k: [length for length, _ in candidates] for k, candidates in found.items()}
        found = kept


def fix_runways(airfield, runways, geometry, thresholds, notes=None):
    """Les geometries d'un aerodrome de plusieurs pistes, chacune avec le `name` et la `length` de sa piste `runways[k]`.
    `notes` (liste) recoit une ligne par piste mesuree sur un seul de ses bouts."""
    n = len(geometry)
    if n != len(runways):
        raise GameDataError(f'{airfield} : {n} geometries de piste pour {len(runways)} pistes de l\'editeur')
    pairs = [_pair_lengths(g, (r['start'], r['end']), thresholds) for g, r in zip(geometry, runways)]
    paired = {k: lengths[0] for k, lengths in enumerate(pairs) if lengths}
    joined = _joined_lengths(geometry, runways, paired, thresholds) if len(paired) < n else {}
    out = []
    for k, (g, runway) in enumerate(zip(geometry, runways)):
        where = f'{airfield}, piste {runway["name"]}'
        lengths = pairs[k] or joined.get(k, [])
        if not lengths:
            raise GameDataError(f'{where} : aucune paire de seuils dans les .rn5')
        if max(lengths) - min(lengths) > SAME_PAIR_M:
            found = ', '.join(f'{v:.3f}' for v in sorted(lengths))
            raise GameDataError(f'{where} : plusieurs paires de seuils de longueurs differentes ({found} m)')
        if 2 * k < n:
            length = geometry[2 * k]['length']
            if abs(length - lengths[0]) > KNOWN_LENGTH_M:
                raise GameDataError(f'{where} : longueur du jeu {length} m, seuils a {lengths[0]:.3f} m')
        else:
            length = round(lengths[0], 3)
        if not pairs[k] and notes is not None:
            notes.append(f'{airfield}: runway {runway["name"]} has one end only in the .rn5 files, the other one touches '
                         f'another runway: length {length:.1f} m')
        out.append({**g, 'name': str(int(re.match(r'\d+', runway['start']).group())), 'length': length})
    return out


def airfields_data(theatre, files, notes=None, taxiways=None):
    """Dictionnaire `dcs-airfields-v1` des reponses d'un theatre (editeur, puis mission : classees par leur en-tete).
    `notes` (liste) recoit les lignes d'information a ecrire avant le bilan. `taxiways` : le dossier des .rn5 du theatre,
    pour les aerodromes de plusieurs pistes."""
    if theatre not in THEATRES:
        raise GameDataError(f'theatre {theatre!r} hors de {", ".join(THEATRES)}')
    gui, mission = [], []
    for path in files:
        env = header_of(Path(path).read_bytes())
        if env is None:
            raise _header_error(Path(path).name, ('gui', 'mission'))
        (gui if env == 'gui' else mission).append(path)
    if not gui:
        raise GameDataError('aucune reponse de l\'editeur (des reponses de mission seules ne suffisent pas)')
    _, version, n, facts = collect(gui, ('A', 'S', 'F'))
    heads, stands, freqs = {}, {}, {}
    for kind, where, fields in facts:
        if kind == 'A':
            aid = integer(fields[0] if fields else '', where, 'l\'id de l\'aerodrome')
            if aid in heads:
                raise GameDataError(f'{where} : id {aid} en double')
            a = flat(fields[1:], where)
            for f in ('display_name', 'reference_point.x', 'reference_point.y'):
                if a.get(f, '') == '':
                    raise GameDataError(f'{where} : aerodrome {aid} sans {f}')
            heads[aid] = {'id': aid, 'name': a['display_name'],
                          'x': number(a['reference_point.x'], where, 'reference_point.x'),
                          'z': number(a['reference_point.y'], where, 'reference_point.y'),
                          'runways': _runways(a, where), 'beacons': _beacons(a, where)}
        elif kind == 'S':
            if len(fields) < 2:
                raise GameDataError(f'{where} : ligne S incomplete')
            aid = integer(fields[0], where, 'l\'id de l\'aerodrome')
            stands.setdefault(aid, []).append((where, _stand(flat(fields[2:], where), where)))
        else:
            aid = integer(fields[0] if fields else '', where, 'l\'id de l\'aerodrome')
            if aid in freqs:
                raise GameDataError(f'{where} : frequences de l\'aerodrome {aid} en double')
            freqs[aid] = (where, flat(fields[1:], where))
    if len(heads) != n:
        raise GameDataError(f'{len(heads)} aerodromes A pour N = {n} (une tranche manquante ?)')
    for aid, lst in stands.items():
        if aid not in heads:
            raise GameDataError(f'{lst[0][0]} : parking sans aerodrome A (id {aid})')
        seen = {}
        for where, s in lst:
            if s['crossroad_index'] in seen:
                raise GameDataError(f'{where} : aerodrome {aid} : deux parkings au crossroad_index {s["crossroad_index"]} '
                                    f'({seen[s["crossroad_index"]]} et {s["name"]})')
            seen[s['crossroad_index']] = s['name']
    for aid, (where, _) in freqs.items():
        if aid not in heads:
            raise GameDataError(f'{where} : frequences sans aerodrome A (id {aid})')
    geometry = (mission_geometry(theatre, mission, {aid: h['name'] for aid, h in heads.items()},
                                 notes if notes is not None else []) if mission else None)
    thresholds = None if taxiways is None else read_thresholds(taxiways)
    airdromes = []
    for aid in sorted(heads):
        h = heads[aid]
        where, f = freqs.get(aid, (None, None))
        st = sorted((s for _, s in stands.get(aid, [])), key=lambda s: s['crossroad_index'])
        a = {'id': aid, 'name': h['name'], 'x': h['x'], 'z': h['z'], 'atc': _atc(f, where), 'runways': h['runways']}
        if geometry is not None:
            a['runway_geometry'] = geometry.get(aid, [])
            if len(a['runway_geometry']) > 1:
                if thresholds is None:
                    raise GameDataError(f'{h["name"]} : plusieurs geometries de piste, --taxiways est exige')
                a['runway_geometry'] = fix_runways(h['name'], h['runways'], a['runway_geometry'], thresholds, notes)
        airdromes.append({**a, 'beacons': h['beacons'], 'stands': st})
    return {'format': FORMAT_AIRFIELDS, 'theatre': theatre, 'dcs_version': version,
            'source': f'DCS World {version} mission editor (Eagle Dynamics): airfields, runways, tower radios, beacons '
                      f'and parking stands; non-commercial use',
            'airdromes': airdromes}


def _dumps(o):
    return json.dumps(o, ensure_ascii=False, separators=(',', ':'))


def airfields_text(data):
    """Une ligne d'en-tete par aerodrome (tout sauf ses parkings), puis un parking par ligne ; relisible par json.load."""
    out = ['{' + ','.join(f'{_dumps(k)}:{_dumps(data[k])}' for k in ('format', 'theatre', 'dcs_version', 'source'))
           + ',"airdromes":[']
    aps = data['airdromes']
    for i, a in enumerate(aps):
        head = {k: v for k, v in a.items() if k != 'stands'}
        out.append(_dumps(head)[:-1] + ',"stands":[')
        st = a['stands']
        for j, s in enumerate(st):
            out.append(_dumps(s) + (',' if j < len(st) - 1 else ''))
        out.append(']}' + (',' if i < len(aps) - 1 else ''))
    out.append(']}')
    return '\n'.join(out) + '\n'


# ------------------------------------------------------------------ appareils

def aircraft_data(files):
    """Dictionnaire `dcs-aircraft-game-v1` d'une reponse (`me_db_api`)."""
    v_line, version, n, facts = collect(files, ('U',))
    if 'me_db_api=absent' in v_line.split(';')[2:]:
        raise GameDataError(f'me_db_api=absent ({v_line})')
    types = {}
    for _, where, fields in facts:
        if len(fields) < 2 or not fields[0]:
            raise GameDataError(f'{where} : ligne U incomplete')
        typ = fields[0]
        if typ in types:
            raise GameDataError(f'{where} : type {typ} en double')
        u = flat(fields[1:], where)
        if u.get('heli') not in ('true', 'false'):
            raise GameDataError(f'{where} : {typ} : heli vaut {u.get("heli")!r} (true ou false attendu)')
        heli = u['heli'] == 'true'
        width = 'rotor_diameter' if heli else 'wing_span'
        vals = {}
        for out_key, key in (('length', 'length'), ('width', width), ('height', 'height')):
            if u.get(key, '') == '':
                raise GameDataError(f'{where} : {typ} sans {key}')
            vals[out_key] = number(u[key], where, f'{typ} {key}')
        types[typ] = {'heli': heli, **vals}
    if len(types) != n:
        raise GameDataError(f'{len(types)} types U pour N = {n} (une tranche manquante ?)')
    return {'format': FORMAT_AIRCRAFT, 'dcs_version': version,
            'source': f'DCS World {version} mission editor (Eagle Dynamics): aircraft sizes; non-commercial use',
            'aircraft': {k: types[k] for k in sorted(types)}}


def aircraft_text(data):
    out = ['{' + ','.join(f'{_dumps(k)}:{_dumps(data[k])}' for k in ('format', 'dcs_version', 'source')) + ',"aircraft":{']
    items = list(data['aircraft'].items())
    for i, (k, v) in enumerate(items):
        out.append(f'{_dumps(k)}:{_dumps(v)}' + (',' if i < len(items) - 1 else ''))
    out.append('}}')
    return '\n'.join(out) + '\n'


# ------------------------------------------------------------------ commande

def write_atomic(out, data):
    """Ecrit `data` dans `out` par un fichier temporaire du meme dossier (cree au besoin), puis `os.replace` : jamais de
    fichier a moitie ecrit ; OSError si l'ecriture echoue (le temporaire est efface)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f'.{out.name}.', suffix='.tmp', dir=out.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, out)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description='Importe les faits du jeu releves dans l\'editeur de mission de DCS.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('airfields', help='aerodromes d\'un theatre (dcs-airfields-v1)')
    a.add_argument('--theatre', required=True, help=', '.join(THEATRES))
    a.add_argument('--out', required=True, help='fichier ecrit (dossier cree s\'il manque)')
    a.add_argument('--taxiways', help='dossier des .rn5 du theatre (AirfieldsTaxiways) : aerodromes de plusieurs pistes')
    a.add_argument('responses', nargs='+', help='reponses de la sonde (les tranches) : celles de l\'editeur, puis celles de la mission')
    c = sub.add_parser('aircraft', help='gabarits des appareils (dcs-aircraft-game-v1)')
    c.add_argument('--out', required=True, help='fichier ecrit (dossier cree s\'il manque)')
    c.add_argument('responses', nargs='+', help='reponse de la sonde')
    args = ap.parse_args(argv)
    try:
        if args.cmd == 'airfields':
            notes = []
            data = airfields_data(args.theatre, args.responses, notes, args.taxiways)
            text = airfields_text(data)
            line = (f'{args.theatre}: {len(data["airdromes"])} airdromes, '
                    f'{sum(len(x["stands"]) for x in data["airdromes"])} stands')
            if any('runway_geometry' in x for x in data['airdromes']):
                line += f', {sum(1 for x in data["airdromes"] if x["runway_geometry"])} with runway geometry'
        else:
            data = aircraft_data(args.responses)
            text = aircraft_text(data)
            line = f'aircraft: {len(data["aircraft"])} types'
        write_atomic(Path(args.out), text.encode('utf-8'))
    except (GameDataError, OSError) as e:
        print(f'ARRET : {e}', file=sys.stderr)
        return 1
    for note in notes if args.cmd == 'airfields' else ():
        print(note)
    print(line)
    return 0


if __name__ == '__main__':
    sys.exit(main())
