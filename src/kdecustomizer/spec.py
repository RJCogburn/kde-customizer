"""Theme spec: the single source of truth a theme is built from (TOML on disk)."""
from __future__ import annotations

import copy

import re
import tomllib
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from . import color


@dataclass
class Palette:
    """The theme's colors; empty optional ones (link, visited…) are derived by resolved()."""

    background: str = "#1e1f29"
    surface: str = "#282a36"
    foreground: str = "#e6e6f0"
    accent: str = "#7c6cf0"
    positive: str = "#3fb950"
    neutral: str = "#d29922"
    negative: str = "#f85149"
    link: str = ""      # defaults to accent
    visited: str = ""   # defaults to a mix of accent + negative

    def resolved(self) -> "Palette":
        p = Palette(**asdict(self))
        p.link = p.link or p.accent
        p.visited = p.visited or color.to_hex(color.mix(p.accent, p.negative, 0.4))
        return p


@dataclass
class Panel:
    """One Plasma panel and its widgets (plugin ids, in order)."""

    location: str = "bottom"          # top | bottom | left | right
    monitor: int = 1                  # which monitor it's on: 1 = the first (Plasma's screen 0), 2 = the second…
    height: int = 44
    floating: bool = True
    alignment: str = "center"         # left | center | right
    length_mode: str = "fill"         # fill | fit
    widgets: list[str] = field(default_factory=lambda: [
        "org.kde.plasma.kickoff",
        "org.kde.plasma.icontasks",
        "org.kde.plasma.marginsseparator",
        "org.kde.plasma.systemtray",
        "org.kde.plasma.digitalclock",
        "org.kde.plasma.showdesktop",
    ])


@dataclass
class Decoration:
    """Window decoration: title bar buttons, and the generated Aurorae theme's shape."""

    library: str = "org.kde.breeze"   # installed decoration (ignored if generate)
    theme: str = "Breeze"
    buttons_left: str = "M"           # KWin button codes: M menu, S on-all-desktops, H help,
    buttons_right: str = "IAX"        # I minimize, A maximize, X close, F keep-above, B keep-below
    generate: bool = False            # build an Aurorae title bar from the palette; overrides library/theme
    radius: int = 8                   # top corner radius (px) of generated title bars
    title_height: int = 30            # title bar height (px)
    title_align: str = "center"       # left | center | right
    border: int = 2                   # side/bottom border (px); 0 = borderless
    button_style: str = "glyph"       # glyph (symbols, round hover) | dots (colored circles)

    TITLE_ALIGNS = ("left", "center", "right")
    BUTTON_STYLES = ("glyph", "dots")


@dataclass
class PlasmaStyle:
    """Generated Plasma style: blur, transparency, corner radius, outline."""

    generate: bool = False            # build a palette-matched Plasma style; overrides `plasma_style`
    blur: bool = True                 # blur + contrast behind translucent panels/popups
    adaptive_transparency: bool = True  # panels go opaque when a window is maximized
    radius: int = 6                   # corner radius (px) of floating panels, popups, tooltips, desktop widgets
    opacity: float = 0.85             # fill opacity of panels/popups (1.0 = solid); 0.85 = Breeze
    outline: bool = False             # thin edge in the text color around panels and popups

    BREEZE_SHAPE = (6, 0.85, False)   # Breeze's own SVGs already look like this

    @property
    def custom_shapes(self) -> bool:
        """True when the style needs its own SVGs instead of falling back to Breeze's."""
        return (self.radius, round(self.opacity, 3), self.outline) != self.BREEZE_SHAPE


@dataclass
class Widgets:
    generate: bool = False            # build a Kvantum app style from the palette (needs Kvantum installed;
                                      # without it, apps keep `widget_style`)
    radius: int = 4                   # corner radius (px) of buttons, fields, menus, tabs, check boxes


@dataclass
class SplashScreen:
    generate: bool = False            # build a splash screen in the palette; overrides `splash`
    background: str = "gradient"      # gradient | wallpaper (the theme's, dimmed) | solid
    text: str = ""                    # big text in the middle; "" = the theme name

    BACKGROUNDS = ("gradient", "wallpaper", "solid")


