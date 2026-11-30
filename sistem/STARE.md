# Stare — 30 nov. 2026

**Faza:** Sistemul AI v1.5 instalat pe Mac mini (30 nov.), cu Clipperul TikTok pornit permanent. Banda anunțului Novaria e în skill-ul `banda-anunt` (vezi PLAN.md).

**Clipperul TikTok (nou, 30 nov.):**
- **Pândă + înregistrare:** merge permanent (`ro.lucian.clipper`); verifică la 90 s cele 4 conturi ale creatorului. Testat pe un live real: 2 min înregistrate, fluxul curat 720p, remux MP4, oprire curată, chatul salvat separat.
- **Transcriere:** Whisper turbo pe MLX, prioritate de fundal: 7 min de audio în ~1 min, vârf de memorie 2,6 GB.
- **Tăiere:** testată pe mostre reale: un apel de 7 min → 5:48 (pauze scoase), randat în ~2 min, cu hook, titlu + „EP. 1”, subtitrări, bip verificat (77% din sunet e tonul de 1 kHz în interval) și `[bip]` în subtitrări.
- **Telegram:** sistem.py v1.5 primește butoanele Postează / Aruncă și răspunde la `/clipper`. 48 de teste trec (`test_sistem.py`), plus 21 pentru clipper (`test_clipper.py`).

**Gata în aceeași seară (30 nov.):**
- Sarcina programată Claude „Clipper TikTok: analiză și postare” (orar, modul Auto): împarte live-urile pe apeluri și postează ce aprobă Lucian pe Telegram.
- @mioarashowfp legat în vidIQ (poate posta); setări alese de Lucian: public, comentarii permise, confirmarea muzicii acceptată. Contul e fixat după ID în configurația locală.
- Publicare în acest depozit de pe Mac mini: cheie de deploy doar pentru novaria-date (`~/.ssh/novaria_date_deploy`), în copia `~/ClipperTikTok/depozit/novaria-date`.
- Primul live real se înregistrează (30 nov., 20:20); e primul care trece prin toată banda.

**v1.6 (30 nov., seara):** transcrierea merge în timpul live-ului (bucăți de 10 min, întârziere ~12–20 min); `/clipper` arată cât e transcris. Golurile din fluxul live se umplu cu liniște, ca timpii să rămână exacți (verificat: 0 ms decalaj între fișierul live și MP4-ul final). Pentru live-ul din 30 nov. a rulat un ajutor temporar (`~/ClipperTikTok/ajutor_live_azi.sh`), fiindcă supraveghetorul pornise cu codul vechi.

**Ce așteaptă după Lucian:** poza, numele și bio-ul pentru @mioarashowfp (trimise pe Telegram), de pus din aplicația TikTok.

**Probleme deschise:**
- În apelurile video, fața bărbatului poate apărea în live; sistemul bipuiește datele, dar nu blurează fețe.
- Panoul se vede doar în rețeaua locală; de oriunde merge /stare și /clipper în Telegram.
- Dacă Mac mini-ul se oprește de tot (curent, internet), nu poate trimite alarmă.
