"""`f10tiles.py retoucher` : remplacer quelques tuiles d'une grande passe par celles d'une petite, au meme zoom. Passes ecrites
par le test (tuiles unies), aucun DCS."""
import hashlib
import io
import json
import tarfile

import numpy as np
import pytest

from test_tuiles_monde import cfg, f10capture, ft, T   # noqa: F401  (cfg : fixture)

Z = 5
LIMITE = 10240                      # limite de part basse : la base tient en plusieurs parts
OPAQUES = [(8, 8), (9, 8), (10, 10), (8, 11)]    # (8, 8) et (9, 8) sont soeurs
DEMI = (11, 8)                      # tuile a moitie transparente de la retouche
ABSENTE = (9, 9)                    # tuile absente de la base, sœur de (8, 8) et (9, 8)


def _uni(r, g, b, a=255):
    t = np.zeros((256, 256, 4), np.uint8)
    t[:] = (r, g, b, a)
    return t


def _couleur(z, x, y):
    return ((z * 40 + x * 7) % 256, (y * 13 + z) % 256, (x * y + 30 * z) % 256)


def _ecrire_tuiles(dossier, couche, tuiles):
    """tuiles : {(z, x, y): rgba}. Retourne la liste (z, x, y, chemin) ecrite sous dossier."""
    out = []
    for (z, x, y), rgba in tuiles.items():
        p = T.chemin_tuile(dossier, z, x, y, couche)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(T.encoder(rgba, couche))
        out.append((z, x, y, p))
    return out


def _ecrire_passe(work, couche, zone, tuiles, zoom=Z, ordre=None, layer=None, theatre='syria', limite=LIMITE):
    """Manifeste et parts de `<couche>-syria-<zone>` sous out/tuiles."""
    out = work / 'out' / 'tuiles'
    out.mkdir(parents=True, exist_ok=True)
    tmp = work / f'tmp_{zone}'
    fichiers = sorted(_ecrire_tuiles(tmp, couche, tuiles), key=ordre or (lambda t: t[:3]))
    nom = f'{couche}-syria-{zone}'
    parts = T.empaqueter(fichiers, f'{couche}-syria', out, nom, zoom, limite)
    par_zoom = {}
    for z, *_ in fichiers:
        par_zoom[z] = par_zoom.get(z, 0) + 1
    T.ecrire_manifeste(out / f'{nom}.json', {'layer': layer or couche, 'theatre': theatre, 'zone': zone, 'zoom': zoom,
                                             'format': T.EXTENSIONS[couche]}, parts, par_zoom)
    return out


def _tuiles_base():
    t = {}
    for x in range(8, 12):
        for y in range(8, 12):
            if (x, y) != ABSENTE:
                t[(Z, x, y)] = _uni(*_couleur(Z, x, y))
    for x in (4, 5):
        for y in (4, 5):
            t[(4, x, y)] = _uni(*_couleur(4, x, y))
    t[(3, 2, 2)] = _uni(*_couleur(3, 2, 2))
    return t


def _tuiles_retouche(couche):
    t = {(Z, x, y): _uni(200, 30 + 10 * (x - 8), 60 + 10 * (y - 8)) for x, y in OPAQUES}
    demi = _uni(10, 220, 10)
    demi[:, :128, 3] = 0
    t[(Z, *DEMI)] = demi
    return t


@pytest.fixture
def passes(cfg):
    cfg()
    return f10capture.CFG.work_dir


def _etat(out):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()}


def _retoucher(*extra, couche='alt', base='base', retouche='fix'):
    return ft.main(['f10tiles.py', 'retoucher', 'Syria', '--couche', couche, '--base', base, '--retouche', retouche, *extra])


def _lire_sortie(out, nom, couche='alt'):
    man = json.loads((out / f'{nom}.json').read_text(encoding='utf-8'))
    tuiles = {}
    for p in man['parts']:
        with tarfile.open(out / p['name']) as tf:
            for m in tf:
                if m.name.startswith(f'{couche}-syria/'):
                    z, x, y = m.name.split('/', 1)[1].rsplit('.', 1)[0].split('/')
                    assert m.name not in tuiles
                    tuiles[(int(z), int(x), int(y))] = tf.extractfile(m).read()
    return man, tuiles


def _brutes(out, nom):
    tuiles = {}
    man = json.loads((out / f'{nom}.json').read_text(encoding='utf-8'))
    for p in man['parts']:
        with tarfile.open(out / p['name']) as tf:
            for m in tf:
                if m.name.count('/') == 3:
                    z, x, y = m.name.split('/', 1)[1].rsplit('.', 1)[0].split('/')
                    tuiles[(int(z), int(x), int(y))] = tf.extractfile(m).read()
    return tuiles


