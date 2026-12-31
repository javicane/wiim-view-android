#!/data/data/com.termux/files/usr/bin/bash
# WiiM View installer for Termux (Android).
# Installs Python, downloads server.py, registers it as a supervised service
# (auto-restart if it crashes) and adds a Termux:Boot script.
# Safe to run again: it updates server.py and keeps your setup.
#
# Usage: curl -fsSL https://raw.githubusercontent.com/javicane/wiim-view-android/main/install.sh | bash
set -e

# Everything lives inside main(), called on the last line, so bash reads the whole
# script before running anything. With "curl | bash" this keeps commands that read
# stdin (like apt prompts) from swallowing the rest of the script.
main() {

REPO_RAW="${REPO_RAW:-https://raw.githubusercontent.com/javicane/wiim-view-android/main}"
APP_DIR="$HOME/wiim-view"
SERVICE_DIR="$PREFIX/var/service/wiim-view"
BOOT_SCRIPT="$HOME/.termux/boot/wiim-view"
# Which view the boot script opens: run with VIEW=cover for the album-art view
BOOT_URL="http://localhost:8080${VIEW:+/?view=$VIEW}"

step() { printf '\n\033[1;32m==> %s\033[0m\n' "$1"; }

step "Installing packages (python, termux-services)"
# Non-interactive: never stop to ask about config files, keep the existing ones
export DEBIAN_FRONTEND=noninteractive
local apt_opts=(-y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
pkg update "${apt_opts[@]}" </dev/null
pkg install "${apt_opts[@]}" python termux-services curl </dev/null

step "Downloading server.py to $APP_DIR"
mkdir -p "$APP_DIR"
curl -fsSL "$REPO_RAW/server.py" -o "$APP_DIR/server.py.new"
mv "$APP_DIR/server.py.new" "$APP_DIR/server.py"

step "Registering the wiim-view service"
mkdir -p "$SERVICE_DIR/log"
cat > "$SERVICE_DIR/run" <<EOF
#!/data/data/com.termux/files/usr/bin/sh
# Optional: uncomment to skip auto-discovery or change the port
# export WIIM_IP=192.168.1.50
# export PORT=8080
cd "$APP_DIR"
exec python server.py 2>&1
EOF
chmod +x "$SERVICE_DIR/run"
ln -sf "$PREFIX/share/termux-services/svlogger" "$SERVICE_DIR/log/run"

step "Adding the Termux:Boot script"
mkdir -p "$(dirname "$BOOT_SCRIPT")"
cat > "$BOOT_SCRIPT" <<EOF
#!/data/data/com.termux/files/usr/bin/sh
# Runs at phone startup when the Termux:Boot app is installed.
termux-wake-lock
. "\$PREFIX/etc/profile"
sleep 10
am start -a android.intent.action.VIEW -d "$BOOT_URL"
EOF
chmod +x "$BOOT_SCRIPT"

termux-wake-lock 2>/dev/null || true

if sv status wiim-view >/dev/null 2>&1; then
  step "Restarting the running service with the new version"
  sv restart wiim-view
  sleep 2
  sv status wiim-view
  printf '\nDone. Open %s in Chrome.\n' "$BOOT_URL"
else
  printf '\n\033[1;33mAlmost done:\033[0m close Termux completely (type \033[1mexit\033[0m) and open it again.\n'
  printf 'The service starts on its own when Termux opens. Then open %s in Chrome.\n' "$BOOT_URL"
  printf 'Check it with: sv status wiim-view\n'
fi
}

main "$@"
