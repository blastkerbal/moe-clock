# Moe Clock

Moe Clock is a GNOME Shell extension that draws the lock screen clock and the top bar clock with [Moe-Counter](https://github.com/journey-ad/Moe-Counter) digit images. A GTK 4 / libadwaita app sets the theme, size, and format. After installation the clock works offline.

## Screenshots

Screenshots of the lock screen clock and the top bar clock can go here.

## Features

- Lock screen clock and top bar clock, each able to use Moe-Counter digits
- 12-hour, 24-hour, or the GNOME clock format
- Optional seconds, separately for the lock screen and the top bar
- Lock screen date line
- Top bar date text without a weekday: Month Day (`Nov 30`), Day Month (`30 Nov`), or numeric (`11/30`)
- Digit size
- Pixelated (nearest-neighbor) or smooth scaling
- A separate theme for the top bar
- Leading zero, colon, and spacing options

## GNOME versions

GNOME Shell 50, 51, and 52 (`shell-version` in `ext/metadata.json`). The extension runs in the user session and on the unlock dialog.

## Install

Requirements: GNOME Shell 50–52, Python 3, PyGObject, GTK 4, and libadwaita. `install.sh` is user-level and does not use sudo. It installs Pillow for your user if `import PIL` fails. Network access is required during install so theme digits can be downloaded.

```bash
git clone https://github.com/blastkerbal/moe-clock.git
cd moe-clock
./install.sh
```

What that does:

1. Copies `moe-clock@tomo.local` to `~/.local/share/gnome-shell/extensions/moe-clock@tomo.local`
2. Compiles the GSettings schema
3. Runs `fetch-themes`, which downloads Moe-Counter digits into that extension's `themes/` directory, converts each GIF to a PNG of its first frame, and writes `themes.json` plus 4× pixel copies
4. Installs the settings app, desktop file, and icon under `~/.local/share`, and the uninstaller to `~/.local/bin/moe-clock-uninstall.sh`
5. Enables `moe-clock@tomo.local` with `gsettings` (`org.gnome.shell` `enabled-extensions`)

Log out and back in so GNOME Shell loads the extension. On Wayland that logout is required.

Open **Moe Clock** from the app grid, or use the extension's preferences page, which launches the same app.

To download themes again later (for example after new Moe-Counter themes are added):

```bash
./fetch-themes
```

`./fetch-themes --list` prints the themes it would download. `./fetch-themes --only moebooru,miku` limits the set.

## Uninstall

```bash
~/.local/bin/moe-clock-uninstall.sh
```

That disables the extension, removes the installed files, and resets the `moe-clock` GSettings path.

## Theme images

Digit artwork comes from [Moe-Counter](https://github.com/journey-ad/Moe-Counter) by journey-ad. Moe-Counter's [MIT license](https://github.com/journey-ad/Moe-Counter/blob/master/LICENSE) covers the software and excludes theme images. Those images belong to their creators. Moe Clock downloads them when you install and does not redistribute them. This repository's `.gitignore` ignores `themes/`.

These themes are skipped because they are NSFW: `booru-lewd`, `booru-qualityhentais`, `gelbooru-h`, `moebooru-h`, `rule34`, `e621`, `cat-girls-yay`.

## Layout

| Path | Role |
| --- | --- |
| `ext/` | GNOME Shell extension (`extension.js`, `prefs.js`, `metadata.json`, `schemas/`) |
| `app/moe-clock.py` | Settings app |
| `app/local.tomo.MoeClock.desktop` | Desktop entry (`@HOME@` is replaced by `install.sh`) |
| `app/local.tomo.MoeClock.png` | App icon |
| `app/moe-clock-uninstall.sh` | Uninstaller |
| `build_assets.py` | `fetch-themes` implementation |
| `fetch-themes` | Downloads and converts theme digits |
| `install.sh` | User-level installer |

## License

Moe Clock itself is [MIT](LICENSE), copyright 2026 blastkerbal. Theme art is not included under that license.
