"""Fixtures communes. Les tests qui ont besoin des echantillons du lot (mosaiques, fichiers de DCS) s'executent quand la
variable d'environnement DCS_CHARTS_SAMPLES designe le dossier `echantillons/` ; sinon ils sont ignores (aucun echantillon
n'est dans ce depot)."""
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


@pytest.fixture(scope='session')
def charts(work):
    """Analyse et pages (SVG) des trois bases, 1985 : {base: (ChartData, [PageOut])}."""
    from render import analysis, compose
    out = {}
    for base in ('Konya', 'Adana', 'Ramat_David'):
        data = analysis.analyze(work, 'Syria', base, 1985, log=lambda *a: None)
        out[base] = (data, compose.build_pages(data, log=lambda *a: None))
    return out
