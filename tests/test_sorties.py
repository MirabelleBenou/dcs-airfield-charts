"""Sorties de piste d'une base (capture/sorties.py) : l'inventaire des sorties du .rn5 et de celles vues sur le revetement de
la capture F10. Les tests travaillent sur des mosaiques synthetiques fabriquees ici (1 m par pixel, nord en haut) ; seul le
test sur Konya demande les echantillons (DCS_CHARTS_SAMPLES)."""
import json
import shutil

import numpy as np
import pytest
from PIL import Image

import config
import rn5
import signcapture as sc
import sorties

# ---------- la scene synthetique ----------
X_TOP, Z_LEFT, H, W = 1500, -600, 3000, 1200          # mosaique : x de 1500 (haut) a -1500, z de -600 a 600, 1 m par pixel
PAVE, HERBE = (153, 149, 131), (70, 100, 50)
RUNWAY = (-1000, 1000, -22, 22)                          # (x0, x1, z0, z1) : piste nord-sud de 2 000 x 44 m, centre (0, 0)
RG = {'name': '01', 'x': 0.0, 'z': 0.0, 'course': 0.0, 'length': 2000.0, 'width': 44.0}
# la bretelle large de 20 m a l'est (au .rn5), l'etroite de 7 m, la plate-forme de 48 m de profondeur, la zone collee de 300 m,
# une bretelle large a l'ouest (hors .rn5), un taxiway de 15 m dans l'axe au bout nord
LARGE_E, ETROITE_E, PLATEFORME, ZONE = (700, 720, 22, 142), (494, 501, 22, 142), (260, 300, 22, 73), (-299, 1, 22, 82)
LARGE_O, BOUT_N = (-420, -400, -142, -22), (1000, 1120, -7, 8)
SCENE = [RUNWAY, LARGE_E, ETROITE_E, PLATEFORME, ZONE, LARGE_O, BOUT_N]


def fabriquer(dossier, elements, grass=False):
    """Ecrit base.json et mosaic.png d'une capture synthetique : de l'herbe, et les rectangles (x0, x1, z0, z1) en revetement."""
    img = np.zeros((H, W, 3), np.uint8)
    img[:] = HERBE
    for x0, x1, z0, z1 in elements:
        img[X_TOP - x1:X_TOP - x0, z0 - Z_LEFT:z1 - Z_LEFT] = PAVE
    dossier.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img).save(dossier / 'mosaic.png')
    (dossier / 'base.json').write_text(json.dumps(
        {'georef_version': 2, 'm_per_px': 1.0, 'mosaic_px': [W, H],
         'mosaic_coverage_m': {'x_max': float(X_TOP), 'z_min': float(Z_LEFT)}}), encoding='utf-8')
    return dossier


def mk(nodes, segs):
    """nodes : [(type, x, z)] ; segs : [(largeur, noeud a, noeud b, [(x, z), ...])]. Retourne un Rn5."""
    ports = {i: [] for i in range(len(nodes))}
    for sid, (_, a, b, _) in enumerate(segs):
        ports[a].append(sid)
        ports[b].append(sid)
    types = tuple(dict.fromkeys(t for t, _, _ in nodes))
    widths = tuple(dict.fromkeys(w for w, _, _, _ in segs))
    ns = tuple(rn5.Node(i, types.index(t), t, tuple(ports[i]), float(x), float(z), '') for i, (t, x, z) in enumerate(nodes))
    ss = tuple(rn5.Segment(i, widths.index(w), w, a, 0, b, 0, tuple((float(x), 0.0, float(z)) for x, z in pts))
               for i, (w, a, b, pts) in enumerate(segs))
    return rn5.Rn5('synth', widths, types, ss, ns)


