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
