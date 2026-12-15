#!/bin/sh
# Builds Chance-x86_64.AppImage from this folder.
# Needs: mksquashfs (squashfs-tools) and the AppImage type2 runtime
# (https://github.com/AppImage/type2-runtime/releases, file "runtime-x86_64").
# With zsyncmake (package zsync) it also writes Chance-x86_64.AppImage.zsync.
# Usage: ./build-appimage.sh [path/to/runtime-x86_64]
#
# The AppImage carries update information for AppImage managers such as Gear Lever:
# they look for the newest GitHub release of this repository and compare its
# Chance-x86_64.AppImage.zsync with the installed file. Publish both files in each
# release. To point it elsewhere, set UPDATE_INFORMATION (empty turns it off).
set -e
cd "$(dirname "$0")"
RUNTIME="${1:-runtime-x86_64}"
[ -f "$RUNTIME" ] || { echo "AppImage runtime not found: $RUNTIME" >&2; exit 1; }
ID=io.github.goliv04053.Chance
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' chance/__init__.py)
UPDATE_INFORMATION="${UPDATE_INFORMATION-gh-releases-zsync|goliv04053|chance-gtk|latest|Chance-*x86_64.AppImage.zsync}"
A=build/Chance.AppDir
rm -rf $A
mkdir -p $A/usr/share/chance-gtk $A/usr/share/applications $A/usr/share/metainfo
cp -r chance $A/usr/share/chance-gtk/
find $A -name __pycache__ -prune -exec rm -rf {} +
cp packaging/AppRun $A/AppRun && chmod +x $A/AppRun
# the version goes in the desktop file, where AppImage managers show it
sed "/^\[Desktop Entry\]/a X-AppImage-Version=$VERSION" packaging/$ID.desktop > $A/$ID.desktop
cp $A/$ID.desktop $A/usr/share/applications/
cp packaging/$ID.metainfo.xml $A/usr/share/metainfo/
for d in chance/data/icons/hicolor/*/apps; do
    size=$(basename "$(dirname "$d")")
    mkdir -p $A/usr/share/icons/hicolor/$size/apps
    cp $d/$ID* $A/usr/share/icons/hicolor/$size/apps/
done
# the AppImage's own icon: the scalable SVG, and a PNG for .DirIcon
cp chance/data/icons/hicolor/scalable/apps/$ID.svg $A/$ID.svg
cp chance/data/icons/hicolor/256x256/apps/$ID.png $A/.DirIcon
rm -f build/chance.squashfs Chance-x86_64.AppImage Chance-x86_64.AppImage.zsync
mksquashfs $A build/chance.squashfs -root-owned -noappend -comp zstd -quiet
cat "$RUNTIME" build/chance.squashfs > Chance-x86_64.AppImage
chmod +x Chance-x86_64.AppImage
if [ -n "$UPDATE_INFORMATION" ]; then
    python3 tools/update_info.py Chance-x86_64.AppImage "$UPDATE_INFORMATION"
    if command -v zsyncmake >/dev/null; then
        zsyncmake -u Chance-x86_64.AppImage -o Chance-x86_64.AppImage.zsync Chance-x86_64.AppImage >/dev/null
        echo "OK: Chance-x86_64.AppImage.zsync"
    else
        echo "zsyncmake not found: Chance-x86_64.AppImage.zsync not made (package zsync)" >&2
    fi
fi
echo "OK: Chance-x86_64.AppImage $VERSION"