def graphe_scene():
    """Le .rn5 de la scene : la piste (axe x, z = 0), la bretelle 3 (troncon 7) vers la bretelle large de l'est, sur le
    revetement ; la bretelle 1 sur l'herbe ; la bretelle 2 dans la zone collee ; la bretelle 4, dont le troncon longe l'axe de
    la piste et ne la quitte jamais."""
    nodes = [('rwy_point_takeoff_landing', -1000, 0), ('runway_taxiway_t', -500, 0), ('runway_taxiway_t', -150, 0),
             ('runway_taxiway_t', 710, 0), ('runway_taxiway_t', 900, 0), ('rwy_point_takeoff_landing', 1000, 0),
             ('stand_a', -500, 100), ('stand_b', -150, 50), ('stand_c', 710, 150), ('stand_d', 990, 0)]
    segs = [('runway_45m', 0, 1, [(-1000, 0), (-500, 0)]), ('runway_45m', 1, 2, [(-500, 0), (-150, 0)]),
            ('runway_45m', 2, 3, [(-150, 0), (710, 0)]), ('runway_45m', 3, 4, [(710, 0), (900, 0)]),
            ('runway_45m', 4, 5, [(900, 0), (1000, 0)]),
            ('taxiway_15m', 1, 6, [(-500, 5), (-500, 24), (-500, 60), (-500, 95)]),
            ('taxiway_15m', 2, 7, [(-150, 5), (-150, 24), (-150, 40), (-150, 48)]),
            ('taxiway_15m', 3, 8, [(710, 5), (710, 24), (710, 60), (710, 100), (710, 140)]),
            ('taxiway_15m', 4, 9, [(900, 5), (930, 0), (990, 0)])]
    return mk(nodes, segs)


@pytest.fixture
def patched(monkeypatch):
    """Les donnees du jeu remplacees : une seule piste du jeu, nommee 01/19, et aucune piste detectee par render/runways."""
    def find_airdrome(theatre, bj):
        return {'name': 'Test', 'runway_geometry': [dict(RG)]}, None

    def name_runways(rws, ap):
        for w in rws:
            w.name, w.end_names = '01/19', ('01', '19')
    monkeypatch.setattr(sorties, 'find_airdrome', find_airdrome)
    monkeypatch.setattr(sorties, 'name_runways', name_runways)
    monkeypatch.setattr(sorties, 'detected_runways', lambda *a, **k: [])
    return monkeypatch


@pytest.fixture(scope='module')
def scene_dir(tmp_path_factory):
    return fabriquer(tmp_path_factory.mktemp('scene') / 'Test', SCENE)


@pytest.fixture(scope='module')
def scene(scene_dir):
    """L'analyse et l'inventaire de la scene (calcules une fois)."""
    mp = pytest.MonkeyPatch()
    mp.setattr(sorties, 'find_airdrome', lambda th, bj: ({'name': 'Test', 'runway_geometry': [dict(RG)]}, None))

    def name_runways(rws, ap):
        for w in rws:
            w.name, w.end_names = '01/19', ('01', '19')
    mp.setattr(sorties, 'name_runways', name_runways)
    mp.setattr(sorties, 'detected_runways', lambda *a, **k: [])
    try:
        r = graphe_scene()
        res, ctx = sorties.analyse_base('Syria', scene_dir, r)
        inv = sorties.inventaire_base('Syria', 'Test', scene_dir, r)
    finally:
        mp.undo()
    return res, inv


def _par(inv, **crit):
    return [s for s in inv.sorties if all(s.get(k) == v for k, v in crit.items())]


# ---------- l'inventaire de la scene ----------
def test_scene_rejects_the_platform_the_stuck_zone_and_keeps_the_rest(scene):
    res, inv = scene
    assert [(x['why']) for x in res['rejected']] == ['courte (48 m)']          # la plate-forme de 48 m de profondeur
    assert [z['contact_m'] for z in res['zones']] == [300.0]                  # la zone collee de 300 m : pas une sortie
    assert len(inv.sorties) == 6
    assert [s['id'] for s in inv.sorties] == ['S1', 'S2', 'S3', 'S4', 'S5', 'S6']


def test_scene_statuses_provenances_and_classes(scene):
    res, inv = scene
    large_e = [s for s in _par(inv, cote='E') if s['largeur_m'] == 20.0]
    assert len(large_e) == 1
    s = large_e[0]
    assert (s['provenance'], s['statut'], s['classe']) == ('rn5+vue', 'certaine', 'large')
    assert (s['bretelle'], s['noeud'], s['troncon']) == (3, 3, 7)             # la bretelle .rn5 de la bretelle large
    assert s['rn5_liees'] == [{'bretelle': 3, 'noeud': 3, 'troncon': 7}]
    etroite = [s for s in inv.sorties if s['largeur_m'] == 7.0]
    assert len(etroite) == 1 and (etroite[0]['provenance'], etroite[0]['statut'], etroite[0]['classe']) == ('vue', 'candidate', 'etroite')
    assert 'bretelle' not in etroite[0]
    ouest = _par(inv, cote='O')
    assert len(ouest) == 1 and (ouest[0]['provenance'], ouest[0]['statut'], ouest[0]['largeur_m']) == ('vue', 'certaine', 20.0)
    bout = _par(inv, cote='bout 19')
    assert len(bout) == 1 and (bout[0]['provenance'], bout[0]['statut'], bout[0]['largeur_m']) == ('vue', 'certaine', 15.0)
    seules = _par(inv, statut='rn5_seule')
    assert len(seules) == 2 and all(s['provenance'] == 'rn5' and s['axe'] == [] for s in seules)
    assert sorted((s['bretelle'], s.get('note')) for s in seules) == [(1, None), (2, 'zone collee')]    # herbe ; zone collee
    assert inv.doc['comptes'] == {'par_statut': {'certaine': 3, 'candidate': 1, 'rn5_seule': 2},
                                  'par_provenance': {'rn5': 2, 'vue': 3, 'rn5+vue': 1}}


