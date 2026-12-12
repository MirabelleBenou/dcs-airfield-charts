"""La procedure helicoptere `11-xH` : palier a 150 m QFE (releve par le relief), IF une minute et FAF
30 s avant le seuil, allongement au-dela de 7,5 deg (finale puis eloignement), journal et page. Donnees synthetiques."""
import math
import re

import numpy as np
import pytest

from render import approach_ifr, build_approaches as B, procedure as P
from render.procedure import FT, NM, Balise, Entree

X0 = Z0 = -60000.0
RUNWAY = [(-1500.0, -25.0), (1500.0, -25.0), (1500.0, 25.0), (-1500.0, 25.0)]     # piste nord-sud, seuil sud en (-1500, 0)
THR = (-1500.0, 0.0)
NDB = Balise('NDB', 'TS', '400', 1800.0, 700.0)                                    # au-dela du bout nord, a l'est
KT = P.HELI_KT


def relief(base=200.0):
    return np.full((1201, 1201), base, np.float32)


def bump(alt, x, z, h, n=10):
    """Un plateau de n x n noeuds (1 km) a h m, au coin (x, z)."""
    i, j = int(round((x - X0) / 100.0)), int(round((z - Z0) / 100.0))
    alt[i:i + n, j:j + n] = h
    return alt


def helico(alt, elev_ft=660):
    e = Entree('36', THR, (1500.0, 0.0), 0.0, 50.0, [RUNWAY], elev_ft, elev_ft, 0.0, 0.0, NDB, None, None)
    return P.helico(e, alt, X0, Z0)


def nm_of(s):
    return KT * s / 3600.0


# ---------- le cas simple : 30 s, 60 s, 150 m ----------
def test_flat_ground_gives_the_base_rule_30_s_60_s_and_150_m():
    p = helico(relief())
    assert (p.faf_s, p.if_s) == (30.0, 60.0) and not p.allonge and not p.trop_raide and not p.palier_raised
    assert p.faf_nm == pytest.approx(nm_of(30)) and p.if_nm == pytest.approx(nm_of(60))
    assert p.FAF == pytest.approx(P.axis_point(THR, 0.0, nm_of(30))) and p.IF == pytest.approx(P.axis_point(THR, 0.0, nm_of(60)))
    assert p.arc[-1] == pytest.approx(p.IF)                      # le virage de base finit a l'IF
    assert p.palier_m == 150 and p.palier_ft == math.ceil((660 + 150 * FT) / 10.0) * 10 == 1160
    assert p.zone_ft == 1700 and p.hold_ft == p.init_ft == p.mis_ft == p.zone_ft          # l'attente garde l'altitude de la zone
    assert p.slope == pytest.approx(math.degrees(math.atan((1160 - 660 - 50) / (nm_of(30) * NM * FT))))
    assert p.desc_deg == pytest.approx(math.degrees(math.atan((p.zone_ft - 1160) / (p.l_out_nm * NM * FT))))
    assert p.qdm_faf == P.mag_int(P.az_of(p.FAF, NDB.pos), 0.0) and p.qdm_thr == P.mag_int(P.az_of(THR, NDB.pos), 0.0)
    assert p.t_bt == pytest.approx(p.l_out_nm / KT * 60)


def test_the_outbound_descends_from_the_zone_to_the_palier():
    p = helico(relief())
    assert p.out_alt(NDB.pos) == pytest.approx(p.zone_ft)
    assert p.out_alt(p.T) == pytest.approx(p.palier_ft)
    mid = ((NDB.pos[0] + p.T[0]) / 2, (NDB.pos[1] + p.T[1]) / 2)
    assert p.out_alt(mid) == pytest.approx((p.zone_ft + p.palier_ft) / 2)


