"""The map tile tool speaks English: no French in what it prints or writes, English names for commands and options beside
the French ones, `--help` without a configuration file, and a clear message when the DCS hook does not answer. No DCS."""
import argparse
import ast
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

from test_tuiles_monde import cfg, f10capture, ft   # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
FICHIERS = ('capture/f10tiles.py', 'capture/f10capture.py', 'capture/config.py', 'render/tiles.py')
# calls whose text is read by someone
APPELS = {'print', '_log', 'log', '_refus', '_fail', 'set_status', 'ask', 'question', 'input', 'append', 'SystemExit'}
FRANCAIS = set('''
le la les des du une et au aux avec sans pour par dans sur sous est sont etre sera ne pas plus ni ou que qui ce cette ces
aucun aucune deux fois puis deja autre apres avant entre chez dont meme memes
arret refus refuser refusee attendu attendue lue essai essais echec echecs remise remises fenetre ecran premier plan lieu
couvre poser cle prise prises dossier introuvable illisible invalide manquante vide doit doivent nombre nombres entier entiers
entiere entierement largeur hauteur gauche haut fichier chemin modele voir
passe couche emprise etalonnage aplat tuile tuiles tuiler aerodrome aerodromes crochet muet retouche retoucher
image_non stable_non colonnes lignes ligne pas_de empreinte commandee vraie prevue prevu moyen moyenne ecart maximal maximale
mesure mesures deplacement coin pics orientation alignement releve
place disque libre insuffisante efface carte lecture lectures relancer verifier change jamais disponible
termine faites sautees entrees entree capturer faire helistations bases grille etalonnage_de reste
selectionner entree_puis connu inconnu
differe differents zooms_cibles cibles niveau niveaux depasse reunie reunies donnee manifeste lisible parts_du octets taille
trop grande cote maximal_de retenue retenues lue_s ecrite ecrites sous phase blocs reduction codage temps coeur
absente absentes ignoree traiter differente
attente relance enregistree reprise prochaine execution diagnostic_impossible echelle altitude_commandee images_de
'''.split()) - {'plan', 'altitude', 'orientation', 'phase', 'reduction', 'plus', 'image', 'change'}


def _textes(noeud):
    """Les chaines ecrites dans l'expression `noeud` (les morceaux fixes d'une f-chaine, sans les expressions)."""
    if isinstance(noeud, ast.Constant):
        return [noeud.value] if isinstance(noeud.value, str) else []
    if isinstance(noeud, ast.JoinedStr):
        return [''.join(v.value if isinstance(v, ast.Constant) else ' ' for v in noeud.values)]
    if isinstance(noeud, ast.Dict):
        return [t for v in noeud.values for t in _textes(v)]
    if isinstance(noeud, ast.FormattedValue):
        return []
    if isinstance(noeud, (ast.Subscript, ast.Attribute)):
        return []                       # c['row'] : une cle de donnee, pas un texte
    if isinstance(noeud, ast.Call) and not (isinstance(noeud.func, ast.Attribute) and noeud.func.attr == 'join'):
        return []                       # man.get("layer") : une cle de donnee ; les appels vises sont lus a leur tour
    return [t for f in ast.iter_child_nodes(noeud) for t in _textes(f)]


def textes_affiches(chemin):
    arbre = ast.parse((ROOT / chemin).read_text(encoding='utf-8'))
    out = []
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call):
            nom = getattr(n.func, 'id', getattr(n.func, 'attr', None))
            if nom in APPELS:
                out += [(n.lineno, t) for a in n.args for t in _textes(a)]
            out += [(n.lineno, t) for k in n.keywords if k.arg in ('help', 'metavar', 'description') for t in _textes(k.value)]
        elif isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call):
            out += [(n.lineno, t) for a in n.exc.args for t in _textes(a)]
        elif isinstance(n, ast.Assign) and any(getattr(c, 'id', None) in ('msg', 'hint', 'SILENCE_CROCHET') for c in n.targets):
            out += [(n.lineno, t) for t in _textes(n.value)]
        elif isinstance(n, ast.FunctionDef) and n.name == 'manifeste_refuse':
            out += [(r.lineno, t) for r in ast.walk(n) if isinstance(r, ast.Return) and r.value for t in _textes(r.value)]
    if chemin.endswith(('f10tiles.py', 'f10capture.py')):
        out.append((1, ast.get_docstring(arbre)))
    return out


