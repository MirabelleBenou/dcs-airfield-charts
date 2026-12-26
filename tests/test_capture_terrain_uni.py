"""Capture d'un aerodrome entoure de sol uni (capture/f10capture.py) : d'une vue unie a la suivante, rien ne change a l'ecran.

Le vrai `_move_and_stabilize` tourne avec une camera (`hook_xz`), une photo d'ecran (`grab`) et une horloge factices :
aucune attente reelle."""
import json
import struct
import types

import numpy as np
import pytest

import f10tiles
from render import f10import

UNI = np.full((60, 80, 3), 150, np.uint8)
PAS_IMAGE_S = 0.05
X0, Z0 = 343000.0, -283000.0


@pytest.fixture(scope='module')
def f10():
    return f10import.load()


def _texture(graine):
    return np.random.default_rng(graine).integers(0, 255, UNI.shape, np.uint8)


class Monde:
    """`vue(x, z, depuis_s, n)` : l'image a l'ecran, `depuis_s` secondes apres la derniere commande, a la n-ieme photo."""

    def __init__(self):
        self.t, self.t_cmd, self.photos, self.pos, self.avant = 0.0, 0.0, 0, None, UNI
        self.vue = lambda x, z, depuis_s, n: UNI

    def perf_counter(self):
        return self.t

    def sleep(self, s):
        self.t += s

    def hook_xz(self, x, z, alt):
        if (x, z) != self.pos:
            if self.pos is not None:
                self.avant = self.vue(*self.pos, float('inf'), self.photos)
            self.pos, self.t_cmd = (x, z), self.t
        return x, z, alt

    def grab(self):
        self.t += PAS_IMAGE_S
        self.photos += 1
        if self.pos is None:
            return self.avant
        return self.vue(*self.pos, self.t - self.t_cmd, self.photos)


@pytest.fixture
def monde(f10, tmp_path, monkeypatch):
    m = Monde()
    d = tmp_path / 'terrains' / 'Fake' / 'AirfieldsTaxiways'
    d.mkdir(parents=True)

    def rn4(n):       # 100 points : helistation (sans etalonnage) ; 400 : aerodrome
        pts = []
        for i in range(n):
            pts += [X0 + i * 3.0, 1038.5 + (i % 3) * 0.1, Z0 + i * 2.0]
        (d / 'Zeta.rn4').write_bytes(struct.pack('<' + 'd' * len(pts), *pts))

    for nom, valeur in (('CFG', types.SimpleNamespace(terrains=tmp_path / 'terrains', work_dir=tmp_path / 'work')),
                        ('time', types.SimpleNamespace(perf_counter=m.perf_counter, sleep=m.sleep)),
                        ('grab', m.grab), ('hook_xz', m.hook_xz), ('crop', lambda img: img),
                        ('usable_px', lambda: (1000, 700)), ('screen_size', lambda: (1090, 736)),
                        ('build_mosaic', lambda tiles, fw, fh, odir, mpp: (10, 10, 0.0, 0.0)),
                        ('set_status', lambda s: None), ('ensure_dcs_front', lambda *a: None),
                        ('dcs_in_front', lambda: True), ('_last', None), ('_last_send', 0.0)):
        monkeypatch.setattr(f10, nom, valeur)
    m.rn4, m.sortie = rn4, tmp_path / 'work' / 'out' / 'fake' / 'Zeta'
    return m


def _lire(monde, nom):
    return json.loads((monde.sortie / nom).read_text(encoding='utf-8'))


def test_neighbouring_plain_views_are_kept_after_the_calm_delay(f10, monde):
    monde.rn4(100)
    seuil = X0 + 150.0                              # au nord : sol uni ; au sud : du relief
    monde.vue = lambda x, z, depuis_s, n: UNI if x > seuil else _texture(int(abs(x) + 7 * abs(z)))
    bj = f10.capture_base('Fake', 'Zeta', strict=True)
    tiles = _lire(monde, 'tiles.json')
    unies = [t for t in tiles if t['x'] > seuil]
    assert len(unies) >= 2 and len(unies) < len(tiles) == bj['n_captures']
    assert all((monde.sortie / 'tiles' / f"{t['tile']}.png").is_file() for t in tiles)
    assert all(t['stable'] and 3.0 <= t['stabilization_s'] <= 3.5 for t in unies)
    assert all(t['stable'] and t['stabilization_s'] < 1.0 for t in tiles if t['x'] <= seuil)


def test_calibration_on_plain_corners_falls_back_on_the_predicted_scale(f10, monde):
    monde.rn4(400)
    bj = f10.capture_base('Fake', 'Zeta', strict=True)
    assert bj['calibrated'] is False and bj['calib_fallback'].startswith('no shift measured')
    assert bj['m_per_px'] == bj['m_per_px_predicted']
    assert len(list((monde.sortie / 'tiles').glob('*.png'))) == bj['n_captures'] > 1
    assert bj['n_not_stable'] == 0


def _ecran_sans_repos(monde):
    monde.rn4(100)
    monde.vue = lambda x, z, depuis_s, n: _texture(n)


def test_ever_changing_screen_fails_the_entry(f10, monde):
    _ecran_sans_repos(monde)
    with pytest.raises(f10.EntryFailure, match=r'image r0_c0 not stable after 10\.\d s \(limit 10 s\)'):
        f10.capture_base('Fake', 'Zeta', strict=True)


def test_ever_changing_screen_is_reported_not_stable(f10, monde, capsys):
    _ecran_sans_repos(monde)
    bj = f10.capture_base('Fake', 'Zeta')
    assert bj['n_not_stable'] == bj['n_captures']
    assert 'NOT STABLE' in capsys.readouterr().out
    assert all(10.0 <= t['stabilization_s'] <= 10.5 for t in _lire(monde, 'tiles.json'))


def test_change_arriving_after_2_5_s_is_waited_for(f10, monde):
    monde.rn4(100)
    monde.vue = lambda x, z, depuis_s, n: monde.avant if depuis_s < 2.5 else _texture(int(abs(x) + 7 * abs(z)))
    f10.capture_base('Fake', 'Zeta', strict=True)
    tiles = _lire(monde, 'tiles.json')
    assert all(t['stable'] and 2.5 < t['stabilization_s'] < 3.0 for t in tiles)
    from PIL import Image
    assert np.array_equal(np.asarray(Image.open(monde.sortie / 'tiles' / 'r0_c0.png')),
                          _texture(int(abs(tiles[0]['x']) + 7 * abs(tiles[0]['z']))))


def test_both_tools_share_the_calm_delay(f10):
    assert f10tiles.CALME_S == f10.CALME_S == 3.0
