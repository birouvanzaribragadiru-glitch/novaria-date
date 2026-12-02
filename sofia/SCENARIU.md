# Cum scrii textul zilei (zile/<data>.json)

Textul e în **engleză**, pentru publicul TikTok din SUA și Europa. Sofia vorbește la persoana a doua, cald și sigur pe ea, cu propoziții scurte și concrete. Fără umplutură mistică vagă și fără frică. Fiecare „move” trebuie să fie ceva ce omul poate face chiar în ziua aceea.

Copiază structura din `zile/2026-12-04.json`, care e exemplul de referință. Numerele le dă `python3 zilnic.py tinta`; nu le calcula tu. `python3 zilnic.py valideaza <data>` trebuie să spună „bun” înainte de voce.

## Câmpurile din „text”, în ordinea în care se rostesc

| câmp | ce spune | formă fixă (validatorul o verifică) |
|---|---|---|
| hook | ziua, numărul, promisiunea | „Tomorrow, December fifth, is a nine day in numerology. Do these five things, and avoid the one mistake almost everyone makes on a nine.” |
| calcul | cum iese numărul | „The date reduces to nine. Inside a four month. Inside a one year.” |
| trio | 3 propoziții de 2 cuvinte: anul, luna, ziua | „One opens.” „Four builds.” „Nine releases.” (doar verbul zilei se schimbă) |
| esenta | ce guvernează numărul: 4 lucruri | „Nine rules your endings, your compassion, …” |
| intro_miscari | anunță cele 5 | „Here are the five moves for a nine day. Number X is the one people skip.” |
| miscari | 5 acțiuni, fiecare ≤ 12 cuvinte după număr | „One. …”, „Two. …”, … „Five. …” |
| recap | cere comentariul | „Which one are you doing first? Comment the number.” |
| cheie | de ce contează mișcarea sărită | „Number X matters most. …” (2 propoziții scurte) |
| soapta | o șoaptă, ≤ 8 cuvinte | se rostește în șoaptă |
| follow | urmărirea | „Follow me, so tomorrow's reading finds you before your day starts.” |
| munca | 3 acțiuni la muncă + concluzie | „At work: …, …, and …. … wins.” |
| cuplu | 1 propoziție | „In love: …” |
| single | 1 propoziție | „Single? …, not ….” |
| greseala | anunță greșeala | „And the mistake almost everyone makes on a nine:” |
| exemple | 3 fragmente, cu literă mică, terminate cu virgulă (ultimul cu punct) | umbra numărului, recognoscibilă |
| umbra | reîncadrarea | „That's X, dressed up as Y.” |
| teaser | ziua de mâine | „And tomorrow? December sixth is a one. The number of …, and ….” |

Totalul rostit: **225–275 de cuvinte** (~100 s). Ziua trebuie să țină promisiunea din teaserul de ieri (`promis_ieri` din `tinta`): tema anunțată atunci e tema de azi.

## Câmpurile din „ecran” (ce apare pe cadre)

- Toate titlurile sunt cu MAJUSCULE. Fiecare rând are o limită de caractere: trio 15, mișcare 15, recap 20, muncă 18, cuplu/single 16, sub 14, exemplu 12, umbră 13, teaser 14, etichetă 10.
- **Ancorele** sunt cuvinte care chiar se rostesc în câmpul respectiv: elementul apare pe ecran exact când Sofia spune cuvântul. Pentru „esenta”, câte o ancoră pentru fiecare etichetă. Pentru „munca”, `ancore` (rândul apare) și `bife` (rândul se bifează). Pentru „single”, `ancora` (apare „sub”). Pentru „exemple”, `x` (apare X-ul). Pentru „umbra”, câte o ancoră pentru fiecare dintre cele 3 rânduri.
- `sare` = numărul mișcării sărite (1–5), același ca în intro_miscari și cheie.
- Iconițe disponibile: book, bowl, bricks, briefcase, calendar, candle, coins, door, eye, heart, hourglass, house_fix, key, magnifier, moon, pen, people, phone_off, plant, rings, shield, star, sun, talk, wrench, yes. Atenție: „yes” e cuvântul YES scris în cerc, nu o bifă; îl folosești doar pentru „say yes”.

## Ce nu intră niciodată

- Ofertă, abonament, „link in bio”: abia când pagina numeroscopului e live (`SITE_LIVE` în zi.py).
- Sfaturi medicale, financiare sau juridice, promisiuni de bani sau de vindecare, frică („something bad will happen”).
- Același text ca într-o zi anterioară cu același număr. Citește zilele trecute cu același număr din `zile/` și scrie altfel: alte mișcări, alte exemple, altă umbră.

## Numerele, pe scurt (direcția, nu textul)

1 începuturi, inițiativă · 2 parteneriat, răbdare · 3 exprimare, bucurie · 4 structură, muncă · 5 schimbare, libertate · 6 grijă, casă, responsabilitate · 7 interior, adevăr, studiu · 8 putere, bani, autoritate · 9 încheieri, eliberare, compasiune · 11 intuiție, inspirație (număr maestru) · 22 construcție mare, viziune pusă în practică (număr maestru)
