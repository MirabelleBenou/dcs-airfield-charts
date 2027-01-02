"""Tests de layers/complete_edition.py sur une petite edition et des petits fichiers .sup5 et .mgt fabriques par le test
(aucun fichier du jeu) : python3 -B -m pytest layers/tests/test_complete_edition.py"""
import dataclasses
import gzip
import hashlib
import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import complete_edition as C   # noqa: E402
import test_sup5 as S          # noqa: E402

COMMIT = 'a' * 40
THEATRE = 'Caucasus'
# x, y (metres DCS), longueur, largeur, cap (degres) ; les deuxieme et troisieme ont des differences negatives
BATIMENTS = [(-100000, 600000, 40, 20, 0), (-100500, 600300, 31, 12, 90), (-101000, 599000, 25, 25, 217)]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def faire_sup5(nom='ELT'):
    """Une couche, un groupe : une route et deux blocs `nom` qui se suivent (une seule ligne), un autre a part."""
    pool = S.PoolBuilder()
    blocs = [S.bloc_sup5(pool, 'Road', 5, 'LINELIST', [(0, 0, 0), (10, 0, 0)], [0, 1]),
             S.bloc_sup5(pool, nom, 8, 'LINELIST', [(0, 0, 0), (100, 0, 0)], [0, 1]),
             S.bloc_sup5(pool, nom, 8, 'LINELIST', [(100, 0, 0), (200, 0, 50)], [0, 1]),
             S.bloc_sup5(pool, nom, 8, 'LINELIST', [(0, 0, 500), (0, 0, 900)], [0, 1])]
    boite = (-100000.0, 0.0, 600000.0, -99800.0, 0.0, 600900.0)
    groupe = struct.pack('<16f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -100000, 0, 600000, 1)
    groupe += struct.pack('<6f', 0, 0, 0, 200, 0, 900) + struct.pack('<II', len(blocs), 0) + b''.join(blocs)
    f0 = pool.add(struct.pack('<I', 0))
    f1 = pool.add(struct.pack('<6f', *boite))
    f2 = pool.add(struct.pack('<6fII4I', *boite, 0, 1, *(0xFFFFFFFF,) * 4))
    couche = struct.pack('<III', 0, 1, 0) + groupe
    couche += b''.join(struct.pack('<Q', 1) + S.u48(f) for f in (f0, f1, f2)) + struct.pack('<I', 0)
    pad = -(0x5c + len(couche)) % 8
    tete = struct.pack('<III', 2, 48, 0x5c + len(couche) + pad) + b'\0' * 20 + S.s('landscape5::sup5File')
    tete += struct.pack('<I', 0) + struct.pack('<6f', *(S.FLT_MAX,) * 3, *(-S.FLT_MAX,) * 3) + struct.pack('<II', 1, 0)
    return tete + couche + b'\0' * pad + bytes(pool.buf)


def varint(v):
    z = (v << 1) if v >= 0 else ((-v) << 1) - 1
    out = bytearray()
    while z >= 0x80:
        out.append(z & 0x7f | 0x80)
        z >>= 7
    out.append(z)
    return bytes(out)


def faire_mgt(theatre=THEATRE, version=2, nom_section='buildings', faux_crc=False, en_trop=0, coupe=False):
    x, y, long_, larg, cap = map(list, zip(*BATIMENTS))
    differences = [[c[0]] + [b - a for a, b in zip(c, c[1:])] for c in (x, y)]
    brut = b''.join(varint(v) for col in (*differences, long_, larg, cap) for v in col) + varint(1) * en_trop
    if coupe:
        brut += b'\x80'
    sections, corps = [], b''
    for nom, contenu in (('ground', b'sol' * 10), (nom_section, brut)):
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        d = c.compress(contenu) + c.flush()
        sections.append({'name': nom, 'bytes': len(d), 'rawBytes': len(contenu), 'crc32': zlib.crc32(d)})
        corps += d
    sections[-1]['count'] = len(BATIMENTS)
    if faux_crc:
        sections[-1]['crc32'] ^= 1
    entete = json.dumps({'theatre': theatre, 'sections': sections}).encode()
    return b'DMGT' + struct.pack('<II', version, len(entete)) + b'\0' * 4 + entete + corps


def carre(lon, lat, demi):
    coins = [(lon - demi, lat - demi), (lon + demi, lat - demi), (lon + demi, lat + demi), (lon - demi, lat + demi)]
    return '[' + ','.join(f'[{x:.7f},{y:.7f}]' for x, y in coins + coins[:1]) + ']'


def faire_eau(*pieces):
    """eau.geojson.gz de `pieces` (type, anneau exterieur, trous...), ecrit comme ecrire.ecrire_polygones."""
    parts = [f'{{"type":"Feature","id":{i},"properties":{{"id":{i},"type":"{typ}"}},'
             f'"geometry":{{"type":"Polygon","coordinates":[{",".join(anneaux)}]}}}}'
             for i, (typ, *anneaux) in enumerate(pieces, 1)]
    return C.comprimer('{"type":"FeatureCollection","features":[' + ',\n'.join(parts) + ']}\n')


KARKINIT = carre(33.0, 45.8, 0.2)    # autour du point de mer du Caucase
AILLEURS = carre(40.0, 43.0, 0.1)


def faire_edition(dossier, sup5_octets):
    dossier.mkdir()
    contenus = {'routes.geojson.gz': gzip.compress(b'routes', mtime=0), 'noms.csv': b'nom,lat,lon,type\nA,1,2,\n',
                'eau.geojson.gz': faire_eau(('mer', KARKINIT))}
    for nom, b in contenus.items():
        (dossier / nom).write_bytes(b)
    m = {'contrat': 'couches-dcs-v1.4', 'theatre': 'caucasus', 'edition': dossier.name,
         'dcs': {'version': '2.9', 'terrain': THEATRE},
         'sources': [{'fichier': f'map/{THEATRE}.sup5', 'octets': len(sup5_octets), 'sha256': sha(sup5_octets)}],
         'projection': {'theatre': THEATRE}, 'outil': {'depot': 'dcs-airfield-charts', 'chemin': 'layers', 'commit': 'b' * 40},
         'classes': {}, 'agglomerations': 'polygones',
         'fichiers': [{'nom': n, 'octets': len(b), 'sha256': sha(b), 'elements': 1} for n, b in contenus.items()],
         'relief': None}
    (dossier / 'MANIFESTE.json').write_text(json.dumps(m, indent=1) + '\n', encoding='utf-8')
    return m


class Cas:
    def __init__(self, racine, nom_couche='ELT'):
        self.racine = racine
        self.edition = racine / 'depart'
        self.sup5 = racine / f'{THEATRE}.sup5'
        self.terrain = racine / f'{THEATRE}-essai.mgt'
        self.sortie = racine / 'caucasus-20270101'
        self.sup5.write_bytes(faire_sup5(nom_couche))
        self.terrain.write_bytes(faire_mgt())
        self.manifeste = faire_edition(self.edition, self.sup5.read_bytes())

    def argv(self, sortie=None):
        return ['--edition', str(self.edition), '--sup5', str(self.sup5), '--terrain', str(self.terrain),
                '--sortie', str(sortie or self.sortie)]


@pytest.fixture
def cas(tmp_path, monkeypatch):
    monkeypatch.setattr(C.F, 'commit_du_depot', lambda racine, jeu: COMMIT)
    return Cas(tmp_path)


def features(chemin):
    with gzip.open(chemin) as fh:
        return json.loads(fh.read())['features']


def refuse(cas, capsys, mot):
    assert C.main(cas.argv()) == 2
    err = capsys.readouterr().err
    assert err.startswith('refus : ') and mot in err, err
    assert not cas.sortie.exists()


# ----------------------------------------------------------------------------- sortie

def test_les_fichiers_de_depart_sont_copies_a_l_octet(cas):
    assert C.main(cas.argv()) == 0
    for f in cas.manifeste['fichiers']:
        assert (cas.sortie / f['nom']).read_bytes() == (cas.edition / f['nom']).read_bytes()
    assert sorted(p.name for p in cas.sortie.iterdir()) == sorted(
        ['MANIFESTE.json', 'routes.geojson.gz', 'noms.csv', C.EAU, C.LIGNES, C.BATIMENTS])


def test_deux_passages_donnent_les_memes_octets(cas):
    un = cas.racine / 'un' / 'caucasus-20270101'
    deux = cas.racine / 'deux' / 'caucasus-20270101'
    assert C.main(cas.argv(un)) == 0 and C.main(cas.argv(deux)) == 0
    for p in un.iterdir():
        assert p.read_bytes() == (deux / p.name).read_bytes(), p.name


def test_manifeste_cle_par_cle(cas):
    assert C.main(cas.argv()) == 0
    avant = cas.manifeste
    texte = (cas.sortie / 'MANIFESTE.json').read_text(encoding='utf-8')
    m = json.loads(texte)
    assert texte.endswith('}\n')
    assert list(m) == list(avant)
    assert m['contrat'] == 'couches-dcs-v1.5' and m['edition'] == 'caucasus-20270101'
    assert m['outil'] == {**avant['outil'], 'commit': COMMIT}
    mgt = cas.terrain.read_bytes()
    assert m['sources'] == avant['sources'] + [{'fichier': 'dcs-mission-generator/data/terrain/Caucasus-essai.mgt',
                                                'octets': len(mgt), 'sha256': sha(mgt)}]
    assert m['fichiers'][:3] == avant['fichiers']
    assert [f['nom'] for f in m['fichiers'][3:]] == [C.LIGNES, C.BATIMENTS]
    for f, n in zip(m['fichiers'][3:], (2, 3)):
        b = (cas.sortie / f['nom']).read_bytes()
        assert list(f) == ['nom', 'octets', 'sha256', 'elements']
        assert (f['octets'], f['sha256'], f['elements']) == (len(b), sha(b), n)
    for cle in ('theatre', 'dcs', 'projection', 'classes', 'agglomerations', 'relief'):
        assert m[cle] == avant[cle], cle


def test_lignes_electriques(cas):
    assert C.main(cas.argv()) == 0
    lignes = features(cas.sortie / C.LIGNES)
    assert [f['properties'] for f in lignes] == [{'id': 1, 'couleur': '8', 'bloc': 1}, {'id': 2, 'couleur': '8', 'bloc': 3}]
    assert list(lignes[0]['properties']) == ['id', 'couleur', 'bloc']
    assert [f['geometry']['type'] for f in lignes] == ['LineString'] * 2
    assert [len(f['geometry']['coordinates']) for f in lignes] == [3, 2]
    proj = C.J.importer_geo(C.RACINE).Projection.for_theatre(THEATRE)
    lat, lon = proj.to_latlon(-100000.0, 600000.0)
    assert lignes[0]['geometry']['coordinates'][0] == [float(f'{lon:.7f}'), float(f'{lat:.7f}')]


def test_batiments(cas):
    assert C.main(cas.argv()) == 0
    polys = features(cas.sortie / C.BATIMENTS)
    assert [f['properties'] for f in polys] == [{'id': 1}, {'id': 2}, {'id': 3}]
    proj = C.J.importer_geo(C.RACINE).Projection.for_theatre(THEATRE)
    for f, (x, y, longueur, largeur, _cap) in zip(polys, BATIMENTS):
        assert f['geometry']['type'] == 'Polygon' and len(f['geometry']['coordinates']) == 1
        anneau = f['geometry']['coordinates'][0]
        assert len(anneau) == 5 and anneau[0] == anneau[-1]
        aire = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(anneau, anneau[1:]))
        assert aire > 0                                    # sens trigonometrique
        coins = [proj.to_xz(la, lo) for lo, la in anneau[:4]]
        assert sum(c[0] for c in coins) / 4 == pytest.approx(x, abs=0.2)
        assert sum(c[1] for c in coins) / 4 == pytest.approx(y, abs=0.2)
        cotes = sorted(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for a, b in zip(coins, coins[1:] + coins[:1]))
        assert cotes == pytest.approx(sorted([longueur, longueur, largeur, largeur]), abs=0.3)
    # premier batiment, cap 0 : le premier coin est au nord (+ longueur / 2) et a l'est (+ largeur / 2)
    lat, lon = proj.to_latlon(-99980.0, 600010.0)
    assert polys[0]['geometry']['coordinates'][0][0] == [float(f'{lon:.6f}'), float(f'{lat:.6f}')]


