"""`pack` : les archives, le manifeste et la description refaits depuis les tuiles d'une passe ; son refus d'un dossier
incomplet, les tuiles d'un autre format, la ligne d'avancement. Petites passes construites, aucun DCS."""
import json
import re

import pytest
from PIL import Image

from test_tuiles_monde import Monde, args, cfg, ecrire_passe, ft, T   # noqa: F401  (cfg : fixture)

RECT = '35.000,36.000,35.015,36.020'
INCOMPLET = 'ERROR: pass rect: its tiles are incomplete, tile was stopped before the end: run tile again\n'


def _passe(couche='alt', zoom=15, nom=None):
    z, _ = ecrire_passe(args('capture', 'Syria', couche=couche, zoom=zoom, rectangle=RECT, nom=nom), Monde('alt'))
    return z


def _lancer(commande, couche='alt', zoom=15, nom=None, *extra):
    return ft.main(args(commande, 'Syria', couche=couche, zoom=zoom, rectangle=RECT, nom=nom) + list(extra))


def _tuiler(couche='alt', zoom=15, nom=None):
    assert _lancer('tuiler', couche, zoom, nom, '--processus', '1') == 0


def _out():
    return ft.f10capture.CFG.work_dir / 'out' / 'tuiles'


def _etat(dossier):
    return {p.relative_to(dossier).as_posix(): p.read_bytes() for p in dossier.rglob('*') if p.is_file()}


def _refuse(capsys, lancer, message):
    avant = _etat(_out())
    capsys.readouterr()
    with pytest.raises(SystemExit) as e:
        lancer()
    assert e.value.code == 2
    assert capsys.readouterr() == ('', message)
    assert _etat(_out()) == avant


@pytest.mark.parametrize('couche', ['alt', 'sat'])
def test_pack_refait_les_memes_fichiers(cfg, monkeypatch, capsys, couche):
    cfg()
    monkeypatch.setattr(ft, 'TAILLE_PART_O', 40000)
    z = _passe(couche)
    _tuiler(couche)
    attendu, tuiles = _etat(_out()), _etat(z.dossier / 'tuiles')
    assert len([n for n in attendu if n.endswith('.tar')]) >= 2
    for p in _out().iterdir():
        p.unlink()
    capsys.readouterr()
    assert _lancer('pack', couche) == 0
    assert _etat(_out()) == attendu and _etat(z.dossier / 'tuiles') == tuiles
    lignes = capsys.readouterr().out.split('\n')          # hors terminal : ces trois lignes, aucune ligne d'avancement
    n = len(tuiles)
    parts = len(attendu) - 2
    assert lignes[0] == f'packing .{T.EXTENSIONS[couche]} tiles from {z.dossier / "tuiles"}...'
    assert lignes[1].startswith('tiles per zoom: z8 ')
    assert re.fullmatch(re.escape(f'{n} tiles, {parts} part(s) under {_out()}, ') + r'\d+ s', lignes[2])
    assert lignes[3:] == ['']


def test_pack_apres_un_tile_arrete_pendant_l_empaquetage(cfg, monkeypatch):
    cfg()
    z = _passe()

    def panne(*a, **k):
        raise KeyboardInterrupt
    with monkeypatch.context() as m:
        m.setattr(T, 'empaqueter', panne)
        with pytest.raises(KeyboardInterrupt):
            _tuiler()
    assert not (z.dossier / 'pyramide_tmp').exists() and not list(_out().glob('*.tar'))
    assert _lancer('pack') == 0
    assert list(_out().glob('*.tar'))


def test_pack_refuse_un_dossier_incomplet(cfg, capsys):
    cfg()
    z = _passe()
    _tuiler()
    assert not (z.dossier / 'pyramide_tmp').exists()
    (z.dossier / 'pyramide_tmp').mkdir()
    _refuse(capsys, lambda: _lancer('pack'), INCOMPLET)
    (z.dossier / 'pyramide_tmp').rmdir()
    for p in (z.dossier / 'tuiles' / '15').glob('*/*.png'):
        p.unlink()
    _refuse(capsys, lambda: _lancer('pack'), INCOMPLET)