@dataclass
class CursorSet:
    generate: bool = False            # build a cursor theme in the palette; overrides `cursors`
    base: str = "breeze_cursors"      # installed cursor theme with SVG cursors to recolor and inherit from
    fill: str = "background"          # cursor body color: background | foreground | accent (outline contrasts)
    busy: str = "base"                # busy spinner (wait/progress): base (the base's, recolored) | ring | dots | pulse

    FILLS = ("background", "foreground", "accent")
    BUSY = ("base", "ring", "dots", "pulse")


@dataclass
class Apps:
    """Other terminals/editors in the theme; each only when that app is installed."""

    kitty: bool = True
    alacritty: bool = True            # comments out alacritty.toml's own [colors] tables (restored without this)
    wezterm: bool = True              # installs a color scheme; select it in wezterm.lua (config.color_scheme)
    ghostty: bool = True
    vscode: bool = True               # VS Code / VSCodium / Code-OSS extension; pick it in Color Theme
    firefox: bool = True              # Firefox / LibreWolf: userChrome.css import (restart the browser to see it)
    thunderbird: bool = True          # Thunderbird: userChrome.css import
    kate: bool = True                 # Kate / KWrite / KDevelop: editor color theme (KSyntaxHighlighting)
    neovim: bool = True               # Neovim: a colorscheme (pick it with :colorscheme <slug>)
    helix: bool = True                # Helix: a theme, set in config.toml
    jetbrains: bool = True            # JetBrains IDEs: an editor color scheme (pick it in Settings › Color Scheme)
    discord: bool = True              # Vesktop / Vencord / BetterDiscord: a CSS theme (turned on in Vencord/Vesktop)
    spotify: bool = True              # Spotify through Spicetify: a color scheme (spicetify apply)
    obsidian: bool = True             # Obsidian: a CSS snippet in each vault, turned on
    telegram: bool = True             # Telegram Desktop: a .tdesktop-theme file to open in Telegram
    heroic: bool = True               # Heroic Games Launcher: a custom theme (GTK launchers like Lutris follow KDE)
    starship: bool = True             # Starship prompt: a palette in starship.toml (also the standard color names)
    fastfetch: bool = True            # fastfetch: colors (only when it has no config of its own)


@dataclass
class LightDark:
    auto: bool = False                # also build the opposite (light/dark) version from this palette and let Plasma
                                      # switch between the two by time of day (Night Light's sunrise/sunset schedule)
    wallpaper: str = ""               # image shown while the opposite version is on ("" = the same wallpaper)


@dataclass
class BootSplash:
    generate: bool = False            # Plymouth boot splash in the palette (admin password + initramfs rebuild)
    background: str = "gradient"      # gradient | solid
    text: str = ""                    # big text in the middle; "" = the theme name

    BACKGROUNDS = ("gradient", "solid")


@dataclass
class BootMenu:
    generate: bool = False            # the boot loader's menu (Limine or GRUB) in the palette (admin password)
    background: str = "color"         # color | wallpaper (the theme's picture behind the menu)
    title: str = ""                   # menu title; "" = the theme name

    BACKGROUNDS = ("color", "wallpaper")


@dataclass
class Sounds:
    """System sounds: a sound theme synthesized in the theme's mood, your own sounds, or an installed theme."""

    generate: bool = False            # make a sound theme (login, notifications, warnings, devices, trash…)
    style: str = "auto"               # auto (from the palette) | soft | crisp | retro | ambient
    volume: float = 0.8               # loudness of the generated sounds, 0.1..1.0
    custom_dir: str = ""              # folder of your own sounds, <event>.wav|ogg|oga (relative to the spec); they win
    theme: str = ""                   # installed sound theme to use when generate is off ("" = leave as is)

    STYLES = ("auto", "soft", "crisp", "retro", "ambient")


@dataclass
class Animations:
    """Window animations (KWin). Off = KWin's effects are left as they are."""

    generate: bool = False            # set the animations below
    open_close: str = "pop"           # windows opening/closing: pop | slide | zoom | glitch (ours) | scale | glide |
                                      # fade (KWin's own)
    duration: int = 240               # ms, our open/close animation (times `length`)
    minimize: str = "squash"          # squash | magiclamp | none
    desktop_switch: str = "slide"     # slide | fade | none
    wobbly: bool = False              # wobbly windows while dragging
    length: float = 1.0               # every Plasma animation: 0 = none, 0.5 = twice as fast, 2 = twice as slow

    OURS = ("pop", "slide", "zoom", "glitch")
    KWIN = ("scale", "glide", "fade")
    MINIMIZE = ("squash", "magiclamp", "none")
    DESKTOP_SWITCH = ("slide", "fade", "none")


