"""kdec — command-line front end."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import build as builder
from . import spec


def cmd_new(a) -> int:
    """kdec new: a starter spec (a bare name gets its own folder in the themes folder)."""
    if a.path.endswith(".toml") or "/" in a.path:
        path = Path(a.path)
        name = a.name or path.stem.replace("-", " ").title()
    else:                                   # a theme name: its own folder in the themes folder
        name = a.name or a.path
        path = spec.default_path(spec.Theme(name=name))
    if path.exists() and not a.force:
        print(f"{path} exists (use --force)", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    t = spec.Theme(name=name, id=spec.id_for(name))
    spec.save(t, path)
    print(f"wrote {path}")
    return 0


def cmd_snapshot(a) -> int:
    """kdec snapshot: the running desktop as a spec."""
    from . import snapshot
    path = Path(a.path)
    if path.exists() and not a.force:
        print(f"{path} exists (use --force)", file=sys.stderr)
        return 1
    name = a.name or path.stem.replace("-", " ").replace("_", " ").title()
    t = snapshot.take(name)
    spec.save(t, path)
    print(f"wrote {path}")
    print(snapshot.summary(t))
    return 0


def cmd_build(a) -> int:
    out = builder.build(spec.load(a.spec), a.out)
    print(f"built {out}")
    return 0


def cmd_export(a) -> int:
    """kdec export: a shareable .tar.gz, or with --store one file per part for the KDE Store."""
    if a.store:
        from . import store
        dest = Path(a.dest or f"{spec.load(a.spec).slug}-kde-store")
        files = store.export(spec.load(a.spec), dest, a.out)
        for path, category, _what in files.values():
            print(f"{path}  ->  {category}")
        print(f"read {dest / 'UPLOAD.md'} for where each file goes")
        return 0
    dest = builder.export(spec.load(a.spec), a.dest, a.out)
    folder = dest.name.removesuffix(".tar.gz")
    print(f"exported {dest}\nshare it; recipient runs: tar xzf {dest.name} && ./{folder}/install.sh")
    return 0


def cmd_apply(a) -> int:
    """kdec apply: build, then run install.sh (or print it with --dry-run); failures get plain-language hints."""
    out = builder.build(spec.load(a.spec), a.out)
    script = out / "install.sh"
    if a.dry_run:
        print(script.read_text())
        return 0
    code, output = run_install([str(script)] + (["--layout"] if a.layout else []) + builder.skip_args(a.skip))
    if code:
        from . import failures
        for r in failures.explain(output, code):
            print(f"hint: {r}", file=sys.stderr)
    return code


def run_install(args: list[str]) -> tuple[int, str]:
    """Run install.sh, showing its output as it comes; returns (exit code, output) so failures can be explained."""
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    seen = []
    for line in proc.stdout:
        print(line, end="", flush=True)
        seen.append(line)
    return proc.wait(), "".join(seen)


def cmd_wallpaper(a) -> int:
    """Render a wallpaper in the theme's palette with the local image AI and set it in the spec."""
    from . import imagegen, wallpaper
    path = Path(a.spec)
    theme = spec.load(path)
    screen = None
    if a.size:
        w, _, h = a.size.lower().partition("x")
        screen = (int(w), int(h))
    if a.prompt_only:
        print(wallpaper.prompt(theme, a.idea or ""))
        return 0
    try:
        out = wallpaper.generate(theme, path.parent, a.image_url, idea=a.idea or "", performance=a.performance,
                                 model=a.image_model, seed=a.seed, screen=screen,
                                 log=lambda s: print(f"… {s}", file=sys.stderr))
    except imagegen.ImageGenError as e:
        raise ValueError(str(e)) from None
    theme.wallpaper = str(out)
    spec.save(theme, path)
    print(f"updated {path} — `kdec apply {path}` sets it")
    return 0


