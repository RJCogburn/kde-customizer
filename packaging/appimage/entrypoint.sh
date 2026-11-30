#! /bin/bash
# AppImage entry point: CLI subcommands go to `kdec`, everything else opens the GUI.
#   KDE_Customizer.AppImage                     -> GUI
#   KDE_Customizer.AppImage mytheme.toml        -> GUI with that theme
#   KDE_Customizer.AppImage build mytheme.toml  -> CLI
case "${1:-}" in
    new|build|export|apply|layout|check|snapshot|ai|ai-guide|ai-setup|icons|wallpaper|revert|installed|palette|doctor|icon-names|panel-keeper|playlist|screenshot|sync|gallery|accessible|update|-h|--help|--version)
        exec {{ python-executable }} -I -m kdecustomizer.cli "$@" ;;
    *)
        exec {{ python-executable }} -I -m kdecustomizer.gui.app "$@" ;;
esac
