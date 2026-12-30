#!/bin/bash
# linux.sh PACKAGE DRIVER PICTURES [--wayland]: gives linux.py a desktop to work
# on, a window manager on a screen nobody looks at, on whatever distribution
# this is. Only on GitHub: it installs what it needs, and the app.
set -euo pipefail
[ -n "${CI:-}" ] || { echo "only on GitHub"; exit 1; }
package=$1; driver=$2; out=$3; wayland=${4:-}
as_root() { if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi; }

. /etc/os-release
echo "On $PRETTY_NAME"
# file, fonts, Mesa and libcom_err are what an image leaves out and every
# desktop has.
case " $ID ${ID_LIKE:-} " in
  *\ debian\ *)
    export DEBIAN_FRONTEND=noninteractive
    install=(as_root apt-get install -y -q --no-install-recommends)
    # A mirror that goes silent held a job for half an hour.
    echo 'Acquire { Retries "5"; http::Timeout "20"; https::Timeout "20"; };' | as_root tee /etc/apt/apt.conf.d/99-silent
    as_root apt-get update -q
    "${install[@]}" python3 file xdg-utils libglib2.0-bin dbus-x11 xvfb openbox wmctrl imagemagick sway grim fuse3 fonts-dejavu-core
    if [[ $package == *.deb ]]; then
      # It has another name from WebKitGTK 2.52 on.
      "${install[@]}" webkit2gtk-driver || "${install[@]}" webkitgtk-webdriver
      driver=$(command -v WebKitWebDriver)
    fi ;;
  *\ fedora\ *)
    dnf install -y -q python3 file xdg-utils glib2 dbus-x11 xorg-x11-server-Xvfb openbox wmctrl ImageMagick fuse3 dejavu-sans-fonts mesa-libEGL mesa-dri-drivers ;;
  *\ arch\ *)
    pacman -Syu --noconfirm --needed python file xdg-utils glib2 dbus xorg-server-xvfb openbox wmctrl imagemagick fuse3 ttf-dejavu mesa ;;
  *\ suse\ *)
    zypper -n install python3 file xdg-utils glib2-tools dbus-1-daemon dbus-1-tools dbus-1-x11 xorg-x11-server-Xvfb openbox wmctrl ImageMagick fuse3 dejavu-fonts \
      Mesa-libEGL1 Mesa-dri libcom_err2 ;;
esac
machine=
if [ -d /run/systemd/system ]; then
  machine=--machine
  # How a desktop says that it is dark.
  "${install[@]}" xdg-desktop-portal xdg-desktop-portal-gtk gsettings-desktop-schemas
  # What an adapter on USB is imitated with: a gadget of the kernel, and USB
  # over the network to plug it in.
  "${install[@]}" "linux-tools-$(uname -r)"
  modinfo usbip-vudc > /dev/null 2>&1 || "${install[@]}" "linux-modules-extra-$(uname -r)"
  for module in usbip-vudc vhci-hcd; do sudo modprobe $module; done
  sudo modprobe g_zero idVendor=0x3923 idProduct=0x709b
  sudo usbipd -D --device
  # Whoever sits at a computer may keep it awake. This account does not sit
  # there, so it is allowed in so many words, in the form of either polkit.
  # Before systemd 257 one may ask for sleep and idle together only if one may
  # hold back the lid as well.
  what=org.freedesktop.login1.inhibit-
  sudo mkdir -p /etc/polkit-1/rules.d /etc/polkit-1/localauthority/50-local.d
  echo "polkit.addRule(function (action) { if (action.id.indexOf('$what') == 0) return polkit.Result.YES; });" |
    sudo tee /etc/polkit-1/rules.d/10-awake.rules
  printf '[Awake]\nIdentity=unix-user:*\nAction=%s*\nResultAny=yes\n' $what |
    sudo tee /etc/polkit-1/localauthority/50-local.d/awake.pkla
  sudo systemctl restart polkit
  systemd-inhibit --what=idle:sleep --mode=block --who=Check --why=Check systemd-inhibit --list
fi
[[ $package == *.deb ]] || chmod +x "$driver"
mkdir -p "$out"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-$(mktemp -d)}"
# By this name programs know which parts of a desktop to ask.
export XDG_CURRENT_DESKTOP=GNOME
check=(python3 "$(dirname "$0")/linux.py" "$package" "$driver" "$out" $machine)

if [ "$wayland" = --wayland ]; then
  # No X at all, so that the app cannot fall back on it.
  unset DISPLAY
  export WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman
  # A desktop tells the session bus where its screen is.
  printf '#!/bin/bash\ndbus-update-activation-environment WAYLAND_DISPLAY\n%s --wayland\necho $? > %q\nswaymsg exit\n' "$(printf '%q ' "${check[@]}")" "$out/result" > "$out/check.sh"
  printf 'output HEADLESS-1 mode --custom 1366x768@60Hz\nxwayland disable\nexec bash %q\n' "$out/check.sh" > "$out/sway.conf"
  dbus-run-session -- sway -c "$out/sway.conf" || true
  exit "$(cat "$out/result")"
fi
export DISPLAY=:7
# The screen of a small laptop. In the images 1280x1024: the Xvfb of Arch says
# that of any other size.
size=1366x768; [ -n "$machine" ] || size=1280x1024
Xvfb :7 -screen 0 ${size}x24 -nolisten tcp > "$out/xvfb.txt" 2>&1 &
sleep 2
openbox > "$out/openbox.txt" 2>&1 &
sleep 1
exec dbus-run-session -- "${check[@]}"