def cmd_revert(a) -> int:
    """Put the desktop back the way it was before the last install (each install takes a restore point)."""
    from . import restorepoints
    pts = restorepoints.points()
    if a.list or not pts:
        if not pts:
            print(f"no restore points in {restorepoints.root()} (install.sh takes one each time a theme is applied)")
            return 0 if a.list else 1
        for i, pt in enumerate(pts, 1):
            print(f"{i:2}. {pt.label()}")
        return 0
    if not 1 <= a.steps <= len(pts):
        raise ValueError(f"there are {len(pts)} restore point(s); pick 1..{len(pts)} (see --list)")
    pt = pts[a.steps - 1]
    if a.dry_run:
        print(pt.script.read_text())
        return 0
    print(f"==> restoring: {pt.label()}", flush=True)
    rc, _ = restorepoints.revert(pt)
    return rc


def cmd_installed(a) -> int:
    """List the themes kde-customizer installed, or remove one with all its parts."""
    from . import installed
    if a.remove:
        t = installed.find(a.remove)
        if t is None:
            raise ValueError(f"no installed kde-customizer theme called {a.remove!r} (see `kdec installed`)")
        for p in installed.remove(t, dry_run=a.dry_run):
            print(("would remove " if a.dry_run else "removed ") + str(p))
        return 0
    ts = installed.themes()
    if not ts:
        print("no kde-customizer themes are installed")
    for t in ts:
        why = t.in_use()
        extra = f" + {', '.join(v.name for v in t.variants)}" if t.variants else ""
        print(f"{t.name}{extra}  [{t.id}]{'  (in use)' if why else ''}")
    return 0


def cmd_palette(a) -> int:
    """Take the palette from an image (default: the spec's wallpaper) and write it into the spec."""
    from . import imagepalette
    theme = spec.load(a.spec)
    image = a.image or theme.wallpaper
    if not image:
        raise ValueError("the spec has no wallpaper: give an image")
    path = Path(image).expanduser()
    if not path.is_absolute() and not path.exists():
        path = Path(a.spec).resolve().parent / path
    dark = True if a.dark else False if a.light else None
    theme.palette = imagepalette.from_image(path, dark, theme.palette)
    for k, v in vars(theme.palette).items():
        if v:
            print(f"{k:11} {v}")
    if not a.dry_run:
        spec.save(theme, a.spec)
    return 0


def cmd_doctor(a) -> int:
    """What works on this machine; exit 1 if something every theme needs is missing."""
    from . import doctor
    name, family = doctor.distro()
    print(f"{name} ({family or 'unknown family: install commands are generic'})\n")
    checks = doctor.run(a.image_url)
    print(doctor.report(checks))
    return 1 if any(c.required and not c.ok for c in checks) else 0


def cmd_panel_keeper(a) -> int:
    """Keep each panel on its own monitor (a systemd user service on this computer)."""
    from . import panelkeeper
    if a.action == "run":
        panelkeeper.run(dry_run=a.dry_run)
    elif a.action == "on":
        print(panelkeeper.enable())
    elif a.action == "off":
        print(panelkeeper.disable())
    else:
        print(panelkeeper.status())
    return 0


def cmd_layout(a) -> int:
    """Run only the panel/wallpaper layout script against the live shell."""
    out = builder.build(spec.load(a.spec), a.out)
    js = (out / "layout.js").read_text()
    if a.dry_run:
        print(js)
        return 0
    return subprocess.call(["qdbus6", "org.kde.plasmashell", "/PlasmaShell",
                            "org.kde.PlasmaShell.evaluateScript", js])


def cmd_check(a) -> int:
    from . import ai
    problems = ai.check(spec.load(a.spec))
    for p in problems:
        print(f"warning: {p}")
    print("ok" if not problems else f"{len(problems)} issue(s)")
    return 1 if problems else 0


def cmd_ai_guide(a) -> int:
    from . import ai
    print(ai.reference())
    return 0


def _ai_provider(a):
    """--provider (default: the one chosen with `kdec ai-setup` / the GUI, else the best one found) with --model,
    --base-url and --command on top of its saved settings."""
    from . import ai
    key = None if a.provider == "auto" else a.provider
    if key is None and not ai.configured() and not ai.recommended():
        raise ai.AIError("no AI found on this computer — run `kdec ai-setup` to see the choices, or use --prompt-only "
                         "and paste the prompt into any chat AI")
    prov, api_key = ai.provider(key)
    prov.model = a.model or prov.model
    prov.base_url = a.base_url or prov.base_url
    prov.command = getattr(a, "command", None) or prov.command
    return prov, api_key


