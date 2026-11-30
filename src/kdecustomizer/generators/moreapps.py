"""[apps] discord / spotify / obsidian / telegram: chat, music and notes apps in the palette (colors from
apps._editor_colors, the same roles as the editors and VS Code).

- Discord: one CSS theme (BetterDiscord meta header, Discord's CSS variables) copied into the themes folder of
  Vesktop, Vencord and BetterDiscord, whichever exist; Vencord/Vesktop's settings.json gets it in enabledThemes.
- Spotify: a Spicetify theme `KDECustomizer` (color.ini with one scheme per theme + user.css); with the `spicetify`
  command, `spicetify config current_theme … color_scheme …` + `spicetify apply`.
- Obsidian: a CSS snippet in every vault listed in obsidian.json, turned on in the vault's appearance.json.
- Telegram Desktop: a `.tdesktop-theme` (a zip with colors.tdesktop-theme) saved to $DATA/kde-customizer/; Telegram
  only applies a theme file you open, so install.sh says where it is.
JSON files are edited with `python3` (when it's there; else install.sh says where to switch it on).
"""
from __future__ import annotations

import io
import shlex
import zipfile

from ..spec import Theme
from .apps import _editor_colors

DISCORD_FILE = "kde-customizer.theme.css"
SPICETIFY = "KDECustomizer"
OBSIDIAN_FILE = "kde-customizer.css"


def discord(theme: Theme) -> str:
    c = _editor_colors(theme)
    v = {
        "--background-primary": c["bg"], "--background-secondary": c["surface"],
        "--background-secondary-alt": c["header"], "--background-tertiary": c["header"],
        "--background-floating": c["surface"], "--background-accent": c["accent"],
        "--background-modifier-hover": c["line"], "--background-modifier-active": c["selection"],
        "--background-modifier-selected": c["selection"], "--background-modifier-accent": c["border"],
        "--channeltextarea-background": c["surface"], "--modal-background": c["surface"],
        "--bg-base-primary": c["bg"], "--bg-base-secondary": c["surface"], "--bg-base-tertiary": c["header"],
        "--bg-surface-raised": c["surface"], "--bg-surface-overlay": c["surface"],
        "--chat-background-default": c["bg"], "--input-background": c["surface"],
        "--text-normal": c["fg"], "--text-default": c["fg"], "--text-muted": c["dim"],
        "--header-primary": c["header_fg"], "--header-secondary": c["dim"], "--text-link": c["link"],
        "--interactive-normal": c["dim"], "--interactive-hover": c["fg"], "--interactive-active": c["fg"],
        "--channels-default": c["dim"], "--brand-500": c["accent"], "--brand-560": c["accent"],
        "--brand-experiment": c["accent"], "--button-filled-brand-background": c["accent"],
        "--button-filled-brand-text": c["on_accent"], "--status-positive": c["positive"],
        "--status-warning": c["neutral"], "--status-danger": c["negative"], "--scrollbar-thin-thumb": c["border"],
        "--scrollbar-auto-thumb": c["border"], "--scrollbar-auto-track": c["surface"],
    }
    body = "\n".join(f"  {k}: {val} !important;" for k, val in v.items())
    return (f"/**\n * @name {theme.name} (KDE Customizer)\n * @description {theme.name} colors, made by KDE "
            f"Customizer to match the desktop\n * @author {theme.author or 'kde-customizer'}\n * @version "
            f"{theme.version or '1.0'}\n */\n:root, .theme-dark, .theme-light, .visual-refresh {{\n{body}\n}}\n")


