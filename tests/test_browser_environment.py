import subprocess

from justeat_mcp.browser import browser_environment


def test_recovers_graphical_session_environment(monkeypatch):
    monkeypatch.delenv('DISPLAY', raising=False)
    monkeypatch.delenv('WAYLAND_DISPLAY', raising=False)
    monkeypatch.delenv('XAUTHORITY', raising=False)
    monkeypatch.setattr('justeat_mcp.browser.sys.platform', 'linux')
    monkeypatch.setattr(subprocess, 'run', lambda *args, **kwargs: subprocess.CompletedProcess(
        args[0], 0, 'DISPLAY=:0\nWAYLAND_DISPLAY=wayland-0\nXAUTHORITY=/run/user/1000/auth\nPATH=/untrusted\n'))
    env = browser_environment()
    assert env['DISPLAY'] == ':0'
    assert env['WAYLAND_DISPLAY'] == 'wayland-0'
    assert env['XAUTHORITY'] == '/run/user/1000/auth'
    assert env['PATH'] != '/untrusted'


def test_session_lookup_failure_preserves_environment(monkeypatch):
    monkeypatch.delenv('DISPLAY', raising=False)
    monkeypatch.delenv('WAYLAND_DISPLAY', raising=False)
    monkeypatch.setattr('justeat_mcp.browser.sys.platform', 'linux')
    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 3)
    monkeypatch.setattr(subprocess, 'run', fail)
    env = browser_environment()
    assert not env.get('DISPLAY') and not env.get('WAYLAND_DISPLAY')
