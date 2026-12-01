# Stare — 30 nov. 2026

**Faza:** Sistemul AI v1.7 pe Mac mini (30 nov.), cu Clipperul TikTok pornit permanent. Banda anunțului Novaria e în skill-ul `banda-anunt` (vezi PLAN.md).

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

**v1.7 (30 nov., 23:30):** clipurile se fac și pleacă în timpul live-ului.
- Transcriere live pe bucăți de 5 min; după fiecare ~4 min noi, cerere de analiză live (`cerere_live.md`), de la ultimul apel tăiat.
- Sarcina Claude rulează la 10 minute: analiza live (doar apelurile încheiate), postarea, apoi analiza de după live (doar restul).
- Fiecare apel se taie din bucata care încă se înregistrează, unul câte unul; cu postare automată (cerută de Lucian, `postare_automata` în configurația locală) intră direct în coada de postare și vine pe Telegram cu „🚫 Nu-l posta”.
- `/acum` în Telegram: ce face Mac mini-ul chiar acum (înregistrare, transcriere, analiză, editare cu procent, coada de postare, ce face Claude, ultimele întâmplări), într-un mesaj care se actualizează singur 15 min.
- Banda merge la 10 s (verificarea live-urilor tot la 90 s). 42 de teste pentru clipper, 56 pentru sistem.
- Live-ul din 30 nov. (pornit cu codul vechi) e ajutat de `~/ClipperTikTok/ajutor_live.py`, care face pașii noi doar pentru el; după live supraveghetorul trece singur pe codul nou.

**v1.8 (30 nov., 23:45), după primul live tăiat în timp real:**
- Lucian a oprit postarea automată: clipurile vin pe Telegram cu „Postează / Aruncă” și se postează doar după „Postează” (tot în timpul live-ului). Subtitrările sunt oprite (implicit și în configurația locală).
- Reparat: TikTok schimbă rezoluția în timpul live-ului (432×864 ↔ 640×1280). Lipirea „hook + apel” cădea, iar la momente reconstruirea filtrelor tăia sunetul câte ~4,5 s. Acum fiecare intrare se aduce la 1080×1920 înainte de lipire, fără reconstruire (`-reinit_filter 0`). Verificat pe clipurile reale: zero goluri de sunet.
- Erorile de editare apar pe Telegram pe înțeles; detaliile tehnice stau în jurnal.
- Profilul @mioarashowfp (poză, nume, bio): TikTok refuză salvarea din browserul de pe Mac mini („A survenit o eroare”, și doar pentru bio), deci se pune din aplicație.

**v1.11 (1 dec., 00:00):** mai mulți creatori (profiluri în configurația locală, câte o serie și un cont de postare pe creator; 2–3 live-uri simultan merg cu clipuri pe parcurs). Niciun clip nu se mai sare: ce era „nesigur” vine cu avertisment și decide Lucian. Clipurile pe Telegram au dimensiuni și miniatură (nu mai apar turtite). Ajutorul live preia și apăsările din Telegram (supraveghetorul vechi nu le prelua). 49 + 56 de teste.

**v1.13 (1 dec., 00:15):** calitate: fluxul live TikTok e doar 640×1280 la ~0,6 Mbps (spectator nelogat); clipurile ies 1080×1920 cu mărire Lanczos + accentuare ușoară, cadrele native (25/s, fără sacadare), ~10 Mbps. Semnătura seriei („MIOARA SHOW”, discretă, pe tot clipul) și numele seriei mereu în descriere + `#mioarashow`. Transcrierea sare golurile fără sunet (în 30 nov. TikTok a sărit timpul cu 2 h 19 min). Costuri: sarcina Claude rulează pe Sonnet 5.5; ghidul SEO se reface la 30 de zile.