def spicetify(theme: Theme) -> tuple[str, str]:
    """(color.ini section for this theme, user.css)."""
    c = _editor_colors(theme)
    keys = {"text": c["fg"], "subtext": c["dim"], "main": c["bg"], "main-elevated": c["surface"],
            "highlight": c["line"], "highlight-elevated": c["selection"], "sidebar": c["header"],
            "player": c["header"], "card": c["surface"], "shadow": "000000", "selected-row": c["fg"],
            "button": c["accent"], "button-active": c["accent"], "button-disabled": c["dim"], "tab-active": c["line"],
            "notification": c["accent"], "notification-error": c["negative"], "misc": c["border"]}
    ini = f"[{theme.slug}]\n" + "".join(f"{k:<20} = {val.lstrip('#')}\n" for k, val in keys.items())
    return ini, "/* KDE Customizer: colors only (color.ini) */\n"


def obsidian(theme: Theme) -> str:
    c = _editor_colors(theme)
    v = {"--background-primary": c["bg"], "--background-primary-alt": c["surface"],
         "--background-secondary": c["surface"], "--background-secondary-alt": c["header"],
         "--background-modifier-border": c["border"], "--background-modifier-hover": c["line"],
         "--text-normal": c["fg"], "--text-muted": c["dim"], "--text-faint": c["dim"], "--text-accent": c["accent"],
         "--text-on-accent": c["on_accent"], "--interactive-accent": c["accent"],
         "--interactive-accent-hover": c["accent"], "--text-selection": c["selection"], "--link-color": c["link"],
         "--h1-color": c["header_fg"], "--color-accent": c["accent"], "--titlebar-background": c["header"],
         "--tab-background-active": c["bg"], "--code-background": c["surface"], "--text-error": c["negative"],
         "--text-success": c["positive"], "--text-warning": c["neutral"]}
    body = "\n".join(f"  {k}: {val};" for k, val in v.items())
    return f"/* {theme.name} — KDE Customizer */\n.theme-dark, .theme-light {{\n{body}\n}}\n"


def telegram(theme: Theme) -> bytes:
    """A .tdesktop-theme: a zip with colors.tdesktop-theme (keys not listed keep Telegram's defaults)."""
    c = _editor_colors(theme)
    k = {"windowBg": c["bg"], "windowFg": c["fg"], "windowBgOver": c["line"], "windowBgRipple": c["selection"],
         "windowFgOver": c["fg"], "windowSubTextFg": c["dim"], "windowBoldFg": c["header_fg"],
         "windowBgActive": c["accent"], "windowFgActive": c["on_accent"], "windowActiveTextFg": c["accent"],
         "windowShadowFg": "#000000", "shadowFg": "#00000040", "activeButtonBg": c["accent"],
         "activeButtonFg": c["on_accent"], "lightButtonFg": c["accent"], "menuBg": c["surface"],
         "menuBgOver": c["line"], "titleBg": c["header"], "titleFg": c["header_fg"], "titleBgActive": c["header"],
         "titleFgActive": c["header_fg"], "dialogsBg": c["surface"], "dialogsNameFg": c["fg"],
         "dialogsTextFg": c["dim"], "dialogsBgOver": c["line"], "dialogsBgActive": c["accent"],
         "dialogsNameFgActive": c["on_accent"], "dialogsTextFgActive": c["on_accent"], "historyTextInFg": c["fg"],
         "historyTextOutFg": c["fg"], "msgInBg": c["surface"], "msgOutBg": c["selection"],
         "msgInBgSelected": c["line"], "msgOutBgSelected": c["selection"], "historyLinkInFg": c["link"],
         "historyLinkOutFg": c["link"], "msgServiceBg": c["surface"], "msgServiceFg": c["fg"],
         "historyComposeAreaBg": c["surface"], "historyComposeAreaFg": c["fg"], "historySendIconFg": c["accent"],
         "sideBarBg": c["header"], "sideBarBgActive": c["selection"], "sideBarTextFg": c["dim"],
         "sideBarIconFg": c["dim"], "scrollBg": "#00000000", "scrollBarBg": c["border"],
         "attentionButtonFg": c["negative"], "filterInputActiveBg": c["surface"], "filterInputInactiveBg": c["line"]}
    text = "".join(f"{key}: {val};\n" for key, val in k.items())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("colors.tdesktop-theme", text)
    return buf.getvalue()


