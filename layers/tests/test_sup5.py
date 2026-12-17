"""Tests du decodeur sup5 / gn4 (pytest) : lecture d'un petit fichier fabrique selon FORMAT_SUP5.md et FORMAT_GN4.md ;
si les fichiers du jeu sont la, lecture sequentielle des trois theatres.

Aucun fichier du jeu n'est dans ce depot : ils sont lus sous `<DCS_CHARTS_SAMPLES>/dcs_install/Mods/terrains/<Theatre>/map/`
(DCS_CHARTS_SAMPLES : le dossier des echantillons, comme pour les autres tests du depot) ; sans eux, ces tests sont sautes."""
import os
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import couches   # noqa: E402
import gn4       # noqa: E402
import sup5      # noqa: E402

FLT_MAX = 3.4028234663852886e+38

# Nombre de blocs par nom, par theatre
ATTENDU = {
    'Syria': {'MGRS': 48617, 'Road': 6468, 'River': 2339, 'Rail': 509, 'Town': 299, 'ELT': 1814, 'GeoName': 520, 'Undef': 675},
    'GermanyColdWar': {'MGRS': 116778, 'Road': 5065, 'Town': 79, 'Building': 343, 'GeoName': 191},
    'Caucasus': {'MGRS': 76129, 'Road': 2997, 'River': 2590, 'Town': 227, 'Line': 46877, 'ELT': 1264, 'Runway': 12, 'Undef': 760},
}


def u48(v):
    return int(v).to_bytes(6, 'little')


def s(text):
    b = text.encode('latin-1')
    return struct.pack('<I', len(b)) + b


class PoolBuilder:
    def __init__(self):
        self.buf = bytearray()

    def add(self, data):
        off = len(self.buf)
        self.buf += data
        self.buf += b'\0' * (-len(self.buf) % 8)
        return off


def bloc_sup5(pool, name, color, prim, verts, idx, trailer=0):
    """Un couple (G, M) : verts = [(x, y, z)], idx = indices u32."""
    vb = b''.join(struct.pack('<3f', *v) for v in verts)
    ib = struct.pack(f'<{len(idx)}I', *idx)
    voff = pool.add(vb)
    ioff = pool.add(ib)
    code, per = sup5.PRIMITIVES[prim]
    g = struct.pack('<5I', 2, len(verts), 2, 1, 1) + b'\x50\x02\x00\x0c' + b'\0' * 5
    g += struct.pack('<Q', len(vb)) + u48(voff) + struct.pack('<I', 1) + s(prim) + bytes((code, 0, per, 0))
    g += struct.pack('<I', 1) + struct.pack('<Q', len(ib)) + u48(ioff) + struct.pack('<I', trailer)
    m = struct.pack('<I', 2) + s('Map4.0') + s(name) + struct.pack('<I', 2)
    m += s('colorIndex') + struct.pack('<II', 0, 1) + s(str(color))
    m += s('shaderDefine') + struct.pack('<II', 0, 1) + s('NODEFINITIONS')
    m += struct.pack('<II', 0xFFFFFFFF, 0)
    return g + m


def faire_sup5(origine=(2048.0, -4096.0)):
    """Un fichier a une couche, un groupe, trois blocs (Road LINELIST, Town TRI, MGRS LINELIST)."""
    pool = PoolBuilder()
    blocs = [
        bloc_sup5(pool, 'Road', 5, 'LINELIST', [(0, 0, 0), (10, 0, 0), (10, 0, 20)], [0, 1, 1, 2]),
        bloc_sup5(pool, 'Town', 4, 'TRI', [(0, 0, 0), (0, 0, 50), (50, 0, 0)], [0, 1, 2], trailer=0),
        bloc_sup5(pool, 'MGRS', 9, 'LINELIST', [(0, 0, 0), (100, 0, 0)], [0, 1]),
    ]
    ox, oz = origine
    box_local = (0.0, 0.0, 0.0, 100.0, 0.0, 50.0)
    group = struct.pack('<16f', 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, ox, 0, oz, 1)
    group += struct.pack('<6f', *box_local) + struct.pack('<II', len(blocs), 0)
    group += b''.join(blocs)
    f0 = pool.add(struct.pack('<I', 0))
    box_monde = (box_local[0] + ox, 0.0, box_local[2] + oz, box_local[3] + ox, 0.0, box_local[5] + oz)
    f1 = pool.add(struct.pack('<6f', *box_monde))
    f2 = pool.add(struct.pack('<6fII4I', *box_monde, 0, 1, *(0xFFFFFFFF,) * 4))
    layer = struct.pack('<III', 0, 1, 0) + group
    layer += struct.pack('<Q', 1) + u48(f0) + struct.pack('<Q', 1) + u48(f1) + struct.pack('<Q', 1) + u48(f2) + struct.pack('<I', 0)
    head_len = 0x5c
    pad = -(head_len + len(layer)) % 8
    pool_offset = head_len + len(layer) + pad
    head = struct.pack('<III', 2, 48, pool_offset) + b'\0' * 20 + s('landscape5::sup5File') + struct.pack('<I', 0)
    head += struct.pack('<6f', FLT_MAX, FLT_MAX, FLT_MAX, -FLT_MAX, -FLT_MAX, -FLT_MAX)
    head += struct.pack('<II', 1, 0)
    assert len(head) == head_len
    return head + layer + b'\0' * pad + bytes(pool.buf)