def test_scene_ids_follow_runway_edge_and_abscissa(scene):
    res, inv = scene
    # piste, puis bout avant bord (ordre alphabetique des genres de contact), puis le sens du bord, puis l'abscisse le long de la piste
    assert [(s['cote'], s.get('bretelle'), s['largeur_m']) for s in inv.sorties] == [
        ('bout 19', None, 15.0), ('O', None, 20.0), ('E', 1, None), ('E', 2, None), ('E', None, 7.0), ('E', 3, 20.0)]


def test_scene_exit_points_axes_and_pistes(scene):
    res, inv = scene
    p = inv.doc['pistes']
    assert len(p) == 1 and p[0]['nom'] == '01/19'
    assert p[0]['bord_droit_m'] == pytest.approx(22.0, abs=0.5) and p[0]['bord_gauche_m'] == pytest.approx(22.0, abs=0.5)    # 44 pixels de 1 m
    assert p[0]['bouts_s_m'] == pytest.approx([-1000.0, 1000.0], abs=1.0)
    for s in inv.sorties:
        if s['statut'] == 'rn5_seule':
            continue
        assert abs(s['axe'][0][1]) >= 25.0 or s['cote'] == 'bout 19'           # le premier point est a la ligne de contact
        pas = [np.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(s['axe'], s['axe'][1:])]
        assert pas and all(abs(d - 5.0) < 1.0 for d in pas)                    # un point tous les 5 m, sans saut
    est = _par(inv, cote='E', largeur_m=20.0)[0]
    assert est['x'] == pytest.approx(710.5, abs=1.0) and est['z'] == pytest.approx(22.0, abs=0.1)
    assert est['axe'][0][1] == pytest.approx(25.25, abs=1.0) and est['axe'][-1][1] > 130.0      # du bord vers l'exterieur
    assert est['profondeur_m'] == pytest.approx(116.5)
    ouest = _par(inv, cote='O')[0]
    assert ouest['axe'][0][1] < -24.0 and ouest['axe'][-1][1] < -130.0         # l'axe de l'ouest va vers z negatif
    bout = _par(inv, cote='bout 19')[0]
    assert bout['axe'][0][0] > 1000.0 and bout['axe'][-1][0] > 1100.0          # l'axe du bout nord va vers x croissant


def test_scene_inventory_is_reproducible_and_dump_is_json(scene):
    res, inv = scene
    again = json.loads(json.dumps(inv.doc))
    assert again == inv.doc
    assert set(inv.doc) == {'theatre', 'base', 'capture', 'pistes', 'sorties', 'comptes'}
    assert inv.doc['theatre'] == 'Syria' and inv.doc['base'] == 'Test'
    for s in inv.sorties:
        assert {'id', 'piste', 'cote', 'x', 'z', 'axe', 'largeur_m', 'profondeur_m', 'classe', 'provenance', 'statut'} <= set(s)


def test_inventory_lookup_helpers(scene):
    res, inv = scene
    assert inv.liee(3, 7) == _par(inv, bretelle=3)[0]['id']
    assert inv.liee(3, 999) is None and inv.liee(77, 7) is None
    assert inv.sortie('S1')['id'] == 'S1' and inv.sortie('S99') is None
    assert inv.dans_piste(0.0, 0.0) and inv.dans_piste(500.0, 24.0)             # dans le rectangle mesure
    assert inv.dans_piste(500.0, 24.9) and not inv.dans_piste(500.0, 25.2)      # bord mesure (22) + 3 m
    assert inv.dans_piste(1002.9, 0.0) and not inv.dans_piste(1003.2, 0.0)      # bout mesure + 3 m
    assert not inv.dans_piste(500.0, 90.0)


