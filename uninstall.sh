#!/bin/sh
# Remove ROG Audio Wizard for Linux (current user)
systemctl --user disable --now rog-audio-wizard.service 2>/dev/null
rm -f "$HOME/.config/systemd/user/rog-audio-wizard.service" \
      "$HOME/.config/pipewire/pipewire.conf.d/90-rog-audio-wizard.conf" \
      "$HOME/.local/bin/rog-audio-wizard" "$HOME/.local/bin/rog-audio-wizard-ctl" \
      "$HOME/.local/share/applications/rog-audio-wizard.desktop" \
      "$HOME/.local/share/icons/hicolor/128x128/apps/rog-audio-wizard.png"
rm -rf "$HOME/.local/lib/rog-audio-wizard" "$HOME/.config/rog-audio-wizard"
systemctl --user daemon-reload
systemctl --user restart pipewire.service pipewire-pulse.service wireplumber.service 2>/dev/null
echo "Removed. Sound now goes straight to the speakers again."
