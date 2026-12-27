"""`f10tiles.py town-zones`: the towns of a pass of zoom 13 or more, written as the extent of a zoom 16 pass. Passes written
by the test, no DCS."""
import json

import numpy as np
import pytest

from test_tuiles_monde import cfg, f10capture, ft, T   # noqa: F401  (cfg: fixture)
from test_tuiles_retouche import _ecrire_passe, _uni

Z = 13
X0, Y0 = 5000, 3200                                    # north-west tile of the test passes
ORANGES = [(240, 166, 68), (255, 185, 93), (198, 131, 0), (217, 156, 70)]
AUTRES = [(35, 130, 138), (57, 87, 45), (235, 214, 147), (143, 99, 38)]
VILLE = ORANGES[0]
FOND = AUTRES[1]


def _tuile(*rectangles, couleur=VILLE):
    """A forest tile; `rectangles`: (row0, row1, column0, column1) of town pixels, upper bounds excluded."""
    t = _uni(*FOND)
    for r0, r1, c0, c1 in rectangles:
        t[r0:r1, c0:c1] = (*couleur, 255)
    return t


def _grille(nx, ny, special=None):
    special = special or {}
    return {(x, y): special.get((x, y), _tuile()) for x in range(nx) for y in range(ny)}


@pytest.fixture
def passe(cfg):
    cfg()

    def ecrire(tuiles, zone='wide', zoom=Z, **kw):
        kw.setdefault('limite', T.TAILLE_PART_DEFAUT)
        return _ecrire_passe(f10capture.CFG.work_dir, 'alt', zone,
                             {(zoom, X0 + x, Y0 + y): t for (x, y), t in tuiles.items()}, zoom=zoom, **kw)
    return ecrire


def _lancer(*extra, zone='wide'):
    return ft.main(['f10tiles.py', 'town-zones', 'Syria', '--pass', zone, *extra])


def _sortie():
    return f10capture.CFG.work_dir / 'out' / 'tuiles' / 'town-zones-syria.geojson'


def _verifier_tuiles(chemin, blocs):
    """The file, read back as an extent, gives exactly the blocks (zoom 14, counted from the pass corner) and their children."""
    emprise, _ = T.charger_emprise(chemin)
    for niveau in (14, 15, 16):
        f = 2 ** (niveau - 14)
        attendu = {((2 * X0 + x) * f + i, (2 * Y0 + y) * f + j) for x, y in blocs for i in range(f) for j in range(f)}
        assert {(int(x), int(y)) for x, y in T.tuiles_de_emprise(emprise, niveau)} == attendu, niveau


def _villes(cases, min_km2=1e-9):
    """T.villes on built cells given as (cx, cy, pixels), counted from the pass corner."""
    cx, cy, px = zip(*cases)
    return T.villes([X0 * 32 + v for v in cx], [Y0 * 32 + v for v in cy], px, min_km2, Z)


# ------------------------------------------------------------------ the pure part

@pytest.mark.parametrize('couleur', ORANGES)
def test_famille(couleur):
    assert T.famille_ville(_uni(*couleur)).all()


@pytest.mark.parametrize('rgba', [(*c, 255) for c in AUTRES] + [(*VILLE, 0)])
def test_hors_famille(rgba):
    assert not T.famille_ville(_uni(*rgba)).any()


@pytest.mark.parametrize('a,b,attendue', [
    ((10, ORANGES[0]), (11, ORANGES[1]), ORANGES[1]),
    ((11, ORANGES[0]), (10, ORANGES[1]), ORANGES[0]),
    ((10, ORANGES[1]), (10, ORANGES[0]), ORANGES[0]),            # tie: the smallest
    ((10, (240, 166, 69)), (10, (240, 166, 68)), (240, 166, 68)),
])
def test_couleur_la_plus_frequente(a, b, attendue):
    t = _uni(*FOND)
    t[0, :a[0]] = (*a[1], 255)
    t[1, :b[0]] = (*b[1], 255)
    codes, nombres = T.couleurs_famille(t)
    assert T.couleur_des_villes(dict(zip(codes.tolist(), nombres.tolist()))) == attendue


def test_aucune_couleur():
    assert T.couleur_des_villes({}) is None


def test_tolerance_du_bati():
    r, g, b = VILLE
    for couleur, bati in (((r - 14, g + 14, b - 20), True), ((r + 14, g - 14, b + 20), True),
                          ((r - 15, g, b), False), ((r, g + 15, b), False), ((r, g, b + 21), False)):
        assert bool(T.cases_ville(_uni(*couleur), VILLE).any()) is bati, couleur
    assert not T.cases_ville(_uni(*VILLE, a=0), VILLE).any()


