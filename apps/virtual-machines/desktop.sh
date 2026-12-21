#!/usr/bin/env bash
set -euo pipefail
id desktop
pacman -Sy --needed --noconfirm archlinux-keyring
pacman -Syu --needed --noconfirm plasma-desktop plasma-workspace breeze sddm xorg-server xorg-xauth mesa dolphin konsole noto-fonts qemu-guest-agent firefox
test -s /usr/share/wayland-sessions/plasma.desktop
install -d /etc/sddm.conf.d
printf "%s\n" "[Autologin]" "User=desktop" "Session=plasma.desktop" > /etc/sddm.conf.d/10-desktop.conf
systemctl enable qemu-guest-agent.service sddm.service
systemctl set-default graphical.target
