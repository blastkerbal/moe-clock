#!/usr/bin/env bash
# User-level Moe Clock install. Does not use sudo.
# Copies the extension and settings app into ~/.local, compiles schemas,
# downloads theme digits, and enables the extension with gsettings.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UUID="moe-clock@tomo.local"
EXT_DEST="${HOME}/.local/share/gnome-shell/extensions/${UUID}"
APP_DEST="${HOME}/.local/share/moe-clock"
DESKTOP_DEST="${HOME}/.local/share/applications/local.tomo.MoeClock.desktop"
ICON_DEST="${HOME}/.local/share/icons/hicolor/256x256/apps/local.tomo.MoeClock.png"
UNINSTALL_DEST="${HOME}/.local/bin/moe-clock-uninstall.sh"

need() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "moe-clock: required command not found: $1" >&2
    exit 1
  fi
}

need python3
need glib-compile-schemas
need gsettings

if ! python3 -c "import PIL" >/dev/null 2>&1; then
  echo "Installing Pillow for this user (needed to convert theme GIFs to PNG)..."
  python3 -m pip install --user Pillow
fi

mkdir -p "${EXT_DEST}/schemas" \
  "${APP_DEST}" \
  "$(dirname "${DESKTOP_DEST}")" \
  "$(dirname "${ICON_DEST}")" \
  "$(dirname "${UNINSTALL_DEST}")"

cp "${ROOT}/ext/extension.js" "${ROOT}/ext/prefs.js" "${ROOT}/ext/metadata.json" "${EXT_DEST}/"
cp "${ROOT}/ext/schemas/org.gnome.shell.extensions.moe-clock.gschema.xml" "${EXT_DEST}/schemas/"
glib-compile-schemas "${EXT_DEST}/schemas"

echo "Downloading Moe-Counter theme digits..."
"${ROOT}/fetch-themes" --out "${EXT_DEST}/themes"

cp "${ROOT}/app/moe-clock.py" "${APP_DEST}/moe-clock.py"
chmod +x "${APP_DEST}/moe-clock.py" "${ROOT}/app/moe-clock-uninstall.sh"
cp "${ROOT}/app/moe-clock-uninstall.sh" "${UNINSTALL_DEST}"
chmod +x "${UNINSTALL_DEST}"
cp "${ROOT}/app/local.tomo.MoeClock.png" "${ICON_DEST}"

# The desktop file uses @HOME@ so the repo is not tied to one username.
python3 - "${ROOT}/app/local.tomo.MoeClock.desktop" "${DESKTOP_DEST}" "${HOME}" <<'PY'
import pathlib, sys
src, dest, home = sys.argv[1:]
text = pathlib.Path(src).read_text(encoding="utf-8")
if "@HOME@" not in text:
    raise SystemExit("desktop file is missing the @HOME@ placeholder")
pathlib.Path(dest).write_text(text.replace("@HOME@", home), encoding="utf-8")
PY

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "${HOME}/.local/share/applications" || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "${HOME}/.local/share/icons/hicolor" || true
fi

enable_extension() {
  python3 - "${UUID}" <<'PY'
import subprocess, sys

uuid = sys.argv[1]
schema = "org.gnome.shell"

def run(args, check=True):
    return subprocess.run(args, check=check, capture_output=True, text=True)

def get(key):
    return run(["gsettings", "get", schema, key]).stdout.strip()

def parse_strv(raw):
    raw = raw.strip()
    if raw.startswith("@as "):
        raw = raw[4:].strip()
    if raw == "[]":
        return []
    if not (raw.startswith("[") and raw.endswith("]")):
        raise SystemExit(f"unexpected gsettings value: {raw}")
    body = raw[1:-1].strip()
    if not body:
        return []
    items = []
    for part in body.split(","):
        part = part.strip()
        if len(part) >= 2 and part[0] == part[-1] and part[0] in "'\"":
            items.append(part[1:-1])
        elif part:
            items.append(part)
    return items

def format_strv(items):
    if not items:
        return "@as []"
    return "[" + ", ".join("'" + item.replace("'", "") + "'" for item in items) + "]"

try:
    schemas = run(["gsettings", "list-schemas"]).stdout.splitlines()
    if schema not in schemas:
        print(
            "org.gnome.shell is not installed here, so the extension was not enabled.",
            file=sys.stderr,
        )
        print(
            "After logging into GNOME, run ./install.sh again. "
            "That adds the extension to enabled-extensions without replacing the rest of the list.",
            file=sys.stderr,
        )
        sys.exit(2)

    enabled = parse_strv(get("enabled-extensions"))
    if uuid not in enabled:
        enabled.append(uuid)
        run(["gsettings", "set", schema, "enabled-extensions", format_strv(enabled)])
        print(f"Enabled {uuid} via gsettings.")
    else:
        print(f"{uuid} is already in enabled-extensions.")

    disabled_probe = run(["gsettings", "get", schema, "disabled-extensions"], check=False)
    if disabled_probe.returncode == 0:
        disabled = parse_strv(disabled_probe.stdout.strip())
        if uuid in disabled:
            disabled = [item for item in disabled if item != uuid]
            run(["gsettings", "set", schema, "disabled-extensions", format_strv(disabled)])
            print(f"Removed {uuid} from disabled-extensions.")

    user_ext = run(["gsettings", "get", schema, "disable-user-extensions"], check=False)
    if user_ext.returncode == 0 and user_ext.stdout.strip() == "true":
        print(
            "User extensions are turned off (disable-user-extensions is true). "
            "Turn them on in Extensions or GNOME Settings so Moe Clock can run.",
            file=sys.stderr,
        )
except subprocess.CalledProcessError as exc:
    detail = (exc.stderr or exc.stdout or str(exc)).strip()
    print(f"gsettings could not enable {uuid}: {detail}", file=sys.stderr)
    sys.exit(1)
PY
}

enable_status=0
enable_extension || enable_status=$?

cat <<EOF

Moe Clock is installed for this user.
  Extension:  ${EXT_DEST}
  Settings:   ${APP_DEST}/moe-clock.py
  Uninstall:  ${UNINSTALL_DEST}

Log out and back in so GNOME Shell loads the extension.
On Wayland that logout is required; restarting the shell is not enough.
Then open Moe Clock from the app grid, or from the extension's preferences.
EOF

if [[ "${enable_status}" -ne 0 ]]; then
  echo "The files are installed. Enabling the extension with gsettings did not finish in this session." >&2
  exit "${enable_status}"
fi
