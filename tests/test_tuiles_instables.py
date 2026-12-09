"""capture/f10tiles.py : une case non stable est reprise une fois, aussitot, avec un plafond de 30 s ; si elle reste non stable,
deux images de l'ecran et un petit fichier sont gardes a cote de la passe (dossier `_instables`). Aucun DCS."""
import json

import numpy as np
import pytest

from test_tuiles_capture import RECT, _zone, monde_capture   # noqa: F401
from test_tuiles_monde import args, cfg, f10capture, ft   # noqa: F401

N_PRISES_AVANT_LES_CASES = 9        # decalage, controle du mode, decalage et etalonnage (6)
CASE = N_PRISES_AVANT_LES_CASES + 1  # la premiere case de la passe est le 10e appel de move_and_stabilize


@pytest.fixture
def banc(monde_capture, monkeypatch):
    """Rend (argv, appels, regler) : `regler(echecs)` rend non stables les appels de `echecs` (numeros a partir de 1) ;
    `appels` note les arguments de chaque appel."""
    monkeypatch.setattr(ft, 'DIAG_ECART_S', 0)
    reel = f10capture.move_and_stabilize
    appels = []
    echecs = set()

    def faux(x, z, alt, expect_change=True, **kw):
        appels.append({'x': x, 'z': z, **kw})
        img, delai, n, ok, cmd = reel(x, z, alt, expect_change, **kw)
        if len(appels) in echecs:
            return img, 10.0 if 'timeout_s' not in kw else 30.1, n, False, cmd
        return img, delai, n, ok, cmd
    monkeypatch.setattr(f10capture, 'move_and_stabilize', faux)

    def regler(nums):
        echecs.clear()
        echecs.update(nums)
    return args('capture', 'Syria', zoom=15, rectangle=RECT), appels, regler


def _lignes(z):
    return [json.loads(l) for l in (z.dossier / 'captures.jsonl').read_text(encoding='utf-8').splitlines()]


def test_non_stable_puis_stable_a_la_relance(banc, capsys):
    argv, appels, regler = banc
    regler({CASE})
    assert ft.executer(argv) == 0
    z = _zone(argv)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    n = len(g['cases'])
    sortie = capsys.readouterr().out
    assert f'COMPLET {n}/{n}' in sortie and 'NON STABLE' not in sortie
    c = ft.T.ordre_serpentin(g['cases'])[0]
    nom = f'r{c["row"]}_c{c["col"]}'
    assert f'{nom} non stable apres 10.0 s : relance (plafond 30 s)' in sortie
    assert f'{nom} stable a la relance apres ' in sortie
    assert (z.dossier / ft.T.nom_image('alt', c['row'], c['col'])).is_file()
    lignes = _lignes(z)
    assert len(lignes) == n
    avec = [l for l in lignes if 'relance' in l]
    assert len(avec) == 1 and avec[0]['relance'] is True and (avec[0]['row'], avec[0]['col']) == (c['row'], c['col'])
    assert list(avec[0])[-1] == 'relance'
    # la relance : la meme case, plafond de 30 s ; aucun autre appel n'a de plafond
    assert appels[CASE]['timeout_s'] == 30.0 and (appels[CASE]['x'], appels[CASE]['z']) == (appels[CASE - 1]['x'], appels[CASE - 1]['z'])
    assert sum('timeout_s' in a for a in appels) == 1
    assert not z.dossier.with_name(z.dossier.name + '_instables').exists()


def _images(rectangle):
    base = np.full((60, 80, 3), 90, dtype=np.uint8)
    b = base.copy()
    if rectangle:
        b[10:20, 30:50] = 200
    return base, b


@pytest.mark.parametrize('rectangle', [True, False])
def test_non_stable_aux_deux_prises_laisse_le_diagnostic(banc, monkeypatch, capsys, rectangle):
    argv, appels, regler = banc
    regler({CASE, CASE + 1})
    im1, im2 = _images(rectangle)
    etat = {'file': None}
    grab = f10capture.grab
    monkeypatch.setattr(f10capture, 'grab', lambda: etat['file'].pop(0) if etat['file'] else grab())
    lance = ft._diagnostic

    def diagnostic(*a):
        etat['file'] = [im1, im2]
        return lance(*a)
    monkeypatch.setattr(ft, '_diagnostic', diagnostic)
    assert ft.executer(argv) == 0
    z = _zone(argv)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    n = len(g['cases'])
    sortie = capsys.readouterr().out
    c = ft.T.ordre_serpentin(g['cases'])[0]
    nom = f'r{c["row"]}_c{c["col"]}'
    assert f'INCOMPLET {n - 1}/{n}' in sortie
    assert f'{nom} NON STABLE apres 30.1 s : image non enregistree (reprise a la prochaine execution)' in sortie
    d = z.dossier.with_name(z.dossier.name + '_instables')
    assert sorted(p.name for p in d.iterdir()) == [f'{nom}.json', f'{nom}_1.png', f'{nom}_2.png']
    assert f'diagnostic : {d / (nom + ".json")}' in sortie
    assert (f10capture.load_png(d / f'{nom}_1.png') == im1).all() and (f10capture.load_png(d / f'{nom}_2.png') == im2).all()
    j = json.loads((d / f'{nom}.json').read_text(encoding='utf-8'))
    assert list(j) == ['row', 'col', 'x', 'z', 'alt', 'couche', 'delai_premiere_s', 'delai_relance_s', 'ecart_s', 'diff_frac',
                       'pixels_changes', 'boite']
    assert (j['row'], j['col'], j['couche'], j['alt']) == (c['row'], c['col'], 'alt', g['commanded_alt_m'])
    assert (j['delai_premiere_s'], j['delai_relance_s'], j['ecart_s']) == (10.0, 30.1, 0)
    if rectangle:
        assert j['pixels_changes'] == 200 and j['boite'] == [30, 10, 49, 19]
        assert j['diff_frac'] == pytest.approx(200 / (60 * 80))
    else:
        assert j['pixels_changes'] == 0 and j['boite'] is None and j['diff_frac'] == 0.0
    assert not (z.dossier / ft.T.nom_image('alt', c['row'], c['col'])).exists()
    assert len(_lignes(z)) == n - 1
    # la reprise suivante (prise stable) complete la passe ; le dossier des instables reste tel quel
    avant = {p.name: p.read_bytes() for p in d.iterdir()}
    regler(set())
    assert ft.executer(argv) == 0
    assert f'COMPLET {n}/{n}' in capsys.readouterr().out
    assert {p.name: p.read_bytes() for p in d.iterdir()} == avant
    assert not any('relance' in l for l in _lignes(z))


def test_erreur_d_ecriture_du_diagnostic_ne_change_rien(banc, capsys):
    argv, appels, regler = banc
    regler({CASE, CASE + 1})
    z = _zone(argv)
    z.dossier.parent.mkdir(parents=True, exist_ok=True)
    z.dossier.with_name(z.dossier.name + '_instables').write_text('un fichier, pas un dossier', encoding='utf-8')
    assert ft.executer(argv) == 0
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    n = len(g['cases'])
    sortie = capsys.readouterr().out
    assert 'diagnostic impossible : ' in sortie and 'diagnostic : ' not in sortie
    assert 'NON STABLE' in sortie and f'INCOMPLET {n - 1}/{n}' in sortie       # la passe a continue jusqu'au bout
