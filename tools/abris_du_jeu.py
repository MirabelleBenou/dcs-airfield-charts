"""Fait les listes d'abris des charts d'apres le decor du jeu (bibliotheque standard seulement).

    python -I tools/abris_du_jeu.py --sonde <dossier des res_emprises2_*.txt et res_syria_emprises3_*.txt> --parkings downloads/parkings \
        --etiquettes <dossier des listes a l'image> --sortie render/data/abris

Le releve de l'editeur donne, pour chaque objet du decor proche d'un poste, son type, sa position et son cap (le jeu ne donne
pas de dimensions au decor). L'emprise de chaque type d'abri s'apprend des postes ; un poste est un abri s'il tombe dans
l'emprise d'un objet de la liste blanche (abris durcis, couverts, ouverts, doubles, a alveoles ; pas les hangars).

Le releve : chaque ligne est entre `"` et `\\` de fin (le crochet l'ecrit ainsi), champs separes par `;` :
`B;i;nom;id=<n>` (une base), `P;i;Term_Index;Term_Type;x;z` (un poste du jeu),
`G;i;cle;type;x;z;cap;minx;maxx;minz;maxz;h` (un objet ; tout champ peut valoir `?`, et un objet sans cap est ignore).

Sorties (`--sortie`) : `<Theatre DCS>.json` (`Syria`, `GermanyColdWar`, `Caucasus`) au format `dcs-abris-v1` et `emprises.json`.
Sortie deterministe ; rien n'est ecrit si une entree manque (`ARRET : <raison>` sur la sortie d'erreur, code 1).
"""
import argparse
import collections
import glob
import json
import math
import os
import sys
import tempfile
from pathlib import Path

FORMAT = 'dcs-abris-v1'
# (theatre DCS, prefixe des fichiers du releve, cle de downloads/parkings)
THEATRES = (('Syria', 'res_syria_emprises3', 'Syria'),
            ('GermanyColdWar', 'res_emprises2_gcw', 'GermanyCW'),
            ('Caucasus', 'res_emprises2_caucasus', 'Caucasus'))
LABELLED_MAX_M, UNLABELLED_MAX_M = 100.0, 40.0
N_MIN, MARGIN_M, HALF_MIN_M = 5, 3.0, 3.0
UNLABELLED = ('HANGARCOVERED', 'UKRYTIE')      # types absents de toute image : appris de chaque poste du releve
FAR_M = {'HANGAR_COVER': 20.0}      # par type : au-dela de cette distance un poste n'apprend rien ; l'emprise va du min au max retenu
DEFAULT_BOX = {'x': [-6.0, 6.0], 'z': [-4.0, 4.0]}     # type de la liste blanche sans assez de decalages
WHITELIST = (
    'HANGARCOVERED', 'HANGARCOVERED2', 'HANGARCOVERED3', 'HANGARCOVERED_GATES', 'HANGARCOVERED_GREEN',
    'HANGARCOVERED2_GREEN', 'HANGARCOVERED3_GREEN', 'HANGAR_ARC_SMALL', 'HANGAR_ARC_BIG', 'HANGAR_COVERED_16X34',
    'HANGAR_COVERED_06', 'HANGAR_COVERED_02_GREEN', 'HANGAR_COVERED_03_GREEN', 'HANGAR_COVERED_04', 'HANGAR_COVERED_05',
    'AIRFIELD_HANGAR_BALTIKA_02', 'TANKCOVER2', 'HANGAR_COVER', 'HANGAR_COVER_F16', 'HANGAR_TYPE_7', 'HANGAR_TYPE_4',
    'HANGAR_TYPE_5', 'HANGAR_8_30X18', 'HANGAR_MILLITARY1', 'HANGAR_MILLITARY2', 'NEVATIM_HANGAR_25X19M',
    'KHMEIMIM_HANGAR_21X27M', 'KONYA_ARC_HANGAR_23X16M', 'OPEN_HANGAR_SMALL', 'OPEN_HANGAR_BIG', 'HANGAR_TYPE_3',
    'HATZERIM_HANGAR_6ARCH', 'RAMAT_DAVID_HANGAR_ARCH', 'HANGAR_DOUBLE', 'UKRYTIE',
    'AIRFIELDS_BUILDING_23', 'AIRFIELDS_BUILDING_33')
WHITE = frozenset(WHITELIST)
SOURCE = ('Parking stands inside the footprint of a hardened, covered, open, double or multi-bay shelter object of the '
          'scenery of the DCS mission editor (footprints learned from the stands)')


class Stop(Exception):
    pass


