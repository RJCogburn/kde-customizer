"""[tiling]: KWin's custom tile layout for each monitor (Meta+T edits it; drag a window with Shift to snap it into a
tile). `monitor_1..4` = column widths in percent, e.g. "25,50,25" (a wide center for an ultrawide/large screen) or
"50,50"; "" leaves that monitor's layout alone. Monitors are in Plasma's order (workspace.screenOrder, like
[[panels]] monitor).

KWin stores layouts per output UUID and virtual desktop in kwinrc, and output UUIDs change with ports, so instead of
writing kwinrc install.sh runs a one-off KWin script (`script()`): for every virtual desktop (visited in turn, then
the current one again) it rebuilds each chosen monitor's root tile with that many columns and sets their widths;
KWin saves it itself. Checked in a nested kwin_wayland --virtual.
"""
from __future__ import annotations

import json
import shlex

from ..spec import Theme

ID = "kdectiling"


def columns(text: str) -> list[float]:
    """"25,50,25" -> [0.25, 0.5, 0.25] (scaled to add up to 1); "" -> []."""
    parts = [float(p) for p in text.replace("%", "").replace(" ", "").split(",") if p]
    total = sum(parts)
    return [p / total for p in parts] if parts and total > 0 else []


def layouts(theme: Theme) -> list[list[float]]:
    t = theme.tiling
    return [columns(getattr(t, f"monitor_{n}")) for n in (1, 2, 3, 4)]


SCRIPT = r"""// kde-customizer: tile layouts per monitor (one-off script, run by install.sh)
const LAYOUTS = @LAYOUTS@;      // per monitor (Plasma order): column widths, [] = leave as is
const PADDING = @PADDING@;

function build(root, widths) {
    while (root.tiles.length) root.tiles[root.tiles.length - 1].remove();
    if (widths.length < 2) return;
    root.split(1);                                   // two columns
    while (root.tiles.length < widths.length) root.tiles[root.tiles.length - 1].split(1);
    let x = 0;
    for (let i = 0; i < root.tiles.length; i++) {
        const g = root.tiles[i].relativeGeometry;
        root.tiles[i].relativeGeometry = {x: x, y: g.y, width: widths[i], height: g.height};
        x += widths[i];
    }
    root.padding = PADDING;
}

const order = workspace.screenOrder || workspace.screens;
const here = workspace.currentDesktop;
workspace.desktops.forEach(function (d) {
    workspace.currentDesktop = d;
    for (let i = 0; i < order.length && i < LAYOUTS.length; i++) {
        if (LAYOUTS[i].length) build(workspace.tilingForScreen(order[i]).rootTile, LAYOUTS[i]);
    }
});
workspace.currentDesktop = here;
console.info("kdectiling: layouts set");
"""


def script(theme: Theme) -> str:
    return (SCRIPT.replace("@LAYOUTS@", json.dumps([[round(w, 4) for w in lay] for lay in layouts(theme)]))
            .replace("@PADDING@", str(int(theme.tiling.padding))))


def lines(theme: Theme) -> list[str]:
    """install.sh: load the script into the running KWin once, run it, unload it."""
    if not theme.tiling.generate or not any(layouts(theme)):
        return []
    q = shlex.quote
    k = "qdbus6 org.kde.KWin /Scripting org.kde.kwin.Scripting"
    return ['echo "==> window tiling layouts"',
            'TS="$(mktemp --suffix=.js)"', f"printf '%s\\n' {q(script(theme))} > \"$TS\"",
            f'{k}.unloadScript {ID} >/dev/null 2>&1 || true',
            f'TID="$({k}.loadScript "$TS" {ID} 2>/dev/null)"',
            'if [[ "$TID" =~ ^[0-9]+$ ]]; then',
            '  qdbus6 org.kde.KWin "/Scripting/Script$TID" org.kde.kwin.Script.run >/dev/null 2>&1 || true',
            '  sleep 1',
            f'  {k}.unloadScript {ID} >/dev/null 2>&1 || true',
            "else",
            '  echo "  KWin is not running: open System Settings › Window Management › Tiling (or Meta+T)"',
            "fi", 'rm -f "$TS"']