# ---------- le palier releve par le relief ----------
def test_palier_is_raised_by_the_ground_under_the_base_turn_and_the_final():
    p0 = helico(relief())
    alt = bump(relief(), -4700.0, 800.0, 330.0)                  # sous le virage de base
    p = helico(alt)
    assert p.palier_raised and p.palier_sol_m == pytest.approx(330.0)
    assert p.palier_m == math.ceil((330.0 - 660 / FT + P.HELI_PALIER_MOC_M) / 10.0) * 10 == 230
    assert p.palier_ft == math.ceil((660 + p.palier_m * FT) / 10.0) * 10 == 1420
    assert p.palier_ft < p.zone_ft and p.palier_ft > p0.palier_ft


def test_ground_beside_the_corridor_does_not_raise_the_palier():
    p = helico(bump(relief(), 5000.0, 800.0, 600.0))             # sous l'attente, a plus de 0,5 NM du virage de base et de la finale
    assert not p.palier_raised and p.palier_m == 150 and p.palier_sol_m == pytest.approx(200.0)


def test_palier_is_capped_at_the_zone_altitude():
    p = helico(relief(0.0))                                      # sol a 0 m sous un terrain a 660 ft : zone 1000 ft, 150 m QFE = 1160 ft
    assert p.zone_ft == 1000 and p.palier_ft == 1000 and p.palier_m == P.qfe_m(1000, 660) == 110
    assert p.desc_deg == pytest.approx(0.0) and not p.palier_raised


# ---------- l'allongement de la finale  ----------
def test_final_over_7_5_degrees_pushes_the_faf_back_to_45_s():
    p = helico(bump(relief(), -4700.0, 800.0, 330.0))            # palier a 1420 ft : 9,9 deg a 30 s
    assert (p.faf_s, p.if_s) == (45.0, 75.0) and p.allonge and not p.trop_raide
    assert p.slope <= P.HELI_PENTE_MAX and p.faf_nm == pytest.approx(nm_of(45)) and p.IF == pytest.approx(P.axis_point(THR, 0.0, nm_of(75)))
    assert p.slope == pytest.approx(math.degrees(math.atan((p.palier_ft - 660 - 50) / (nm_of(45) * NM * FT))))


def test_final_still_over_7_5_degrees_at_60_s_is_flagged():
    p = helico(bump(relief(), -4700.0, 800.0, 450.0))
    assert p.faf_s == 60.0 and p.if_s == 90.0 and p.allonge and p.trop_raide and p.slope > P.HELI_PENTE_MAX


# ---------- l'allongement de l'eloignement  ----------
def test_outbound_over_7_5_degrees_pushes_the_if_back_by_15_s_steps():
    alt = bump(relief(), 5000.0, 800.0, 1000.0)                  # l'attente est haute : zone 4300 ft, palier 1160 ft
    p = helico(alt)
    assert p.faf_s == 30.0 and p.if_s == 105.0 and p.allonge and not p.trop_raide
    assert p.desc_deg <= P.HELI_PENTE_MAX
    assert helico(bump(relief(), 5000.0, 800.0, 800.0)).if_s == 75.0              # un pas de 15 s suffit
    assert helico(bump(relief(), 5000.0, 800.0, 600.0)).if_s == 60.0              # jamais allongee


def test_the_if_never_goes_beyond_3_1_nm_and_the_flag_says_so():
    p = helico(bump(relief(), 5000.0, 800.0, 3000.0))
    assert p.trop_raide and p.desc_deg > P.HELI_PENTE_MAX
    assert p.if_s <= P.HELI_IF_MAX_S and p.if_s + P.HELI_PAS_S > P.HELI_IF_MAX_S and p.if_nm <= 3.1 + 1e-9
    assert p.faf_s == 30.0 and (p.if_s - 60.0) % P.HELI_PAS_S == 0


def test_a_palier_under_the_threshold_is_impossible():
    e = Entree('36', THR, (1500.0, 0.0), 0.0, 50.0, [RUNWAY], 1200, 660, 0.0, 0.0, NDB, None, None)       # seuil a 1200 ft, palier 1160 ft
    with pytest.raises(P.GeometrieImpossible, match='palier sous le seuil'):
        P.helico(e, relief(), X0, Z0)


