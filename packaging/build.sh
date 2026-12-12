#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
version=$(cat "$root/officezoo/version.txt")
dpkg --validate-version "$version"

staging=$(mktemp -d)
trap 'rm -rf -- "$staging"' EXIT
trap 'exit 1' HUP INT TERM
package="$staging/package"

install -d -m 0755 "$package/DEBIAN" "$package/usr/lib/officezoo/officezoo"
for source in "$root"/officezoo/*.py "$root"/officezoo/*.json "$root/officezoo/version.txt"; do
    install -m 0644 "$source" "$package/usr/lib/officezoo/officezoo/"
done

desktop="$package/usr/share/applications/com.github.mrabadi.OfficeZoo.desktop"
install -D -m 0755 "$root/packaging/officezoo" "$package/usr/bin/officezoo"
install -D -m 0644 "$root/packaging/com.github.mrabadi.OfficeZoo.desktop" "$desktop"
(
    cd "$root"
    python3 -B - <<'PY'
from officezoo.core import load_catalog

apps = tuple(item for item in load_catalog() if not item.is_launcher)
print("Actions=" + "".join(f"{app.id};" for app in apps))
for app in apps:
    print(f"\n[Desktop Action {app.id}]")
    print(f"Name={app.name}")
    print(f"Exec=/usr/bin/gtk-launch {app.desktop_id}")
    print(f"Icon={app.icon}")
PY
) >> "$desktop"
install -D -m 0644 "$root/assets/officezoo.png" \
    "$package/usr/share/icons/hicolor/512x512/apps/officezoo.png"

cat > "$package/DEBIAN/control" <<EOF
Package: officezoo
Version: $version
Section: utils
Priority: optional
Architecture: all
Maintainer: OfficeZoo <mrabadi@users.noreply.github.com>
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, libgtk-3-bin, apt, dpkg, ca-certificates, pkexec | policykit-1, desktop-file-utils, hicolor-icon-theme
Homepage: https://github.com/mrabadi/OfficeZoo
Description: Launcher and updater for the OfficeZoo apps
 Open the OfficeZoo desktop apps in one place and check their GitHub
 releases for new versions.
EOF

deb="officezoo_${version}_all.deb"
dpkg-deb --root-owner-group -Zgzip --build "$package" "$staging/$deb"

mkdir -p "$root/dist"
mv -- "$staging/$deb" "$root/dist/"
printf '%s\n' "$root/dist/$deb"
