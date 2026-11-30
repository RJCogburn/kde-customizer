# Contributing

Thanks for helping! Bug reports, theme ideas and pull requests are all welcome.

## Reporting a problem

Open an [issue](https://github.com/RJCogburn/kde-customizer/issues/new/choose) and include:

- your distro, Plasma version (`plasmashell --version`) and how you installed KDE Customizer (AppImage, package,
  source);
- the output of `kdec doctor`;
- for a failed Apply, the text from the Apply window (or `kdec apply` output) and, if you can, the theme's
  `theme.toml`.

Questions, theme showcases and ideas fit best in [Discussions](https://github.com/RJCogburn/kde-customizer/discussions).

## Share a theme in the gallery

The app's **Theme gallery** (start page, or `kdec gallery`) lists the themes in [`gallery/`](gallery/). To add yours:

1. Make the theme in KDE Customizer and save it. Use your own wallpaper or one you may share (say where it's from in
   the description).
2. Add a folder `gallery/<your-theme>/` with its `theme.toml`, the wallpaper next to it (set `wallpaper = "<file>"`),
   and a `preview.png` (640×400: the editor's preview — *Export › For the KDE Store* makes one).
3. Add an entry to `gallery/index.json`: `folder`, `name`, `author`, `description`, `dark`, and `files` (the
   `theme.toml` and the wallpaper).
4. Open a pull request. CI checks that every gallery theme loads and is readable.

Only those files are downloaded; the theme is built on each person's computer, so no scripts are shared.

## Translate

Translations are gettext `.po` files in [`src/kdecustomizer/locale/`](src/kdecustomizer/locale/). To add a language,
copy `de.po` to `<language code>.po` (e.g. `fr.po`), change the `Language:` line, and fill in each `msgstr`. Keep
`{…}` placeholders and keyboard shortcuts as they are. Try it with `KDEC_LANG=fr kdec-gui`. After code changes,
`python -m kdecustomizer.i18n --update` adds new strings to every file (empty, to translate).

## Working on the code

```sh
git clone https://github.com/RJCogburn/kde-customizer
cd kde-customizer
pip install -e '.[gui,ai,test]'
QT_QPA_PLATFORM=offscreen pytest -q
```

- Generators (`src/kdecustomizer/generators/`) are pure functions `Theme -> str`; keep logic out of the CLI and GUI.
- Add a test with every generator or feature change. Tests never touch your desktop (temporary `HOME`, stand-ins for
  `pkexec`, `plasma-apply-*`, `qdbus6`…); please keep it that way.
- Test generator changes with `kdec apply --dry-run`, not on your live desktop.
- Add user-facing changes to `CHANGELOG.md` under "Unreleased".
- `CLAUDE.md` describes the architecture in detail.

CI runs the suite and builds every example theme on each pull request.

By contributing you agree that your work is released under the project's license (GPL-3.0-or-later).