@dataclass
class LiveWallpaper:
    """An animated wallpaper drawn in the palette (a Plasma wallpaper plugin; follows light/dark switching)."""

    generate: bool = False            # replaces the image on the desktop (the image stays the fallback)
    style: str = "aurora"             # aurora | particles | grid | waves
    speed: float = 1.0                # 0.25..3: how fast it moves
    pause: bool = True                # stand still while a window is maximized or fullscreen (saves power)

    STYLES = ("aurora", "particles", "grid", "waves")


@dataclass
class LockScreen:
    """The screen locker: background, clock, media controls, when it locks."""

    generate: bool = False            # set the lock screen as below (off = leave it as it is)
    background: str = "wallpaper"     # wallpaper (the theme's) | animated (the [live_wallpaper]) | color
    clock: bool = True                # always show the clock
    media_controls: bool = True       # show what's playing, with controls
    timeout: int = 5                  # minutes idle before it locks; 0 = never by itself
    grace: int = 5                    # seconds after locking that unlock without the password
    on_resume: bool = True            # lock when waking from sleep

    BACKGROUNDS = ("wallpaper", "animated", "color")


@dataclass
class Gtk:
    generate: bool = True             # GTK 4 / libadwaita (GNOME) apps in the palette, via ~/.config/gtk-4.0
    flatpak: bool = False             # also let Flatpak apps read it (flatpak override --user, read-only)


@dataclass
class LoginScreen:
    generate: bool = False            # put the theme on the Plasma Login screen (asks for the admin password once)
    background: str = "wallpaper"     # wallpaper (the theme's) | color (palette background)
    clock: bool = True                # show the clock
    sddm_theme: str = "generated"     # with SDDM: generated (our own greeter theme) | breeze (Breeze, recolored)

    BACKGROUNDS = ("wallpaper", "color")
    SDDM_THEMES = ("generated", "breeze")


@dataclass
class IconSet:
    """Generated icon theme: base, signature icons, app icon restyling, your own icons."""

    generate: bool = False            # build an icon theme matched to the palette; overrides `icons`
    base: str = "Papirus-Dark"        # installed SVG icon theme to recolor and inherit from
    signature: str = "none"           # custom "signature" icons on top: none | svg (AI-drawn) | image (local image AI)
    style: str = ""                   # look of the signature icons, e.g. "brushed gold metal, dark glass"
    signature_dir: str = ""           # folder of generated signature icons (relative to the spec file)
    app_icons: str = "keep"           # keep | recolor (every app's own logo on a graphite plate + accent rim)
    custom_dir: str = ""              # folder of your own icons, <icon-name>.svg|png (relative to the spec); they win

    APP_ICONS = ("keep", "recolor")


@dataclass
class Fonts:
    general: str = ""                 # e.g. "Inter,10" — empty = leave as is
    fixed: str = ""
    small: str = ""
    toolbar: str = ""
    menu: str = ""
    window_title: str = ""
    bundle: bool = True               # ship Google Fonts families named here with the theme; installed where missing


@dataclass
class Lighting:
    """Keyboard and RGB lighting in the theme's color: a Dark Mount keyboard (darkmount) and anything OpenRGB drives."""

    generate: bool = False
    color: str = "accent"             # accent | custom
    custom: str = ""                  # #rrggbb when color = "custom"
    effect: str = "static"            # static | breathing | wave
    darkmount: bool = True            # be quiet! Dark Mount keyboard (the `darkmount` command)
    openrgb: bool = True              # OpenRGB devices (the `openrgb` command)
    COLORS = ("accent", "custom")
    EFFECTS = ("static", "breathing", "wave")


@dataclass
class DayWallpaper:
    """A picture for each time of day, faded into each other (empty = the theme's wallpaper)."""

    generate: bool = False
    dawn: str = ""
    day: str = ""
    dusk: str = ""
    night: str = ""
    dawn_at: str = "06:00"
    day_at: str = "09:00"
    dusk_at: str = "18:00"
    night_at: str = "21:00"
    SLOTS = ("dawn", "day", "dusk", "night")


