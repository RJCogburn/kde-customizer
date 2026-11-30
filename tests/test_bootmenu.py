"""[boot_menu]: Limine block / GRUB theme, installed by bootmenu/apply.sh into a fake root (KDEC_BOOT_ROOT)."""
import os
import subprocess

from kdecustomizer import build, spec
from kdecustomizer.generators import bootmenu


def _theme(tmp_path, wallpaper=False):
    t = spec.Theme(name="Boot Menu")
    t.boot_menu.generate = True
    if wallpaper:
        (tmp_path / "wp.png").write_bytes(b"\x89PNG fake")
        t.wallpaper = str(tmp_path / "wp.png")
        t.boot_menu.background = "wallpaper"
    return t


def _apply(out, root):
    return subprocess.run(["bash", str(out / "bootmenu/apply.sh"), str(out)], capture_output=True, text=True,
                          env={**os.environ, "KDEC_BOOT_ROOT": str(root)}, check=True).stdout


def test_limine_block_is_replaced_not_stacked(tmp_path):
    t = _theme(tmp_path, wallpaper=True)
    out = build.build(t, tmp_path / "out")
    root = tmp_path / "root"
    (root / "boot").mkdir(parents=True)
    conf = root / "boot/limine.conf"
    conf.write_text("timeout: 5\n\n/CachyOS\n    protocol: linux\n")
    assert "Limine" in _apply(out, root)
    _apply(out, root)
    text = conf.read_text()
    assert text.count(bootmenu.BEGIN) == 1 and text.startswith(bootmenu.BEGIN)
    assert "interface_branding: Boot Menu" in text and "term_palette: " in text and "term_background: 80" in text
    assert text.endswith("timeout: 5\n\n/CachyOS\n    protocol: linux\n")          # the rest untouched
    assert (root / "boot/kdec-bootmenu.png").is_file() and "wallpaper: boot():/kdec-bootmenu.png" in text
    assert (root / "boot/limine.conf.kdec-backup").read_text().startswith("timeout: 5")


def test_grub_theme_and_default(tmp_path):
    t = _theme(tmp_path)
    out = build.build(t, tmp_path / "out")
    root = tmp_path / "root"
    (root / "boot/grub").mkdir(parents=True)
    (root / "etc/default").mkdir(parents=True)
    (root / "etc/default/grub").write_text('GRUB_TIMEOUT=5\n#GRUB_THEME="/old"\nGRUB_TERMINAL_OUTPUT=console\n')
    assert "GRUB" in _apply(out, root)
    d = (root / "etc/default/grub").read_text()
    assert 'GRUB_THEME="/boot/grub/themes/kdec-bootmenu/theme.txt"' in d and "#GRUB_TERMINAL_OUTPUT" in d
    theme_txt = (root / "boot/grub/themes/kdec-bootmenu/theme.txt").read_text()
    assert 'title-text: "Boot Menu"' in theme_txt and "desktop-color" in theme_txt
    assert (root / "boot/grub/themes/kdec-bootmenu/select_c.png").read_bytes()[:4] == b"\x89PNG"


def test_nothing_found_and_install_sh(tmp_path):
    t = _theme(tmp_path)
    out = build.build(t, tmp_path / "out")
    assert "left as is" in _apply(out, tmp_path / "empty")
    sh = (out / "install.sh").read_text()
    assert "==> boot menu" in sh and "bootmenu" in sh
    subprocess.run(["bash", "-n", str(out / "install.sh")], check=True)
    subprocess.run(["bash", "-n", str(out / "bootmenu/apply.sh")], check=True)
