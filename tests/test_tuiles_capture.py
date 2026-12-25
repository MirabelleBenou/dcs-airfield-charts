"""capture/f10tiles.py : la capture en grille sur un crochet et un ecran simules (reprise, duree maximale, disque, etalonnage,
mode de la carte), `plan` et les refus d'arguments. Aucun DCS."""
import json
import random
import re
import sys
import types
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from test_tuiles_monde import (ECRAN_MOYEN, ECRAN_REEL, FauxDcs, Monde, args, cfg, ecrire_passe, f10capture, ft, T,   # noqa: F401
                               geo)

RECT = '35.000,36.000,35.030,36.060'           # ~ 3,3 x 5,5 km : une douzaine de cases au zoom 15 sur ECRAN_MOYEN


class Horloge:
    """Horloge simulee : avance de `pas` secondes a chaque prise de vue du faux crochet."""

    def __init__(self, pas=10.0):
        self.t, self.pas = 0.0, pas

    def __call__(self):
        return self.t


@pytest.fixture
def monde_capture(cfg, monkeypatch):
    """Faux DCS (ecran moyen, monde bruite) installe, mode de la carte reconnu comme Alt, horloge simulee."""
    cfg(ecran=ECRAN_MOYEN)
    dcs = FauxDcs(Monde('bruit'), ECRAN_MOYEN).installer(monkeypatch)
    horloge = Horloge()
    monkeypatch.setattr(ft, '_horloge', horloge)
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('alt', 0.5, 100.0))
    hook = dcs.hook_xz

    def hook_horloge(x, z, alt):
        horloge.t += horloge.pas
        return hook(x, z, alt)
    monkeypatch.setattr(f10capture, 'hook_xz', hook_horloge)
    return dcs, horloge


def _zone(argv):
    return ft.Zone(ft._parser().parse_args(ft._recoller_rectangle(argv[1:])))


def _cases_prises(dcs, g):
    pos = {(round(c['x'], 3), round(c['z'], 3)) for c in g['cases']}
    return [p for p in dcs.prises if (p[0], p[1]) in pos]


# ------------------------------------------------------------------ TU4 : la reprise

def test_tu4_reprise_chaque_case_une_fois_et_une_seule(monde_capture, monkeypatch, capsys):
    dcs, horloge = monde_capture
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    z = _zone(argv)
    n_calib = 9                                            # prises de vue avant les cases : decalage, point de controle du mode, decalage, etalonnage (6)
    ecrites = []
    ecrire = ft._ecrire_image
    monkeypatch.setattr(ft, '_ecrire_image', lambda img, chemin, couche: (ecrites.append(chemin.name), ecrire(img, chemin, couche))[1])
    rng = random.Random(4)
    assert ft.main(args('plan', 'Syria', zoom=15, rectangle=RECT)) == 0
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    total = len(g['cases'])
    assert total >= 8

    def execution(duree=None, panne_a=None):
        dcs.panne = (lambda n, base=len(dcs.prises): RuntimeError('crochet muet') if n == base + 1 + n_calib + panne_a else None) \
            if panne_a is not None else None
        horloge.t = 0.0
        extra = [f'--duree-max-s={duree}'] if duree else []
        return ft.executer(argv + extra)

    # 1. exception levee a une case tiree au sort
    k1 = rng.randint(2, total - 4)
    assert execution(panne_a=k1) == 3
    assert (f10capture.CFG.work_dir / 'sync' / 'QUESTION.txt').read_text(encoding='utf-8').startswith('RuntimeError: crochet muet')
    assert sum(1 for p in z.dossier.glob('r*_c*.webp')) == k1
    # 2. duree maximale depassee : elle s'arrete d'elle-meme, proprement (code 0, INCOMPLET, camera relachee)
    liberees = dcs.liberations
    capsys.readouterr()
    m = rng.randint(1, 2)
    assert execution(duree=n_calib * 10 + 10 * m + 3) == 0
    sortie = capsys.readouterr().out
    assert f'INCOMPLETE {k1 + m}/{total}' in sortie and dcs.liberations == liberees + 1
    # 3. deuxieme exception, 4. deuxieme duree depassee, 5. fin
    k2 = rng.randint(1, max(1, total - k1 - m - 3))
    assert execution(panne_a=k2) == 3
    assert execution(duree=n_calib * 10 + 10 + 3) == 0
    assert execution() == 0
    assert 'COMPLETE' in capsys.readouterr().out
    # une reprise sur une grille complete ne capture rien
    avant = len(dcs.prises)
    assert execution() == 0 and len(dcs.prises) == avant
    # chaque case : une image ecrite, une prise de vue reussie, une ligne de captures.jsonl
    assert sorted(ecrites) == sorted(T.nom_image('alt', c['row'], c['col']) for c in g['cases'])
    assert len(set(ecrites)) == total
    prises = _cases_prises(dcs, g)
    assert len(prises) == total and len(set(prises)) == total
    lignes = [json.loads(l) for l in (z.dossier / 'captures.jsonl').read_text(encoding='utf-8').splitlines()]
    assert len(lignes) == total and len({(l['row'], l['col']) for l in lignes}) == total
    assert all(set(l) >= {'row', 'col', 'x', 'z', 'rendered_x', 'rendered_z', 'rendered_alt', 'delay_s', 'mpp'} for l in lignes)
    assert not list(z.dossier.glob('*.tmp'))
    # chaque execution a note son etalonnage au grille.json ; l'echelle mesuree est celle de la ligne de captures
    g2 = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    assert len(g2['calibrations']) == 5 and g2['cases'] == g['cases']
    assert all(c['mpp'] == pytest.approx(T.mpp_camera(g['commanded_alt_m']), rel=0.01) for c in g2['calibrations'])
    assert {l['mpp'] for l in lignes} <= {c['mpp'] for c in g2['calibrations']}
    assert all(c['mode'] == 'alt' for c in g2['calibrations'])