@dataclass
class Tiling:
    """KWin's tile layout per monitor (Meta+T): column widths in percent, e.g. "25,50,25"; "" = leave it."""

    generate: bool = False
    monitor_1: str = ""
    monitor_2: str = ""
    monitor_3: str = ""
    monitor_4: str = ""
    padding: int = 4                  # gap between tiles (px)


@dataclass
class Terminals:
    """See-through terminals: Konsole, kitty, Ghostty and Alacritty (1.0 = solid, as before)."""

    opacity: float = 1.0              # 0.5..1 background opacity
    blur: bool = True                 # blur what's behind a see-through terminal (KWin's blur effect)


@dataclass
class DesktopWidgets:
    """Widgets on the desktop (with Replace panels), in a column on the first monitor; they take the Plasma style."""

    widgets: list[str] = field(default_factory=list)    # names from WIDGETS, e.g. ["clock", "cpu", "media"]
    side: str = "right"               # left | right
    WIDGETS = {"clock": ("org.kde.plasma.digitalclock", 300, 140), "analog-clock": ("org.kde.plasma.analogclock", 220, 220),
               "cpu": ("org.kde.plasma.systemmonitor.cpu", 300, 200),
               "memory": ("org.kde.plasma.systemmonitor.memory", 300, 200),
               "network": ("org.kde.plasma.systemmonitor.net", 300, 200),
               "media": ("org.kde.plasma.mediacontroller", 320, 180), "notes": ("org.kde.plasma.notes", 300, 260),
               "weather": ("org.kde.plasma.weather", 320, 220)}


@dataclass
class Screens:
    """Monitors after the first: their own wallpaper ("" = the theme's). Plasma crops each to fit its monitor."""

    wallpaper_2: str = ""
    wallpaper_3: str = ""
    wallpaper_4: str = ""

    def items(self) -> list[tuple[int, str]]:
        """(monitor number, image) for each monitor that has its own."""
        return [(n, w) for n in (2, 3, 4) if (w := getattr(self, f"wallpaper_{n}"))]