@pytest.mark.parametrize('zoom,blocs_finis', [(12, 0), (15, 1)])
def test_un_tile_interrompu_pendant_ses_blocs_laisse_sa_marque(cfg, monkeypatch, capsys, zoom, blocs_finis):
    """Zoom 12 : une seule phase ; zoom 15 : arret au premier bloc de la seconde. Les tuiles deja ecrites restent."""
    cfg()
    z = _passe(zoom=zoom)
    reel, faits = T.traiter_bloc, []

    def bloc(*a):
        r = reel(*a)
        faits.append(r)
        if len(faits) > blocs_finis:
            raise KeyboardInterrupt
        return r
    with monkeypatch.context() as m:
        m.setattr(T, 'traiter_bloc', bloc)
        with pytest.raises(KeyboardInterrupt):
            _tuiler(zoom=zoom)
    assert (z.dossier / 'pyramide_tmp').is_dir()
    assert list((z.dossier / 'tuiles' / str(zoom)).glob('*/*.png'))
    _out().mkdir(parents=True, exist_ok=True)
    _refuse(capsys, lambda: _lancer('pack', zoom=zoom), INCOMPLET)
    _tuiler(zoom=zoom)
    assert not (z.dossier / 'pyramide_tmp').exists()


def _ancienne_marque(z):
    """Un `pyramide_tmp` reste d'un `tile` arrete : une tuile de la premiere phase illisible, et un fichier."""
    d = z.dossier / 'pyramide_tmp' / '11' / '9999'
    d.mkdir(parents=True)
    (d / '9999.npy').write_bytes(b'reste')
    (z.dossier / 'pyramide_tmp' / 'reste.txt').write_bytes(b'reste')