def test_tu4_ordre_serpentin_et_altitude_commandee(monde_capture):
    dcs, _ = monde_capture
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.executer(argv) == 0
    z = _zone(argv)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    prises = _cases_prises(dcs, g)
    ordre = [(c['row'], c['col']) for c in T.ordre_serpentin(g['cases'])]
    par_pos = {(round(c['x'], 3), round(c['z'], 3)): (c['row'], c['col']) for c in g['cases']}
    assert [par_pos[(p[0], p[1])] for p in prises] == ordre
    assert all(p[2] == round(g['commanded_alt_m'], 1) for p in prises)


def test_tu4_images_alt_et_sat_webp_sans_perte(cfg, monkeypatch):
    for couche in ('alt', 'sat'):
        cfg(ecran=ECRAN_MOYEN)
        dcs = FauxDcs(Monde('bruit'), ECRAN_MOYEN).installer(monkeypatch)
        monkeypatch.setattr(T, 'mode_de_image', lambda img, c=couche: (c, 0.1, 50.0))
        argv = args('capture', 'Syria', couche=couche, zoom=15, rectangle='35.0,36.0,35.01,36.01', nom='un')
        assert ft.executer(argv) == 0
        z = _zone(argv)
        fichiers = sorted(z.dossier.glob('r*_c*.webp'))
        assert fichiers and not list(z.dossier.glob('r*_c*.*.tmp'))
        g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
        c = g['cases'][0]
        alt = g['commanded_alt_m']
        dcs.hook_xz(c['x'], c['z'], alt)
        attendu = f10capture.crop(dcs.grab())
        chemin = z.dossier / T.nom_image(couche, c['row'], c['col'])
        with Image.open(chemin) as im:
            assert im.format == 'WEBP'
        lu = T.charger_image_rgb(chemin)
        assert lu.shape == attendu.shape and (lu == attendu).all()                  # sans perte, Alt et Sat compris
        assert lu.shape[1] == ECRAN_MOYEN[0] - 90 and lu.shape[0] == ECRAN_MOYEN[1] - 36


# ------------------------------------------------------------------ les images PNG deja prises

def _en_png(chemin):
    """La meme image en PNG, a la place du .webp."""
    with Image.open(chemin) as im:
        im.save(chemin.with_suffix('.png'), format='PNG')
    chemin.unlink()
    return chemin.with_suffix('.png')


def test_reprise_et_sources_melent_png_et_webp(monde_capture, monkeypatch, capsys):
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.main(args('plan', 'Syria', zoom=15, rectangle=RECT)) == 0
    z = _zone(argv)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    c0 = g['cases'][0]
    ancien = z.dossier / f"r{c0['row']}_c{c0['col']}.png"
    Image.fromarray(Monde('bruit').image(c0['x'], c0['z'], g['mpp_planned'], *g['usable_px'])).save(ancien)
    avant = ancien.read_bytes()
    ecrites = []
    ecrire = ft._ecrire_image
    monkeypatch.setattr(ft, '_ecrire_image', lambda img, chemin, couche: (ecrites.append(chemin.name), ecrire(img, chemin, couche))[1])
    capsys.readouterr()
    assert ft.executer(argv) == 0
    n = len(g['cases'])
    sortie = capsys.readouterr().out.splitlines()
    assert f'resuming: 1/{n} pictures already there, {n - 1} to take' in sortie and sortie[-1] == f'COMPLETE {n}/{n}'
    assert sorted(ecrites) == sorted(T.nom_image('alt', c['row'], c['col']) for c in g['cases'][1:])
    assert ancien.read_bytes() == avant and not ancien.with_suffix('.webp').exists()
    sources, absentes = T.sources_de_grille(g, T.lire_captures(z.dossier), z.dossier)
    assert absentes == [] and len(sources.cles) == n and str(ancien) in sources.cles


def test_le_webp_l_emporte_sur_le_png(tmp_path):
    assert T.chemin_image(tmp_path, 2, 3) is None
    (tmp_path / 'r2_c3.png').write_bytes(b'x')
    assert T.chemin_image(tmp_path, 2, 3) == tmp_path / 'r2_c3.png'
    (tmp_path / 'r2_c3.webp').write_bytes(b'x')
    assert T.chemin_image(tmp_path, 2, 3) == tmp_path / 'r2_c3.webp'
    grille = {'layer': 'alt', 'mpp_planned': 1.0, 'usable_px': [10, 10], 'crop_offset_px': [0.0, 0.0],
              'cases': [{'row': 2, 'col': 3, 'x': 0.0, 'z': 0.0}]}
    assert T.sources_de_grille(grille, [], tmp_path)[0].cles == [str(tmp_path / 'r2_c3.webp')]


def test_passe_alt_toute_en_png_deja_complete(monde_capture, capsys):
    dcs, _ = monde_capture
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.executer(argv) == 0
    z = _zone(argv)
    for p in sorted(z.dossier.glob('r*_c*.webp')):
        _en_png(p)
    n, prises = len(list(z.dossier.glob('r*_c*.png'))), len(dcs.prises)
    capsys.readouterr()
    assert ft.executer(argv) == 0
    assert capsys.readouterr().out.splitlines() == [f'COMPLETE {n}/{n}']
    assert len(dcs.prises) == prises and not list(z.dossier.glob('r*_c*.webp'))