def faire_gn4():
    noms = [('Aleppo', 7, 130025.5, 115808.25, 10, 1), ('UU99', 5, -506591.9, -445333.0, 21, 0)]
    pool = PoolBuilder()
    recs = b''
    for nm, cat, x, z, style, flag in noms:
        off = pool.add(nm.encode() + b'\0')
        recs += struct.pack('<I3dIIIHIiI', 3, x, 0.0, z, cat, 0, off, 0, style, -1, flag)
    f0 = pool.add(struct.pack('<2I', 0, 1))
    f1 = pool.add(struct.pack('<12f', *([0.0] * 12)))
    f2 = pool.add(struct.pack('<6fII4I', 0, 0, 0, 1, 1, 1, 0, 2, *(0xFFFFFFFF,) * 4))
    foot = struct.pack('<I', 1) + struct.pack('<I', 0) + struct.pack('<Q', 2) + u48(f0) + struct.pack('<Q', 2) + u48(f1) + struct.pack('<Q', 1) + u48(f2)
    head = struct.pack('<III', 2, 48, 0) + b'\0' * 20 + s('landscape4::lGeoNamesFile') + struct.pack('<I', 2)
    head += struct.pack('<6f', FLT_MAX, FLT_MAX, FLT_MAX, -FLT_MAX, -FLT_MAX, -FLT_MAX) + struct.pack('<I', len(noms))
    body = head + recs + foot
    pad = -len(body) % 8
    pool_offset = len(body) + pad
    body = body[:8] + struct.pack('<I', pool_offset) + body[12:]
    return body + b'\0' * pad + bytes(pool.buf)


# ----------------------------------------------------------------------------- petit fichier fabrique

def test_sup5_fabrique_lu_jusqu_au_dernier_octet():
    data = faire_sup5()
    f = sup5.parse(data, 'fabrique.sup5')
    assert f.n_bytes == len(data)
    assert f.n_layers == 1 and len(f.groups) == 1 and len(f.objects) == 3
    assert [o.name for o in f.objects] == ['Road', 'Town', 'MGRS']
    assert [o.primitive for o in f.objects] == ['LINELIST', 'TRI', 'LINELIST']
    assert [o.params['colorIndex'] for o in f.objects] == ['5', '4', '9']
    assert list(f.objects[0].indices) == [0, 1, 1, 2]
    assert f.objects[0].n_vertices == 3
    assert f.groups[0].origin == (2048.0, -4096.0)
    # monde = local + translation
    assert sup5.world_vertices(f, f.objects[0]) == [(2048.0, -4096.0), (2058.0, -4096.0), (2058.0, -4076.0)]
    # pied : permutation, boite monde, arbre
    foot = f.footers[0]
    assert list(foot.group_order) == [0]
    assert foot.group_boxes[0] == (2048.0, 0.0, -4096.0, 2148.0, 0.0, -4046.0)
    assert foot.tree[0][6:8] == (0, 1)


def test_sup5_signature_fausse():
    data = bytearray(faire_sup5())
    data[0x24:0x2a] = b'xxxxxx'
    with pytest.raises(sup5.Sup5Error, match='signature'):
        sup5.parse(bytes(data), 'faux.sup5')


def test_sup5_fichier_tronque():
    data = faire_sup5()
    with pytest.raises(sup5.Sup5Error):
        sup5.parse(data[:-8], 'court.sup5')