**v1.14 (1 dec., 00:15):** apelurile foarte lungi (30+ min, sute de pauze) nu mai cad la editare: cel mult 60 de bucăți pe clip, pauzele cele mai scurte rămân. Un clip deja trimis sau decis nu mai pleacă a doua oară dacă tăierea se dublează (de ex. la o repornire). 52 + 56 de teste.

**v1.15 (1 dec., 00:25):** vidIQ distanțează postările pe același cont (~o oră între ele, ca TikTok să nu le ia drept spam): o postare programată are acum starea „programat” (pe Telegram: „🕒 programat la …”), iar după oră sarcina Claude verifică dacă a apărut și abia atunci vine „✅ Postat”. Sarcinile Claude: „clipper-tiktok” la 10 min între 16 și 03, „clipper-tiktok-zi” o dată pe oră între 03 și 16, ambele pe Sonnet 5.5. 55 + 56 de teste.

**v1.18 (1 dec., 00:25):** TikTok refuză prin aplicații clipurile mai lungi decât limita contului (Ep. 2, 25 min: „duration_check”). Apelurile mai lungi decât `durata_max_tiktok` (configurația locală, acum 595 s) se împart în părți cât mai egale, tăiate în pauze: „Ep. 2 · partea 1/3”, fiecare cu butoanele ei și postată separat; doar prima are hook. Ep. 3 avea fișierul stricat de o tăiere dublată (refăcut). 62 + 56 de teste.

**v1.19 (1 dec., ~00:45):** pagina devine „Romanian Legends”, cu clipuri din live-urile mai multor creatori (profilurile în configurația locală). Creatorii fără apeluri au formatul „momente”: Mac-ul triază local, gratis, ferestrele cu cel mai mult interes (vârfuri în chat și cadouri, cuvinte-semnal ca „minți”, „ceartă”, „plâng”) și doar pe ele i le trimite lui Claude, o dată la 30 de minute de live (cost mic). Momentele au `tip` (ceartă, gafă, dezvăluire, reacție la cadou…) după `ghid_viral.md` (cercetare vidIQ). Postarea unui creator e blocată până își dă acordul (`acord` în profil). O dată pe săptămână, sarcina Claude compară statisticile postărilor și rescrie „Ce a mers la noi” în ghid. Cel mult 6 înregistrări simultan. 65 + 56 de teste.

**v1.21 (1 dec., ~01:00):** supraveghetorul ia codul nou oricând nu editează nimic, chiar dacă înregistrează: recorderul, chatul și caffeinate pornesc în sesiunea lor (nu le oprește launchd), PID-urile stau în `inregistrari_active.json`, iar supraveghetorul nou le preia din mers (`Adoptat`). Plist-ul are și `AbandonProcessGroup`. Un live care nu se poate înregistra (privat) nu mai e reîncercat în buclă (30 min pauză). Toți cei 13 creatori au acord (confirmat de Lucian). 68 + 56 de teste.

**v1.22 (1 dec., ~01:00):** 35 de creatori + Mioara (foile „Intră rar, strâng mult” și „Intră mereu”). La creatorii cu momente, Whisper transcrie doar ferestrele fierbinți (vârfuri de comentarii, cadouri, like-uri; ~2 ferestre de 2,5 min la fiecare 10 minute de live), nu tot live-ul: de 5–10 ori mai puțin de lucru. Așa încap până la 20 de live-uri înregistrate deodată (~60 MB de memorie fiecare). 69 + 56 de teste.

**v1.23 (1 dec., ~01:10):** triajul nu mai ține cont de cadouri și like-uri (nu spun dacă s-a întâmplat ceva de văzut): caută valuri de comentarii, comentarii cu râs / șoc / ceartă, vârfuri de sunet (măsură robustă, sunetul live e comprimat) și cuvinte-semnal. Analiza amestecă tipuri de momente și marchează cu `test` pe cele de explorare; învățarea e zilnică (la 5 postări noi) și scrie proporțiile pe tipuri pentru alegerea următoare (~20% rămâne mereu pentru teste). 70 + 56 de teste.

