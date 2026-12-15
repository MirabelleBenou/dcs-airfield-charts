"""Un theatre sans zip *helicopters* (Caucasus : aucun heliport dans l'editeur) : les quatre commandes qui prennent `--zips`
acceptent le seul zip *airfields* ; un theatre qui a des heliports refuse un seul zip. Petits zips synthetiques, aucun rendu."""
import io
import json
import zipfile
from types import SimpleNamespace

import pytest
from PIL import Image

from render import build_approaches, build_fiches, build_lotatc, build_plans, directory, fiches, lotatc, plans, site
from tests.test_plans import chart_svg, circle_svg, airdrome, three

PAGE = directory.PAGE_PX
ARP = "ARP N41°36.6' E041°36.0'"
ARP_LAYER = f'<g inkscape:groupmode="layer" id="layer-coords" inkscape:label="Coordinates"><text x="1" y="2">{ARP}</text></g>\n'


def white_png():
    buf = io.BytesIO()
    Image.new('RGB', PAGE, (255, 255, 255)).save(buf, 'PNG')
    return buf.getvalue()


@pytest.fixture
def one_zip(tmp_path):
    """Le zip airfields d'une seule chart (10-9 au PNG de la taille d'une page), `airfields.json` et `downloads/parkings`."""
    places, pc = three()
    svg = chart_svg([circle_svg(c) for c in pc], header='PARKING: 3 (0 SHELTERED)', extra_layers=ARP_LAYER)
    af = tmp_path / 'DCS_Airfield_Charts_Caucasus_1985_airfields.zip'
    with zipfile.ZipFile(af, 'w') as z:
        z.writestr('p/png/UGSB_Batumi_10-9.png', white_png())
        z.writestr('p/svg/UGSB_Batumi_10-9.svg', svg)
    aj = tmp_path / 'airfields.json'
    aj.write_text(json.dumps({'format': 'x', 'theatres': {'Caucasus': [['Batumi', 41.61, 41.6, 'a'], ['Kutaisi', 42.18, 42.48, 'a']]}}),
                  encoding='utf-8')
    pk = tmp_path / 'Caucasus.json'
    pk.write_text(json.dumps({'format': 'dcs-parkings-v1', 'theatre': 'Caucasus',
                              'airdromes': [airdrome(places, aid=22, name='Batumi')]}), encoding='utf-8')
    return SimpleNamespace(af=af, aj=aj, pk=pk, tmp=tmp_path)


def test_fiches_one_zip(one_zip):
    pkg = fiches.build_package('Caucasus', one_zip.af, None, one_zip.aj, 'AC-V1.0.0')
    assert pkg.index['theatre'] == 'Caucasus' and list(pkg.index['fiches']) == ['Batumi']
    assert (pkg.n_charts, pkg.n_heliports, pkg.n_dir_pages) == (1, 0, 0)


def test_fiches_cli_one_zip(one_zip, capsys):
    out = one_zip.tmp / 'out'
    rc = build_fiches.main(['Caucasus', '--zips', str(one_zip.af), '--airfields', str(one_zip.aj), '--edition', 'AC-V1.0.0', '--out', str(out)])
    assert rc == 0 and 'charts : 1' in capsys.readouterr().out
    assert (out / 'DCS_Airfield_Charts_Caucasus_1985_route_planner.zip').is_file()
    assert json.loads((out / 'Caucasus' / 'index.json').read_text(encoding='utf-8'))['fiches']['Batumi']['pages'][0]['titre'] == '10-9'


def test_plans_cli_one_zip(one_zip, capsys):
    out = one_zip.tmp / 'out'
    rc = build_plans.main(['Caucasus', '--zips', str(one_zip.af), '--airfields', str(one_zip.aj), '--parkings', str(one_zip.pk),
                           '--edition', 'AC-V1.0.0', '--out', str(out), '--shelters', str(one_zip.tmp / 'sh.json')])
    assert rc == 0 and 'plans : 1' in capsys.readouterr().out
    assert (out / 'DCS_Airfield_Charts_Caucasus_1985_plans.zip').is_file() and (one_zip.tmp / 'sh.json').is_file()


def test_lotatc_cli_one_zip(one_zip, capsys):
    out = one_zip.tmp / 'out'
    rc = build_lotatc.main(['Caucasus', '--zips', str(one_zip.af), '--airfields', str(one_zip.aj), '--parkings', str(one_zip.pk),
                            '--edition', 'AC-V1.0.0', '--out', str(out)])
    assert rc == 0 and 'aerodromes : 1' in capsys.readouterr().out
    with zipfile.ZipFile(out / 'DCS_Airfield_Charts_Caucasus_1985_lotatc.zip') as z:
        assert 'UGSB_Batumi_parking.json' in z.namelist()


