"""`f10tiles.py land-zones`: the land of a zoom 13 pass, written as the extent of the detailed passes. Passes written by the
test, no DCS."""
import json

import numpy as np
import pytest

from test_tuiles_monde import cfg, f10capture, ft, T   # noqa: F401  (cfg: fixture)
from test_tuiles_retouche import _ecrire_passe, _uni

Z = 13
X0, Y0 = 5000, 3200                                    # north-west tile of the test passes
EAU = [(35, 130, 138), (26, 109, 127), (55, 130, 136), (126, 185, 199)]
TERRE = [(102, 155, 107), (235, 214, 147), (57, 87, 45), (198, 131, 0)]


def _mer(*pixels):
    """A sea tile; `pixels`: (row, column) of land pixels."""
    t = _uni(*EAU[0])
    for r, c in pixels:
        t[r, c] = (*TERRE[0], 255)
    return t


def _ile(ligne, colonne):
    """A sea tile with 4 land pixels in its cell (row, column)."""
    return _mer(*[(ligne * 64 + 10, colonne * 64 + 10 + i) for i in range(4)])


def _grille(nx, ny, special=None, fond=_mer):
    special = special or {}
    return {(x, y): special.get((x, y), fond()) for x in range(nx) for y in range(ny)}


@pytest.fixture
def passe(cfg):
    cfg()

    def ecrire(tuiles, zone='wide', zoom=Z, **kw):
        kw.setdefault('limite', T.TAILLE_PART_DEFAUT)
        return _ecrire_passe(f10capture.CFG.work_dir, 'alt', zone,
                             {(zoom, X0 + x, Y0 + y): t for (x, y), t in tuiles.items()}, zoom=zoom, **kw)
    return ecrire


def _lancer(*extra, zone='wide'):
    return ft.main(['f10tiles.py', 'land-zones', 'Syria', '--pass', zone, *extra])


def _sortie():
    return f10capture.CFG.work_dir / 'out' / 'tuiles' / 'land-zones-syria.geojson'


def _ensemble(emprise, zoom):
    return {(int(x), int(y)) for x, y in T.tuiles_de_emprise(emprise, zoom)}


def _verifier_tuiles(chemin, blocs):
    """The file, read back as an extent, gives exactly the blocks and their children at zooms 13, 14 and 15."""
    emprise, _ = T.charger_emprise(chemin)
    for niveau in (13, 14, 15):
        f = 2 ** (niveau - Z)
        attendu = {((X0 + x) * f + i, (Y0 + y) * f + j) for x, y in blocs for i in range(f) for j in range(f)}
        assert _ensemble(emprise, niveau) == attendu, niveau


# ------------------------------------------------------------------ the pure part

@pytest.mark.parametrize('couleur', EAU)
def test_eau(couleur):
    cases, eau = T.cases_terre(_uni(*couleur))
    assert eau and not cases.any()


@pytest.mark.parametrize('couleur', TERRE)
def test_terre(couleur):
    cases, eau = T.cases_terre(_uni(*couleur))
    assert not eau and cases.all()


def test_sans_debordement():
    """red + 20 goes past 255: still land."""
    cases, eau = T.cases_terre(_uni(250, 255, 255))
    assert not eau and cases.all()


@pytest.mark.parametrize('couleur', [EAU[0], TERRE[0]])
def test_pixel_transparent_ni_eau_ni_terre(couleur):
    cases, eau = T.cases_terre(_uni(*couleur, a=0))
    assert not eau and not cases.any()


def test_seuil_de_quatre_pixels():
    assert not T.cases_terre(_mer((70, 130), (70, 131), (70, 132)))[0].any()
    cases = T.cases_terre(_mer((70, 130), (70, 131), (70, 132), (70, 133)))[0]
    assert [tuple(v) for v in np.argwhere(cases)] == [(1, 2)]


@pytest.mark.parametrize('case,voisins', [
    ((7, 5), {(1, 1), (2, 1)}),                          # cell (cx, cy) on the right edge of tile (1, 1): in a row
    ((5, 7), {(1, 1), (1, 2)}),                          # bottom edge: in a column
    ((7, 7), {(1, 1), (2, 1), (1, 2), (2, 2)}),          # corner: diagonal too
    ((4, 4), {(1, 1), (0, 1), (1, 0), (0, 0)}),
    ((5, 5), {(1, 1)}),
])
def test_marge(case, voisins):
    presentes = {(x, y) for x in range(4) for y in range(4)}
    assert T.blocs_terre(presentes, [case]) == voisins
    assert T.blocs_terre(presentes - {(2, 1), (0, 0)}, [case]) == voisins - {(2, 1), (0, 0)}


def test_rectangles_avec_un_lac_et_ordre():
    blocs = {(x, y) for x in range(5) for y in range(4)} - {(2, 1), (2, 2)}
    blocs |= {(8, 0), (8, 1), (8, 3)}
    assert T.rectangles_de_blocs(blocs) == [(0, 0, 4, 0), (8, 0, 8, 1), (0, 1, 1, 2), (3, 1, 4, 2), (0, 3, 4, 3), (8, 3, 8, 3)]
    assert T.rectangles_de_blocs(set()) == []


# ------------------------------------------------------------------ the command