**v1.24 (1 dec., ~01:15):** pândă paralelă (6 conturi deodată, ~1 min pe tur în loc de ~4), două benzi (transcriere și editare în paralel), editare într-o singură trecere (TikTok + Telegram), panou `/acum` compact cu multe live-uri, rânduri corecte la transcrierea live-urilor multe. 47 de creatori (54 de conturi), toți cu acord. Vezi `ARHITECTURA.md`. 71 + 56 de teste.

**v1.26 (1 dec., ~01:25):** loc pe disc: la creatorii cu momente, înregistrarea brută se șterge imediat după tăierea de după live (la Mioara rămâne până la decizie, cel mult 3 zile, pentru renumerotare); clipul confirmat pe TikTok își pierde fișierul imediat; copia pentru Telegram se șterge cum a ajuns. 73 + 56 de teste.

**v1.27 (1 dec., ~01:40):** evaluare zilnică gratis (`clipper_evaluare.py`, după 09:00): live-uri, clipuri trimise/aprobate/aruncate pe creator și pe tip, postări, latență, erori, disc; reglaj automat al pragurilor pe creator din deciziile lui Lucian (pași de 1, în limite) și ordinea la înregistrare; raport pe Telegram. Sarcina Claude citește evaluarea și propune cel mult 2 îmbunătățiri pe Telegram („Fă-o / Nu”); cele aprobate le implementează în depozit și le publică doar dacă trec toate testele. Orice decizie a lui Lucian vine pe Telegram ca întrebare cu butoane (`intrebari/`). Postare automată „hibrid” (doar momentele sigure). Atenție: un bot care rulează o versiune veche suprascrie la actualizare fișierele locale nepublicate. 78 + 57 de teste.

**v1.28 (1 dec., ~01:50):** fiecare clip editat e verificat prin decodare (început și sfârșit) și refăcut o dată dacă iese stricat; un clip nu poate fi editat de două procese deodată (lacăt pe clip). Cauza: Ep. 4 partea 1 a fost scrisă de două editări simultane la comutarea supraveghetorului (video stricat, iar copia de Telegram cu zgomot în loc de sunet). 79 + 57 de teste.

**v1.29 (1 dec., ~02:00) — incident și reparație:** la 01:45, sesiunea Mioarei a fost marcată „gata” (analiza de după live n-a găsit apeluri noi) și curățenia a șters folderul, deși Ep. 3, Ep. 4 (3 părți) și momentul 3 încă așteptau decizia: s-au pierdut, cu înregistrarea. Acum: o sesiune cu clipuri nedecise nu mai e niciodată „gata” și nu se șterge (plasă dublă); un clip fără fișier își pierde mesajul de pe Telegram; botul refuză butoanele pentru clipuri deja decise, postate, pierdute sau expirate (nimic de două ori) și șterge mesajele nevalabile. Ep. 2 în 3 părți de ~8,5 min a fost acceptat de TikTok. 81 + 58 de teste.

**Ce așteaptă după Lucian:** poza, numele și bio-ul pentru @mioarashowfp (trimise pe Telegram), de pus din aplicația TikTok.

**Probleme deschise:**
- În apelurile video, fața bărbatului poate apărea în live; sistemul bipuiește datele, dar nu blurează fețe.
- Panoul se vede doar în rețeaua locală; de oriunde merge /stare și /clipper în Telegram.
- Dacă Mac mini-ul se oprește de tot (curent, internet), nu poate trimite alarmă.

**v1.30 (1 dec., 02:40):** viteză maximă la munca grea: transcrierea și montajul pornesc cu nice 5 pe toate nucleele (înainte: `taskpolicy -b` + nice 15, doar nucleele eficiente), iar frâna de fundal moștenită de la jobul launchd se scoate de pe procesul de lucru. La pornire, jurnalul scrie prioritatea supraveghetorului („nice …, fundal da/nu”). Reper înainte (1 dec., 01:45–02:15): transcrierea la 4–7,7× timp real (ex. 2530 s audio în 414 s). De măsurat după, în `clipper.log`.

