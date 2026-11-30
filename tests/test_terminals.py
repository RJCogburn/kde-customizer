"""[terminals] opacity/blur in Konsole, kitty, Ghostty and Alacritty; solid by default (no change)."""
import tomllib

import pytest

from kdecustomizer import spec
from kdecustomizer.generators import apps, konsole


def test_solid_by_default_changes_nothing():
    t = spec.Theme(name="T")
    assert "Opacity=1\n" in konsole.colorscheme(t) and "Blur" not in konsole.colorscheme(t)
    assert "background_opacity" not in apps.kitty(t) and "[window]" not in apps.alacritty(t)
    assert "background-opacity" not in apps.ghostty(t)


def test_see_through():
    t = spec.Theme(name="T")
    t.terminals.opacity, t.terminals.blur = 0.85, True
    k = konsole.colorscheme(t)
    assert "Opacity=0.85" in k and "Blur=true" in k
    assert "background_opacity 0.85" in apps.kitty(t) and "background_blur 16" in apps.kitty(t)
    assert "background-opacity = 0.85" in apps.ghostty(t) and "background-blur = true" in apps.ghostty(t)
    win = tomllib.loads(apps.alacritty(t))["window"]
    assert win == {"opacity": 0.85, "blur": True}


def test_validation():
    with pytest.raises(ValueError, match="opacity"):
        spec.from_dict({"name": "x", "terminals": {"opacity": 0.2}})