def test_tu4_grille_aux_arguments_differents_refusee(monde_capture):
    argv = args('capture', 'Syria', zoom=15, rectangle='35.0,36.0,35.02,36.04', nom='z')
    assert ft.executer(argv) == 0
    z = _zone(argv)
    avant = (z.dossier / 'grille.json').read_text(encoding='utf-8')
    for autre in (args('capture', 'Syria', zoom=15, rectangle='35.0,36.0,35.03,36.04', nom='z'),
                  args('plan', 'Syria', zoom=15, rectangle='35.0,36.0,35.02,36.05', nom='z')):
        with pytest.raises(SystemExit) as e:
            ft.executer(autre)
        assert e.value.code == 2
    assert (z.dossier / 'grille.json').read_text(encoding='utf-8') == avant                # jamais reecrite
    # la meme grille, autrement dite (autre nom de fichier) : la meme passe, acceptee
    assert ft.executer(argv) == 0


def test_tu4_une_image_non_stable_n_est_pas_enregistree(monde_capture, monkeypatch, capsys):
    dcs, _ = monde_capture
    reel = f10capture.move_and_stabilize
    appels = []

    def instable(x, z, alt, expect_change=True, **kw):
        img, delai, n, ok, cmd = reel(x, z, alt, expect_change, **kw)
        appels.append((x, z))
        if len(appels) in (12, 13):                           # une case (decalage, controle, decalage et etalonnage en prennent 9) et sa relance
            return img, 10.0, n, False, cmd
        return img, delai, n, ok, cmd
    monkeypatch.setattr(f10capture, 'move_and_stabilize', instable)
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.executer(argv) == 0
    z = _zone(argv)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    n = len(g['cases'])
    sortie = capsys.readouterr().out
    assert 'NOT STABLE' in sortie and f'INCOMPLETE {n - 1}/{n}' in sortie
    assert len(list(z.dossier.glob('r*_c*.webp'))) == n - 1
    # la reprise reprend ce qui manque
    monkeypatch.setattr(f10capture, 'move_and_stabilize', reel)
    assert ft.executer(argv) == 0 and len(list(z.dossier.glob('r*_c*.webp'))) == n


# ------------------------------------------------------------------ le disque

def test_disque_insuffisant_avant_la_premiere_case(monde_capture, monkeypatch):
    dcs, _ = monde_capture
    vu = []
    monkeypatch.setattr(ft, '_espace_libre', lambda p: vu.append(p) or 15 * 10 ** 9)
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    # 3 Mo (alt) par case avant la premiere image : n cases + 10 Go
    z = _zone(argv)
    ft.main(args('plan', 'Syria', zoom=15, rectangle=RECT))
    n = len(json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))['cases'])
    assert n * 3 * 10 ** 6 < 5 * 10 ** 9
    monkeypatch.setattr(ft, '_espace_libre', lambda p: 10 * 10 ** 9 + n * 3 * 10 ** 6 - 1)
    assert ft.executer(argv) == 3
    q = (f10capture.CFG.work_dir / 'sync' / 'QUESTION.txt').read_text(encoding='utf-8')
    assert 'not enough disk space' in q and dcs.prises == []                 # rien n'a ete capture
    monkeypatch.setattr(ft, '_espace_libre', lambda p: 10 * 10 ** 9 + n * 3 * 10 ** 6)
    assert ft.executer(argv) == 0


def test_disque_controle_toutes_les_200_cases(monde_capture, monkeypatch):
    dcs, _ = monde_capture
    monkeypatch.setattr(ft, 'CONTROLE_DISQUE_CASES', 3)
    appels = []

    def libre(p):
        appels.append(1)
        return 10 ** 15 if len(appels) < 3 else 0                  # le disque se remplit au troisieme controle
    monkeypatch.setattr(ft, '_espace_libre', libre)
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.executer(argv) == 3
    z = _zone(argv)
    # controles : avant la premiere case (1), apres 3 cases (2), apres 6 (3 : arret)
    assert len(appels) == 3 and len(list(z.dossier.glob('r*_c*.webp'))) == 6
    assert dcs.liberations >= 1


def test_disque_avec_la_taille_moyenne_des_images_deja_faites(monde_capture, monkeypatch):
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.executer(argv + ['--duree-max-s=115']) == 0      # 9 prises avant les cases (90 s), puis deux cases
    z = _zone(argv)
    images = sorted(z.dossier.glob('r*_c*.webp'))
    assert images
    moy = sum(p.stat().st_size for p in images) / len(images)
    n = len(json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))['cases'])
    reste = n - len(images)
    monkeypatch.setattr(ft, '_espace_libre', lambda p: 10 * 10 ** 9 + reste * moy - 1000)
    assert ft.executer(argv) == 3
    monkeypatch.setattr(ft, '_espace_libre', lambda p: 10 * 10 ** 9 + reste * moy + 1000)
    assert ft.executer(argv) == 0


# ------------------------------------------------------------------ l'etalonnage et le mode (TU10)

def _calibrate_faux(dcs, appels=None):
    """Remplace `calibrate` : une prise de vue au coin Nord-Ouest (crochet et ecran simules), puis une mesure canned. Le mode de la
    carte ne se lit plus sur l'etalonnage : l'image n'est pas enregistree. `appels` : liste qui compte les appels."""
    def calibrate(zone, alt, mpp_pred, odir, label, prog=None):
        if appels is not None:
            appels.append(odir)
        f10capture.move_and_stabilize(zone['x_max'], zone['z_min'], alt)
        return {'measures': [mpp_pred] * 4, 'mean': mpp_pred, 'max_spread_rel': 0.0, 'predicted': mpp_pred,
                'dev_vs_predicted_rel': 0.0, 'align_deg_max': 0.0, 'peaks': [1.0] * 4, 'detail': {}}
    return calibrate


