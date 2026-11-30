"""Translations: `_("text")` returns the text in the user's language when a translation exists.

Translations are standard gettext .po files in kdecustomizer/locale/<lang>.po, read directly (no compile step).
The language comes from LANGUAGE, LC_ALL, LC_MESSAGES or LANG (as gettext does: "de_DE.UTF-8" -> de_DE, then de).
`KDEC_LANG` overrides it (tests, trying a translation). New strings: wrap them in `_()`, run
`python -m kdecustomizer.i18n --update` to refresh every .po (untranslated entries are added empty), translate.
"""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path

LOCALE = Path(__file__).parent / "locale"
_catalog: dict[str, str] | None = None


def languages() -> list[str]:
    """The user's languages, most wanted first (de_DE -> de_DE, de)."""
    raw = os.environ.get("KDEC_LANG") or next((os.environ[v] for v in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
                                               if os.environ.get(v)), "")
    out: list[str] = []
    for part in raw.split(":"):
        code = part.split(".")[0].split("@")[0]
        if code and code not in ("C", "POSIX"):
            for c in (code, code.split("_")[0]):
                if c not in out:
                    out.append(c)
    return out


def _unquote(s: str) -> str:
    return ast.literal_eval(s) if s else ""


def parse_po(text: str) -> dict[str, str]:
    """msgid -> msgstr of a .po file (fuzzy and empty translations left out)."""
    out: dict[str, str] = {}
    entries = re.split(r"\n\s*\n", text)
    for e in entries:
        if "#, fuzzy" in e:
            continue
        msgid, msgstr, cur = [], [], None
        for line in e.splitlines():
            line = line.strip()
            if line.startswith("msgid "):
                cur = msgid
                line = line[6:]
            elif line.startswith("msgstr "):
                cur = msgstr
                line = line[7:]
            elif not line.startswith('"'):
                continue
            if cur is not None:
                cur.append(_unquote(line))
        mid, mstr = "".join(msgid), "".join(msgstr)
        if mid and mstr:
            out[mid] = mstr
    return out


def catalog() -> dict[str, str]:
    global _catalog
    if _catalog is None:
        _catalog = {}
        for lang in reversed(languages()):          # the most wanted language wins
            po = LOCALE / f"{lang}.po"
            if po.is_file():
                _catalog.update(parse_po(po.read_text(encoding="utf-8")))
    return _catalog


def reset() -> None:
    global _catalog
    _catalog = None


def _(text: str) -> str:
    return catalog().get(text, text)


# ---- keeping the .po files up to date ---------------------------------------------------------------------------

def source_strings(root: Path | None = None) -> list[str]:
    """Every string literal passed to _() in the package, in first-seen order."""
    root = root or Path(__file__).parent
    seen: list[str] = []
    for py in sorted(root.rglob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_" \
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                if node.args[0].value not in seen:
                    seen.append(node.args[0].value)
    return seen


def _quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def write_po(path: Path, lang: str, strings: list[str], have: dict[str, str]) -> None:
    lines = [f"# KDE Customizer — {lang} translation", 'msgid ""', 'msgstr ""',
             '"Project-Id-Version: kde-customizer\\n"', '"PO-Revision-Date: 2026-11-29 00:00+0000\\n"',
             '"Last-Translator: kde-customizer contributors\\n"', f'"Language-Team: {lang}\\n"',
             f'"Language: {lang}\\n"', '"MIME-Version: 1.0\\n"', '"Content-Type: text/plain; charset=UTF-8\\n"',
             '"Content-Transfer-Encoding: 8bit\\n"', ""]
    for s in strings:
        lines += [f"msgid {_quote(s)}", f"msgstr {_quote(have.get(s, ''))}", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    import sys
    if "--update" in sys.argv:
        strings = source_strings()
        for po in sorted(LOCALE.glob("*.po")):
            write_po(po, po.stem, strings, parse_po(po.read_text(encoding="utf-8")))
            done = parse_po(po.read_text(encoding="utf-8"))
            print(f"{po.name}: {sum(1 for s in strings if s in done)}/{len(strings)} translated")