# ---------- le journal ----------
def line_of(p):
    from types import SimpleNamespace
    return B.journal_line(SimpleNamespace(stem='T_X'), '11-1H', p)


def test_journal_line_gives_the_palier_the_relief_and_the_lengthening():
    t0 = line_of(helico(relief()))
    assert 'palier 1160 ft (150 m)' in t0 and 'relevé' not in t0 and 'allongée' not in t0 and 'au-delà' not in t0
    t1 = line_of(helico(bump(relief(), -4700.0, 800.0, 330.0)))
    assert 'palier 1420 ft (230 m)' in t1 and 'palier relevé par le relief' in t1 and 'allongée (FAF 45 s, IF 75 s)' in t1
    assert 'au-delà' not in t1
    t2 = line_of(helico(bump(relief(), -4700.0, 800.0, 450.0)))
    assert 'allongée (FAF 60 s, IF 90 s)' in t2 and 'au-delà de 7,5°' in t2


# ---------- la page ----------
CASES = {'plat': lambda: relief(), 'releve': lambda: bump(relief(), -4700.0, 800.0, 330.0),
         'raide': lambda: bump(relief(), -4700.0, 800.0, 450.0), 'haute': lambda: bump(relief(), 5000.0, 800.0, 1000.0)}


def page_of(key):
    alt = CASES[key]()
    p = helico(alt)
    site = approach_ifr.Site([], 660, 1985.0, [(THR, (1500.0, 0.0), 50.0)], [NDB], alt, X0, Z0)
    po = approach_ifr.build_page(site, p, '11-1H', log=lambda *a: None)
    return p, po


def flat_texts(svg):
    """Les textes non tournes de la page, avec leur boite (mm) : [(texte, x0, y0, x1, y1)]."""
    out = []
    for m in re.finditer(r'<text\b[^>]*>.*?</text>', re.sub(r'<g transform="translate[^>]*>.*?</g>', '', svg, flags=re.S), re.S):
        g = approach_ifr.page.elem_geom(m.group(0))
        if not g.is_empty:
            out.append((re.sub(r'<[^>]+>', '', m.group(0)),) + g.bounds)
    return out


@pytest.mark.parametrize('key', list(CASES))
def test_page_has_every_label_placed_no_overlap_and_nothing_outside_the_sheet(key):
    p, po = page_of(key)
    assert po.info['failed'] == [] and B.text_overlaps(po.svg) == []
    for t, x0, y0, x1, y1 in flat_texts(po.svg):
        assert 5.9 <= x0 and x1 <= 142.1 and 0 <= y0 and y1 <= 210, t


def test_page_band_plan_profile_table_and_note_follow_the_new_rule():
    p, po = page_of('releve')
    t = [x[0] for x in flat_texts(po.svg)]
    joined = ' | '.join(t)
    assert '45 S · 1.0 NM FROM THR' in t and '1420 FT' in t and '230 M' in t                          # le bandeau CAT H
    assert 'IF 1.7 NM' in t and 'QFE 230 M' in t and 'FAF' in t                                        # l'IF et le FAF du plan
    assert 'outbound QDR %03d descending' % p.qdr_out in t and f'1420 FT · QFE 230 M · right base turn' in t  # le profil
    assert 'IF 1.7' in t and 'FAF 1420' in t and 'FAF TO MAPt 1.0 NM · 1.9 KM' in t
    assert re.search(r'IF 1\.7 NM \(1:15\) before THR', joined) and 'descending to 1420 FT, QFE 230 M' in joined
    assert 'Hold: ground + 1000 FT; base turn and level at QFE 230 M; FAF 45 S before THR.' in joined
    assert not any('END OF BASE TURN' in x for x in t)


