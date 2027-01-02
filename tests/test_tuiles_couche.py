"""Plusieurs passes pour une couche : `couche` (tuiles.json), les zones d'une emprise FeatureCollection au manifeste de `tuiler`,
`zones-aerodromes` et les `zones` du manifeste d'`aerodromes`, le point de controle du mode de la carte. Aucun DCS, aucune image
de DCS."""
import io
import json
import math
import tarfile
import types

import pytest
import shapely

from test_tuiles_aerodromes import _ecrire_base, deux_bases   # noqa: F401  (deux_bases : fixture)
from test_tuiles_monde import ECRAN_MOYEN, ECRAN_REEL, FauxDcs, Monde, args, cfg, ecrire_passe, f10capture, ft, T   # noqa: F401
from test_tuiles_pyramide import _lire_manifeste


# ------------------------------------------------------------------ des manifestes ecrits a la main

def _tpz(zooms, n=10):
    return {str(z): n for z in zooms}


def _ecrire_passe_fausse(out, nom, zoom, tpz, bounds, zones=None, couche='alt', cle='syria', layer=None, theatre=None):
    """`<couche>-<cle>-<nom>.json` et `.config.json` d'une passe : seules les cles que `couche` lit sont sensees."""
    out.mkdir(parents=True, exist_ok=True)
    man = {'layer': layer or couche, 'theatre': theatre or cle, 'zone': nom, 'zoom': zoom, 'format': T.EXTENSIONS[couche]}
    if zones:
        man['zones'] = zones
    man['parts'] = []
    man['tiles_per_zoom'] = tpz
    man['tiles_total'] = sum(tpz.values())
    (out / f'{couche}-{cle}-{nom}.json').write_text(json.dumps(man, indent=1), encoding='utf-8')
    cfg_json = {'layer': couche, 'theatre': 'Syria', 'format': T.EXTENSIONS[couche], 'minZoom': int(min(tpz, key=int)),
                'maxNativeZoom': int(max(tpz, key=int)), 'bounds': bounds, 'tileSize': 256, 'attribution': T.MENTION}
    (out / f'{couche}-{cle}-{nom}.config.json').write_text(json.dumps(cfg_json, indent=1), encoding='utf-8')


@pytest.fixture
def quatre_passes(cfg):
    """Quatre passes : large z13 (pyramide 8-13), syria z15 (8-15), bati z16 a deux zones, aerodromes [17, 18] a deux zones."""
    cfg()
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    _ecrire_passe_fausse(out, 'large', 13, _tpz(range(8, 14)), [32.1, 35.00004, 37.50006, 42.5])
    _ecrire_passe_fausse(out, 'syria', 15, _tpz(range(8, 16)), [34.5, 35.5, 35.9, 37.1])
    _ecrire_passe_fausse(out, 'bati', 16, _tpz([16]), [34.70001, 36.7, 34.80002, 36.8],
                         zones=[[34.70001, 36.7, 34.72, 36.72], [34.78, 36.78, 34.80002, 36.8]])
    _ecrire_passe_fausse(out, 'aerodromes', [17, 18], _tpz([17, 18]), [35.0, 35.9, 36.0, 36.0],
                         zones=[[35.0, 35.9, 35.01, 35.91], [35.99, 35.99, 36.0, 36.0]])
    return out


def _couche(*passes, edition='20261129', couche='alt', theatre='Syria'):
    return ft.main(['f10tiles.py', 'couche', theatre, '--couche', couche, '--edition', edition, '--passes', *passes])


def _etat(out):
    return {p.name: p.read_bytes() for p in sorted(out.iterdir())}


# ------------------------------------------------------------------ `couche`

def test_couche_range_les_passages_et_donne_les_niveaux_natifs(quatre_passes, capsys):
    out = quatre_passes
    assert _couche('aerodromes', 'large', 'bati', 'syria') == 0                    # donnees dans le desordre
    texte = (out / 'alt-syria.tuiles.json').read_text(encoding='utf-8')
    doc = json.loads(texte)
    assert list(doc) == ['format', 'couche', 'theatre', 'edition', 'ext', 'passages']
    assert (doc['format'], doc['couche'], doc['theatre'], doc['edition'], doc['ext']) == \
        ('dcs-tiles-layer-v1', 'alt', 'syria', '20261129', 'png')
    assert [(p['nom'], p['minNativeZoom'], p['maxNativeZoom']) for p in doc['passages']] == \
        [('large', 8, 13), ('syria', 14, 15), ('bati', 16, 16), ('aerodromes', 17, 18)]
    assert [list(p) for p in doc['passages']] == [['nom', 'minNativeZoom', 'maxNativeZoom', 'bounds'],
                                                  ['nom', 'minNativeZoom', 'maxNativeZoom', 'bounds'],
                                                  ['nom', 'minNativeZoom', 'maxNativeZoom', 'bounds', 'zones'],
                                                  ['nom', 'minNativeZoom', 'maxNativeZoom', 'bounds', 'zones']]
    assert texte == json.dumps(doc, indent=1, ensure_ascii=False)
    # l'arrondi va vers l'exterieur ; une valeur deja ronde reste telle quelle (32.1 : pas 32.0999)
    assert doc['passages'][0]['bounds'] == [[32.1, 35.0], [37.5001, 42.5]]
    assert doc['passages'][1]['bounds'] == [[34.5, 35.5], [35.9, 37.1]]
    assert doc['passages'][2]['bounds'] == [[34.7, 36.7], [34.8001, 36.8]]
    assert doc['passages'][2]['zones'] == [[[34.7, 36.7], [34.72, 36.72]], [[34.78, 36.78], [34.8001, 36.8]]]
    assert doc['passages'][3]['zones'] == [[[35.0, 35.9], [35.01, 35.91]], [[35.99, 35.99], [36.0, 36.0]]]
    assert not list(out.glob('*.tmp'))
    lignes = [l for l in capsys.readouterr().out.splitlines() if l.strip()]
    assert len(lignes) == 4 + 1                                                                     # une ligne par passage, puis le bilan
    assert [l.split(': ')[0] for l in lignes[:4]] == ['large', 'syria', 'bati', 'aerodromes']
    assert lignes[4] == f'4 pass(es) written to {out / "alt-syria.tuiles.json"}'


def test_couche_une_passe_seule_et_ext_sat(cfg):
    cfg()
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    _ecrire_passe_fausse(out, 'z15', 15, _tpz(range(9, 16)), [34.5, 35.5, 35.9, 37.1], couche='sat')
    assert _couche('z15', couche='sat', edition='20261129-b') == 0
    doc = json.loads((out / 'sat-syria.tuiles.json').read_text(encoding='utf-8'))
    assert doc['ext'] == 'webp' and doc['edition'] == '20261129-b'
    assert [(p['nom'], p['minNativeZoom'], p['maxNativeZoom']) for p in doc['passages']] == [('z15', 9, 15)]
    assert 'zones' not in doc['passages'][0]


def test_couche_un_tuiles_json_existant_est_remplace(quatre_passes):
    out = quatre_passes
    (out / 'alt-syria.tuiles.json').write_text('{"ancien": 1}', encoding='utf-8')
    assert _couche('large', 'syria') == 0
    assert len(json.loads((out / 'alt-syria.tuiles.json').read_text(encoding='utf-8'))['passages']) == 2