**v1.31 (1 dec., 02:55):** reparat: cu multe live-uri, coada de lucru greu nu se golea niciodată, deci supraveghetorul nu se mai repornea pe codul nou (rula din 01:01 cu codul de atunci; v1.25–v1.30 nu intraseră în el, doar în procesele de transcriere/tăiere). Acum, când vede cod nou, termină ce e în curs, nu mai pornește altceva și se repornește (înregistrările merg mai departe). O singură dată a fost nevoie de o repornire de mână (`launchctl kill SIGKILL gui/$(id -u)/ro.lucian.clipper`: fără SIGTERM, care ar opri înregistrările).

**v1.32 (1 dec., 03:10):** TikTok blochează IP-ul Mac mini-ului: din 01:03 verificarea directă dădea JSONDecodeError (pagină de blocare în loc de JSON), iar din 02:45, după repornirea pe codul nou (mai multe conturi urmărite), și rezerva TikRec spune „Your IP is blocked by TikTok WAF”. Ultimul live găsit: 01:46. Acum, la blocare, verificările stau 15 min, apoi 30, 60, cel mult 2 h, cu o alertă pe Telegram; revin la 90 s când TikTok răspunde. Înregistrările deja pornite nu sunt atinse. Problema de fond rămâne: ~70 de conturi la 90 s, 6 deodată, de pe un singur IP, fără cont logat. De discutat cu Lucian: IP separat pentru clipper (router 4G/5G) sau mai puține verificări.

