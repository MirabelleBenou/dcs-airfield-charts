"""Terrains en herbe et pistes de route d'apres les faits du jeu (`runway_geometry` de `render/data/game/<Theatre>.json`) et
cap du jeu en second appariement. Tests purs : aucune image du jeu, aucun fichier hors du depot."""
import math

import pytest

from render import dcsdata, geo, page, runways

THEATRE = 'GermanyColdWar'


def _facts(game_name, theatre=THEATRE):
    return dcsdata.airport_facts(dcsdata.load_terrain(theatre).airports[game_name])


def _refs(facts):
    return [(f'{m.name}/{o.name}', m.heading) for m, o in facts.rw_refs], [(m.name, o.name) for m, o in facts.rw_refs]


def _mag_heading_of(folder, facts, year=1985.0):
    """Cap de reference de la regle 4 pour la piste unique du terrain, calcule avec la convergence et la declinaison du moteur
    a son centre."""
    proj = geo.Projection.for_theatre(THEATRE)
    lat, lon = proj.to_latlon(facts.x, facts.z)
    decl = geo.declination(lat, lon, year)
    refs, names = _refs(facts)
    out = runways.game_heading_refs(refs, names, dcsdata.declared_runways(THEATRE, folder, facts.name), proj.convergence, decl)
    return out


# ---------- la lecture : pistes de runway_geometry ----------
@pytest.mark.parametrize('folder, game_name, name, length, width', [
    ('Avno', 'Avno', '9', 717, 20),
    ('Bruchsal', 'Bruchsal', '30', 776, 20),
    ('Ahlhorn Highway Strip', 'Ahlhorn Highway Strip', '5', 2366, 30),
])
def test_declared_runways_of_the_new_strips_by_folder_and_by_game_name(folder, game_name, name, length, width):
    by_folder = dcsdata.declared_runways(THEATRE, folder)
    by_name = dcsdata.declared_runways(THEATRE, 'Dossier inconnu', game_name)
    assert by_folder == by_name and len(by_folder) == 1
    (r,) = by_folder
    assert set(r) == {'Name', 'course', 'length', 'width', 'x', 'z'}
    assert r['Name'] == name and isinstance(r['Name'], str)
    assert r['length'] == pytest.approx(length, abs=1) and r['width'] == width


def test_folder_name_and_game_name_may_differ():
    """Le dossier `Lotnisko Makowice` n'est pas le nom du jeu (`Makowice`) : le repli par le nom du jeu le trouve."""
    assert dcsdata.declared_runways(THEATRE, 'Lotnisko Makowice') == []
    assert dcsdata.declared_runways(THEATRE, 'Lotnisko Makowice', 'Makowice')[0]['Name'] == '26'


def test_waren_vielist_is_889_m():
    (r,) = dcsdata.declared_runways(THEATRE, 'Waren Vielist')
    assert r['length'] == pytest.approx(889, abs=1)
    assert dcsdata.declared_runways(THEATRE, 'Walldorf')[0]['length'] == pytest.approx(889, abs=1)
    assert dcsdata.declared_runways(THEATRE, 'Ober-Morlen')[0]['length'] == pytest.approx(888, abs=1)


def test_unknown_name_gives_an_empty_list():
    assert dcsdata.declared_runways(THEATRE, 'Dossier inconnu') == []
    assert dcsdata.declared_runways(THEATRE, 'Dossier inconnu', 'Autre inconnue') == []
    assert dcsdata.declared_runways(THEATRE, 'H FRG 01') == []              # un helistation : le jeu ne declare aucune piste


def test_declared_runways_are_copies():
    a = dcsdata.declared_runways(THEATRE, 'Avno')
    a[0]['length'] = 1.0
    a.append({})
    assert dcsdata.declared_runways(THEATRE, 'Avno')[0]['length'] == pytest.approx(717, abs=1)
    assert len(dcsdata.declared_runways(THEATRE, 'Avno')) == 1


