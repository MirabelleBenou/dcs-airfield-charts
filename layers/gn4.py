"""Lecture sequentielle d'un fichier .gn4 de DCS (Mods/terrains/<Theatre>/map/<Theatre>.gn4, `landscape4::lGeoNamesFile`).

Module pur : bibliotheque standard seulement. Lecture de l'en-tete au dernier octet, sans recherche d'octets : chaque
champ lu a un nom dans FORMAT_GN4.md ; ce qui n'est pas compris est compte (`Gn4.non_decode`). Petit-boutiste.

Resume du format (le detail est dans FORMAT_GN4.md) :
  en-tete (0x5d octets, dont u32 N a 0x59) ; N enregistrements de 54 octets (un nom place : x, y, z en doubles) ;
  pied : u32 nombre de couches, puis par couche u32 0 + 3 descripteurs (nombre d'elements u64, offset u48) ;
  octets d'alignement ; le pool (a `pool_offset`) : les noms (chaines terminees par un nul, alignees sur 8 octets),
  puis, par couche, trois tableaux (indices u32, boites 6 x float32, arbre de 48 octets).
"""
import struct
from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple

MAGIC = 'landscape4::lGeoNamesFile'
RECORD = 54


class Gn4Error(Exception):
    """Fichier .gn4 qui ne se lit pas selon le format (le message nomme le fichier et l'octet)."""


class Name(NamedTuple):
    rank: int
    name: str
    category: int          # u32 « categorie » telle que lue
    x: float               # nord (m), repere du theatre
    y: float               # toujours 0
    z: float               # est (m)
    style: int             # u32 a la suite de l'offset du nom (10 pour les lieux, 21 a 34 pour les cases MGRS), tel que lu
    flag: int              # u32 final (1 pour les lieux, 0 pour les cases MGRS), tel que lu


class Layer(NamedTuple):
    index: int
    order: Tuple[int, ...]                       # tableau 0 : rangs des noms de la couche
    boxes: Tuple[Tuple[float, ...], ...]         # tableau 1 : une boite (6 float32) par nom de la couche
    tree: Tuple[Tuple, ...]                      # tableau 2 : (xmin, ymin, zmin, xmax, ymax, zmax, a, b, c0, c1, c2, c3)


class Gn4(NamedTuple):
    path: str
    pool_offset: int
    names: Tuple[Name, ...]
    layers: Tuple[Layer, ...]
    non_decode: Dict[str, int]
    n_bytes: int


class _Reader:
    def __init__(self, data, name):
        self.data, self.name, self.pos = data, name, 0

    def fail(self, what):
        raise Gn4Error(f"{self.name} : {what} (a l'octet {self.pos})")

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

    def expect(self, value, what):
        v = self.u32(what)
        if v != value:
            self.pos -= 4
            self.fail(f'{what} : {value} attendu, lu {v}')