def cmd_sync(a) -> int:
    """kdec sync [setup URL | folder PATH | auto on|off | status]: your themes on every computer."""
    from . import themesync
    try:
        if a.action == "setup":
            print(themesync.setup(a.arg))
        elif a.action == "folder":
            print(f"themes folder: {themesync.set_folder(a.arg)}")
        elif a.action == "auto":
            d = themesync.load()
            d["auto"] = a.arg == "on"
            themesync.save(d)
            print(themesync.status())
        elif a.action == "status":
            print(themesync.status())
        else:
            print(themesync.sync())
    except (themesync.SyncError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_screenshot(a) -> int:
    """kdec screenshot SPEC: capture the desktop as the theme's preview picture (screenshot.png next to it)."""
    from . import screenshots
    dest = Path(a.spec).resolve().parent / screenshots.NAME
    try:
        screenshots.take(dest, delay_ms=int(a.delay * 1000))
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"saved {dest} (used for previews and the gallery)")
    return 0


def cmd_playlist(a) -> int:
    """kdec playlist: themes taking turns on a schedule."""
    from . import playlist
    try:
        if a.action == "add":
            playlist.add(a.args)
        elif a.action == "remove":
            playlist.remove(int(a.args[0]) - 1)
        elif a.action == "every":
            d = playlist.load()
            d["every"] = a.args[0]
            if a.at:
                d["at"] = a.at
            playlist.save(d)
        elif a.action == "on":
            print(playlist.enable())
            return 0
        elif a.action == "off":
            print(playlist.disable())
            return 0
        elif a.action == "next":
            path, code = playlist.apply_next()
            print(f"applied {path}" if path else "the playlist is empty")
            return code
    except (ValueError, RuntimeError, IndexError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(playlist.status())
    return 0


def cmd_accessible(a) -> int:
    """kdec accessible SPEC [OUT]: the accessible version of a theme as a new spec."""
    from . import accessible
    t = accessible.make(spec.load(a.spec))
    out = Path(a.output) if a.output else Path(a.spec).with_name(f"{t.slug.lower()}.toml")
    if out.exists() and not a.force:
        print(f"{out} exists (use --force)", file=sys.stderr)
        return 1
    spec.save(t, out)
    print(f"wrote {out}: {t.name}")
    return 0


def _gallery_share(a) -> int:
    """kdec gallery --share SPEC: the theme's gallery folder, then a pull request (GitHub CLI) or the issue page."""
    import tempfile
    from . import gallery, previews
    theme = spec.load(a.share)
    dest = Path(a.output) if a.output else Path(tempfile.mkdtemp(prefix="kdec-gallery-"))
    folder, entry = gallery.package(theme, dest, previews.gallery_png(theme))
    print(f"gallery folder: {folder}")
    if a.no_pr or not gallery.can_open_pr():
        print("Share it: zip that folder and attach it here (a pre-filled form):\n  " + gallery.ISSUE_URL
              + ("" if a.no_pr else "\n(or install the GitHub CLI, `gh auth login`, and run this again for a "
                                     "pull request)"))
        return 0
    try:
        url = gallery.open_pr(folder, entry, log=lambda s: print(f"… {s}", file=sys.stderr))
    except gallery.GalleryError as e:
        print(f"error: {e}\nShare it by hand instead: {gallery.ISSUE_URL}", file=sys.stderr)
        return 1
    print(f"pull request: {url}")
    return 0


def cmd_gallery(a) -> int:
    """kdec gallery [NAME]: list the shared themes, or download one into the themes folder."""
    from . import gallery, system
    if a.share:
        return _gallery_share(a)
    try:
        entries = gallery.themes()
        if not a.name:
            for e in entries:
                print(f"{e['folder']:<28} {e['name']}" + (f" — by {e['author']}" if e["author"] else "")
                      + (f"\n{'':<28} {e['description']}" if e["description"] else ""))
            print(f"\n{len(entries)} theme(s). Install one: kdec gallery NAME")
            return 0
        match = [e for e in entries if a.name.lower() in (e["folder"].lower(), e["name"].lower())]
        if not match:
            print(f"error: no theme {a.name!r} in the gallery (kdec gallery lists them)", file=sys.stderr)
            return 1
        path = gallery.install(match[0], system.themes_dir())
    except gallery.GalleryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"saved {path}\nopen it with: kdec-gui {path!s}  (or apply: kdec apply {path!s})")
    return 0


