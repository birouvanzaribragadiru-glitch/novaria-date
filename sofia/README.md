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

## Automatizarea zilnică (decisă 2 dec. 2026, schimbată la 04:30)
Lucian nu intervine deloc. **O sarcină programată Claude**, în fiecare dimineață la 08:39 ora României, face clipul în cloud, exact ca până acum: scrie textul, face vocea prin conectorul ElevenLabs, randează și îl pune pe Mac mini prin puntea spre computer. Pașii sunt în `SARCINA_ZILNICA.md`, iar regulile textului în `SCENARIU.md`. **Mac mini-ul doar postează:** coada `~/SofiaStudio/de_postat` din `sistem/postare.py` programează prin Zernio la 20:00, cu o zi înainte, verifică după oră și anunță pe Telegram, iar /opreste anulează. Nu e nevoie de chei API noi. Sarcina ține 3 zile în avans (mâine..peste 3 zile), ca o rulare căzută să nu lase o zi goală. Mini-ul dă alarma după 12:00 dacă lipsește clipul de mâine sau de poimâine.

- `zilnic.py`: pregătire (din `pachet/sofia_zilnic.tar`: cadrele Sofiei + sunetele MP3, decodate la 48 kHz), ținta zilei, validator, cuvinte, randare + verificări, livrare în bucăți < 25 MB, comparare după transfer, marcare `zile/<data>.livrat`.
- Felii: Z1 șablonul (gata, 2 dec. 03:30) · Z2 textul de la AI + validatorul (gata, 2 dec.) · Z3 livrarea pe Mini (gata) · Z4 sarcina programată (gata) · Z5 a doua cale de postare (Upload-Post), de făcut.
