"""A real screenshot of the theme (Export › Screenshot for previews…, `kdec screenshot`): Spectacle captures the
whole desktop into `screenshot.png` next to the theme's spec. When it exists it's used instead of the drawn preview
for the start page card, the gallery and the Global Theme's pictures (previews.render)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

NAME = "screenshot.png"


def path_for(spec_path: str | Path | None) -> Path | None:
    if not spec_path:
        return None
    p = Path(spec_path).parent / NAME
    return p if p.is_file() else None


def take(dest: str | Path, delay_ms: int = 0) -> Path:
    """Capture the whole desktop (every monitor) into `dest`. Raises RuntimeError when Spectacle can't."""
    if not shutil.which("spectacle"):
        raise RuntimeError("Spectacle isn't installed (it comes with KDE Plasma: the spectacle package)")
    dest = Path(dest)
    dest.unlink(missing_ok=True)
    # the monitor the mouse is on (all monitors together would be cut across the seam)
    cmd = ["spectacle", "--background", "--nonotify", "--current", "--output", str(dest)]
    if delay_ms:
        cmd += ["--delay", str(delay_ms)]
    try:
        subprocess.run(cmd, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Spectacle took too long") from None
    if not dest.is_file() or dest.stat().st_size == 0:
        raise RuntimeError("Spectacle didn't save a picture (is screen capture allowed?)")
    return dest


def scaled_png(src: Path, w: int, h: int) -> bytes | None:
    """`src` cut to w:h around its center and scaled (Qt), as PNG bytes; None without PySide6."""
    try:
        from PySide6.QtCore import QBuffer, QIODevice, Qt
        from PySide6.QtGui import QImage
    except ImportError:
        return None
    img = QImage(str(src))
    if img.isNull():
        return None
    img = img.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    img = img.copy((img.width() - w) // 2, (img.height() - h) // 2, w, h)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())
