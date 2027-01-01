# wofi-glassmorphism

A translucent glass-inspired theme for [wofi](https://hg.sr.ht/~scoopta/wofi), the Wayland application launcher. Written for GTK3 CSS, not browser CSS. The theme uses symbolic colors, soft borders, depth, selected-row contrast and short color transitions. Actual backdrop blur is entirely compositor-dependent; a translucent background alone is not blur.

![Illustrative theme preview](preview.png)

The preview is illustrative; the repository's automated checks use the real GTK3 CSS parser without a display. They do not certify the appearance on any particular compositor.

## Install or preview changes

Install Wofi through your distribution package manager, then clone this repository:

```sh
git clone https://github.com/ziuus/wofi-glassmorphism.git
cd wofi-glassmorphism
bash install.sh --dry-run
bash install.sh
```

The dry run changes nothing. Installation copies only `config` and `style.css` to `$XDG_CONFIG_HOME/wofi` (default `~/.config/wofi`). Other Wofi files, system packages, compositor settings, services and keybindings are not changed. Existing regular files are saved together under the reported `.glassmorphism-backup.*` path. An unchanged reinstallation is a no-op; symlink or nonregular targets are refused. If a replacement fails, the installer attempts to restore any file it just replaced and retains the backup. A crash or unrelated concurrent editor can still require manual recovery. The installer uses an exclusive directory lock; if interrupted irrecoverably, inspect the lock and retained backups, and remove the stale lock only after confirming no install is running.

To restore previous custom files, inspect the printed backup directory and copy the files you want back into the Wofi config directory. The backup contains only files that existed before that installation. Don't overwrite newer edits without reviewing them first.

Launch manually:

```sh
wofi --show drun
```

Wofi loads the `stylesheet=style.css` value relative to its config directory, so a custom `XDG_CONFIG_HOME` is supported. On an incompatible compositor see the upstream `wofi(1)` guidance about normal-window mode. There is no automatic compositor configuration or blur detection. Refer to your compositor's own documentation for blur support and configuration.

## Customize

Edit `styles/style.css` (source) or the installed `style.css`. All palette colors are GTK3 symbolic color definitions at the top. For example:

```css
@define-color glass_bg rgba(15, 15, 20, 0.72);
@define-color glass_border rgba(255, 255, 255, 0.12);
@define-color accent #89b4fa;
@define-color accent_dim rgba(137, 180, 250, 0.18);
@define-color accent_border rgba(137, 180, 250, 0.30);
```

Change the accent and its related colors together. JetBrains Mono, Fira Code and Noto Sans are optional font preferences; GTK provides fallbacks. `config` contains Wofi's application mode, dimensions, matching, image size and GTK dark preference. Geometry/color styling is in CSS; the config uses documented snake-case options. See [wofi(5)](https://man.archlinux.org/man/wofi.5.en) and [wofi(7)](https://man.archlinux.org/man/wofi.7.en).

## Tests

On Linux with Python 3 and the GTK3 runtime library installed:

```sh
python3 -m unittest discover -s tests -v
bash -n install.sh
```

The checker calls native `GtkCssProvider` through Python's ctypes (no window/display needed) and fails on GTK diagnostics. The installer tests execute the real Bash script in disposable HOME/XDG paths with mocked `wofi` and a restricted PATH; they verify exact files, dry-run behavior, paired backups, rollback and refusal of symlink/nonregular targets. No Wofi or compositor is launched. Visual blur, input interactions on real Wayland and support for any particular Wofi/compositor combination still need a native user-session check.

MIT ([LICENSE](LICENSE)).
