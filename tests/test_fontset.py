"""Fonts that travel with a theme: which families, fetching from a (fake) Google Fonts listing with a cache and a
"not there" memory, bundling, and the install step that only installs missing families."""
import json
import os
import subprocess
import threading
import http.server

import pytest

from kdecustomizer import build, fontset, spec


def test_families_and_folders():
    t = spec.Theme(name="F")
    t.fonts.general, t.fonts.fixed, t.fonts.menu = "Inter,10", "JetBrains Mono,10", "Inter,9"
    assert fontset.families(t) == ["Inter", "JetBrains Mono"]
    assert fontset.folder_name("JetBrains Mono") == "jetbrainsmono"


@pytest.fixture
def google(tmp_path):
    hits = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            base = f"http://127.0.0.1:{srv.server_port}"
            if self.path == "/ofl/inter":
                body = json.dumps([{"name": "Inter[wght].ttf", "download_url": f"{base}/f/inter.ttf"},
                                   {"name": "OFL.txt", "download_url": f"{base}/f/ofl"}]).encode()
            elif self.path.startswith("/f/"):
                body = b"FONTDATA"
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/{{lic}}/{{dir}}", hits
    srv.shutdown()


def test_fetch_cache_and_missing(google, monkeypatch):
    monkeypatch.delenv("KDEC_NO_FONT_DOWNLOAD")             # this one talks to the local fake only
    api, hits = google
    files = fontset.fetch("Inter", api=api)
    assert [f.name for f in files] == ["Inter[wght].ttf"] and files[0].read_bytes() == b"FONTDATA"
    n = len(hits)
    assert fontset.fetch("Inter", api=api) == files and len(hits) == n          # cached
    assert fontset.fetch("Not A Font", api=api) == []
    n = len(hits)
    assert fontset.fetch("Not A Font", api=api) == [] and len(hits) == n        # remembered as missing


def test_bundle_and_install_only_missing(tmp_path, monkeypatch):
    font = tmp_path / "Inter[wght].ttf"
    font.write_bytes(b"FONT")
    monkeypatch.setattr(fontset, "fetch", lambda fam, **k: [font] if fam == "Inter" else [])
    t = spec.Theme(name="F")
    t.fonts.general, t.fonts.fixed = "Inter,10", "Hack,10"                      # Hack: common, skipped
    out = build.build(t, tmp_path / "out")
    assert fontset.bundled(out) == {"Inter": "inter"} and (out / "fonts/inter/Inter[wght].ttf").is_file()
    sh = (out / "install.sh").read_text()
    assert "==> fonts" in sh
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, body in (("fc-match", 'echo "${FCM:-DejaVu Sans}"'), ("fc-cache", f'echo cache >> {tmp_path}/fc.log')):
        (bin_ / name).write_text(f"#!/bin/sh\n{body}\n")
        (bin_ / name).chmod(0o755)
    data = tmp_path / "data"
    script = "\n".join([f'DIR="{out}"', f'DATA="{data}"', *fontset.lines(fontset.bundled(out))])
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"}
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=env, check=True)
    assert "installed Inter" in r.stdout and (data / "fonts/kde-customizer/inter/Inter[wght].ttf").is_file()
    assert (tmp_path / "fc.log").read_text().strip() == "cache"
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env={**env, "FCM": "Inter"},
                       check=True)
    assert "installed" not in r.stdout                                          # already there: left alone


def test_bundle_off(tmp_path, monkeypatch):
    monkeypatch.setattr(fontset, "fetch", lambda fam, **k: pytest.fail("fetched"))
    t = spec.Theme(name="F")
    t.fonts.general, t.fonts.bundle = "Inter,10", False
    assert fontset.bundle(t, tmp_path) == {}


def test_most_used_styles_first():
    names = ["FiraSans-Black.ttf", "FiraSans-Thin.ttf", "FiraSans-BoldItalic.ttf", "FiraSans-Regular.ttf",
             "FiraSans-Italic.ttf", "FiraSans-Bold.ttf"]
    assert sorted(names, key=fontset._priority)[:4] == ["FiraSans-Regular.ttf", "FiraSans-Bold.ttf",
                                                        "FiraSans-Italic.ttf", "FiraSans-BoldItalic.ttf"]
    assert sorted(["Inter-Italic[wght].ttf", "Inter-Bold.ttf", "Inter[wght].ttf"], key=fontset._priority)[0] \
        .endswith("[wght].ttf")
