#!/bin/bash
# Testul paznicului de login: comenzile macOS (stat, sysctl, date, shutdown) sunt înlocuite cu unele false.
T=$(mktemp -d); mkdir -p "$T/bin"
printf '#!/bin/bash\necho "$FAKE_CONSOLE"\n' > "$T/bin/stat"
printf '#!/bin/bash\necho "{ sec = $FAKE_BOOT, usec = 123456 } Tue Dec  1 18:30:00 2026"\n' > "$T/bin/sysctl"
printf '#!/bin/bash\necho x >> "%s/repornit"\n' "$T" > "$T/bin/shutdown"
printf '#!/bin/bash\nif [ "$1" = "+%%s" ]; then echo "$FAKE_NOW"; else /bin/date "$@"; fi\n' > "$T/bin/date"
chmod +x "$T"/bin/*
S="$(cd "$(dirname "$0")/.." && pwd)/paznic/paznic_login.sh"
export PAZNIC_STARE=$T/stare PAZNIC_JURNAL=$T/jurnal PAZNIC_OPRIT=$T/oprit PATH=$T/bin:$PATH
B=1796100000; picat=0; n=0
r() { FAKE_CONSOLE=$1 FAKE_BOOT=$2 FAKE_NOW=$3 bash "$S"; c=$(cat "$T/repornit" 2>/dev/null | wc -l | tr -d ' ')
      n=$((n+1)); [ "$c" = "$4" ] || { echo "PICĂ: $5 (reporniri $c, trebuia $4)"; picat=1; }; }
r antohelucian $B $((B+600)) 0 "logat"
r root $B $((B+1000)) 0 "delogat"
r root $B $((B+1240)) 0 "la 4 min nu repornește"
r root $B $((B+1300)) 1 "la 5 min repornește"
r root $((B+1400)) $((B+9000)) 1 "după pornire nelogat ore întregi: nu intră în buclă"
r antohelucian $((B+1400)) $((B+9100)) 1 "logat în pornirea nouă"
r root $((B+1400)) $((B+9200)) 1 "delogat iar"
r root $((B+1400)) $((B+9500)) 2 "la 5 min repornește iar"
r antohelucian $((B+9600)) $((B+9700)) 2 "logat"
r root $((B+9600)) $((B+9800)) 2 "delogat curând după repornire"
r root $((B+9600)) $((B+10200)) 2 "sub o oră de la ultima repornire: așteaptă"
r root $((B+9600)) $((B+13100)) 3 "la o oră: repornește"
r antohelucian $((B+13200)) $((B+13300)) 3 "logat"; touch "$T/oprit"
r root $((B+13200)) $((B+30000)) 3 "paznic-oprit: nu repornește"
rm -rf "$T"; [ $picat = 0 ] && echo "$n verificări trecute (paznic)"; exit $picat