def _trouver_bruit_inconnu():
    """Nombre de colonnes bruitees qui donne a l'image Alt un aplat entre 0,15 et 0,30 (mode inconnu)."""
    monde = Monde('alt')
    for cols in range(900, 3440, 50):
        d = FauxDcs(monde, ECRAN_REEL, bruit_cols=cols)
        d.cam = (219000.0, -48000.0, 4400.0)
        a, s = T.mesurer_centre(np.ascontiguousarray(f10capture.crop(d.grab())[300:1100, 800:2600]))
        if 0.15 < a < 0.30:
            return cols
    raise AssertionError('aucun bruit ne donne un mode inconnu')


@pytest.mark.parametrize('vu,monde,bruit_cols', [('map', 'map', 0), ('sat', 'alt', 3440), ('inconnu', 'alt', None)])
def test_tu10_la_passe_s_arrete_sur_un_mode_autre_que_la_couche(cfg, monkeypatch, vu, monde, bruit_cols):
    cfg(ecran=ECRAN_REEL)
    if bruit_cols is None:
        bruit_cols = _trouver_bruit_inconnu()
    dcs = FauxDcs(Monde(monde), ECRAN_REEL, bruit_cols=bruit_cols).installer(monkeypatch)
    appels = []
    monkeypatch.setattr(f10capture, 'calibrate', _calibrate_faux(dcs, appels))
    argv = args('capture', 'Syria', zoom=15, rectangle='35.0,36.0,35.02,36.04')
    assert ft.executer(argv) == 3
    q = (f10capture.CFG.work_dir / 'sync' / 'QUESTION.txt').read_text(encoding='utf-8')
    assert f'the F10 map is in {"unknown" if vu == "inconnu" else vu} mode (flat share ' in q and 'saturation ' in q and 'instead of alt' in q
    z = _zone(argv)
    img_mode = z.dossier / 'etalonnage_001' / 'mode.png'
    assert img_mode.is_file() and f'image {img_mode}, point HMed16' in q          # l'image du mode et le point de controle sont nommes
    assert not list(z.dossier.glob('r*_c*.*'))                                    # aucune case capturee
    assert len(dcs.prises) == 2 and dcs.liberations >= 1 and appels == []         # deux prises (decalage, point de controle), pas d'etalonnage
    assert dcs.prises[1][2] == round(ft.point_controle_mode('Syria', 0.0, 0.0)['alt_m'], 1)   # a l'altitude du z15, pas de la passe
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    assert g['calibrations'] == []                                                # l'outil ne change jamais le mode ni n'avance


def test_tu10_un_mode_alt_est_accepte_en_couche_alt(cfg, monkeypatch):
    cfg(ecran=ECRAN_REEL)
    dcs = FauxDcs(Monde('alt'), ECRAN_REEL).installer(monkeypatch)
    monkeypatch.setattr(f10capture, 'calibrate', _calibrate_faux(dcs))
    argv = args('capture', 'Syria', zoom=15, rectangle='35.0,36.0,35.02,36.04')
    assert ft.executer(argv + ['--duree-max-s=3']) == 0
    z = _zone(argv)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    cal = g['calibrations'][0]
    assert cal['mode'] == 'alt' and cal['aplat'] >= 0.30
    assert cal['mode_airfield'] == 'HMed16' and cal['mode_image'] == 'mode.png' and cal['mode_alt_m'] == pytest.approx(7825, abs=15)
    assert (z.dossier / cal['folder'] / cal['mode_image']).is_file()


def test_etalonnage_refuse_arrete_la_passe(monde_capture, monkeypatch):
    dcs, _ = monde_capture

    def calibrate(*a, **k):
        raise f10capture.CalibrationFailed('moyenne trop loin de la prevision')
    monkeypatch.setattr(f10capture, 'calibrate', calibrate)
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.executer(argv) == 3
    q = (f10capture.CFG.work_dir / 'sync' / 'QUESTION.txt').read_text(encoding='utf-8')
    assert 'moyenne trop loin de la prevision' in q
    assert not list(_zone(argv).dossier.glob('r*_c*.*')) and dcs.liberations >= 1


def test_etalonnage_a_l_aerodrome_le_plus_proche_du_centre(monde_capture, monkeypatch):
    dcs, _ = monde_capture
    vus = []
    reel = f10capture.calibrate

    def calibrate(zone, alt, mpp_pred, odir, label, prog=None):
        vus.append((zone, alt, mpp_pred, label))
        return reel(zone, alt, mpp_pred, odir, label, prog)
    monkeypatch.setattr(f10capture, 'calibrate', calibrate)
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.executer(argv + ['--duree-max-s=3']) == 0
    (zone, alt, pred, label), = vus
    from render import dcsdata
    z = _zone(argv)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    xs, zs = [c['x'] for c in g['cases']], [c['z'] for c in g['cases']]
    cx, cz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2
    terrain = dcsdata.load_terrain('Syria')
    proche = min(terrain.airports.values(), key=lambda a: (a.position.x - cx) ** 2 + (a.position.y - cz) ** 2)
    assert (zone['x_min'] + zone['x_max']) / 2 == pytest.approx(proche.position.x)
    assert (zone['z_min'] + zone['z_max']) / 2 == pytest.approx(proche.position.y)
    assert alt == pytest.approx(g['commanded_alt_m']) and pred == pytest.approx(T.mpp_camera(alt))   # l'echelle prevue : la loi
    assert proche.name in label