def parse(data, name='<memoire>'):
    """Lit un .gn4 (bytes) de l'en-tete au dernier octet. Gn4Error (nommant `name`) si le format n'est pas respecte."""
    r = _Reader(data, name)
    nd: Dict[str, int] = {}
    r.expect(2, 'la version')
    r.expect(48, "la taille d'enregistrement des arbres")
    pool_offset = r.u32("l'offset du pool")
    if any(r.take(20, "l'en-tete (octets 0x0c a 0x1f)")):
        r.fail('octets 0x0c-0x1f non nuls')
    nd["en-tete, octets 0x0c a 0x1f (tous nuls)"] = 20
    L = r.u32('la longueur de la signature')
    sig = r.take(L, 'la signature').decode('latin-1')
    if sig != MAGIC:
        r.fail(f'signature {sig!r} au lieu de {MAGIC!r}')
    r.expect(2, 'apres la signature')
    r.take(24, "la boite de l'en-tete (bornes vides)")
    nd["en-tete, boite initiale (6 float32, bornes vides)"] = 24
    n = r.u32('le nombre de noms')
    if n * RECORD > len(data):
        r.pos -= 4
        r.fail(f'nombre de noms invalide : {n}')

    raw: List[Tuple] = []
    for i in range(n):
        kind, x, y, z, cat, z1, off, z2, style, m1, flag = struct.unpack('<I3dIIIHIiI', r.take(RECORD, f'le nom {i}'))
        if kind != 3 or z1 != 0 or z2 != 0 or m1 != -1:
            r.pos -= RECORD
            r.fail(f'nom {i} : constantes (3, 0, 0, -1) attendues, lues {(kind, z1, z2, m1)}')
        raw.append((x, y, z, cat, off, style, flag))
    nl = r.u32('le nombre de couches')
    if nl > 64:
        r.pos -= 4
        r.fail(f'nombre de couches invalide : {nl}')
    desc: List[Tuple] = []
    for li in range(nl):
        r.expect(0, f'le prefixe de la couche {li}')
        desc.append(tuple((r.u64(f'couche {li}, tableau {j}'), r.u48(f'couche {li}, tableau {j}')) for j in range(3)))
    pad = pool_offset - r.pos
    if not 0 <= pad < 8 or any(data[r.pos:pool_offset]):
        r.fail(f"{pad} octets entre le pied et le pool (0 a 7 octets nuls attendus)")
    nd['alignement avant le pool (octets nuls)'] = pad
    r.pos = pool_offset

    cursor = 0

    def claim(offset, nbytes, what):
        nonlocal cursor
        if offset != cursor:
            r.fail(f'{what} : offset {offset} dans le pool, {cursor} attendu (lecture non sequentielle)')
        if pool_offset + offset + nbytes > len(data):
            r.fail(f'{what} : depasse la fin du fichier')
        cursor = offset + ((nbytes + 7) // 8) * 8
        return data[pool_offset + offset:pool_offset + offset + nbytes]

    names: List[Name] = []
    for i, (x, y, z, cat, off, style, flag) in enumerate(raw):
        # un nom : octets jusqu'au nul, puis nuls jusqu'a l'alignement sur 8 octets (au moins un nul)
        start = pool_offset + off
        end = data.find(b'\0', start)          # fin de CETTE chaine : le nul qui la termine (champ lu, pas une recherche de format)
        if end < 0:
            r.fail(f'nom {i} : pas de nul final')
        b = claim(off, end - start + 1, f'le nom {i}')
        nd_pad = ((end - start + 1 + 7) // 8) * 8 - (end - start + 1)
        if any(data[end + 1:end + 1 + nd_pad]):
            r.fail(f'nom {i} : octets non nuls dans le remplissage')
        try:
            text = b[:-1].decode('utf-8')
        except UnicodeDecodeError:
            text = b[:-1].decode('latin-1')
        names.append(Name(i, text, cat, x, y, z, style, flag))

    layers: List[Layer] = []
    for li, ((c0, o0), (c1, o1), (c2, o2)) in enumerate(desc):
        order = struct.unpack(f'<{c0}I', claim(o0, 4 * c0, f'couche {li}, rangs'))
        if c0 and max(order) >= n:
            r.fail(f'couche {li} : rang {max(order)} >= {n} noms')
        rb = claim(o1, 24 * c1, f'couche {li}, boites')
        boxes = tuple(struct.unpack_from('<6f', rb, 24 * i) for i in range(c1))
        tb = claim(o2, 48 * c2, f'couche {li}, arbre')
        tree = tuple(struct.unpack_from('<6fII4I', tb, 48 * i) for i in range(c2))
        layers.append(Layer(li, order, boxes, tree))
    if pool_offset + cursor != len(data):
        r.fail(f'fin du pool a {pool_offset + cursor}, fichier de {len(data)} octets')
    r.pos = len(data)
    return Gn4(name, pool_offset, tuple(names), tuple(layers), nd, r.pos)


def read(path):
    """Lit un fichier .gn4. Gn4Error (nommant le fichier) si le format n'est pas respecte."""
    p = Path(path)
    return parse(p.read_bytes(), p.name)