def test_sans_ligne_elt_pas_de_fichier(cas, capsys):
    (cas.racine / 'sans').mkdir()
    cas2 = Cas(cas.racine / 'sans', 'Line')
    assert C.main(cas2.argv()) == 0
    assert f'pas de {C.LIGNES}' in capsys.readouterr().out
    assert not (cas2.sortie / C.LIGNES).exists()
    m = json.loads((cas2.sortie / 'MANIFESTE.json').read_text(encoding='utf-8'))
    assert [f['nom'] for f in m['fichiers']][3:] == [C.BATIMENTS]


# ----------------------------------------------------------------------------- mer

def poser_eau(cas, octets):
    """Remplace l'eau de l'edition de depart et son entree au manifeste ; renvoie le manifeste."""
    (cas.edition / C.EAU).write_bytes(octets)
    m = cas.manifeste
    entree = next(f for f in m['fichiers'] if f['nom'] == C.EAU)
    entree['octets'], entree['sha256'] = len(octets), sha(octets)
    (cas.edition / 'MANIFESTE.json').write_text(json.dumps(m, indent=1) + '\n', encoding='utf-8')
    return m


def test_seul_le_type_de_la_piece_designee_change(cas):
    depart = faire_eau(('lac', AILLEURS), ('lac', KARKINIT))
    avant = poser_eau(cas, depart)
    assert C.main(cas.argv()) == 0
    b = (cas.sortie / C.EAU).read_bytes()
    texte = gzip.decompress(depart).decode('utf-8')
    attendu = texte.replace('{"id":2,"type":"lac"}', '{"id":2,"type":"mer"}')
    assert attendu != texte and gzip.decompress(b).decode('utf-8') == attendu
    assert b == C.comprimer(attendu)
    m = json.loads((cas.sortie / 'MANIFESTE.json').read_text(encoding='utf-8'))
    assert [f['nom'] for f in m['fichiers']][:3] == [f['nom'] for f in avant['fichiers']]
    assert m['fichiers'][2] == {**avant['fichiers'][2], 'octets': len(b), 'sha256': sha(b)}
    assert m['fichiers'][:2] == avant['fichiers'][:2]


