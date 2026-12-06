# Sarcina zilnică: clipul Sofiei, de la text la Mac mini

> **Din 6 dec. 2026 clipul zilnic îl face fluxul de pe GitHub (`automat.py`, `.github/workflows/sofia.yml`), fără credite din planul Claude.** Pașii de mai jos rămân pentru o rulare de mână, dintr-un chat legat de Mac mini, dacă fluxul cade.

Rulează în fiecare dimineață, fără om. Face clipurile pentru zilele de **mâine până peste 3 zile** care nu sunt gata încă (de obicei doar una), apoi le pune pe Mac mini. Mini-ul le programează singur pe TikTok la 20:00, ora României, în ziua dinaintea datei clipului, și îi scrie lui Lucian pe Telegram. Nu întreba nimic și nu aștepta răspunsuri: Lucian nu e de față. Lucrezi în `novaria-date/sofia` (`cd` acolo).

Reguli:
- Nu publici nimic tu; publicarea o face Mini-ul, prin Zernio.
- Nu ștergi nimic pe Mini. Bucățile de transfer au mereu aceleași nume (`primite/sofia.mp4.parteN`) și se suprascriu a doua zi.
- Dacă un pas cade de două ori, te oprești și lași ziua nefăcută (fără `.livrat`). Mini-ul dă singur alarma dacă lipsește clipul de mâine sau de poimâine. La final, scrie în răspuns ce a căzut.
- Nu cheltui ElevenLabs de două ori pe aceeași voce dacă prima e bună. O voce refăcută se face doar când `cuvinte` spune sub 85%.

## Uneltele
Încarcă-le dintr-un singur apel ToolSearch: `select:mcp__ElevenLabs__creative_create_flow,mcp__ElevenLabs__creative_generate_speech,mcp__ElevenLabs__creative_get_flow_run_status,mcp__ElevenLabs__creative_get_generations,mcp__ElevenLabs__creative_transcribe_audio,mcp__remote-devices__device_commit_files,mcp__remote-devices__device_bash,mcp__remote-devices__device_stage_files`. Dacă uneltele `mcp__remote-devices__` lipsesc sau Mac mini-ul nu răspunde, faci pașii 0–3 și te oprești înainte de livrare: ziua rămâne nemarcată și o reia rularea de mâine.

## 0. Pregătirea
```
cd <repo>/sofia && git pull -q && python3 zilnic.py pregatire && python3 zilnic.py tinta
```
`tinta` dă lista `de_facut`. Dacă e goală, ai terminat: răspunzi „nimic de făcut”. Altfel, pentru fiecare zi din listă (cel mult 2 într-o rulare), în ordine, faci pașii 1–6.

## 1. Textul
Dacă `text_scris` e false, scrii `zile/<data>.json` după `SCENARIU.md`. Pornești de la `zile/2026-12-04.json` ca formă, folosești numerele din `tinta` și ții promisiunea din `promis_ieri`. Apoi:
```
python3 zilnic.py valideaza <data>
```
Corectezi până spune „bun”. Textul pentru voce, afișat de validator, îl folosești exact așa la pasul 2. Dacă `text_scris` e true, doar rulezi validatorul.

## 2. Vocea și cuvintele (conectorul ElevenLabs)
1. `creative_create_flow` (name: „Sofia <data>”).
2. `creative_generate_speech`: prompt = textul pentru voce, `voice_id` ZeAKNwnCUSUXxwxcIW97, `model_id` eleven_v4, `generations_count` 1, același flow_id.
3. `creative_get_flow_run_status` (flow_id, session_ids) până la `all_completed`. Așteaptă ~20 s între verificări (`sleep 20` în Bash). Iei adresa semnată a audio-ului; dacă nu apare acolo, o iei cu `creative_get_generations`. Descarci:
   `mkdir -p audio_zile/<data> && curl -sSfL "<url>" -o audio_zile/<data>/voice_raw.mp3`
4. `creative_transcribe_audio`: `model_id` eleven_scribe_v1, `connect_from` = [node_id-ul vocii], același flow_id. Apoi `creative_get_flow_run_status` până la `all_completed`. Descarci `words_download_url`:
   `curl -sSfL "<words_download_url>" -o audio_zile/<data>/scribe.json`
5. `python3 zilnic.py cuvinte <data> audio_zile/<data>/scribe.json`. Trebuie să dea ≥ 85% potrivire.

## 3. Randarea (~9–12 minute)
Pornește-o în fundal (Bash cu `run_in_background`), ca să nu treacă de limita de 10 minute a unei comenzi:
```
python3 zilnic.py randeaza <data> > out/randare_<data>.log 2>&1; echo "cod $?" >> out/randare_<data>.log
```
Verifici log-ul cu `sleep 60; tail -3 out/randare_<data>.log` până apare „cod”. „cod 0” înseamnă că durata și volumul sunt în limite. Te uiți la `out/foaie_<data>.png` cu Read: textul trebuie să se încadreze pe ecran, fără litere tăiate sau suprapuse. Dacă ceva iese din cadru, scurtezi textul din `ecran` și refaci doar randarea, fără vocea.

## 4. Livrarea pe Mac mini (puntea spre computer)
```
python3 zilnic.py livreaza <data>
```
Comanda tipărește pașii exacți. Îi faci în ordine:
1. `device_commit_files` cu bucățile (`pas1_...`, căile `~/SofiaStudio/primite/...`).
2. `device_bash` cu comanda din `pas2_device_bash` (lipește bucățile în `de_postat/<data>.mp4`).
3. `device_stage_files` cu `~/SofiaStudio/de_postat/<data>.mp4` (îl aduce înapoi).
4. `python3 zilnic.py compara <data> /mnt/user-data/uploads/SofiaStudio/de_postat/<data>.mp4`. Trebuie să spună „identic”. Dacă fișierul nu e încă acolo, aștepți 5 s și reîncerci o dată.
5. Abia acum `device_commit_files` cu manifestul (`pas5_...`, în `~/SofiaStudio/de_postat/<data>.json`). Din momentul ăsta, Mini-ul îl programează singur.

Puntea poate adăuga la începutul fișierului video un bloc mic de proveniență (Content Credentials). E normal, iar `compara` verifică imaginea și sunetul decodate, nu octeții.

## 5. Marcarea și salvarea în repo
```
python3 zilnic.py marcheaza <data>
git add zile/<data>.json zile/<data>.livrat && git commit -q -m "Sofia: clipul de <data> (cifra N), livrat pe Mac mini" && git push -q
```
Mesajul de commit se termină cu liniile de atribuire cerute de sesiune. Dacă `git push` refuză din cauza unor schimbări noi pe `main`: `git pull --rebase -q` și `git push -q`.

## 6. Raportul
Un singur paragraf scurt, în română: ce zi, cifra, durata, ora postării. Dacă ceva a căzut, ce anume.