@pytest.mark.parametrize('cli, extra', [
    (build_fiches, ['--edition', 'AC-V1.0.0']),
    (build_plans, ['--parkings', 'x', '--edition', 'AC-V1.0.0']),
    (build_lotatc, ['--parkings', 'x', '--edition', 'AC-V1.0.0']),
])
@pytest.mark.parametrize('theatre', ['Syria', 'GermanyColdWar'])
def test_cli_one_zip_for_a_theatre_with_heliports_stops(cli, extra, theatre, one_zip, capsys):
    """C8 : un seul zip pour un theatre qui a des heliports, code non nul, rien d'ecrit."""
    out = one_zip.tmp / 'out'
    rc = cli.main([theatre, '--zips', str(one_zip.af), '--airfields', str(one_zip.aj), '--out', str(out), *extra])
    assert rc != 0 and 'heliports' in capsys.readouterr().err and not out.exists()


def test_cli_two_zips_for_a_theatre_without_helicopters_stops(one_zip, capsys):
    rc = build_fiches.main(['Caucasus', '--zips', str(one_zip.af), str(one_zip.af), '--airfields', str(one_zip.aj),
                            '--edition', 'AC-V1.0.0', '--out', str(one_zip.tmp / 'out')])
    assert rc != 0 and 'pas de zip helicopters' in capsys.readouterr().err


def test_two_zips_of_a_theatre_with_heliports_keep_their_check(one_zip, capsys):
    """Syria avec deux zips : le controle des zips passe, l'arret vient d'apres (ici, le zip helicopters n'a pas de repertoire)."""
    he = one_zip.tmp / 'DCS_Airfield_Charts_Syria_1985_helicopters.zip'
    zipfile.ZipFile(he, 'w').close()
    rc = build_fiches.main(['Syria', '--zips', str(one_zip.af), str(he), '--airfields', str(one_zip.aj), '--edition', 'AC-V1.0.0',
                            '--out', str(one_zip.tmp / 'out')])
    assert rc == 1 and 'heliports' not in capsys.readouterr().err


# ---------- build_approaches ----------
def approaches_args(one_zip, *zips, theatre='Caucasus'):
    lua, npy = one_zip.tmp / 'beacons.lua', one_zip.tmp / 'relief_Caucasus.npy'
    lua.write_text('beacons = {}\n', encoding='utf-8')
    npy.write_bytes(b'x')
    (one_zip.tmp / 'o').mkdir(exist_ok=True)
    return [theatre, '--zips', *map(str, zips), '--beacons', str(lua), '--grille', str(npy), '--out', str(one_zip.tmp / 'o')]


def test_approaches_accepts_one_zip_for_a_theatre_without_helicopters(one_zip):
    a = build_approaches.parse_args(approaches_args(one_zip, one_zip.af))
    assert [p.name for p in map(__import__('pathlib').Path, a.zips)] == [one_zip.af.name]


def test_approaches_one_zip_for_a_theatre_with_heliports_is_a_usage_error(one_zip, capsys):
    he = one_zip.tmp / 'DCS_Airfield_Charts_Syria_1985_helicopters.zip'
    he.write_bytes(b'PK')
    assert build_approaches.main(approaches_args(one_zip, one_zip.af, theatre='Syria')) == 1
    assert 'heliports' in capsys.readouterr().err
    assert build_approaches.main(approaches_args(one_zip, one_zip.af, he, theatre='Caucasus')) == 1
    assert 'pas de zip helicopters' in capsys.readouterr().err


def test_approaches_write_zips_writes_one_zip_without_helicopters(one_zip):
    pl = SimpleNamespace(terrains=[])
    out = one_zip.tmp / 'o'
    out.mkdir()
    targets = build_approaches.write_zips(pl, one_zip.af, None, {}, {}, out)
    assert [t.name for t in targets] == [one_zip.af.name] and [p.name for p in out.iterdir()] == [one_zip.af.name]
    with zipfile.ZipFile(one_zip.af) as a, zipfile.ZipFile(targets[0]) as b:
        assert [(i.filename, a.read(i)) for i in a.infolist()] == [(i.filename, b.read(i)) for i in b.infolist()]
