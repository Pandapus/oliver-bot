#!/usr/bin/env bash
# Builds the .deb. Runs on Linux only. The package carries its own Python, so it
# does not depend on, or change, the one that comes with Ubuntu.
set -euo pipefail
cd "$(dirname "$0")/.."

name=oliver-connection-test
version=$(uv version --short)
root=build/deb
app=$root/opt/$name
rm -rf build dist
mkdir -p "$app" "$root/DEBIAN" "$root/etc/apparmor.d" dist \
    "$root/usr/share/applications" "$root/usr/share/icons/hicolor/scalable/apps"

uv python install 3.12 --install-dir build/python --no-bin
cp -a "$(find build/python -maxdepth 1 -type d -name 'cpython-3.12.*' | head -1)" "$app/python"
python=$app/python/bin/python3
uv export --frozen --no-dev --no-emit-project --quiet -o build/requirements.txt
uv pip install --python "$python" --break-system-packages --require-hashes -r build/requirements.txt
uv pip install --python "$python" --break-system-packages --no-deps .
"$python" -m compileall -q -j 0 "$app/python/lib" || true

cat > "$app/$name" <<LAUNCHER
#!/bin/sh
exec /opt/$name/python/bin/python3 -I -m oliver.connection_test "\$@"
LAUNCHER
chmod 755 "$app/$name"

install -m 644 packaging/$name.desktop "$root/usr/share/applications/"
install -m 644 packaging/icon.svg "$root/usr/share/icons/hicolor/scalable/apps/$name.svg"
install -m 644 packaging/apparmor "$root/etc/apparmor.d/$name"
install -m 755 packaging/postinst packaging/prerm "$root/DEBIAN/"
echo "/etc/apparmor.d/$name" > "$root/DEBIAN/conffiles"
cat > "$root/DEBIAN/control" <<CONTROL
Package: $name
Version: $version
Architecture: amd64
Maintainer: Oliver project <noreply@github.com>
Installed-Size: $(du -sk "$root" | cut -f1)
Depends: $(paste -sd, packaging/depends.txt | sed 's/,/, /g')
Section: net
Priority: optional
Description: Connection test for Oliver
 Checks that Oliver's Discord account can log in, receive messages and reply.
CONTROL

dpkg-deb --root-owner-group -Zzstd --build "$root" "dist/${name}_${version}_amd64.deb"
ls -lh dist