@dataclass
class Theme:
    """A whole theme = one spec file. Derived names (slug, *_name) are properties."""

    id: str = "org.kdecustomizer.untitled"
    name: str = "Untitled"
    author: str = ""
    description: str = ""
    version: str = "1.0"
    palette: Palette = field(default_factory=Palette)
    icons: str = "breeze"
    cursors: str = "breeze_cursors"   # installed cursor theme (ignored if cursorset.generate)
    cursorset: CursorSet = field(default_factory=CursorSet)
    widget_style: str = "Breeze"      # Qt style; with [widgets] generate, the fallback when Kvantum is missing
    plasma_style: str = "default"     # installed Plasma style to use (ignored if plasma.generate)
    plasma: PlasmaStyle = field(default_factory=PlasmaStyle)
    iconset: IconSet = field(default_factory=IconSet)
    widgets: Widgets = field(default_factory=Widgets)
    splash: str = "org.kde.Breeze"    # installed splash (ignored if splash_screen.generate)
    splash_screen: SplashScreen = field(default_factory=SplashScreen)
    login_screen: LoginScreen = field(default_factory=LoginScreen)
    lock_screen: LockScreen = field(default_factory=LockScreen)
    gtk: Gtk = field(default_factory=Gtk)
    boot_splash: BootSplash = field(default_factory=BootSplash)
    sounds: Sounds = field(default_factory=Sounds)
    animations: Animations = field(default_factory=Animations)
    live_wallpaper: LiveWallpaper = field(default_factory=LiveWallpaper)
    apps: Apps = field(default_factory=Apps)
    light_dark: LightDark = field(default_factory=LightDark)
    wallpaper: str = ""               # path to image; copied into the package
    screens: Screens = field(default_factory=Screens)    # other monitors' wallpapers
    lighting: Lighting = field(default_factory=Lighting)
    boot_menu: BootMenu = field(default_factory=BootMenu)
    day_wallpaper: DayWallpaper = field(default_factory=DayWallpaper)
    tiling: Tiling = field(default_factory=Tiling)
    terminals: Terminals = field(default_factory=Terminals)
    desktop_widgets: DesktopWidgets = field(default_factory=DesktopWidgets)
    decoration: Decoration = field(default_factory=Decoration)
    fonts: Fonts = field(default_factory=Fonts)
    panels: list[Panel] = field(default_factory=lambda: [Panel()])
    konsole: bool = True
    # Arbitrary config writes applied at install time: {file: {group: {key: value}}}
    # Nested groups use "/" — e.g. "Plugins" or "Effect-blur".
    tweaks: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)

    @property
    def dark(self) -> bool:
        return color.is_dark(self.palette.background)

    @property
    def slug(self) -> str:
        return re.sub(r"[^A-Za-z0-9]+", "", self.name.title()) or "Untitled"

    @property
    def plasma_style_name(self) -> str:
        """The Plasma style actually applied: our generated one, or the named installed one."""
        return self.slug if self.plasma.generate else self.plasma_style

    @property
    def decoration_name(self) -> str:
        """Folder name of the generated Aurorae theme."""
        return f"{self.slug}-Decoration"

    @property
    def decoration_kwin(self) -> tuple[str, str]:
        """(library, theme) as KWin's kwinrc [org.kde.kdecoration2] wants them."""
        if self.decoration.generate:
            return "org.kde.kwin.aurorae", f"__aurorae__svg__{self.decoration_name}"
        return self.decoration.library, self.decoration.theme

    @property
    def splash_name(self) -> str:
        """The splash actually used: our Look-and-Feel package's own, or the named installed one."""
        return self.id if self.splash_screen.generate else self.splash

    @property
    def sounds_name(self) -> str:
        """The sound theme actually used: our generated one, the named installed one, or "" (leave as is)."""
        return f"{self.slug}-Sounds" if self.sounds.generate else self.sounds.theme

    @property
    def kvantum_name(self) -> str:
        """Folder/theme name of the generated Kvantum theme."""
        return self.slug

    @property
    def cursors_name(self) -> str:
        """The cursor theme actually applied: our generated one, or the named installed one."""
        return f"{self.slug}-Cursors" if self.cursorset.generate else self.cursors

    @property
    def icons_name(self) -> str:
        """The icon theme actually applied: our generated one, or the named installed one."""
        return f"{self.slug}-Icons" if self.iconset.generate else self.icons


# Names the app gives themes it creates; saving one asks for a real name first.
PLACEHOLDER_NAMES = {"", "untitled", "new theme", "my desktop"}


def is_placeholder_name(name: str) -> bool:
    return name.strip().lower() in PLACEHOLDER_NAMES


def id_for(name: str) -> str:
    return "org.kdecustomizer." + (re.sub(r"[^a-z0-9]+", "", name.lower()) or "untitled")


def is_placeholder_id(theme_id: str) -> bool:
    return theme_id in {id_for(n) for n in PLACEHOLDER_NAMES} | {"org.kdecustomizer.untitled"}


def default_path(theme: "Theme") -> Path:
    """<themes folder>/<Name>/<slug>.toml — the theme's own folder."""
    from .system import themes_dir
    folder = re.sub(r'[/\\:*?"<>|]+', "-", theme.name.strip()).strip(" .-") or theme.slug
    return themes_dir() / folder / f"{theme.slug.lower()}.toml"


def _build(cls, data: dict[str, Any]):
    known = {f.name: f for f in fields(cls)}
    unknown = set(data) - set(known)
    if unknown:
        raise ValueError(f"unknown keys in [{cls.__name__.lower()}]: {', '.join(sorted(unknown))}")
    return cls(**data)


