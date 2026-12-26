"""Lot ac-cairo-windows : la bibliotheque Cairo absente est dite clairement, avec quoi installer. L'absence est simulee en faisant
echouer l'import de `cairosvg` (rien n'est desinstalle) ; l'etat des modules est rendu apres chaque test. Aucun echantillon."""
import ast
import json
import re
import sys
from pathlib import Path

import pytest

from render import analysis, build_chart, build_directory, dcsdata, directory, export, gamedata, guide, marque

ROOT = Path(__file__).resolve().parent.parent
FIRST = 'The Cairo library was not found: the charts cannot be drawn.\n'
URL = 'https://github.com/MirabelleBenou/dcs-airfield-charts#cairo-and-the-fonts-on-windows'
TEXTS = {
    'win32': FIRST + 'Install the 64-bit GTK runtime, open a new terminal and run the command again.\nSteps: ' + URL,
    'linux': FIRST + "Install it with your system's packages (libcairo2 on Debian and Ubuntu, cairo with Homebrew) "
                     'and run the command again.',
}


class _Broken:
    """Finder qui leve `error` a l'import de `cairosvg`."""

    def __init__(self, error):
        self.error = error

    def find_spec(self, name, path=None, target=None):
        if name == 'cairosvg':
            raise self.error
        return None


def _break_import(monkeypatch, error):
    monkeypatch.delitem(sys.modules, 'cairosvg', raising=False)
    monkeypatch.setattr(sys, 'meta_path', [_Broken(error), *sys.meta_path])


@pytest.fixture
def no_cairo(monkeypatch):
    error = OSError('no library called "cairo-2" was found')
    _break_import(monkeypatch, error)
    return error


@pytest.fixture
def config(tmp_path):
    """Une configuration minimale : (chemin du fichier, work_dir vide)."""
    work, dcs = tmp_path / 'work', tmp_path / 'dcs'
    work.mkdir()
    (dcs / 'Mods' / 'terrains').mkdir(parents=True)
    path = tmp_path / 'config.json'
    path.write_text(json.dumps({'work_dir': str(work), 'dcs_install': str(dcs)}), encoding='utf-8')
    return path, work


@pytest.mark.parametrize('platform', ['win32', 'linux'])
def test_load_cairosvg_says_what_to_install(monkeypatch, no_cairo, platform):
    monkeypatch.setattr(sys, 'platform', platform)
    with pytest.raises(export.CairoMissing) as info:
        export.load_cairosvg()
    assert str(info.value) == TEXTS[platform]
    assert info.value.__cause__ is no_cairo


def test_load_cairosvg_leaves_import_error(monkeypatch):
    error = ImportError("No module named 'cairosvg'")
    _break_import(monkeypatch, error)
    with pytest.raises(ImportError) as info:
        export.load_cairosvg()
    assert info.value is error


def test_load_cairosvg_returns_the_module():
    module = export.load_cairosvg()
    assert module.__name__ == 'cairosvg' and module is sys.modules['cairosvg']


def test_pictogram_and_guide_go_through_the_same_door(no_cairo):
    with pytest.raises(export.CairoMissing):
        marque.picture()
    with pytest.raises(export.CairoMissing):
        guide.render_pdf(['<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>'])


def _refused(capsys, code, work, out):
    printed = capsys.readouterr()
    assert code == 2
    assert printed.err == TEXTS['win32' if sys.platform == 'win32' else 'linux'] + '\n'
    assert 'Traceback' not in printed.out + printed.err
    assert not out.exists() and list(work.iterdir()) == []


@pytest.mark.parametrize('with_out', [True, False])
def test_build_chart_stops_before_the_analysis(monkeypatch, capsys, no_cairo, config, tmp_path, with_out):
    path, work = config
    calls = []
    monkeypatch.setattr(analysis, 'analyze', lambda *a, **k: calls.append(a))
    out = tmp_path / 'out'
    argv = ['build_chart.py', 'Syria', 'Konya', '--config', str(path)] + (['--out', str(out)] if with_out else [])
    _refused(capsys, build_chart.main(argv), work, out)
    assert calls == []


@pytest.mark.parametrize('with_out', [True, False])
def test_build_directory_stops_before_the_sites(monkeypatch, capsys, no_cairo, config, tmp_path, with_out):
    path, work = config
    calls = []
    monkeypatch.setattr(directory, 'list_sites', lambda *a, **k: calls.append(a))
    out = tmp_path / 'out'
    argv = ['build_directory.py', 'Syria', '--config', str(path)] + (['--out', str(out)] if with_out else [])
    _refused(capsys, build_directory.main(argv), work, out)
    assert calls == []


def test_unknown_theatre_is_still_said_first(capsys, no_cairo, config):
    with pytest.raises(dcsdata.DataError) as info:
        gamedata.game_theatre('Atlantis')
    assert build_chart.main(['build_chart.py', 'Atlantis', 'Konya', '--config', str(config[0])]) == 2
    assert capsys.readouterr().err == f'{info.value}\n'


def test_only_export_imports_cairosvg():
    found = set()
    for path in (ROOT / 'render').rglob('*.py'):
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ''] if isinstance(node, ast.ImportFrom) else []
            if any(n.split('.')[0] == 'cairosvg' for n in names):
                found.add(path.relative_to(ROOT / 'render').as_posix())
    assert found == {'export.py'}


def test_readme_has_the_section_the_message_points_to():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    title = 'Cairo and the fonts on Windows'
    assert re.search(f'^### {title}$', readme, re.M)
    anchor = re.sub(r'[^\w\- ]', '', title.lower()).replace(' ', '-')     # l'ancre que GitHub donne a un titre
    assert TEXTS['win32'].endswith('#' + anchor)
    assert len(list((ROOT / 'render' / 'fonts').glob('*.ttf'))) == 4


def test_readme_section_closes_rendering_charts():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    rendering = readme.split('\n## Rendering charts\n', 1)[1]
    after = rendering.split('\n### Cairo and the fonts on Windows\n', 1)[1]
    assert re.search(r'^##(?:#)? .*$', after, re.M).group() == '## Approach charts'