# ------------------------------------------------------------------ les arguments

def test_arguments_refuses(cfg, capsys):
    cfg()
    base = ['f10tiles.py', 'plan', 'Syria', '--couche', 'alt', '--zoom', '15']
    for argv, code in [(base + ['--rectangle', '35,36,35.1,36.1', '--emprise', 'x.geojson'], 2),     # les deux
                       (base, 2),                                                                  # aucun des deux
                       (['f10tiles.py', 'plan', 'Syria', '--couche', 'map', '--zoom', '15', '--rectangle', '35,36,35.1,36.1'], 2),
                       (['f10tiles.py', 'plan', 'Syria', '--couche', 'alt', '--zoom', '19', '--rectangle', '35,36,35.1,36.1'], 2),
                       (['f10tiles.py', 'plan', 'Syria', '--couche', 'alt', '--zoom', '7', '--rectangle', '35,36,35.1,36.1'], 2),
                       (base + ['--rectangle', '35,36,34,36.1'], 2),                              # lat_s > lat_n
                       (base + ['--rectangle', '35,36,35.1'], 2),
                       (base + ['--rectangle', 'a,b,c,d'], 2),
                       (base + ['--rectangle', '35,36,35.1,36.1', '--nom', 'a b'], 2),
                       (base + ['--emprise', '/introuvable.geojson'], 2),
                       (['f10tiles.py', 'plan', 'Atlantide', '--couche', 'alt', '--zoom', '15', '--rectangle', '35,36,35.1,36.1'], 2),
                       (['f10tiles.py', 'tuiler', 'Syria', '--couche', 'alt', '--zoom', '15', '--rectangle', '35,36,35.1,36.1',
                         '--processus', '0'], 2),
                       (['f10tiles.py', 'aerodromes', 'Syria', 'Inconnue'], 2),
                       (['f10tiles.py', 'inconnu'], 2)]:
        with pytest.raises(SystemExit) as e:
            ft.main(argv)
        assert e.value.code == code, argv


def test_rectangle_negatif_et_nom_de_la_zone(cfg):
    cfg()
    a = ft._parser().parse_args(ft._recoller_rectangle(['plan', 'Syria', '--couche', 'alt', '--zoom', '15',
                                                         '--rectangle', '-3.5,-10,-3.0,-9.5']))
    z = ft.Zone(a)
    assert z.nom == 'rect' and z.id_emprise['rectangle'] == [-3.5, -10.0, -3.0, -9.5]
    z = ft.Zone(ft._parser().parse_args(['plan', 'Syria', '--couche', 'sat', '--zoom', '12', '--rectangle=35,36,35.1,36.1',
                                         '--nom', 'ma-zone']))
    assert z.dossier.name == 'sat-syria-z12-ma-zone' and z.nom_sortie == 'sat-syria-ma-zone'
    assert z.dossier.parent.name == 'tuiles_brut' and z.dossier.parent.parent == f10capture.CFG.work_dir
    z = ft.Zone(ft._parser().parse_args(['plan', 'Germany Cold War', '--couche', 'alt', '--zoom', '12', '--rectangle=51,10,51.1,10.1']))
    assert z.cle == 'germanycoldwar' and z.dossier.name == 'alt-germanycoldwar-z12-rect'


def test_plan_ne_touche_pas_dcs_et_ecrit_la_grille(cfg, monkeypatch, capsys):
    cfg(ecran=ECRAN_REEL)

    def interdit(*a, **k):
        raise AssertionError('plan ne touche pas DCS')
    for nom in ('hook_xz', 'grab', 'move_and_stabilize', 'calibrate', 'hook_release'):
        monkeypatch.setattr(f10capture, nom, interdit)
    assert ft.main(args('plan', 'Syria', zoom=17, rectangle='35.0,36.0,35.1,36.1', nom='essai')) == 0
    sortie = capsys.readouterr().out
    for mot in ('commanded altitude:', 'images:', 'tiles at zoom 17:', 'estimated disk space:'):
        assert mot in sortie
    z = ft.Zone(ft._parser().parse_args(['plan', 'Syria', '--couche', 'alt', '--zoom', '17', '--rectangle=35.0,36.0,35.1,36.1',
                                         '--nom', 'essai']))
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    assert g['theatre'] == 'syria' and g['layer'] == 'alt' and g['zoom'] == 17 and g['zone'] == 'essai'
    assert g['extent'] == {'rectangle': [35.0, 36.0, 35.1, 36.1]}
    assert g['usable_px'] == [3350, 1404] and g['overlap_px'] == 32 and g['crop_offset_px'] == [18.0, 45.0]
    assert g['mpp_planned'] == pytest.approx(T.mpp_tuile(17, 35.1))
    assert g['commanded_alt_m'] == pytest.approx(T.altitude_commandee(g['mpp_planned']))
    assert len(g['cases']) >= 1 and g['calibrations'] == [] and not list(z.dossier.glob('r*_c*.*'))
    # un deuxieme plan, memes arguments : la grille est conservee telle quelle
    avant = (z.dossier / 'grille.json').read_text(encoding='utf-8')
    assert ft.main(args('plan', 'Syria', zoom=17, rectangle='35.0,36.0,35.1,36.1', nom='essai')) == 0
    assert (z.dossier / 'grille.json').read_text(encoding='utf-8') == avant


