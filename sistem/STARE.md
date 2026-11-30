# Stare — 30 nov. 2026

**Faza:** Sistemul AI v1.5 instalat pe Mac mini (30 nov.), cu Clipperul TikTok pornit permanent. Banda anunțului Novaria e în skill-ul `banda-anunt` (vezi PLAN.md).

**Clipperul TikTok (nou, 30 nov.):**
- **Pândă + înregistrare:** merge permanent (`ro.lucian.clipper`); verifică la 90 s cele 4 conturi ale creatorului. Testat pe un live real: 2 min înregistrate, fluxul curat 720p, remux MP4, oprire curată, chatul salvat separat.
- **Transcriere:** Whisper turbo pe MLX, prioritate de fundal: 7 min de audio în ~1 min, vârf de memorie 2,6 GB.
- **Tăiere:** testată pe mostre reale: un apel de 7 min → 5:48 (pauze scoase), randat în ~2 min, cu hook, titlu + „EP. 1”, subtitrări, bip verificat (77% din sunet e tonul de 1 kHz în interval) și `[bip]` în subtitrări.
- **Telegram:** sistem.py v1.5 primește butoanele Postează / Aruncă și răspunde la `/clipper`. 48 de teste trec (`test_sistem.py`), plus 21 pentru clipper (`test_clipper.py`).

**Ce așteaptă după Lucian:**
1. Sarcina programată Claude pentru analiză (și, dacă vrea, postare) n-a putut fi creată din chat: cere permisiunea lui.
2. Contul TikTok @mioarashowfp de legat în vidIQ (autentificare) + setările TikTok (public, comentarii, muzică).
3. Publicarea v1.5 în acest depozit: Mac mini-ul nu are acces de scriere la GitHub (autentificare o dată sau push de pe MacBook).
4. Poza de profil, numele și bio pentru @mioarashowfp: gata în `~/Movies/ClipperTikTok/profil/`, de pus din aplicația TikTok.

**Probleme deschise:**
- În apelurile video, fața bărbatului poate apărea în live; sistemul bipuiește datele, dar nu blurează fețe.
- Panoul se vede doar în rețeaua locală; de oriunde merge /stare și /clipper în Telegram.
- Dacă Mac mini-ul se oprește de tot (curent, internet), nu poate trimite alarmă.