# ---------- les seuils au bord ----------
def test_class_threshold_at_9_9_and_10_0():
    assert sorties.LARGE_MIN_W_M == 10.0
    assert sorties.classe_de(9.9) == 'etroite' and sorties.classe_de(10.0) == 'large' and sorties.classe_de(10.1) == 'large'


def _une_sortie(tmp_path, patched, largeur, longueur=90, nom='un'):
    d = fabriquer(tmp_path / nom, [RUNWAY, (700, 700 + largeur, 22, 22 + longueur)])
    return sorties.inventaire_base('Syria', 'Test', d, None), d


@pytest.mark.parametrize('largeur,classe,statut', [(9, 'etroite', 'candidate'), (10, 'large', 'certaine')])
def test_throat_of_9_and_10_m_on_the_pixels(tmp_path, patched, largeur, classe, statut):
    inv, _ = _une_sortie(tmp_path, patched, largeur)
    assert len(inv.sorties) == 1
    s = inv.sorties[0]
    assert (s['largeur_m'], s['classe'], s['statut'], s['provenance']) == (float(largeur), classe, statut, 'vue')


def _stub_track(monkeypatch, largeur, profondeur):
    """analyse_track qui rend la largeur et la profondeur voulues (les valeurs exactes du seuil ne sont pas atteignables au pas
    de la grille : la gorge se mesure par pas de 0,5 m)."""
    vrai = sorties.analyse_track

    def faux(rows, dt_map=None):
        m = vrai(rows, dt_map)
        m['width_m'], m['depth_m'] = largeur, profondeur
        return m
    monkeypatch.setattr(sorties, 'analyse_track', faux)


@pytest.mark.parametrize('largeur,classe', [(9.9, 'etroite'), (10.0, 'large')])
def test_throat_of_9_9_and_10_0_through_the_pipeline(tmp_path, patched, largeur, classe):
    _stub_track(patched, largeur, 90.0)
    d = fabriquer(tmp_path / 'seuil', [RUNWAY, (700, 720, 22, 142)])
    inv = sorties.inventaire_base('Syria', 'Test', d, None)
    assert len(inv.sorties) == 1 and inv.sorties[0]['largeur_m'] == largeur and inv.sorties[0]['classe'] == classe
    assert inv.sorties[0]['statut'] == ('certaine' if classe == 'large' else 'candidate')


@pytest.mark.parametrize('profondeur,gardee', [(59.0, False), (59.9, False), (60.0, True)])
def test_depth_of_59_and_60_m(tmp_path, patched, profondeur, gardee):
    _stub_track(patched, 12.0, profondeur)
    d = fabriquer(tmp_path / 'prof', [RUNWAY, (700, 720, 22, 142)])
    res, ctx = sorties.analyse_base('Syria', d, None)
    assert (len(res['seen']) == 1) is gardee
    if not gardee:
        assert res['rejected'][0]['why'] == f'courte ({profondeur:.0f} m)'


def test_a_short_platform_on_the_pixels_is_dropped(tmp_path, patched):
    d = fabriquer(tmp_path / 'court', [RUNWAY, (700, 720, 22, 22 + 58)])      # 58 m de revetement : moins de 60 m apres la ligne de contact
    res, ctx = sorties.analyse_base('Syria', d, None)
    assert res['seen'] == [] and res['rejected'][0]['why'].startswith('courte')


def test_a_stuck_zone_of_250_m_is_an_exit_and_of_more_is_not(tmp_path, patched):
    d = fabriquer(tmp_path / 'zone', [RUNWAY, (-250, 0, 22, 142)])
    res, ctx = sorties.analyse_base('Syria', d, None)
    assert len(res['seen']) == 1 and res['zones'] == []                        # 250 m : encore une sortie
    d = fabriquer(tmp_path / 'zone2', [RUNWAY, (-251, 0, 22, 142)])
    res, ctx = sorties.analyse_base('Syria', d, None)
    assert res['seen'] == [] and [z['contact_m'] for z in res['zones']] == pytest.approx([251.0], abs=1.0)


# ---------- le prolongement centre en bout de piste ----------
class _Grille:
    """De quoi appeler _handle_contact : t_of pour une bande de bout dont la colonne 0 est a t = -50 m."""
    def t_of(self, i):
        return -50.0 + i * sorties.RES