def test_fichier_ecrit_et_tuiles_exactes(passe, capsys):
    # one island in the south-east corner cell of (1, 1), another one in the middle of (6, 2)
    passe(_grille(8, 5, {(1, 1): _ile(3, 3), (6, 2): _ile(1, 1)}))
    assert _lancer() == 0
    assert capsys.readouterr().out == ('land in 5 of 40 tiles of zoom 13 (88% left out as open water)\n'
                                       f'2 zones written to {_sortie()}\n')
    doc = json.loads(_sortie().read_text(encoding='utf-8'))
    assert doc['type'] == 'FeatureCollection'
    assert [f['properties'] for f in doc['features']] == [{'nom': 'land 1'}, {'nom': 'land 2'}]
    premier = doc['features'][0]['geometry']
    o, s, e, n = T.boite_rectangle(Z, X0 + 1, Y0 + 1, X0 + 2, Y0 + 2)
    assert premier == {'type': 'Polygon', 'coordinates': [[[o, s], [e, s], [e, n], [o, n], [o, s]]]}
    ouest, _, _, nord = T.boite_tuile(Z, X0 + 1, Y0 + 1)
    assert (o, n) == (round(ouest + 0.0003, 4), round(nord - 0.0003, 4))
    _verifier_tuiles(_sortie(), {(1, 1), (2, 1), (1, 2), (2, 2), (6, 2)})


def test_lac_tuiles_exactes(passe, capsys):
    """Land everywhere but two tiles inside, and one tile absent from the pass."""
    tuiles = _grille(6, 5, {(x, y): _mer() for x in (2, 3) for y in (1, 2, 3)}, fond=lambda: _uni(*TERRE[1]))
    del tuiles[(5, 4)]
    passe(tuiles)
    assert _lancer() == 0
    emprise, _ = T.charger_emprise(_sortie())
    blocs = {(x - X0, y - Y0) for x, y in _ensemble(emprise, Z)}
    assert blocs == set(tuiles)                       # every tile of a lake two tiles wide touches land
    assert capsys.readouterr().out.startswith('land in 29 of 29 tiles of zoom 13 (0% left out as open water)\n')
    _verifier_tuiles(_sortie(), blocs)


def test_grand_lac_laisse_de_cote(passe):
    lac = {(x, y): _mer() for x in (1, 2, 3) for y in (1, 2, 3)}
    passe(_grille(5, 5, lac, fond=lambda: _uni(*TERRE[1])))
    assert _lancer() == 0
    assert len(json.loads(_sortie().read_text(encoding='utf-8'))['features']) == 4
    _verifier_tuiles(_sortie(), {(x, y) for x in range(5) for y in range(5)} - {(2, 2)})


def test_plusieurs_parts(passe):
    tuiles = _grille(6, 3, {(0, 0): _ile(1, 1), (5, 2): _ile(1, 1)})
    out = passe(tuiles, limite=10240)
    assert len(json.loads((out / 'alt-syria-wide.json').read_text(encoding='utf-8'))['parts']) >= 2
    assert _lancer() == 0
    _verifier_tuiles(_sortie(), {(0, 0), (5, 2)})


def test_option_output(passe, tmp_path, capsys):
    passe(_grille(2, 1, {(0, 0): _ile(1, 1)}))
    chemin = tmp_path / 'sub' / 'islands.geojson'
    assert _lancer('--output', str(chemin)) == 0
    assert chemin.is_file() and not _sortie().exists()
    assert capsys.readouterr().out.endswith(f'1 zones written to {chemin}\n')


def test_aucune_eau(passe, capsys):
    passe(_grille(2, 1, fond=lambda: _uni(*TERRE[2])))
    assert _lancer() == 0
    assert capsys.readouterr().out == (
        'land in 2 of 2 tiles of zoom 13 (0% left out as open water)\n'
        f'1 zones written to {_sortie()}\n'
        'note: no open water found, so nothing is left out. If this area has sea, turn off ReShade and colour filters, then '
        'capture the pass again\n')


def _refuse(capsys, zone='wide'):
    with pytest.raises(SystemExit) as e:
        _lancer(zone=zone)
    assert e.value.code == 2
    sortie = capsys.readouterr()
    assert sortie.out == '' and not _sortie().exists()
    return sortie.err


def test_aucune_terre(passe, capsys):
    passe(_grille(2, 2))
    assert _refuse(capsys) == 'ERROR: pass wide: no land found\n'


def test_mauvais_zoom(passe, capsys):
    passe(_grille(2, 1, {(0, 0): _ile(1, 1)}), zoom=15)
    assert _refuse(capsys) == ('ERROR: pass wide: its target zoom is 15, but 13 is expected: capture the wide pass at zoom 13\n')


def test_refus_de_la_passe(passe, capsys):
    assert _refuse(capsys).startswith('ERROR: pass wide: the manifest (pass) ')
    assert _refuse(capsys, zone='a/b') == "ERROR: zone 'a/b': only letters, digits, _ and - are allowed\n"
    out = passe(_grille(2, 1), theatre='caucasus')
    assert _refuse(capsys) == ("ERROR: pass wide: the manifest is for layer 'alt' of theatre 'caucasus' "
                               "(expected 'alt', 'syria')\n")
    passe(_grille(2, 1))
    next(out.glob('alt-syria-wide_z13_*.tar')).unlink()
    assert 'ERROR: pass wide: part alt-syria-wide_z13_001.tar is missing' in _refuse(capsys)