def test_les_constantes_de_f10capture_sont_celles_de_l_outil():
    assert T.MPP_PAR_ALT_M == f10capture.MPP_PER_ALT_M
    assert f10capture.crop_offset(1.0) == (18.0, 45.0)
    assert ft.RECOUVREMENT_PX == 32 and ft.RECOUVREMENT_PX != f10capture.OVERLAP
    assert (T.MODE_X0, T.MODE_Y0, T.MODE_W, T.MODE_H) == (800, 300, 1800, 800)


# ------------------------------------------------------------------ zones uniformes : le calme sans changement

RECT_PETIT = '35.000,36.000,35.012,36.024'        # quelques cases au zoom 15 sur ECRAN_MOYEN


class MondeUniforme(Monde):
    """Une seule couleur partout (mer ouverte de la carte Alt)."""

    def couleur(self, x, z):
        forme = np.broadcast(np.asarray(x), np.asarray(z)).shape
        return np.full(forme + (3,), (60, 110, 170), np.uint8)


class MondeAplatPresDuControle(MondeUniforme):
    """Uniforme partout, sauf a 3 km du point de controle du mode de Syria (qui couvre aussi son point de decalage) : la prise du
    mode y voit du relief (une zone uniforme n'est pas stable sans `calme_s`, et la prise du point de controle n'en a pas)."""

    def couleur(self, x, z):
        x, z = np.asarray(x, float), np.asarray(z, float)
        plat = super().couleur(x, z)
        proche = (np.abs(x + 35051.0) < 3000) & (np.abs(z - 74811.0) < 3000)
        return np.where(proche[..., None], Monde('bruit').couleur(x, z), plat)


class HorlogeSim:
    """Temps simule pour f10capture : `sleep` avance l'horloge, aucune attente reelle."""

    def __init__(self):
        self.t = 0.0

    def perf_counter(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FauxDcsRetard(FauxDcs):
    """Faux DCS dont le rendu montre la nouvelle position seulement `retard_s` secondes (simulees) apres la commande."""

    def __init__(self, monde, ecran, horloge, retard_s):
        super().__init__(monde, ecran)
        self.horloge, self.retard_s = horloge, retard_s
        self.cam_vue, self.t_cmd = self.cam, -1e9

    def hook_xz(self, x, z, alt):
        if (x, z, alt) != self.cam:                 # le rappel de maintien de la meme position ne relance pas le delai
            self.cam_vue = self.cam if self.horloge.t - self.t_cmd >= self.retard_s else self.cam_vue
            self.t_cmd = self.horloge.t
        return super().hook_xz(x, z, alt)

    def grab(self):
        vraie = self.cam
        if self.horloge.t - self.t_cmd < self.retard_s:
            self.cam = self.cam_vue
        try:
            return super().grab()
        finally:
            self.cam = vraie


def _passe_sim(cfg, monkeypatch, monde, retard_s=None):
    cfg(ecran=ECRAN_MOYEN)
    horloge = HorlogeSim()
    dcs = (FauxDcs(monde, ECRAN_MOYEN) if retard_s is None else FauxDcsRetard(monde, ECRAN_MOYEN, horloge, retard_s))
    dcs.installer(monkeypatch)
    monkeypatch.setattr(f10capture, 'time', types_ns(horloge))
    monkeypatch.setattr(ft, '_horloge', horloge.perf_counter)
    monkeypatch.setattr(T, 'mode_de_image', lambda img: ('alt', 0.5, 100.0))
    monkeypatch.setattr(f10capture, 'calibrate', _calibrate_faux(dcs))
    return dcs, horloge


def types_ns(horloge):
    return types.SimpleNamespace(perf_counter=horloge.perf_counter, sleep=horloge.sleep)


def _lignes_et_sortie(argv, capsys):
    capsys.readouterr()
    assert ft.executer(argv) == 0
    sortie = [l for l in capsys.readouterr().out.splitlines() if l.strip()]
    z = _zone(argv)
    lignes = [json.loads(l) for l in (z.dossier / 'captures.jsonl').read_text(encoding='utf-8').splitlines()]
    return z, lignes, sortie


def test_zone_uniforme_prise_au_calme_sans_changement(cfg, monkeypatch, capsys):
    _passe_sim(cfg, monkeypatch, MondeAplatPresDuControle('alt'))      # des aplats partout, sauf du relief au point de controle du mode
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT_PETIT)
    z, lignes, sortie = _lignes_et_sortie(argv, capsys)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    n = len(g['cases'])
    assert n >= 2 and len(lignes) == n
    assert all(l['unchanged'] is True and l['first_change_s'] is None for l in lignes)
    assert all(ft.CALME_S <= l['delay_s'] < ft.CALME_S + 0.5 for l in lignes)
    assert not any('NOT STABLE' in l for l in sortie)
    assert sortie[-1] == f'COMPLETE {n}/{n}' and sortie[-2] == f'unchanged {n}'
    assert len(list(z.dossier.glob('r*_c*.webp'))) == n


def test_zone_texturee_inchangee_a_la_base(cfg, monkeypatch, capsys):
    dcs, _ = _passe_sim(cfg, monkeypatch, Monde('bruit'))
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT_PETIT)
    z, lignes, sortie = _lignes_et_sortie(argv, capsys)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    n = len(g['cases'])
    assert len(lignes) == n and all(l['unchanged'] is False and l['first_change_s'] is not None for l in lignes)
    assert all(l['delay_s'] < ft.CALME_S for l in lignes)
    assert sortie[-1] == f'COMPLETE {n}/{n}' and sortie[-2] == 'unchanged 0'
    for c in g['cases']:
        dcs.hook_xz(c['x'], c['z'], g['commanded_alt_m'])
        attendu = f10capture.crop(dcs.grab())
        lu = T.charger_image_rgb(z.dossier / T.nom_image('alt', c['row'], c['col']))
        assert (lu == attendu).all()