@pytest.mark.parametrize('edition', ['2026-11-29', '20261129-a', '20261129-B', '2026112', '20261129-bb', '20261129-', ' 20261129', '', '\u0662\u0660\u0662\u0666\u0661\u0661\u0662\u0669'])
def test_couche_edition_mal_ecrite_refusee(quatre_passes, capsys, edition):
    out = quatre_passes
    (out / 'alt-syria.tuiles.json').write_bytes(b'ancien')
    avant = _etat(out)
    with pytest.raises(SystemExit) as e:
        _couche('large', edition=edition)
    assert e.value.code == 2 and 'ERROR' in capsys.readouterr().err and _etat(out) == avant


@pytest.mark.parametrize('edition', ['20261129', '20261129-b', '20261129-z'])
def test_couche_editions_valides(quatre_passes, edition):
    assert _couche('large', edition=edition) == 0


def _manifeste_de(out, nom):
    p = out / f'alt-syria-{nom}.json'
    return p, json.loads(p.read_text(encoding='utf-8'))


def _refus(quatre_passes, capsys, passes, modifier=None, nom_attendu=None, raison=None):
    """Applique `modifier(out)`, lance `couche` : code 2, ARRET, le nom de la zone et la raison dans le message, aucun fichier
    ecrit ni remplace (un tuiles.json deja la reste a l'octet)."""
    out = quatre_passes
    (out / 'alt-syria.tuiles.json').write_bytes(b'ancien tuiles.json')
    if modifier:
        modifier(out)
    avant = _etat(out)
    with pytest.raises(SystemExit) as e:
        _couche(*passes)
    err = capsys.readouterr().err
    assert e.value.code == 2 and err.startswith('ERROR: ')
    if nom_attendu:
        assert nom_attendu in err
    if raison:
        assert raison in err
    assert _etat(out) == avant
    assert not list(out.glob('*.tmp'))


def test_couche_refuse_une_zone_donnee_deux_fois(quatre_passes, capsys):
    _refus(quatre_passes, capsys, ['large', 'syria', 'large'], nom_attendu='large', raison='given twice')


def test_couche_refuse_un_manifeste_absent(quatre_passes, capsys):
    _refus(quatre_passes, capsys, ['large', 'syria'], lambda o: (o / 'alt-syria-syria.json').unlink(), 'syria', 'manifest')


def test_couche_refuse_une_description_absente(quatre_passes, capsys):
    _refus(quatre_passes, capsys, ['large', 'syria'], lambda o: (o / 'alt-syria-syria.config.json').unlink(), 'syria', 'description')


def test_couche_refuse_un_manifeste_illisible(quatre_passes, capsys):
    _refus(quatre_passes, capsys, ['large', 'syria'], lambda o: (o / 'alt-syria-large.json').write_text('{pas du json', encoding='utf-8'),
           'large', 'manifest')


def test_couche_refuse_une_description_illisible(quatre_passes, capsys):
    _refus(quatre_passes, capsys, ['large', 'syria'], lambda o: (o / 'alt-syria-large.config.json').write_bytes(b'\xff\xfe'),
           'large', 'description')


def test_couche_refuse_un_manifeste_d_une_autre_couche(quatre_passes, capsys):
    def modifier(o):
        p, m = _manifeste_de(o, 'syria')
        m['layer'] = 'sat'
        p.write_text(json.dumps(m), encoding='utf-8')
    _refus(quatre_passes, capsys, ['large', 'syria'], modifier, 'syria', "'sat'")


def test_couche_refuse_un_manifeste_d_un_autre_theatre(quatre_passes, capsys):
    def modifier(o):
        p, m = _manifeste_de(o, 'large')
        m['theatre'] = 'caucasus'
        p.write_text(json.dumps(m), encoding='utf-8')
    _refus(quatre_passes, capsys, ['large', 'syria'], modifier, 'large', "'caucasus'")


def test_couche_refuse_deux_passes_sur_un_meme_niveau(quatre_passes, capsys):
    _ecrire_passe_fausse(quatre_passes, 'large2', 13, _tpz(range(8, 14)), [32.0, 35.0, 37.0, 42.0])
    assert _couche('large', 'large2', 'syria') == 0                                # same highest zoom: one pass
    assert [p['nom'] for p in _passages(quatre_passes)] == ['large', 'syria']
    _ecrire_passe_fausse(quatre_passes, 'double', [13, 14], _tpz([13, 14]), [32.0, 35.0, 37.0, 42.0])
    capsys.readouterr()
    _refus(quatre_passes, capsys, ['large', 'double'], None, 'double', 'same level')


def test_couche_refuse_une_passe_dont_le_plus_petit_zoom_ne_depasse_pas_le_precedent(quatre_passes, capsys):
    _ecrire_passe_fausse(quatre_passes, 'double', [15, 16], _tpz([16]), [34.5, 35.5, 35.9, 37.1])
    assert _couche('bati', 'double') == 0                                          # double (15-16) and bati (16): joined
    assert [p['nom'] for p in _passages(quatre_passes)] == ['bati']
    capsys.readouterr()
    _refus(quatre_passes, capsys, ['syria', 'double'], None, 'double', 'same level')      # syria (15), then double (15-16)


@pytest.mark.parametrize('premiere', [True, False])
def test_couche_refuse_un_niveau_sans_tuile(quatre_passes, capsys, premiere):
    """Un trou dans la pyramide de la premiere passe, ou un niveau de la suivante qui n'a aucune tuile."""
    def modifier(o):
        nom = 'large' if premiere else 'syria'
        p, m = _manifeste_de(o, nom)
        m['tiles_per_zoom']['12' if premiere else '14'] = 0
        if not premiere:
            del m['tiles_per_zoom']['14']
        p.write_text(json.dumps(m), encoding='utf-8')
    _refus(quatre_passes, capsys, ['large', 'syria'], modifier, 'large' if premiere else 'syria', 'level 12' if premiere else 'level 14')


# ------------------------------------------------------------------ `couche` : des passes reunies par `+`

@pytest.fixture
def avec_bati2(quatre_passes):
    """En plus : bati2, z16 a deux zones, hors de la boite de bati."""
    _ecrire_passe_fausse(quatre_passes, 'bati2', 16, _tpz([16]), [34.6, 36.75, 34.75, 36.90004],
                         zones=[[34.74, 36.88, 34.75, 36.90004], [34.6, 36.75, 34.61, 36.76]])
    return quatre_passes


ZONES_BATI = [[[34.7, 36.7], [34.72, 36.72]], [[34.78, 36.78], [34.8001, 36.8]]]
ZONES_BATI2 = [[[34.74, 36.88], [34.75, 36.9001]], [[34.6, 36.75], [34.61, 36.76]]]


def _passages(out):
    return json.loads((out / 'alt-syria.tuiles.json').read_text(encoding='utf-8'))['passages']


def test_couche_reunit_deux_passes_en_un_passage(avec_bati2, capsys):
    assert _couche('large', 'syria', 'bati+bati2', 'aerodromes') == 0
    doc = json.loads((avec_bati2 / 'alt-syria.tuiles.json').read_text(encoding='utf-8'))
    assert list(doc) == ['format', 'couche', 'theatre', 'edition', 'ext', 'passages']
    assert [p['nom'] for p in doc['passages']] == ['large', 'syria', 'bati', 'aerodromes']
    p = doc['passages'][2]
    assert list(p) == ['nom', 'minNativeZoom', 'maxNativeZoom', 'bounds', 'zones']
    assert (p['minNativeZoom'], p['maxNativeZoom']) == (16, 16)
    assert p['bounds'] == [[34.6, 36.7], [34.8001, 36.9001]]
    assert p['zones'] == ZONES_BATI + ZONES_BATI2
    lignes = capsys.readouterr().out.splitlines()
    assert 'bati: levels 16 to 16, bounds [[34.6, 36.7], [34.8001, 36.9001]], 4 zone(s)' in lignes[2]