def _attendu(out, couche, zmin):
    """{(z, x, y): rgba attendu} des niveaux Z-1 a zmin, calcule a part."""
    base = {k: T.decoder_tuile(v) for k, v in _brutes(out, f'{couche}-syria-base').items()}
    fix = _brutes(out, f'{couche}-syria-fix')
    rgba = {}
    for (z, x, y), data in fix.items():
        d = T.decoder_tuile(data)
        if (d[:, :, 3] == 255).all():
            rgba[(z, x, y)] = d
    changees = {k[1:] for k in rgba}
    attendu = {}
    for niveau in range(Z - 1, zmin - 1, -1):
        changees = {(x // 2, y // 2) for x, y in changees}
        for px, py in sorted(changees):
            filles = {(dx, dy): rgba.get((niveau + 1, 2 * px + dx, 2 * py + dy), base.get((niveau + 1, 2 * px + dx, 2 * py + dy)))
                      for dx in (0, 1) for dy in (0, 1)}
            r = T.reduire(filles)
            rgba[(niveau, px, py)] = r
            attendu[(niveau, px, py)] = r
    return attendu


def _verifier(out, couche, zmin):
    nom = f'{couche}-syria-base-fix'
    man, tuiles = _lire_sortie(out, nom, couche)
    fix = _brutes(out, f'{couche}-syria-fix')
    ext = T.EXTENSIONS[couche]
    attendu = _attendu(out, couche, zmin)
    z5 = {k for k in tuiles if k[0] == Z}
    assert z5 == {(Z, x, y) for x, y in OPAQUES}
    for k in z5:
        assert tuiles[k] == fix[k]                      # octets de la retouche, tels quels
    assert {k for k in tuiles if k[0] < Z} == set(attendu)
    for k, rgba in attendu.items():
        assert tuiles[k] == T.encoder(rgba, couche)
    assert min(k[0] for k in tuiles) == zmin
    assert (Z, *DEMI) not in tuiles
    par_zoom = {}
    for z, _, _ in tuiles:
        par_zoom[z] = par_zoom.get(z, 0) + 1
    assert man['layer'] == couche and man['theatre'] == 'syria' and man['zone'] == 'base' and man['retouche'] == 'fix'
    assert man['zoom'] == Z and man['format'] == ext
    assert man['tiles_per_zoom'] == {str(z): n for z, n in sorted(par_zoom.items())}
    assert man['tiles_total'] == len(tuiles)
    for p in man['parts']:
        assert p['name'].startswith(nom + f'_z{Z}_') and (out / p['name']).stat().st_size == p['bytes']
        assert hashlib.sha256((out / p['name']).read_bytes()).hexdigest() == p['sha256']
    assert not [p for p in out.iterdir() if p.name.endswith('.tmp') or p.name.endswith('_travail')]
    return man, tuiles


@pytest.fixture
def alt(passes):
    _ecrire_passe(passes, 'alt', 'base', _tuiles_base())
    return _ecrire_passe(passes, 'alt', 'fix', _tuiles_retouche('alt'))


def test_la_base_tient_en_plusieurs_parts(alt):
    assert len(json.loads((alt / 'alt-syria-base.json').read_text())['parts']) >= 2


def test_defaut_zoom_min_z_moins_un(alt):
    avant = _etat(alt)
    assert _retoucher() == 0
    man, tuiles = _verifier(alt, 'alt', Z - 1)
    assert sorted(k for k in tuiles if k[0] == Z - 1) == [(4, 4, 4), (4, 4, 5), (4, 5, 5)]
    assert not [k for k in tuiles if k[0] == 3]
    apres = _etat(alt)
    assert {k: v for k, v in apres.items() if k in avant} == avant       # base et retouche inchangees a l'octet
    assert all(k.startswith('alt-syria-base-fix') for k in set(apres) - set(avant))


def test_alpha_alt_binaire(alt):
    d = T.decoder_tuile(_brutes(alt, 'alt-syria-fix')[(Z, *DEMI)])
    assert set(np.unique(d[:, :, 3])) == {0, 255}


def test_zoom_min_3(alt):
    assert _retoucher('--zoom-min', '3') == 0
    man, tuiles = _verifier(alt, 'alt', 3)
    assert [k for k in tuiles if k[0] == 3] == [(3, 2, 2)]


def test_sat(passes):
    _ecrire_passe(passes, 'sat', 'base', _tuiles_base())
    out = _ecrire_passe(passes, 'sat', 'fix', _tuiles_retouche('sat'))
    assert _retoucher(couche='sat') == 0
    man, tuiles = _verifier(out, 'sat', Z - 1)
    assert man['format'] == 'webp'
    assert (out / man['parts'][0]['name']).exists()
    with tarfile.open(out / man['parts'][0]['name']) as tf:
        assert all(n.endswith('.webp') for n in tf.getnames() if n.startswith('sat-syria/'))


def test_sortie_remplacee(alt):
    assert _retoucher() == 0
    assert _retoucher() == 0
    _verifier(alt, 'alt', Z - 1)


# ------------------------------------------------------------------ les refus

def _preparer_refus(passes):
    _ecrire_passe(passes, 'alt', 'base', _tuiles_base())
    out = _ecrire_passe(passes, 'alt', 'fix', _tuiles_retouche('alt'))
    # une sortie deja la
    (out / 'alt-syria-base-fix.json').write_text('ancien', encoding='utf-8')
    (out / f'alt-syria-base-fix_z{Z}_001.tar').write_bytes(b'ancien')
    return out


def _modifier(out, nom, f):
    p = out / f'{nom}.json'
    doc = json.loads(p.read_text())
    f(doc)
    p.write_text(json.dumps(doc))


def _refus(out, capsys, *args, **kw):
    avant = _etat(out)
    with pytest.raises(SystemExit) as e:
        _retoucher(*args, **kw)
    assert e.value.code == 2
    assert _etat(out) == avant
    assert capsys.readouterr().err.startswith('ARRET')


def test_refus_manifeste_base_absent(passes, capsys):
    out = _preparer_refus(passes)
    (out / 'alt-syria-base.json').unlink()
    _refus(out, capsys)


def test_refus_manifeste_retouche_absent(passes, capsys):
    out = _preparer_refus(passes)
    (out / 'alt-syria-fix.json').unlink()
    _refus(out, capsys)


def test_refus_manifeste_illisible(passes, capsys):
    out = _preparer_refus(passes)
    (out / 'alt-syria-fix.json').write_text('{pas du json', encoding='utf-8')
    _refus(out, capsys)


def test_refus_couche_du_manifeste(passes, capsys):
    out = _preparer_refus(passes)
    _modifier(out, 'alt-syria-fix', lambda d: d.update(layer='sat'))
    _refus(out, capsys)


def test_refus_theatre_du_manifeste(passes, capsys):
    out = _preparer_refus(passes)
    _modifier(out, 'alt-syria-base', lambda d: d.update(theatre='caucasus'))
    _refus(out, capsys)


def test_refus_zooms_differents(passes, capsys):
    out = _preparer_refus(passes)
    _modifier(out, 'alt-syria-fix', lambda d: d.update(zoom=6))
    _refus(out, capsys)


def test_refus_meme_zone(passes, capsys):
    out = _preparer_refus(passes)
    _refus(out, capsys, base='base', retouche='base')


def test_refus_nom_de_zone(passes, capsys):
    out = _preparer_refus(passes)
    _refus(out, capsys, retouche='a/b')


def test_refus_zoom_min_trop_haut(passes, capsys):
    out = _preparer_refus(passes)
    _refus(out, capsys, '--zoom-min', str(Z + 1))


def test_refus_niveau_manquant(passes, capsys):
    out = _preparer_refus(passes)
    _refus(out, capsys, '--zoom-min', '2')


def test_refus_part_absente(passes, capsys):
    out = _preparer_refus(passes)
    (out / f'alt-syria-base_z{Z}_002.tar').unlink()
    _refus(out, capsys)


def test_refus_part_de_la_retouche_de_mauvaise_taille(passes, capsys):
    out = _preparer_refus(passes)
    with open(out / f'alt-syria-fix_z{Z}_001.tar', 'ab') as f:
        f.write(b'\0' * 512)
    _refus(out, capsys)


def test_refus_aucune_tuile_opaque(passes, capsys):
    _ecrire_passe(passes, 'alt', 'base', _tuiles_base())
    demi = _uni(10, 220, 10)
    demi[:, :128, 3] = 0
    out = _ecrire_passe(passes, 'alt', 'fix', {(Z, 8, 8): demi, (Z, 9, 8): demi})
    (out / 'alt-syria-base-fix.json').write_text('ancien', encoding='utf-8')
    _refus(out, capsys)


# ------------------------------------------------------------------ la lecture en flux

def test_lecture_arretee_avant_la_derniere_part(passes, capsys):
    base = _tuiles_base()
    base[(Z, *ABSENTE)] = _uni(*_couleur(Z, *ABSENTE))     # une tuile voulue absente obligerait a lire jusqu'au bout
    _ecrire_passe(passes, 'alt', 'base', base, ordre=lambda t: (-t[0], t[1], t[2]), limite=20480)   # zooms hauts d'abord
    out = _ecrire_passe(passes, 'alt', 'fix', _tuiles_retouche('alt'))
    man = json.loads((out / 'alt-syria-base.json').read_text())
    derniere = out / man['parts'][-1]['name']
    taille = derniere.stat().st_size
    derniere.write_bytes(b'x' * taille)                         # illisible, a taille egale
    with pytest.raises(tarfile.ReadError):
        tarfile.open(derniere, 'r|').next()
    assert _retoucher() == 0
    journal = capsys.readouterr().out
    assert f'{len(man["parts"]) - 1} part(s) de la base lue(s) sur {len(man["parts"])}' in journal
    man_s, tuiles = _lire_sortie(out, 'alt-syria-base-fix')
    assert {k for k in tuiles if k[0] == Z} == {(Z, x, y) for x, y in OPAQUES}
    assert len(tuiles) == 4 + 3
