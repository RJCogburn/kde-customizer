# Changelog

What changed in each release of KDE Customizer. Downloads for every version are on the
[releases page](https://github.com/RJCogburn/kde-customizer/releases).

## Unreleased

- **Install Kvantum from the app:** most themes also style apps with Kvantum, which comes from your distribution
  (it can't be bundled: every Qt app loads it, so it must match the system's Qt). When it's missing, the start page
  says so on first start, and *Install Kvantum* (start page, Apply window, Desktop › App style) installs it with
  your package manager after asking for your password (Arch, Debian/Ubuntu, Fedora, openSUSE). Setup check has an
  *Install* button for Kvantum, Plymouth, Flatpak and Papirus icons.

## 0.1.36 — 2026-11-30

- **Panel keeper uses less CPU:** it reads the display connectors in /sys every 10 seconds and asks KScreen
  and Plasma only while a monitor is coming, going or settling, or once a minute (was every 10 seconds). About an
  eighth of the CPU time it used before.

## 0.1.35 — 2026-11-29

- **Share in the gallery** (Export menu, `kdec gallery --share`): with the GitHub CLI signed in it opens the pull
  request for you; otherwise it saves the folder and opens a pre-filled "Theme for the gallery" form.
- **Crash reports:** an unexpected error shows what happened, is logged (`~/.local/state/kde-customizer/crash.log`)
  and offers *Report on GitHub* with the bug form filled in (you check it and press Submit).
- **Flatpak:** `io.github.RJCogburn.KDECustomizer`, built by CI and attached to releases; inside the sandbox the
  host's KDE tools are reached through flatpak-spawn, and your normal folders are used.
- **Translations:** the app can be translated (gettext .po files); German and Spanish for the start page, toolbar
  and sections to begin with.
- **Window tiling layouts** (`[tiling]`, Panels): KWin's tile layout for each monitor, e.g. 25/50/25 for a wide center.
- **Heroic Games Launcher** theme (Lutris and other GTK launchers already follow the KDE colors).
- **Real screenshots for previews** (Export menu, `kdec screenshot`): a capture of your desktop replaces the drawn
  preview on the start page, in the gallery and in the Global Theme's pictures.
- **See-through terminals** (`[terminals]`, Desktop › Other apps): opacity and blur for Konsole, kitty, Ghostty and
  Alacritty.
- **Desktop widgets** (`[desktop_widgets]`, Panels): clock, CPU, memory, network, media player, notes, weather on the
  desktop with Replace panels.
- **Sync themes** (start page, `kdec sync`): a synced folder (Nextcloud, Syncthing…) or a git repository, optionally
  after each save.

## 0.1.34 — 2026-11-29

- **Panels on any monitor, and a wallpaper per monitor:** each panel has a Monitor setting (with Replace panels),
  and the second to fourth monitors can have their own wallpaper. From my desktop now reads every monitor's panels
  and wallpapers.
- **Keyboard and RGB lighting** (`[lighting]`, Effects): a be quiet! Dark Mount keyboard and OpenRGB devices in the
  accent or any color (steady, breathing or a wave); switches with light/dark; *Try it now* button.
- **What's new** after an update: the release notes since the version you had, shown once.
- **Theme gallery** (start page, `kdec gallery`): browse and install themes other people shared; four to start.
- **Accessible version** of any theme (Colors, `kdec accessible`): text contrast 7:1, larger fonts and cursor,
  solid outlined panels, calmer motion.
- **More apps:** Discord (Vesktop / Vencord / BetterDiscord), Spotify (Spicetify), Obsidian and Telegram themes; a
  Starship prompt palette and fastfetch colors.
- **Boot menu** (`[boot_menu]`, opt-in): Limine or GRUB in the theme's colors, with the same admin prompt as the
  boot splash.
- **Theme playlist** (start page, `kdec playlist`): themes take turns every hour, 6 hours, day or week.
- **Wallpaper through the day** (`[day_wallpaper]`, Effects): pictures for dawn, day, dusk and night, faded
  into each other.
- **Fonts travel with the theme:** fonts from the Google Fonts collection are bundled when building and installed
  where missing (`[fonts] bundle`).
- The AppImage now starts the newer command-line commands (`update`, `ai-setup`…) instead of the window.

## 0.1.33 — 2026-11-29

- **The version is easy to find:** in the window title, next to the name on the start page, and on a version button
  at the right of the toolbar that opens **About** (what's new, links, *Copy version info* for bug reports).
  `kdec --version` on the command line.
- **Update from inside the app:** *About › Check for updates*, the start-page notice or the toolbar's “Update to …”
  button downloads the new version, checks it against the release's checksums and replaces this copy (AppImage in
  place, the `.tar.gz` install, or the `.deb` / `.rpm` / Arch package through the package manager), then offers to
  restart. `kdec update [--check]` does the same. The daily new-version check now covers the packages too.

## 0.1.32 — 2026-11-29

- **Use any AI.** Design with AI now works with command-line agents (Claude Code, OpenAI Codex CLI, Gemini CLI,
  GitHub Copilot CLI, opencode, or any command you enter), AI services (Claude, Gemini, OpenAI, OpenRouter) and
  models on your own computer (Ollama, LM Studio, llama.cpp, or any OpenAI-compatible server).
- **First-run AI setup:** the start page and the AI box offer “Choose an AI…”; the window shows which AIs are ready on
  this computer, picks the best one, lists a local server's models and has a Test button.
- `kdec ai-setup` lists the choices and saves one (`--use`); the GUI and `kdec ai` share the choice
  (`~/.config/kdecustomizer/ai.json`). `kdec ai` uses it by default. `kdec doctor` reports which AIs are ready.

## 0.1.31 — 2026-11-29

- **Panels stay on their own monitor**: when a monitor goes to sleep it can disconnect, and Plasma moves its panel
  to another screen and leaves it there (two panels on one screen). The new panel keeper puts each panel back once
  its monitor returns; panels you move yourself stay where you put them. Turn it on in Panels › Multiple monitors
  or with `kdec panel-keeper on`. It's a setting of your computer, not part of a theme.

## 0.1.30 — 2026-11-29

- **System sounds**: a theme can bring its own sound theme, synthesized to fit the palette (login and logout,
  notifications, warnings, errors, devices, battery, trash, screenshots) in a soft, crisp, retro or ambient voice;
  or use your own sound files, or pick an installed sound theme. Listen to each one in the new **Effects** section.
- **Window animations**: windows can pop, slide, zoom or glitch open and closed, and you can choose the minimize
  and desktop-switch effects, wobbly windows and how long every animation takes. The Effects section plays a
  preview.
- **Animated wallpaper**: drifting aurora clouds, rising particles, a scanning grid or rolling waves in the theme's
  colors. It follows light/dark switching and stands still while a window is maximized.
- **Kate, KWrite and KDevelop** get a matching editor color theme.
- **Neovim, Helix and JetBrains IDEs** get matching editor themes too (where installed).
- **Lock screen**: its background (the theme's picture, the animated wallpaper or the palette color), clock, media
  controls, and when the screen locks.
- **Busy cursor**: generated cursors can have a new spinner in your colors (a turning ring, orbiting dots or
  spreading rings) instead of the base theme's.
- With light and dark versions, the wallpaper can have a second picture for the other version.
- Apply can leave sounds, animations, editors and the lock screen alone this time (`--no-sounds`,
  `--no-animations`, `--no-editors`, `--no-lock`),
  and Undo Apply puts them back.

## 0.1.29 — 2026-11-28

- **A login screen of its own for SDDM**: with SDDM, the login screen is now built from your palette (clock,
  user picker, password box, session and keyboard layout, sleep/restart/shut down) and needs nothing but SDDM,
  where before it needed plasma-desktop's Breeze theme. `[login_screen] sddm_theme = "breeze"` (or Desktop ›
  Login screen › SDDM theme) keeps the old look. It is also exported for the KDE Store's "SDDM Login Themes".

## 0.1.28 — 2026-11-28

- A changelog: `CHANGELOG.md` lists what changed in every release, and release notes on GitHub now come from it.
- Every push and pull request is now tested: the test suite runs and every example and starter theme is built.

## 0.1.27 — 2026-11-28

- New starter **Star Citizen – Unofficial**: deep navy with HUD-cyan accents, a 4K wallpaper and launcher emblem
  from the official Star Citizen Fankit, and a hand-drawn icon set (folders with open, drag and locked states, a
  trash that turns red when full, terminal, browser, settings). The Fankit assets belong to CIG and are not
  covered by the GPL; see the starter's NOTICE.txt.
- Starters can bring their own files. Opening one copies it into your themes folder as a saved theme.
- Changed icons show up right after re-applying a theme, without restarting Plasma.
- More icon names: open states of the special folders, `folder-drag-accept`, `folder-home`, Konsole.

## 0.1.26 — 2026-11-28

- Updated README screenshots.

## 0.1.25 — 2026-11-28

- **Your own icons**: point a theme at a folder of `<icon-name>.svg|png` files and they go on top of the
  generated set (`kdec icons --custom DIR`).
- **Icon Names** window and `kdec icon-names`: every icon name, what it's for, and warnings for typos.
- The wallpaper is installed as a Plasma wallpaper package, so it survives a layout reset in System Settings
  instead of turning back into Breeze's default.
- Global themes carry their own preview pictures in System Settings.
- Failed Applies are explained in plain words.
- The Apply summary says when no admin password will be needed.
- Installed themes show "changed since installed" with an Update button.
- Undo Apply can go back to earlier restore points.
- Find a setting (Ctrl+F), color-blindness preview, a notice when a new release is out (AppImage and
  tarball), and export for the KDE Store.
- Faster: cached icon lookups, icon previews built in the background, shared wallpaper scaling, faster
  cursor builds.

## 0.1.24 — 2026-11-28

- Editor sections are a sidebar, all visible at any window width.
- Unsaved changes are kept while you edit; the start page offers to recover them after a crash.
- Apply lists what will change, with a checkbox per part to leave alone this time (remembered per theme).
  On the command line: `kdec apply --skip PART`.
- **Compare with my desktop**: your current desktop and the theme side by side, with a draggable divider.
- **Setup check** (`kdec doctor`): which optional tools are installed, with install commands for your distro.
- Install a shared theme from a `.tar.gz`, also by drag and drop. It is rebuilt on your machine; the
  archive's own install script never runs.
- Colors › Variations: nearby palettes to pick from, all readable.
- Fixed: the login screen was skipped when both Plasma Login Manager and SDDM were present.

## 0.1.23 — 2026-11-28

- Start page layout fixes: no gap under recent themes, no needless scrollbar, columns fill the width.

## 0.1.22 — 2026-11-27

- Fixed the start page refreshing before thumbnails finished loading.

## 0.1.21 — 2026-11-27

- Updated README screenshot.

## 0.1.20 — 2026-11-27

- **Start page** with recent themes and nine starting points (5 dark, 4 light).
- Undo and redo for every edit, AI changes included.
- A problems strip above the editor (contrast, missing themes) that links to the setting to fix.
- Apply shows a step-by-step checklist, then asks **"Keep these changes?"** and undoes them after 20 seconds
  unless you keep them.
- **Installed themes** manager and `kdec installed [--remove NAME]`.
- **Colors from an image** (GUI button, `kdec palette`).

## 0.1.19 — 2026-11-25

- **Undo an install**: every Apply saves a restore point first. `kdec revert` or "Undo Apply" goes back.
- **Light and dark**: build the opposite variant from the same colors and let Plasma switch on its day/night
  schedule. GTK 4, kitty, Ghostty, Alacritty, Konsole and Firefox follow along.
- **Firefox and Thunderbird** in the theme's colors.
- **AI wallpaper** in the theme's palette (`kdec wallpaper`, or "Make…" in the editor), using your local image AI.
- 12 more tweak presets.

## 0.1.18 — 2026-11-24

- Choose the image AI's checkpoint for icons (Fooocus, A1111/Forge, ComfyUI), or let it pick one.

## 0.1.17 — 2026-11-24

- AI icon cut-outs use a segmentation model when one is available. Raw renders are kept, so backgrounds can be
  re-cut without the GPU.

## 0.1.16 — 2026-11-24

- **Terminals and editors**: kitty, Alacritty, WezTerm, Ghostty and VS Code themes, wherever they're installed.
- **Restyled app icons**: every app icon's background plate redrawn in the theme's colors, logos kept.
- New themes live in `~/Documents/KDE Themes/<Name>/`.
- Fixed: AI-made app icons never showed up in KDE.

## 0.1.15 — 2026-11-24

- **Boot splash**: a Plymouth theme in the palette, with a working disk-unlock prompt.

## 0.1.14 — 2026-11-24

- **GTK 4 / libadwaita** apps in the theme's colors.

## 0.1.13 — 2026-11-24

- Automated test suite.
- Arch package: added the missing `qt6-svg` dependency.

## 0.1.12 — 2026-11-24

- **SDDM** login screen support.
- More tweak presets.

## 0.1.11 — 2026-11-24

- Preview shows the calendar, system tray and dialog popups.

## 0.1.10 — 2026-11-24

- Tweaks editor and a launcher menu preview.

## 0.1.9 — 2026-11-24

- `kdec snapshot`: start a theme from your current desktop.

## 0.1.8 — 2026-11-24

- Themed **Plasma Login** screen.

## 0.1.7 — 2026-11-24

- Generated **cursor theme** from the palette.

## 0.1.6 — 2026-11-23

- Generated **splash screen** from the palette.

## 0.1.5 — 2026-11-23

- Generated **Kvantum app style** from the palette.

## 0.1.4 — 2026-11-23

- Generated **window decoration** (Aurorae) from the palette.
- The Arch package is attached to each release (`pacman -U`).

## 0.1.3 — 2026-11-23

- Plasma style shapes: corner radius, opacity and outline.

## 0.1.2 — 2026-11-13

- Much faster icon preview (a 772 ms UI stall down to 47 ms on large icon themes).

## 0.1.1 — 2026-11-13

- Packages for every major distribution: AppImage, .deb, .rpm, .tar.gz and Arch.
- openSUSE: added the missing `libgthread` dependency.

## 0.1.0 — 2026-11-13

First release.

- One TOML file describes a whole Plasma 6 theme: colors, Plasma style, Konsole, panels, wallpaper and
  Look-and-Feel package.
- `kdec` command line and a GUI editor with a live preview.
- AI-assisted design (your Claude Code login by default; Claude, OpenAI, Gemini, OpenRouter, Ollama, LM Studio),
  from a description, reference images, PDFs, documents or links.
- Generated icon sets: a recolored base theme plus AI-made signature icons.
- Shareable exports that install without this tool.
