#!/bin/sh
# Run with: sudo sh ~/flux-pro-display/install.sh
set -e
cd "$(dirname "$0")"
pacman -S --needed --noconfirm python-pyusb
install -Dm755 flux-pro-display.py /usr/local/bin/flux-pro-display.py
install -Dm644 flux-pro-display.service /etc/systemd/system/flux-pro-display.service
systemctl daemon-reload
systemctl enable --now flux-pro-display.service
sleep 2
systemctl --no-pager status flux-pro-display.service
