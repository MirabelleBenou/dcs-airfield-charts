"""Fixtures communes. Les tests qui ont besoin des echantillons du lot (mosaiques, fichiers de DCS) s'executent quand la
variable d'environnement DCS_CHARTS_SAMPLES designe le dossier `echantillons/` ; sinon ils sont ignores (aucun echantillon
n'est dans ce depot)."""
import copy
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / 'capture'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from render import export  # noqa: E402  (apres les ajouts a sys.path)

# Avant tout test : les polices ne sont prises en compte que si elles sont posees avant le premier texte que Cairo dessine
# dans le processus ; sinon toutes les pages suivantes sortent dans une police de repli.
export.ensure_fonts()

ENV = 'DCS_CHARTS_SAMPLES'


@pytest.fixture(scope='session')
def samples():
    v = os.environ.get(ENV)
    if not v or not (Path(v) / 'syria').is_dir():
        pytest.skip(f'echantillons absents (variable {ENV})')
    return Path(v)


def _link(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(src, dst, target_is_directory=True)
    except OSError:
        shutil.copytree(src, dst)


def game_files_from_osm(work_dir):
    """Releves du jeu de test : pour chaque `osm/syria/<Base>.json` du dossier de travail qui a une liste `ways` non vide (ni
    `syria_osm_compact.json` ni `*.overpass.json`), ecrit `taxiways_dcs/syria/<Base>.json` avec les memes ways. Les noms de taxiways ne
    viennent plus que du releve du jeu : les echantillons gardent ainsi leurs noms."""
    work_dir = Path(work_dir)
    out = work_dir / 'taxiways_dcs' / 'syria'
    for f in sorted((work_dir / 'osm' / 'syria').glob('*.json')):
        if f.name == 'syria_osm_compact.json' or f.name.endswith('.overpass.json'):
            continue
        try:
            ways = json.loads(f.read_text(encoding='utf-8')).get('ways')
        except (ValueError, AttributeError):
            continue
        if not ways:
            continue
        out.mkdir(parents=True, exist_ok=True)
        (out / f.name).write_text(json.dumps({'source': 'DCS', 'theatre': 'Syria', 'base': f.stem, 'ways': ways}), encoding='utf-8')


@pytest.fixture(scope='session')
def work(samples, tmp_path_factory):
    """Dossier de travail : out/syria et osm/syria (les echantillons), dcs_install des echantillons. Retourne la Config."""
    import config
    w = tmp_path_factory.mktemp('work')
    _link(samples / 'syria', w / 'out' / 'syria')
    _link(samples / 'syria' / 'osm', w / 'osm' / 'syria')
    cfg_path = w / 'config.json'
    cfg_path.write_text(json.dumps({'work_dir': str(w), 'dcs_install': str(samples / 'dcs_install')}), encoding='utf-8')
    game_files_from_osm(w)
    cfg, _ = config.load_config(['x', '--config', str(cfg_path)])
    return cfg


@pytest.fixture
def fresh_work(samples, tmp_path):
    """Comme `work`, mais un dossier neuf par test (on peut y ecrire : taxiways_dcs/...). Retourne la Config."""
    import config
    w = tmp_path / 'work'
    _link(samples / 'syria', w / 'out' / 'syria')
    _link(samples / 'syria' / 'osm', w / 'osm' / 'syria')
    cfg_path = tmp_path / 'config.json'
    cfg_path.write_text(json.dumps({'work_dir': str(w), 'dcs_install': str(samples / 'dcs_install')}), encoding='utf-8')
    cfg, _ = config.load_config(['x', '--config', str(cfg_path)])
    return cfg


class AnalysePartagee:
    """Analyse (et pages) d'une base, calculees une seule fois par session pour le `work` de session. Chaque demande rend une
    `copy.deepcopy` du resultat gardé et rejoue dans le `log` de l'appelant les lignes du journal de la premiere demande, dans l'ordre :
    un test qui modifie sa copie ne touche ni le cache ni les autres tests."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._analyses = {}
        self._pages = {}

    @staticmethod
    def _cle(theatre, base, annee):
        return (theatre, base, float(annee))

    @staticmethod
    def _rejoue(lignes, log):
        if log is not None:
            for ligne in lignes:
                log(ligne)

    def __call__(self, theatre, base, annee=1985, log=None):
        """Equivaut a `analysis.analyze(work, theatre, base, annee, log=log)`."""
        from render import analysis
        cle = self._cle(theatre, base, annee)
        if cle not in self._analyses:
            lignes = []
            data = analysis.analyze(self.cfg, theatre, base, annee, log=lignes.append)
            self._analyses[cle] = (data, lignes)
        data, lignes = self._analyses[cle]
        self._rejoue(lignes, log)
        return copy.deepcopy(data)

    def rendu(self, theatre, base, annee=1985, log=None):
        """Equivaut a `data = analysis.analyze(work, ...)` puis `pages = compose.build_pages(data, log=log)` : rend `(data, pages)`.
        `build_pages` modifie `data` (zones des parkings) : `data` est donc celle d'apres le rendu, comme dans le test qui rendait lui-meme
        les pages. Les deux sont des copies profondes independantes."""
        from render import compose
        cle = self._cle(theatre, base, annee)
        if cle not in self._pages:
            lignes = []
            data = self(theatre, base, annee)
            self._pages[cle] = (data, compose.build_pages(data, log=lignes.append), lignes)
        data, pages, lignes = self._pages[cle]
        self._rejoue(lignes, log)
        return copy.deepcopy((data, pages))


@pytest.fixture(scope='session')
def analyse(work):
    """Analyse partagee de la session : `analyse('Syria', 'Konya', 1985, log=...)` rend une copie profonde de `analysis.analyze` du `work`
    de session ; `analyse.rendu('Syria', 'Konya', 1985, log=...)` rend `(data, pages)` apres `compose.build_pages`."""
    return AnalysePartagee(work)


@pytest.fixture(scope='session')
def charts(analyse):
    """Analyse et pages (SVG) des trois bases, 1985 : {base: (ChartData, [PageOut])}."""
    out = {}
    for base in ('Konya', 'Adana', 'Ramat_David'):
        out[base] = analyse.rendu('Syria', base, 1985)
    return out