def cmd_update(a) -> int:
    """kdec update [--check]: is there a newer version? Download it and replace this copy."""
    from . import __version__, updates
    k = updates.kind()
    try:
        rel = updates.release(timeout=10)
    except Exception as e:  # noqa: BLE001
        print(f"error: couldn't reach GitHub ({e})", file=sys.stderr)
        return 1
    if not updates.newer(rel["version"]):
        print(f"kde-customizer {__version__} is the latest version")
        return 0
    print(f"kde-customizer {rel['version']} is available (you have {__version__}, {updates.KIND_NAMES[k]}): "
          f"{rel['page']}")
    if a.check:
        return 0
    if not updates.asset_for(k, rel["version"]):
        print(updates.how(k))
        return 0

    def progress(done, total):
        if total:
            print(f"\r  {done / 1e6:.0f} of {total / 1e6:.0f} MB", end="", file=sys.stderr, flush=True)
    try:
        updates.update(rel, k, progress=progress, log=lambda s: print(f"\n… {s}", file=sys.stderr))
    except updates.UpdateError as e:
        print(f"\nerror: {e}", file=sys.stderr)
        return 1
    print(f"\nupdated to {rel['version']} — restart KDE Customizer to use it")
    return 0


def cmd_ai_setup(a) -> int:
    """kdec ai-setup: which AIs work here; --use KEY saves the choice (shared with the GUI)."""
    from . import ai
    s = ai.load_settings()
    if a.use:
        s["provider"] = a.use
        saved = s.setdefault("providers", {}).setdefault(a.use, {})
        for f in ("model", "base_url", "command", "api_key"):
            v = getattr(a, f)
            if v is not None:
                if v:
                    saved[f] = v
                else:
                    saved.pop(f, None)
        ai.save_settings(s)
        prov, _ = ai.provider(a.use, s)
        print(f"using {prov.name}{' · ' + prov.model if prov.model else ''} (saved in {ai.settings_path()})")
        return 0
    found = ai.detect(s)
    chosen = s.get("provider")
    width = max(len(k) for k in ai.PRESETS)
    for k, p in ai.PRESETS.items():
        ok, what = found[k]
        mark = "*" if k == chosen else ("✓" if ok else " ")
        print(f"{mark} {k:<{width}}  {p.name}: {what}")
        if p.cost:
            print(f"  {'':<{width}}  {p.cost}")
    best = ai.recommended(found)
    print()
    if chosen in ai.PRESETS:
        print(f"chosen: {chosen} (* above). Change it: kdec ai-setup --use KEY [--model M] [--base-url URL] "
              "[--command CMD] [--api-key K]")
    else:
        print(f"nothing chosen yet: `kdec ai` uses {best or 'nothing (no AI found)'}. Choose: kdec ai-setup --use "
              f"{best or 'KEY'}")
    return 0


def cmd_ai(a) -> int:
    """kdec ai: design or refine a theme with an AI (or print a prompt for any chat AI) and save it."""
    from . import ai
    current = spec.load(a.base) if a.base else None
    if a.prompt_only:
        print(ai.prompt_text(a.request, current, a.ref))
        return 0
    try:
        prov, key = _ai_provider(a)
        theme, note, problems = ai.generate(a.request, current, prov, api_key=key, use_wallpaper=not a.no_wallpaper,
                                            references=a.ref,
                                            log=lambda s: print(f"… {s}", file=sys.stderr))
    except ai.AIError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    out = Path(a.output or (a.base if a.base else f"{theme.slug.lower()}.toml"))
    if out.exists() and not (a.force or (a.base and out == Path(a.base))):
        print(f"{out} exists (use --force or -o)", file=sys.stderr)
        return 1
    spec.save(theme, out)
    if note:
        print(note)
    for p in problems:
        print(f"warning: {p}")
    print(f"wrote {out}")
    return 0