def test_syria_now_has_declared_runways():
    r = dcsdata.declared_runways('Syria', 'Paphos')
    assert len(r) == 1 and r[0]['Name'] == '11' and r[0]['length'] == pytest.approx(2568, abs=1)
    assert dcsdata.declared_runways('syria', 'paphos') == r


# ---------- les terrains sans piste sur la F10 ----------
@pytest.mark.parametrize('game_name', ['Avno', 'Bruchsal'])
def test_the_two_grass_strips_give_a_grass_runway_matched_to_the_game_runway(game_name):
    facts = _facts(game_name)
    refs = [(m.name, o.name) for m, o in facts.rw_refs]
    (rw,) = runways.runways_from_declared(dcsdata.declared_runways(THEATRE, game_name), refs)
    assert rw.surface == 'herbe' and rw.ref == 0 and rw.length >= 100.0


def test_ahlhorn_highway_strip_is_not_a_grass_runway_but_a_runway_matched_on_the_game_heading():
    """La bande de route est nommee 05-23 et orientee vers 26 deg : le numero est a 24 deg du cap (filtre de 20 deg), donc pas de
    piste en herbe ; c'est le cap du jeu qui la fait apparier."""
    facts = _facts('Ahlhorn Highway Strip')
    declared = dcsdata.declared_runways(THEATRE, 'Ahlhorn Highway Strip')
    rejected = []
    assert runways.runways_from_declared(declared, [(m.name, o.name) for m, o in facts.rw_refs], rejected) == []
    assert 'numero sans rapport avec le cap' in rejected[0][1]
    refs, _ = _refs(facts)
    (label, heading), = _mag_heading_of('Ahlhorn Highway Strip', facts)
    assert runways.heading_diff(refs[0][1], heading) > runways.MATCH_MAX_DEG
    assert heading == pytest.approx(17.1, abs=0.5)                        # cap grille 25,6 deg, convergence -10,3 deg, declinaison -1,9 deg


# ---------- le cap du jeu en second appariement (regle 4) ----------
@pytest.mark.parametrize('game_name, folder, seen', [('Sniatowo', 'Sniatowo', 102.8), ('Makowice', 'Lotnisko Makowice', 108.5)])
def test_game_heading_of_the_two_polish_runways_follows_the_runway_seen_on_the_map(game_name, folder, seen):
    facts = _facts(game_name)
    refs, _ = _refs(facts)
    assert runways.heading_diff(refs[0][1], seen) > runways.MATCH_MAX_DEG            # le numero x 10 ne suit pas la piste
    (label, heading), = _mag_heading_of(folder, facts)
    assert label == refs[0][0]                                                      # le nom de la piste reste celui du jeu
    assert runways.heading_diff(heading, seen) < runways.MATCH_MAX_DEG
    assert runways.heading_diff(heading, seen) < 1.0


def test_game_heading_is_minus_course_with_convergence_and_declination():
    facts = _facts('Sniatowo')
    (gr,) = dcsdata.declared_runways(THEATRE, 'Sniatowo')
    proj = geo.Projection.for_theatre(THEATRE)
    lat, lon = proj.to_latlon(facts.x, facts.z)
    decl = geo.declination(lat, lon, 1985.0)
    (_, heading), = _mag_heading_of('Sniatowo', facts)
    assert heading == pytest.approx((-math.degrees(gr['course']) + proj.convergence(gr['x'], gr['z']) - decl) % 360.0)


