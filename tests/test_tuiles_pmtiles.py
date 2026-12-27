"""`f10tiles.py pmtiles`: the passes of a layer in one PMTiles v3 file. Passes written by the test, no DCS. The reader
below is the test's own: it does not use any function of the writing side."""
import gzip
import hashlib
import io
import json
import random
import struct
import tarfile

import numpy as np
import pytest

from test_tuiles_monde import cfg, f10capture, ft, T   # noqa: F401  (cfg: fixture)
from test_tuiles_retouche import _uni
from render import archive_pmtiles


# ------------------------------------------------------------------ the reader

def _varints(data):
    v, decalage = 0, 0
    for octet in data:
        v |= (octet & 0x7F) << decalage
        decalage += 7
        if not octet & 0x80:
            yield v
            v, decalage = 0, 0


def _repertoire(data):
    """[(tile id, offset, length, run length)]"""
    it = _varints(gzip.decompress(data))
    n = next(it)
    ids, dernier = [], 0
    for _ in range(n):
        dernier += next(it)
        ids.append(dernier)
    runs = [next(it) for _ in range(n)]
    tailles = [next(it) for _ in range(n)]
    places = []
    for i in range(n):
        v = next(it)
        places.append(places[i - 1] + tailles[i - 1] if v == 0 and i else v - 1)
    assert next(it, None) is None
    return list(zip(ids, places, tailles, runs))


