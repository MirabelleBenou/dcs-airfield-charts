"""capture/f10tiles.py : l'option --attente-s (attente apres la stabilite, image tardive gardee, ecart mesure) et
f10capture.attendre_tenu. Aucun DCS, aucune attente reelle."""
import json
import math
import types

import pytest

from test_tuiles_capture import RECT, _zone, monde_capture   # noqa: F401
from test_tuiles_monde import args, cfg, f10capture, ft   # noqa: F401


class Pendule:
    """Horloge de f10capture : ne bouge que par sleep (aucune attente reelle)."""

    def __init__(self):
        self.t = 0.0

    def perf_counter(self):
        return self.t

    def sleep(self, s):
        self.t += s


@pytest.fixture
def banc(monde_capture, monkeypatch):
    """Rend (argv, appels, case_changee) : `appels` note les appels de attendre_tenu ; l'image tardive de la case
    `case_changee` (position x, z) est differente de la stable."""
    pendule = Pendule()
    monkeypatch.setattr(f10capture, 'time', types.SimpleNamespace(perf_counter=pendule.perf_counter, sleep=pendule.sleep))
    reel = f10capture.attendre_tenu
    appels = []
    cible = {}

    def faux(x, z, alt, duree_s):
        appels.append((x, z, alt, duree_s))
        img = reel(x, z, alt, duree_s)
        if cible.get('xz') == (x, z):
            img = img.copy()
            img[100:200, 100:300] = 255 - img[100:200, 100:300]
        return img
    monkeypatch.setattr(f10capture, 'attendre_tenu', faux)
    return args('capture', 'Syria', zoom=15, rectangle=RECT), appels, cible


def _lignes(z):
    return [json.loads(l) for l in (z.dossier / 'captures.jsonl').read_text(encoding='utf-8').splitlines()]


def test_attente_image_tardive_ecart_et_journal(banc, capsys, monkeypatch):
    argv, appels, cible = banc
    ecrites = []
    ecrire = ft._ecrire_image
    monkeypatch.setattr(ft, '_ecrire_image', lambda img, chemin, couche: (ecrites.append(img), ecrire(img, chemin, couche))[1])
    rendues = []
    reel = f10capture.attendre_tenu
    monkeypatch.setattr(f10capture, 'attendre_tenu', lambda *a: (rendues.append(reel(*a)), rendues[-1])[1])
    ft.main(args('plan', 'Syria', zoom=15, rectangle=RECT))
    z = _zone(argv)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    c0 = ft.T.ordre_serpentin(g['cases'])[2]
    cible['xz'] = (c0['x'], c0['z'])
    assert ft.executer(argv + ['--attente-s', '20']) == 0
    sortie = capsys.readouterr().out
    n = len(g['cases'])
    assert len(appels) == n and all(a[3] == 20.0 for a in appels)
    assert len(ecrites) == n and all((e == f10capture.crop(r)).all() for e, r in zip(ecrites, rendues))
    lignes = _lignes(z)
    assert len(lignes) == n and all(l['attente_s'] == 20.0 and 'diff_attente' in l for l in lignes)
    assert all(list(l)[-2:] == ['attente_s', 'diff_attente'] for l in lignes)
    for l in lignes:
        if (l['row'], l['col']) == (c0['row'], c0['col']):
            assert l['diff_attente'] > 0
            assert f'r{l["row"]}_c{l["col"]} attente 20 s : ecart {l["diff_attente"] * 100:.3f} %' in sortie
        else:
            assert l['diff_attente'] == 0
    ecarts = [l['diff_attente'] for l in lignes]
    pire = max(lignes, key=lambda l: l['diff_attente'])
    assert (f'attente : {n} case(s), ecart moyen {sum(ecarts) / n * 100:.3f} %, '
            f'maximal {max(ecarts) * 100:.3f} % (r{pire["row"]}_c{pire["col"]})') in sortie


def test_attendre_tenu_renvoie_la_camera(monde_capture, monkeypatch):
    dcs, _ = monde_capture
    pendule = Pendule()
    monkeypatch.setattr(f10capture, 'time', types.SimpleNamespace(perf_counter=pendule.perf_counter, sleep=pendule.sleep))
    avant = len(dcs.prises)
    for duree in (20.0, 7.0, 0.0):
        n0 = len(dcs.prises)
        img = f10capture.attendre_tenu(100.0, 200.0, 1500.0, duree)
        assert img.shape[1] == dcs.ecran[0]
        assert len(dcs.prises) - n0 >= max(1, math.ceil(duree / f10capture.KEEPALIVE_S))
        assert pendule.t >= 0
    assert len(dcs.prises) > avant


def test_sans_l_option_rien_ne_change(banc, capsys):
    argv, appels, _ = banc
    assert ft.executer(argv) == 0
    sortie = capsys.readouterr().out
    z = _zone(argv)
    assert appels == [] and 'attente' not in sortie
    assert all('attente_s' not in l and 'diff_attente' not in l for l in _lignes(z))
    assert ft.executer(argv + ['--attente-s', '0']) == 0
    assert appels == []


def test_attente_negative_refusee(banc, capsys):
    argv, appels, _ = banc
    z = _zone(argv)
    with pytest.raises(SystemExit) as e:
        ft.executer(argv + ['--attente-s', '-1'])
    assert e.value.code == 2 and appels == []
    assert not z.dossier.exists() or not list(z.dossier.iterdir())