def read_survey(folder, prefix):
    """Le releve d'un theatre : {nom de base: (id, [(x, z)], [(type, x, z, cap)])}. Un objet sans cap est ignore."""
    files = sorted(glob.glob(os.path.join(str(folder), prefix + '*.txt')))
    if not files:
        raise Stop(f'aucun releve {prefix}*.txt dans {folder}')
    names, posts, objs = {}, collections.defaultdict(list), collections.defaultdict(list)
    for f in files:
        with open(f, encoding='utf-8', errors='replace') as fh:
            for line in fh:
                p = line.strip().strip('"').rstrip('\\').split(';')
                if p[0] == 'B':
                    names[p[1]] = (p[2], p[3].split('=')[1])
                elif p[0] == 'P':
                    posts[p[1]].append((float(p[4]), float(p[5])))
                elif p[0] == 'G' and p[6] != '?':
                    objs[p[1]].append((p[3], float(p[4]), float(p[5]), float(p[6])))
    return {nm: (aid, posts[i], objs[i]) for i, (nm, aid) in names.items()}


def local(x, z, o):
    """(lx, lz) du point (x, z) dans le repere de l'objet o = (type, ox, oz, cap en degres)."""
    c, s = math.cos(math.radians(o[3])), math.sin(math.radians(o[3]))
    dx, dz = x - o[1], z - o[2]
    return dx * c + dz * s, -dx * s + dz * c


def learn_boxes(offsets):
    """{type: {"n", "x": [x0, x1], "z": [z0, z1]}} des types qui ont assez de decalages (lx, lz)."""
    boxes = {}
    for t, v in offsets.items():
        far = FAR_M.get(t)
        if far is not None:
            v = [(a, b) for a, b in v if math.hypot(a, b) <= far]
        n = len(v)
        if n < N_MIN:
            continue
        xs, zs = sorted(a for a, _ in v), sorted(b for _, b in v)

        def q(s, f):
            return s[min(n - 1, int(f * n))]
        lo, hi = (0.0, 1.0) if far is not None else (.05, .95)      # les intrus sont deja ecartes par la distance : pas de centiles
        x0, x1, z0, z1 = q(xs, lo) - MARGIN_M, q(xs, hi) + MARGIN_M, q(zs, lo) - MARGIN_M, q(zs, hi) + MARGIN_M
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        x0, x1 = min(x0, cx - HALF_MIN_M), max(x1, cx + HALF_MIN_M)
        z0, z1 = min(z0, cz - HALF_MIN_M), max(z1, cz + HALF_MIN_M)
        boxes[t] = {'n': n, 'x': [round(x0, 1), round(x1, 1)], 'z': [round(z0, 1), round(z1, 1)]}
    return dict(sorted(boxes.items()))


def in_box(x, z, o, box):
    """Le point (x, z) est-il dans l'emprise `box` de l'objet o (bornes comprises) ?"""
    lx, lz = local(x, z, o)
    return box['x'][0] <= lx <= box['x'][1] and box['z'][0] <= lz <= box['z'][1]


def load_theatre(survey_dir, parkings_dir, labels_dir, prefix, key):
    pk = Path(parkings_dir) / f'{key}.json'
    if not pk.is_file():
        raise Stop(f'fichier des postes introuvable : {pk}')
    airdromes = json.loads(pk.read_text(encoding='utf-8'))['airdromes']
    labels = {}
    if labels_dir is not None and (Path(labels_dir) / f'{key}.json').is_file():
        d = json.loads((Path(labels_dir) / f'{key}.json').read_text(encoding='utf-8'))['airdromes']
        labels = {k: set(v) for k, v in d.items()}
    return read_survey(survey_dir, prefix), airdromes, labels


def offsets_of(theatres):
    """Les decalages (lx, lz) par type, sur tous les theatres. `theatres` : [(releve, aerodromes, listes a l'image)]."""
    off = collections.defaultdict(list)
    for survey, airdromes, labels in theatres:
        for a in airdromes:
            aid, base = str(a['airdromeId']), survey.get(a['name'])
            if base is None:
                continue
            objs = base[2]
            if aid in labels:
                for p in a['parkings']:
                    if p['parking'] not in labels[aid]:
                        continue
                    near = [o for o in objs if math.hypot(o[1] - p['x'], o[2] - p['y']) <= LABELLED_MAX_M]
                    if near:
                        o = min(near, key=lambda o: math.hypot(o[1] - p['x'], o[2] - p['y']))
                        if not o[0].startswith(UNLABELLED):
                            off[o[0]].append(local(p['x'], p['y'], o))
            for o in objs:
                if o[0].startswith(UNLABELLED):
                    for q in base[1]:
                        if math.hypot(q[0] - o[1], q[1] - o[2]) <= UNLABELLED_MAX_M:
                            off[o[0]].append(local(q[0], q[1], o))
    return off