def test_couche_passes_reunies_dans_l_ordre_donne(avec_bati2):
    assert _couche('syria', 'bati2+bati') == 0
    p = _passages(avec_bati2)[1]
    assert p['nom'] == 'bati2' and p['zones'] == ZONES_BATI2 + ZONES_BATI
    assert p['bounds'] == [[34.6, 36.7], [34.8001, 36.9001]]


def test_couche_reunit_trois_passes(avec_bati2):
    _ecrire_passe_fausse(avec_bati2, 'bati3', 16, _tpz([16]), [34.9, 36.6, 34.91, 36.61], zones=[[34.9, 36.6, 34.91, 36.61]])
    assert _couche('syria', 'bati+bati2+bati3') == 0
    passages = _passages(avec_bati2)
    assert [p['nom'] for p in passages] == ['syria', 'bati']
    assert passages[1]['zones'] == ZONES_BATI + ZONES_BATI2 + [[[34.9, 36.6], [34.91, 36.61]]]
    assert passages[1]['bounds'] == [[34.6, 36.6], [34.91, 36.9001]]


def test_couche_refuse_de_reunir_des_zooms_differents(avec_bati2, capsys):
    _ecrire_passe_fausse(avec_bati2, 'double', [15, 16], _tpz([16]), [34.5, 35.5, 35.9, 37.1])
    assert _couche('bati+double') == 0                     # different target zooms, same highest one
    capsys.readouterr()
    _refus(avec_bati2, capsys, ['large', 'syria+bati'],
           raison='ERROR: pass bati: its highest target zoom 16 differs from that of syria (15): passes joined by + must have '
                  'the same one\n')


def test_couche_refuse_de_reunir_une_passe_sans_zones(quatre_passes, capsys):
    """Passes without zones join (each counts as one area, its bounds); not wide passes of different lowest zooms."""
    _ecrire_passe_fausse(quatre_passes, 'large2', 13, _tpz(range(8, 14)), [32.0, 35.0, 37.0, 42.0])
    assert _couche('large+large2') == 0
    assert _passages(quatre_passes)[0]['zones'] == [[[32.1, 35.0], [37.5001, 42.5]], [[32.0, 35.0], [37.0, 42.0]]]
    _ecrire_passe_fausse(quatre_passes, 'large3', 13, _tpz(range(10, 14)), [32.0, 35.0, 37.0, 42.0])
    capsys.readouterr()
    for passes in (['large+large3'], ['large', 'large3']):
        _refus(quatre_passes, capsys, passes,
               raison='ERROR: pass large3: its lowest zoom with tiles is 10, but 8 for large: run tile again with the same '
                      '--min-zoom\n')


@pytest.mark.parametrize('element', ['bati+', '+bati', 'bati++bati2'])
def test_couche_refuse_un_nom_vide(avec_bati2, capsys, element):
    _refus(avec_bati2, capsys, ['syria', element], raison=f"--passes '{element}': only letters, digits, _ and - are allowed")


@pytest.mark.parametrize('passes', [['bati+bati'], ['bati', 'bati+bati2']])
def test_couche_refuse_un_doublon_dans_des_passes_reunies(avec_bati2, capsys, passes):
    _refus(avec_bati2, capsys, passes, raison='zone given twice: bati')


def test_couche_refuse_le_meme_niveau_sans_plus(avec_bati2, capsys):
    assert _couche('bati', 'bati2') == 0                                           # without +: joined too
    assert _passages(avec_bati2)[0]['zones'] == ZONES_BATI + ZONES_BATI2
    _ecrire_passe_fausse(avec_bati2, 'double', [16, 17], _tpz([16, 17]), [34.5, 35.5, 35.9, 37.1])
    capsys.readouterr()
    _refus(avec_bati2, capsys, ['bati2', 'double'], None, 'double', 'same level')


def test_couche_refuse_un_niveau_absent_d_une_des_passes_reunies(avec_bati2, capsys):
    def modifier(o):
        p, m = _manifeste_de(o, 'bati2')
        m['tiles_per_zoom'] = {}
        p.write_text(json.dumps(m), encoding='utf-8')
    _refus(avec_bati2, capsys, ['syria', 'bati+bati2'], modifier,
           raison='ERROR: pass bati2: level 16 (from 16 to 16) has no tile in tiles_per_zoom\n')


# ------------------------------------------------------------------ `couche` : des passes de meme plus haut zoom


@pytest.fixture
def cas_reel(cfg):
    """large, bati z16, une passe z18 sans zones (tuiles z16 a z18), aerodromes [17, 18] a deux zones."""
    cfg()
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    _ecrire_passe_fausse(out, 'wide', 13, _tpz(range(8, 14)), [32.0, 35.0, 37.0, 42.0])
    _ecrire_passe_fausse(out, 'towns', 16, _tpz(range(14, 17)), [34.5, 35.5, 35.9, 37.1])
    _ecrire_passe_fausse(out, 'khasab', 18, _tpz(range(16, 19)), [34.1, 36.1, 34.2, 36.2])
    _ecrire_passe_fausse(out, 'aerodromes', [17, 18], _tpz([17, 18]), [35.0, 35.9, 36.0, 36.0],
                         zones=[[35.0, 35.9, 35.01, 35.91], [35.99, 35.99, 36.0, 36.0]])
    return out


def test_couche_reunit_les_passes_de_meme_plus_haut_zoom(cas_reel, capsys):
    khasab = [[34.1, 36.1], [34.2, 36.2]]
    aero = [[[35.0, 35.9], [35.01, 35.91]], [[35.99, 35.99], [36.0, 36.0]]]
    assert _couche('wide', 'towns', 'khasab', 'aerodromes') == 0
    a = _passages(cas_reel)
    assert [(p['nom'], p['minNativeZoom'], p['maxNativeZoom']) for p in a] == \
        [('wide', 8, 13), ('towns', 14, 16), ('khasab', 17, 18)]
    assert a[2]['zones'] == [khasab, *aero] and a[2]['bounds'] == [[34.1, 35.9], [36.0, 36.2]]
    lignes = capsys.readouterr().out.splitlines()
    assert lignes[2].startswith('khasab: levels 17 to 18, ')
    assert lignes[3] == 'same zoom, joined: khasab, aerodromes (where they overlap, the first one is used)'
    assert len(lignes) == 5
    assert _couche('wide', 'towns', 'aerodromes', 'khasab') == 0
    b = _passages(cas_reel)
    assert b[:2] == a[:2] and b[2] == {**a[2], 'nom': 'aerodromes', 'zones': [*aero, khasab]}


def test_couche_a_plus_b_vaut_a_b(cas_reel):
    chemin = cas_reel / 'alt-syria.tuiles.json'
    assert _couche('wide', 'towns', 'khasab', 'aerodromes') == 0
    attendu = chemin.read_bytes()
    assert _couche('wide', 'towns', 'khasab+aerodromes') == 0
    assert chemin.read_bytes() == attendu


# ------------------------------------------------------------------ `couche` : les zones et les tuiles des `.tar`

