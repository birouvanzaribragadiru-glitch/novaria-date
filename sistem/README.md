# Sistemul AI (Mac mini)

Panou și alarme pentru automatizările Novaria care rulează pe un Mac mini: CryptoRadar, Novaria Studio, colectorul, Chrome, discul și repornirile. Are raport de dimineață pe Telegram și se actualizează singur din acest folder.

- `sistem.py` — agentul (Python 3.9+, doar biblioteca standard). Îl pornește `porneste.py`.
- `porneste.py` — lansatorul. Dacă o versiune nouă nu pornește, revine la cea veche.
- `versiune.json` — versiunea publicată și SHA-256 pentru fiecare fișier pe care Mac mini-ul îl ia singur (scris de `publica.py`).
- `Instalare.command` — prima instalare, pe Mac.
- `postare.py` — postarea prin Zernio (Sofia, Ghidul Stoic): cheia stă doar pe Mac mini (`/zernio <cheie>`); ciorne TikTok de test; coada Sofiei (`~/SofiaStudio/de_postat/`: clip + .json, programat la ora lui, verificat după, `/opreste <data>` îl anulează).
- `sofia.py` — studioul Sofiei pe Mac mini: instalează pachetul de randare (`../sofia/`) și rulează testul (`/sofia` în Telegram).
- `teste/` — testele de comportament: `python3 teste/test_sistem.py`, `python3 teste/test_clipper.py`, `python3 teste/test_sofia.py` și `python3 teste/test_postare.py`.

**Clipperul TikTok** (`clipper*.py`, job launchd `ro.lucian.clipper`): pândește live-urile unui creator (cu acordul lui), înregistrează fluxul curat, transcrie local (Whisper pe MLX), taie un clip pe apel + momente scurte, 9:16 cu subtitrări și bip pe datele private, și le postează pe TikTok (automat, imediat după tăiere, cu „Nu-l posta” pe Telegram; sau după „Postează”), chiar în timpul live-ului.
- `clipper.py` — supraveghetorul (pândă, înregistrare, disc, bandă); `clipper_banda.py` — etapele de după live, deciziile, coada de postare, curățenia
- `clipper_inregistreaza.py` — înregistrarea, cu [tiktok-live-recorder](https://github.com/Michele0303/tiktok-live-recorder) ca bibliotecă; `clipper_chat.py` — chatul ca date (TikTokLive)
- `clipper_transcrie.py` — transcrierea (și în timpul live-ului, pe bucăți de 5 minute); `clipper_analiza.py` — cererea de analiză și planul de tăiere (protecția datelor); `clipper_taie.py` — editarea
- Mai mulți creatori: `creatori` în configurația locală (câte un profil: conturi, cont de postare, format, ghid SEO); fiecare are seria lui de episoade.
- `clipper_panou.py` — panoul `/acum` din Telegram (ce face Mac mini-ul acum) și lista de lucru pentru sarcina Claude
- `clipper_sarcina.md` — instrucțiunile pentru sarcina Claude (la 10 minute) care împarte live-ul pe apeluri, și în timp ce merge, și postează clipurile din coadă
- Rulează cu Python 3.12 + ffmpeg din `~/ClipperTikTok` (instalat o dată, local). Conturile urmărite, înregistrările și clipurile nu sunt aici.
- `ARHITECTURA.md` — fluxul complet, cifrele măsurate și pașii următori.
- `PROIECT.md`, `STARE.md`, `DECIZII.md`, `PLAN.md` — fișa proiectului.

Folderul e public: nu conține tokenuri, parole sau date despre clienți. Tokenul botului de Telegram stă doar pe Mac mini, în `~/SistemAI/config.json`.
