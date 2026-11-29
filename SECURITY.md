# Security

KDE Customizer writes to your user configuration and, for the login screen and boot splash, runs one script as root
through `pkexec`. If you find a way for a theme (for example a shared `.tar.gz`) to run code, write outside the
places it should, or abuse that root step, please report it privately:

- use [Report a vulnerability](https://github.com/RJCogburn/kde-customizer/security/advisories/new) on GitHub.

Please don't open a public issue for security problems. Fixes go into the next release; only the latest release is
supported.
