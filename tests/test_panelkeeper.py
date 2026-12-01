"""Panel keeper: panels go back to their own monitor after it disconnected (sleep) and came back; panels you move
yourself stay; the systemd unit is written/removed without touching the real session."""
import os
from pathlib import Path

import pytest

from conftest import pyside6
from kdecustomizer import panelkeeper as pk

SAMSUNG, DELL = "Odyssey Ark", "DELL S3422DWG"
BOTH = {SAMSUNG: (0, 0), DELL: (3840, 1008)}
ONLY_SAMSUNG = {SAMSUNG: (0, 0)}
SCREENS_BOTH = [(0, 0), (3840, 1008)]


def look(st, mons, panels, t, screens=None):
    if screens is None:
        screens = [p for p in SCREENS_BOTH if p in mons.values()]
    return pk.decide(st, mons, screens, panels, t)


def test_home_is_learned_and_nothing_moves():
    st = pk.State()
    for t in range(0, 200, 10):
        assert look(st, BOTH, {280: 0, 436: 1}, t) == {}
    assert st.home == {280: SAMSUNG, 436: DELL}


def test_panel_displaced_by_a_sleeping_monitor_goes_back():
    st = pk.State()
    look(st, BOTH, {280: 0, 436: 1}, 0)
    look(st, BOTH, {280: 0, 436: 1}, 200)
    # the Dell disconnects: Plasma shows its panel on the Samsung
    assert look(st, ONLY_SAMSUNG, {280: 0, 436: 0}, 210) == {}
    assert 436 in st.displaced and st.home[436] == DELL
    # it comes back (even long after): the panel is still on the Samsung -> moved after SETTLE checks
    moves = [look(st, BOTH, {280: 0, 436: 0}, 1000 + 10 * i) for i in range(pk.SETTLE)]
    assert moves[:-1] == [{}] * (pk.SETTLE - 1) and moves[-1] == {436: 1}
    # after the move it's home again
    assert look(st, BOTH, {280: 0, 436: 1}, 2000) == {} and 436 not in st.displaced


def test_panel_moved_by_you_stays():
    st = pk.State()
    look(st, BOTH, {280: 0, 436: 1}, 0)
    for t in range(200, 300, 10):        # monitors stable for a long time: you moved it
        assert look(st, BOTH, {280: 0, 436: 0}, t) == {}
    assert st.home[436] == SAMSUNG


def test_moves_during_a_wake_up_are_undone():
    st = pk.State()
    look(st, BOTH, {280: 0, 436: 1}, 0)
    look(st, ONLY_SAMSUNG, {280: 0}, 100)                 # Dell away, its panel hidden
    out = [look(st, BOTH, {280: 0, 436: 0}, 110 + 10 * i) for i in range(pk.SETTLE)]
    assert out[-1] == {436: 1}                            # shuffled while settling: put back


def test_waits_for_plasma_and_forgets_removed_panels():
    st = pk.State()
    look(st, BOTH, {280: 0, 436: 1}, 0)
    assert look(st, BOTH, {280: 0}, 10, screens=[(0, 0)]) == {}     # Plasma behind the monitors: no decision
    assert 436 in st.home
    look(st, BOTH, {280: 0}, 20)
    assert 436 in st.home                                 # right after a change it may just be hidden
    look(st, BOTH, {280: 0}, 20 + pk.STABLE)
    assert 436 not in st.home                             # stable and still gone: removed


def test_full_checks_only_when_they_can_matter():
    st = pk.State(changed=0.0)
    settle = pk.STABLE + pk.SETTLE * pk.INTERVAL
    assert pk.full_check_due(st, 10, 0, 0)                          # right after startup / a monitor change
    quiet = settle + 1
    assert not pk.full_check_due(st, quiet, quiet - 10, 0)          # all quiet: /sys only
    assert pk.full_check_due(st, quiet, quiet - pk.FULL_EVERY, 0)   # but a full look once a minute
    assert pk.full_check_due(st, quiet, quiet - 10, quiet + 50)     # a connector changed lately
    st.wrong[436] = 1
    assert pk.full_check_due(st, quiet, quiet - 10, 0)              # a panel is waiting to go back


def test_connectors_reads_sys():
    for c in pk.connectors():
        assert len(c) == 4 and c[0]


def test_state_round_trips(tmp_path):
    st = pk.State(home={1: "A", 2: "B"}, displaced={2})
    pk.save_state(st)
    back = pk.load_state()
    assert back.home == st.home and back.displaced == {2}
    assert pk.state_file().is_relative_to(Path(os.environ["XDG_STATE_HOME"]))


def test_edid_name(tmp_path):
    edid = bytearray(128)
    edid[54 + 18 * 3: 54 + 18 * 4] = b"\0\0\0\xfc\0" + b"DELL S3422DWG\n"[:13]
    (tmp_path / "edid").write_bytes(bytes(edid))
    assert pk.edid_name(tmp_path / "edid") == "DELL S3422DWG"
    assert pk.edid_name(tmp_path / "missing") == ""


def test_unit_and_on_off(tmp_path, monkeypatch):
    log = tmp_path / "calls"
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "systemctl").write_text(f'#!/bin/sh\necho "systemctl $*" >> {log}\n'
                                    '[ "$2" = is-enabled ] && echo enabled\nexit 0\n')
    (bin_ / "systemctl").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.delenv("APPIMAGE", raising=False)
    assert "on" in pk.enable()
    text = pk.unit_path().read_text()
    assert "panel-keeper run" in text and "WantedBy=plasma-workspace.target" in text
    assert "enable --now kdec-panel-keeper.service" in log.read_text()
    assert pk.enabled()
    monkeypatch.setenv("APPIMAGE", "/opt/My Apps/KDE.AppImage")
    assert pk.command()[:2] == ["/opt/My Apps/KDE.AppImage", "panel-keeper"]
    assert "'/opt/My Apps/KDE.AppImage' panel-keeper run" in pk.unit_text()
    pk.disable()
    assert not pk.unit_path().exists() and "disable --now" in log.read_text()


def test_cli_status_without_plasma(capsys):
    from kdecustomizer import cli
    assert cli.main(["panel-keeper", "status"]) == 0
    assert "service: off" in capsys.readouterr().out


@pytest.mark.skipif(not pyside6(), reason="needs PySide6")
def test_gui_toggle(qapp, monkeypatch):
    from kdecustomizer.gui.app import Main
    calls = []
    monkeypatch.setattr(pk, "enable", lambda: calls.append("on") or "panel keeper on")
    monkeypatch.setattr(pk, "disable", lambda: calls.append("off") or "panel keeper off")
    w = Main(None)
    try:
        w.keeper.setChecked(True)
        w.keeper.setChecked(False)
        assert calls == ["on", "off"] and not w.dirty      # not a theme edit
    finally:
        w.close()