X0, Y0 = 39600, 25800                      # une tuile du zoom 16, vers 36 N 37 E
MN, MX = 14, 16


def _rect(x0, y0, x1, y1):
    return {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}


def _zone(x0, y0, x1, y1):
    """La zone (bords arrondis a 4 decimales) qui touche les tuiles x0..x1, y0..y1 (comptees depuis X0, Y0), et elles seules."""
    o, s, e, n = T.boite_rectangle(MX, X0 + x0, Y0 + y0, X0 + x1, Y0 + y1, retrait=0.0002)
    return [s, o, n, e]


def _passe_tar(out, nom, mx_tuiles, zones, sans_parentes=()):
    """Une passe de zoom 16 (niveaux 14 a 16) avec un vrai `.tar` : les tuiles `mx_tuiles` (comptees depuis X0, Y0) et leurs
    parentes, sauf `sans_parentes` ((zoom, x, y))."""
    tuiles = {(MX, X0 + x, Y0 + y) for x, y in mx_tuiles}
    tuiles |= {(z, x >> (MX - z), y >> (MX - z)) for _, x, y in tuiles for z in range(MN, MX)}
    tuiles -= set(sans_parentes)
    tpz = {str(z): sum(t[0] == z for t in tuiles) or 1 for z in range(MN, MX + 1)}
    _ecrire_passe_fausse(out, nom, MX, tpz, [35.0, 36.0, 37.0, 38.0], zones=zones)
    part = out / f'alt-syria-{nom}_z16_001.tar'
    with tarfile.open(part, 'w', format=tarfile.USTAR_FORMAT) as tf:
        for z, x, y in sorted(tuiles):
            info = tarfile.TarInfo(f'alt-syria/{z}/{x}/{y}.png')
            info.size = 3
            tf.addfile(info, io.BytesIO(b'png'))
    p = out / f'alt-syria-{nom}.json'
    man = json.loads(p.read_text(encoding='utf-8'))
    man['parts'] = [{'name': part.name, 'bytes': part.stat().st_size}]
    p.write_text(json.dumps(man), encoding='utf-8')
    return {(X0 + x, Y0 + y) for x, y in mx_tuiles}


def _touchees(zones, z):
    out = set()
    for (s, o), (n, e) in zones:
        out |= set(map(tuple, T.tuiles_de_emprise(shapely.box(o, s, e, n), z).tolist()))
    return out


def _verifier_resultat(zones, presentes):
    """Chaque tuile touchee, a chaque niveau, existe."""
    assert _touchees(zones, MX) <= presentes
    for z in range(MN, MX):
        assert _touchees(zones, z) <= {(x >> (MX - z), y >> (MX - z)) for x, y in presentes}


@pytest.fixture
def sortie_tuiles(cfg):
    cfg()
    return f10capture.CFG.work_dir / 'out' / 'tuiles'


def _lancer(out, capsys, *passes):
    assert _couche(*passes) == 0
    return _passages(out)[0]['zones'], capsys.readouterr().out.splitlines()


def test_zones_une_zone_juste_reste_a_l_octet(sortie_tuiles, capsys):
    zones = [_zone(0, 0, 3, 2)]
    _passe_tar(sortie_tuiles, 'a', _rect(0, 0, 3, 2), zones)
    ecrites, lignes = _lancer(sortie_tuiles, capsys, 'a')
    assert ecrites == [T.arrondi_exterieur(*zones[0])] and len(lignes) == 2 and ', 1 zone(s)' in lignes[0]


def test_zones_une_rangee_absente_sur_un_cote(sortie_tuiles, capsys):
    presentes = _passe_tar(sortie_tuiles, 'a', _rect(0, 0, 3, 2), [_zone(0, 0, 3, 3), _zone(0, 0, 1, 1)])
    ecrites, lignes = _lancer(sortie_tuiles, capsys, 'a')
    assert lignes[1] == '1 area(s) of a fitted to the tiles that exist' and ', 2 zone(s)' in lignes[0]
    assert _touchees(ecrites[:1], MX) == presentes and ecrites[1] == T.arrondi_exterieur(*_zone(0, 0, 1, 1))
    _verifier_resultat(ecrites, presentes)


def test_zones_des_coins_en_escalier_font_plusieurs_rectangles(sortie_tuiles, capsys):
    escalier = _rect(2, 0, 7, 0) | _rect(1, 1, 7, 1) | _rect(0, 2, 7, 5) | _rect(0, 6, 6, 6) | _rect(0, 7, 5, 7)
    presentes = _passe_tar(sortie_tuiles, 'a', escalier, [_zone(0, 0, 7, 7)])
    ecrites, lignes = _lancer(sortie_tuiles, capsys, 'a')
    assert len(ecrites) == 5 and ', 5 zone(s)' in lignes[0] and lignes[1].startswith('1 area(s) of a ')
    assert [z[1][0] for z in ecrites] == sorted((z[1][0] for z in ecrites), reverse=True)       # du nord au sud
    assert _touchees(ecrites, MX) == presentes
    _verifier_resultat(ecrites, presentes)


