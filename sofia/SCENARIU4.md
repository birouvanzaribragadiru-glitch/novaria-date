# Cum scrii textul zilei, formatul 4 (din 8 dec. 2026)

Clipul are **~62 de secunde** (trebuie să treacă de 60) și două tempouri:
- **tempoul 1**, rapid, durează până la „But the mistake…”: cârligul, întrebarea „born on…?” și cele 5 mișcări;
- **tempoul 2**, mai lent: greșeala, exemplele, umbra, șoapta, viața de zi cu zi, comentariul și teaserul.

Textul e în **engleză**, pentru TikTok și YouTube Shorts (SUA, Europa). Sofia vorbește la persoana a doua, sigur, cald și concret, în propoziții scurte. Fiecare mișcare e un lucru pe care îl faci chiar în ziua aceea. Fără mistică vagă și fără frică.

Pune `"format": 4` în JSON. Copiază structura din `zile/2026-12-10.json`, care e exemplul de referință. Numerele vin din cod. Validatorul trebuie să spună „bun”.

## Câmpurile din „text”, în ordinea în care se rostesc

| câmp | ce face | forma (o verifică validatorul) |
|---|---|---|
| carlig | miza zilei în primele ~4 s, nu lista | „Tomorrow is a five day in numerology, and one mistake can waste all of it.” Începe exact cu „Tomorrow is a(n) N day in numerology” și conține „mistake”. Cel mult 17 cuvinte. |
| interactiv | omul se verifică pe el | „Born on the fifth, fourteenth or twenty-third? Then this one is about you.” Zilele lunii care dau cifra zilei (1–31, cifrele adunate); pe ecran le calculează codul. Cel mult 15 cuvinte. |
| intro | mica buclă deschisă | exact „Five moves. Number X is the one people skip.” |
| miscari | 5 acțiuni, fiecare ≤ 10 cuvinte cu tot cu număr | „One. …”, „Two. …”, … „Five. …”. Al 4-lea cuvânt e momentul tăieturii, deci acțiunea trebuie să fie deja spusă până acolo. |
| greseala | schimbarea de tempo | exact „But the mistake almost everyone makes on a five?” |
| exemple | 3 fragmente ≤ 8 cuvinte, cu literă mică, terminate cu virgulă (ultimul cu punct) | umbra numărului, ușor de recunoscut |
| umbra | reîncadrarea | „That's X, dressed up as Y.” |
| soapta | o șoaptă, ≤ 8 cuvinte | se rostește în șoaptă, pe Sofia în prim-plan |
| aplicat | muncă, dragoste, singur, într-o singură frază, ≤ 17 cuvinte | „At work, …. In love, …. Single? ….” |
| cta | comentariul | „Which move are you doing first? Comment the number.” |
| teaser | ziua de mâine + urmărirea | „And tomorrow? December eleventh is a six. Follow, so it finds you first.” |

Totalul rostit: **140–160 de cuvinte**. Ziua ține promisiunea din teaserul de ieri (`promis_ieri`).

## Câmpurile din „ecran”

- `carlig.titlu`: 2 rânduri, cu MAJUSCULE, ≤ 14 caractere fiecare. E cârligul scris, pe care îl citesc cei care se uită fără sunet, și trebuie să spună aceeași miză ca vocea (ex. „ONE MISTAKE” / „WASTES IT ALL”).
- `miscari`: 5 × {icon, titlu (2 rânduri ≤ 15), recap (≤ 20)}; `sare` = numărul mișcării sărite (1–5), același ca în intro.
- `exemple`: 3 × {icon, titlu (2 rânduri ≤ 12), x (un cuvânt rostit în exemplul respectiv, pe care apare X-ul)}.
- `umbra`: {cuvinte: 3 rânduri ≤ 13, ancore: 3 cuvinte rostite în umbra}.
- `aplicat`: {randuri: 3 rânduri ≤ 18 (ex. „WORK: PITCH IT”), ancore: ["work", "love", "single"]}.
- `teaser.titlu`: 2 rânduri ≤ 14, tema zilei de mâine (ex. „HOME” / „&amp; YOUR PEOPLE”).
- Iconițe: book, bowl, bricks, briefcase, calendar, candle, coins, door, eye, heart, hourglass, house_fix, key, magnifier, moon, pen, people, phone_off, plant, rings, shield, star, sun, talk, wrench, yes. Atenție: „yes” e cuvântul YES în cerc, nu o bifă.

## Ce nu intră niciodată

- Ofertă, abonament, „link in bio”: abia când pagina numeroscopului e live.
- Sfaturi medicale, financiare sau juridice, promisiuni de bani sau vindecare, frică.
- Același conținut ca într-o zi anterioară cu același număr: alte mișcări, alte exemple, altă umbră.

## Numerele, pe scurt (direcția, nu textul)

1 începuturi, inițiativă · 2 parteneriat, răbdare · 3 exprimare, bucurie · 4 structură, muncă · 5 schimbare, libertate · 6 grijă, casă, responsabilitate · 7 interior, adevăr, studiu · 8 putere, bani, autoritate · 9 încheieri, eliberare, compasiune · 11 intuiție, inspirație (număr maestru) · 22 construcție mare, viziune pusă în practică (număr maestru)
