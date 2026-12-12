#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
version=$(cat "$root/officezoo/version.txt")
dpkg --validate-version "$version"

staging=$(mktemp -d)
trap 'rm -rf -- "$staging"' EXIT
trap 'exit 1' HUP INT TERM
package="$staging/package"
installer="$staging/installer"

install -d -m 0755 "$package/DEBIAN" "$package/usr/lib/officezoo/officezoo"
for source in "$root"/officezoo/*.py "$root"/officezoo/*.json "$root/officezoo/version.txt"; do
    install -m 0644 "$source" "$package/usr/lib/officezoo/officezoo/"
done

install -D -m 0755 "$root/packaging/officezoo" "$package/usr/bin/officezoo"
install -D -m 0644 "$root/packaging/com.github.mrabadi.OfficeZoo.desktop" \
    "$package/usr/share/applications/com.github.mrabadi.OfficeZoo.desktop"
install -D -m 0644 "$root/assets/officezoo.png" \
    "$package/usr/share/icons/hicolor/512x512/apps/officezoo.png"

cat > "$package/DEBIAN/control" <<EOF
Package: officezoo
Version: $version
Section: utils
Priority: optional
Architecture: all
Maintainer: OfficeZoo <mrabadi@users.noreply.github.com>
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, apt, dpkg, ca-certificates, pkexec | policykit-1, desktop-file-utils, hicolor-icon-theme
Homepage: https://github.com/mrabadi/OfficeZoo
Description: Launcher and updater for the OfficeZoo apps
 Open the OfficeZoo desktop apps in one place and check their GitHub
 releases for new versions.
EOF

deb="officezoo_${version}_all.deb"
dpkg-deb --root-owner-group -Zgzip --build "$package" "$staging/$deb"

install -d -m 0755 "$installer"
cp -R "$package/usr/lib/officezoo/officezoo" "$installer/"
install -m 0644 "$root/packaging/installer-entry.py" "$installer/__main__.py"
python3 -m zipapp "$installer" --compress --python '/usr/bin/env python3' \
    --output "$staging/install-officezoo.pyz"

test "$(python3 "$staging/install-officezoo.pyz" --version)" = "OfficeZoo $version"
mkdir -p "$root/dist"
mv -- "$staging/$deb" "$staging/install-officezoo.pyz" "$root/dist/"
printf '%s\n' "$root/dist/$deb" "$root/dist/install-officezoo.pyz"