def test_zones_une_tuile_parente_absente(sortie_tuiles, capsys):
    presentes = _passe_tar(sortie_tuiles, 'a', _rect(0, 0, 7, 3), [_zone(0, 0, 7, 3)], sans_parentes=[(14, X0 // 4 + 1, Y0 // 4)])
    ecrites, _ = _lancer(sortie_tuiles, capsys, 'a')
    completes = presentes - _rect(X0 + 4, Y0, X0 + 7, Y0 + 3)
    assert _touchees(ecrites, MX) == completes
    _verifier_resultat(ecrites, completes)


def test_zones_deux_passes_reunies_se_completent(sortie_tuiles, capsys):
    a = _passe_tar(sortie_tuiles, 'a', _rect(0, 0, 3, 1), [_zone(0, 0, 3, 3)])
    b = _passe_tar(sortie_tuiles, 'b', _rect(0, 2, 3, 3), [_zone(0, 2, 3, 3)])
    ecrites, lignes = _lancer(sortie_tuiles, capsys, 'a+b')
    assert ecrites == [T.arrondi_exterieur(*_zone(0, 0, 3, 3)), T.arrondi_exterieur(*_zone(0, 2, 3, 3))]
    assert not any('fitted' in l for l in lignes)
    _verifier_resultat(ecrites, a | b)


@pytest.mark.parametrize('abime', ['absent', 'tronque', 'pas un tar'])
def test_zones_un_tar_absent_ou_illisible(sortie_tuiles, capsys, abime):
    zones = [_zone(0, 0, 3, 3)]
    _passe_tar(sortie_tuiles, 'a', _rect(0, 0, 3, 2), zones)
    part = sortie_tuiles / 'alt-syria-a_z16_001.tar'
    if abime == 'absent':
        part.unlink()
    elif abime == 'tronque':
        part.write_bytes(part.read_bytes()[:1024])
    else:
        part.write_bytes(b'x' * part.stat().st_size)
    ecrites, lignes = _lancer(sortie_tuiles, capsys, 'a')
    assert ecrites == [T.arrondi_exterieur(*zones[0])]
    assert lignes[1] == f'note: {part.name} is missing or cannot be read: the areas of a are not checked against the tiles'


def test_zones_une_zone_sans_tuile_disparait(sortie_tuiles, capsys):
    presentes = _passe_tar(sortie_tuiles, 'a', _rect(0, 0, 1, 1), [_zone(20, 20, 21, 21), _zone(0, 0, 1, 1)])
    ecrites, lignes = _lancer(sortie_tuiles, capsys, 'a')
    assert ecrites == [T.arrondi_exterieur(*_zone(0, 0, 1, 1))] and ', 1 zone(s)' in lignes[0]
    _verifier_resultat(ecrites, presentes)


def test_zones_aucune_tuile_refus(sortie_tuiles, capsys):
    _passe_tar(sortie_tuiles, 'a', _rect(0, 0, 1, 1), [_zone(20, 20, 21, 21)])
    (sortie_tuiles / 'alt-syria.tuiles.json').write_bytes(b'ancien')
    avant = _etat(sortie_tuiles)
    with pytest.raises(SystemExit) as e:
        _couche('a')
    assert e.value.code == 2 and capsys.readouterr().err == 'ERROR: pass a: none of its areas has a tile\n'
    assert _etat(sortie_tuiles) == avant


# ------------------------------------------------------------------ les fonctions pures de render/tiles.py

def test_arrondi_exterieur():
    assert T.arrondi_exterieur(32.1, 35.00004, 37.50006, 42.5) == [[32.1, 35.0], [37.5001, 42.5]]
    assert T.arrondi_exterieur(-32.10004, -0.00001, 0.00001, 5.0) == [[-32.1001, -0.0001], [0.0001, 5.0]]
    for v in (32.1, 35.7, 36.3, 0.0003, 1.1, 36.0001):
        assert T.arrondi_exterieur(v, v, v, v) == [[v, v], [v, v]]                     # une valeur deja ronde ne bouge pas


def test_zones_emprise(tmp_path):
    def rect(o, s, e, n):
        return {'type': 'Polygon', 'coordinates': [[[o, s], [e, s], [e, n], [o, n], [o, s]]]}
    fc = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {}, 'geometry': rect(36.5, 35.1, 36.7, 35.3)},
                                                    {'type': 'Feature', 'properties': {}, 'geometry': rect(37.0, 34.0, 37.25, 34.5)}]}
    (tmp_path / 'fc.geojson').write_text(json.dumps(fc), encoding='utf-8')
    assert T.zones_emprise(tmp_path / 'fc.geojson') == [[35.1, 36.5, 35.3, 36.7], [34.0, 37.0, 34.5, 37.25]]
    for nom, doc in (('f', fc['features'][0]), ('p', rect(36.5, 35.1, 36.7, 35.3)),
                     ('m', {'type': 'MultiPolygon', 'coordinates': [rect(36.5, 35.1, 36.7, 35.3)['coordinates']]})):
        (tmp_path / f'{nom}.geojson').write_text(json.dumps(doc), encoding='utf-8')
        assert T.zones_emprise(tmp_path / f'{nom}.geojson') == []


# ------------------------------------------------------------------ `tuiler` : les zones de l'emprise

def _emprise_deux_rectangles(tmp_path):
    def rect(o, s, e, n):
        return {'type': 'Polygon', 'coordinates': [[[o, s], [e, s], [e, n], [o, n], [o, s]]]}
    fc = {'type': 'FeatureCollection', 'features': [
        {'type': 'Feature', 'properties': {'nom': 'a'}, 'geometry': rect(36.0, 35.0, 36.012, 35.008)},
        {'type': 'Feature', 'properties': {'nom': 'b'}, 'geometry': rect(36.05, 35.03, 36.062, 35.038)}]}
    p = tmp_path / 'deux.geojson'
    p.write_text(json.dumps(fc), encoding='utf-8')
    return p


def test_tuiler_ecrit_les_zones_d_une_emprise_feature_collection(cfg, tmp_path):
    cfg()
    p = _emprise_deux_rectangles(tmp_path)
    argv = args('capture', 'Syria', zoom=15, emprise=p, nom='bati')
    z, g = ecrire_passe(argv, Monde('alt'))
    assert z.zones == [[35.0, 36.0, 35.008, 36.012], [35.03, 36.05, 35.038, 36.062]]
    assert ft.main(args('tuiler', 'Syria', zoom=15, emprise=p, nom='bati') + ['--zoom-min=15', '--processus=1']) == 0
    man = _lire_manifeste(f10capture.CFG.work_dir, 'alt-syria-bati')
    assert man['zones'] == [[35.0, 36.0, 35.008, 36.012], [35.03, 36.05, 35.038, 36.062]]
    assert list(man) == ['layer', 'theatre', 'zone', 'zoom', 'format', 'zones', 'parts', 'tiles_per_zoom', 'tiles_total']
    # l'union reste l'emprise de la grille et des tuiles : deux rectangles disjoints, pas leur boite englobante
    assert len(g['cases']) < 100 and set(man['tiles_per_zoom']) == {'15'}
    assert man['tiles_per_zoom']['15'] == len(T.tuiles_de_emprise(shapely.union_all([shapely.box(36.0, 35.0, 36.012, 35.008),
                                                                                    shapely.box(36.05, 35.03, 36.062, 35.038)]), 15))


def test_tuiler_sans_zones_pour_un_rectangle_ou_un_feature(cfg, tmp_path):
    cfg()
    r = '35.000,36.000,35.008,36.012'
    ecrire_passe(args('capture', 'Syria', zoom=15, rectangle=r), Monde('alt'))
    assert ft.main(args('tuiler', 'Syria', zoom=15, rectangle=r) + ['--zoom-min=15', '--processus=1']) == 0
    man = _lire_manifeste(f10capture.CFG.work_dir, 'alt-syria-rect')
    assert 'zones' not in man and list(man) == ['layer', 'theatre', 'zone', 'zoom', 'format', 'parts', 'tiles_per_zoom', 'tiles_total']
    feat = {'type': 'Feature', 'properties': {}, 'geometry': {'type': 'Polygon', 'coordinates': [[[36.0, 35.0], [36.012, 35.0], [36.012, 35.008], [36.0, 35.008], [36.0, 35.0]]]}}
    p = tmp_path / 'feat.geojson'
    p.write_text(json.dumps(feat), encoding='utf-8')
    argv = args('capture', 'Syria', zoom=15, emprise=p, nom='feat')
    z, _ = ecrire_passe(argv, Monde('alt'))
    assert z.zones == []
    assert ft.main(args('tuiler', 'Syria', zoom=15, emprise=p, nom='feat') + ['--zoom-min=15', '--processus=1']) == 0
    assert 'zones' not in _lire_manifeste(f10capture.CFG.work_dir, 'alt-syria-feat')


# ------------------------------------------------------------------ `zones-aerodromes` et les `zones` d'`aerodromes`

def _boites_du_geojson(doc):
    out = []
    for f in doc['features']:
        (o, s), (e, s2), (e2, n), (o2, n2), (o3, s3) = f['geometry']['coordinates'][0]
        assert (s2, e2, n2, o2, s3, o3) == (s, e, n, o, s, o)
        out.append([s, o, n, e])
    return out


