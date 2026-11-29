"""AI layer without a real provider: parsing, checks, and generate() against a local fake OpenAI server."""
import json
import os
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from kdecustomizer import ai, spec

GOOD = """Here you go:
```toml
name = "Forest"
id = "org.kdecustomizer.forest"
wallpaper = "/somewhere/else.png"
author = "Guessed Name"

[palette]
background = "#102018"
surface = "#18302a"
foreground = "#e8f0e8"
accent = "#4caf50"
```
A calm green theme."""

LOW_CONTRAST = GOOD.replace('foreground = "#e8f0e8"', 'foreground = "#203028"')


def test_parse_reply_takes_the_toml_and_keeps_users_fields():
    current = spec.Theme(wallpaper="/my/wall.png", author="Me")
    t = ai.parse_reply(GOOD, current)
    assert t.name == "Forest" and t.palette.accent == "#4caf50"
    assert t.wallpaper == "/my/wall.png" and t.author == "Me"


@pytest.mark.parametrize("bad", ["no toml here = = =", "```toml\n[palette]\naccent = \"#zzzzzz\"\n```",
                                 "```toml\nbogus_key = 1\n```"])
def test_parse_reply_rejects(bad):
    with pytest.raises(ValueError):
        ai.parse_reply(bad)


def test_check_flags_contrast_and_missing_themes():
    t = ai.parse_reply(LOW_CONTRAST)
    t.icons = "NotInstalled"
    problems = ai.check(t, {"icons": ["breeze", "Papirus"], "cursors": [], "plasma_style": [], "widget_style": []})
    assert any("foreground on background" in p for p in problems)
    assert any("NotInstalled" in p for p in problems)
    assert ai.check(ai.parse_reply(GOOD), {}) == []


def test_reference_guide_mentions_every_section():
    guide = ai.reference({"icons": ["breeze"], "cursors": [], "plasma_style": [], "widget_style": []})
    for section in ("[palette]", "[plasma]", "[iconset]", "[cursorset]", "[widgets]", "[decoration]",
                    "[splash_screen]", "[login_screen]", "[fonts]", "[[panels]]"):
        assert section in guide, section


