# Studioul Sofiei — clipuri de numerologie pentru „Sofia's Spiritual Journey”

Clipuri verticale 1080×1920, 30 fps, în engleză: cadre statice desenate (SVG → PNG) cu mișcare de cameră, Sofia ilustrată
care vorbește de 3 ori (lip sync propriu), subtitrări cuvânt cu cuvânt, sound design mixat la -14 LUFS. Fără video generat cu AI.

**Stare (1 dec. 2026):** clipul de probă v3 (energia zilei de 2 dec., 1:57) e gata. Clipurile cu îndemnul la abonament
(numeroscop personalizat, calendar, cuplu, copil, prima săptămână gratis, apoi 8 $/lună) **nu se postează public până nu
există pagina abonamentului** (decizia lui Lucian, „Varianta 1”). Pe Mac mini: instalare + un test de randare, fără clipuri zilnice.

## Fișiere
- `sofia_art.py` — Sofia în SVG (blondă, cărare pe mijloc, ochi albaștri, rochie albă de in); 8 forme de gură × 3 stări ale ochilor
- `frames_art.py`, `cadre_v2.py`, `cadre_v3.py` — cadrele desenate (calcule, carduri, calendar, telefon, ofertă); fiecare are `__main__` care le randează cu `rsvg-convert`
- `randare.py` — motorul: lip sync (litere → forme de gură + timpii cuvintelor + volumul vocii), cameră, subtitrări, vignetă, grăunțe
- `randare2.py` — carduri animate, tranziții (push, whip, flash, xfade), praf auriu, randarea în ffmpeg (`FFMPEG` din mediu; `libx264` sau `h264_videotoolbox`)
- `sunet2.py` — mixajul: lanțul vocii, muzica cu ducking pe benzi, efecte aliniate la atac/vârf/sfârșit, reverb, limitator
- `clip_2dec_v3.py` — planul clipului v3 (30 de segmente, ~139 de efecte). `--fara-sunet` folosește mixajul gata făcut; `--videotoolbox` = encodare hardware Apple
- `clip_2dec_v3b.py` — varianta publică a clipului v3, fără oferta abonamentului: scoate puntea + oferta (tăieturi în liniștea vocii, +0,3 s respiro), remixează sunetul pe noua durată (1:35) și păstrează teaserul pentru 3 dec. Postată pe 1 dec. seara, deci pe 2 dec. trebuie să urmeze clipul pentru 3 dec. (cifra 7)
- `zi.py` — **șablonul zilei** (felia Z1 a automatizării): din `zile/<data>.json` (textul + ce apare pe ecran) și vocea zilei face cadrele, planul, sunetul și clipul. Numerele zilei le calculează codul (`numere()`) și le compară cu fișierul. Structura: Sofia de 3 ori (cârligul, mișcarea-cheie + urmărire, „And tomorrow?”), calcul, straturi an/lună/zi, sămânța cu 4 cuvinte, 5 mișcări (una „sărită”), recap cu comentariu, muncă/cuplu/singur, greșeala + 3 exemple + umbra, teaserul de mâine. Vocea: ElevenLabs `eleven_v4`, cu `[whispers]` și `[confidently]`; timpii cuvintelor din Scribe, aliniați cu textul (difflib)
- `zile/2026-12-03.json` — primul clip făcut cu șablonul (cifra 7, scris de Claude în formatul pe care îl va completa AI-ul)
- `assets/fonts/` — Poppins, Cinzel, Cormorant Garamond (licență OFL)
- `sunete/generari.json` — ID-urile generărilor ElevenLabs (efecte + muzică, flow `aghNNk4wrIkgx3jpF085`); fișierele se pot lua din nou de acolo. `info.json` = atacul, vârful și sfârșitul fiecărui efect
- `audio_v3/words.json` — textul clipului v3 cu timpii cuvintelor (Scribe)
- `pachet/sofia_studio_v3.tar` — tot ce trebuie pentru randarea v3: codul, cadrele PNG, vocea și mixajul (FLAC). Îl instalează `sistem/sofia.py` pe Mac mini, verificat cu SHA-256

## Pe Mac mini
`sistem/sofia.py` (adus de actualizarea automată a Sistemului AI) despachetează pachetul în `~/SofiaStudio`, face FLAC → WAV
și randează clipul cu Python-ul și ffmpeg-ul Clipperului (`~/ClipperTikTok`), cu nice 10 (sub clipper), fără frâna de fundal a jobului launchd. Rulează o dată de la sine după
instalare; `/sofia` în Telegram îl rulează din nou. Pe Telegram vin: timpul, vârful de memorie, swap-ul, ce făcea clipperul
și o previzualizare 720p. Nu postează nimic.

Reper (container cloud, 2 nuclee, libx264): ~8,5 min pentru clipul de 1:57, vârf ~1,5 GB.

## Reguli
- Vocea: „Lamashtu — Intense, Mysterious & Compelling” (ElevenLabs, favorite), `eleven_v4`. Calculul doar pe ecran; vocea spune rezultatul.
- Retenție: bucle deschise, schimbări de ritm, urmărire la mijloc, abonament la final.
- Mockup-urile din clip (Anna, zilele din calendar) sunt ilustrative; oferta trebuie să existe înainte de postare.

## Automatizarea zilnică (decisă 2 dec. 2026)
Textul îl scrie Claude prin API, nou în fiecare zi; postare automată la 20:00 ora României, cu o zi înainte, cu previzualizare pe Telegram pe la 14:00 și /opreste ca drept de oprire. Felii:
1. **Z1 — șablonul zilei + clipul de 3 dec.** Gata (2 dec., 03:30): `zi.py`, 101,6 s, -14 LUFS, cadre verificate.
2. **Z2 — textul de la AI:** numerele din cod, Claude scrie JSON-ul zilei după schema din `zile/`, verificator automat (structură, lungime, ancorele există în text, iconițe din listă, fără umplutură); cheia prin `/claude` în bot.
3. **Z3 — totul pe Mac mini:** vocea prin API-ul ElevenLabs (`/eleven`), cadrele fără `rsvg-convert` (de ales: Chrome fără ecran sau alt randator), biblioteca de sunete + scipy, randarea.
4. **Z4 — programul zilnic:** clipul de mâine dimineața, previzualizare ~14:00, postare Zernio la 20:00 dacă nu vine /opreste, verificare că a apărut, alarmă.
5. **Z5 — a doua cale (Upload-Post)** + descrierea și hashtagurile automat.