def test_zones_aerodromes_ecrit_un_rectangle_par_base(deux_bases):
    work, racine, monde = deux_bases
    assert ft.main(['f10tiles.py', 'zones-aerodromes', 'Syria']) == 0
    chemin = work / 'out' / 'tuiles' / 'zones-aerodromes-syria.geojson'
    texte = chemin.read_text(encoding='utf-8')
    doc = json.loads(texte)
    assert doc['type'] == 'FeatureCollection' and [f['properties'] for f in doc['features']] == [{'nom': 'BaseA'}, {'nom': 'BaseB'}]
    assert all(f['type'] == 'Feature' and f['geometry']['type'] == 'Polygon' and len(f['geometry']['coordinates'][0]) == 5
               for f in doc['features'])
    assert not list(chemin.parent.glob('*.tmp'))
    # les memes boites, a l'octet de leurs flottants, que les `zones` du manifeste d'`aerodromes`
    assert ft.main(['f10tiles.py', 'aerodromes', 'Syria']) == 0
    man = _lire_manifeste(work, 'alt-syria-aerodromes')
    assert man['bases'] == ['BaseA', 'BaseB'] and len(man['zones']) == 2
    assert _boites_du_geojson(doc) == man['zones']
    assert [json.dumps(b) for b in _boites_du_geojson(doc)] == [json.dumps(b) for b in man['zones']]
    assert list(man)[:7] == ['layer', 'theatre', 'zone', 'zoom', 'format', 'bases', 'zones']
    # la boite est celle de la couverture de la mosaique
    proj = ft._projection('Syria')
    from render import georef
    for nom, boite in zip(('BaseA', 'BaseB'), man['zones']):
        g = georef.georef_from_base(georef.load_base_json(racine / nom))
        o, s, e, n = ft._couverture_lonlat(g, proj).bounds
        assert boite == [s, o, n, e]
    # et le fichier sert tel quel d'emprise : la passe a ses zones, dans l'ordre
    cfg_args = args('plan', 'Syria', couche='sat', zoom=17, emprise=chemin, nom='aerodromes')
    z = ft.Zone(ft._parser().parse_args(ft._recoller_rectangle(cfg_args[1:])))
    assert z.zones == man['zones']


def test_zones_aerodromes_sortie_choisie_et_bases_nommees(deux_bases, tmp_path):
    work, racine, monde = deux_bases
    sortie = tmp_path / 'nouveau' / 'dossier' / 'z.geojson'
    assert ft.main(['f10tiles.py', 'zones-aerodromes', 'Syria', 'BaseB', '--sortie', str(sortie)]) == 0
    doc = json.loads(sortie.read_text(encoding='utf-8'))
    assert [f['properties']['nom'] for f in doc['features']] == ['BaseB']
    assert not (work / 'out' / 'tuiles' / 'zones-aerodromes-syria.geojson').exists()


def test_zones_aerodromes_ignore_les_bases_que_aerodromes_ignore(deux_bases):
    """Une base sans mosaique, une base dont la mosaique n'a pas la taille de base.json : ignorees, comme par `aerodromes`."""
    work, racine, monde = deux_bases
    _ecrire_base(racine, 'BaseSans', 219500.0, -49000.0, 0.45, 2000, 1560, monde)
    (racine / 'BaseSans' / 'mosaic.png').unlink()
    _ecrire_base(racine, 'BaseGrande', 219500.0, -50000.0, 0.45, 2000, 1560, monde)
    bj = json.loads((racine / 'BaseGrande' / 'base.json').read_text(encoding='utf-8'))
    bj['mosaic_px'] = [2100, 1560]
    (racine / 'BaseGrande' / 'base.json').write_text(json.dumps(bj), encoding='utf-8')
    noms = ['BaseA', 'BaseSans', 'BaseGrande', 'BaseB']
    assert ft.main(['f10tiles.py', 'zones-aerodromes', 'Syria', *noms]) == 0
    doc = json.loads((work / 'out' / 'tuiles' / 'zones-aerodromes-syria.geojson').read_text(encoding='utf-8'))
    assert [f['properties']['nom'] for f in doc['features']] == ['BaseA', 'BaseB']
    assert ft.main(['f10tiles.py', 'aerodromes', 'Syria', *noms]) == 0
    man = _lire_manifeste(work, 'alt-syria-aerodromes')
    assert man['bases'] == ['BaseA', 'BaseB'] and _boites_du_geojson(doc) == man['zones']


def test_zones_aerodromes_refuse_s_il_ne_reste_aucune_base(deux_bases, capsys):
    work, racine, monde = deux_bases
    _ecrire_base(racine, 'BaseSans', 219500.0, -49000.0, 0.45, 2000, 1560, monde)
    (racine / 'BaseSans' / 'mosaic.png').unlink()
    with pytest.raises(SystemExit) as e:
        ft.main(['f10tiles.py', 'zones-aerodromes', 'Syria', 'BaseSans'])
    assert e.value.code == 2 and 'ERROR' in capsys.readouterr().err
    assert not (work / 'out' / 'tuiles' / 'zones-aerodromes-syria.geojson').exists()
    with pytest.raises(SystemExit) as e:                                   # un dossier de theatre introuvable
        ft.main(['f10tiles.py', 'zones-aerodromes', 'Caucasus'])
    assert e.value.code == 2


# ------------------------------------------------------------------ le point de controle du mode

def test_point_controle_mode_syria_est_hmed16(cfg):
    cfg()
    assert ft.POINTS_CONTROLE_MODE == {'syria': 'HMed16', 'afghanistan': 'Kabul'} and ft.ZOOM_CONTROLE_MODE == 15
    p = ft.point_controle_mode('Syria', 0.0, 0.0)                      # (x, z) ne compte pas : le point est fixe
    assert p['airfield'] == 'HMed16'
    assert p['x'] == pytest.approx(-35051.175781, abs=1e-6) and p['z'] == pytest.approx(74810.96875, abs=1e-6)
    assert p['alt_m'] == pytest.approx(7825, abs=1.0)
    assert ft.point_controle_mode('Syria', 200000.0, -40000.0) == p
    lat, _ = ft._projection('Syria').to_latlon(p['x'], p['z'])
    assert p['alt_m'] == T.altitude_commandee(T.mpp_tuile(15, float(lat)))


def test_point_controle_mode_theatre_absent_de_la_table_prend_l_aerodrome_le_plus_proche(cfg):
    cfg()
    x, z = 11000.0, 560000.0
    nom, ax, az = ft._terrain_aerodrome_proche('Caucasus', x, z)
    p = ft.point_controle_mode('Caucasus', x, z)
    assert p['airfield'] == nom
    assert p['x'] == pytest.approx(ax + f10capture.MARGIN_ZONE_M) and p['z'] == pytest.approx(az - f10capture.MARGIN_ZONE_M)
    assert math.isfinite(p['alt_m']) and 7000 < p['alt_m'] < 9000


def test_point_controle_mode_aerodrome_absent_des_donnees_du_jeu(cfg, monkeypatch):
    cfg()
    monkeypatch.setitem(ft.POINTS_CONTROLE_MODE, 'syria', 'Inexistant')
    with pytest.raises(f10capture.AskCdP) as e:
        ft.point_controle_mode('Syria', 0.0, 0.0)
    assert 'Inexistant' in str(e.value)


# ------------------------------------------------------------------ `_etalonner` : la prise du mode

def _passe_planifiee(couche='alt', theatre='Syria', rectangle='35.00,36.00,35.02,36.02'):
    z = ft.Zone(ft._parser().parse_args(ft._recoller_rectangle(args('plan', theatre, couche=couche, zoom=15, rectangle=rectangle)[1:])))
    return z, ft.assurer_grille(z)


