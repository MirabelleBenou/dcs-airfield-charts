"""Lecture sequentielle d'un fichier .sup5 de DCS (Mods/terrains/<Theatre>/map/<Theatre>.sup5, `landscape5::sup5File`).

Module pur : bibliotheque standard seulement. Lecture de l'en-tete au dernier octet, sans aucune recherche d'octets
(comme capture/rn5.py) : chaque champ lu a un nom dans FORMAT_SUP5.md ; ce qui n'est pas compris est compte
(`Sup5.non_decode`), jamais devine. Petit-boutiste. Ce module ne convertit rien en latitude/longitude.

Resume du format (le detail est dans FORMAT_SUP5.md) :
  en-tete (0x54 octets) ; u32 nombre de couches, u32 0 ;
  par couche : u32 rang, u32 G (groupes), u32 0, G groupes, pied (3 descripteurs de tableaux + u32 0) ;
  groupe : matrice 4x4 de float32 (identite + translation), boite 6 float32, u32 n, u32 0, puis n couples (G, M) :
      G = descripteur de geometrie (sommets float32 x3, indices u32, dans le « pool ») ;
      M = materiau : textes ('Map4.0', nom du bloc) et parametres (colorIndex, shaderDefine) ;
  puis le pool (a l'octet `pool_offset`) : les tableaux des descripteurs, bout a bout, alignes sur 8 octets.
"""
import struct
from array import array
from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple

MAGIC = 'landscape5::sup5File'
HEADER_SIZE = 0x54

# Table couleur -> classe, a poser quand la correspondance sera etablie. Vide aujourd'hui : tout vaut 'inconnue'.
# Forme : CLASSES = {'routes': {'<couleur brute>': 'autoroute' | 'principale' | 'secondaire' | 'piste'},
#                    'cours_eau': {'<couleur brute>': 'fleuve' | 'riviere'}}
CLASSES: Dict[str, Dict[str, str]] = {'routes': {}, 'cours_eau': {}}

PRIMITIVES = {'LINELIST': (5, 8), 'TRI': (6, 12)}     # nom -> (code, octets par primitive : 2 ou 3 indices u32)


class Sup5Error(Exception):
    """Fichier .sup5 qui ne se lit pas selon le format (le message nomme le fichier et l'octet)."""


class Obj(NamedTuple):
    rank: int                         # rang du bloc dans le fichier (0, 1, 2 ... toutes couches confondues)
    layer: int
    group: int                        # rang du groupe dans sa couche
    name: str                         # 'Road', 'River', 'MGRS' ...
    params: Dict[str, str]            # {'colorIndex': '12', 'shaderDefine': 'NODEFINITIONS'}
    primitive: str                    # 'LINELIST' ou 'TRI'
    trailer: int                      # u32 en fin de descripteur (0 pour LINELIST, 23 pour TRI)
    vertices: array                   # float32 x, y, z a la suite (repere LOCAL du groupe)
    indices: array                    # u32 locaux au bloc

    @property
    def n_vertices(self):
        return len(self.vertices) // 3


class Group(NamedTuple):
    layer: int
    index: int
    matrix: Tuple[float, ...]         # 16 float32 (ligne par ligne, translation aux rangs 12, 13, 14)
    bbox: Tuple[float, ...]           # xmin, ymin, zmin, xmax, ymax, zmax (repere local)
    n: int
    first_rank: int                   # rang du premier bloc du groupe

    @property
    def origin(self):
        """Translation (x, z) du groupe : monde = local + origine."""
        return self.matrix[12], self.matrix[14]


class Footer(NamedTuple):
    layer: int
    group_order: array                # F0 : G u32
    group_boxes: Tuple[Tuple[float, ...], ...]   # F1 : G boites de 6 float32
    tree: Tuple[Tuple, ...]           # F2 : enregistrements (xmin, ymin, zmin, xmax, ymax, zmax, a, b, c0, c1, c2, c3)
    descriptors: Tuple[Tuple[int, int], ...]     # (nombre d'elements, offset dans le pool) des trois tableaux