def test_seuil_de_huit_pixels():
    assert not T.cases_ville(_tuile((16, 17, 24, 31)), VILLE).any()
    cases = T.cases_ville(_tuile((16, 17, 24, 32)), VILLE)
    assert [tuple(v) for v in np.argwhere(cases)] == [(2, 3)] and cases[2, 3] == 8


@pytest.mark.parametrize('ecart,n', [(0, 1), (2, 1), (3, 2)])
def test_cases_vides_entre_deux_cases_a_travers_un_bord_de_tuile(ecart, n):
    assert _villes([(31, 5, 64), (32 + ecart, 5, 64)])[1] == n


def test_surface_au_seuil():
    """Two towns 1 pixel apart in size, the threshold between them."""
    cy = 5
    lat, _ = T.latlon_de_monde_px(0, (Y0 * 32 + cy + 0.5) * 8, Z)
    m2 = (156543.033928 / 2 ** Z * np.cos(np.radians(lat))) ** 2
    grande = [(x, cy, 64) for x in range(65)] + [(65, cy, 9)]
    petite = [(x, cy, 64) for x in range(100, 165)] + [(165, cy, 8)]
    a, b = ((65 * 64 + px) * m2 / 1e6 for px in (9, 8))
    etendues, n, gardes, total = _villes(grande + petite, (a + b) / 2)
    assert n == 1 and gardes == pytest.approx(a) and total == pytest.approx(a + b)
    assert etendues[:, 0].max() == X0 * 32 + 66
    assert _villes(grande + petite, b * 0.999)[1] == 2
    assert _villes(grande + petite, a * 1.001)[1] == 0


ANNEAU = {(x, y) for x in range(8) for y in range(5)}


@pytest.mark.parametrize('trou,rempli', [
    ({(2, 2)}, True),
    ({(2, 2), (3, 2)}, True),
    ({(2, 2), (2, 3)}, True),
    ({(2, 2), (3, 2), (4, 2)}, False),
    ({(0, 2)}, False),                                   # open to the outside
])
def test_trous(trou, rempli):
    presentes = {(x, y) for x in range(4) for y in range(3)}
    assert T.boucher_trous(ANNEAU - trou, presentes) == (ANNEAU if rempli else ANNEAU - trou)


def test_trou_hors_de_la_passe():
    presentes = {(x, y) for x in range(4) for y in range(3)} - {(1, 1)}
    for trou in ({(2, 2)}, {(2, 2), (1, 2)}):
        assert T.boucher_trous(ANNEAU - trou, presentes) == ANNEAU - trou


# ------------------------------------------------------------------ the command

PETITE = (16, 112, 16, 112)                             # 144 cells, about 2.2 km2, inside the north-west zoom 14 tile
MOYENNE = (16, 80, 16, 80)                              # 64 cells, about 0.98 km2


def test_fichier_ecrit_et_tuiles_exactes(passe, capsys):
    # one town in (1, 1), one across the border of (3, 1) and (4, 1), and a small one in (6, 2)
    passe(_grille(8, 4, {(1, 1): _tuile(PETITE), (3, 1): _tuile((16, 112, 208, 256)), (4, 1): _tuile((16, 112, 0, 48)),
                         (6, 2): _tuile((160, 200, 160, 200))}))
    assert _lancer() == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith('town colour 240,166,68: 2 towns of 1 km2 or more (')
    assert out[1] == f'2 zones written to {_sortie()}' and len(out) == 2
    doc = json.loads(_sortie().read_text(encoding='utf-8'))
    assert doc['type'] == 'FeatureCollection'
    assert [f['properties'] for f in doc['features']] == [{'nom': 'towns 1'}, {'nom': 'towns 2'}]
    o, s, e, n = T.boite_rectangle(14, 2 * X0 + 2, 2 * Y0 + 2, 2 * X0 + 2, 2 * Y0 + 2)
    assert doc['features'][0]['geometry'] == {'type': 'Polygon', 'coordinates': [[[o, s], [e, s], [e, n], [o, n], [o, s]]]}
    _verifier_tuiles(_sortie(), {(2, 2), (7, 2), (8, 2)})


def test_trou_rempli_dans_le_fichier(passe):
    """Buildings everywhere but around one zoom 14 tile (the north-west one of (1, 1)), which no cell reaches."""
    tuiles = {(x, y): _tuile((0, 256, 0, 256)) for x in range(3) for y in range(3)}
    for xy, lignes, colonnes in (((1, 1), slice(0, 136), slice(0, 136)), ((0, 1), slice(0, 136), slice(248, 256)),
                                 ((1, 0), slice(248, 256), slice(0, 136)), ((0, 0), slice(248, 256), slice(248, 256))):
        tuiles[xy][lignes, colonnes] = (*FOND, 255)
    passe(tuiles)
    assert _lancer() == 0
    _verifier_tuiles(_sortie(), {(x, y) for x in range(6) for y in range(6)})


