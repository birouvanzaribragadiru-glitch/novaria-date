#!/bin/bash
# Pune contul TikTok de urmărire pentru recorderul clipperului (live-urile 18+ cer cont logat).
# Pe Mac mini:  bash ~/ClipperTikTok/cont_tiktok.sh   — valoarea nu apare pe ecran și rămâne doar în fișierul de mai jos.
# Sesiunea ține de obicei ~2 luni; când expiră, rulezi scriptul din nou.
F="$HOME/ClipperTikTok/cookies_tiktok.json"
echo "În Chrome, pe tiktok.com, logat cu contul de urmărire:"
echo "  View → Developer → Developer Tools → Application → Cookies → https://www.tiktok.com"
read -r -s -p "Lipește valoarea lui sessionid_ss (nu apare pe ecran) și apasă Enter: " S; echo
case "$S" in ""|*[!A-Za-z0-9_-]*) echo "❌ Valoare goală sau cu caractere ciudate — n-am schimbat nimic. Copiaz-o din nou, întreagă."; exit 1;; esac
read -r -p "Valoarea lui tt-target-idc (Enter dacă nu există): " I
I="${I:-useast2a}"
case "$I" in *[!A-Za-z0-9_-]*) echo "❌ tt-target-idc are caractere ciudate — n-am schimbat nimic."; exit 1;; esac
umask 077
printf '{"sessionid_ss": "%s", "tt-target-idc": "%s"}\n' "$S" "$I" > "$F" && chmod 600 "$F"
unset S
echo "✅ Salvat. Recorderul îl folosește de la următorul live (@claudiukis7 se reîncearcă singur în cel mult 30 min)."