def test_sup5_octets_en_trop():
    with pytest.raises(sup5.Sup5Error):
        sup5.parse(faire_sup5() + b'\0' * 8, 'long.sup5')


def test_sup5_matrice_non_identite():
    data = bytearray(faire_sup5())
    data[0x5c + 12 + 0:0x5c + 12 + 4] = struct.pack('<f', 2.0)      # f[0] du groupe
    with pytest.raises(sup5.Sup5Error, match='matrice'):
        sup5.parse(bytes(data), 'matrice.sup5')


def test_sup5_offset_de_pool_non_sequentiel():
    data = faire_sup5()
    # on decale l'offset du premier tableau de sommets de 8 : la lecture sequentielle doit refuser
    i = data.index(b'\x50\x02\x00\x0c') + 4 + 5 + 8
    bad = bytearray(data)
    bad[i:i + 6] = u48(8)
    with pytest.raises(sup5.Sup5Error, match='sequentielle'):
        sup5.parse(bytes(bad), 'trou.sup5')


# ----------------------------------------------------------------------------- gn4 fabrique

def test_gn4_fabrique():
    data = faire_gn4()
    g = gn4.parse(data, 'fabrique.gn4')
    assert g.n_bytes == len(data)
    assert [n.name for n in g.names] == ['Aleppo', 'UU99']
    assert (g.names[0].x, g.names[0].z, g.names[0].category, g.names[0].style, g.names[0].flag) == (130025.5, 115808.25, 7, 10, 1)
    assert list(g.layers[0].order) == [0, 1]
    assert g.layers[0].tree[0][6:8] == (0, 2)


def test_gn4_tronque():
    with pytest.raises(gn4.Gn4Error):
        gn4.parse(faire_gn4()[:-8], 'court.gn4')


# ----------------------------------------------------------------------------- construction des couches

def test_lignes_bout_a_bout():
    segs = [(0, (0, 0), (10, 0)), (1, (10, 0.05), (20, 0)), (2, (20, 0), (30, 5)), (3, (100, 100), (110, 100))]
    lignes, st = couches.construire_lignes(segs)
    assert len(lignes) == 2
    assert [len(p) for _, p in lignes] == [4, 2]           # trois segments reunis en une ligne de 4 sommets
    assert lignes[0][0] == 0
    assert st['segments_retenus'] == 4


def test_lignes_carrefour_ne_fusionne_pas():
    segs = [(0, (0, 0), (10, 0)), (1, (10, 0), (20, 0)), (2, (10, 0), (10, 10))]
    lignes, _ = couches.construire_lignes(segs)
    assert len(lignes) == 3


def test_polygone_carre_avec_trou():
    # carre de 100 m (deux triangles) : un anneau exterieur trigonometrique
    sq = [(0, ((0, 0), (0, 100), (100, 100))), (0, ((0, 0), (100, 100), (100, 0)))]
    polys, ouv, st = couches.construire_polygones(sq)
    assert len(polys) == 1 and not ouv and st['anneaux_ouverts'] == 0
    ring = polys[0][1][0][0]
    assert ring[0] == ring[-1] and len(ring) == 5
    assert abs(couches.aire_anneau(ring[:-1]) - 10000) < 1e-6


# ----------------------------------------------------------------------------- les fichiers du jeu

def _jeu():
    env = os.environ.get('DCS_CHARTS_SAMPLES')
    if env and (Path(env) / 'dcs_install' / 'Mods' / 'terrains').is_dir():
        return Path(env) / 'dcs_install'
    return None


@pytest.mark.skipif(_jeu() is None, reason='fichiers du jeu absents (variable DCS_CHARTS_SAMPLES)')
@pytest.mark.parametrize('theatre', sorted(ATTENDU))
def test_lecture_sequentielle_des_fichiers_du_jeu(theatre):
    carte = _jeu() / 'Mods' / 'terrains' / theatre / 'map'
    p5 = carte / f'{theatre}.sup5'
    if not p5.exists():
        pytest.skip(f'{p5.name} absent')
    f = sup5.read(p5)
    assert f.n_bytes == p5.stat().st_size                  # lu jusqu'au dernier octet
    comptes = {}
    for o in f.objects:
        comptes[o.name] = comptes.get(o.name, 0) + 1
    assert comptes == ATTENDU[theatre]
    g = gn4.read(carte / f'{theatre}.gn4')
    assert g.n_bytes == (carte / f'{theatre}.gn4').stat().st_size
    assert len(g.names) > 100
