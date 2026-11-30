"""[apps] starship / fastfetch: the shell prompt and the system-info screen in the palette (installed with the
terminals, `--no-terminals` skips them).

- Starship: a palette `kde_customizer` in ~/.config/starship.toml that also overrides the standard color names
  (black, red, green… = the theme's terminal colors), so prompts written with those names follow the theme;
  `palette = "kde_customizer"` is set at the top level. The rest of the file is the user's and stays as it is
  (a new file has only the palette).
- fastfetch: its config.jsonc is written only when there is none or it's ours (marked); keys and title in the
  accent, the logo in the accent and the terminal's blue.
Both files are kept by restore points (restore.FILES).
"""
from __future__ import annotations

import json
import shlex

from ..color import to_hex
from ..spec import Theme
from . import konsole

PALETTE = "kde_customizer"
MARK = "// kde-customizer"
_NAMES = ["black", "red", "green", "yellow", "blue", "purple", "cyan", "white"]


def _ansi(theme: Theme) -> list[str]:
    a = konsole.ansi(theme)
    return [to_hex(a[f"Color{i}"]) for i in range(8)] + [to_hex(a[f"Color{i}Intense"]) for i in range(8)]


def starship_palette(theme: Theme) -> str:
    c = _ansi(theme)
    p = theme.palette.resolved()
    rows = [f'{n} = "{c[i]}"' for i, n in enumerate(_NAMES)]
    rows += [f'bright-{n} = "{c[8 + i]}"' for i, n in enumerate(_NAMES)]
    rows += [f'accent = "{p.accent}"', f'foreground = "{p.foreground}"', f'background = "{p.background}"']
    return f"[palettes.{PALETTE}]\n" + "\n".join(rows) + "\n"


def fastfetch(theme: Theme) -> str:
    p = theme.palette.resolved()
    cfg = {"$schema": "https://github.com/fastfetch-cli/fastfetch/raw/dev/doc/json_schema.json",
           "logo": {"color": {"1": p.accent, "2": _ansi(theme)[4]}},
           "display": {"color": {"keys": p.accent, "title": p.accent, "separator": p.foreground},
                       "separator": "  "}}
    return f"{MARK} (rewritten when a theme is applied; delete this line to keep your own changes)\n" + \
        json.dumps(cfg, indent=2) + "\n"


def files(theme: Theme) -> dict[str, str]:
    out = {}
    if theme.apps.starship:
        out["starship/palette.toml"] = starship_palette(theme)
    if theme.apps.fastfetch:
        out["fastfetch/config.jsonc"] = fastfetch(theme)
    return out


_STARSHIP_PY = r"""
import re, sys
path, table, name = sys.argv[1], open(sys.argv[2]).read(), sys.argv[3]
try:
    text = open(path).read()
except FileNotFoundError:
    text = ""
# drop our old table (up to the next table header), then put `palette = ` at the top level
text = re.sub(r"(?ms)^\[palettes\." + re.escape(name) + r"\][^\[]*", "", text)
lines = text.splitlines()
first_table = next((i for i, l in enumerate(lines) if re.match(r"\s*\[", l)), len(lines))
top = [l for l in lines[:first_table] if not re.match(r"\s*palette\s*=", l)]
out = top + ['palette = "' + name + '"'] + lines[first_table:]
open(path, "w").write("\n".join(out).rstrip("\n") + "\n\n" + table)
"""


def lines(theme: Theme) -> list[str]:
    s: list[str] = []
    q = shlex.quote
    if theme.apps.starship:
        s += ['if command -v starship >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1; then',
              '  echo "==> Starship prompt"', '  mkdir -p "$CONF"',
              f'  python3 -c {q(_STARSHIP_PY)} "${{STARSHIP_CONFIG:-$CONF/starship.toml}}" '
              f'"$DIR/apps/starship/palette.toml" {PALETTE}',
              "fi"]
    if theme.apps.fastfetch:
        s += ['FF="$CONF/fastfetch/config.jsonc"',
              'if command -v fastfetch >/dev/null 2>&1; then',
              f'  if [[ ! -f "$FF" ]] || head -n1 "$FF" | grep -q {q(MARK)}; then',
              '    echo "==> fastfetch"', '    mkdir -p "$CONF/fastfetch"', '    cp "$DIR/apps/fastfetch/config.jsonc" "$FF"',
              "  else",
              '    echo "==> fastfetch: your own config.jsonc is left as it is"',
              "  fi", "fi"]
    return s