class Sup5(NamedTuple):
    path: str
    version: int
    record_size: int
    pool_offset: int
    n_layers: int
    groups: Tuple[Group, ...]
    objects: Tuple[Obj, ...]
    footers: Tuple[Footer, ...]
    non_decode: Dict[str, int]        # nom du champ -> octets lus mais sans sens connu (comptes, avec leur valeur au besoin)
    n_bytes: int                      # octets lus (= taille du fichier si la lecture va jusqu'au bout)


class _Reader:
    def __init__(self, data, name):
        self.data, self.name, self.pos = data, name, 0

    def fail(self, what):
        raise Sup5Error(f"{self.name} : {what} (a l'octet {self.pos})")

    def take(self, n, what):
        if n < 0 or self.pos + n > len(self.data):
            self.fail(f'fin de fichier dans {what}')
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def u32(self, what):
        return struct.unpack('<I', self.take(4, what))[0]

    def u64(self, what):
        return struct.unpack('<Q', self.take(8, what))[0]

    def u48(self, what):
        return int.from_bytes(self.take(6, what), 'little')

    def floats(self, n, what):
        return struct.unpack(f'<{n}f', self.take(4 * n, what))

    def expect(self, value, what):
        v = self.u32(what)
        if v != value:
            self.pos -= 4
            self.fail(f'{what} : {value} attendu, lu {v}')

    def count(self, what, unit=1, limit=1 << 26):
        n = self.u32(what)
        if n > limit or self.pos + n * unit > len(self.data):
            self.pos -= 4
            self.fail(f'nombre invalide pour {what} : {n}')
        return n

    def string(self, what):
        n = self.count(what, 1, 4096)
        return self.take(n, what).decode('latin-1')


