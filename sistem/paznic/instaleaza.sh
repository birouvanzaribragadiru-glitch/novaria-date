#!/bin/bash
# Instalează paznicul de login. Pe Mac mini, în Terminal:  sudo bash ~/ClipperTikTok/paznic/instaleaza.sh
# Dezinstalare: sudo launchctl bootout system/ro.novaria.paznic-login, apoi se mută la coș
#   /Library/LaunchDaemons/ro.novaria.paznic-login.plist și /usr/local/libexec/novaria-paznic-login.sh
set -e
[ "$(id -u)" = 0 ] || { echo "Rulează cu sudo:  sudo bash \"$0\""; exit 1; }
AICI="$(cd "$(dirname "$0")" && pwd)"
install -d -o root -g wheel -m 755 /usr/local/libexec
install -o root -g wheel -m 755 "$AICI/paznic_login.sh" /usr/local/libexec/novaria-paznic-login.sh
install -o root -g wheel -m 644 "$AICI/ro.novaria.paznic-login.plist" /Library/LaunchDaemons/ro.novaria.paznic-login.plist
launchctl bootout system/ro.novaria.paznic-login 2>/dev/null || true
launchctl bootstrap system /Library/LaunchDaemons/ro.novaria.paznic-login.plist
sleep 2
auto=$(defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser 2>/dev/null || true)
echo
echo "✅ Paznicul e instalat și pornit (verifică o dată pe minut)."
echo "   Logare automată: ${auto:-OPRITĂ — fără ea, după repornire Mini-ul rămâne tot la login!}"
echo "   FileVault: $(fdesetup status 2>/dev/null || echo necunoscut)"
echo "   Ce a văzut acum: $(ls /var/db/ro.novaria.paznic 2>/dev/null | tr '\n' ' ')"