def test_entry_naming_the_opposite_end_gives_the_heading_of_the_main_end():
    refs = [('24/06', 240.0)]
    names = [('24', '06')]
    gr = {'Name': '6', 'course': math.radians(-100.0), 'length': 900.0, 'width': 20.0, 'x': 0.0, 'z': 0.0}
    main = runways.game_heading_refs(refs, names, [dict(gr, Name='24')], lambda x, z: 0.0, 0.0)
    opposite = runways.game_heading_refs(refs, names, [gr], lambda x, z: 0.0, 0.0)
    assert main == [('24/06', pytest.approx(100.0))]
    assert opposite == [('24/06', pytest.approx(280.0))]                             # +180 : on vise l'extremite principale
    shifted = runways.game_heading_refs(refs, names, [dict(gr, Name='06')], lambda x, z: 2.0, 0.5)
    assert shifted == [('24/06', pytest.approx(100.0 + 2.0 - 0.5 + 180.0))]


def test_leading_digits_without_leading_zero_designate_the_end():
    refs = [('09/27', 90.0)]
    gr = {'Name': '9', 'course': math.radians(-85.0), 'length': 700.0, 'width': 20.0, 'x': 0.0, 'z': 0.0}
    assert runways.game_heading_refs(refs, [('09', '27')], [gr], lambda x, z: 0.0, 0.0) == [('09/27', pytest.approx(85.0))]
    assert runways.game_heading_refs(refs, [('09L', '27R')], [gr], lambda x, z: 0.0, 0.0) == [('09/27', pytest.approx(85.0))]


def test_no_entry_or_several_entries_keep_the_reference_of_the_number():
    refs = [('24/06', 240.0), ('09/27', 90.0)]
    names = [('24', '06'), ('09', '27')]
    gr = {'course': math.radians(-100.0), 'length': 900.0, 'width': 20.0, 'x': 0.0, 'z': 0.0}
    out = runways.game_heading_refs(refs, names, [dict(gr, Name='24')], lambda x, z: 0.0, 0.0)
    assert out == [('24/06', pytest.approx(100.0)), ('09/27', 90.0)]                  # aucune entree pour la seconde piste
    two = runways.game_heading_refs(refs, names, [dict(gr, Name='24'), dict(gr, Name='6')], lambda x, z: 0.0, 0.0)
    assert two == [('24/06', 240.0), ('09/27', 90.0)]                                 # deux entrees pour la premiere
    assert runways.game_heading_refs(refs, names, [], lambda x, z: 0.0, 0.0) == refs


def test_parallel_runways_of_the_game_are_left_to_the_number():
    """Konya : deux pistes paralleles, deux entrees ('1' et '19') qui designent chacune les deux pistes : aucune ne tranche."""
    facts = _facts('Konya', 'Syria')
    refs, names = _refs(facts)
    proj = geo.Projection.for_theatre('Syria')
    out = runways.game_heading_refs(refs, names, dcsdata.declared_runways('Syria', 'Konya'), proj.convergence, 0.0)
    assert out == refs


def test_the_declared_name_is_kept_as_a_number_on_the_runway():
    facts = _facts('Sniatowo')
    refs = [(m.name, o.name) for m, o in facts.rw_refs]
    rejected = []
    out = runways.runways_from_declared(dcsdata.declared_runways(THEATRE, 'Sniatowo'), refs, rejected)
    assert out == [] and 'numero sans rapport avec le cap (numero 24' in rejected[0][1]      # la piste de Sniatowo se voit sur la F10, pas en herbe
    (rw,) = runways.runways_from_declared(dcsdata.declared_runways(THEATRE, 'Avno'), [('09', '27')])
    assert rw.declared_name == 9


# ---------- regle 7 : le coin gauche de l'en-tete ne heurte pas le titre ----------
@pytest.mark.parametrize('icao, name, fits', [
    ('Ahlhorn Highway Strip', 'AHLHORN HIGHWAY STRIP', False),
    ('Lotnisko Makowice', 'MAKOWICE', True),
    ('Strasbourg Entzeim', 'STRASBOURG ENTZEIM', True),
    ('Langenselbold', 'LANGENSELBOLD', True),
    ('EDDF', 'FRANKFURT', True),
])
def test_header_corner_fits_the_title(icao, name, fits):
    assert page.header_corner_fits(icao, name) is fits
