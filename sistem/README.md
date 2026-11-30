# Sistemul AI (Mac mini)

Panou și alarme pentru automatizările Novaria care rulează pe un Mac mini: CryptoRadar, Novaria Studio, colectorul, Chrome, discul și repornirile. Are raport de dimineață pe Telegram și se actualizează singur din acest folder.

- `sistem.py` — agentul (Python 3.9+, doar biblioteca standard). Îl pornește `porneste.py`.
- `porneste.py` — lansatorul. Dacă o versiune nouă nu pornește, revine la cea veche.
- `versiune.json` — versiunea publicată și SHA-256 pentru fiecare fișier pe care Mac mini-ul îl ia singur (scris de `publica.py`).
- `Instalare.command` — prima instalare, pe Mac.
- `teste/` — testele de comportament: `python3 teste/test_sistem.py` și `python3 teste/test_clipper.py`.

**Clipperul TikTok** (`clipper*.py`, job launchd `ro.lucian.clipper`): pândește live-urile unui creator (cu acordul lui), înregistrează fluxul curat, transcrie local (Whisper pe MLX), taie un clip pe apel + momente scurte, 9:16 cu subtitrări și bip pe datele private, și le trimite pe Telegram cu Postează / Aruncă.
- `clipper.py` — supraveghetorul (pândă, înregistrare, disc, bandă); `clipper_banda.py` — etapele de după live, deciziile, coada de postare, curățenia
- `clipper_inregistreaza.py` — înregistrarea, cu [tiktok-live-recorder](https://github.com/Michele0303/tiktok-live-recorder) ca bibliotecă; `clipper_chat.py` — chatul ca date (TikTokLive)
- `clipper_transcrie.py` — transcrierea (și în timpul live-ului, pe bucăți de 10 minute); `clipper_analiza.py` — cererea de analiză și planul de tăiere (protecția datelor); `clipper_taie.py` — editarea
- `clipper_sarcina.md` — instrucțiunile pentru sarcina Claude care împarte live-ul pe apeluri și postează ce a aprobat Lucian
- Rulează cu Python 3.12 + ffmpeg din `~/ClipperTikTok` (instalat o dată, local). Conturile urmărite, înregistrările și clipurile nu sunt aici.
- `PROIECT.md`, `STARE.md`, `DECIZII.md`, `PLAN.md` — fișa proiectului.

Folderul e public: nu conține tokenuri, parole sau date despre clienți. Tokenul botului de Telegram stă doar pe Mac mini, în `~/SistemAI/config.json`.