@pytest.mark.parametrize('theatre_sans_point, typ', [(False, 'mer'), (True, 'lac')])
def test_rien_a_changer_l_eau_reste_a_l_octet(cas, monkeypatch, theatre_sans_point, typ):
    if theatre_sans_point:
        monkeypatch.setitem(C.T.THEATRES, THEATRE, dataclasses.replace(C.T.CAUCASUS, mers=()))
    # un gzip d'un autre niveau : une recompression se verrait
    depart = gzip.compress(gzip.decompress(faire_eau((typ, KARKINIT))), compresslevel=1, mtime=0)
    avant = poser_eau(cas, depart)
    assert C.main(cas.argv()) == 0
    assert (cas.sortie / C.EAU).read_bytes() == depart
    m = json.loads((cas.sortie / 'MANIFESTE.json').read_text(encoding='utf-8'))
    assert m['fichiers'][:3] == avant['fichiers']


@pytest.mark.parametrize('piece', [('lac', AILLEURS), ('lac', KARKINIT, carre(33.0, 45.8, 0.1))],
                         ids=['hors de l\'eau', 'dans un trou'])
def test_point_de_mer_refuse(cas, capsys, piece):
    poser_eau(cas, faire_eau(piece))
    refuse(cas, capsys, 'aucune piece')