def test_etalonner_prend_le_point_de_controle_en_premier(cfg, monkeypatch):
    cfg(ecran=ECRAN_MOYEN)
    dcs = FauxDcs(Monde('bruit'), ECRAN_MOYEN).installer(monkeypatch)
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('alt', 0.5, 100.0))
    z, g = _passe_planifiee()
    cal = ft._etalonner(z, g)
    p = ft.point_controle_mode('Syria', 0.0, 0.0)
    assert dcs.prises[0] == (round(p['x'] + ft.DECALAGE_CONTROLE_MODE_M, 3), round(p['z'], 3), round(p['alt_m'], 1))   # le decalage d'abord
    assert dcs.prises[1] == (round(p['x'], 3), round(p['z'], 3), round(p['alt_m'], 1))      # puis le point de controle, avant l'etalonnage
    assert dcs.prises[1][2] != round(g['commanded_alt_m'], 1) and len(dcs.prises) == 9        # et pas a l'altitude de la passe
    assert dcs.prises[2] == dcs.prises[0]                                                     # un second decalage avant l'etalonnage (12 ter)
    assert all(q[2] == round(g['commanded_alt_m'], 1) for q in dcs.prises[3:])
    mode_png = z.dossier / cal['folder'] / 'mode.png'
    assert mode_png.is_file() and cal['mode_image'] == 'mode.png' and cal['mode_airfield'] == 'HMed16'
    assert cal['mode_alt_m'] == pytest.approx(p['alt_m']) and cal['mode'] == 'alt' and (cal['aplat'], cal['saturation']) == (0.5, 100.0)
    assert cal['airfield'] != 'HMed16'                              # l'etalonnage reste a l'aerodrome le plus proche du centre


def test_etalonner_un_monde_sat_refuse_une_passe_alt(cfg, monkeypatch):
    cfg(ecran=ECRAN_REEL)
    dcs = FauxDcs(Monde('alt'), ECRAN_REEL, bruit_cols=3440).installer(monkeypatch)          # la texture du Sat
    z, g = _passe_planifiee('alt')
    with pytest.raises(f10capture.AskCdP) as e:
        ft._etalonner(z, g)
    msg = str(e.value)
    assert msg.startswith('the F10 map is in sat mode (flat share ') and 'instead of alt' in msg and 'select ALT' in msg
    assert msg.endswith(f'; image {z.dossier / "etalonnage_001" / "mode.png"}, point HMed16')
    assert 'mode.png' in msg and 'HMed16' in msg
    assert (z.dossier / 'etalonnage_001' / 'mode.png').is_file() and len(dcs.prises) == 2       # decalage et point de controle, aucune prise de l'etalonnage


def test_etalonner_une_prise_non_stable_au_point_de_controle_est_illisible(cfg, monkeypatch):
    cfg(ecran=ECRAN_MOYEN)
    dcs = FauxDcs(Monde('bruit'), ECRAN_MOYEN).installer(monkeypatch)
    reel = f10capture.move_and_stabilize
    monkeypatch.setattr(f10capture, 'move_and_stabilize', lambda x, z, alt, *a, **k: (reel(x, z, alt, *a, **k)[0], 10.2, 4, False, (x, z, alt)))
    z, g = _passe_planifiee()
    with pytest.raises(f10capture.AskCdP) as e:
        ft._etalonner(z, g)
    assert str(e.value).startswith('cannot read the map mode: the image at the check point (HMed16) is still changing')
    assert len(dcs.prises) == 2 and not (z.dossier / 'etalonnage_001' / 'mode.png').exists()


def test_etalonner_lit_le_mode_une_seule_fois_sur_mode_png(cfg, monkeypatch):
    """Une seule lecture du mode, sur l'image recadree enregistree sous mode.png ; `calib/nw_c0.png` n'y est pour rien."""
    cfg(ecran=ECRAN_MOYEN)
    FauxDcs(Monde('bruit'), ECRAN_MOYEN).installer(monkeypatch)
    lus = []
    monkeypatch.setattr(T, 'mode_de_image', lambda img: (lus.append(img), ('alt', 0.5, 100.0))[1])
    z, g = _passe_planifiee()
    cal = ft._etalonner(z, g)
    assert len(lus) == 1
    assert (lus[0] == f10capture.load_png(z.dossier / cal['folder'] / 'mode.png')).all()
    assert (lus[0].shape[1], lus[0].shape[0]) == tuple(f10capture.usable_px())


def test_etalonner_deux_fois_de_suite_apres_un_refus_du_mode(cfg, monkeypatch):
    """Un refus de mode laisse la camera au point de controle : l'execution suivante ne doit pas voir une image inchangee."""
    cfg(ecran=ECRAN_MOYEN)
    dcs = FauxDcs(Monde('bruit'), ECRAN_MOYEN).installer(monkeypatch)
    z, g = _passe_planifiee()
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('sat', 0.1, 50.0))                 # la carte est en Sat, la passe est Alt
    with pytest.raises(f10capture.AskCdP, match='instead of alt'):
        ft._etalonner(z, g)
    p = ft.point_controle_mode('Syria', 0.0, 0.0)
    assert dcs.cam == (p['x'], p['z'], p['alt_m']) and len(dcs.prises) == 2                  # la camera est restee au point de controle
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('alt', 0.5, 100.0))                # le mode est pose : meme passe, meme point
    cal = ft._etalonner(z, g)
    assert cal['mode'] == 'alt' and cal['folder'] == 'etalonnage_002'                        # pas « illisible » : jusqu'a l'etalonnage
    xyz = [(q[0], q[1], q[2]) for q in dcs.prises[2:]]
    assert xyz[0] == (round(p['x'] + ft.DECALAGE_CONTROLE_MODE_M, 3), round(p['z'], 3), round(p['alt_m'], 1))   # decalage
    assert xyz[1] == (round(p['x'], 3), round(p['z'], 3), round(p['alt_m'], 1))                                    # point de controle
    assert xyz[2] == xyz[0]                                                                                        # decalage
    assert len(xyz) == 9 and all(q[2] == round(g['commanded_alt_m'], 1) for q in xyz[3:])                        # puis l'etalonnage


def test_etalonner_la_prise_de_decalage_est_ignoree(cfg, monkeypatch):
    """Son image n'est ni lue ni enregistree et son resultat (non stable) est ignore ; elle a calme_s, pas la prise du mode."""
    cfg(ecran=ECRAN_MOYEN)
    FauxDcs(Monde('bruit'), ECRAN_MOYEN).installer(monkeypatch)
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('alt', 0.5, 100.0))
    reel = f10capture.move_and_stabilize
    appels = []

    def mesure(x, z, alt, *a, **k):
        r = reel(x, z, alt, *a, **k)
        appels.append((x, k.get('calme_s')))
        return (r[0], r[1], r[2], False, r[4]) if len(appels) == 1 else r                  # le decalage sort « non stable »
    monkeypatch.setattr(f10capture, 'move_and_stabilize', mesure)
    z, g = _passe_planifiee()
    cal = ft._etalonner(z, g)
    p = ft.point_controle_mode('Syria', 0.0, 0.0)
    assert appels[0] == (p['x'] + 2000.0, ft.CALME_S) and appels[1] == (p['x'], None)
    assert ft.DECALAGE_CONTROLE_MODE_M == 2000.0 and cal['mode'] == 'alt'
    assert len(list((z.dossier / cal['folder']).glob('*.png'))) == 1                        # seule mode.png : rien du decalage


def test_couche_refuse_un_nom_de_passe_hors_de_la_regle_de_nom(quatre_passes, capsys):
    for nom in ('../large', 'a b', 'large.json'):
        _refus(quatre_passes, capsys, ['large', nom], None, nom, 'allowed')