def shelters_of(airdrome, base, boxes, labels=None, provisional=False):
    """Numeros (`parking`) des postes de l'aerodrome qui sont des abris. `base` : (id, postes, objets) du releve, ou None.
    `labels` : les postes de la liste a l'image de l'aerodrome ; avec `provisional`, un tel poste reste un abri sauf
    s'il tombe dans l'emprise apprise d'un objet hors liste blanche. Retourne (abris, abris dus a la regle provisoire)."""
    objs = base[2] if base is not None else []
    white = [(o, boxes.get(o[0], DEFAULT_BOX)) for o in objs if o[0] in WHITE]
    hangars = [(o, boxes[o[0]]) for o in objs if o[0] not in WHITE and o[0] in boxes]
    out, extra = set(), set()
    for p in airdrome['parkings']:
        n = p['parking']
        if any(in_box(p['x'], p['y'], o, b) for o, b in white):
            out.add(n)
        elif provisional and labels and n in labels and not any(in_box(p['x'], p['y'], o, b) for o, b in hangars):
            out.add(n)
            extra.add(n)
    return out, extra


def _text(name, airdromes):
    items = sorted(airdromes.items(), key=lambda kv: int(kv[0]))
    out = ['{"format":' + json.dumps(FORMAT) + ',"theatre":' + json.dumps(name) + ',"source":' + json.dumps(SOURCE) + ',"airdromes":{']
    for i, (aid, nums) in enumerate(items):
        out.append(f'"{aid}":{json.dumps(sorted(nums), separators=(",", ":"))}' + (',' if i < len(items) - 1 else ''))
    out.append('}}')
    return '\n'.join(out) + '\n'


def build(survey_dir, parkings_dir, labels_dir):
    """({theatre DCS: texte du fichier}, texte de emprises.json, rapport par theatre)."""
    data = {name: load_theatre(survey_dir, parkings_dir, labels_dir, prefix, key) for name, prefix, key in THEATRES}
    boxes = learn_boxes(offsets_of(data.values()))
    files, report = {}, {}
    for name, _, _ in THEATRES:
        survey, airdromes, labels = data[name]
        lists, per_base, n_extra = {}, {}, 0
        for a in airdromes:
            aid = str(a['airdromeId'])
            s, extra = shelters_of(a, survey.get(a['name']), boxes, labels.get(aid), provisional=(name == 'Syria'))
            if s:
                lists[aid] = sorted(s)
                per_base[a['name']] = len(s)
                n_extra += len(extra)
        files[name] = _text(name, lists)
        report[name] = {'bases': len(lists), 'abris': sum(len(v) for v in lists.values()), 'provisoire': n_extra, 'par_base': per_base}
    emp = json.dumps({'liste_blanche': sorted(WHITELIST), 'emprises': boxes}, indent=1, ensure_ascii=False) + '\n'
    return files, emp, report


def write_all(files, emprises, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    todo = {f'{k}.json': v for k, v in files.items()}
    todo['emprises.json'] = emprises
    tmps = []
    try:
        for fn, text in todo.items():
            fd, tmp = tempfile.mkstemp(dir=out, prefix='.abris_', suffix='.tmp')
            with os.fdopen(fd, 'wb') as fh:
                fh.write(text.encode('utf-8'))
            tmps.append((tmp, out / fn))
        for tmp, dst in tmps:
            os.replace(tmp, dst)
        tmps = []
    finally:
        for tmp, _ in tmps:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fait les listes d'abris des charts d'apres le decor du jeu.")
    ap.add_argument('--sonde', required=True, help='dossier des releves res_emprises2_*.txt et res_syria_emprises3_*.txt')
    ap.add_argument('--parkings', required=True, help='dossier downloads/parkings (les postes)')
    ap.add_argument('--etiquettes', help="dossier des listes d'abris a l'image (<cle>.json)")
    ap.add_argument('--sortie', required=True, help='dossier de sortie (render/data/abris)')
    args = ap.parse_args(argv)
    try:
        files, emprises, report = build(args.sonde, args.parkings, args.etiquettes)
        write_all(files, emprises, args.sortie)
    except (Stop, OSError, ValueError, KeyError, IndexError) as e:
        print(f'ARRET : {e}', file=sys.stderr)
        return 1
    for name, r in report.items():
        print(f"{name}: {r['abris']} abris sur {r['bases']} bases" + (f" (dont {r['provisoire']} par la regle provisoire)" if name == 'Syria' else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