def from_dict(data: dict[str, Any]) -> Theme:
    """A Theme from parsed TOML: nested tables to dataclasses, unknown keys rejected, values checked."""
    data = dict(data)
    sub = {
        "palette": lambda d: _build(Palette, d),
        "decoration": lambda d: _build(Decoration, d),
        "fonts": lambda d: _build(Fonts, d),
        "plasma": lambda d: _build(PlasmaStyle, d),
        "iconset": lambda d: _build(IconSet, d),
        "cursorset": lambda d: _build(CursorSet, d),
        "widgets": lambda d: _build(Widgets, d),
        "splash_screen": lambda d: _build(SplashScreen, d),
        "login_screen": lambda d: _build(LoginScreen, d),
        "lock_screen": lambda d: _build(LockScreen, d),
        "gtk": lambda d: _build(Gtk, d),
        "boot_splash": lambda d: _build(BootSplash, d),
        "apps": lambda d: _build(Apps, d),
        "light_dark": lambda d: _build(LightDark, d),
        "sounds": lambda d: _build(Sounds, d),
        "animations": lambda d: _build(Animations, d),
        "live_wallpaper": lambda d: _build(LiveWallpaper, d),
        "screens": lambda d: _build(Screens, d),
        "lighting": lambda d: _build(Lighting, d),
        "boot_menu": lambda d: _build(BootMenu, d),
        "day_wallpaper": lambda d: _build(DayWallpaper, d),
        "tiling": lambda d: _build(Tiling, d),
        "terminals": lambda d: _build(Terminals, d),
        "desktop_widgets": lambda d: _build(DesktopWidgets, d),
        "panels": lambda lst: [_build(Panel, p) for p in lst],
    }
    for key, fn in sub.items():
        if key in data:
            data[key] = fn(data[key])
    theme = _build(Theme, data)
    p = theme.plasma
    if not 0 <= p.radius <= 32:
        raise ValueError(f"[plasma] radius must be 0..32, got {p.radius}")
    if not 0.3 <= p.opacity <= 1.0:
        raise ValueError(f"[plasma] opacity must be 0.3..1.0, got {p.opacity}")
    if theme.splash_screen.background not in SplashScreen.BACKGROUNDS:
        raise ValueError(f"[splash_screen] background must be one of {', '.join(SplashScreen.BACKGROUNDS)}")
    if theme.boot_splash.background not in BootSplash.BACKGROUNDS:
        raise ValueError(f"[boot_splash] background must be one of {', '.join(BootSplash.BACKGROUNDS)}")
    if theme.login_screen.background not in LoginScreen.BACKGROUNDS:
        raise ValueError(f"[login_screen] background must be one of {', '.join(LoginScreen.BACKGROUNDS)}")
    if theme.login_screen.sddm_theme not in LoginScreen.SDDM_THEMES:
        raise ValueError(f"[login_screen] sddm_theme must be one of {', '.join(LoginScreen.SDDM_THEMES)}")
    if theme.iconset.app_icons not in IconSet.APP_ICONS:
        raise ValueError(f"[iconset] app_icons must be one of {', '.join(IconSet.APP_ICONS)}")
    if theme.cursorset.busy not in CursorSet.BUSY:
        raise ValueError(f"[cursorset] busy must be one of {', '.join(CursorSet.BUSY)}")
    ls = theme.lock_screen
    if ls.background not in LockScreen.BACKGROUNDS:
        raise ValueError(f"[lock_screen] background must be one of {', '.join(LockScreen.BACKGROUNDS)}")
    if not 0 <= ls.timeout <= 600:
        raise ValueError(f"[lock_screen] timeout must be 0..600 minutes, got {ls.timeout}")
    if not 0 <= ls.grace <= 300:
        raise ValueError(f"[lock_screen] grace must be 0..300 seconds, got {ls.grace}")
    if theme.cursorset.fill not in CursorSet.FILLS:
        raise ValueError(f"[cursorset] fill must be one of {', '.join(CursorSet.FILLS)}")
    so = theme.sounds
    if so.style not in Sounds.STYLES:
        raise ValueError(f"[sounds] style must be one of {', '.join(Sounds.STYLES)}")
    if not 0.1 <= so.volume <= 1.0:
        raise ValueError(f"[sounds] volume must be 0.1..1.0, got {so.volume}")
    an = theme.animations
    if an.open_close not in an.OURS + an.KWIN:
        raise ValueError(f"[animations] open_close must be one of {', '.join(an.OURS + an.KWIN)}")
    if an.minimize not in an.MINIMIZE:
        raise ValueError(f"[animations] minimize must be one of {', '.join(an.MINIMIZE)}")
    if an.desktop_switch not in an.DESKTOP_SWITCH:
        raise ValueError(f"[animations] desktop_switch must be one of {', '.join(an.DESKTOP_SWITCH)}")
    if not 50 <= an.duration <= 1500:
        raise ValueError(f"[animations] duration must be 50..1500 ms, got {an.duration}")
    if not 0 <= an.length <= 4:
        raise ValueError(f"[animations] length must be 0..4, got {an.length}")
    for i, p in enumerate(theme.panels):
        if not 1 <= p.monitor <= 4:
            raise ValueError(f"panel {i + 1}: monitor must be 1..4, got {p.monitor}")
    for n in (1, 2, 3, 4):
        val = getattr(theme.tiling, f"monitor_{n}")
        if val and not re.fullmatch(r"\s*\d+(\.\d+)?%?(\s*,\s*\d+(\.\d+)?%?){1,7}\s*", val):
            raise ValueError(f'[tiling] monitor_{n} must be column widths like "25,50,25", got {val!r}')
    dwg = theme.desktop_widgets
    unknown = [w for w in dwg.widgets if w not in DesktopWidgets.WIDGETS]
    if unknown:
        raise ValueError(f"[desktop_widgets] unknown widgets {unknown}: use {', '.join(DesktopWidgets.WIDGETS)}")
    if dwg.side not in ("left", "right"):
        raise ValueError("[desktop_widgets] side must be left or right")
    if not 0.5 <= theme.terminals.opacity <= 1:
        raise ValueError(f"[terminals] opacity must be 0.5..1, got {theme.terminals.opacity}")
    if not 0 <= theme.tiling.padding <= 64:
        raise ValueError(f"[tiling] padding must be 0..64, got {theme.tiling.padding}")
    dw = theme.day_wallpaper
    for slot in DayWallpaper.SLOTS:
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", getattr(dw, f"{slot}_at")):
            raise ValueError(f"[day_wallpaper] {slot}_at must be HH:MM, got {getattr(dw, f'{slot}_at')!r}")
    if dw.generate and theme.live_wallpaper.generate:
        raise ValueError("[day_wallpaper] and [live_wallpaper] can't both be on (both replace the desktop picture)")
    if dw.generate and not (theme.wallpaper or any(getattr(dw, s) for s in DayWallpaper.SLOTS)):
        raise ValueError("[day_wallpaper] needs pictures (or the theme's wallpaper for empty times)")
    if theme.boot_menu.background not in BootMenu.BACKGROUNDS:
        raise ValueError(f"[boot_menu] background must be one of {', '.join(BootMenu.BACKGROUNDS)}")
    lt = theme.lighting
    if lt.color not in Lighting.COLORS:
        raise ValueError(f"[lighting] color must be one of {', '.join(Lighting.COLORS)}")
    if lt.effect not in Lighting.EFFECTS:
        raise ValueError(f"[lighting] effect must be one of {', '.join(Lighting.EFFECTS)}")
    if lt.color == "custom":
        if not lt.custom:
            raise ValueError('[lighting] color = "custom" needs custom = "#rrggbb"')
        color.parse(lt.custom)
    lw = theme.live_wallpaper
    if lw.style not in LiveWallpaper.STYLES:
        raise ValueError(f"[live_wallpaper] style must be one of {', '.join(LiveWallpaper.STYLES)}")
    if not 0.25 <= lw.speed <= 3:
        raise ValueError(f"[live_wallpaper] speed must be 0.25..3, got {lw.speed}")
    if not 0 <= theme.widgets.radius <= 12:
        raise ValueError(f"[widgets] radius must be 0..12, got {theme.widgets.radius}")
    d = theme.decoration
    if d.title_align not in d.TITLE_ALIGNS:
        raise ValueError(f"[decoration] title_align must be one of {', '.join(d.TITLE_ALIGNS)}")
    if d.button_style not in d.BUTTON_STYLES:
        raise ValueError(f"[decoration] button_style must be one of {', '.join(d.BUTTON_STYLES)}")
    if not 20 <= d.title_height <= 60:
        raise ValueError(f"[decoration] title_height must be 20..60, got {d.title_height}")
    if not 0 <= d.radius <= min(16, d.title_height // 2):
        raise ValueError(f"[decoration] radius must be 0..{min(16, d.title_height // 2)}, got {d.radius}")
    if not 0 <= d.border <= 12:
        raise ValueError(f"[decoration] border must be 0..12, got {d.border}")
    return theme


def load(path: str | Path) -> Theme:
    """Read a spec file; relative paths in it resolve against its folder; colors are validated."""
    path = Path(path)
    with path.open("rb") as f:
        theme = from_dict(tomllib.load(f))
    if theme.wallpaper:
        wp = Path(theme.wallpaper).expanduser()
        if not wp.is_absolute():
            wp = path.parent / wp
        theme.wallpaper = str(wp.resolve())
    for obj, attr in _PATHS[1:]:
        obj = getattr(theme, obj)
        if val := getattr(obj, attr):
            sd = Path(val).expanduser()
            setattr(obj, attr, str((sd if sd.is_absolute() else path.parent / sd).resolve()))
    for c in asdict(theme.palette).values():
        if c:
            color.parse(c)  # validate early
    theme._path = str(Path(path).resolve())       # where it came from (not part of the spec): screenshot.png…
    return fix_id(theme)


# File/folder settings stored relative to the spec's folder: (table or "" for the top level, key).
_PATHS = [("", "wallpaper"), ("iconset", "signature_dir"), ("iconset", "custom_dir"), ("light_dark", "wallpaper"),
          ("sounds", "custom_dir"), ("screens", "wallpaper_2"), ("screens", "wallpaper_3"),
          ("screens", "wallpaper_4"), ("day_wallpaper", "dawn"), ("day_wallpaper", "day"),
          ("day_wallpaper", "dusk"), ("day_wallpaper", "night")]


def path_fields(theme: "Theme") -> list[tuple[object, str]]:
    """(object, attribute) of every setting that names a file or folder."""
    return [(getattr(theme, t) if t else theme, a) for t, a in _PATHS]


# --- minimal TOML writer (stdlib has no tomllib.dump) -------------------------

def _val(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_val(x) for x in v) + "]"
    s = str(v).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{s}"'


def _key(k: str) -> str:
    return k if re.fullmatch(r"[A-Za-z0-9_-]+", k) else _val(k)


def dumps(theme: Theme) -> str:
    """The theme as TOML (top-level keys, then each table, panels, tweaks)."""
    d = asdict(theme)
    out: list[str] = []
    tables: dict[str, dict] = {}
    for k, v in d.items():
        if isinstance(v, dict):
            tables[k] = v
        elif k == "panels":
            continue
        else:
            out.append(f"{_key(k)} = {_val(v)}")
    for name in ("palette", "plasma", "iconset", "cursorset", "widgets", "decoration", "splash_screen", "login_screen",
                 "lock_screen", "boot_splash", "boot_menu", "sounds", "animations", "live_wallpaper", "day_wallpaper", "screens", "tiling", "terminals", "desktop_widgets", "lighting", "gtk", "apps",
                 "light_dark", "fonts"):
        out.append(f"\n[{name}]")
        out += [f"{_key(k)} = {_val(v)}" for k, v in tables[name].items()]
    for p in d["panels"]:
        out.append("\n[[panels]]")
        out += [f"{_key(k)} = {_val(v)}" for k, v in p.items()]
    for file, groups in d["tweaks"].items():
        for group, kv in groups.items():
            out.append(f"\n[tweaks.{_key(file)}.{_key(group)}]")
            out += [f"{_key(k)} = {_val(v)}" for k, v in kv.items()]
    return "\n".join(out) + "\n"


def save(theme: Theme, path: str | Path) -> None:
    """Write the spec. Absolute paths to files inside the spec's folder are stored relative to it, so the folder
    can be moved or shared (load() resolves them again)."""
    fix_id(theme)
    folder = Path(path).resolve().parent
    out = copy.deepcopy(theme)
    for obj, attr in path_fields(out):
        val = getattr(obj, attr)
        if val and Path(val).is_absolute():
            try:
                setattr(obj, attr, str(Path(val).resolve().relative_to(folder)))
            except ValueError:
                pass
    Path(path).write_text(dumps(out))


def fix_id(theme: Theme) -> Theme:
    """A named theme still carrying a placeholder id (`org.kdecustomizer.untitled`) gets one from its name, so two
    such themes don't install over each other's Look-and-Feel package."""
    if is_placeholder_id(theme.id) and not is_placeholder_name(theme.name):
        theme.id = id_for(theme.name)
    return theme
