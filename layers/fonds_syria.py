#!/usr/bin/env python3
"""Fabrique l'edition `couches-dcs-v1.3` des couches de Syria (couches DCS neutres, WGS84).

  python3 -I layers/fonds_syria.py --sup5 <Syria.sup5> --gn4 <Syria.gn4> --towns <towns.lua>
        --tuiles <dossier qui contient alt-syria/13/...> --sortie <dossier de l'edition, par ex. syria-<AAAAMMJJ>/>
        [--jeu <render/data/game/Syria.json>] [--geo <racine du depot>]

Le manifeste cite le commit du depot qui porte `layers/` (`git rev-parse HEAD`) : un arbre modifie sous `layers/` ou sur le
releve du jeu (`render/data/game/Syria.json`, lu dans le meme arbre) refuse de produire l'edition.

Routes, rail, cours d'eau, agglomerations, noms : le decodeur (sup5.py, gn4.py, export_couches.py), classe `inconnue`.
Vegetation et eau : tuiles Alt (classes de couleur). Pistes et aerodromes : releve du jeu. Dependances : numpy, scipy, opencv,
Pillow, pyproj, pydcs (decodeur), matplotlib (image de controle du decodeur), shapely, rasterio.
"""
import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RACINE = HERE.parent                 # racine du depot : layers/ y est
DECODEUR = HERE
JEU_DEFAUT = RACINE / 'render' / 'data' / 'game' / 'Syria.json'
sys.path.insert(0, str(HERE))
import ecrire     # noqa: E402
import jeu as J   # noqa: E402
import raster     # noqa: E402

CONTRAT = 'couches-dcs-v1.3'
PYDCS = '84f6335 (parametres de projection de render/geo.py, dcs-airfield-charts c5d5c8a ; pydcs 1.0.0 installe, utilise seulement par l\'image de controle du decodeur)'
CLES_MANIFESTE = ['contrat', 'theatre', 'edition', 'dcs', 'sources', 'projection', 'outil', 'classes', 'agglomerations',
                  'fichiers', 'relief']


def sha256(chemin):
    h = hashlib.sha256()
    with open(chemin, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def lire_geojson_gz(chemin):
    with gzip.open(chemin, 'rb') as fh:
        return json.loads(fh.read().decode('utf-8'))


def ecrire_gz_texte(chemin, morceaux):
    n = 0
    with open(chemin, 'wb') as fh:
        with gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0, compresslevel=6) as gz:
            for m in morceaux:
                b = m.encode('utf-8')
                n += len(b)
                gz.write(b)
    return n


def couches_du_sup5(sup5, gn4, towns, geo, sortie, log):
    """Le decodeur produit routes, rail, cours_eau, agglomerations et noms.csv (memes fichiers, memes id) ; la classe est
    `inconnue` (sup5.CLASSES est vide). Renvoie les couleurs rencontrees par fichier."""
    sys.path.insert(0, str(DECODEUR))
    import export_couches
    with tempfile.TemporaryDirectory(prefix='fonds_jeu_') as tj, tempfile.TemporaryDirectory(prefix='fonds_dec_') as td:
        carte = Path(tj) / 'Mods' / 'terrains' / 'Syria' / 'map'
        carte.mkdir(parents=True)
        for src, nom in ((sup5, 'Syria.sup5'), (gn4, 'Syria.gn4'), (towns, 'towns.lua')):
            os.symlink(os.path.abspath(src), carte / nom)
        export_couches.exporter_theatre('Syria', tj, geo, td, verbose=False)
        out = Path(td) / 'Syria'
        for f in ('routes', 'rail', 'cours_eau', 'agglomerations'):
            shutil.copy(out / f'{f}.geojson.gz', sortie / f'{f}.geojson.gz')
        shutil.copy(out / 'noms.csv', sortie / 'noms.csv')
    couleurs = {}
    for f in ('routes', 'cours_eau'):
        feats = lire_geojson_gz(sortie / f'{f}.geojson.gz')['features']
        bad = [x for x in feats if x['properties'].get('classe') != 'inconnue']
        if bad:
            raise SystemExit(f'{f} : une classe differente de inconnue sort du decodeur')
        couleurs[f] = sorted({str(x['properties']['couleur']) for x in feats}, key=int)
    log(f'couches du sup5 : {couleurs}')
    return couleurs


