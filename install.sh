#!/bin/sh
set -eu

release_url=https://github.com/mrabadi/OfficeZoo/releases/latest/download/install-officezoo.pyz
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 1' HUP INT TERM

installer="$tmp/install-officezoo.pyz"
curl --disable --fail --silent --show-error --location --retry 2 --connect-timeout 15 \
    --proto '=https' --proto-redir '=https' --output "$installer" "$release_url"
python3 "$installer" "$@"
