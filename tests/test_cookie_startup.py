import json
import os
import stat

from justeat_mcp import server


def test_startup_creates_private_cookie_template(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("JE_COOKIE_FILE", raising=False)
    monkeypatch.setattr(server.mcp, "run", lambda: None)

    server.main()

    path = tmp_path / ".secrets" / "cookies.json"
    assert json.loads(path.read_text()) == {
        "je-at": "", "je-rt": "", "je-auser": "", "activeAddress": "",
    }
    assert os.environ["JE_COOKIE_FILE"] == str(path)
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_startup_preserves_existing_configured_file(tmp_path, monkeypatch):
    path = tmp_path / "private" / "cookies.json"
    path.parent.mkdir()
    content = b'{"je-at": "existing"}\n'
    path.write_bytes(content)
    path.chmod(0o640)
    before = path.stat()
    monkeypatch.setenv("JE_COOKIE_FILE", str(path))
    monkeypatch.setattr(server.mcp, "run", lambda: None)

    server.main()

    after = path.stat()
    assert path.read_bytes() == content
    assert (after.st_mode, after.st_mtime_ns, after.st_ino) == (before.st_mode, before.st_mtime_ns, before.st_ino)