@pytest.mark.parametrize('pendant,ancienne', [('tuiles', False), ('tuiles', True), ('pyramide_tmp', True)])
def test_un_tile_relance_arrete_pendant_les_suppressions_laisse_sa_marque(cfg, monkeypatch, capsys, pendant, ancienne):
    cfg()
    z = _passe()
    _tuiler()
    if ancienne:
        _ancienne_marque(z)
    reel = ft.shutil.rmtree

    def rmtree(chemin, *a, **k):
        if pendant == 'tuiles' and chemin == z.dossier / 'tuiles':
            reel(chemin / '8')                             # une partie des tuiles, pas celles du zoom vise
            raise KeyboardInterrupt
        if pendant == 'pyramide_tmp' and chemin.parent == z.dossier / 'pyramide_tmp':
            raise KeyboardInterrupt
        reel(chemin, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(ft.shutil, 'rmtree', rmtree)
        with pytest.raises(KeyboardInterrupt):
            _tuiler()
    assert (z.dossier / 'pyramide_tmp').is_dir()
    assert (z.dossier / 'tuiles' / '15').is_dir() == (pendant == 'tuiles')
    _refuse(capsys, lambda: _lancer('pack'), INCOMPLET)


def test_un_tile_complet_vide_une_ancienne_marque(cfg):
    cfg()
    z = _passe()
    _tuiler()
    attendu = _etat(z.dossier / 'tuiles')
    _ancienne_marque(z)
    _tuiler()
    assert _etat(z.dossier / 'tuiles') == attendu
    assert not (z.dossier / 'pyramide_tmp').exists()


def _en_webp(z):
    for p in list((z.dossier / 'tuiles').glob('*/*/*.png')):
        with Image.open(p) as im:
            im.convert('RGBA').save(p.with_suffix('.webp'), format='WEBP')
        p.unlink()


def test_tuiles_alt_en_webp_rangees_avec_une_note_puis_refusees(cfg, capsys):
    cfg()
    _passe(nom='png')
    _tuiler(nom='png')
    z = _passe()
    _tuiler()
    _en_webp(z)
    capsys.readouterr()
    assert _lancer('pack') == 0
    lignes = capsys.readouterr().out.rstrip('\n').split('\n')
    assert len(lignes) == 4 and lignes[0].startswith('packing .webp tiles from ')
    assert lignes[-1] == ('note: these tiles are .webp: layer, land-zones, town-zones, pmtiles and patch only read .png tiles '
                          'in alt. To use them, run tile again')
    for nom in ('rect.json', 'rect.config.json'):
        assert json.loads((_out() / f'alt-syria-{nom}').read_text(encoding='utf-8'))['format'] == 'webp'

    def lancer(*argv):
        return lambda: ft.main(['f10tiles.py', *argv])
    refus = 'its tiles are .webp, but .png is expected: run tile again\n'
    couche = ('layer', 'Syria', '--layer', 'alt', '--edition', '20300101', '--passes')
    for argv, quoi in [
            ((*couche, 'rect'), 'pass'),
            (('town-zones', 'Syria', '--pass', 'rect'), 'pass'),
            (('land-zones', 'Syria', '--pass', 'rect'), 'pass'),
            (('pmtiles', 'Syria', '--layer', 'alt', '--passes', 'rect'), 'pass'),
            (('patch', 'Syria', '--layer', 'alt', '--base', 'rect', '--patch', 'png'), 'base'),
            (('patch', 'Syria', '--layer', 'alt', '--base', 'png', '--patch', 'rect'), 'patch')]:
        _refuse(capsys, lancer(*argv), f'ERROR: {quoi} rect: {refus}')
    for p in _out().glob('alt-syria-rect_*.tar'):          # le refus passe avant la lecture des parts
        p.unlink()
    _refuse(capsys, lancer('town-zones', 'Syria', '--pass', 'rect'), f'ERROR: pass rect: {refus}')

    chemin = _out() / 'alt-syria-png.json'                  # un manifeste sans `format` passe
    man = json.loads(chemin.read_text(encoding='utf-8'))
    del man['format']
    chemin.write_text(json.dumps(man), encoding='utf-8')
    assert lancer(*couche, 'png')() == 0


def _avancement(monkeypatch, capsys, terminal, erreur=None):
    """`_empaqueter_passe` avec un empaquetage simule de 2 600 000 tuiles a la part 37 ; l'ecriture de la sortie."""
    z = ft.Zone(ft.analyser(args('plan', 'Syria', rectangle=RECT)[1:]))
    horloge = iter(range(0, 10 ** 9, 500))
    monkeypatch.setattr(ft.time, 'perf_counter', lambda: next(horloge))
    monkeypatch.setattr(ft.sys.stdout, 'isatty', lambda: terminal)

    def empaqueter(*a, on_progress=None, **k):
        if on_progress is not None:
            for faites in (1, 2599999, 2600000):
                on_progress(faites, 2600000, 37)
        if erreur:
            raise erreur
        return []
    monkeypatch.setattr(T, 'empaqueter', empaqueter)
    capsys.readouterr()
    ft._empaqueter_passe(z, [(15, 0, 0, None)], _out(), 'png')
    return capsys.readouterr().out


def test_avancement_une_ligne_de_79_caracteres_au_plus_dans_un_terminal(cfg, monkeypatch, capsys):
    cfg()
    sortie = _avancement(monkeypatch, capsys, True)
    avant, *lignes = sortie.split('\r')
    assert avant == 'tiles per zoom: z15 1\n' and len(lignes) == 3 and sortie.endswith('\n') and sortie.count('\n') == 2
    assert all(len(ligne.rstrip()) <= 79 for ligne in lignes)
    assert re.fullmatch(r'\[-{20}\] 1/2600000   0\.0% \| part 37 \| \d+ h \d+ min left', lignes[0].rstrip())
    assert lignes[1].startswith('[' + '#' * 19 + '-] 2599999/2600000  99.9% | part 37 | ')     # tronque, jamais arrondi
    assert lignes[2].rstrip() == '[' + '#' * 20 + '] 2600000/2600000 100.0% | part 37 | under 1 min left'


def test_avancement_rien_hors_terminal(cfg, monkeypatch, capsys):
    cfg()
    assert _avancement(monkeypatch, capsys, False) == 'tiles per zoom: z15 1\n'


def test_avancement_termine_quand_une_erreur_coupe_l_empaquetage(cfg, monkeypatch, capsys):
    cfg()
    with pytest.raises(OSError):
        _avancement(monkeypatch, capsys, True, OSError('disk'))
    assert capsys.readouterr().out.endswith('under 1 min left\n') and ft._ligne_affichee == 0