def _rw44():
    rw = sorties.RW(dict(RG), 0)
    rw.name, rw.end_names = '01/19', ('01', '19')
    rw.e = {+1: 22.0, -1: 22.0}
    rw.s_ends = (-1000.0, 1000.0)
    return rw


def _bande(a, b, profondeur_m=100.0):
    S = np.zeros((int(profondeur_m / sorties.RES), 200), bool)
    S[:, a:b + 1] = True
    return S


def test_a_centered_end_contact_over_80_percent_of_the_width_is_a_prolongement():
    out, zones, rejected = [], [], []
    sorties._handle_contact(_rw44(), _Grille(), _bande(40, 159), 40, 159, ('bout', +1), out, zones, rejected)    # 60 m sur 44 m
    assert out == [] and [x['why'] for x in rejected] == ['prolongement']


def test_a_centered_end_contact_under_80_percent_of_the_width_is_kept():
    out, zones, rejected = [], [], []
    sorties._handle_contact(_rw44(), _Grille(), _bande(70, 129), 70, 129, ('bout', +1), out, zones, rejected)    # 30 m sur 44 m
    assert len(out) == 1 and rejected == [] and out[0]['kind'] == 'bout'


def test_an_off_center_wide_end_contact_is_not_a_prolongement_but_a_corner():
    out, zones, rejected = [], [], []
    sorties._handle_contact(_rw44(), _Grille(), _bande(100, 199), 100, 199, ('bout', +1), out, zones, rejected)  # de t = 0 a 50 m : touche le coin
    assert out == [] and [x['why'] for x in rejected] == ['coin (vu par le bord)']


# ---------- ecriture ----------
def test_ecrire_writes_sorties_json_and_the_control_image(scene, tmp_path):
    res, inv = scene
    sorties.ecrire(inv, tmp_path / 'Test')
    doc = json.loads((tmp_path / 'Test' / 'sorties.json').read_text(encoding='utf-8'))
    assert doc == inv.doc
    png = Image.open(tmp_path / 'Test' / 'sorties_controle.png')
    assert max(png.size) <= 1600 and png.mode == 'RGB'
    assert sorted(p.name for p in (tmp_path / 'Test').iterdir()) == ['sorties.json', 'sorties_controle.png']
    first = (tmp_path / 'Test' / 'sorties.json').read_bytes()
    sorties.ecrire(inv, tmp_path / 'Test')
    assert (tmp_path / 'Test' / 'sorties.json').read_bytes() == first


def test_control_image_is_at_most_1600_px_whatever_the_scene(scene):
    res, inv = scene
    assert max(sorties.image_controle(inv).shape[:2]) <= 1600
    assert max(sorties.image_controle(inv, max_px=400).shape[:2]) <= 400


def test_a_base_without_paved_runway_has_an_empty_inventory_and_no_image(tmp_path, patched):
    d = fabriquer(tmp_path / 'herbe', [])
    inv = sorties.inventaire_base('Syria', 'Herbe', d, None)
    assert inv.sorties == [] and inv.doc['ecartee'] == 'aucune piste revetue sur la F10' and inv.doc['pistes'] == []
    out = tmp_path / 'out'
    out.mkdir()
    (out / 'sorties_controle.png').write_bytes(b'ancienne')
    sorties.ecrire(inv, out)
    assert (out / 'sorties.json').is_file() and not (out / 'sorties_controle.png').exists()
    assert inv.dans_piste(0.0, 0.0) is False


def test_a_game_runway_under_300_m_is_dropped(tmp_path, patched):
    patched.setattr(sorties, 'find_airdrome', lambda th, bj: ({'name': 'T', 'runway_geometry': [dict(RG, length=299.0)]}, None))
    inv = sorties.inventaire_base('Syria', 'Test', fabriquer(tmp_path / 'p', [RUNWAY]), None)
    assert inv.sorties == [] and inv.doc['ecartee'] == 'pistes du jeu toutes < 300 m'


def test_a_runway_under_60_percent_paved_is_dropped(tmp_path, patched):
    # revetement present seulement sur le tiers central de la longueur de 2 000 m du jeu : part revetue du centre < 60 %
    d = fabriquer(tmp_path / 'tiers', [(-1000, -600, -22, 22), (600, 1000, -22, 22)])
    inv = sorties.inventaire_base('Syria', 'Test', d, None)
    assert inv.sorties == [] and inv.doc['ecartee'] == 'aucune piste revetue sur la F10' and inv.doc['pistes'] == []