HEROIC_FILE = "kde-customizer.css"       # the body class Heroic gives it: kde-customizer


def heroic(theme: Theme) -> str:
    """Heroic Games Launcher theme (Settings › Accessibility › custom themes; variables from its themes.scss)."""
    c = _editor_colors(theme)
    v = {"--background": c["surface"], "--background-darker": c["bg"], "--background-lighter": c["line"],
         "--body-background": c["bg"], "--current-background": c["bg"], "--input-background": c["surface"],
         "--modal-background": c["surface"], "--modal-border": c["border"], "--navbar-background": c["header"],
         "--search-bar-background": c["surface"], "--search-bar-border": c["border"], "--icons-background": c["surface"],
         "--text-default": c["fg"], "--text-secondary": c["dim"], "--text-tertiary": c["on_accent"],
         "--text-quartenary": c["dim"], "--text-hover": c["accent"], "--accent": c["accent"],
         "--accent-overlay": c["accent"], "--brand-primary": c["accent"], "--primary-button": c["accent"],
         "--button-stroke": c["accent"], "--play-button": c["accent"], "--success-button": c["positive"],
         "--tertiary-button": c["neutral"], "--cancel-button": c["negative"], "--status-success": c["positive"],
         "--status-warning": c["neutral"], "--status-danger": c["negative"], "--disabled-button": c["border"],
         "--action-icon": c["dim"], "--action-icon-hover": c["fg"]}
    body = "\n".join(f"  {k}: {val};" for k, val in v.items())
    return f"/* {theme.name} — KDE Customizer (select “kde-customizer” as Heroic's theme) */\n" \
           f"body.kde-customizer {{\n{body}\n}}\n"


def files(theme: Theme) -> dict[str, str | bytes]:
    """apps/<path> -> contents for the enabled apps."""
    a, out = theme.apps, {}
    if a.heroic:
        out[f"heroic/{HEROIC_FILE}"] = heroic(theme)
    if a.discord:
        out[f"discord/{DISCORD_FILE}"] = discord(theme)
    if a.spotify:
        ini, css = spicetify(theme)
        out["spicetify/color.ini"], out["spicetify/user.css"] = ini, css
    if a.obsidian:
        out[f"obsidian/{OBSIDIAN_FILE}"] = obsidian(theme)
    if a.telegram:
        out[f"telegram/{theme.slug}.tdesktop-theme"] = telegram(theme)
    return out


# --- install.sh ----------------------------------------------------------------------------------------------------

_ENABLE_VENCORD = r"""
import json, sys
p, name = sys.argv[1], sys.argv[2]
d = json.load(open(p))
themes = [t for t in d.get("enabledThemes", []) if not t.startswith("kde-customizer")]
d["enabledThemes"] = themes + [name]
json.dump(d, open(p, "w"), indent=4)
"""
_OBSIDIAN = r"""
import json, os, sys
cfg, name = sys.argv[1], sys.argv[2]
for v in json.load(open(cfg)).get("vaults", {}).values():
    obs = os.path.join(v.get("path", ""), ".obsidian")
    if not os.path.isdir(obs):
        continue
    os.makedirs(os.path.join(obs, "snippets"), exist_ok=True)
    print(os.path.join(obs, "snippets"))
    ap = os.path.join(obs, "appearance.json")
    d = json.load(open(ap)) if os.path.isfile(ap) else {}
    snips = [s for s in d.get("enabledCssSnippets", []) if s != name]
    d["enabledCssSnippets"] = snips + [name]
    json.dump(d, open(ap, "w"), indent=2)
"""


