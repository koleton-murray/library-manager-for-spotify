#!/usr/bin/env bash
set -e

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_PATH="/Applications/Library Manager for Spotify.app"
ICON_SRC="$PROJECT_DIR/assets/icon.png"
ICONSET="/tmp/LibraryManagerForSpotify.iconset"

echo "1. Setting up Python environment..."
if [ ! -d "$PROJECT_DIR/.venv" ]; then
    python3 -m venv "$PROJECT_DIR/.venv"
fi
"$PROJECT_DIR/.venv/bin/pip" install -q --upgrade pip
"$PROJECT_DIR/.venv/bin/pip" install -q -r "$PROJECT_DIR/requirements.txt"

if [ ! -f "$PROJECT_DIR/.env" ] && [ -f "$PROJECT_DIR/.env.example" ]; then
    cp "$PROJECT_DIR/.env.example" "$PROJECT_DIR/.env"
    echo "   Created .env from .env.example — remember to add your Spotify credentials!"
fi

echo "2. Building macOS app bundle at $APP_PATH..."
rm -rf "$APP_PATH"
mkdir -p "$APP_PATH/Contents/MacOS" "$APP_PATH/Contents/Resources"

# Launcher script pointing to this cloned repo
cat <<EOF > "$APP_PATH/Contents/MacOS/launcher"
#!/usr/bin/env bash
exec "$PROJECT_DIR/run.sh"
EOF
chmod +x "$APP_PATH/Contents/MacOS/launcher" "$PROJECT_DIR/run.sh"

# Info.plist
cat <<'EOF' > "$APP_PATH/Contents/Info.plist"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>Library Manager for Spotify</string>
    <key>CFBundleDisplayName</key>
    <string>Library Manager for Spotify</string>
    <key>CFBundleIdentifier</key>
    <string>com.local.library-manager-for-spotify</string>
    <key>CFBundleVersion</key>
    <string>1.0</string>
    <key>CFBundleExecutable</key>
    <string>launcher</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
</dict>
</plist>
EOF

# Convert assets/icon.png -> AppIcon.icns
if [ -f "$ICON_SRC" ]; then
    echo "3. Generating app icon..."
    rm -rf "$ICONSET" && mkdir -p "$ICONSET"
    for size in 16 32 128 256 512; do
        sips -z $size $size "$ICON_SRC" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
        sips -z $((size*2)) $((size*2)) "$ICON_SRC" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
    done
    iconutil -c icns "$ICONSET" -o "$APP_PATH/Contents/Resources/AppIcon.icns"
    rm -rf "$ICONSET"
fi

/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP_PATH"
echo "Done! You can now open 'Library Manager for Spotify' from Applications or drag it to your Dock."