def mots_francais(texte):
    """Les lettres accentuees et les mots francais de `texte`, hors noms de fichiers, de dossiers et de cles."""
    accents = [c for c in texte if unicodedata.category(c).startswith('L') and ord(c) > 127]
    sans_noms = re.sub(r'[\w<>-]*(?:_[\w<>-]*)+|[\w<>-]+\.(?:json|txt|lua|geojson)|[<}-]aerodromes|etalonnage_|[/.]tuiles\b', ' ', texte)
    return accents + [m for m in re.findall(r'[A-Za-z]+', sans_noms) if m.lower() in FRANCAIS]


@pytest.mark.parametrize('chemin', FICHIERS)
def test_aucun_texte_affiche_en_francais(chemin):
    textes = textes_affiches(chemin)
    assert len(textes) > 5
    fautes = [(ligne, mots_francais(t), t) for ligne, t in textes if mots_francais(t)]
    assert not fautes, '\n'.join(f'{chemin}:{ligne} {mots} {t!r}' for ligne, mots, t in fautes)


# ------------------------------------------------------------------ les noms anglais

ZONE_FR = ['--couche', 'alt', '--zoom', '15', '--emprise', 'e.geojson', '--nom', 'n']
ZONE_EN = ['--layer', 'alt', '--zoom', '15', '--extent', 'e.geojson', '--name', 'n']
RECT = ['--couche', 'sat', '--zoom', '13', '--rectangle', '-3,1,2,4'], ['--layer', 'sat', '--zoom', '13', '--rectangle', '-3,1,2,4']
PAIRES = [
    (['plan', 'Syria', *ZONE_FR], ['plan', 'Syria', *ZONE_EN]),
    (['plan', 'Syria', *RECT[0]], ['plan', 'Syria', *RECT[1]]),
    (['capture', 'Syria', *ZONE_FR, '--duree-max-s', '60', '--attente-s', '4'],
     ['capture', 'Syria', *ZONE_EN, '--max-duration-s', '60', '--wait-s', '4']),
    (['tuiler', 'Syria', *ZONE_FR, '--zoom-min', '9', '--processus', '2'],
     ['tile', 'Syria', *ZONE_EN, '--min-zoom', '9', '--processes', '2']),
    (['pack', 'Syria', *ZONE_FR, '--format', 'png'], ['pack', 'Syria', *ZONE_EN, '--format', 'png']),
    (['aerodromes', 'Syria', 'Konya', 'Adana'], ['airfields', 'Syria', 'Konya', 'Adana']),
    (['zones-aerodromes', 'Syria', 'Konya', '--sortie', 's.geojson'], ['airfield-zones', 'Syria', 'Konya', '--output', 's.geojson']),
    (['land-zones', 'Syria', '--pass', 'a', '--output', 's.geojson'], ['land-zones', 'Syria', '--pass', 'a', '--output', 's.geojson']),
    (['town-zones', 'Syria', '--pass', 'a', '--min-km2', '2', '--output', 's.geojson'],
     ['town-zones', 'Syria', '--pass', 'a', '--min-km2', '2', '--output', 's.geojson']),
    (['couche', 'Syria', '--couche', 'sat', '--edition', '20300101', '--passes', 'a', 'b+c'],
     ['layer', 'Syria', '--layer', 'sat', '--edition', '20300101', '--passes', 'a', 'b+c']),
    (['pmtiles', 'Syria', '--couche', 'alt', '--passes', 'a', 'b', '--format', 'png', '--output', 'f.pmtiles',
      '--processes', '2'],
     ['pmtiles', 'Syria', '--layer', 'alt', '--passes', 'a', 'b', '--format', 'png', '--output', 'f.pmtiles',
      '--processes', '2']),
    (['retoucher', 'Syria', '--couche', 'alt', '--base', 'a', '--retouche', 'b', '--zoom-min', '9'],
     ['patch', 'Syria', '--layer', 'alt', '--base', 'a', '--patch', 'b', '--min-zoom', '9']),
]


@pytest.mark.parametrize('fr,en', PAIRES, ids=[' '.join(p[1][:1]) for p in PAIRES])
def test_noms_francais_et_anglais_meme_analyse(fr, en):
    a, b = ft.analyser(fr), ft.analyser(en)
    assert vars(a) == vars(b)
    assert a.commande == fr[0]


def _sous_commandes():
    return next(a for a in ft._parser()._actions if isinstance(a, argparse._SubParsersAction))


def test_chaque_commande_et_option_a_ses_noms_et_son_aide():
    sub = _sous_commandes()
    assert all(c.help for c in sub._choices_actions)
    utilises = {m for fr, en in PAIRES for m in fr + en}
    assert set(sub.choices) <= utilises
    for sp in sub.choices.values():
        for action in sp._actions:
            assert action.help, action
            if action.dest != 'help':
                assert set(action.option_strings) <= utilises, action