def lines(theme: Theme) -> list[str]:
    """install.sh steps for the enabled apps that are installed (each one quiet when its app isn't there)."""
    a, q, s = theme.apps, shlex.quote, []
    if a.discord:
        s += ['for D in "$CONF/vesktop" "$CONF/Vencord" "$CONF/BetterDiscord"; do',
              '  [[ -d "$D" ]] || continue',
              '  echo "==> Discord theme in ${D##*/}"', '  mkdir -p "$D/themes"',
              f'  cp "$DIR/apps/discord/{DISCORD_FILE}" "$D/themes/"',
              '  if [[ -f "$D/settings/settings.json" ]] && command -v python3 >/dev/null 2>&1; then',
              f"    python3 -c {q(_ENABLE_VENCORD)} \"$D/settings/settings.json\" {DISCORD_FILE} 2>/dev/null "
              '|| echo "  turn it on in Settings › Themes"',
              '  else echo "  turn it on in Settings › Themes"; fi',
              "done"]
    if a.spotify:
        s += ['SP="$CONF/spicetify"',
              'if command -v spicetify >/dev/null 2>&1 || [[ -d "$SP" ]]; then',
              '  echo "==> Spotify (Spicetify)"', f'  mkdir -p "$SP/Themes/{SPICETIFY}"',
              f'  cp "$DIR/apps/spicetify/color.ini" "$DIR/apps/spicetify/user.css" "$SP/Themes/{SPICETIFY}/"',
              "  if command -v spicetify >/dev/null 2>&1; then",
              f"    spicetify config current_theme {SPICETIFY} color_scheme {q(theme.slug)} >/dev/null 2>&1 "
              '&& spicetify apply -q >/dev/null 2>&1 || echo "  run: spicetify apply"',
              "  fi", "fi"]
    if a.obsidian:
        s += ['OB="$CONF/obsidian/obsidian.json"',
              'if [[ -f "$OB" ]] && command -v python3 >/dev/null 2>&1; then',
              '  echo "==> Obsidian (a CSS snippet in each vault)"',
              f'  python3 -c {q(_OBSIDIAN)} "$OB" kde-customizer 2>/dev/null | while IFS= read -r SN; do',
              f'    cp "$DIR/apps/obsidian/{OBSIDIAN_FILE}" "$SN/"',
              "  done", "fi"]
    if a.heroic:
        s += ['HER=""',
              'for H in "$CONF/heroic" "$HOME/.var/app/com.heroicgameslauncher.hgl/config/heroic"; do '
              '[[ -d "$H" ]] && HER="$H"; done',
              'if [[ -n "$HER" ]]; then',
              '  echo "==> Heroic Games Launcher"', '  HT="$DATA/kde-customizer/heroic-themes"', '  mkdir -p "$HT"',
              f'  cp "$DIR/apps/heroic/{HEROIC_FILE}" "$HT/"',
              '  OWN="$(command -v python3 >/dev/null && python3 -c \'import json,sys; '
              'print(json.load(open(sys.argv[1])).get("defaultSettings", {}).get("customThemesPath") or "")\' '
              '"$HER/config.json" 2>/dev/null)"',
              f'  if [[ -n "$OWN" && -d "$OWN" ]]; then cp "$DIR/apps/heroic/{HEROIC_FILE}" "$OWN/"; '
              'echo "  pick kde-customizer in Settings › Accessibility › Theme";',
              '  else echo "  in Heroic: Settings › Accessibility › custom themes folder = $HT, then pick kde-customizer";'
              ' fi', "fi"]
    if a.telegram:
        name = f"{theme.slug}.tdesktop-theme"
        s += ['if command -v telegram-desktop >/dev/null 2>&1 || command -v Telegram >/dev/null 2>&1 '
              '|| [[ -d "$DATA/TelegramDesktop" ]] || flatpak info org.telegram.desktop >/dev/null 2>&1; then',
              '  echo "==> Telegram"', '  mkdir -p "$DATA/kde-customizer"',
              f'  cp "$DIR/apps/telegram/{name}" "$DATA/kde-customizer/"',
              f'  echo "  open $DATA/kde-customizer/{name} in Telegram (send it to Saved Messages and tap it) '
              'to use it"', "fi"]
    return s