def cmd_icon_names(a) -> int:
    """What each icon name is for (or every name a theme has), filtered by a search word."""
    from . import iconnames
    q = (a.search or "").lower()
    if a.all:
        rows = [(n, iconnames.PURPOSE.get(n, e.context)) for n, e in sorted(iconnames.theme_index(a.base).items())]
    elif a.apps:
        rows = list(iconnames.installed_apps().items())
    else:
        rows = [(n, f"{p} [{c}]") for n, c, p in iconnames.CATALOG]
    rows = [(n, p) for n, p in rows if q in n.lower() or q in p.lower()]
    width = max((len(n) for n, _ in rows), default=0)
    for n, p in rows:
        print(f"{n:<{width}}  {p}")
    if not rows:
        print("no icon names match", file=sys.stderr)
        return 1
    if not (a.all or a.apps):
        print("\nSave your icon as <name>.svg or <name>.png in a folder, then: kdec icons THEME.toml --custom FOLDER",
              file=sys.stderr)
    return 0


def cmd_icons(a) -> int:
    """Make signature icons for a theme (and switch on its generated icon set)."""
    from . import ai, signature
    theme = spec.load(a.spec)
    if a.custom is not None:
        from . import iconnames
        saved = theme
        if a.custom:
            folder = Path(a.custom).expanduser().resolve()
            if not folder.is_dir():
                print(f"error: {folder} is not a folder", file=sys.stderr)
                return 1
            mine = iconnames.custom_icons(folder)
            saved.iconset.generate = True
            saved.iconset.custom_dir = str(folder)
            print(f"{len(mine)} icon(s) in {folder}: {', '.join(sorted(mine)) or '(none yet)'}")
            if bad := iconnames.unknown_names(mine, saved.iconset.base):
                print(f"warning: nothing asks for {', '.join(bad)} — check the names with `kdec icon-names`",
                      file=sys.stderr)
        else:
            saved.iconset.custom_dir = ""
            print("own icons folder removed from the theme (its files are kept)")
        spec.save(saved, a.spec)
        print(f"updated {a.spec} — `kdec apply {a.spec}` installs it")
        return 0
    if a.list_models:
        try:
            b = signature.imagegen.detect(a.image_url, a.performance, "auto")
        except signature.imagegen.ImageGenError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        names = b.models()
        print(f"{b.name}: {len(names)} checkpoints (default: {b.default_model() or '?'}; auto: "
              f"{signature.imagegen.pick_model(names) or 'default'})")
        for n in names:
            print(n)
        return 0
    if a.prompts:
        print(signature.prompts_text(theme))
        return 0
    sig = Path(theme.iconset.signature_dir) if theme.iconset.signature_dir else signature.default_dir(theme, a.spec)
    only = [x.strip() for x in a.only.split(",")] if a.only else None
    if only and (bad := [x for x in only if x not in signature.SLOTS]):
        print(f"error: unknown icon(s): {', '.join(bad)}. Known: {', '.join(signature.SLOTS)}", file=sys.stderr)
        return 1
    if a.style:
        theme.iconset.style = a.style
    log = lambda s: print(f"… {s}", file=sys.stderr)  # noqa: E731
    try:
        if a.recut:
            print(f"… background removal: {signature.imagegen.cutout_method()}", file=sys.stderr)
            done = signature.recut(sig, only, log=log)
            mode = "image"
        elif a.import_dir:
            done = signature.import_images(theme, sig, a.import_dir)
            mode = "image"
        elif a.mode == "image":
            done = signature.generate_images(theme, sig, a.image_url, performance=a.performance, only=only,
                                             model=a.image_model, log=log)
            mode = "image"
        else:
            prov, _ = _ai_provider(a)
            done = signature.generate_svg(theme, sig, prov, references=a.ref, only=only, log=log)
            mode = "svg"
    except (ai.AIError, signature.imagegen.ImageGenError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if not done:
        print("no icons were made (for --import, name files after the icons, e.g. folder.png; --recut needs "
              "raw renders, kept since v0.1.17)", file=sys.stderr)
        return 1
    # Record it in the spec: generated icon set on, pointing at the signature folder (relative path).
    saved = spec.load(a.spec)
    saved.iconset.generate = True
    saved.iconset.signature = mode
    saved.iconset.style = theme.iconset.style
    try:
        saved.iconset.signature_dir = str(sig.resolve().relative_to(Path(a.spec).resolve().parent))
    except ValueError:
        saved.iconset.signature_dir = str(sig.resolve())
    if saved.wallpaper:
        try:
            saved.wallpaper = str(Path(saved.wallpaper).relative_to(Path(a.spec).resolve().parent))
        except ValueError:
            pass
    spec.save(saved, a.spec)
    print(f"made {len(done)} icon(s) in {sig}: {', '.join(done)}")
    print(f"updated {a.spec} — `kdec apply {a.spec}` installs them")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Argument parsing for every subcommand; each one's work is in its cmd_* function."""
    from . import __version__, hostbridge
    hostbridge.setup()                  # a Flatpak: the host's KDE tools and folders
    p = argparse.ArgumentParser(prog="kdec", description="Build and apply KDE Plasma themes")
    p.add_argument("--version", action="version", version=f"kde-customizer {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("new", help="create a starter theme spec (a name -> its own folder in the themes folder)")
    s.add_argument("path", help='a name ("Neon Night") or a .toml path')
    s.add_argument("--name")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_new)

    s = sub.add_parser("snapshot", help="save the current desktop (colors, styles, fonts, panels, wallpaper) as a spec")
    s.add_argument("path")
    s.add_argument("--name", help="theme name (default: from the file name)")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_snapshot)

    for name, fn, hlp in [("build", cmd_build, "generate theme files into build/"),
                          ("export", cmd_export, "build and pack a shareable .tar.gz (includes wallpaper)"),
                          ("apply", cmd_apply, "build, install and apply a theme"),
                          ("layout", cmd_layout, "apply only the panel/wallpaper layout live")]:
        s = sub.add_parser(name, help=hlp)
        s.add_argument("spec")
        s.add_argument("-o", "--out", default="build")
        if name == "export":
            s.add_argument("dest", nargs="?", help="output file (default: ./<Name>.tar.gz; with --store a folder)")
            s.add_argument("--store", action="store_true",
                           help="one file per part for uploading to the KDE Store, plus UPLOAD.md")
        elif name != "build":
            s.add_argument("--dry-run", action="store_true", help="print the script instead of running it")
        if name == "apply":
            s.add_argument("--layout", action="store_true", help="also replace panels with the theme's layout")
            s.add_argument("--skip", action="append", default=[], metavar="PART",
                           choices=list(builder.SKIP_PARTS),
                           help="leave this part as it is this time (repeatable): " + ", ".join(builder.SKIP_PARTS))
        s.set_defaults(fn=fn)

    s = sub.add_parser("wallpaper", help="render a wallpaper in the theme's palette with your local image AI")
    s.add_argument("spec")
    s.add_argument("idea", nargs="?", help='what to show, e.g. "misty mountains at dusk" (default: the description)')
    s.add_argument("--image-url", default="http://127.0.0.1:7865", help="Fooocus, ComfyUI or A1111/Forge")
    s.add_argument("--image-model", default="", metavar="NAME", help='checkpoint: a name, "auto" or empty (default)')
    s.add_argument("--performance", default="", help="Fooocus performance preset, e.g. Speed, Quality")
    s.add_argument("--size", metavar="WxH", help="screen size (default: your largest screen)")
    s.add_argument("--seed", type=int)
    s.add_argument("--prompt-only", action="store_true", help="print the prompt (for any image app) and exit")
    s.set_defaults(fn=cmd_wallpaper)

    s = sub.add_parser("revert", help="undo the last theme install (restore the desktop from before it)")
    s.add_argument("steps", nargs="?", type=int, default=1,
                   help="which restore point: 1 = before the last install (default), 2 = the one before, ...")
    s.add_argument("--list", action="store_true", help="list restore points")
    s.add_argument("--dry-run", action="store_true", help="print the restore script instead of running it")
    s.set_defaults(fn=cmd_revert)

    s = sub.add_parser("panel-keeper", help="keep each panel on its own monitor when monitors sleep and come back")
    s.add_argument("action", choices=["on", "off", "status", "run"], nargs="?", default="status",
                   help="on/off = start/stop the background service (with every login); status = where each panel "
                        "is and belongs; run = the service itself")
    s.add_argument("--dry-run", action="store_true", help="with run: only print what it would move")
    s.set_defaults(fn=cmd_panel_keeper)

    s = sub.add_parser("installed", help="list the themes kde-customizer installed, or remove one")
    s.add_argument("--remove", metavar="NAME", help="remove this theme (name, id or slug) and all its parts")
    s.add_argument("--dry-run", action="store_true", help="with --remove: only list what would be removed")
    s.set_defaults(fn=cmd_installed)

    s = sub.add_parser("palette", help="take the theme's colors from an image (default: its wallpaper)")
    s.add_argument("spec")
    s.add_argument("image", nargs="?", help="image file (default: the spec's wallpaper)")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--dark", action="store_true", help="make a dark theme (default: follow the image)")
    g.add_argument("--light", action="store_true", help="make a light theme")
    s.add_argument("--dry-run", action="store_true", help="print the palette without saving it")
    s.set_defaults(fn=cmd_palette)

    s = sub.add_parser("doctor", help="check which optional parts work here, with install commands for this distro")
    s.add_argument("--image-url", action="append", metavar="URL", help="where your image AI runs (repeatable)")
    s.set_defaults(fn=cmd_doctor)

    s = sub.add_parser("check",help="warn about unreadable colors and themes that aren't installed")
    s.add_argument("spec")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("ai-guide", help="print the theme-spec guide for an AI or coding agent")
    s.set_defaults(fn=cmd_ai_guide)

    from .ai import PRESETS
    s = sub.add_parser("sync", help="your themes on every computer: a git repository or a synced folder")
    s.add_argument("action", nargs="?", default="now", choices=["now", "setup", "folder", "auto", "status"],
                   help="now (default): send and get changes; setup URL; folder PATH (Nextcloud, Syncthing…); "
                        "auto on|off (after each save in the app); status")
    s.add_argument("arg", nargs="?")
    s.set_defaults(fn=cmd_sync)

    s = sub.add_parser("screenshot", help="capture the desktop as the theme's preview picture (apply it first)")
    s.add_argument("spec")
    s.add_argument("--delay", type=float, default=0, help="seconds to wait first")
    s.set_defaults(fn=cmd_screenshot)

    s = sub.add_parser("playlist", help="themes taking turns on a schedule (a setting of this computer)")
    s.add_argument("action", nargs="?", default="list",
                   choices=["list", "add", "remove", "every", "on", "off", "next"],
                   help="add SPEC…, remove N, every hour|6h|day|week [--at HH:MM], on, off, next (apply the next "
                        "now), list")
    s.add_argument("args", nargs="*")
    s.add_argument("--at", help="time of day for every day/week (HH:MM)")
    s.set_defaults(fn=cmd_playlist)

    s = sub.add_parser("accessible", help="an accessible version of a theme: stronger contrast, larger text and "
                                          "cursor, calmer motion")
    s.add_argument("spec")
    s.add_argument("output", nargs="?", help="where to write (default: <name>accessible.toml next to SPEC)")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_accessible)

    s = sub.add_parser("gallery", help="themes other people shared: list them, or download one (NAME)")
    s.add_argument("name", nargs="?", help="folder or name of the theme to download into your themes folder")
    s.add_argument("--share", metavar="SPEC", help="share this theme in the gallery: a pull request with the GitHub "
                                                   "CLI (gh), else a folder to attach to a pre-filled issue")
    s.add_argument("--no-pr", action="store_true", help="with --share: only make the folder")
    s.add_argument("-o", "--output", help="with --share: where to put the folder")
    s.set_defaults(fn=cmd_gallery)

    s = sub.add_parser("update", help="check for a new version, download it and replace this copy")
    s.add_argument("--check", action="store_true", help="only say whether there is one")
    s.set_defaults(fn=cmd_update)

    s = sub.add_parser("ai-setup", help="which AIs work here (agents, API keys, local models); --use to choose one")
    s.add_argument("--use", choices=list(PRESETS), metavar="KEY", help="choose this AI: " + ", ".join(PRESETS))
    s.add_argument("--model")
    s.add_argument("--base-url")
    s.add_argument("--command", help='its command line (Other command-line AI): "{prompt}" = the prompt as an argument')
    s.add_argument("--api-key", help="saved readable by you only; leave out to use the provider's environment variable")
    s.set_defaults(fn=cmd_ai_setup)

    s = sub.add_parser("ai", help="design or refine a theme with an AI")
    s.add_argument("request", help='e.g. "warm autumn theme, dock at the bottom"')
    s.add_argument("--from", dest="base", metavar="SPEC", help="refine this theme (its wallpaper is shown to the AI)")
    s.add_argument("-o", "--output", help="where to write (default: overwrite --from, else <name>.toml)")
    s.add_argument("--force", action="store_true")
    s.add_argument("--provider", choices=["auto", *PRESETS], default="auto",
                   help="default: the AI chosen with `kdec ai-setup` (or in the GUI), else the best one found")
    s.add_argument("--model", help="model name (default: the saved one / the provider's default)")
    s.add_argument("--base-url", help="override the provider's API URL")
    s.add_argument("--command", help='command line of a command-line AI ("{prompt}" = the prompt as an argument, '
                                     "else it's sent on stdin)")
    s.add_argument("--no-wallpaper", action="store_true", help="don't send the wallpaper image")
    s.add_argument("--ref", action="append", default=[], metavar="FILE",
                   help="image, PDF, .docx, text file or http(s) URL to build the theme from (repeatable)")
    s.add_argument("--prompt-only", action="store_true", help="print a prompt to paste into any chat AI instead")
    s.set_defaults(fn=cmd_ai)

    s = sub.add_parser("icons", help="make signature icons (AI-drawn SVG, local image AI, or imported images)")
    s.add_argument("spec")
    s.add_argument("--mode", choices=["svg", "image"], default="svg",
                   help="svg: an AI draws vector icons (default); image: your local image AI renders them")
    s.add_argument("--style", help='icon look, e.g. "brushed gold metal, dark glass" (saved in the spec)')
    s.add_argument("--only", metavar="NAMES", help="comma-separated icons to (re)make, e.g. folder,user-home")
    s.add_argument("--ref", action="append", default=[], metavar="FILE", help="reference to match (svg mode)")
    s.add_argument("--provider", choices=["auto", *PRESETS], default="auto", help="AI for svg mode")
    s.add_argument("--command", help="command line of a command-line AI (svg mode)")
    s.add_argument("--model")
    s.add_argument("--base-url")
    s.add_argument("--image-url", default="http://127.0.0.1:7865",
                   help="local image AI (Fooocus, ComfyUI or A1111/Forge); default Fooocus' port")
    s.add_argument("--performance", default="", help="Fooocus performance preset, e.g. Speed, Quality, Lightning")
    s.add_argument("--image-model", default="", metavar="NAME",
                   help='checkpoint for image mode: a name your image AI lists, "auto" (best fit for icons) or '
                        "empty (its default); --list-models shows them")
    s.add_argument("--list-models", action="store_true", help="list the image AI's checkpoints and exit")
    s.add_argument("--prompts", action="store_true", help="print prompts to make the icons in any image app")
    s.add_argument("--import", dest="import_dir", metavar="DIR", help="import <icon-name>.png/.svg files from DIR")
    s.add_argument("--recut", action="store_true",
                   help="cut the backgrounds out of the kept raw renders again (no image AI needed)")
    s.add_argument("--custom", metavar="DIR", help="use your own icons from DIR (<icon-name>.svg/.png, see "
                   "`kdec icon-names`); they replace every other version. --custom '' stops using the folder")
    s.set_defaults(fn=cmd_icons)

    s = sub.add_parser("icon-names", help="list icon names and what each is for (to name your own icons)")
    s.add_argument("search", nargs="?", help="only names or descriptions containing this, e.g. trash")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--all", action="store_true", help="every name the --base icon theme has")
    g.add_argument("--apps", action="store_true", help="every app on this computer, by its icon name")
    s.add_argument("--base", default="breeze", help="icon theme for --all (default: breeze)")
    s.set_defaults(fn=cmd_icon_names)

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (ValueError, FileNotFoundError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