class _Pool:
    """Le pool : suite de tableaux declares par les descripteurs, dans l'ordre de lecture, alignes sur 8 octets."""

    def __init__(self, r, offset):
        self.r, self.base, self.cursor = r, offset, 0

    def claim(self, offset, nbytes, what):
        """Verifie que le tableau commence la ou le precedent s'arrete, et le lit."""
        r = self.r
        if offset != self.cursor:
            r.fail(f'{what} : offset {offset} dans le pool, {self.cursor} attendu (lecture non sequentielle)')
        start = self.base + offset
        if start + nbytes > len(r.data):
            r.fail(f'{what} : le tableau depasse la fin du fichier')
        self.cursor = offset + ((nbytes + 7) // 8) * 8
        return r.data[start:start + nbytes]


def _check_identity(m, r, what):
    ident = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    if tuple(m[:12]) != ident or m[15] != 1.0 or m[13] != 0.0:
        r.fail(f'{what} : matrice autre que identite + translation (x, 0, z) : {m}')


def parse(data, name='<memoire>'):
    """Lit un .sup5 (bytes) de l'en-tete au dernier octet. Sup5Error (nommant `name`) si le format n'est pas respecte."""
    r = _Reader(data, name)
    nd: Dict[str, int] = {}

    # --- en-tete
    r.expect(2, "la version")
    record_size = r.u32("la taille d'enregistrement du pied")
    if record_size != 48:
        r.pos -= 4
        r.fail(f"taille d'enregistrement {record_size} au lieu de 48")
    pool_offset = r.u32("l'offset du pool")
    if any(r.take(20, "l'en-tete (octets 0x0c a 0x1f)")):
        r.fail('octets 0x0c-0x1f non nuls')
    nd['en-tete : octets 0x0c a 0x1f (nuls)'] = 20
    sig = r.string('la signature')
    if sig != MAGIC:
        r.fail(f'signature {sig!r} au lieu de {MAGIC!r}')
    r.expect(0, 'apres la signature')
    r.floats(6, "la boite de l'en-tete (bornes vides : +FLT_MAX, -FLT_MAX)")
    nd["en-tete : boite initiale, 6 float32 (bornes vides, sans usage)"] = 24
    if r.pos != HEADER_SIZE:
        r.fail(f"fin d'en-tete a {r.pos} au lieu de {HEADER_SIZE}")
    n_layers = r.count('le nombre de couches', 1, 64)
    r.expect(0, 'apres le nombre de couches')

    pool = _Pool(r, pool_offset)
    groups: List[Group] = []
    objects: List[Obj] = []
    footers: List[Footer] = []
    pending: List[Tuple] = []          # tableaux du pool a lire apres les couches (dans l'ordre de declaration)
    rank = 0
    const_b = unk_b = 0
    n_par_total = 0

    for li in range(n_layers):
        r.expect(li, f'le rang de la couche {li}')
        n_groups = r.count(f'les groupes de la couche {li}', 96, 1 << 22)
        r.expect(0, f'apres la couche {li}')
        for gi in range(n_groups):
            m = r.floats(16, f'la matrice du groupe {li}.{gi}')
            _check_identity(m, r, f'groupe {li}.{gi}')
            bbox = r.floats(6, f'la boite du groupe {li}.{gi}')
            n = r.count(f'les blocs du groupe {li}.{gi}', 60, 1 << 20)
            r.expect(0, f'apres le nombre de blocs du groupe {li}.{gi}')
            groups.append(Group(li, gi, m, bbox, n, rank))
            for k in range(n):
                # G : descripteur de geometrie
                r.expect(2, f'bloc {rank} : constante 2')
                nv = r.u32(f'bloc {rank} : nombre de sommets')
                r.expect(2, f'bloc {rank} : constante 2')
                r.expect(1, f'bloc {rank} : constante 1')
                r.expect(1, f'bloc {rank} : constante 1')
                vfmt = r.take(4, f'bloc {rank} : format de sommet')
                if vfmt != b'\x50\x02\x00\x0c':
                    r.fail(f'bloc {rank} : format de sommet {vfmt.hex()} inconnu')
                if any(r.take(5, f'bloc {rank} : 5 octets nuls')):
                    r.fail(f'bloc {rank} : 5 octets non nuls avant la taille des sommets')
                vsize = r.u64(f'bloc {rank} : taille des sommets')
                voff = r.u48(f'bloc {rank} : offset des sommets')
                if vsize != nv * 12:
                    r.fail(f'bloc {rank} : taille des sommets {vsize} != {nv} x 12')
                r.expect(1, f'bloc {rank} : constante 1')
                prim = r.string(f'bloc {rank} : primitive')
                if prim not in PRIMITIVES:
                    r.fail(f'bloc {rank} : primitive {prim!r} inconnue')
                code, per = PRIMITIVES[prim]
                ifmt = r.take(4, f'bloc {rank} : format des indices')
                if ifmt != bytes((code, 0, per, 0)):
                    r.fail(f'bloc {rank} : format des indices {ifmt.hex()} inattendu pour {prim}')
                r.expect(1, f'bloc {rank} : constante 1')
                isize = r.u64(f'bloc {rank} : taille des indices')
                ioff = r.u48(f'bloc {rank} : offset des indices')
                if isize % per:
                    r.fail(f'bloc {rank} : taille des indices {isize} non multiple de {per}')
                trailer = r.u32(f'bloc {rank} : fin de descripteur')
                # M : materiau
                ns = r.count(f'bloc {rank} : nombre de textes', 4, 16)
                texts = [r.string(f'bloc {rank} : texte') for _ in range(ns)]
                if ns != 2 or texts[0] != 'Map4.0':
                    r.fail(f"bloc {rank} : textes {texts} au lieu de ['Map4.0', <nom>]")
                npar = r.count(f'bloc {rank} : nombre de parametres', 20, 64)
                params = {}
                for _ in range(npar):
                    pname = r.string(f'bloc {rank} : nom de parametre')
                    r.expect(0, f'bloc {rank} : parametre {pname}, u32 0')
                    r.expect(1, f'bloc {rank} : parametre {pname}, nombre de valeurs')
                    params[pname] = r.string(f'bloc {rank} : valeur de {pname}')
                r.expect(0xFFFFFFFF, f'bloc {rank} : fin de materiau')
                r.expect(0, f'bloc {rank} : fin de materiau')
                n_par_total += npar
                const_b += 24 + 4 + 5 + 4 + 4 + 8 + 8 * npar      # voir FORMAT_SUP5.md §5
                unk_b += 4
                objects.append(Obj(rank, li, gi, texts[1], params, prim, trailer, None, None))
                pending.append(('obj', len(objects) - 1, nv, voff, vsize, ioff, isize))
                rank += 1
        # pied de la couche : 3 descripteurs (nombre d'elements u64, offset u48) puis u32 0
        desc = []
        for j in range(3):
            cnt = r.u64(f'le pied de la couche {li}, tableau {j}')
            off = r.u48(f'le pied de la couche {li}, tableau {j}')
            desc.append((cnt, off))
        r.expect(0, f'la fin du pied de la couche {li}')
        pending.append(('foot', li, n_groups, desc))

    nd['constantes verifiees : 6 u32, format de sommet (4), 5 octets nuls, format d\'indices (4), nombre de textes, couples (0, 1) et fin de materiau, par bloc'] = const_b
    nd['u32 de fin de descripteur (0 ou 23), sens inconnu'] = unk_b
    nd['u32 nuls de structure (apres la signature, le nombre de couches, de groupes, de blocs ; fin de pied)'] = 4 * (n_layers * 2 + len(groups) + 2)
    # alignement sur 8 octets jusqu'au pool
    pad = pool_offset - r.pos
    if not 0 <= pad < 8 or any(data[r.pos:pool_offset]):
        r.fail(f"{pad} octets entre la fin des couches et le pool (0 a 7 octets nuls attendus)")
    nd['alignement avant le pool (octets nuls)'] = pad
    r.pos = pool_offset

    # --- le pool, dans l'ordre de declaration
    for item in pending:
        if item[0] == 'obj':
            _, oi, nv, voff, vsize, ioff, isize = item
            o = objects[oi]
            vb = pool.claim(voff, vsize, f'sommets du bloc {o.rank}')
            ib = pool.claim(ioff, isize, f'indices du bloc {o.rank}')
            verts = array('f')
            verts.frombytes(vb)
            idx = array('I')
            idx.frombytes(ib)
            if idx and max(idx) >= nv:
                r.fail(f'bloc {o.rank} : indice {max(idx)} >= {nv} sommets')
            objects[oi] = o._replace(vertices=verts, indices=idx)
        else:
            _, li, n_groups, desc = item
            (c0, o0), (c1, o1), (c2, o2) = desc
            if c0 != n_groups or c1 != n_groups:
                r.fail(f'pied de la couche {li} : {c0} et {c1} elements pour {n_groups} groupes')
            order = array('I')
            order.frombytes(pool.claim(o0, 4 * c0, f'pied {li}, ordre des groupes'))
            raw = pool.claim(o1, 24 * c1, f'pied {li}, boites des groupes')
            boxes = tuple(struct.unpack_from('<6f', raw, 24 * i) for i in range(c1))
            raw = pool.claim(o2, 48 * c2, f'pied {li}, arbre')
            tree = tuple(struct.unpack_from('<6fII4I', raw, 48 * i) for i in range(c2))
            footers.append(Footer(li, order, boxes, tree, tuple(desc)))
    if pool_offset + pool.cursor != len(data):
        r.fail(f'fin du pool a {pool_offset + pool.cursor}, fichier de {len(data)} octets')
    r.pos = len(data)
    return Sup5(name, 2, record_size, pool_offset, n_layers, tuple(groups), tuple(objects), tuple(footers), nd, r.pos)


def read(path):
    """Lit un fichier .sup5. Sup5Error (nommant le fichier) si le format n'est pas respecte."""
    p = Path(path)
    return parse(p.read_bytes(), p.name)


def world_vertices(sup5, obj):
    """Sommets (x, z) d'un bloc dans le repere du theatre de DCS : x nord, z est, en metres (local + translation)."""
    ox, oz = sup5.groups[_group_index(sup5, obj)].origin
    v = obj.vertices
    return [(v[3 * i] + ox, v[3 * i + 2] + oz) for i in range(len(v) // 3)]


def _group_index(sup5, obj):
    # groupes ranges couche apres couche ; l'index absolu s'obtient avec le decalage de la couche
    return _offsets(sup5)[obj.layer] + obj.group


_OFF_CACHE: Dict[int, Tuple[int, ...]] = {}


def _offsets(sup5):
    k = id(sup5)
    if k not in _OFF_CACHE:
        offs, tot = [], 0
        for li in range(sup5.n_layers):
            offs.append(tot)
            tot += sum(1 for g in sup5.groups if g.layer == li)
        _OFF_CACHE[k] = tuple(offs)
    return _OFF_CACHE[k]