# ----------------------------------------------------------------------------- refus

def test_fichier_de_depart_change_de_contenu(cas, capsys):
    (cas.edition / 'noms.csv').write_bytes(b'nom,lat,lon,type\nB,1,2,\n')          # meme taille
    refuse(cas, capsys, 'noms.csv')


def test_fichier_de_depart_change_de_taille(cas, capsys):
    m = json.loads((cas.edition / 'MANIFESTE.json').read_text())
    m['fichiers'][0]['octets'] += 1
    (cas.edition / 'MANIFESTE.json').write_text(json.dumps(m))
    refuse(cas, capsys, 'taille ou sha256')


def test_autre_contrat(cas, capsys):
    p = cas.edition / 'MANIFESTE.json'
    p.write_text(p.read_text().replace('couches-dcs-v1.4', 'couches-dcs-v1.5'))
    refuse(cas, capsys, 'contrat')


def test_autre_sup5(cas, capsys):
    cas.sup5.write_bytes(faire_sup5('Line'))
    refuse(cas, capsys, 'sha256')


@pytest.mark.parametrize('variante, mot', [
    ({'theatre': 'Syria'}, 'theatre'),
    ({'version': 3}, 'version'),
    ({'nom_section': 'towns'}, 'sans section buildings'),
    ({'faux_crc': True}, 'crc32'),
    ({'en_trop': 1}, '5 x 3'),
    ({'coupe': True}, 'coupe'),
])
def test_terrain_refuse(cas, capsys, variante, mot):
    cas.terrain.write_bytes(faire_mgt(**variante))
    refuse(cas, capsys, mot)


def test_la_sortie_existe(cas, capsys):
    cas.sortie.mkdir()
    assert C.main(cas.argv()) == 2
    assert 'existe deja' in capsys.readouterr().err
    assert list(cas.sortie.iterdir()) == []


def test_fichier_trop_gros(cas, capsys, monkeypatch):
    monkeypatch.setattr(C, 'MAX_OCTETS', 100)
    refuse(cas, capsys, 'Mio pour un fichier')


def test_arbre_modifie(tmp_path, monkeypatch, capsys):
    depot = tmp_path / 'depot'
    (depot / 'layers').mkdir(parents=True)
    (depot / 'render').mkdir()
    (depot / 'render' / 'geo.py').write_text('x = 1\n')

    def git(*args):
        subprocess.run(['git', '-C', str(depot), '-c', 'user.name=t', '-c', 'user.email=t@t', *args], check=True,
                       capture_output=True)

    git('init', '-q')
    git('add', '-A')
    git('commit', '-q', '-m', 'x')
    (depot / 'render' / 'geo.py').write_text('x = 2\n')
    cas = Cas(tmp_path)
    monkeypatch.setattr(C, 'RACINE', depot)
    refuse(cas, capsys, 'arbre modifie')