def test_the_capture_must_match_base_json(tmp_path, patched):
    d = fabriquer(tmp_path / 'incoherente', [RUNWAY])
    doc = json.loads((d / 'base.json').read_text(encoding='utf-8'))
    doc['mosaic_px'] = [W + 1, H]
    (d / 'base.json').write_text(json.dumps(doc), encoding='utf-8')
    with pytest.raises(RuntimeError):
        sorties.inventaire_base('Syria', 'Test', d, None)


# ---------- la visee de bout en bout, sur la scene ----------
@pytest.fixture
def visee(tmp_path, patched):
    """cmd_visee sur la scene : un .rn5 de 6 000 octets (rn5.read est remplace par le graphe de la scene), la capture dans
    <work_dir>/out/syria/Test. Retourne (cfg, dossier de la base, journal)."""
    dcs = tmp_path / 'dcs'
    (dcs / 'Mods' / 'terrains' / 'Syria' / 'AirfieldsTaxiways').mkdir(parents=True)
    (dcs / 'Mods' / 'terrains' / 'Syria' / 'AirfieldsTaxiways' / 'Test.rn5').write_bytes(b'x' * 6000)
    p = tmp_path / 'config.json'
    p.write_text(json.dumps({'work_dir': str(tmp_path / 'work'), 'dcs_install': str(dcs)}), encoding='utf-8')
    cfg = config.load_config(['x', '--config', str(p)])[0]
    r = graphe_scene()
    patched.setattr(rn5, 'read', lambda path: r)
    return cfg, tmp_path / 'work' / 'panneaux' / 'Syria' / 'Test'


def test_visee_with_the_capture_lists_the_exits_and_aims_the_seen_ones(visee, scene_dir):
    cfg, out = visee
    shutil.copytree(scene_dir, cfg.work_dir / 'out' / 'syria' / 'Test')
    log = []
    summ = sc.cmd_visee(cfg, 'Syria', ['Test'], log=log.append)
    doc = json.loads((out / 'vues.json').read_text(encoding='utf-8'))
    sj = json.loads((out / 'sorties.json').read_text(encoding='utf-8'))
    assert (out / 'sorties_controle.png').is_file()
    assert len(sj['sorties']) == 6 and sj['comptes']['par_provenance'] == {'rn5': 2, 'vue': 3, 'rn5+vue': 1}
    ev = [v for v in doc['vues'] if v['sens'].endswith('(sortie vue)')]
    certaines_vue = [s['id'] for s in sj['sorties'] if s['statut'] == 'certaine' and s['provenance'] == 'vue']
    assert [v['sortie'] for v in ev] == [i for i in certaines_vue for _ in (0, 1)]       # deux vues chacune, dans l'ordre des id
    assert [v['sens'] for v in ev] == ['vers la piste (sortie vue)', 'depuis la piste (sortie vue)'] * 2
    assert all(v['bretelle'] is None and v['troncon'] is None and v['intersection'] is None and v['genre'] == 'piste' for v in ev)
    candidate = _par_json(sj, statut='candidate')[0]['id']
    assert candidate not in {v['sortie'] for v in doc['vues']}                           # une candidate n'est jamais visee
    rn5_views = [v for v in doc['vues'] if v['bretelle'] == 3]
    assert rn5_views and {v['sortie'] for v in rn5_views} == {_par_json(sj, bretelle=3)[0]['id']}
    assert [v['numero'] for v in doc['vues']] == list(range(1, len(doc['vues']) + 1))
    # la bretelle 4 longe la piste : sa vue vise la piste, elle est retiree, elle ne quitte pas la piste : rien ne la remplace
    assert not [v for v in doc['vues'] if v['bretelle'] == 4]
    assert any(l.endswith('retiree (visee sur la piste)') and l.startswith('Test : vue ') for l in log)
    line = next(l for l in log if l.startswith('Test : ') and 'sorties :' in l)
    assert '3 vues hors graphe' in line and '1 candidates' in line and '2 .rn5 seules' in line and '1 vues retirees' in line
    s = summ['Test']
    assert (s['sorties_vues_hors_graphe'], s['sorties_candidates'], s['sorties_rn5_seules']) == (3, 1, 2)
    assert s['vues_retirees_piste'] == 1 and s['vues'] == len(doc['vues'])
    assert json.loads((out.parent / 'visee.json').read_text(encoding='utf-8'))['bases']['Test'] == s


