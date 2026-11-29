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