def test_min_km2_change_le_resultat_et_part_du_bati(passe, capsys):
    passe(_grille(5, 1, {(0, 0): _tuile(PETITE), (3, 0): _tuile(MOYENNE)}))
    assert _lancer() == 0
    assert '1 towns of 1 km2 or more (69% of the built-up area)' in capsys.readouterr().out
    _verifier_tuiles(_sortie(), {(0, 0)})
    assert _lancer('--min-km2', '0.5') == 0
    assert '2 towns of 0.5 km2 or more (100% of the built-up area)' in capsys.readouterr().out
    _verifier_tuiles(_sortie(), {(0, 0), (6, 0)})


def test_plusieurs_parts(passe):
    tuiles = _grille(6, 3, {(0, 0): _tuile(PETITE), (5, 2): _tuile(PETITE)})
    out = passe(tuiles, limite=10240)
    assert len(json.loads((out / 'alt-syria-wide.json').read_text(encoding='utf-8'))['parts']) >= 2
    assert _lancer() == 0
    _verifier_tuiles(_sortie(), {(0, 0), (10, 4)})


def test_option_output(passe, tmp_path, capsys):
    passe(_grille(2, 1, {(0, 0): _tuile(PETITE)}))
    chemin = tmp_path / 'sub' / 'towns.geojson'
    assert _lancer('--output', str(chemin)) == 0
    assert chemin.is_file() and not _sortie().exists()
    assert capsys.readouterr().out.endswith(f'1 zones written to {chemin}\n')


def _refuse(capsys, *extra, zone='wide'):
    with pytest.raises(SystemExit) as e:
        _lancer(*extra, zone=zone)
    assert e.value.code == 2
    sortie = capsys.readouterr()
    assert sortie.out == '' and not _sortie().exists()
    return sortie.err


AUCUNE = ('ERROR: pass wide: no town of {} km2 or more found. Some maps do not draw their towns in orange (the Mariana '
          'Islands): choose the areas yourself\n')


@pytest.mark.parametrize('tuile', [_tuile(), _tuile((0, 1, 0, 7)), _tuile(MOYENNE)],
                         ids=['no orange', 'no built cell', 'too small'])
def test_aucune_ville(passe, capsys, tuile):
    passe(_grille(2, 1, {(0, 0): tuile}))
    assert _refuse(capsys) == AUCUNE.format('1')
    assert _refuse(capsys, '--min-km2', '2.50') == AUCUNE.format('2.5')


@pytest.mark.parametrize('valeur', ['0', '-1', 'nan', 'inf'])
def test_min_km2_refuse_avant_toute_lecture(cfg, capsys, valeur):
    cfg()                                                # no pass at all
    assert _refuse(capsys, '--min-km2', valeur) == 'ERROR: --min-km2: a number above 0 is expected\n'


def test_passe_fine_comme_la_passe_13(passe, capsys):
    """A zoom 15 pass in two parts: only its zoom 13 tiles count, not the other towns of zooms 15, 14 and 12."""
    base = _grille(6, 2, {(0, 0): _tuile(PETITE), (5, 1): _tuile(PETITE)})
    passe(base)
    assert _lancer() == 0
    attendu, ligne = _sortie().read_bytes(), capsys.readouterr().out.splitlines()[0]
    _sortie().unlink()
    autre = _tuile((0, 256, 0, 256), couleur=ORANGES[1])
    tuiles = {(z, X0 + x, Y0 + y): t if z == Z else autre for z in (15, 14, Z, 12) for (x, y), t in base.items()}
    out = _ecrire_passe(f10capture.CFG.work_dir, 'alt', 'fine', tuiles, zoom=15, limite=40960,
                        ordre=lambda t: (t[1], t[2], t[0]))        # zoom 13 tiles in both parts
    assert len(json.loads((out / 'alt-syria-fine.json').read_text(encoding='utf-8'))['parts']) == 2
    assert _lancer(zone='fine') == 0
    assert _sortie().read_bytes() == attendu and capsys.readouterr().out.splitlines()[0] == ligne


def test_mauvais_zoom(passe, capsys):
    passe(_grille(2, 1, {(0, 0): _tuile(PETITE)}), zoom=12)
    assert _refuse(capsys) == 'ERROR: pass wide: its target zoom is 12, but 13 or more is expected\n'