def test_rendu_en_retard_enregistre_la_nouvelle_case(cfg, monkeypatch, capsys):
    dcs, _ = _passe_sim(cfg, monkeypatch, Monde('bruit'), retard_s=ft.CALME_S - 0.5)
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT_PETIT)
    z, lignes, sortie = _lignes_et_sortie(argv, capsys)
    g = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))
    n = len(g['cases'])
    assert sortie[-1] == f'COMPLETE {n}/{n}' and sortie[-2] == 'unchanged 0'
    assert all(l['unchanged'] is False and ft.CALME_S - 0.7 <= l['first_change_s'] < ft.CALME_S for l in lignes)
    monde = Monde('bruit')
    for c in g['cases']:
        mpp = T.mpp_camera(g['commanded_alt_m'])
        attendu = f10capture.crop(monde.image(c['x'], c['z'], mpp, *ECRAN_MOYEN))
        lu = T.charger_image_rgb(z.dossier / T.nom_image('alt', c['row'], c['col']))
        assert (lu == attendu).all()                                   # la nouvelle case, pas celle d'avant


def test_calme_s_none_zone_uniforme_n_est_pas_stable_au_plafond(cfg, monkeypatch):
    dcs, horloge = _passe_sim(cfg, monkeypatch, MondeUniforme('alt'))
    dcs.hook_xz(10000.0, 20000.0, 2000.0)
    f10capture._last = None
    t0 = horloge.t
    img, delai, n, ok, cmd = f10capture.move_and_stabilize(10300.0, 20000.0, 2000.0)
    assert ok is False and delai > f10capture.TIMEOUT_S and horloge.t - t0 > f10capture.TIMEOUT_S
    assert f10capture.derniere_prise['unchanged'] is False
    img, delai, n, ok, cmd = f10capture.move_and_stabilize(10600.0, 20000.0, 2000.0, calme_s=3.0)
    assert ok is True and 3.0 <= delai < 3.5 and f10capture.derniere_prise == {'unchanged': True, 'first_change_s': None}


# ------------------------------------------------------------------ ce que la capture dit au demarrage

def _poser(dossier, ext, n, debut=900):
    """n images vides dans `dossier`, de cases hors de la grille."""
    dossier.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        (dossier / f'r{debut + i}_c0.{ext}').write_bytes(b'')


def _demarrage(argv, capsys):
    """(zone, lignes) d'une execution arretee juste apres les prises d'avant les cases."""
    capsys.readouterr()
    assert ft.executer(argv + ['--duree-max-s=3']) == 0
    return _zone(argv), capsys.readouterr().out.splitlines()


def _total(z):
    return len(json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))['cases'])


def test_demarrage_a_zero_puis_reprise(monde_capture, capsys):
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    z, lignes = _demarrage(argv, capsys)
    n = _total(z)
    assert lignes[:2] == [f'folder: {z.dossier}', f'starting: {n} pictures to take']
    assert lignes[2].startswith('calibration: ') and not any(l.startswith(('WARNING', 'note:')) for l in lignes)
    premiere = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))['cases'][0]
    (z.dossier / T.nom_image('alt', premiere['row'], premiere['col'])).write_bytes(b'x')
    _, lignes = _demarrage(argv, capsys)
    assert lignes[:2] == [f'folder: {z.dossier}', f'resuming: 1/{n} pictures already there, {n - 1} to take']


def test_passe_complete_une_seule_ligne(monde_capture, capsys):
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.executer(argv) == 0
    z = _zone(argv)
    n = _total(z)
    _poser(z.dossier, 'webp', 2)
    _poser(z.dossier.parent / 'alt-syria-z15-autre', 'png', 2)
    capsys.readouterr()
    assert ft.executer(argv) == 0
    assert capsys.readouterr().out.splitlines() == [f'COMPLETE {n}/{n}']


def test_autres_passes_signalees_a_zero_seulement(monde_capture, capsys):
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    z = _zone(argv)
    racine = z.dossier.parent
    _poser(racine / 'alt-syria-z15-ouest', 'png', 2)
    _poser(racine / 'alt-syria-z15-est-2', 'webp', 1)
    _poser(racine / 'alt-syria-z15-est-2', 'png', 3, debut=950)
    _poser(racine / 'alt-syria-z14-zoom', 'png', 9)
    _poser(racine / 'sat-syria-z15-couche', 'webp', 9)
    _poser(racine / 'alt-caucasus-z15-theatre', 'png', 9)
    _poser(racine / 'alt-syria-z15-ouest_instables', 'png', 9)
    (racine / 'alt-syria-z15-vide').mkdir()
    (racine / 'alt-syria-z15-vide' / 'mode.png').write_bytes(b'')
    (racine / 'alt-syria-z15-fichier').write_bytes(b'')                   # pas un dossier : illisible, ignore
    note = ('note: other passes of this theatre, layer and zoom already have pictures: est-2 (4), ouest (2); to go on with one '
            'of them, press Ctrl+C and use its --name')
    _, lignes = _demarrage(argv, capsys)
    assert lignes[2] == note
    premiere = json.loads((z.dossier / 'grille.json').read_text(encoding='utf-8'))['cases'][0]
    (z.dossier / T.nom_image('alt', premiere['row'], premiere['col'])).write_bytes(b'x')
    _, lignes = _demarrage(argv, capsys)
    assert not any(l.startswith('note:') for l in lignes)


