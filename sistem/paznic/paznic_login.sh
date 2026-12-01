#!/bin/bash
# Paznicul de login al Mac mini-ului (Novaria). Îl rulează launchd ca root, o dată pe minut.
# Dacă Mini-ul a fost logat în pornirea asta și acum stă de 5 minute la ecranul de login (delogare, de ex. când
# cade partea grafică a macOS-ului), îl repornește: la pornire se loghează singur (logarea automată e pornită)
# și pornesc toate programele. Cel mult o repornire pe oră. Dacă după pornire nu s-a logat nimeni, nu face nimic
# (așa nu intră în buclă când logarea automată nu merge). Oprire temporară: fișierul /Users/Shared/paznic-oprit.
STARE="${PAZNIC_STARE:-/var/db/ro.novaria.paznic}"
JURNAL="${PAZNIC_JURNAL:-/Library/Logs/NovariaPaznic.log}"
OPRIT="${PAZNIC_OPRIT:-/Users/Shared/paznic-oprit}"
ASTEPT=300            # cât stă la login până repornesc
INTRE_REPORNIRI=3600  # cel mult o repornire pe oră

mkdir -p "$STARE" && chmod 700 "$STARE"
scrie() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$JURNAL"; }
acum=$(date +%s)
boot=$(sysctl -n kern.boottime | sed -E 's/^[^0-9]*([0-9]+).*/\1/')
cine=$(stat -f %Su /dev/console 2>/dev/null)

if [ -n "$cine" ] && [ "$cine" != root ] && [ "$cine" != loginwindow ]; then
  echo "$boot" > "$STARE/logat_in_boot"            # e cineva logat: totul e în regulă
  rm -f "$STARE/la_login_din"
  exit 0
fi
[ "$(cat "$STARE/logat_in_boot" 2>/dev/null)" = "$boot" ] || exit 0   # nu s-a logat nimeni de la pornire
[ -e "$OPRIT" ] && exit 0
if [ ! -f "$STARE/la_login_din" ]; then
  echo "$acum" > "$STARE/la_login_din"
  scrie "delogat: stă la ecranul de login; repornesc peste $((ASTEPT / 60)) min dacă nu se loghează nimeni"
  exit 0
fi
din=$(cat "$STARE/la_login_din")
[ $((acum - din)) -ge $ASTEPT ] || exit 0
ultima=$(cat "$STARE/ultima_repornire" 2>/dev/null || echo 0)
[ $((acum - ultima)) -ge $INTRE_REPORNIRI ] || exit 0
echo "$acum" > "$STARE/ultima_repornire"
rm -f "$STARE/la_login_din"
scrie "repornesc: delogat de $(((acum - din) / 60)) min"
shutdown -r now "Paznicul Novaria: Mac mini-ul a rămas delogat"