@pytest.mark.parametrize('zoom', [14, 15])
def test_passe_fine_sans_zoom_13(passe, capsys, zoom):
    passe(_grille(2, 1, {(0, 0): _tuile(PETITE)}), zoom=zoom)
    assert _refuse(capsys) == ('ERROR: pass wide: it has no tiles of zoom 13: make its tiles again with --min-zoom 13 or '
                               'lower\n')


def test_refus_de_la_passe(passe, capsys):
    assert _refuse(capsys).startswith('ERROR: pass wide: the manifest (pass) ')
    assert _refuse(capsys, zone='a/b') == "ERROR: zone 'a/b': only letters, digits, _ and - are allowed\n"
    out = passe(_grille(2, 1), theatre='caucasus')
    assert _refuse(capsys) == ("ERROR: pass wide: the manifest is for layer 'alt' of theatre 'caucasus' "
                               "(expected 'alt', 'syria')\n")
    passe(_grille(2, 1))
    next(out.glob('alt-syria-wide_z13_*.tar')).unlink()
    assert 'ERROR: pass wide: part alt-syria-wide_z13_001.tar is missing' in _refuse(capsys)


# ------------------------------------------------------------------ plain areas of the town colour

PLEIN = _tuile((0, 256, 0, 256))
TOWN = _tuile((16, 144, 16, 144))                       # 256 cells, more pixels than the edges of the plain area
LEFT_OUT = ('left out: 1 plain area(s) of the town colour, too large and too even to be a town (off the map, or bare '
            'ground)')


def _plain(x0=4, y0=1):
    """2 x 2 full tiles with a partly built edge on the east."""
    plain = {(x0 + i, y0 + j): PLEIN for i in (0, 1) for j in (0, 1)}
    plain.update({(x0 + 2, y0 + j): _tuile((0, 256, 0, 24)) for j in (0, 1)})
    return plain


def test_plain_area_left_out(passe, capsys):
    passe(_grille(8, 4, {(1, 1): TOWN, **_plain()}))
    assert _lancer() == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == 'town colour 240,166,68: 1 towns of 1 km2 or more (100% of the built-up area)'
    assert out[1] == LEFT_OUT and out[2] == f'1 zones written to {_sortie()}' and len(out) == 3
    _verifier_tuiles(_sortie(), {(x, y) for x in (2, 3) for y in (2, 3)})


def test_plain_area_of_another_shade_does_not_give_the_colour(passe, capsys):
    autre = _tuile((0, 256, 0, 256), couleur=ORANGES[1])
    passe(_grille(10, 6, {(1, 1): TOWN, **{(x, y): autre for x in range(4, 9) for y in range(6)}}))
    assert _lancer() == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith('town colour 240,166,68: 1 towns') and len(out) == 2
    _verifier_tuiles(_sortie(), {(x, y) for x in (2, 3) for y in (2, 3)})


@pytest.mark.parametrize('pleines', [[(4, 1)], [(4, 1), (5, 1)], [(4, 1), (5, 1), (4, 2)]], ids=['one', 'two', 'three in L'])
def test_full_tiles_kept(passe, capsys, pleines):
    passe(_grille(8, 4, {(1, 1): TOWN, **{xy: PLEIN for xy in pleines}}))
    assert _lancer() == 0
    out = capsys.readouterr().out.splitlines()
    assert ': 2 towns of 1 km2 or more (100%' in out[0] and len(out) == 2
    emprise, _ = T.charger_emprise(_sortie())
    lues = {(int(x) - 2 * X0, int(y) - 2 * Y0) for x, y in T.tuiles_de_emprise(emprise, 14)}
    assert {(2 * x, 2 * y) for x, y in pleines} <= lues


@pytest.mark.parametrize('edges', [True, False])
def test_plain_area_alone(passe, capsys, edges):
    tuiles = _plain(1, 0) if edges else {(x, y): PLEIN for x in (1, 2) for y in (0, 1)}
    passe(_grille(5, 2, tuiles))
    assert _refuse(capsys) == AUCUNE.format('1')


def test_no_grouping_without_a_full_square(monkeypatch):
    monkeypatch.setattr(T, '_regrouper', lambda *a: pytest.fail('grouped'))
    cx, cy = (v.ravel() for v in np.meshgrid(np.arange(96), np.arange(32)))     # three full tiles in a row
    px = np.full(len(cx), 64)
    assert T.sans_aplats(cx, cy, px)[3] == 0
    vide = np.empty(0, np.int64)
    assert T.sans_aplats(vide, vide, vide)[3] == 0
