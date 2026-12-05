"""Crochet de capture (capture/hook/ChartsCaptureHook.lua) : requetes `view`, `cam` et `release`, jouees dans un interpreteur
Lua 5.1 (lupa, installe dans le bac a sable de test seulement ; sans lui ces tests sont ignores) avec une fausse API de DCS
et un faux module `socket`. Aucun DCS."""
from pathlib import Path

import pytest

lupa_lua51 = pytest.importorskip('lupa.lua51')

HOOK = Path(__file__).resolve().parent.parent / 'capture' / 'hook' / 'ChartsCaptureHook.lua'
SRC = HOOK.read_text(encoding='utf-8')

FAUX_DCS = r'''
SOCK = { lines = {}, replies = {}, accepted = false, now = 1000.0 }
setcmd = {}
FAIL = {}
log = { INFO = 1, write = function() end }
package.preload['socket'] = function()
  local client = {
    settimeout = function() end,
    receive = function()
      if #SOCK.lines > 0 then return table.remove(SOCK.lines, 1) end
      return nil, 'timeout', ''
    end,
    send = function(_, data) table.insert(SOCK.replies, data) return #data end,
    close = function() end,
  }
  local server = {
    settimeout = function() end,
    accept = function()
      if not SOCK.accepted then SOCK.accepted = true return client end
      return nil
    end,
    close = function() end,
  }
  return { bind = function() return server end, gettime = function() return SOCK.now end }
end
function LoSetCommand(c) table.insert(setcmd, c); if FAIL.setcmd then error('boom') end end
function LoGetAltitude(x, z) return 50 end
camera = {}
function LoSetCameraPosition(t) table.insert(camera, t) end
function jouer(ligne)
  SOCK.lines = { ligne }
  SOCK.replies = {}
  LuaExportBeforeNextFrame()
  return SOCK.replies[1]
end
'''


@pytest.fixture
def hote():
    L = lupa_lua51.LuaRuntime(unpack_returned_tuples=True)
    L.execute(FAUX_DCS)
    L.execute(SRC)
    L.eval('LuaExportStart')()
    return L


def _jouer(L, ligne):
    return L.eval('jouer')(ligne)


def _calls(L):
    return [L.eval('setcmd')[i] for i in range(1, len(L.eval('setcmd')) + 1)]


def test_view_f11_calls_command_16(hote):
    assert _jouer(hote, 'view f11') == 'ok view f11\n'
    assert _calls(hote) == [16]


def test_view_f10_calls_command_15(hote):
    assert _jouer(hote, 'view f10') == 'ok view f10\n'
    assert _calls(hote) == [15]


def test_view_trailing_blanks_are_allowed(hote):
    assert _jouer(hote, 'view f11  ') == 'ok view f11\n'
    assert _calls(hote) == [16]


@pytest.mark.parametrize('ligne', ['view', 'view f12', 'view F11', 'view f11 x'])
def test_view_bad_lines_are_refused_without_a_call(hote, ligne):
    assert _jouer(hote, ligne) == 'err bad_request\n'
    assert _calls(hote) == []


def test_view_failing_command_answers_view_failed(hote):
    hote.execute('FAIL.setcmd = true')
    assert _jouer(hote, 'view f11') == 'err view_failed\n'
    assert _calls(hote) == [16]


def test_view_does_not_touch_the_commanded_camera(hote):
    assert _jouer(hote, 'cam 1 2 3 90 -1').startswith('ok ')
    n = len(hote.eval('camera'))
    assert n == 1
    assert _jouer(hote, 'view f11') == 'ok view f11\n'
    assert len(hote.eval('camera')) == n + 1             # la camera commandee est toujours appliquee a chaque image


def test_cam_and_release_still_answer(hote):
    assert _jouer(hote, 'cam 1 2 3 90 -1') == 'ok 1.000 53.000 2.000\n'
    assert _jouer(hote, 'release') == 'ok released\n'
    assert _calls(hote) == []