**v1.33 (1 dec., 03:50):** creatorii pot fi puși pe pauză în configurația locală (`"activ": false` în profil): nu li se mai verifică live-urile, dar profilul rămâne, ca clipurile lor deja în lucru să rămână la seria lor. Pe Mac mini: Mioara + top 20 activi (27 de conturi urmărite, în loc de 51), 23 pe pauză; ordinea profilurilor = ordinea din clasament. Clasamentul și metoda: foaia „Scor viral (top 20)” din tabelul „Live TikTok România” (https://claude.ai/artifact/9Dz9d3cTrAyUaLhkhxHhjm).

**v1.34 (1 dec., 04:00):** ore de postare. Ziua (11:00–23:00) ce aprobă Lucian pleacă pe loc; ce aprobă noaptea pleacă a doua zi, întins egal între 11:00 și 23:00. De la 10:00, `clipper_panou.planifica_postarile` le pune `publica_la` (părțile aceluiași apel la 2 minute una de alta) și le dă sarcinii cu ~75 min înainte; sarcina le programează în vidIQ (`publishAt`). La aprobare, butonul spune „pleacă azi/mâine, între 11:00 și 23:00”. Orele se pot schimba din configurația locală (`postare_ore`).

**v1.39 (1 dec., 13:50): un clip care cade la editare în timpul live-ului nu se mai pierde.** Pe 1 dec., la 10:28–10:33, două momente KpE tăiate în timpul live-ului au căzut cu ffmpeg „-22 (Invalid argument)”, și cu adăugiri și fără; sesiunea s-a șters după live, deci cauza exactă nu se mai poate vedea (bănuiala: înregistrarea încă se scria). Acum: (1) clipul căzut în timpul live-ului se pune deoparte (`de_taiat` cu `dupa_live`) și se mai taie o dată după ce se termină live-ul, din înregistrarea completă; a doua cădere = mesajul obișnuit; înregistrarea nu se șterge cât timp așteaptă; (2) orice montaj căzut își lasă comanda, graful și mesajele ffmpeg în `~/ClipperTikTok/erori_montaj/`, iar jurnalul arată rândul cu eroarea, nu coada mesajului. Colectorul, în paralel cu clipperul: Storia ~500–520 anunțuri/oră, ca în zilele fără live-uri, fără restricții. Teste: 111 clipper.

**v1.38 (1 dec., 06:00): cel puțin 11 minute între postări.** `clipper_panou.planifica_postarile` dă fiecărui clip aprobat o oră (`publica_la`) la cel puțin 11 min de orice altă postare a aceluiași cont (făcută sau programată); ziua = primul loc liber, noaptea = împărțirea de la 10:00 (părțile unui apel la 11 min una de alta); ce nu încape până la 23:00 rămâne pentru mâine. Teste: 108 clipper.

**v1.37 (1 dec., 04:30): efecte sonore în loc de voce.** Vocea paginii a fost scoasă de tot (cod, configurație, sarcină). Biblioteca: 12 efecte × 2 variante, generate în ElevenLabs (flow „Clipper TikTok — efecte sonore”), tăiate și aduse la -20 LUFS cu `proceseaza_sunete.py`, puse pe Mac mini în `~/ClipperTikTok/sunete/<fel>_<n>.m4a`. Analiza dă `sunete: [{t, fel}]` (cel mult 2, după replica la care reacționează); montajul le pune după egalizarea vorbei (-14 LUFS), cu volum 0,8 și limitator, deci ~8 dB sub vorbă, oricât de tare e live-ul. Varianta se alege după numărul clipului. Verificat: test (secunde, maximum 2, fără suprapuneri, nu peste card, doar din bibliotecă), randare de probă și un demo pe clipul real cu Dana (greieri + râs).

**v1.36 (1 dec., 04:10): contul de postare e @borduratv.** Legat în vidIQ (ID `_000KEpeXG0bA0LPadDbCYvBoAgTQHMvNh8D`, poate publica); pe Mac mini, toți cei 44 de creatori + rădăcina au `cont_postare: borduratv` și noul ID (copie: `config.json.copie-20261201-0405-inainte-de-borduratv`); cele 5 clipuri aprobate din coadă au fost mutate pe @borduratv și pleacă între 11:00 și 23:00. Sarcina nu mai pomenește contul vechi.

**v1.35 (1 dec., 04:20):** chatul ca indiciu și clipuri „ale paginii”.
- Analiza vede semnalele din chat chiar în transcriere (`>>> secunda | CHAT: val de reacții / val de comentarii / ploaie de inimioare`), pe bucăți de 10 s, cu nota că momentul e în ~3–20 s dinainte. Inimioarele cerute de creator („dați tap”, cu ≤45 s înainte) nu se pun; inimioarele contează mai puțin decât râsul și șocul. Aceleași semnale împing și ferestrele de transcriere la creatorii cu momente (`clipper_analiza.explozii_chat`).
- Comentariile din chat **nu apar pe ecran** (Lucian). Pe clip: zoom 1,12× timp de 1,4 s pe `varf` (citit separat din sursă, ca hookul, deci fără memorie în plus) cu un accent de sunet jos și scurt; card de final 1,8 s („👉 PARTEA k E PE PROFIL” / „URMĂREȘTE PENTRU EPISODUL URMĂTOR” / „MAI MULTE MOMENTE PE PROFIL”); vocea paginii la început (ElevenLabs), **oprită** până aprobă Lucian o mostră și pune el cheia și vocea (`voce_hook`, `elevenlabs_cheie`, `elevenlabs_voce` în configurația locală). Fiecare are comutatorul lui (`zoom_varf`, `card_final`).
- Siguranță: dacă ffmpeg cade din cauza zoomului, cardului sau vocii, clipul se reface o dată fără ele (verificat cu o eroare forțată), ca noaptea să nu se piardă niciun clip.
- Verificat: o randare de probă cu tot (hook, semnătură, zoom, accent, card, voce din fișier) pe ffmpeg cu libx264: imaginea mărită exact în fereastra vârfului, cardul în ultimele secunde, originalul coborât cu ~10 dB sub voce. Pe Mac se verifică la primul clip real. Teste: 104 clipper, 58 sistem.