def _par_json(sj, **crit):
    return [s for s in sj['sorties'] if all(s.get(k) == v for k, v in crit.items())]


def test_visee_capture_found_without_case_and_visee_is_reproducible(visee, scene_dir):
    cfg, out = visee
    shutil.copytree(scene_dir, cfg.work_dir / 'out' / 'syria' / 'TEST')
    sc.cmd_visee(cfg, 'Syria', ['Test'], log=lambda *a: None)
    first = [(out / n).read_bytes() for n in ('vues.json', 'sorties.json', 'sorties_controle.png')]
    sc.cmd_visee(cfg, 'Syria', ['Test'], log=lambda *a: None)
    assert [(out / n).read_bytes() for n in ('vues.json', 'sorties.json', 'sorties_controle.png')] == first


def test_visee_without_capture_is_the_rn5_alone_with_the_journal_line(visee):
    cfg, out = visee
    log = []
    sc.cmd_visee(cfg, 'Syria', ['Test'], log=log.append)
    assert 'Test : sans capture F10, visee du .rn5 seul' in log
    assert sorted(p.name for p in out.iterdir()) == ['vues.json']
    doc = json.loads((out / 'vues.json').read_text(encoding='utf-8'))
    g, views, brs, inter, entries = sc.plan_base(graphe_scene())
    assert len(doc['vues']) == len(views) and all(v['sortie'] is None for v in doc['vues'])
    assert not [v for v in doc['vues'] if v['sens'].endswith('(sortie vue)')]
    assert all('sorties :' not in l for l in log)
    s = json.loads((out.parent / 'visee.json').read_text(encoding='utf-8'))['bases']['Test']
    assert [s[k] for k in ('sorties_vues_hors_graphe', 'sorties_candidates', 'sorties_rn5_seules', 'vues_retirees_piste')] == [None] * 4
    raw = (out.parent / 'visee.json').read_text(encoding='utf-8')
    assert '"sorties_vues_hors_graphe": null' in raw and '"vues_retirees_piste": null' in raw


def test_visee_with_a_discarded_base_still_counts_zero_not_none(visee):
    # base ecartee (aucune piste revetue) mais avec capture : c'est une mesure, les comptes sont des nombres
    cfg, out = visee
    fabriquer(cfg.work_dir / 'out' / 'syria' / 'Test', [])
    summ = sc.cmd_visee(cfg, 'Syria', ['Test'], log=lambda *a: None)['Test']
    assert json.loads((out / 'sorties.json').read_text(encoding='utf-8'))['ecartee']
    assert [summ[k] for k in ('sorties_vues_hors_graphe', 'sorties_candidates', 'sorties_rn5_seules', 'vues_retirees_piste')] == [0, 0, 0, 0]


@pytest.mark.parametrize('manque', ['base.json', 'mosaic.png', 'dossier'])
def test_visee_missing_capture_pieces_mean_no_capture(visee, scene_dir, manque):
    cfg, out = visee
    dst = cfg.work_dir / 'out' / 'syria' / 'Test'
    shutil.copytree(scene_dir, dst)
    if manque == 'dossier':
        shutil.rmtree(dst)
    else:
        (dst / manque).unlink()
    log = []
    sc.cmd_visee(cfg, 'Syria', ['Test'], log=log.append)
    assert 'Test : sans capture F10, visee du .rn5 seul' in log and not (out / 'sorties.json').exists()


@pytest.mark.parametrize('abime', ['base.json', 'mosaic.png'])
def test_visee_unreadable_capture_stops_without_writing(visee, scene_dir, abime):
    cfg, out = visee
    dst = cfg.work_dir / 'out' / 'syria' / 'Test'
    shutil.copytree(scene_dir, dst)
    (dst / abime).write_bytes(b'pas lisible')
    with pytest.raises(sc.Stop) as e:
        sc.cmd_visee(cfg, 'Syria', ['Test'], log=lambda *a: None)
    assert str(e.value).startswith('ARRET : Test : inventaire des sorties impossible (')
    assert not (out / 'vues.json').exists() and not (out / 'sorties.json').exists()


def test_visee_error_in_the_inventory_stops(visee, scene_dir, patched):
    cfg, out = visee
    shutil.copytree(scene_dir, cfg.work_dir / 'out' / 'syria' / 'Test')

    def casse(theatre, bj):
        raise RuntimeError('boum')
    patched.setattr(sorties, 'find_airdrome', casse)
    with pytest.raises(sc.Stop, match=r'^ARRET : Test : inventaire des sorties impossible \(RuntimeError: boum\)$'):
        sc.cmd_visee(cfg, 'Syria', ['Test'], log=lambda *a: None)