def test_page_of_the_simple_case_says_30_s():
    p, po = page_of('plat')
    t = [x[0] for x in flat_texts(po.svg)]
    assert '30 S · 0.7 NM FROM THR' in t and '1160 FT' in t and '150 M' in t and 'IF 1.3 NM' in t
    assert any('FAF 30 S before THR' in x for x in t)


# ---------- l'attente a egalite : cote oppose au virage de base ----------
@pytest.mark.parametrize('z', [700.0, -700.0])
def test_hold_tie_goes_opposite_to_the_base_turn_for_both_signs(monkeypatch, z):
    real = P.dist_runways
    monkeypatch.setattr(P, 'dist_runways', lambda pts, polys: 0.0 if len(pts) > 2 else real(pts, polys))   # l'attente coupe la piste des deux cotes
    global NDB
    saved, NDB = NDB, Balise('NDB', 'TS', '400', 1800.0, z)
    try:
        p = helico(relief())
    finally:
        NDB = saved
    assert p.hold_tie
    sg = 1 if p.turn == 'LEFT' else -1
    assert p.hold_turns == ('RIGHT TURNS' if sg > 0 else 'LEFT TURNS')                  # hs = sg : l'attente tourne a l'oppose du virage de base
    assert 'attente : côté opposé au virage de base (égalité)' in line_of(p)


def test_no_tie_keeps_the_farther_side_and_says_nothing():
    p = helico(relief())
    assert not p.hold_tie and 'égalité' not in line_of(p)


# ---------- l'eloignement ne descend qu'apres la piste qu'il coupe ----------
def helico_rw(rws, alt=None, elev_ft=660):
    e = Entree('36', THR, (1500.0, 0.0), 0.0, 50.0, rws, elev_ft, elev_ft, 0.0, 0.0, NDB, None, None)
    return e, P.helico(e, alt if alt is not None else relief(), X0, Z0)