class FakeOpenAI(BaseHTTPRequestHandler):
    replies: list[str] = []
    requests: list[dict] = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOpenAI.requests.append(body)
        reply = FakeOpenAI.replies.pop(0)
        data = json.dumps({"choices": [{"message": {"content": reply}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


@pytest.fixture
def fake_server():
    srv = HTTPServer(("127.0.0.1", 0), FakeOpenAI)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    FakeOpenAI.requests = []
    yield f"http://127.0.0.1:{srv.server_port}/v1"
    srv.shutdown()


def test_generate_fixes_problems_in_a_second_round(fake_server):
    FakeOpenAI.replies = ["not a theme at all ```toml\n= broken\n```", GOOD]
    prov = ai.Provider("Fake", "openai", fake_server, model="fake-model")
    theme, note, problems = ai.generate("a calm forest theme", None, prov, use_wallpaper=False)
    assert theme.name == "Forest"
    assert len(FakeOpenAI.requests) == 2
    second = FakeOpenAI.requests[1]["messages"]
    assert second[-1]["role"] == "user" and "Fix these problems" in second[-1]["content"]
    assert FakeOpenAI.requests[0]["model"] == "fake-model"


def test_generate_reports_unreachable_provider():
    prov = ai.Provider("Nowhere", "openai", "http://127.0.0.1:9/v1", model="m")
    with pytest.raises(ai.AIError, match="could not connect"):
        ai.generate("x", None, prov, use_wallpaper=False)


# --- any AI: command-line agents, any server, detection, the shared settings -----------------------------------

def _agent(tmp_path, monkeypatch, name, body):
    """A fake command-line AI on PATH (ahead of the test guards)."""
    bin_ = tmp_path / "agents"
    bin_.mkdir(exist_ok=True)
    (bin_ / name).write_text("#!/bin/sh\n" + body)
    (bin_ / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    return bin_


def test_agent_on_stdin_gets_the_guide_and_model_flag(tmp_path, monkeypatch):
    log = tmp_path / "log"
    (tmp_path / "reply.md").write_text("Here you go:\n" + GOOD)
    _agent(tmp_path, monkeypatch, "codex", f'echo "$@" > {log}\ncat > {log}.in\npwd > {log}.cwd\n'
                                           f'printf "\\033[1m"; cat {tmp_path / "reply.md"}\n')
    prov, _ = ai.provider("codex", {"providers": {"codex": {"model": "gpt-9"}}})
    theme, _, _ = ai.generate("a calm forest", None, prov, use_wallpaper=False)
    assert theme.name == "Forest"
    args = log.read_text().split()
    assert args[-3:] == ["-m", "gpt-9", "-"]                      # model flag before the stdin marker
    sent = Path(f"{log}.in").read_text()
    assert "KDE Plasma 6 desktop themes" in sent and "a calm forest" in sent     # the spec guide + the request
    assert not Path(Path(f"{log}.cwd").read_text().strip()).exists()   # ran in a temp folder, cleaned up


def test_agent_with_prompt_argument_and_long_prompts(tmp_path, monkeypatch):
    log = tmp_path / "log"
    (tmp_path / "reply.md").write_text(GOOD)
    _agent(tmp_path, monkeypatch, "my-ai", f'printf "%s" "$2" > {log}\n[ -f prompt.md ] && cp prompt.md {log}.file\n'
                                           f'cat {tmp_path / "reply.md"}\n')
    prov = ai.Provider("Mine", "agent", command="my-ai --print {prompt}")
    ai.generate("forest", None, prov, use_wallpaper=False)
    assert "forest" in log.read_text() and not Path(f"{log}.file").exists()
    monkeypatch.setattr(ai, "_ARG_MAX", 100)                        # too long for one argument: written to a file
    ai.generate("forest", None, prov, use_wallpaper=False)
    assert "prompt.md" in log.read_text() and "forest" in Path(f"{log}.file").read_text()


def test_agent_errors_are_plain(tmp_path, monkeypatch):
    with pytest.raises(ai.AIError, match="isn't installed.*npm install -g @openai/codex"):
        ai.call_provider(replace(ai.PRESETS["codex"], command="no-such-codex exec -"), "s", [{"role": "user",
                                                                                              "content": "x"}])
    _agent(tmp_path, monkeypatch, "sad-ai", 'echo "not logged in" >&2\nexit 3\n')
    with pytest.raises(ai.AIError, match="not logged in.*signed in"):
        ai.call_provider(ai.Provider("Sad", "agent", command="sad-ai"), "s", [{"role": "user", "content": "x"}])
    with pytest.raises(ai.AIError, match="enter the command"):
        ai.call_provider(ai.PRESETS["agent"], "s", [{"role": "user", "content": "x"}])


def test_any_openai_compatible_server_and_model_list(fake_server):
    with pytest.raises(ai.AIError, match="API URL"):
        ai.call_provider(ai.PRESETS["custom"], "s", [{"role": "user", "content": "x"}])
    FakeOpenAI.replies = [GOOD]
    prov, _ = ai.provider("custom", {"providers": {"custom": {"base_url": fake_server, "model": "m"}}})
    theme, _, _ = ai.generate("forest", None, prov, use_wallpaper=False)
    assert theme.name == "Forest" and FakeOpenAI.requests[-1]["model"] == "m"
    assert ai.list_models(ai.Provider("x", "openai", "http://127.0.0.1:9/v1"), timeout=0.5) == []


def test_detect_and_recommend(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")                    # no agents, no guards
    for env in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(env, raising=False)
    s = {"providers": {k: {"base_url": "http://127.0.0.1:9/v1"} for k in ("ollama", "lmstudio", "llamacpp")}}
    found = ai.detect(s, probe_timeout=0.2)
    if not any(found[k][0] for k in ("claude-code", "codex", "gemini-cli", "copilot", "opencode")):
        assert ai.recommended(found) is None
    assert found["ollama"] == (False, "not running")
    assert found["agent"] == (False, "enter its command")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    _agent(tmp_path, monkeypatch, "gemini", "exit 0\n")
    found = ai.detect(s, probe_timeout=0.2)
    assert found["gemini"] == (True, "API key in $GEMINI_API_KEY") and found["gemini-cli"][0]
    assert ai.recommended(found) in ("claude-code", "codex", "gemini-cli")   # a signed-in agent beats a key


def test_settings_are_private_and_shared_with_the_cli(capsys):
    assert not ai.configured()
    from kdecustomizer import cli
    assert cli.main(["ai-setup", "--use", "ollama", "--model", "qwen3", "--api-key", "secret"]) == 0
    assert ai.configured() and (ai.settings_path().stat().st_mode & 0o777) == 0o600
    prov, key = ai.provider()
    assert (prov.name, prov.model, prov.base_url, key) == ("Ollama (local)", "qwen3", "http://localhost:11434/v1",
                                                            "secret")
    capsys.readouterr()
    assert cli.main(["ai-setup"]) == 0
    out = capsys.readouterr().out
    assert "* ollama" in out and "codex" in out and "chosen: ollama" in out


def test_cli_ai_uses_the_saved_choice(tmp_path, monkeypatch, fake_server):
    from kdecustomizer import cli
    FakeOpenAI.replies = [GOOD]
    ai.save_settings({"provider": "custom", "providers": {"custom": {"base_url": fake_server, "model": "saved"}}})
    out = tmp_path / "t.toml"
    assert cli.main(["ai", "a forest", "-o", str(out), "--no-wallpaper"]) == 0
    assert FakeOpenAI.requests[-1]["model"] == "saved" and "Forest" in out.read_text()
