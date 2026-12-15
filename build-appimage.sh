#!/bin/sh
# Builds Chance-x86_64.AppImage from this folder.
# Needs: mksquashfs (squashfs-tools) and the AppImage type2 runtime
# (https://github.com/AppImage/type2-runtime/releases, file "runtime-x86_64").
# Usage: ./build-appimage.sh [path/to/runtime-x86_64]
set -e
cd "$(dirname "$0")"
RUNTIME="${1:-runtime-x86_64}"
[ -f "$RUNTIME" ] || { echo "AppImage runtime not found: $RUNTIME" >&2; exit 1; }
ID=io.github.goliv04053.Chance
A=build/Chance.AppDir
rm -rf $A
mkdir -p $A/usr/share/chance-gtk $A/usr/share/applications $A/usr/share/metainfo
cp -r chance $A/usr/share/chance-gtk/
find $A -name __pycache__ -prune -exec rm -rf {} +
cp packaging/AppRun $A/AppRun && chmod +x $A/AppRun
cp packaging/$ID.desktop $A/
cp packaging/$ID.desktop $A/usr/share/applications/
cp packaging/$ID.metainfo.xml $A/usr/share/metainfo/
for d in chance/data/icons/hicolor/*/apps; do
    size=$(basename "$(dirname "$d")")
    mkdir -p $A/usr/share/icons/hicolor/$size/apps
    cp $d/$ID* $A/usr/share/icons/hicolor/$size/apps/
done
# the AppImage's own icon: the scalable SVG, and a PNG for .DirIcon
cp chance/data/icons/hicolor/scalable/apps/$ID.svg $A/$ID.svg
cp chance/data/icons/hicolor/256x256/apps/$ID.png $A/.DirIcon
rm -f build/chance.squashfs Chance-x86_64.AppImage
mksquashfs $A build/chance.squashfs -root-owned -noappend -comp zstd -quiet
cat "$RUNTIME" build/chance.squashfs > Chance-x86_64.AppImage
chmod +x Chance-x86_64.AppImage
echo "OK: Chance-x86_64.AppImage"