def fake_runway(p0, f, half_len=150.0, half_w=25.0):
    """Une piste factice au travers de l'eloignement de `p0`, a la fraction f de NDB -> T."""
    nd = NDB.pos
    c = (nd[0] + (p0.T[0] - nd[0]) * f, nd[1] + (p0.T[1] - nd[1]) * f)
    a = math.atan2(p0.T[1] - nd[1], p0.T[0] - nd[0])
    ux, uz = math.cos(a), math.sin(a)
    return [(c[0] + ux * half_len * s1 - uz * half_w * s2, c[1] + uz * half_len * s1 + ux * half_w * s2)
            for s1, s2 in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def test_a_runway_crossed_too_low_with_the_linear_profile_moves_the_descent_after_it(monkeypatch):
    p0 = helico_rw([RUNWAY])[1]
    rws = [RUNWAY, fake_runway(p0, 0.5)]
    p = helico_rw(rws)[1]
    assert p.T == pytest.approx(p0.T) and p.l_out_nm == pytest.approx(p0.l_out_nm) and p.if_s == 60.0
    assert p.s0_rw == 1 and 0 < p.s0_nm < p.l_out_nm
    assert p.s0_pt is not None and math.dist(p.s0_pt, NDB.pos) / NM == pytest.approx(p.s0_nm)
    assert p.out_alt(NDB.pos) == pytest.approx(p.zone_ft) and p.out_alt(p.s0_pt) == pytest.approx(p.zone_ft)
    assert p.out_alt(p.T) == pytest.approx(p.palier_ft)
    after = ((p.s0_pt[0] + p.T[0]) / 2, (p.s0_pt[1] + p.T[1]) / 2)
    assert p.out_alt(after) == pytest.approx((p.zone_ft + p.palier_ft) / 2)
    assert p.desc_deg == pytest.approx(math.degrees(math.atan((p.zone_ft - p.palier_ft) / ((p.l_out_nm - p.s0_nm) * NM * FT))))
    assert p.desc_deg > p0.desc_deg
    assert all(h >= P.TRAVERSAL_MIN_FT for _, _, h in p.traversals) and any(n == 'éloignement' for n, _, _ in p.traversals)
    assert B.runway_problems('T_X', '11-1H', p) == []
    monkeypatch.setattr(P, 'helico_s0', lambda P_, polys: (0.0, None, -1))        # le profil d'avant : la traversee est trop basse
    q = helico_rw(rws)[1]
    assert any(n == 'éloignement' and h < P.TRAVERSAL_MIN_FT for n, _, h in q.traversals)
    assert B.runway_problems('T_X', '11-1H', q)


def test_no_runway_crossed_too_low_keeps_the_linear_profile_and_the_slope():
    p0 = helico_rw([RUNWAY])[1]
    assert p0.s0_nm == 0.0 and p0.s0_pt is None and p0.s0_rw == -1
    p = helico_rw([RUNWAY, fake_runway(p0, 0.02)])[1]                    # coupee tout pres du NDB : encore a l'altitude de la zone
    assert p.s0_nm == 0.0 and p.desc_deg == p0.desc_deg and p.T == p0.T
    mid = ((NDB.pos[0] + p.T[0]) / 2, (NDB.pos[1] + p.T[1]) / 2)
    assert p.out_alt(mid) == p0.out_alt(mid) and p.out_alt(p.T) == p0.out_alt(p0.T)
    assert p.traversals and all(h >= P.TRAVERSAL_MIN_FT for _, _, h in p.traversals)


def test_a_descent_made_too_steep_by_the_runway_pushes_the_if_back():
    p0 = helico_rw([RUNWAY])[1]
    e, p = helico_rw([RUNWAY, fake_runway(p0, 0.78)])
    q = P._helico_at(e, relief(), X0, Z0, 30.0, 60.0)                  # a 60 s : la descente apres la piste depasse 7,5 deg
    assert q.s0_nm > 0 and q.desc_deg > P.HELI_PENTE_MAX
    assert p.allonge and p.if_s > 60.0 and p.desc_deg <= P.HELI_PENTE_MAX


def test_the_threshold_of_the_turn_inside_a_runway_is_impossible():
    p0 = helico_rw([RUNWAY])[1]
    with pytest.raises(P.GeometrieImpossible, match='descente impossible après la piste'):
        helico_rw([RUNWAY, fake_runway(p0, 1.0, 200.0, 60.0)])


def test_journal_and_runway_name_of_the_descent_after_the_runway():
    from types import SimpleNamespace
    p0 = helico_rw([RUNWAY])[1]
    p = helico_rw([RUNWAY, fake_runway(p0, 0.5)])[1]
    assert 'descente après' not in line_of(p0)
    p.s0_name = '04L/22R'
    assert f'descente après la piste 04L/22R ({p.s0_nm:.1f} NM du NDB)' in line_of(p)
    ends = [SimpleNamespace(name=n, rw=k) for n, k in (('22R', 1), ('04L', 1), ('18', 0), ('36', 0))]
    t = SimpleNamespace(ends=ends)
    assert B.rw_name(t, 1) == '04L/22R' and B.rw_name(t, 0) == '18/36' and B.rw_name(t, -1) == ''


def test_page_says_the_outbound_descends_after_the_runway():
    p0 = helico_rw([RUNWAY])[1]
    rws = [RUNWAY, fake_runway(p0, 0.5)]
    p = helico_rw(rws)[1]
    p.s0_name = '04L/22R'
    site = approach_ifr.Site([], 660, 1985.0, [(THR, (1500.0, 0.0), 50.0)], [NDB], relief(), X0, Z0)
    po = approach_ifr.build_page(site, p, '11-1H', log=lambda *a: None)
    t = [x[0] for x in flat_texts(po.svg)]
    assert f'outbound QDR {p.qdr_out:03d} · descending after RWY 04L/22R' in t
    assert po.info['failed'] == [] and B.text_overlaps(po.svg) == []
    for tx, x0, y0, x1, y1 in flat_texts(po.svg):
        assert 5.9 <= x0 and x1 <= 142.1 and 0 <= y0 and y1 <= 210, tx