# ------------------------------------------------------------------ regle 12 ter : l'etalonnage apres la prise du mode (vrai `calibrate`)

def _rectangle_autour(theatre, x, z, demi_deg=0.01):
    lat, lon = ft._projection(theatre).to_latlon(x, z)
    return f'{float(lat) - demi_deg:.5f},{float(lon) - demi_deg:.5f},{float(lat) + demi_deg:.5f},{float(lon) + demi_deg:.5f}'


PAS_IMAGE_S = 1.0       # temps simule ecoule par image grabee : environ le cout reel d'un grab plein ecran du faux DCS (1,2 s)


class HorlogeSim:
    """Temps simule pour f10capture : `sleep` avance l'horloge, aucune attente reelle (copie de test_tuiles_capture)."""

    def __init__(self):
        self.t = 0.0

    def perf_counter(self):
        return self.t

    def sleep(self, s):
        self.t += s


def _horloge_simulee(monkeypatch):
    """Pose une horloge simulee sur f10capture et f10tiles : les delais de `calibrate` ne dependent plus de la vitesse de la machine."""
    horloge = HorlogeSim()
    monkeypatch.setattr(f10capture, 'time', types.SimpleNamespace(perf_counter=horloge.perf_counter, sleep=horloge.sleep))
    monkeypatch.setattr(ft, '_horloge', horloge.perf_counter)
    grab_faux = f10capture.grab                                       # a appeler apres `installer` : chaque image avance l'horloge

    def grab_chronometre():
        horloge.t += PAS_IMAGE_S
        return grab_faux()
    monkeypatch.setattr(f10capture, 'grab', grab_chronometre)
    return horloge


def _etalonner_vrai(cfg, monkeypatch, theatre, nom_aerodrome):
    """`_etalonner` d'une passe z15 sur un petit rectangle autour de l'aerodrome `nom_aerodrome`, faux DCS et vrai `calibrate`."""
    cfg(ecran=ECRAN_REEL)
    dcs = FauxDcs(Monde('bruit', graine=3), ECRAN_REEL).installer(monkeypatch)
    _horloge_simulee(monkeypatch)
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('alt', 0.5, 100.0))
    ax, az = ft._terrain_aerodrome_nomme(theatre, nom_aerodrome)
    z, g = _passe_planifiee('alt', theatre, _rectangle_autour(theatre, ax, az))
    xs, zs = [c['x'] for c in g['cases']], [c['z'] for c in g['cases']]
    assert ft._terrain_aerodrome_proche(theatre, (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2)[0] == nom_aerodrome
    return dcs, z, g, ft._etalonner(z, g)


def _verifier_ordre_des_prises(dcs, theatre, g, cal):
    p = ft.point_controle_mode(theatre, *(cal_centre(g)))
    decale = (round(p['x'] + ft.DECALAGE_CONTROLE_MODE_M, 3), round(p['z'], 3), round(p['alt_m'], 1))
    controle = (round(p['x'], 3), round(p['z'], 3), round(p['alt_m'], 1))
    assert dcs.prises[:3] == [decale, controle, decale]                      # decalage, controle, decalage
    assert len(dcs.prises) == 9 and all(q[2] == round(g['commanded_alt_m'], 1) for q in dcs.prises[3:])   # puis les 6 de l'etalonnage
    assert dcs.prises[3] != controle


def cal_centre(g):
    xs, zs = [c['x'] for c in g['cases']], [c['z'] for c in g['cases']]
    return (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2


def test_etalonner_syria_z15_sur_hmed16_va_au_bout(cfg, monkeypatch):
    """L'aerodrome d'etalonnage est celui du point de controle : sans le second decalage, la premiere prise de `calibrate` ne voit rien."""
    dcs, z, g, cal = _etalonner_vrai(cfg, monkeypatch, 'Syria', 'HMed16')
    assert cal['airfield'] == cal['mode_airfield'] == 'HMed16'
    assert cal['mpp'] == pytest.approx(T.mpp_camera(g['commanded_alt_m']), rel=0.005)             # l'echelle est acceptee
    _verifier_ordre_des_prises(dcs, 'Syria', g, cal)


def test_etalonner_caucasus_z15_sur_un_aerodrome_va_au_bout(cfg, monkeypatch):
    """Hors de la table : le repli prend l'aerodrome le plus proche du centre, qui est aussi celui de l'etalonnage."""
    dcs, z, g, cal = _etalonner_vrai(cfg, monkeypatch, 'Caucasus', 'Kobuleti')
    assert cal['airfield'] == cal['mode_airfield'] == 'Kobuleti'
    assert cal['mpp'] == pytest.approx(T.mpp_camera(g['commanded_alt_m']), rel=0.005)
    _verifier_ordre_des_prises(dcs, 'Caucasus', g, cal)


def test_etalonner_sans_le_second_decalage_l_etalonnage_echoue(cfg, monkeypatch):
    """Contre-epreuve : la prise de la regle 12 ter est celle qui evite « image non stable » ; sans elle, `calibrate` echoue."""
    reel = f10capture.move_and_stabilize
    appels = []

    def sans_second_decalage(x, z, alt, *a, **k):
        appels.append(1)
        if len(appels) == 3 and k.get('calme_s'):                                             # le second decalage : on ne le prend pas
            return None, 0.0, 0, True, (x, z, alt)
        return reel(x, z, alt, *a, **k)
    cfg(ecran=ECRAN_REEL)
    FauxDcs(Monde('bruit', graine=3), ECRAN_REEL).installer(monkeypatch)
    _horloge_simulee(monkeypatch)
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('alt', 0.5, 100.0))
    monkeypatch.setattr(f10capture, 'move_and_stabilize', sans_second_decalage)
    ax, az = ft._terrain_aerodrome_nomme('Syria', 'HMed16')
    z, g = _passe_planifiee('alt', 'Syria', _rectangle_autour('Syria', ax, az))
    with pytest.raises(f10capture.AskCdP, match='not stable'):
        ft._etalonner(z, g)


def test_couche_refuse_un_min_natif_au_dela_du_max(quatre_passes, capsys):
    """Premiere passe dont `tiles_per_zoom` ne commence qu'au-dela de son zoom cible."""
    def modifier(o):
        p, m = _manifeste_de(o, 'large')
        m['tiles_per_zoom'] = {'14': 3, '15': 3}
        p.write_text(json.dumps(m), encoding='utf-8')
    _refus(quatre_passes, capsys, ['large', 'syria'], modifier, 'large', 'is above its target zoom')


@pytest.mark.parametrize('zones', [{}, '', 0])
def test_couche_refuse_des_zones_mal_typees(quatre_passes, capsys, zones):
    def modifier(o):
        p, m = _manifeste_de(o, 'bati')
        m['zones'] = zones
        p.write_text(json.dumps(m), encoding='utf-8')
    _refus(quatre_passes, capsys, ['large', 'syria', 'bati'], modifier, 'bati', 'unreadable zones in the manifest')


def test_couche_une_liste_de_zones_vide_est_pas_de_zones(quatre_passes):
    p, m = _manifeste_de(quatre_passes, 'bati')
    m['zones'] = []
    p.write_text(json.dumps(m), encoding='utf-8')
    assert _couche('large', 'syria', 'bati') == 0
    doc = json.loads((quatre_passes / 'alt-syria.tuiles.json').read_text(encoding='utf-8'))
    assert 'zones' not in doc['passages'][2]