def vegetation_et_eau(tuiles, bloc, sortie, log):
    grille, finis, pixels = raster.traiter(tuiles, 13, bloc, log=log, verbose_every=0)

    def couleur(p, i):
        return {'id': i, 'couleur': '#%02x%02x%02x' % p['rgb']}

    n_f, _ = ecrire.ecrire_polygones(sortie / 'forets.geojson.gz', grille, finis['vegetation'], couleur)
    # l'eau : `mer` si le polygone touche le bord ouest de l'emprise, `lac` sinon

    def typ(p, i):
        return {'id': i, 'type': 'mer' if int(p['ext'][:, 0].min()) == 0 else 'lac'}

    n_e, _ = ecrire.ecrire_polygones(sortie / 'eau.geojson.gz', grille, finis['eau'], typ)
    log(f'forets : {n_f} polygones ; eau : {n_e} polygones')
    return grille, pixels, {'forets': n_f, 'eau': n_e}


def pistes_et_aerodromes(jeu_json, navaids, geo, sortie, log):
    g = J.importer_geo(geo)
    proj = g.Projection.for_theatre('Syria')
    jeu = J.charger(jeu_json)
    pst = J.pistes(jeu, proj)
    feats = []
    for i, p in enumerate(pst, 1):
        props = json.dumps({'id': i, 'aerodrome': p['aerodrome'], 'piste': p['piste'], 'longueur_m': p['longueur_m'],
                            'largeur_m': p['largeur_m']}, ensure_ascii=False, separators=(',', ':'))
        ring = '[' + ','.join(f'[{lo:.7f},{la:.7f}]' for lo, la in p['anneau']) + ']'
        feats.append(f'{{"type":"Feature","id":{i},"properties":{props},"geometry":{{"type":"Polygon","coordinates":[{ring}]}}}}')
    ecrire_gz_texte(sortie / 'pistes.geojson.gz', ['{"type":"FeatureCollection","features":[' + ',\n'.join(feats) + ']}\n'])
    codes, bilan = J.oaci_navaids(navaids, jeu)
    rows = J.lignes_aerodromes(jeu, proj, codes)
    J.ecrire_aerodromes(sortie / 'aerodromes.csv', rows)
    log(f'pistes : {len(pst)} ; aerodromes : {len(rows)} ; OACI {bilan}')
    return jeu, len(pst), len(rows), bilan, sum(1 for p in pst if not p['paire_trouvee'])


def commit_du_depot(racine, jeu):
    """Commit (40 hex) du depot qui porte `layers/`, lu par `git rev-parse HEAD`. Refuse (SystemExit) un arbre modifie : toute
    difference, tout fichier non suivi sous `layers/` ou sur le releve du jeu `jeu` (qui doit etre dans le meme depot)."""
    racine = Path(racine).resolve()

    def git(*args):
        try:
            return subprocess.run(['git', '-C', str(racine), *args], capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError) as e:
            raise SystemExit(f'commit introuvable : {racine} n\'est pas un depot git lisible par git ({e})')

    if Path(git('rev-parse', '--show-toplevel').strip()).resolve() != racine:
        raise SystemExit(f'commit introuvable : layers/ doit etre dans un depot dont {racine} est la racine')
    commit = git('rev-parse', 'HEAD').strip()
    if len(commit) != 40:
        raise SystemExit('commit introuvable : git rev-parse HEAD ne rend pas 40 hexadecimaux')
    try:
        jeu_rel = Path(jeu).resolve().relative_to(racine).as_posix()
    except ValueError:
        raise SystemExit(f'le releve du jeu {jeu} doit etre dans le depot {racine} : le manifeste cite son commit')
    modif = git('status', '--porcelain', '--untracked-files=all', '--', 'layers', jeu_rel).strip()
    if modif:
        raise SystemExit('arbre modifie : le manifeste cite le commit, il refuse un arbre qui differe de lui :\n' + modif)
    return commit


