"""Le controle du mode de la carte relit l'image avant de refuser : les textures du sol de la Sat peuvent tarder. Aucun DCS."""
import json

import pytest

from test_tuiles_capture import _calibrate_faux, _zone
from test_tuiles_monde import ECRAN_MOYEN, ECRAN_REEL, FauxDcs, Monde, args, cfg, f10capture, ft, T   # noqa: F401


def _passe_planifiee(couche='alt', theatre='Syria', rectangle='35.00,36.00,35.02,36.02'):
    z = ft.Zone(ft._parser().parse_args(ft._recoller_rectangle(args('plan', theatre, couche=couche, zoom=15, rectangle=rectangle)[1:])))
    return z, ft.assurer_grille(z)


def _installer(cfg, monkeypatch, reponses, ecran=ECRAN_MOYEN):
    """Faux DCS, attentes notees, `T.mode_de_image` remplace par la suite `reponses` (la derniere se repete) ; note les images lues."""
    cfg(ecran=ecran)
    dcs = FauxDcs(Monde('bruit'), ecran).installer(monkeypatch)
    toutes, attentes, lus = [], [], []              # toutes : tous les sleep ; attentes : ceux de CONTROLE_MODE_ATTENTE_S faits avant la derniere lecture
    monkeypatch.setattr(f10capture.time, 'sleep', toutes.append)

    def lire(img):
        lus.append(img)
        attentes[:] = [s for s in toutes if s == ft.CONTROLE_MODE_ATTENTE_S]
        return reponses[min(len(lus), len(reponses)) - 1]
    monkeypatch.setattr(T, 'mode_de_image', lire)
    return dcs, attentes, lus


def test_juste_a_la_premiere_lecture_rien_ne_change(cfg, monkeypatch):
    dcs, attentes, lus = _installer(cfg, monkeypatch, [('alt', 0.5, 100.0)])
    z, g = _passe_planifiee()
    cal = ft._etalonner(z, g)
    assert len(lus) == 1 and attentes == []
    assert not list((z.dossier / cal['folder']).glob('mode_lecture_*.png'))
    assert cal['mode_lectures'] == 1 and cal['mode_essais'] == [] and len(dcs.prises) == 9


def test_fausse_deux_fois_puis_juste(cfg, monkeypatch):
    dcs, attentes, lus = _installer(cfg, monkeypatch, [('sat', 0.4, 90.0), ('sat', 0.3, 95.0), ('alt', 0.5, 100.0)])
    journal = []
    monkeypatch.setattr(ft, '_log', lambda *a: journal.append(' '.join(str(x) for x in a)))
    z, g = _passe_planifiee()
    cal = ft._etalonner(z, g)
    d = z.dossier / cal['folder']
    assert len(lus) == 3 and attentes == [ft.CONTROLE_MODE_ATTENTE_S] * 2
    assert (lus[2] == f10capture.load_png(d / 'mode.png')).all()
    assert (lus[0] == f10capture.load_png(d / 'mode_lecture_1.png')).all()
    assert (lus[1] == f10capture.load_png(d / 'mode_lecture_2.png')).all()
    assert not (d / 'mode_lecture_3.png').exists()
    assert cal['mode_lectures'] == 3 and cal['mode'] == 'alt' and (cal['aplat'], cal['saturation']) == (0.5, 100.0)
    assert cal['mode_essais'] == [{'mode': 'sat', 'aplat': 0.4, 'saturation': 90.0, 'image': 'mode_lecture_1.png'},
                                  {'mode': 'sat', 'aplat': 0.3, 'saturation': 95.0, 'image': 'mode_lecture_2.png'}]
    assert len(dcs.prises) == 9                                                  # les relectures ne bougent pas la camera
    assert 'mode: reading 1/7: sat (flat share 0.400) instead of alt' in journal
    assert 'mode: reading 2/7: sat (flat share 0.300) instead of alt' in journal
    assert 'mode: alt at reading 3/7' in journal


def test_toujours_fausse_refuse_apres_toutes_les_lectures(cfg, monkeypatch):
    dcs, attentes, lus = _installer(cfg, monkeypatch, [('sat', 0.456, 160.8)])
    z, g = _passe_planifiee()
    with pytest.raises(f10capture.AskCdP) as e:
        ft._etalonner(z, g)
    L = ft.CONTROLE_MODE_LECTURES
    d = z.dossier / 'etalonnage_001'
    assert len(lus) == L == 7 and attentes == [ft.CONTROLE_MODE_ATTENTE_S] * (L - 1)
    assert str(e.value) == ('the F10 map is in sat mode (flat share 0.456, saturation 160.8) instead of alt (7 readings over 60 s): '
                            'select ALT at the top right of the F10 map; if it is already selected, turn off ReShade, colour filters, '
                            'sharpening and HDR; then run the command again (the tool never changes the mode); '
                            f'image {d / "mode.png"}, point HMed16')
    assert all((d / f'mode_lecture_{n}.png').is_file() for n in range(1, L)) and not (d / f'mode_lecture_{L}.png').exists()
    assert (d / 'mode.png').is_file() and len(dcs.prises) == 2


def test_par_la_commande_capture_un_mode_faux_puis_juste(cfg, monkeypatch):
    cfg(ecran=ECRAN_REEL)
    dcs = FauxDcs(Monde('alt'), ECRAN_REEL).installer(monkeypatch)
    monkeypatch.setattr(f10capture, 'calibrate', _calibrate_faux(dcs))
    reel = T.mode_de_image
    n = []
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('sat', 0.1, 50.0) if not n.append(1) and len(n) == 1 else reel(img))
    argv = args('capture', 'Syria', zoom=15, rectangle='35.0,36.0,35.02,36.04')
    assert ft.executer(argv + ['--duree-max-s=3']) == 0
    z = _zone(argv)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    assert g['calibrations'][0]['mode_lectures'] == 2 and g['calibrations'][0]['mode'] == 'alt'