def _zxy(numero):
    """(z, x, y) of a Hilbert tile id (PMTiles v3)."""
    z, base = 0, 0
    while numero >= base + 4 ** z:
        base += 4 ** z
        z += 1
    d, x, y, s = numero - base, 0, 0, 1
    while s < 2 ** z:
        rx = 1 & (d // 2)
        ry = 1 & (d ^ rx)
        if ry == 0:
            if rx == 1:
                x, y = s - 1 - x, s - 1 - y
            x, y = y, x
        x, y = x + s * rx, y + s * ry
        d //= 4
        s *= 2
    return z, x, y


def _lire(chemin):
    b = chemin.read_bytes()
    assert b[:7] == b'PMTiles' and b[7] == 3
    champs = ('root', 'root_len', 'meta', 'meta_len', 'leaf', 'leaf_len', 'data', 'data_len', 'adressees', 'entrees', 'contenus')
    h = dict(zip(champs, struct.unpack_from('<11Q', b, 8)))
    h['clustered'], h['interne'], h['compression'], h['type'], h['minz'], h['maxz'] = b[96:102]
    h['bounds'] = [v / 1e7 for v in struct.unpack_from('<4i', b, 102)]
    h['meta_json'] = json.loads(gzip.decompress(b[h['meta']:h['meta'] + h['meta_len']]))
    assert h['root'] == 127 and h['root'] + h['root_len'] <= 16384 and h['data'] + h['data_len'] == len(b)
    entrees = []
    for e in _repertoire(b[h['root']:h['root'] + h['root_len']]):
        if e[3] == 0:
            debut = h['leaf'] + e[1]
            entrees += _repertoire(b[debut:debut + e[2]])
        else:
            entrees.append(e)
    tuiles, fin, suivant, places = {}, 0, 0, set()
    for numero, place, taille, run in entrees:
        assert numero >= suivant and run >= 1
        suivant = numero + run
        if place not in places:                         # clustered: each content follows the one before at its first use
            assert place == fin
            fin += taille
            places.add(place)
        for i in range(run):
            tuiles[_zxy(numero + i)] = b[h['data'] + place:h['data'] + place + taille]
    assert fin == h['data_len']
    assert (len(tuiles), len(entrees), len(places)) == (h['adressees'], h['entrees'], h['contenus'])
    h['liste'] = entrees
    return h, tuiles


# ------------------------------------------------------------------ the passes

def _passe(zone, tuiles, couche='alt', bounds=(35.0, 36.0, 35.5, 36.5), zoom=None, limite=None):
    """Manifest, description and tar parts of a pass; tuiles: {(z, x, y): bytes}. `zoom` a list: the `aerodromes` pass."""
    out = f10capture.CFG.work_dir / 'out' / 'tuiles'
    out.mkdir(parents=True, exist_ok=True)
    nom = f'{couche}-syria-{zone}'
    zoom = max(z for z, _, _ in tuiles) if zoom is None else zoom
    cles = sorted(tuiles)
    pas = limite or len(cles)
    parts, par_zoom = [], {}
    for k in range(0, len(cles), pas):
        chemin = out / f'{nom}_{k // pas:03d}.tar'
        with tarfile.open(chemin, 'w', format=tarfile.USTAR_FORMAT) as tf:
            for z, x, y in [(None, None, None), *cles[k:k + pas]]:
                data = b'licence' if z is None else tuiles[(z, x, y)]
                info = tarfile.TarInfo(T.LICENCE_NOM if z is None else f'{couche}-syria/{z}/{x}/{y}.{T.EXTENSIONS[couche]}')
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
        parts.append({'name': chemin.name, 'bytes': chemin.stat().st_size})
    for z, _, _ in cles:
        par_zoom[z] = par_zoom.get(z, 0) + 1
    T.ecrire_manifeste(out / f'{nom}.json', {'layer': couche, 'theatre': 'syria', 'zone': zone, 'zoom': zoom}, parts, par_zoom)
    T.ecrire_config(out / f'{nom}.config.json', couche, 'Syria', min(par_zoom), max(par_zoom), bounds)
    return out


def _png(x, y, z=0):
    return T.encoder(_uni((x * 37) % 256, (y * 53) % 256, (z * 20) % 256), 'alt')


def _bloc(z, x0, y0, n, data=None):
    return {(z, x, y): data(x, y, z) if data else _png(x, y, z) for x in range(x0, x0 + n) for y in range(y0, y0 + n)}


@pytest.fixture
def passes(cfg):
    cfg()
    # `wide` holds levels 8 to 10; `fine` levels 9 to 12, of which only 11 and 12 are its own; `aerodromes` 17 and 18
    large = {**_bloc(8, 150, 100, 2), **_bloc(9, 300, 200, 3), **_bloc(10, 600, 400, 4)}
    fine = {**_bloc(9, 300, 200, 1, lambda *a: _png(1, 2, 3)), **_bloc(10, 600, 400, 2, lambda *a: _png(4, 5, 6)),
            **_bloc(11, 1200, 800, 3), **_bloc(12, 2400, 1600, 4)}
    aero = {**_bloc(17, 76800, 51200, 2), **_bloc(18, 153600, 102400, 3)}
    villes = {k: v for z in (13, 14, 15, 16) for k, v in _bloc(z, 600 << (z - 10), 400 << (z - 10), 1).items()}
    out = _passe('wide', large, bounds=(34.0, 35.0, 36.0, 37.0), limite=7)
    _passe('fine', fine, bounds=(34.5, 34.5, 35.5, 36.5))
    _passe('towns', villes, bounds=(35.0, 36.0, 35.5, 36.5))
    _passe('aerodromes', aero, bounds=(35.0, 36.0, 36.5, 36.2), zoom=[17, 18])
    attendues = {**large, **{k: v for k, v in fine.items() if k[0] >= 11}, **villes, **aero}
    return out, attendues


def _lancer(*extra, layer='alt', zones=('wide', 'fine', 'towns', 'aerodromes')):
    return ft.main(['f10tiles.py', 'pmtiles', 'Syria', '--layer', layer, '--passes', *zones, *extra])


def _fichier(out, couche='alt'):
    return out / f'{couche}-syria.pmtiles'


def _provisoires(dossier):
    return [p.name for p in dossier.iterdir() if p.name.endswith('.tmp')]


# ------------------------------------------------------------------ the file

@pytest.mark.parametrize('zones', [('wide', 'fine', 'towns', 'aerodromes'), ('aerodromes', 'fine', 'wide', 'towns')])
def test_chaque_tuile_de_sa_passe(passes, capsys, zones):
    out, attendues = passes
    assert _lancer('--format', 'png', zones=zones) == 0
    h, tuiles = _lire(_fichier(out))
    assert tuiles == attendues
    lignes = capsys.readouterr().out.splitlines()
    assert lignes[:4] == ['wide: levels 8 to 10, 29 tile(s)', 'fine: levels 11 to 12, 25 tile(s)',
                          'towns: levels 13 to 16, 4 tile(s)', 'aerodromes: levels 17 to 18, 13 tile(s)']
    u = len({hashlib.sha256(v).digest() for v in attendues.values()})
    mo = _fichier(out).stat().st_size / 1e6
    assert lignes[4:] == [f'71 tiles ({u} different), zooms 8 to 18, {mo:.0f} MB written to {_fichier(out)}']
    assert (h['adressees'], h['contenus']) == (71, u)
    assert (h['clustered'], h['compression'], h['type'], h['minz'], h['maxz']) == (1, 1, 2, 8, 18)
    assert h['bounds'] == [34.5, 34.0, 37.0, 36.5]                     # west, south, east, north
    assert h['meta_json'] == {'name': 'alt-syria', 'format': 'png', 'type': 'baselayer', 'minzoom': '8', 'maxzoom': '18',
                              'attribution': T.MENTION}
    assert not _provisoires(out)


def test_webp_par_defaut(passes):
    out, attendues = passes
    avant = {p.name: p.read_bytes() for p in out.iterdir()}
    assert _lancer() == 0
    h, tuiles = _lire(_fichier(out))
    assert tuiles == {k: T.encoder_webp(T.decoder_tuile(v)) for k, v in attendues.items()}
    assert h['type'] == 4 and h['meta_json']['format'] == 'webp'
    assert all((out / n).read_bytes() == b for n, b in avant.items())


def test_sat_octets_repris(cfg):
    cfg()
    tuiles = _bloc(10, 600, 400, 3, lambda x, y, z: T.encoder_webp(_uni(x % 256, y % 256, 3)))
    out = _passe('wide', tuiles, couche='sat')
    assert _lancer(layer='sat', zones=['wide']) == 0
    h, lues = _lire(_fichier(out, 'sat'))
    assert lues == tuiles and h['type'] == 4


def test_tuiles_identiques(cfg, monkeypatch):
    cfg()
    mer = _png(1, 1)
    tuiles = _bloc(10, 600, 400, 8)
    for x, y in [(x, y) for x in range(600, 604) for y in range(400, 404)] + [(607, 407)]:   # one 4 x 4 square and one far off
        tuiles[(10, x, y)] = mer
    tuiles.update(_bloc(9, 300, 200, 1, lambda *a: mer))
    out = _passe('wide', tuiles)
    appels = []
    monkeypatch.setattr(archive_pmtiles, 'en_webp', lambda data: appels.append(data) or data)
    monkeypatch.setattr(archive_pmtiles, 'LOT_TUILES', 7)
    assert _lancer('--processes', '1', zones=['wide']) == 0
    h, lues = _lire(_fichier(out))                      # _lire checks the order of the data and the three counts
    assert lues == tuiles
    assert h['contenus'] == len(set(tuiles.values())) == len(appels) == len(set(appels))
    assert max(run for *_, run in h['liste']) >= 16
    assert len({place for numero, place, _, _ in h['liste'] if lues[_zxy(numero)] == mer}) == 1


def test_repertoires_feuilles(cfg):
    cfg()
    hasard = random.Random(1)
    tuiles = {(14, 9000 + x, 6000 + y): hasard.randbytes(hasard.randint(4, 90)) for x in range(150) for y in range(140)}
    out = _passe('wide', tuiles)
    assert _lancer('--format', 'png', zones=['wide']) == 0
    h, lues = _lire(_fichier(out))
    assert h['leaf_len'] > 0 and lues == tuiles


def test_un_ou_deux_processus(passes, monkeypatch, tmp_path):
    monkeypatch.setattr(archive_pmtiles, 'LOT_TUILES', 10)
    a, b = tmp_path / 'a.pmtiles', tmp_path / 'sous' / 'b.pmtiles'
    assert _lancer('--processes', '1', '--output', str(a)) == 0
    assert _lancer('--processes', '2', '--output', str(b)) == 0
    (ha, _), (hb, _) = _lire(a), _lire(b)
    assert a.read_bytes()[ha['data']:] == b.read_bytes()[hb['data']:]     # the directories hold a gzip time stamp
    assert ha['liste'] == hb['liste']
    assert not _provisoires(tmp_path) and not _provisoires(b.parent)


def test_avancement(passes, monkeypatch, capsys):
    instants = iter(range(0, 100000, 25))
    monkeypatch.setattr(ft, '_horloge', lambda: next(instants))
    assert _lancer('--format', 'png') == 0
    lignes = [v for v in capsys.readouterr().out.splitlines() if ' of ' in v]
    assert lignes[:2] == ['3 of 71 tiles, 1 min', '6 of 71 tiles, 2 min']           # at most one line per 60 s


# ------------------------------------------------------------------ passes of the same highest zoom

@pytest.fixture
def overlapping(cfg):
    """`one` (no zones, z16 to z18) and `two` (the `aerodromes` kind, z17 and z18) overlap with different tiles."""
    cfg()
    towns = _bloc(16, 4800, 3200, 1)
    one = {**_bloc(16, 9600, 6400, 1), **_bloc(17, 19200, 12800, 2, lambda *a: _png(1, 2, 3)),
           **_bloc(18, 38400, 25600, 3, lambda *a: _png(4, 5, 6))}
    two = {**_bloc(17, 19201, 12801, 2, lambda *a: _png(7, 8, 9)), **_bloc(18, 38402, 25602, 2, lambda *a: _png(10, 11, 12))}
    out = _passe('towns', towns)
    _passe('one', one, limite=5)
    _passe('two', two, zoom=[17, 18])
    return out, towns, one, two


@pytest.mark.parametrize('first', ['one', 'two'])
def test_first_pass_given_wins(overlapping, capsys, first):
    out, towns, one, two = overlapping
    second = 'two' if first == 'one' else 'one'
    served = {'one': {k: v for k, v in one.items() if k[0] >= 17}, 'two': two}
    assert _lancer('--format', 'png', zones=['towns', first, second]) == 0
    _, tuiles = _lire(_fichier(out))                                  # _lire refuses two entries for one tile
    assert tuiles == {**towns, **served[second], **served[first]}
    shared = len(served['one'].keys() & served['two'].keys())
    assert shared == 2                                               # one tile at z17, one at z18
    lines = capsys.readouterr().out.splitlines()
    assert lines[:4] == [f'same zoom, joined: {first}, {second} (where they overlap, the first one is used)',
                         'towns: levels 16 to 16, 1 tile(s)',
                         f'{first}: levels 17 to 18, {len(served[first])} tile(s)',
                         f'{second}: levels 17 to 18, {len(served[second])} tile(s), {shared} skipped (already in an earlier '
                         f'pass)']
    assert lines[4].startswith(f'{len(tuiles)} tiles (')


def test_skipped_tiles_are_not_read(overlapping, monkeypatch):
    reel, lus = tarfile.TarFile.extractfile, []
    monkeypatch.setattr(tarfile.TarFile, 'extractfile', lambda self, m: lus.append(m.name) or reel(self, m))
    assert _lancer('--format', 'png', zones=['towns', 'one', 'two']) == 0
    assert len(lus) == len(set(lus)) == len(_lire(_fichier(overlapping[0]))[1])


def test_a_plus_b_is_a_b(overlapping, monkeypatch):
    out = overlapping[0]
    monkeypatch.setattr('time.time', lambda: 1000.0)                  # the directories hold a gzip time stamp
    assert _lancer(zones=['towns', 'one', 'two']) == 0
    attendu = _fichier(out).read_bytes()
    assert _lancer(zones=['towns', 'one+two']) == 0
    assert _fichier(out).read_bytes() == attendu


# ------------------------------------------------------------------ the refusals

def _refuse(capsys, out, message, *extra, **kw):
    ancien = _fichier(out, kw.get('layer', 'alt'))
    ancien.write_bytes(b'old file')
    with pytest.raises(SystemExit) as e:
        _lancer(*extra, **kw)
    assert e.value.code == 2
    assert capsys.readouterr().err == f'ERROR: {message}\n'
    assert ancien.read_bytes() == b'old file' and not _provisoires(out)
    assert [p.name for p in out.glob('*.pmtiles')] == [ancien.name]


@pytest.mark.parametrize('zones,extra,message', [
    (['wide', 'fine+aerodromes'], [], 'pass aerodromes: its highest target zoom 18 differs from that of fine (12): passes '
                                      'joined by + must have the same one'),
    (['wide', 'a.b'], [], "--passes 'a.b': only letters, digits, _ and - are allowed (+ joins passes)"),
    (['wide', 'wide'], [], 'zone given twice: wide'),
    (['wide'], ['--processes', '0'], '--processes: an integer >= 1 is expected'),
], ids=['joined', 'name', 'twice', 'processes'])
def test_refus_des_arguments(passes, capsys, zones, extra, message):
    _refuse(capsys, passes[0], message, *extra, zones=zones)


def test_refus_format_png_en_sat(passes, capsys):
    _refuse(capsys, passes[0], '--format png: the sat tiles are already WebP', '--format', 'png', layer='sat')


def test_refus_de_passages_de_couche(passes, capsys):
    out = passes[0]
    _passe('twin', {**_bloc(8, 150, 100, 1), **_bloc(10, 600, 400, 1), **_bloc(9, 300, 200, 1)})
    assert _lancer(zones=['wide', 'twin']) == 0                       # same highest zoom: joined
    capsys.readouterr()
    _passe('short', _bloc(10, 600, 400, 1))
    _refuse(capsys, out, 'pass short: its lowest zoom with tiles is 10, but 8 for wide: run tile again with the same '
                         '--min-zoom', zones=['wide', 'short'])
    _passe('double', {**_bloc(10, 600, 400, 1), **_bloc(11, 1200, 800, 1)}, zoom=[10, 11])
    _refuse(capsys, out, 'pass double: its lowest target zoom 10 is not above level 10 of the previous pass (two passes on '
                         'the same level)', zones=['wide', 'double'])
    _passe('hole', _bloc(12, 2400, 1600, 1))
    _refuse(capsys, out, 'pass hole: level 11 (from 11 to 12) has no tile in tiles_per_zoom', zones=['wide', 'fine', 'hole'])


@pytest.mark.parametrize('abime', ['missing', 'size'])
def test_refus_part(passes, capsys, monkeypatch, abime):
    out = passes[0]
    part = out / 'alt-syria-aerodromes_000.tar'              # the last pass: checked before the first tile is read
    taille = part.stat().st_size
    if abime == 'missing':
        part.unlink()
    else:
        part.write_bytes(part.read_bytes() + b'x')
    monkeypatch.setattr(ft, '_tuiles_des_passages', lambda *a: pytest.fail('read'))
    _refuse(capsys, out, f'pass aerodromes: part {part.name} is missing or does not have the size in the manifest '
                         f'({taille} bytes): make it again')


def test_refus_compte(passes, capsys):
    out = passes[0]
    man = out / 'alt-syria-fine.json'
    doc = json.loads(man.read_text(encoding='utf-8'))
    doc['tiles_per_zoom']['12'] = 17
    man.write_text(json.dumps(doc), encoding='utf-8')
    _refuse(capsys, out, 'pass fine: 16 tile(s) read at zoom 12, but the manifest says 17: make its tiles again')


@pytest.mark.parametrize('extra,facteur', [([], 1), (['--format', 'png'], 2)])
def test_refus_place(passes, capsys, monkeypatch, extra, facteur):
    out = passes[0]
    besoin = facteur * sum(p.stat().st_size for p in out.glob('*.tar'))
    monkeypatch.setattr(ft, '_espace_libre', lambda chemin: besoin - 1)
    _refuse(capsys, out, f'not enough disk space for the file: {(besoin - 1) / 1e9:.1f} GB free, {besoin / 1e9:.1f} GB needed',
            *extra)
    monkeypatch.setattr(ft, '_espace_libre', lambda chemin: besoin)
    assert _lancer(*extra) == 0


@pytest.mark.parametrize('ou,erreur', [('_build_directories', OSError), ('_header', KeyboardInterrupt)])
def test_erreur_en_cours_d_ecriture(passes, monkeypatch, ou, erreur):
    out = passes[0]
    _fichier(out).write_bytes(b'old file')

    def panne(*a, **k):
        assert _provisoires(out)
        raise erreur
    monkeypatch.setattr(archive_pmtiles.P, ou, panne)
    with pytest.raises(erreur):
        _lancer()
    assert _fichier(out).read_bytes() == b'old file' and not _provisoires(out)