def test_plus_de_cinq_autres_passes(monde_capture, capsys):
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    racine = _zone(argv).dossier.parent
    for zone, k in (('g', 1), ('b', 2), ('a', 2), ('c', 7), ('d', 3), ('e', 1), ('f', 1)):
        _poser(racine / f'alt-syria-z15-{zone}', 'png', k)
    _, lignes = _demarrage(argv, capsys)
    assert ': c (7), d (3), a (2), b (2), e (1), and 2 more; to go on' in lignes[2]


# ------------------------------------------------------------------ la ligne d'avancement

def test_ligne_d_avancement_format():
    ligne = ft._ligne_avancement
    assert ligne(6543, 32717, [0.6], 26174) == '[###-----------------] 6543/32717  19.9% | 0.6 s each | 4 h 21 min left'
    # tronque, jamais arrondi : la barre pleine et 100.0% seulement a la derniere image
    assert ligne(32716, 32717, [1.0], 1) == '[###################-] 32716/32717  99.9% | 1.0 s each | under 1 min left'
    assert ligne(32717, 32717, [1.0], 0).startswith('[####################] 32717/32717 100.0% |')
    for s, attendu in ((59.9, 'under 1 min left'), (60, '1 min left'), (3599.9, '59 min left'), (3600, '1 h 0 min left'),
                       (15779, '4 h 22 min left')):
        assert ligne(1, 2, [s], 1).endswith('| ' + attendu)
    assert ligne(1, 2, [100.0] * 5 + [2.0] * ft.DUREES_AVANCEMENT, 1).split(' | ')[1] == '2.0 s each'   # les 200 dernieres
    assert len(ligne(99999, 100000, [999.9], 3599999 // 999)) <= 79


def _terminal(monkeypatch, capsys):
    capsys.readouterr()
    monkeypatch.setattr(sys.stdout, 'isatty', lambda: True)


def _ecran(sortie):
    """Les lignes que montre un terminal : `\\r` revient au debut de la ligne, la suite ecrit par-dessus."""
    lignes = []
    for brute in sortie.split('\n'):
        vue = ''
        for morceau in brute.split('\r'):
            vue = morceau + vue[len(morceau):]
        lignes.append(vue.rstrip())
    return lignes


def test_hors_terminal_aucune_ligne_d_avancement(monde_capture, capsys):
    capsys.readouterr()
    assert ft.executer(args('capture', 'Syria', zoom=15, rectangle=RECT)) == 0
    sortie = capsys.readouterr().out
    assert '\r' not in sortie and ' s each | ' not in sortie


def test_avancement_en_terminal_a_la_reprise(monde_capture, monkeypatch, capsys):
    argv = args('capture', 'Syria', zoom=15, rectangle=RECT)
    assert ft.executer(argv + ['--duree-max-s=115']) == 0      # deux cases d'avance
    z = _zone(argv)
    n, deja = _total(z), len(list(z.dossier.glob('r*_c*.webp')))
    assert 0 < deja < n
    _terminal(monkeypatch, capsys)
    assert ft.executer(argv) == 0
    sortie = capsys.readouterr().out
    avancement = [m.rstrip() for m in re.split('[\r\n]', sortie) if ' s each | ' in m]
    assert [int(re.search(r'\] (\d+)/', m).group(1)) for m in avancement] == list(range(deja + 1, n + 1))
    assert all(len(m) <= 79 and '10.0 s each' in m for m in avancement)
    lignes = _ecran(sortie)                                    # la derniere reste seule, suivie d'une ligne neuve
    assert [l for l in lignes if ' s each | ' in l] == [avancement[-1]]
    assert lignes[lignes.index(avancement[-1]) + 1] == 'unchanged 0'


def test_un_message_au_milieu_de_l_avancement_a_sa_ligne(monde_capture, monkeypatch, capsys):
    reel = f10capture.move_and_stabilize
    appels = []

    def instable(x, z, alt, expect_change=True, **kw):
        img, delai, n, ok, cmd = reel(x, z, alt, expect_change, **kw)
        appels.append((x, z))
        return img, delai, n, ok and len(appels) not in (12, 13), cmd      # la troisieme case et sa relance
    monkeypatch.setattr(f10capture, 'move_and_stabilize', instable)
    _terminal(monkeypatch, capsys)
    assert ft.executer(args('capture', 'Syria', zoom=15, rectangle=RECT)) == 0
    lignes = _ecran(capsys.readouterr().out)
    messages = [l for l in lignes if 'stable' in l.lower() or l.startswith('diagnostic')]
    assert len(messages) >= 3 and all(l.startswith(('r', 'diagnostic')) and ' s each' not in l for l in messages)
    assert sum(' s each | ' in l for l in lignes) == 1


def test_ligne_neuve_sur_ctrl_c(monde_capture, monkeypatch, capsys):
    dcs, _ = monde_capture
    dcs.panne = lambda n: KeyboardInterrupt() if n == 12 else None          # 9 prises avant les cases, puis deux cases
    _terminal(monkeypatch, capsys)
    with pytest.raises(KeyboardInterrupt):
        ft.executer(args('capture', 'Syria', zoom=15, rectangle=RECT))
    sortie = capsys.readouterr().out
    assert ' s each | ' in sortie and sortie.endswith('\n') and ft._ligne_affichee == 0