def test_plan_par_les_deux_noms_meme_grille(cfg, capsys):
    cfg()
    grilles = []
    for argv in (['plan', 'Syria', '--couche', 'alt', '--zoom', '15', '--rectangle', '35.00,36.00,35.03,36.06', '--nom', 'z'],
                 ['plan', 'Syria', '--layer', 'alt', '--zoom', '15', '--rectangle', '35.00,36.00,35.03,36.06', '--name', 'z']):
        chemin = f10capture.CFG.work_dir / 'tuiles_brut' / 'alt-syria-z15-z' / 'grille.json'
        assert not chemin.exists()
        assert ft.main(['f10tiles.py', *argv]) == 0
        grilles.append(chemin.read_bytes())
        chemin.unlink()
    assert grilles[0] == grilles[1]


# ------------------------------------------------------------------ --help sans configuration

@pytest.mark.parametrize('commande', [None, *_sous_commandes().choices])
def test_aide_sans_configuration(commande, tmp_path):
    env = dict(os.environ, DCS_CHARTS_CONFIG=str(tmp_path / 'absent.json'))
    argv = [sys.executable, '-B', str(ROOT / 'capture' / 'f10tiles.py'), *([commande] if commande else []), '--help']
    r = subprocess.run(argv, capture_output=True, text=True, env=env, cwd=tmp_path)
    assert r.returncode == 0 and r.stdout.startswith('usage: f10tiles.py') and r.stderr == ''


# ------------------------------------------------------------------ le crochet muet

SILENCE = ('DCS does not answer on 127.0.0.1:47123: start a mission, and check that Export.lua loads ChartsCaptureHook.lua '
           '(see the installation steps)')


@pytest.mark.parametrize('erreur,console,question', [
    (ConnectionRefusedError(10061, 'refused'), SILENCE, SILENCE),
    (TimeoutError('timed out'), SILENCE, SILENCE),
    (PermissionError(13, 'denied'), '[Errno 13] denied', 'PermissionError: [Errno 13] denied'),
], ids=['refused', 'timeout', 'other'])
def test_crochet_muet(cfg, monkeypatch, capsys, erreur, console, question):
    cfg()

    def panne(argv):
        raise erreur
    monkeypatch.setattr(ft, 'main', panne)
    monkeypatch.setattr(f10capture, 'hook_release', lambda: None)
    assert ft.executer(['f10tiles.py']) == 3
    assert capsys.readouterr().out == f'STOPPED: {console}\n'
    assert (f10capture.CFG.work_dir / 'sync' / 'QUESTION.txt').read_text(encoding='utf-8') == question + '\n'
    assert (f10capture.CFG.work_dir / 'sync' / 'STATUS.txt').read_text(encoding='utf-8').endswith('| QUESTION\n')


def test_crochet_muet_de_f10capture(tmp_path):
    """Le bloc __main__ de f10capture.py (faux ctypes hors Windows), avec une connexion refusee levee pendant la commande."""
    (tmp_path / 'dcs' / 'Mods' / 'terrains' / 'Syria' / 'AirfieldsTaxiways').mkdir(parents=True)
    conf = tmp_path / 'config.json'
    conf.write_text(json.dumps({'work_dir': str(tmp_path / 'work'), 'dcs_install': str(tmp_path / 'dcs')}), encoding='utf-8')
    script = tmp_path / 'lance.py'
    script.write_text(
        'import ctypes, pathlib, runpy, sys\n'
        'from unittest import mock\n'
        'if not hasattr(ctypes, "windll"):\n'
        '    ctypes.windll = mock.MagicMock()\n'
        'def refuse(*a, **k):\n'
        '    raise ConnectionRefusedError(10061, "refused")\n'
        'pathlib.Path.glob = refuse\n'
        'sys.argv = [sys.argv[1], "index", "Syria", "--config", sys.argv[2]]\n'
        'runpy.run_path(sys.argv[0], run_name="__main__")\n', encoding='utf-8')
    r = subprocess.run([sys.executable, '-B', str(script), str(ROOT / 'capture' / 'f10capture.py'), str(conf)],
                       capture_output=True, text=True)
    assert (r.returncode, r.stdout) == (3, f'STOPPED: {SILENCE}\n'), r.stderr
    assert (tmp_path / 'work' / 'sync' / 'QUESTION.txt').read_text(encoding='utf-8') == SILENCE + '\n'