def manifeste(a, sortie, edition, jeu, couleurs, comptes, bilan_tuiles, geo, commit):
    fichiers = []
    for nom in ('routes.geojson.gz', 'rail.geojson.gz', 'cours_eau.geojson.gz', 'agglomerations.geojson.gz', 'eau.geojson.gz',
                'forets.geojson.gz', 'pistes.geojson.gz', 'noms.csv', 'aerodromes.csv'):
        p = sortie / nom
        if nom.endswith('.csv'):
            with open(p, encoding='utf-8') as fh:
                n = sum(1 for _ in fh) - 1
        else:
            n = len(lire_geojson_gz(p)['features'])
        fichiers.append({'nom': nom, 'octets': p.stat().st_size, 'sha256': sha256(p), 'elements': n})
    jeu_abs = Path(a.jeu).resolve()
    jeu_rel = jeu_abs.relative_to(RACINE.resolve()).as_posix()
    sources = [{'fichier': 'map/Syria.sup5', 'octets': Path(a.sup5).stat().st_size, 'sha256': sha256(a.sup5)},
               {'fichier': 'map/Syria.gn4', 'octets': Path(a.gn4).stat().st_size, 'sha256': sha256(a.gn4)},
               {'fichier': 'map/towns.lua', 'octets': Path(a.towns).stat().st_size, 'sha256': sha256(a.towns)},
               {'tuiles': {'release': bilan_tuiles['release'], 'zoom': 13, 'sha256_bilan': sha256(a.bilan)}},
               {'jeu': {'fichier': jeu_rel, 'commit': commit,
                        'sha256': sha256(jeu_abs)}}]
    m = {'contrat': CONTRAT, 'theatre': 'syria', 'edition': edition,
         'dcs': {'version': jeu['dcs_version'], 'terrain': 'Syria'},
         'sources': sources,
         'projection': {'pydcs': PYDCS, 'theatre': 'Syria'},
         'outil': {'depot': 'dcs-airfield-charts', 'chemin': 'layers', 'commit': commit},
         'classes': {'routes': {c: 'inconnue' for c in couleurs['routes']},
                     'cours_eau': {c: 'inconnue' for c in couleurs['cours_eau']}},
         'agglomerations': 'polygones', 'fichiers': fichiers, 'relief': None}
    assert list(m) == CLES_MANIFESTE
    (sortie / 'MANIFESTE.json').write_text(json.dumps(m, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return m


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ('sup5', 'gn4', 'towns', 'tuiles', 'sortie'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--jeu', help='releve du jeu, dans le depot (defaut : render/data/game/Syria.json)')
    ap.add_argument('--geo', help='racine du depot dcs-airfield-charts (defaut : celle du depot qui porte layers/)')
    ap.add_argument('--navaids', help='downloads/navaids/Syria.json (defaut : <geo>/downloads/navaids/Syria.json)')
    ap.add_argument('--bilan', help='bilan.json de la release des tuiles (defaut : <tuiles>/bilan.json)')
    ap.add_argument('--bloc', type=int, default=8, help='cote d\'un bloc de traitement, en tuiles')
    ap.add_argument('--date', help='AAAAMMJJ de l\'edition (defaut : aujourd\'hui)')
    a = ap.parse_args(argv)
    t0 = time.time()
    log = lambda *x: print(*x, flush=True)
    a.jeu = a.jeu or str(JEU_DEFAUT)
    a.geo = a.geo or str(RACINE)
    a.navaids = a.navaids or str(Path(a.geo) / 'downloads' / 'navaids' / 'Syria.json')
    a.bilan = a.bilan or str(Path(a.tuiles) / 'bilan.json')
    commit = commit_du_depot(RACINE, a.jeu)
    sortie = Path(a.sortie)
    edition = sortie.resolve().name
    sortie.mkdir(parents=True, exist_ok=True)
    bilan_tuiles = json.loads(Path(a.bilan).read_text(encoding='utf-8'))
    couleurs = couches_du_sup5(a.sup5, a.gn4, a.towns, a.geo, sortie, log)
    grille, pixels, comptes = vegetation_et_eau(a.tuiles, a.bloc, sortie, log)
    jeu, np_, na, bilan_oaci, hors = pistes_et_aerodromes(a.jeu, a.navaids, a.geo, sortie, log)
    if commit_du_depot(RACINE, a.jeu) != commit:
        raise SystemExit('le depot a change pendant le traitement : le manifeste n\'est pas ecrit')
    m = manifeste(a, sortie, edition, jeu, couleurs, comptes, bilan_tuiles, a.geo, commit)
    for f in m['fichiers']:
        log(f"{f['nom']:28s} {f['octets'] / 2 ** 20:8.2f} Mio  {f['elements']:7d} elements")
    log(f'duree {time.time() - t0:.0f} s')
    log(f'pixels par classe : {pixels} ; pistes sans paire trouvee : {hors}')


if __name__ == '__main__':
    main()
