#!/bin/sh
# ROG Audio Wizard for Linux - install for the current user.  Run WITHOUT sudo:  ./install.sh
set -e
cd "$(dirname "$0")"
if [ "$(id -u)" = 0 ]; then echo "Run as your normal user (not sudo): ./install.sh"; exit 1; fi

BIN="$HOME/.local/bin"; LIB="$HOME/.local/lib/rog-audio-wizard"
APPS="$HOME/.local/share/applications"; ICONS="$HOME/.local/share/icons/hicolor/128x128/apps"
UNIT="$HOME/.config/systemd/user"

echo "==> Checking the sound system"
if ! command -v pw-dump >/dev/null || ! pw-dump >/dev/null 2>&1; then
  echo "PipeWire is not running. This needs PipeWire (default on Ubuntu 22.10+, Fedora, Arch, Mint 22+)."
  echo "On Ubuntu 22.04 see README section 'Ubuntu 22.04'."; exit 1
fi
if command -v pactl >/dev/null && ! pactl info 2>/dev/null | grep -qi pipewire; then
  echo "Warning: the PulseAudio server is not PipeWire's. Apps may not see the new output (see README)."
fi

need=""
/usr/bin/python3 -c 'import gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk' 2>/dev/null || need="gtk"
command -v wpctl >/dev/null || need="$need wpctl"
if [ -n "$need" ]; then
  echo "==> Installing missing packages ($need) - you may be asked for your password"
  if command -v apt-get >/dev/null; then sudo apt-get install -y python3-gi gir1.2-gtk-3.0 wireplumber
  elif command -v dnf >/dev/null; then sudo dnf install -y python3-gobject gtk3 wireplumber
  elif command -v pacman >/dev/null; then sudo pacman -S --needed --noconfirm python-gobject gtk3 wireplumber
  elif command -v zypper >/dev/null; then sudo zypper --non-interactive install python3-gobject-Gdk typelib-1_0-Gtk-3_0 wireplumber
  else echo "Please install Python GTK3 bindings and wireplumber, then re-run."; exit 1; fi
fi

echo "==> Installing files"
mkdir -p "$BIN" "$LIB" "$APPS" "$ICONS" "$UNIT"
if [ "$(uname -m)" = x86_64 ]; then cp lib/ice_wizard.so "$LIB/"; else
  command -v cc >/dev/null || { echo "Not x86_64 and no C compiler: install gcc and re-run"; exit 1; }
  cc -O2 -fPIC -shared -o "$LIB/ice_wizard.so" src/ice_wizard.c -lm; fi
install -m755 rog-audio-wizard rog-audio-wizard-ctl "$BIN/"
install -m644 rog-audio-wizard.png "$ICONS/rog-audio-wizard.png"
cat > "$APPS/rog-audio-wizard.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=ROG Audio Wizard
Comment=ICEpower sound profiles for the ROG GL553VD
Exec=$BIN/rog-audio-wizard
Icon=rog-audio-wizard
Categories=AudioVideo;Audio;Settings;
Terminal=false
DESK
cat > "$UNIT/rog-audio-wizard.service" <<UNITF
[Unit]
Description=ROG Audio Wizard (ICEsound profiles on the built-in speakers)
After=pipewire.service wireplumber.service
Wants=pipewire.service

[Service]
ExecStart=$BIN/rog-audio-wizard-ctl daemon
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
UNITF

echo "==> Setting up the audio filter (PipeWire restarts once; sound may blip)"
"$BIN/rog-audio-wizard-ctl" setup
systemctl --user daemon-reload
systemctl --user enable --now rog-audio-wizard.service >/dev/null 2>&1 || true

echo
"$BIN/rog-audio-wizard-ctl" status || true
echo
echo "Done. Open 'ROG Audio Wizard' from your app menu. Default profile: Soundspace."
echo "Sound is processed exactly like Windows. If very loud content distorts at 100% volume,"
echo "turn on 'Clip protection' in the app (Windows itself has no such option)."
