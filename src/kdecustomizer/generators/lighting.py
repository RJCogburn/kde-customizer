"""[lighting]: keyboard and RGB lighting in the theme's color.

- be quiet! Dark Mount keyboards through `darkmount light set` (darkmount-linux-oss). The keyboard takes settings
  only from the oldest open session, so darkmount's helper service (darkmount-clock) is paused meanwhile;
- everything OpenRGB drives (keyboards, mice, RAM, fans, LED strips) through the `openrgb` CLI: first as a client of
  a running OpenRGB server (the OpenRGB window), else directly (it scans the devices, a few seconds).
Effects: static, breathing, wave (Dark Mount: a color wave through shades of the color; OpenRGB: static, its wave
modes differ per device). `install.sh` runs `kdec_light <effect> <hex> <gradient>`; with light/dark switching each
variant's arguments are in the follow folder's `lighting` file and follow.sh runs the same function. Programs that
aren't installed are skipped; nothing is undone by `kdec revert` (lighting has no readable "before").
"""
from __future__ import annotations

from .. import color
from ..spec import Theme

LIGHT_FN = r"""kdec_light() {  # kdec_light EFFECT RRGGBB GRADIENT
  local effect="$1" hex="$2" grad="$3"
  if command -v darkmount >/dev/null 2>&1; then
    # the keyboard takes settings only from the oldest open session: pause darkmount's own helper meanwhile
    local helper=0
    if systemctl --user is-active --quiet darkmount-clock.service 2>/dev/null; then
      systemctl --user stop darkmount-clock.service 2>/dev/null && helper=1 && sleep 0.5
    fi
    case "$effect" in
      wave) darkmount light set --effect colorwave --gradient "$grad" >/dev/null 2>&1 ;;
      *) darkmount light set --effect "$effect" --color "$hex" >/dev/null 2>&1 ;;
    esac || echo "  Dark Mount keyboard: not changed — it isn't connected, or another program has it open (the Dark" \
      "Mount app, a media controller, a game…); close that and Apply again"
    (( helper )) && systemctl --user start darkmount-clock.service 2>/dev/null
  fi
  if command -v openrgb >/dev/null 2>&1; then
    local mode=static; [[ "$effect" == breathing ]] && mode=breathing
    timeout 20 openrgb --client -m "$mode" -c "$hex" >/dev/null 2>&1 \
      || timeout 60 openrgb --noautoconnect -m "$mode" -c "$hex" >/dev/null 2>&1 \
      || timeout 60 openrgb --noautoconnect -m static -c "$hex" >/dev/null 2>&1 \
      || echo "  OpenRGB: no lights changed (are its devices set up? see openrgb.org)"
  fi
}"""


def hex_color(theme: Theme) -> str:
    """RRGGBB (no #) of the lighting color."""
    lt = theme.lighting
    c = lt.custom if lt.color == "custom" and lt.custom else theme.palette.accent
    return color.to_hex(color.parse(c)).lstrip("#").lower()


def gradient(theme: Theme) -> str:
    """Three shades for the wave: the color, a lighter and a deeper one."""
    c = color.parse("#" + hex_color(theme))
    shades = [c, color.mix(c, (255, 255, 255), 0.35), color.mix(c, (0, 0, 0), 0.35)]
    return ",".join(color.to_hex(s).lstrip("#").lower() for s in shades)


def args(theme: Theme) -> str:
    """The arguments of kdec_light for this theme (also the follow folder's `lighting` file)."""
    return f"{theme.lighting.effect} {hex_color(theme)} {gradient(theme)}"


def lines(theme: Theme) -> list[str]:
    """install.sh step (empty when [lighting] is off)."""
    if not theme.lighting.generate:
        return []
    who = [n for n, on in (("darkmount", theme.lighting.darkmount), ("openrgb", theme.lighting.openrgb)) if on]
    body = LIGHT_FN.splitlines()
    if not theme.lighting.darkmount:
        body = [ln.replace("command -v darkmount", "false") for ln in body]
    if not theme.lighting.openrgb:
        body = [ln.replace("command -v openrgb", "false") for ln in body]
    return ['echo "==> keyboard and RGB lighting (' + ", ".join(who) + ', where installed)"', *body,
            f"kdec_light {args(theme)}"]