def test_capture_dir_looks_under_out_theatre_in_lower_case(tmp_path):
    p = tmp_path / 'config.json'
    dcs = tmp_path / 'dcs'
    (dcs / 'Mods' / 'terrains').mkdir(parents=True)
    p.write_text(json.dumps({'work_dir': str(tmp_path / 'work'), 'dcs_install': str(dcs)}), encoding='utf-8')
    cfg = config.load_config(['x', '--config', str(p)])[0]
    assert sc.capture_dir(cfg, 'GermanyColdWar', 'Base') is None
    d = fabriquer(cfg.work_dir / 'out' / 'germanycoldwar' / 'Base', [RUNWAY])
    assert sc.capture_dir(cfg, 'GermanyColdWar', 'Base') == d
    assert sc.capture_dir(cfg, 'GermanyColdWar', 'BASE') == d and sc.capture_dir(cfg, 'GermanyColdWar', 'Autre') is None


# ---------- Konya (echantillons) ----------
@pytest.fixture(scope='module')
def konya(samples):
    r = rn5.read(samples.joinpath('dcs_install', 'Mods', 'terrains', 'Syria', 'AirfieldsTaxiways', 'Konya.rn5'))
    return r, sorties.inventaire_base('Syria', 'Konya', samples / 'syria' / 'Konya', r)


def test_konya_inventory_matches_the_measures(konya):
    r, inv = konya
    assert len(inv.sorties) == 28 and inv.doc['comptes'] == {
        'par_statut': {'certaine': 27, 'candidate': 1, 'rn5_seule': 0},
        'par_provenance': {'rn5': 0, 'vue': 9, 'rn5+vue': 19}}
    hors = _par(inv, provenance='vue')
    assert len(hors) == 9 and [s['id'] for s in hors if s['statut'] == 'candidate'] == ['S14']      # une route de service de 6 m
    a1 = _par(inv, bretelle=37)
    assert len(a1) == 1 and (a1[0]['provenance'], a1[0]['statut']) == ('rn5+vue', 'certaine')    # au .rn5 et vue sur le revetement
    assert inv.liee(137, 33) is None                                                              # la bretelle 137 ne quitte pas la piste


def test_konya_visee_replaces_and_drops_the_views_that_aim_the_runway(konya, fresh_work):
    r, inv = konya
    log = []
    summ = sc.cmd_visee(fresh_work, 'Syria', ['Konya'], log=log.append)
    doc = json.loads((fresh_work.work_dir / 'panneaux' / 'Syria' / 'Konya' / 'vues.json').read_text(encoding='utf-8'))
    assert not [v for v in doc['vues'] if v['bretelle'] == 137]                                   # la vue de la bretelle 137 est retiree
    s37 = _par(inv, bretelle=37)[0]['id']
    assert [v['sens'] for v in doc['vues'] if v['sortie'] == s37] == ['vers la piste (sortie vue)', 'depuis la piste (sortie vue)']
    assert not [v for v in doc['vues'] if v['bretelle'] == 37]
    assert summ['Konya']['vues_retirees_piste'] == 7 and summ['Konya']['sorties_vues_hors_graphe'] == 9
    assert summ['Konya']['vues'] == 105 and len(doc['vues']) == 105
    assert len([l for l in log if 'retiree (visee sur la piste)' in l]) == 7
    assert sum(1 for v in doc['vues'] if v['sens'].endswith('(sortie vue)')) == 22


def test_scene_inventory_gives_the_contact_of_every_seen_exit_and_none_for_the_game_only_ones(scene):
    res, inv = scene
    assert set(inv.contacts) == {s['id'] for s in inv.sorties}
    for s in inv.sorties:
        assert (inv.contacts[s['id']] is None) == (s['provenance'] == 'rn5')           # le contact n'existe que pour une sortie vue sur la capture
    assert all(c > 0 for c in inv.contacts.values() if c is not None)
    assert 'contact_m' not in inv.sorties[0]                                           # il n'est pas dans le contenu de sorties.json
    assert inv.contacts == {'S1': 14.5, 'S2': 20.0, 'S3': None, 'S4': None, 'S5': 6.5, 'S6': 20.0}          # le contact de la sortie `E` large : sa largeur
